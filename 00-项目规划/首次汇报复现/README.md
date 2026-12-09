# 苹果品质智能分类研究：复现代码

《人工智能数学》课程论文《基于模型训练与泛化性能评价的苹果品质智能分类研究》的实验代码。运行后可以重新生成论文中的全部实验数字和数据图。

## 文件说明

| 文件 | 说明 |
|---|---|
| `analysis.py` | 完整实验脚本：数据划分、交叉验证、模型拟合、统计检验、作图 |
| `apple_quality.csv` | 数据集，来源：[Kaggle Apple Quality](https://www.kaggle.com/datasets/nelgiriyewithana/apple-quality)，DOI: 10.34740/KAGGLE/DSV/7384155 |
| `requirements.txt` | 依赖包 |
| `results.json` | 参考输出，供比对运行结果 |

## 运行方法

```bash
pip install -r requirements.txt
python analysis.py apple_quality.csv out
```

运行约需 1～2 分钟。结果写入 `out/` 目录：

- `results.json`：全部数值结果，包括逻辑回归系数与几率比、交叉验证 AUC、混淆矩阵指标、DeLong 检验、McNemar 检验、阈值分析等；
- `fig_*.png`：论文中的各张数据图。

## 实验设置

- 正类：Bad（坏果），Good 编码为 0、Bad 编码为 1；
- 划分：随机种子 42，分层划分为 80% 训练集 + 20% 测试集，训练集内做五折分层交叉验证（种子 42）；
- 模型：线性逻辑回归（C=1）、二次逻辑回归（C 由交叉验证选出，为 1）、RBF-SVM（C=100，γ=0.1，由交叉验证选出）；
- 标准化器只在训练折上拟合，避免数据泄露。

已在 Python 3.14、scikit-learn 1.9、numpy 2.4 环境下测试通过。中文绘图字体使用 Microsoft YaHei（Windows 自带）；在 macOS 或 Linux 上需要把脚本开头的 `font.family` 改成本机已有的中文字体。运行时出现的 FutureWarning 可以忽略。
