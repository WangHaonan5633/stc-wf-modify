# main.py 代码分析

`main.py` 是一个基于 **图神经网络（GNN）** 进行 **网站指纹识别（Website Fingerprinting）** 的 PyTorch 训练与测试脚本。其核心功能是：将网络流量数据建模为图结构，利用 GNN 模型学习流量图的时空特征，从而识别流量所属的网站（共 21 类）。

## 主要运行逻辑

### 1. **参数配置**（第 17‑39 行）
使用 `argparse` 定义超参数，包括：

```python
parser.add_argument('--seed', type=int, default=52, help='seed')
parser.add_argument('--batch_size', type=int, default=64, help='batch size')
parser.add_argument('--lr', type=float, default=0.0005, help='learning rate')
parser.add_argument('--weight_decay', type=float, default=0.0001, help='weight decay')
parser.add_argument('--nhid', type=int, default=128, help='hidden size')
parser.add_argument('--pooling_ratio', type=float, default=0.5, help='pooling ratio')
parser.add_argument('--dropout_ratio', type=float, default=0.1, help='dropout ratio')
parser.add_argument('--epochs', type=int, default=100, help='maximum number of epochs')
parser.add_argument('--patience', type=int, default=500, help='patience for earlystopping')
parser.add_argument('--pooling_layer_type', type=str, default='GCNConv')
```

- `seed`、`batch_size`、`lr`、`weight_decay`
- 模型结构参数：`nhid`（隐藏层维度）、`pooling_ratio`（池化比例）、`dropout_ratio`
- 训练控制：`epochs`（最大轮数）、`patience`（早停耐心值）
- 设备选择：自动检测 GPU，默认使用 CPU

### 2. **数据加载**（第 46‑87 行）
- 从 `TrafficDataset.py` 导入三个数据集类：`trainTrafficDataset`、`validTrafficDataset`、`testTrafficDataset`
- 分别加载训练、验证、测试集（数据已预先处理为图结构，存储在 `traffic/` 目录）
- 使用 PyTorch Geometric 的 `DataLoader` 进行批量加载（支持图数据的 mini‑batch）

```python
train_dataset = trainTrafficDataset('traffic')
valid_dataset = validTrafficDataset('traffic')
test_dataset = testTrafficDataset('traffic')

train_loader = DataLoader(training_set, batch_size=args.batch_size, shuffle=True)
val_loader = DataLoader(validation_set, batch_size=args.batch_size, shuffle=True)
test_loader = DataLoader(test_set, batch_size=args.batch_size, shuffle=True)
```
- 若使用自己的数据集，先使用`pcap_to_csv.py`生成特征 csv 文件, 并使用`merge_csv.py`合并文件
- 将下面的代码改成自己 csv 文件所在的路径
```python
train_dataset = trainTrafficDataset('traffic')
valid_dataset = validTrafficDataset('traffic')
test_dataset = testTrafficDataset('traffic')
```
### 3. **模型构建**（第 89‑92 行）
- 实例化 `Net`（定义在 `networks.py`），该网络采用：
  - 一个线性层将输入特征映射到隐藏维度
  - 一个 **GATConv**（图注意力卷积层，3 heads，边维度为 2）
  - **SAGPool**（自注意力池化层）进行图池化
  - 三个全连接层输出分类结果（21 类）
- 使用 **Adam** 优化器，权重衰减（L2 正则）防止过拟合

```python
model = Net(args).to(args.device)
optimizer = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
```

### 4. **训练循环**（第 155‑179 行）
- 每一轮（epoch）遍历训练集，计算 **负对数似然损失（NLL Loss）**，反向传播更新参数
- 在验证集上评估准确率与损失，实现 **早停机制**：
  - 若验证损失低于历史最低，保存模型（`latest.pth`）
  - 若连续 `patience` 轮验证损失未下降，停止训练
- 记录每轮的验证损失与准确率，用于后续绘图

```python
for epoch in range(args.epochs):
    model.train()
    for i, data in enumerate(train_loader):
        data = data.to(args.device)
        out = model(data)
        loss = F.nll_loss(out, data.y)
        loss.backward()
        optimizer.step()
        optimizer.zero_grad()

    val_acc, val_loss, _, _, _, _ = test(model, val_loader)

    if val_loss < min_loss:
        torch.save(model.state_dict(), 'latest.pth')
        min_loss = val_loss
        patience = 0
    else:
        patience += 1
    if patience > args.patience:
        break
```

### 5. **测试与评估**（第 184‑207 行）
- 加载早停保存的最佳模型，在测试集上计算：
  - **单流指标**：将图中所有节点视为独立样本进行分类统计
  - **多流指标**：将每个图（即一个流量会话）作为一个整体进行分类统计
- 使用 `sklearn.metrics.classification_report` 输出精确率、召回率、F1‑score 等详细指标
- 标签字典对应 21 个网站（如 `bilibili`、`CSDN`、`QQ音乐` 等）

```python
label_dict = {
    'bilibili':1, 'CSDN':2, 'QQ音乐':3, '爱奇艺':4, '东方财富':5, '斗鱼':6,
    '豆瓣':7, '凤凰网':8, '虎扑':9, '简书':10, '今日头条':11, '京东':12, '汽车之家':13,
    '搜狐':14, '淘宝':15, '腾讯门户':16, '腾讯视频':17, '网易云音乐':18, '喜马拉雅':19,
    '新华网':20, '新浪':21
}
print("单流指标：")
print(classification_report(y_test, y_recognize, digits=4))
print("多流指标：")
print(classification_report(y_test1, y_recognize1, digits=4))
```

### 6. **可视化与结果保存**（第 209‑261 行）
- 绘制训练过程中验证准确率与损失的变化曲线（`Dynamic of Training Process.jpg`）
- 将验证结果（轮次、准确率）保存为 CSV 文件（`valid_result.csv`）

```python
valid_result = pd.DataFrame({'epoch': ep, 'accuracy': y1})
valid_result.to_csv('valid_result.csv', index=False)
plt.savefig('Dynamic of Training Process.jpg')
plt.show()
```

## 代码主要功能总结

| 环节 | 作用 |
|------|------|
| **数据准备** | 加载预处理的流量图数据（节点特征、边连接、边属性、标签） |
| **模型训练** | 使用 GAT + SAGPool 的 GNN 模型进行端到端训练，支持早停防止过拟合 |
| **性能评估** | 提供单流（节点级）和多流（图级）两种评估视角，输出分类报告 |
| **结果保存** | 保存最佳模型、训练曲线图、验证结果 CSV，便于后续分析与部署 |

## 项目背景
从目录中的论文标题可知，该项目对应 **《基于流间时空关联分析的图神经网络网站指纹识别》**（TIFS 2024）。`main.py` 是该研究的核心实现代码，旨在通过图神经网络捕捉网络流量中的时空相关性，实现高精度的网站识别。