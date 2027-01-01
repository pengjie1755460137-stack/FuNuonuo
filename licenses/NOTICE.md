# 第三方组件

此目录随应用与源码快照提供。以下许可适用于各自的第三方组件。角色、动画、语音和作品标识的权利归相应权利人所有。

| 组件 | 用途及许可 | 来源 |
| --- | --- | --- |
| CPython 3.14.8（正式版）/ CPython 3.12.16（兼容版） | 解释器与标准库，见 [CPython.txt](CPython.txt) | [Python](https://www.python.org/downloads/source/) |
| Qt 6.12.1、PySide6 Essentials 6.12.1、Shiboken6 6.12.1（正式版）；Qt 6.9.3、PySide6 Essentials 6.9.3、Shiboken6 6.9.3（兼容版） | 图形界面与绑定，动态加载。使用开源版本，参见 [LGPL 3.0](LGPL-3.0-only.txt) 和 [GPL 3.0](GPL-3.0-only.txt) | [Qt 源码归档](https://download.qt.io/archive/qt/) · [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| OpenSSL 3.5.9（正式版）/ OpenSSL 3.5.10（兼容版） | HTTPS，见 [Apache 2.0](OpenSSL.txt) | [OpenSSL](https://github.com/openssl/openssl/) |
| Zstandard 1.5.7 | 压缩库，见 [BSD](Zstandard.txt) | [zstd](https://github.com/facebook/zstd/tree/v1.5.7) |
| PyInstaller 6.22.3 | 引导程序与打包工具，见 [PyInstaller.txt](PyInstaller.txt) 中的分发例外 | [PyInstaller](https://github.com/pyinstaller/pyinstaller) |
| Pillow 13.0.0 | 素材预处理与构建工具，见 [Pillow.txt](Pillow.txt) | [Pillow](https://github.com/python-pillow/Pillow) |

Qt、PySide6 与 Shiboken6 由 The Qt Company Ltd. 及其贡献者提供。应用动态加载这些组件，源码快照含构建脚本。可以按相应许可修改、替换这些库，并为调试这些修改进行逆向工程。在 macOS 上变更程序包内的库会影响原签名，可用源码快照和替换后的依赖在本地重新构建。安装版本见源码中的 `requirements-macos-arm64.lock`（正式版）与 `requirements-macos-compat-arm64.lock`（兼容版）。详见 [Qt for Python 许可说明](https://doc.qt.io/qtforpython-6/licenses.html)。

OpenSSL 由 OpenSSL Project 及贡献者提供。组件不提供超出相应许可证约定的担保。
