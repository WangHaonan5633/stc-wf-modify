#!/usr/bin/env python3
"""
合并output_csv目录中的所有CSV文件为一个文件。
"""

import os
import pandas as pd
import glob

def merge_csv_files(input_dir, output_file):
    """
    合并指定目录中的所有CSV文件

    Args:
        input_dir: 输入目录路径
        output_file: 输出文件路径
    """
    # 获取所有CSV文件
    csv_files = glob.glob(os.path.join(input_dir, "*.csv"))
    if not csv_files:
        print(f"错误: 在 {input_dir} 中没有找到CSV文件")
        return False

    print(f"找到 {len(csv_files)} 个CSV文件")

    # 读取并合并所有文件
    dfs = []
    for i, csv_file in enumerate(sorted(csv_files)):
        try:
            # 使用GBK编码读取（与原文件一致）
            df = pd.read_csv(csv_file, encoding='gbk')
            dfs.append(df)
            print(f"已读取: {os.path.basename(csv_file)} ({len(df)} 行)")
        except Exception as e:
            print(f"读取文件 {csv_file} 时出错: {e}")
            # 尝试其他编码
            try:
                df = pd.read_csv(csv_file, encoding='utf-8')
                dfs.append(df)
                print(f"已读取(utf-8): {os.path.basename(csv_file)} ({len(df)} 行)")
            except:
                print(f"无法读取文件: {csv_file}")
                return False

    if not dfs:
        print("错误: 没有成功读取任何CSV文件")
        return False

    # 合并所有DataFrame
    print("正在合并数据...")
    merged_df = pd.concat(dfs, ignore_index=True)

    # 保存合并后的文件
    try:
        # 使用GBK编码保存以保持一致性
        merged_df.to_csv(output_file, index=False, encoding='gbk')
        print(f"合并完成! 总行数: {len(merged_df)}")
        print(f"输出文件: {output_file}")

        # 显示合并后的数据结构
        print("\n合并后的数据结构:")
        print(f"列数: {len(merged_df.columns)}")
        print(f"列名: {list(merged_df.columns)}")
        print(f"标签分布:")
        if 'label' in merged_df.columns:
            label_counts = merged_df['label'].value_counts()
            for label, count in label_counts.items():
                print(f"  {label}: {count}")

        if 'graph_indicator' in merged_df.columns:
            graph_count = merged_df['graph_indicator'].nunique()
            print(f"图ID数量: {graph_count}")

    except Exception as e:
        print(f"保存合并文件时出错: {e}")
        return False

    return True

def main():
    import argparse

    parser = argparse.ArgumentParser(description='合并CSV文件')
    parser.add_argument('--input_dir', default='output_csv', help='输入目录路径')
    parser.add_argument('--output', default='merged.csv', help='输出文件路径')

    args = parser.parse_args()

    # 检查输入目录
    if not os.path.exists(args.input_dir):
        print(f"错误: 输入目录不存在: {args.input_dir}")
        return

    # 运行合并
    success = merge_csv_files(args.input_dir, args.output)

    if not success:
        exit(1)

if __name__ == "__main__":
    main()