# pcap_to_csv.py：PCAP流量特征提取工具

## 概述

`pcap_to_csv.py` 是一个用于从网络抓包文件（PCAP格式）中提取流量特征，并生成结构化CSV文件的工具。该工具将原始的网络流量数据转换为适合图神经网络处理的格式，是STC-WF项目数据预处理流程的核心组件。

**主要功能**：
- 从PCAP文件中解析网络数据包
- 按五元组划分数据流
- 提取26维流量特征（20维长度序列 + 6维统计特征）
- 生成与`utils.py`完全兼容的CSV格式
- 为每个流量会话分配唯一的图标识符（`graph_indicator`）

## 命令行参数

```bash
python pcap_to_csv.py --pcap <input.pcap> --output <output.csv> [可选参数]
```

### 必需参数
| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--pcap` | 字符串 | 无 | 输入PCAP文件路径（必须存在） |
| `--output` | 字符串 | 无 | 输出CSV文件路径 |

### 可选参数
| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--label` | 字符串 | `"unknown"` | 网站标签（如`"bilibili"`、`"CSDN"`等） |
| `--graph_id` | 整数 | `1` | 图ID，同一PCAP文件中的所有流属于同一个图 |
| `--time_window` | 整数 | `5000` | 时间窗口（毫秒），用于将流分组到不同图 |
| `--max_packets` | 整数 | `1000` | 每个流处理的最大数据包数 |

### 使用示例

```bash
# 基本用法：提取单个PCAP文件的特征
python pcap_to_csv.py --pcap example.pcap --output traffic.csv --label bilibili --graph_id 1

# 处理多个PCAP文件（需要不同graph_id）
python pcap_to_csv.py --pcap session1.pcap --output dataset.csv --label bilibili --graph_id 1
python pcap_to_csv.py --pcap session2.pcap --output dataset.csv --label CSDN --graph_id 2

# 调整处理参数
python pcap_to_csv.py --pcap large.pcap --output output.csv --label 腾讯视频 \
  --graph_id 3 --time_window 10000 --max_packets 500
```

## 特征提取流程

### 1. 数据包解析
使用 `pyshark` 库读取PCAP文件，逐包解析：
- 提取IP层信息（源IP、目标IP）
- 识别传输层协议（TCP、UDP、ICMP）
- 获取端口号（TCP/UDP）或type/code（ICMP）
- 记录数据包长度和时间戳

### 2. 流划分
基于五元组将数据包分组到不同的网络流：
- **五元组**：`(源IP, 目标IP, 协议, 源端口, 目标端口)`
- **双向流识别**：将双向通信视为同一流（A→B 和 B→A 属于同一流）
- **流键值标准化**：确保同一通信会话的所有数据包被正确分组

### 3. 特征计算
为每个数据包计算26维特征：

#### 3.1 长度序列特征（20维）
- `len0`-`len19`：流的前20个数据包长度
- 不足20个数据包时，用0填充
- 每个数据包继承所在流的前20个包的长度序列

#### 3.2 统计特征（6维）
基于流的前150个数据包计算：

| 特征 | 描述 | 计算公式 |
|------|------|----------|
| `umax` | 上行最大长度 | `max(upload_lengths)` |
| `alen` | 平均长度 | `mean(all_lengths)` |
| `uper9` | 上行第90百分位长度 | `percentile(upload_lengths, 90)` |
| `uper8` | 上行第80百分位长度 | `percentile(upload_lengths, 80)` |
| `dlen` | 下行数据包数量 | `len(download_lengths)` |
| `dmean` | 下行平均长度 | `mean(download_lengths)` |

#### 3.3 数据包方向判断
使用启发式规则确定数据包方向：
1. **IP范围判断**：
   - 私有IP（10.x.x.x, 172.16.x.x-172.31.x.x, 192.168.x.x）→ 客户端
   - 公网IP → 服务器
2. **端口号判断**（备用）：
   - 端口号 < 1024 → 服务器端口
   - 端口号 ≥ 1024 → 客户端端口

### 4. CSV文件生成
- 每行对应一个数据包（packet-level格式）
- 使用GBK编码，与原始数据集保持一致
- 包含所有必需字段，顺序与`utils.py`期望的完全一致

## 输出格式

### CSV列结构
共34列，按以下顺序排列：

```csv
file_name,src_ip,src_port,protol,dst_ip,IP归属,dst_port,begin_time,
len0,len1,len2,len3,len4,len5,len6,len7,len8,len9,
len10,len11,len12,len13,len14,len15,len16,len17,len18,len19,
umax,alen,uper9,uper8,dlen,dmean,
label,graph_indicator
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `file_name` | 字符串 | 原始PCAP文件名 |
| `src_ip` | 字符串 | 源IP地址 |
| `src_port` | 整数 | 源端口号（0表示无端口） |
| `protol` | 字符串 | 协议类型（TCP/UDP/ICMP/OTHER） |
| `dst_ip` | 字符串 | 目标IP地址 |
| `IP归属` | 字符串 | IP地理归属（简化为IP前两位，如"192.168"） |
| `dst_port` | 整数 | 目标端口号（0表示无端口） |
| `begin_time` | 整数 | 数据包开始时间（毫秒时间戳） |
| `len0`-`len19` | 整数 | 长度序列特征（0-19） |
| `umax` | 浮点数 | 上行最大长度 |
| `alen` | 浮点数 | 平均长度 |
| `uper9` | 浮点数 | 上行第90百分位长度 |
| `uper8` | 浮点数 | 上行第80百分位长度 |
| `dlen` | 整数 | 下行数据包数量 |
| `dmean` | 浮点数 | 下行平均长度 |
| `label` | 字符串 | 网站标签（如"bilibili"） |
| `graph_indicator` | 整数 | 图标识符 |

### 示例数据行
```
bilibili_sample_001_30s.pcapng,192.168.1.100,54321,TCP,120.92.1.1,120.92,443,1640995200000,
1500,1420,1300,1200,1100,1050,1000,950,900,850,800,750,700,650,600,550,500,450,400,350,300,
1200.0,850.5,1150.0,1100.0,8,950.25,bilibili,1
```

## 与 utils.py 的兼容性

### 数据格式兼容
生成的CSV文件可以直接被 `utils.py` 中的 `load_data()` 函数读取，无需任何格式转换：

```python
from utils import load_data

# 直接加载生成的CSV文件
graphs, num_classes = load_data('traffic.csv')
print(f"成功加载 {len(graphs)} 个图")
print(f"特征维度: {len(graphs[0].node_features[0])}")  # 输出应为26
```

### 图结构构建
`utils.py` 使用以下规则从CSV构建图结构：
1. **图划分**：按 `graph_indicator` 字段分组，每个唯一值对应一个独立的图
2. **节点创建**：每个数据包作为图中的一个节点，26维特征作为节点特征
3. **边构建**：基于时空相关性自动构建边连接和边属性
4. **标签映射**：将字符串标签（如`"bilibili"`）自动映射为数字标签（1-21）

### 编码兼容
- 使用 `encoding='gbk'` 编码写入CSV文件
- 与原始数据集的编码格式完全一致
- 确保中文字符正确处理

## 内部处理流程

### PcapFeatureExtractor 类
脚本的核心是 `PcapFeatureExtractor` 类，主要方法：

| 方法 | 功能 |
|------|------|
| `__init__()` | 初始化提取器，设置参数和特征列定义 |
| `get_flow_key()` | 根据五元组生成标准化的流键值 |
| `extract_packet_info()` | 从单个数据包中提取基本信息 |
| `is_private_ip()` | 判断IP地址是否为私有地址 |
| `process_pcap()` | 主处理流程，读取PCAP并划分数据流 |
| `calculate_flow_features()` | 计算单个流的特征（每流调用一次） |
| `export_to_csv()` | 将所有特征导出到CSV文件 |
| `run()` | 执行完整的提取流程 |

### 处理步骤
1. **初始化**：设置特征列、标签、图ID等参数
2. **PCAP解析**：使用 `pyshark` 读取文件，按五元组分组数据包
3. **特征计算**：为每个流计算统计特征和长度序列
4. **数据行生成**：为每个数据包创建一行特征数据
5. **CSV导出**：将所有行写入CSV文件，保持列顺序一致

## 批量处理建议

### 单文件处理
对于单个PCAP文件，直接使用脚本处理：

```bash
python pcap_to_csv.py --pcap capture.pcap --output features.csv --label 网站名 --graph_id 1
```

### 多文件处理
处理多个PCAP文件时，需要为每个文件分配不同的 `graph_id`：

```bash
# 为每个文件分配递增的graph_id
graph_id=1
for pcap_file in *.pcap; do
    label=$(basename "$pcap_file" | cut -d'_' -f1)  # 从文件名提取标签
    python pcap_to_csv.py --pcap "$pcap_file" --output all_features.csv \
        --label "$label" --graph_id "$graph_id"
    ((graph_id++))
done
```

### 数据集构建
构建完整训练数据集时，建议：

1. **统一标签命名**：使用一致的网站名称（参考 `main.py` 中的 `label_dict`）
2. **连续graph_id**：确保不同会话的 `graph_indicator` 不重复
3. **合并CSV文件**：可以将多个CSV文件合并为一个数据集文件
4. **数据分割**：按比例分割为训练集、验证集和测试集

## 验证与测试

### 基本验证
```python
import pandas as pd

# 读取生成的CSV文件
df = pd.read_csv('traffic.csv', encoding='gbk')

# 检查基本属性
print(f"总行数（数据包数）: {len(df)}")
print(f"特征列数: {len(df.columns)}")  # 应为34
print(f"graph_indicator 唯一值数量（图数）: {df['graph_indicator'].nunique()}")
print(f"标签类别: {df['label'].unique()}")

# 检查特征维度
len_features = [f'len{i}' for i in range(20)]
stat_features = ['umax', 'alen', 'uper9', 'uper8', 'dlen', 'dmean']
print(f"长度特征列: {len(len_features)} 列")
print(f"统计特征列: {len(stat_features)} 列")
```

### 与 utils.py 集成测试
```python
from utils import load_data
import torch

# 加载CSV并转换为图结构
graphs, num_classes = load_data('traffic.csv')

# 验证第一个图的结构
graph = graphs[0]
print(f"节点数: {len(graph.node_features)}")
print(f"边数: {len(graph.edges)}")
print(f"边属性维度: {len(graph.edge_features[0])}")  # 应为2
print(f"标签: {graph.label}")

# 转换为PyTorch Geometric格式
from TrafficDataset import TrafficDataset
dataset = TrafficDataset('custom_data')  # 需要预先保存为.pt格式
```

## 常见问题与解决方案

### 1. 内存不足问题
**现象**：处理大型PCAP文件时内存占用过高
**解决方案**：
- 使用 `--max_packets` 参数限制每个流处理的数据包数
- 分批处理大型文件，每次处理部分流量
- 增加系统的虚拟内存

### 2. 特征计算异常
**现象**：统计特征（如百分位数）计算错误
**原因**：数据包数量过少，无法计算有意义的统计量
**解决方案**：
- 确保PCAP文件包含足够的数据包（建议至少100个/流）
- 对于小样本，考虑使用默认值或插值
### 3. 编码问题
**现象**：CSV文件读写时出现编码错误
**解决方案**：
- 确保使用 `encoding='gbk'` 参数
- 检查系统区域设置是否支持中文字符
- 使用纯ASCII字符作为标签（如英文网站名）

### 4. 图ID冲突
**现象**：多个PCAP文件的图ID重复，导致图划分错误
**解决方案**：
- 为每个PCAP文件手动指定唯一的 `graph_id`
- 使用自动化脚本分配递增的ID
- 在合并CSV前检查 `graph_indicator` 的唯一性

## 性能优化建议

### 1. 处理大型文件
```bash
# 使用时间窗口分割大型PCAP
python pcap_to_csv.py --pcap large_capture.pcap --output part1.csv \
    --label website --graph_id 1 --time_window 300000  # 5分钟窗口

python pcap_to_csv.py --pcap large_capture.pcap --output part2.csv \
    --label website --graph_id 2 --time_window 300000
```

### 2. 并行处理
```bash
# 使用GNU Parallel并行处理多个文件
parallel -j 4 python pcap_to_csv.py --pcap {} --output {.}.csv \
    --label website --graph_id {#} ::: *.pcap
```

### 3. 特征计算优化
- 对于超大数据集，考虑使用近似算法计算百分位数
- 缓存已计算的特征，避免重复计算
- 使用NumPy向量化操作替代循环

## 扩展与定制

### 添加新特征
如需添加新的流量特征，修改以下部分：

1. **特征列定义**（`__init__`方法）：
   ```python
   self.stat_columns = ['umax', 'alen', 'uper9', 'uper8', 'dlen', 'dmean', 'new_feature']
   ```

2. **特征计算**（`calculate_flow_features`方法）：
   ```python
   # 计算新特征
   new_feature_value = self.calculate_new_feature(packets)
   features['new_feature'] = new_feature_value
   ```

3. **CSV列顺序**：确保新特征列出现在正确位置

### 修改图划分策略
默认按 `graph_indicator` 分组，可以修改为其他分组策略：

1. **按时间窗口分组**：使用 `--time_window` 参数
2. **自定义分组**：修改 `process_pcap` 方法中的流分组逻辑
3. **多级分组**：结合多个条件（如IP对+时间窗口）

### 支持其他输入格式
除了PCAP格式，可以扩展支持：
- PCAPNG格式（已通过pyshark支持）
- NetFlow数据
- 其他抓包工具的输出格式

### 标签映射一致性
确保使用的网站标签与 `main.py` 中的 `label_dict` 保持一致：

```python
# main.py中的标签字典
label_dict = {
    'bilibili':1, 'CSDN':2, 'QQ音乐':3, '爱奇艺':4, '东方财富':5,
    # ... 其他标签
}
```

在 `pcap_to_csv.py` 中使用相同的字符串标签，`utils.py` 会自动进行数字映射。

## 总结

`pcap_to_csv.py` 是STC-WF项目数据预处理的关键工具，它将原始的网络流量数据转换为适合图神经网络处理的格式。通过详细的特征提取、严格的格式控制和与下游工具的完全兼容，确保了整个机器学习流程的顺畅运行。

**关键优势**：
1. **端到端兼容**：直接输出可用于GNN训练的格式
2. **特征丰富**：提取26维全面流量特征
3. **灵活配置**：支持多种参数调整和定制
4. **易于集成**：与项目其他组件无缝对接

使用本工具，您可以快速将网络抓包数据转换为高质量的图数据集，为基于GNN的网站指纹识别研究提供可靠的数据基础。