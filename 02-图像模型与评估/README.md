# 02　图像模型与评估

本阶段冻结 ResNet-18，在训练图上拟合逻辑回归，并用 SVM 作排序对照。取验证阈值 0.543，777 张测试照片上有 333 张缺陷图触发复检、0 张正常图触发复检。正常测试照片全出自同一连续序列。独立设备抽查另有 24 张带缺陷框的图，均触发复检，无正常对照。

[训练过程与结果](artifacts/README.md) · [ROC 曲线](artifacts/roc.png) · [机器可读指标](artifacts/metrics.json) · [外部数据抽查](external/README.md) · [训练入口](train.py)
