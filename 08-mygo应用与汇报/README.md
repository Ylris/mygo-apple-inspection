# mygo · 从七项品质指标到可拍照的烂果初筛

## 第一次汇报具体改在哪里

- **PPT** 保留原 15 页，致谢前插入 3 页。现场先看采购场景，再看正常、腐烂、碰伤三个实际结果，最后解释换批后误拦的代价。原理论页可照原讲稿使用。
- **课程报告** 在[原报告](../00-项目规划/首次汇报复现/首次报告.docx)末尾补一页采购应用附录；原八章、公式、实验图表、参考文献仍可按原顺序阅读。[修订后 Word](mygo-二次汇报报告.docx)
- **程序** 原七指标实验可独立复现。视觉演示沿用以前的数据分组、特征提取、外观缺陷头和视频选帧，在采购操作时首先显示有无可见腐烂迹象。

![同一张腐烂苹果照片在桌面和手机上的实际判定](界面预览.jpg)

## 原有代码怎样用到了新版

| 原有基础 | 这次具体改动 |
| --- | --- |
| [首次汇报的 analysis.py](../00-项目规划/首次汇报复现/analysis.py) 使用 StandardScaler、逻辑回归、ROC 和 Mann–Whitney U。输入是七项品质指标，正类是表中 Bad。 | 保留原实验及[原 PPT](../00-项目规划/首次汇报复现/首次汇报.pptx)。[复核AUC.py](复核AUC.py) 直接沿用原脚本的 mw_auc 函数，将新的逐图或逐果连续分数与 scikit-learn 的 ROC AUC 交叉核验。 |
| [阶段 01 的数据清单](../01-数据准备/data/README.md)、[阶段 02 的训练代码](../02-图像模型与评估/train.py) 提供按视觉组划分的数据、冻结的 ResNet-18、标准化、逻辑回归、验证集选门槛和混淆矩阵。 | [train_rot.py](model/train_rot.py) 直接导入原特征提取、数据读取、评估和阈值选择函数。将训练目标设为 rot_defect，对照 fresh、bruise_defect 和 scab_defect。保留原外观缺陷头，两种判定共享同一组 512 维特征。 |
| [阶段 03 的滚动视频](../03-交互演示/screening.py) 将一段单果画面分为 8 个区间，筛掉模糊或近似重复视角。 | 在 Python 界面和 mygo 安装包中分别输出腐烂判定和其他缺陷提示。浏览器端移植选帧规则，视频解码和插值可能造成不同设备选帧和数值差异。 |
| [阶段 04](../04-整果验证/README.md) 和[阶段 07](../07-整果误拦分析/TODO.md) 留有转台和跨来源的按对象预测。 | 新 PPT 同时给出照片识别和整果外观验证结果。源标签不同，原七指标 Bad、外部品质分级和腐烂标签分别说明。 |
| [阶段 06 的离线汇报](../06-汇报交付/README.md) 可以展示历史观察结果。 | 新版内置模型，可在本地分析新拍照片或视频，支持 macOS、Windows 和 Android。[可编辑 PPT](mygo-苹果外观判定与ROC汇报.pptx) |

## 汇报可直接说明的结果

照片腐烂阈值 0.782 在 789 张验证图上选定。777 张同源留出照片包含 150 张腐烂、444 张正常、75 张碰伤、108 张疮痂。腐烂图全部检出，非腐烂图误报 0 张。94,050 对正负图片的排序全部正确，AUC 为 1.000。444 张正常图全部来自一个视觉序列，黑边与背景等拍摄特征可能影响模型。

按历史外观缺陷标签计算，12 个转台序列的 AUC 为 19/36 ≈ 0.528，10 个 FruitNet 对象组的 AUC 为 11/25 = 0.440。FruitNet 的 5 组 Good 全部被误拦。真实输送线上的整果腐烂检出和误报仍需带腐烂真值的逐果样本。

## 构建、安装与复核

1. 课堂使用直接下载 [GitHub Release](https://github.com/Ylris/mygo-apple-inspection/releases/latest)，按[安装说明](版本说明.md)打开自己的系统版本。
2. [模型复现](model/README.md)涵盖训练、导出 ONNX 及浏览器对照。用项目 Python 环境运行 `python 08-mygo应用与汇报/复核AUC.py` 可复算上表涉及的三批分数。
3. macOS 使用 Command Line Tools、Go 和 Python 运行 `python 08-mygo应用与汇报/desktop/build.py` 构建通用 DMG 与 Windows x64 EXE。macOS 用系统 WKWebView，Windows 优先使用本机 Edge，模型随程序分发。安卓构建和签名见[Android 说明](android/README.md)。
4. 浏览器验证对全部 777 张照片运行真实推理，两个分类器的二元输出均与 Python 基准一致。[逐项核验记录](model/browser_verification.json)

macOS 通用 DMG 已校验并挂载，在安装包自身的 WKWebView 窗口完成三张照片和一个滚动视频的真实推理。Android 15 模拟器在飞行模式下完成测试，见 Android 验收。Windows 发布包的运行记录可在 [Windows 安装包验证](https://github.com/Ylris/mygo-apple-inspection/actions/workflows/verify-windows.yml) 查看。
