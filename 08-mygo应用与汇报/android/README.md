# mygo Android 1.4.1

在 Android 9 及以上设备上安装 `mygo.apk`。「模型与阈值」默认显示首次汇报的七指标 ROC，点击「无损指标」可查看用大小、重量估计甜度和脆度之后的 ROC。选择模型、调整送检阈值，再点「用此设置检查苹果」。

「品质检查」可浏览 3,200 条训练记录和 800 条独立留出记录，也可按 A_id 查找。每条记录给出大小、重量、甜度及脆度估计、品质风险和初筛结论。展开「查看原表真值对照」可核对原始指标和 Good / Bad 标签。两页共用模型及阈值，修改后可点「重新判定当前苹果」。

## Android 验收

包名 `org.mygo.apple`，版本名 1.4.1，版本号 10，最低 API 28。在开启飞行模式的 Android 15 arm64-v8a 模拟器上，从 1.3.3 覆盖安装后冷启动。

| 操作 | 实测结果 |
| --- | --- |
| 切换 ROC | 七指标实验的线性、二次和 RBF-SVM 模型 AUC 为 0.8241、0.9441、0.9620。无损指标实验对应为 0.6786、0.7048、0.6957 |
| 浏览和查找 | 默认训练记录 A_id 0 估计甜度为 0.99，脆度为 0.33，默认线性风险为 70.81 分。可前后翻阅。输入 A_id 1 后自动转到留出集，显示品质风险 61.89 分，原表品质为 Good |
| 跨页重新判定 | 线性模型默认阈值 49.4 分，A_id 1 送检复核。将阈值调至 100 分后返回同一条记录，结论改为「初筛通过」。点击重新判定后显示对应编号。恢复默认阈值后再次提示送检 |

签名 APK 为 1,881,400 字节，SHA-256 为 `fa8c47af81a2d1ece4745096794412d41ee1b57f1c5ccec4eb1e00befc733a10`。

## 重建

安装 JDK 11 或更高版本、Android SDK Platform 35 和 Build Tools 35.0.0，在本目录运行以下命令。

```sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
python3 build.py "$HOME/Desktop/mygo/mygo.apk"
```

构建器按上一级 [app-web-files.txt](../app-web-files.txt) 从 `web/` 收集 HTML、CSS、JavaScript 和两份表格模型数据。1.4.1 清单中的 12 个文件均可从入口页追溯。签名完成后，脚本核对包内清单、文件内容的 SHA-256、ZIP 对齐和 v3 签名。可用 `MYGO_WEB` 指定已准备好的网页目录，用 `MYGO_BUILD_TOOLS`、`MYGO_ANDROID_JAR` 指定 SDK 路径。更新现有安装时沿用本用户 `~/.config/mygo-android/` 中的签名密钥。
