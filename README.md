<div align="center">

# 弗糯糯 · FuNuonuo

**macOS · Apple Silicon**　/　Python + PySide6　/　v0.0.4 体验版

[下载 v0.0.4](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.4/FuNuonuo-v0.0.4-macOS-arm64.zip)　 · 　[全部版本](https://github.com/pengjie1755460137-stack/FuNuonuo/releases)　 · 　[反馈问题](https://github.com/pengjie1755460137-stack/FuNuonuo/issues)

</div>

<!-- 项目介绍由主理人填写 -->

## 选择版本

每个版本都能单独运行。想让角色安静地待在桌面上，可以选 v0.0.2。需要记住大小和位置，建议选 v0.0.4。

| 版本 | 主题 | 本版变化 | Mac 应用 |
| --- | --- | --- | --- |
| [v0.0.4](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.4) | 窗口与偏好 | 加入七档缩放、置顶开关、菜单栏和重启记忆 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.4/FuNuonuo-v0.0.4-macOS-arm64.zip) |
| [v0.0.3](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.3) | 基础交互 | 加入点击音符、拖起落地和透明区穿透 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.3/FuNuonuo-v0.0.3-macOS-arm64.zip) |
| [v0.0.2](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.2) | 自然待机 | 加入呼吸和眨眼，5 秒循环 | [下载 ZIP · 41.0 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.2/FuNuonuo-v0.0.2-macOS-arm64.zip) |
| [v0.0.1](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.1) | 静态桌宠 | 透明窗口、拖动、复位和退出 | [下载 ZIP · 30.8 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.1/FuNuonuo-v0.0.1-macOS-arm64.zip) |

## 安装与使用

1. 下载对应版本的 **macOS-arm64.zip**。解压后将「弗糯糯」拖入「应用程序」。安装包已包含运行环境。
2. 打开应用，默认显示在主屏右下角。应用使用本地临时签名，未经过 Apple 公证。下载后可对照版本页的 SHA-256 核验文件。
3. 切换版本前退出正在运行的应用。需要保留多个版本时，请分目录存放。

| 操作 | v0.0.4 的效果 |
| --- | --- |
| 轻点角色 | 弹出音符 |
| 按住拖动 | 移动角色，松手后保存位置 |
| 点击透明区域 | 操作下方窗口 |
| 右键角色或打开菜单栏图标 | 设置大小、切换置顶、找回角色或退出 |

设置保存在 `~/Library/Application Support/弗糯糯/window.json`。目前在 Apple Silicon Mac 上测试，Windows 与 Linux 暂无安装包。

## 开发

[从源码运行](docs/开发指南.md) · [技术路线](docs/技术路线.md) · [版本记录](docs/历史版本.md) · [测试与验收](docs/v0.0.3交互说明.md)

应用包包含运行所需的角色图和动画。源码包不含角色原画工程、制作过程文件或本机配置。
