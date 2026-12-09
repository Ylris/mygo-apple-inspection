# mygo 的表面腐烂判定

「品质检查」将以下果面模型与[两阶段品质推断](两阶段品质模型.md)用于同一份采购判定。

mygo 用两个分类头分别回答“是否有表面腐烂迹象”和“是否有外观缺陷”。二者共享已有的冻结 ResNet-18，每张画面只需提取一次特征。相机视野决定了可观察的果面；肉眼看不出的内部问题没有对应的训练标签。

| 输出 | 训练标签 | 验证门槛 | 面向用户的解释 |
| --- | --- | ---: | --- |
| 表面腐烂 | 腐烂为阳性；正常、碰伤、疮痂为阴性 | 0.782 | 疑似烂果／未见明显腐烂 |
| 外观缺陷，照片 | 碰伤、疮痂、腐烂均为阳性 | 0.543 | 若未见腐烂而有缺陷，单独提示复核碰伤或疮痂 |
| 外观缺陷，视频 | 逐帧计算上项分数，八帧取最高 | 0.962 | 阶段 04 的整果缺陷判定 |

界面将两项原始分数各乘以 100。腐烂超过或达到门槛时显示「品质差 · 疑似腐烂」，一般缺陷过线时显示「需复检 · 可见外观缺陷」。两者都在门槛下时再比较表格品质 Bad 分与用户设置的品质阈值；测量或视角不足时提示复检。

转动视频沿整段时间划分八段，每段选择一个清晰且有变化的画面。两项视觉分数各取八帧最高值，并分别保存证据帧与时刻。第 5 段的有效帧用于估计甜度、脆度。公开整果视频的标签描述一般外观缺陷，整果腐烂提示尚待专门标注的独立视频验证。

## 单图 ROC 实验

以项目已有的 3,153 张训练照片拟合 StandardScaler 和逻辑回归（C=0.1），仅用 789 张验证照片选择最大 TPR−FPR 的门槛，同值时优先较少误报。最后在 777 张留出照片上固定规则。150 张腐烂图全部检出，另有 627 张非腐烂图（444 张正常、75 张碰伤、108 张疮痂），全部判为阴性。验证与测试 AUC 均为 1.000。测试正常图集中来自一个视觉序列，背景也与类别相关。外部相机画面的腐烂模型 AUC 仍待独立标注与验证。

- [验证和测试指标](rot_metrics.json)
- [留出分数与目标](rot_test_predictions.csv)
- [验证分数与目标](rot_val_predictions.csv)
- [浏览器与 Python 的对照记录](browser_verification.json)

## 从项目根目录复现

使用项目已有的 Python 环境和 01 阶段原图、02 阶段预训练权重。导出工具还需 ONNX 1.18 和 onnxscript。可把额外依赖装到临时目录。

```sh
.venv/bin/python 08-mygo应用与汇报/model/train_rot.py
uv pip install --python .venv/bin/python --target /tmp/mygo-onnx onnx==1.18.0 onnxscript==0.7.2
PYTHONPATH=/tmp/mygo-onnx .venv/bin/python 08-mygo应用与汇报/model/export_web.py
uv run --no-project --with playwright python 08-mygo应用与汇报/model/verify_web.py --browser "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
```

浏览器测试会启动随机端口的本机 HTTP 服务，阻断外部请求，运行内置照片、转动视频、文件上传及全部留出照片，将二元判定逐张与 Python 版比对。移动端解码器、色彩转换和选帧时刻会影响数值。模型输入使用带抗锯齿的双线性缩放，RGB 保持比例并居中补边至 224×224；浏览器为超大图先限制最长边至 4,096 像素以控制内存。视频在浏览器与 OpenCV 中分别解码和检查清晰度。

## 离线资源

完整安装包包含推理所需资源。应用以相对路径加载 `web/apple.onnx`、ONNX Runtime Web 1.20.1 的单线程 WASM 和 MP4Box.js 0.5.4 的 MP4 元数据读取器；对应许可随 `web/vendor` 提供。CPU 执行需要支持 WebAssembly SIMD 的浏览器和 Android System WebView。运行时只读取设备上选择的文件。

正常、腐烂、碰伤三个照片示例分别取公开留出集在 fresh、rot_defect、bruise_defect 类的第一张。Healthy-Defective-Fruits 数据由 Luis Chuquim 等发布。[公开图像来源](https://github.com/luischuquim/Healthy-Defective-Fruits/tree/967ef53c60e195fcda3d64cff90d28cacfc50540/apple_images/apple_real_images)

转动视频展示 Fruits-360 Apple 10 的同轴拍摄序列，作者为 Mihai Oltean。32 张图片由项目重新编码为视频，按 CC BY-SA 4.0 分享。上游标签为“明显外观缺陷”。[Fruits-360 源图](https://github.com/fruits-360/fruits-360-original-size/tree/d08d3d5b1abfdace697870b0f6aeee0a4edb74b4/Test/Apple%2010) · [许可](https://creativecommons.org/licenses/by-sa/4.0/)

默认品质页选用 Fruits-360 Apple Golden 3 的 r0_223 帧。该样本用于演示照片 Lab 在参考范围内时的估糖步骤，未附带这颗苹果的品质或糖度真值。[金冠样图来源](https://github.com/fruits-360/fruits-360-original-size/tree/d08d3d5b1abfdace697870b0f6aeee0a4edb74b4/Test/Apple%20Golden%203) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

新增疮痂示例为同一数据集的留出照片 C_REAL_0004。正常外观转动使用 Fruits-360 的 Apple Red 2 同轴序列。局部损伤多视角短片取自 FruitNet 的 fn-288e4f6d59 组，发布者标签为 Bad，果面一侧可见塌陷和褐变。V. Meshram 与 K. Patil 采集，Saravanan Rajan 发布该子集。本项目按原拍摄顺序选帧并重新编码。这些示例便于课堂对照，独立测试统计见各阶段实验。[Fruits-360 样本索引](../../04-整果验证/results/test_per_fruit.csv) · [FruitNet 对象与来源](../../07-整果误拦分析/新批次数据/README.md)
