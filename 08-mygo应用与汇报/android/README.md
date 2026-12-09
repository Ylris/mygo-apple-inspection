# mygo Android

在 Android 9 或更高版本安装 `mygo.apk`，使用支持 WebAssembly SIMD 的新版 Android System WebView。程序在手机上加载全部模型与示例，可在飞行模式下使用。

首次打开进入「模型与阈值」。选择三种表格模型中的一种，调整判坏阈值，或按 A_id 查找原表样本。切换到「品质检查」，选择内置样本、相册照片、单果视频或「拍张照片」。程序自动检查素材并给出采购初筛建议，保留表格品质分、腐烂风险和一般缺陷分。单果视频自动划分八个时段，显示关键帧与逐视角分数。果面异常可单独触发复检。

## 重建

安装 JDK 11+、Android SDK Platform 35 与 Build Tools 35.0.0。生成上一级 `web/` 的正式推理资产后，在本目录运行：

```sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
python3 build.py "$HOME/Desktop/mygo/mygo.apk"
```

可用 `MYGO_BUILD_TOOLS` 和 `MYGO_ANDROID_JAR` 指向自定义 SDK 路径。本机的缓存路径分别是 `~/Library/Caches/mygo-android/bt/android-15` 和 `~/Library/Caches/mygo-android/pf/android-35/android.jar`。构建使用 SDK 自带的 aapt2、d8、zipalign、apksigner，并验证签名和资源对齐。发布签名保存在本用户的 `~/.config/mygo-android/`，更新现有安装时请沿用该密钥。

## 包内资源

应用通过 WebView 的本地请求拦截器读取 `assets/web/`，支持模块、WASM、二进制模型及媒体 Range 请求。清单未申请联网和存储权限。系统文件选择器只将选定项目交给应用；相机得到单张输出照片的临时 URI。安装包在当前设备本地计算结果。

## Android 1.1.0 验收

包名 `org.mygo.apple`，版本名 1.1.0，版本号 2，最低 API 28。在 Android 15 arm64-v8a 模拟器（WebView 124.0.6367.219）中开启飞行模式，用同一密钥签名的 APK 覆盖安装并冷启动。35 个离线网页、示例、模型与评分资产均与构建输入逐项校验一致，SDK 签名和 ZIP 对齐检查通过。

| 操作 | 实测结果 |
| --- | --- |
| 模型与阈值 | 默认打开本栏。线性 LR 的阈值调到最高后，误报率和检出率均为 0%。恢复默认后按编号查找 201，线性 LR、二次 LR、RBF-SVM 的分数分别为 0.7271、0.9990、4.7669，均判 Bad |
| 正常照片与金冠样本 | 正常红苹果初筛通过。金冠样本的表格 Bad 评分为 2.93/100，但一般外观缺陷分为 89.09/100，使综合建议变为需复检 |
| 腐烂、碰伤与疮痂照片 | 腐烂样本的视觉腐烂风险为 99.59/100，提示品质差、疑似腐烂。碰伤和疮痂照片均提示可见外观缺陷，送复检 |
| 视频 | 「正常外观转动」「局部损伤多视角」「Apple 10 转动」直接触发全段检查，保留各视角的时间与两项分数 |
| 系统素材输入 | 系统文件选择器可导入手机 JPEG；模拟器系统相机可拍照并回传 JPEG |

状态栏、导航栏采用 PPT 深紫色 `#301A52`，图标底色为 `#6941A5`。本版签名 APK 的 SHA-256 为 `e296a6b1b360fc33eccc3df78f800cb017afd83661754df5ae3114be015a53b1`。上述运行验收使用模拟器和公开样本；采购初筛在真实输送线上的漏检与误拦率仍待按实物果验证。
