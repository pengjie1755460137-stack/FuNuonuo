# 弗糯糯桌宠（FuNuonuo）

弗糯糯是以《鸣潮》角色弗洛洛为原型制作的非官方 macOS 桌宠。角色待机时会呼吸、眨眼，点击会挥手并发出语音回应，按住可以拖动。

[下载 macOS 版 v0.0.40](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.40/FuNuonuo-v0.0.40-macOS-arm64.zip)　 · 　[全部版本](https://github.com/pengjie1755460137-stack/FuNuonuo/releases)　 · 　[反馈问题](https://github.com/pengjie1755460137-stack/FuNuonuo/issues)

当前为 v0.0.40 体验版，仅提供 Apple 芯片 Mac 安装包（约 181 MiB）。应用可离线运行，无需另装 Python。

## 本版更新

v0.0.40 汇总 v0.0.15–v0.0.40：新增菲比啾比与胖糯糯形象、拖动跟跑与贴边、待机与互动动作，并重做吃薯片动画、改善点击语音。详见[发布说明](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.40)。

## 运行截图

| 待机 | 眨眼 | 点击 | 拖动 |
| --- | --- | --- | --- |
| <img src="assets/portrait.png" width="140" alt="待机"> | <img src="assets/blink.png" width="140" alt="眨眼"> | <img src="assets/tap.png" width="140" alt="点击音符"> | <img src="assets/held.png" width="140" alt="拖动"> |

## 安装与使用

1. 下载对应版本的 **macOS-arm64.zip**。解压后将「弗糯糯」拖入「应用程序」。安装包已包含运行环境。
2. 首次打开应用，默认显示在主屏右下角。应用使用本地临时签名，未经过 Apple 公证。下载后可对照版本页的 SHA-256 核验文件。
3. 切换版本前退出正在运行的应用。需要保留多个版本时，请分目录存放。

| 操作 | 效果 |
| --- | --- |
| 轻点角色 | 挥手并发出语音回应，连击可切换语气 |
| 按住拖动 | 移动角色，松手后保存位置 |
| 点击透明区域 | 操作下方窗口 |
| 右键角色或打开菜单栏图标 | 打开设置、装扮与动作、更新与版本，或找回角色 |

设置保存在 `~/Library/Application Support/弗糯糯/`。目前在 Apple Silicon Mac 上测试，Windows 与 Linux 暂无安装包。

如果找不到角色，点击菜单栏中的弗糯糯图标，选择「回到主屏右下角」。

## 历史版本

各版本均可单独安装，无需按顺序升级。

| 版本 | 主题 | 本版变化 | Mac 应用 |
| --- | --- | --- | --- |
| [v0.0.40](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.40) | 三套形象与吃薯片重做 | 汇总 v0.0.15–v0.0.40 更新 | [下载 ZIP · 约 181 MiB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.40/FuNuonuo-v0.0.40-macOS-arm64.zip) |
| [v0.0.14](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.14) | 互动动作与点击语音 | 汇总 v0.0.9–v0.0.14 更新 | [下载 ZIP · 约 70 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.14/FuNuonuo-v0.0.14-macOS-arm64.zip) |
| [v0.0.8](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.8) | 设置、装扮与更新 | 合并 v0.0.5–v0.0.8 更新 | [下载 ZIP · 约 42 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.8/FuNuonuo-v0.0.8-macOS-arm64.zip) |
| [v0.0.4](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.4) | 窗口与偏好 | 加入七档缩放、置顶开关、菜单栏和重启记忆 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.4/FuNuonuo-v0.0.4-macOS-arm64.zip) |
| [v0.0.3](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.3) | 基础交互 | 加入点击音符、拖起落地和透明区穿透 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.3/FuNuonuo-v0.0.3-macOS-arm64.zip) |
| [v0.0.2](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.2) | 自然待机 | 加入呼吸和眨眼，5 秒循环 | [下载 ZIP · 41.0 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.2/FuNuonuo-v0.0.2-macOS-arm64.zip) |
| [v0.0.1](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.1) | 静态桌宠 | 透明窗口、拖动、复位和退出 | [下载 ZIP · 30.8 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.1/FuNuonuo-v0.0.1-macOS-arm64.zip) |

v0.0.1 在 Finder 中显示为 0.0.0，归档保留了当时的原包。

## 开发计划

本人第一次做桌宠并且第一次接触发布GitHub项目，没有什么经验很多做的不太好，请见谅。

接下来会先完善桌宠的基础功能，再增加待机动作和互动。每个小版本都会保留独立的应用包和对应源码，方便回退。

项目使用 Python 和 PySide6 开发。应用包内含角色图和动画，源码不包含原始素材工程。

[开发指南](docs/开发指南.md) · [技术路线](docs/技术路线.md) · [版本记录](docs/历史版本.md)

项目灵感来自 [白龙桌宠](https://github.com/Kki1ds/codex-bailong-desktop-pet)。
