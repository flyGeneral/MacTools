# UsbCaptureCard

游戏采集录制工具:通过采集卡捕获游戏机(如 Switch 2)画面与音频,在 Mac 上完成实时预览、录制。

Game Capture & Recorder: capture video and audio from game consoles via a USB capture card, with real-time preview and recording on Mac.

## 在 MacTools 中启动

本目录是 MacTools 工具箱里的 `capture` 工具,清单见 `tool.toml`。应用名与 bundle id 沿用原来的 `UsbCaptureCard`,以保留系统已授予的摄像头/麦克风权限。

```bash
mactools capture           # 启动:产物不存在时先做 release 构建,之后直接打开
mactools capture build     # 强制重新构建(release)
mactools capture dev       # 开发循环:debug 构建 + 重启
mactools capture dmg       # 打 DMG 到 dist/
```

下面的脚本用法仍然有效,在本目录下直接执行即可。

## Mac 端(Swift / SPM)

见 `Sources/UsbCaptureCard/`。

- 开发调试:`Scripts/run-dev.sh`(构建 + 组 .app + 启动,摄像头权限归属正确)
- 打包发布:`Scripts/make-app.sh release` + `Scripts/make-dmg.sh` → `dist/UsbCaptureCard-x.y.z.dmg`
- 功能:格式选择(1080p60 优先)、音频监听(音量/静音)、MP4 录制、热插拔、窗口置顶

## 硬件注意事项

- Switch 2 需在主机设置中把 TV 输出设为 **1080p** 才能采到 60fps(输出 4K 时卡只能 4K30)
- MS2130 类 4K 卡:USB3 口可能只暴露 YUYV,USB2 口通常只有 MJPG;Mac 端已做格式自适应
