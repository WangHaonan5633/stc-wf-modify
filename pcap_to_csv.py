#!/usr/bin/env python3
"""
从pcap文件中提取流量特征，生成符合STC-WF项目格式的CSV文件。
特征列基于utils.py中的定义：len0-len19, umax, alen, uper9, uper8, dlen等。
"""

import argparse
import csv
import os
import sys
import numpy as np
from collections import defaultdict
import pyshark
from datetime import datetime
import socket
import warnings

# 抑制pyshark警告
warnings.filterwarnings("ignore")

class PcapFeatureExtractor:
    def __init__(self, pcap_file, output_csv, label="unknown", graph_id=1,
                 time_window_ms=5000, max_packets_per_flow=1000):
        """
        初始化特征提取器

        Args:
            pcap_file: 输入pcap文件路径
            output_csv: 输出CSV文件路径
            label: 网站标签（如"bilibili", "腾讯视频"等）
            graph_id: 图ID，同一个pcap文件中的流属于同一个图
            time_window_ms: 时间窗口（毫秒），用于将流分组到不同图
            max_packets_per_flow: 每个流处理的最大数据包数
        """
        self.pcap_file = pcap_file
        self.output_csv = output_csv
        self.label = label
        self.graph_id = graph_id
        self.time_window_ms = time_window_ms
        self.max_packets_per_flow = max_packets_per_flow

        # 存储流数据
        self.flows = defaultdict(list)  # key: flow_key, value: list of packets

        # CSV列定义（基于utils.py和analysis.py）
        self.base_columns = [
            'file_name', 'src_ip', 'src_port', 'protol', 'dst_ip',
            'IP归属', 'dst_port', 'begin_time'
        ]

        # 长度特征列
        self.len_columns = [f'len{i}' for i in range(20)]

        # 统计特征列（基于utils.py中的定义）
        self.stat_columns = ['umax', 'alen', 'uper9', 'uper8', 'dlen', 'dmean']

        # 标签和图ID列
        self.meta_columns = ['label', 'graph_indicator']

        # 所有列
        self.all_columns = (self.base_columns + self.len_columns +
                           self.stat_columns + self.meta_columns)

    def get_flow_key(self, packet):
        """根据五元组生成流键值"""
        try:
            # 获取IP层信息
            if hasattr(packet, 'ip'):
                src_ip = packet.ip.src
                dst_ip = packet.ip.dst

                # 获取传输层协议和端口
                proto = "TCP"
                src_port = dst_port = 0

                if hasattr(packet, 'tcp'):
                    src_port = packet.tcp.srcport
                    dst_port = packet.tcp.dstport
                elif hasattr(packet, 'udp'):
                    proto = "UDP"
                    src_port = packet.udp.srcport
                    dst_port = packet.udp.dstport
                elif hasattr(packet, 'icmp'):
                    proto = "ICMP"
                    # ICMP没有端口，使用type/code作为标识
                    src_port = packet.icmp.type if hasattr(packet.icmp, 'type') else 0
                    dst_port = packet.icmp.code if hasattr(packet.icmp, 'code') else 0
                else:
                    proto = "OTHER"

                # 标准化流键值（双向视为同一流）
                key1 = (src_ip, dst_ip, proto, src_port, dst_port)
                key2 = (dst_ip, src_ip, proto, dst_port, src_port)

                # 如果反向流已存在，则使用反向流
                if key2 in self.flows:
                    return key2
                return key1

        except AttributeError:
            pass

        return None

    def extract_packet_info(self, packet):
        """从数据包中提取基本信息"""
        info = {
            'timestamp': float(packet.sniff_timestamp),
            'length': int(packet.length),
            'direction': None,  # 稍后根据IP确定方向
            'src_ip': None,
            'dst_ip': None,
            'src_port': None,
            'dst_port': None,
            'protocol': None
        }

        try:
            if hasattr(packet, 'ip'):
                info['src_ip'] = packet.ip.src
                info['dst_ip'] = packet.ip.dst

                # 确定方向（假设客户端IP是私有IP或特定范围）
                # 这里简单假设较小IP为客户端（实际可能需要更复杂的逻辑）
                src_is_private = self.is_private_ip(info['src_ip'])
                dst_is_private = self.is_private_ip(info['dst_ip'])

                if src_is_private and not dst_is_private:
                    info['direction'] = 'upload'  # 从私有IP到公网IP
                elif not src_is_private and dst_is_private:
                    info['direction'] = 'download'  # 从公网IP到私有IP
                else:
                    # 无法确定，根据端口猜测
                    if hasattr(packet, 'tcp') or hasattr(packet, 'udp'):
                        src_port = int(packet.tcp.srcport if hasattr(packet, 'tcp') else packet.udp.srcport)
                        dst_port = int(packet.tcp.dstport if hasattr(packet, 'tcp') else packet.udp.dstport)
                        # 假设服务器端口是知名端口（<1024）
                        if dst_port < 1024:
                            info['direction'] = 'upload'
                        elif src_port < 1024:
                            info['direction'] = 'download'

                # 获取端口和协议
                if hasattr(packet, 'tcp'):
                    info['src_port'] = int(packet.tcp.srcport)
                    info['dst_port'] = int(packet.tcp.dstport)
                    info['protocol'] = 'TCP'
                elif hasattr(packet, 'udp'):
                    info['src_port'] = int(packet.udp.srcport)
                    info['dst_port'] = int(packet.udp.dstport)
                    info['protocol'] = 'UDP'
                elif hasattr(packet, 'icmp'):
                    info['protocol'] = 'ICMP'

        except (AttributeError, ValueError) as e:
            pass

        return info

    def is_private_ip(self, ip):
        """检查IP是否为私有IP"""
        try:
            ip_parts = list(map(int, ip.split('.')))

            # 私有IP范围：
            # 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
            if ip_parts[0] == 10:
                return True
            elif ip_parts[0] == 172 and 16 <= ip_parts[1] <= 31:
                return True
            elif ip_parts[0] == 192 and ip_parts[1] == 168:
                return True

            # 本地回环
            elif ip_parts[0] == 127:
                return True

        except (ValueError, IndexError):
            pass

        return False

    def process_pcap(self):
        """处理pcap文件，提取流数据"""
        print(f"处理pcap文件: {self.pcap_file}")

        try:
            # 使用pyshark读取pcap文件
            cap = pyshark.FileCapture(
                self.pcap_file,
                display_filter='',  # 可以添加过滤条件
                use_json=True,
                include_raw=False,
                keep_packets=False  # 不保留所有包以节省内存
            )

            packet_count = 0
            for packet in cap:
                packet_count += 1

                # 提取流键值
                flow_key = self.get_flow_key(packet)
                if flow_key is None:
                    continue

                # 提取数据包信息
                packet_info = self.extract_packet_info(packet)
                if packet_info['length'] <= 0:
                    continue

                # 添加到流中
                self.flows[flow_key].append(packet_info)

                # 进度显示
                if packet_count % 1000 == 0:
                    print(f"已处理 {packet_count} 个数据包，发现 {len(self.flows)} 个流")

            cap.close()
            print(f"处理完成。总共 {packet_count} 个数据包，{len(self.flows)} 个流")

        except Exception as e:
            print(f"处理pcap文件时出错: {e}")
            import traceback
            traceback.print_exc()
            return False

        return True

    def calculate_flow_features(self, flow_key, packets):
        """计算单个流的特征，返回该流的特征字典（每流一行）"""
        if not packets:
            return None

        # 按时间排序
        packets.sort(key=lambda x: x['timestamp'])

        # 限制数据包数量
        if len(packets) > self.max_packets_per_flow:
            packets = packets[:self.max_packets_per_flow]

        # 用于统计计算的数据包（前150个）
        stats_packets = packets[:150]

        # 分离上行和下行数据包（基于stats_packets）
        upload_packets = [p for p in stats_packets if p['direction'] == 'upload']
        download_packets = [p for p in stats_packets if p['direction'] == 'download']
        unknown_packets = [p for p in stats_packets if p['direction'] is None]

        # 如果方向未知，尝试根据端口猜测
        if unknown_packets:
            # 简单分配：假设前一半为上行，后一半为下行
            mid = len(unknown_packets) // 2
            upload_packets.extend(unknown_packets[:mid])
            download_packets.extend(unknown_packets[mid:])

        # 提取长度序列（基于stats_packets）
        upload_lengths = [p['length'] for p in upload_packets]
        download_lengths = [p['length'] for p in download_packets]
        all_lengths = [p['length'] for p in stats_packets]

        # 计算流级统计特征（基于前150个数据包）
        # umax: 上行最大长度
        umax = max(upload_lengths) if upload_lengths else 0

        # alen: 平均长度（所有数据包）
        alen = np.mean(all_lengths) if all_lengths else 0

        # uper9: 上行第90百分位长度
        uper9 = np.percentile(upload_lengths, 90) if upload_lengths else 0

        # uper8: 上行第80百分位长度
        uper8 = np.percentile(upload_lengths, 80) if upload_lengths else 0

        # dlen: 下行数据包数量
        dlen = len(download_lengths)

        # dmean: 下行平均长度
        dmean = np.mean(download_lengths) if download_lengths else 0

        # 计算len0-len19特征（前20个数据包的长度序列）
        # 如果数据包数量少于20，用0填充
        len_features = []
        for i in range(20):
            if i < len(all_lengths):
                len_features.append(all_lengths[i])
            else:
                len_features.append(0)

        # 基础信息（从第一个数据包获取）
        first_packet = packets[0]
        src_ip, dst_ip, proto, src_port, dst_port = flow_key

        # IP归属（简化：根据IP前两位判断）
        ip_prefix = src_ip.split('.')[:2]
        ip_location = f"{ip_prefix[0]}.{ip_prefix[1]}"

        # 为整个流创建一行特征
        features = {}

        # 基础信息
        features['file_name'] = os.path.basename(self.pcap_file)
        features['src_ip'] = src_ip
        features['src_port'] = src_port
        features['protol'] = proto
        features['dst_ip'] = dst_ip
        features['dst_port'] = dst_port
        features['IP归属'] = ip_location
        features['begin_time'] = int(first_packet['timestamp'] * 1000)  # 毫秒，使用第一个包的时间

        # len0-len19特征（流的前20个长度序列）
        for j in range(20):
            features[f'len{j}'] = len_features[j]

        # 统计特征
        features['umax'] = umax
        features['alen'] = alen
        features['uper9'] = uper9
        features['uper8'] = uper8
        features['dlen'] = dlen
        features['dmean'] = dmean

        # 标签和图ID
        features['label'] = self.label
        features['graph_indicator'] = self.graph_id

        return features

    def export_to_csv(self):
        """将特征导出到CSV文件（每行一个流）"""
        print(f"导出特征到CSV: {self.output_csv}")

        # 计算所有流的特征
        flow_features_list = []
        for flow_key, packets in self.flows.items():
            flow_features = self.calculate_flow_features(flow_key, packets)
            if flow_features is not None:
                flow_features_list.append(flow_features)

        if not flow_features_list:
            print("没有提取到有效特征")
            return False

        print(f"提取了 {len(flow_features_list)} 个流的特征")

        # 写入CSV文件
        try:
            with open(self.output_csv, 'w', newline='', encoding='gbk') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=self.all_columns)
                writer.writeheader()

                for features in flow_features_list:
                    # 确保所有列都存在
                    row = {col: features.get(col, 0) for col in self.all_columns}
                    writer.writerow(row)

            print(f"CSV文件已保存: {self.output_csv}")
            print(f"总行数（流数）: {len(flow_features_list)}")

        except Exception as e:
            print(f"写入CSV文件时出错: {e}")
            import traceback
            traceback.print_exc()
            return False

        return True

    def run(self):
        """运行特征提取流程"""
        print("=" * 60)
        print("PCAP特征提取工具")
        print("=" * 60)

        # 处理pcap文件
        if not self.process_pcap():
            return False

        # 导出到CSV
        if not self.export_to_csv():
            return False

        print("特征提取完成!")
        return True


def main():
    parser = argparse.ArgumentParser(description='从pcap文件提取流量特征')
    parser.add_argument('--pcap', required=True, help='输入pcap文件路径')
    parser.add_argument('--output', required=True, help='输出CSV文件路径')
    parser.add_argument('--label', default='unknown', help='网站标签（如bilibili、腾讯视频等）')
    parser.add_argument('--graph_id', type=int, default=1, help='图ID（默认: 1）')
    parser.add_argument('--time_window', type=int, default=5000, help='时间窗口（毫秒）')
    parser.add_argument('--max_packets', type=int, default=1000, help='每个流最大数据包数')

    args = parser.parse_args()

    # 检查输入文件
    if not os.path.exists(args.pcap):
        print(f"错误: pcap文件不存在: {args.pcap}")
        sys.exit(1)

    # 创建提取器并运行
    extractor = PcapFeatureExtractor(
        pcap_file=args.pcap,
        output_csv=args.output,
        label=args.label,
        graph_id=args.graph_id,
        time_window_ms=args.time_window,
        max_packets_per_flow=args.max_packets
    )

    success = extractor.run()
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()