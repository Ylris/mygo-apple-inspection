# 公开旋转视频样例

两段约 5.3 秒的 MP4 分别展示青苹果和红苹果。每段从 Fruits-360 原尺寸仓库对应品种的同一个 `r0` 实拍旋转序列按编号顺序取 32 帧，以每秒 6 帧重新编码。画布用白色补边。Fruits-360 使用低速电机转动水果、固定摄像头拍摄，并处理了白色背景。这里的播放时间属于重新编码后的短片。

| 本地文件 | 上游测试目录 |
| --- | --- |
| [青苹果](apple_granny_smith_1.mp4) | [apple_granny_smith_1](https://github.com/fruits-360/fruits-360-original-size/tree/d08d3d5b1abfdace697870b0f6aeee0a4edb74b4/Test/apple_granny_smith_1) |
| [红苹果](apple_red_1.mp4) | [apple_red_1](https://github.com/fruits-360/fruits-360-original-size/tree/d08d3d5b1abfdace697870b0f6aeee0a4edb74b4/Test/apple_red_1) |

作者 Mihai Oltean。原图与本目录中改编的两段短片均采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。[数据集说明与拍摄方法](https://github.com/fruits-360/fruits-360-original-size/blob/d08d3d5b1abfdace697870b0f6aeee0a4edb74b4/README.md)；[逐帧来源](sources.csv)。

后续在 Fruits-360 的官方属性仓库中查到这两个对象类别的 DEFECTS=0，作者定义为“几乎无缺陷”。这两个预览样例先前已经多次演示；整果阈值与正式测试采用其他对象。外观属性对应作者的对象类别，而每段片只取一个 r0 旋转序列。[官方属性字典](https://github.com/fruits-360/fruits-360-meta/blob/33adb90fa9c738b90c468eac03f3639ffe9bea3a/dictionary.txt) · [正式验证清单及核查](../../04-整果验证/README.md)
