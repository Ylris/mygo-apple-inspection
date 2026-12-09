# SSDA 分选设备照片抽查

使用 Surface Subtle Defects Apple 数据集的公开验证目录。固定仓库版本，将 142 个标签文件按文件名的 SHA-256 从小到大排序，预先取前 24 个。24 个标签都含至少一个缺陷框。使用原始整张图片输入，锁定本项目的照片阈值 0.543，24 张均触发复检。[来源与标注说明](https://github.com/nbngochan/Surface-Subtle-Defects-Apple/tree/71fc44fa3358e5cbc0a59d574d38762aaefd676b) · [逐图结果](ssda_check.csv)

这项检查回答的是模型对这批标有缺陷的分选设备画面是否触发复检。没有正常对照，也没有逐苹果的独立编号。分数适用于整张照片，缺陷框来自数据集人工标注。背景或设备特征也可能影响判断。
