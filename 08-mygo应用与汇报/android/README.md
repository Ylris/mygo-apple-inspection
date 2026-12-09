# mygo Android

在 Android 9 或更高版本安装桌面的 `mygo.apk`。应用调用系统 WebView，本地加载模型、界面与示例。离线推理需要支持 WebAssembly SIMD 的较新版本 Android System WebView。打开应用后可选手机相册的苹果照片、视频，或点「拍张照片」调用系统相机。

## 重建

安装 JDK 11+、Android SDK Platform 35 与 Build Tools 35.0.0。生成上一级 `web/` 的正式推理资产后，在本目录运行：

```sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
python3 build.py "$HOME/Desktop/mygo.apk"
```

可用 `MYGO_BUILD_TOOLS` 和 `MYGO_ANDROID_JAR` 指向自定义 SDK 路径。本机的缓存路径分别是 `~/Library/Caches/mygo-android/bt/android-15` 和 `~/Library/Caches/mygo-android/pf/android-35/android.jar`。构建使用 SDK 自带的 aapt2、d8、zipalign、apksigner，并验证签名和资源对齐。发布签名保存在本用户的 `~/.config/mygo-android/`，更新现有安装时请沿用该密钥。

## 包内资源

应用通过 WebView 的本地请求拦截器读取 `assets/web/`，支持模块、WASM、二进制模型及媒体 Range 请求。清单未申请联网和存储权限。系统文件选择器只将选定项目交给应用；相机得到单张输出照片的临时 URI。安装包在当前设备本地计算结果。

## Android 验收

在 Android 15（API 35，arm64-v8a）模拟器中开启飞行模式，安装签名 APK，冷启动后操作界面。系统 WebView 版本为 124.0.6367.219。测试覆盖以下路径。

| 输入或页面 | 实际输出 |
| --- | --- |
| 正常果照片 | 未见明显腐烂，外观正常；腐烂分数 0.00006 |
| 腐烂果照片 | 疑似烂果；腐烂分数 0.99588 |
| 碰伤果照片 | 未见明显腐烂，提示其他外观缺陷；腐烂分数 0.00039 |
| 公开滚动视频 | 完成 8 个视角的推理，最高腐烂分数 0.06958，出现在 0.83 秒 |
| 系统文件选择器 | 导入 Downloads 的腐烂苹果照片并重新计算，显示疑似烂果 |
| 系统相机 | 在模拟器调用相机、按快门后返回，应用显示新拍的 JPEG |
| 验证结果 | 显示留出照片 ROC AUC 1.000，以及 777 张留出照片的计数 |

包名 `org.mygo.apple`，版本 1.0，最低 API 28。20 个网页、样例和模型资产全部与项目文件逐字节校验一致。SDK 验签及 ZIP 对齐检查通过。手机实体相机的拍摄效果和真实流水线识别效果仍待实测。

界面定稿后，同一签名覆盖安装的最终 APK 在飞行模式复验通过。正常果显示绿色结果，腐烂果显示红色「疑似烂果」，碰伤果显示黄色复核提示。滚动视频显示 8 个视角的判定、最高分画面及时间。验证结果页显示 ROC 曲线和 777 张照片的统计。最终 APK 的 SHA-256 为 `2ee34c2f54417302df39dd85fff6436a268813d5f3313665c3b7436dcf170724`。
