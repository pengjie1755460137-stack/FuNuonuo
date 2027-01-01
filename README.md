# 弗糯糯桌宠（FuNuonuo）

弗糯糯是以《鸣潮》角色「弗洛洛」为原型制作的非官方 macOS 桌宠。内置**原版红衣**与**胖糯糯 3D 毛绒**双皮肤，支持**自由切装（墨镜 + 手持彼岸花指挥棒独立叠戴）**、17 项一体化表现动作（含**扔雪球击屏**与**挥舞彼岸花法杖**）、视线跟随、自主走动与左右侧跑/旋风腿、摸头与双档生气语音互动。下载即含完整运行环境，可完全离线陪伴。

[下载正式版 v0.1.0（macOS 26.0+）](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-arm64.zip)　·　[下载兼容版 v0.1.0（macOS 12–15）](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-compat-arm64.zip)　·　[全部版本](https://github.com/pengjie1755460137-stack/FuNuonuo/releases)　·　[反馈问题](https://github.com/pengjie1755460137-stack/FuNuonuo/issues)

## 效果预览

| 原版红衣 · 墨镜 + 手持指挥棒 | 胖糯糯 · 3D 墨镜 + 手持指挥棒 | 互动动作 · 挥舞彼岸花法杖 | 互动动作 · 扔雪球 |
| :---: | :---: | :---: | :---: |
| <img src="assets/showcase_red.png" width="160" alt="原版红衣配饰"> | <img src="assets/showcase_pang.png" width="160" alt="胖糯糯配饰"> | <img src="assets/showcase_conduct.png" width="160" alt="挥舞彼岸花法杖"> | <img src="assets/showcase_snow.png" width="160" alt="胖糯糯扔雪球"> |

<p align="center">
  <img src="assets/showcase_panel.png" width="640" alt="皮肤、配饰与动作库设置面板">
</p>

## 下载指南（v0.1.0 第一版正式版 · macOS Apple Silicon M1–M5）

正式版与向下兼容版**独立构建、互不合并不降质**，不支持 Intel 芯片 Mac。请先点击屏幕左上角  →「关于本机」确认系统版本后下载对应版本：

### macOS（Apple Silicon）

- **正式版（推荐 · macOS 26.0 及以上）**
  - [Apple M 系列芯片 · 正式版（macOS 26.0+）](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-arm64.zip)（`FuNuonuo-v0.1.0-macOS-arm64.zip` · 原生 Qt 6.12 + macOS 26 液态玻璃，以最高质量为主）
- **向下兼容版（仅 macOS 12.0 – 15.x 未升级用户使用）**
  - [Apple M 系列芯片 · 兼容版（macOS 12.0 – 15.x）](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-compat-arm64.zip)（`FuNuonuo-v0.1.0-macOS-compat-arm64.zip` · 适配 Monterey / Ventura / Sonoma / Sequoia，内置更新器自动跟踪兼容通道）

> 本版详情见 [v0.1.0 发布说明](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.1.0) 与 [版本记录](docs/版本记录/v0.1.0.md)。实测主机环境为 macOS 26.5（Apple Silicon），兼容版全部二进制已静态验证 `minos ≤ 12.0`。Windows 工程单独维护，当前公开下载仅含 Mac 版。

## 安装与首次打开（Gatekeeper 放行指引）

1. 下载对应通道的 **ZIP**，可选对照 Release 页面的 `SHA256SUMS` 校验完整性：`shasum -a 256 -c SHA256SUMS`。
2. 解压后将「弗糯糯.app」拖入「应用程序」文件夹，双击即可启动（默认出现在主屏右下角）。
3. **关于首次打开被系统拦截**：本应用使用本地临时签名，未经过 Apple 公证。从浏览器下载解压后若被 macOS Gatekeeper 拦截，可按以下任一方式放行：
   - 若提示「**无法验证开发者**」：打开「系统设置 → 隐私与安全性」，滑到底部安全性区域点击「**仍要打开**」。
   - 若提示「**已损坏，无法打开**」：打开「终端」执行以下命令清除浏览器下载隔离标记后再打开：
     ```sh
     xattr -cr /Applications/弗糯糯.app
     ```
4. 切换版本前先退出正在运行的桌宠；需要同时保留多个版本时请分目录存放。菲比啾比自 `v0.0.59` 起归档，旧配置会自动平滑回到弗糯糯。

## 交互说明

| 操作 | 效果 |
| --- | --- |
| 轻点角色 | 播放挥手等点击回应并发出语音，连击可触发「气鼓鼓 / 超生气」双档抗议 |
| 左右轻抚头顶 | 触发「摸头眯眼享受」互动 |
| 按住拖动 / 快速横移 | 拖起悬空轻晃、落地回弹，或触发左右侧跑与旋风腿；松手自动记忆位置 |
| 点击透明区域 | 穿透操作下方窗口；开启鼠标穿透时可右键点击角色实心区域恢复操作 |
| 右键角色或菜单栏图标 | 切换皮肤与自由叠装配饰（墨镜 / 手持指挥棒）、播放 17 项手动动作、调节自主走动/视线跟随/节能模式、检查更新或复位到右下角 |

设置与备份保存在 `~/Library/Application Support/弗糯糯/`。自动检查更新和自动下载默认关闭。

## 历史版本

各版本均可单独安装，无需按顺序升级。完整更新明细见 [CHANGELOG.md](CHANGELOG.md) 与 [历史版本记录](docs/历史版本.md)。

| 版本 | 主题 | 本版变化 | Mac 应用 |
| --- | --- | --- | --- |
| [v0.1.0](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.1.0) | 第一版正式版 | 汇总 v0.0.48–v0.1.0：双皮肤自由切装（墨镜 + 手持指挥棒防穿模）、17 项一体化动作（含扔雪球击屏与重制挥棒）、自主走动、视线跟随与双轨兼容分发 | [正式版](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-arm64.zip) · [兼容版](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.1.0/FuNuonuo-v0.1.0-macOS-compat-arm64.zip) |
| [v0.0.47](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.47) | 胖糯糯毛绒手臂重做 | 汇总 v0.0.41–v0.0.47 更新 | [下载 ZIP · 约 184 MiB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.47/FuNuonuo-v0.0.47-macOS-arm64.zip) |
| [v0.0.40](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.40) | 三套形象与吃薯片重做 | 汇总 v0.0.15–v0.0.40 更新 | [下载 ZIP · 约 181 MiB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.40/FuNuonuo-v0.0.40-macOS-arm64.zip) |
| [v0.0.14](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.14) | 互动动作与点击语音 | 汇总 v0.0.9–v0.0.14 更新 | [下载 ZIP · 约 70 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.14/FuNuonuo-v0.0.14-macOS-arm64.zip) |
| [v0.0.8](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.8) | 设置、装扮与更新 | 合并 v0.0.5–v0.0.8 更新 | [下载 ZIP · 约 42 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.8/FuNuonuo-v0.0.8-macOS-arm64.zip) |
| [v0.0.4](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.4) | 窗口与偏好 | 加入七档缩放、置顶开关、菜单栏和重启记忆 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.4/FuNuonuo-v0.0.4-macOS-arm64.zip) |
| [v0.0.3](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.3) | 基础交互 | 加入点击音符、拖起落地和透明区穿透 | [下载 ZIP · 41.1 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.3/FuNuonuo-v0.0.3-macOS-arm64.zip) |
| [v0.0.2](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.2) | 自然待机 | 加入呼吸和眨眼，5 秒循环 | [下载 ZIP · 41.0 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.2/FuNuonuo-v0.0.2-macOS-arm64.zip) |
| [v0.0.1](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/tag/v0.0.1) | 静态桌宠 | 透明窗口、拖动、复位和退出 | [下载 ZIP · 30.8 MB](https://github.com/pengjie1755460137-stack/FuNuonuo/releases/download/v0.0.1/FuNuonuo-v0.0.1-macOS-arm64.zip) |

## 开发与许可

项目使用 Python、PySide6（Qt Widgets）与本地 C++/Objective-C 加速模块开发。应用包内含角色图和动画，源码快照不含原始素材工程；完整重建步骤见 [开发指南](docs/开发指南.md)。

- **源码许可**：本项目原创代码采用 [MIT License](LICENSE) 开源；内置第三方运行组件许可见 [第三方组件](licenses/NOTICE.md)。
- **二创声明**：角色「弗洛洛」及相关二创形象、动画与语音素材版权归《鸣潮》官方（库洛游戏）及相应权利人所有，仅作免费非商用同人交流，不包含在 MIT 代码许可范围内。

[开发指南](docs/开发指南.md) · [开源许可](LICENSE) · [第三方组件](licenses/NOTICE.md) · [技术路线](docs/技术路线.md) · [版本记录](docs/历史版本.md)

项目灵感来自 [白龙桌宠](https://github.com/Kki1ds/codex-bailong-desktop-pet)。
