# 弗糯糯 · FuNuonuo

一款以预制动画为核心的独立桌宠。以白龙的陪伴和交互体验为参考，从零编写。当前版本 v0.0.1 为静态桌面原型。

首发目标为 macOS 与 Windows。先在 Mac 上验证透明窗口、拖动和动画衔接，再做 Windows 实机验收。基础互动离线可用。

- [技术路线与首版验收](docs/技术路线.md)
- [Mac 开发工具与流量预算](docs/下载清单.md)

代码、角色素材和第三方依赖分开管理。公开前确认各自的发布条件。私人素材放在本机 local/ 下。

[初始红衣版角色形象基准](docs/角色形象.md)

[第一阶段开发计划与动作素材清单](docs/第一阶段开发计划.md)

## v0.0.1 本地试用

在 Mac 上打开 dist/v0.0.1/弗糯糯.app。左键拖动，右键复位或退出。当前保持置顶，未接入动画、透明区域点击穿透和位置记忆。Windows 尚未实测。

从源码运行需安装 requirements.txt 并在 local/角色基准/01_弗糯糯红衣/ 放置正面.png。打包另需 requirements-build.txt。应用包包含本地角色图，仅供本机试用。

```sh
.venv/bin/python funuonuo.py
.venv/bin/python -m unittest discover -s tests -v
sh tools/build-mac.sh
```

[A01 自然待机提示词](docs/A01-自然待机提示词.md)
