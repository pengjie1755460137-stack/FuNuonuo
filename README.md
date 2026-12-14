# 弗糯糯 · FuNuonuo

一款以预制动画为核心的独立桌宠。以白龙的陪伴和交互体验为参考，从零编写。当前体验版 v0.0.4 加入窗口偏好和重启恢复。

首发目标为 macOS 与 Windows。先在 Mac 上验证透明窗口、拖动和动画衔接，再做 Windows 实机验收。基础互动离线可用。

- [技术路线与首版验收](docs/技术路线.md)
- [Mac 开发工具与流量预算](docs/下载清单.md)

代码、角色素材和第三方依赖分开管理。公开前确认各自的发布条件。私人素材放在本机 local/ 下。

[初始红衣版角色形象基准](docs/角色形象.md)

[第一阶段开发计划与动作素材清单](docs/第一阶段开发计划.md)

## v0.0.4 本地试用

在 Mac 上打开 dist/v0.0.4/弗糯糯.app。轻点角色触发音符，左键拖动，右键复位或退出。Mac 版透明区可穿透，右键或菜单栏调整大小、切换置顶及找回角色。设置自动保存。Windows 尚未实测。

从源码运行需安装 requirements.txt 并在 local/角色基准/01_弗糯糯红衣/ 放置正面.png。运行 tools/prepare_idle.py 从已验收的本地 A01 v1.0 准备播放缓存，缺少缓存时显示静态正面图。打包另需 requirements-build.txt。应用包包含本地角色图，仅供本机试用。

```sh
.venv/bin/python funuonuo.py
.venv/bin/python -m unittest discover -s tests -v

# 新版本打包并自动归档，已有版本会拒绝覆盖
sh tools/build-mac.sh
```

[A01 自然待机提示词](docs/A01-自然待机提示词.md)

## A01 验证

在 Mac 上运行以下命令启动打包后的自测实例。普通双击不会触发自测。检测仅截取自身窗口，完成后自动退出。像素对比工具适用于本机 2 倍屏幕。

```sh
open -n -W dist/v0.0.4/弗糯糯.app --args --verify-a01
cat "$HOME/Library/Application Support/弗糯糯/A01-check/report.json"
.venv/bin/python tools/verify_display.py
```

[v0.0.2 验收](docs/v0.0.2验收.md)

[v0.0.3 交互与验证](docs/v0.0.3交互说明.md)

[v0.0.4 窗口设置](docs/版本记录/v0.0.4.md) · [历史版本和备份](docs/历史版本.md)
