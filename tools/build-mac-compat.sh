set -eu
cd "$(dirname "$0")/.."
mkdir -p work/compat-native
export PYINSTALLER_CONFIG_DIR="$PWD/work/pyi-compat"
if [ ! -x .venv-compat/bin/python ]; then
    echo "缺少独立兼容环境 .venv-compat（Python 3.12 + PySide6 6.9.3），请先创建。" >&2
    exit 1
fi
version=$(.venv-compat/bin/python -c 'from funuonuo import VERSION; print(VERSION)')
dest="dist/v$version-compat"
if [ -e "$dest" ] || [ -e "releases/v$version/FuNuonuo-v$version-macOS-compat-arm64.zip" ]; then
    echo "v$version 兼容版已有构建或归档，停止以免覆盖。" >&2
    exit 1
fi
test -d "releases/v$version" || { echo "请先用 sh tools/build-mac.sh 构建正式版 releases/v$version" >&2; exit 1; }
.venv-compat/bin/python -c 'from tools.release_assets import asset_files; print(len(asset_files("work")), "runtime files verified")'
clang++ -std=c++17 -O3 -mmacosx-version-min=12.0 -dynamiclib tools/landing.cpp -o work/compat-native/landing.dylib
clang++ -std=c++17 -O3 -mmacosx-version-min=12.0 -dynamiclib tools/pang.cpp -o work/compat-native/pang.dylib
clang -O2 -mmacosx-version-min=12.0 -dynamiclib -fobjc-arc -framework AppKit -framework QuartzCore tools/glass.m -o work/compat-native/glass.dylib
clang -O2 -mmacosx-version-min=12.0 -dynamiclib -fobjc-arc -framework AVFoundation -framework Foundation tools/voice.m -o work/compat-native/voice.dylib
QT_QPA_PLATFORM=offscreen .venv-compat/bin/python -m unittest discover -s tests
.venv-compat/bin/python -m PyInstaller --workpath build/compat --distpath "$dest" --log-level WARN tools/mac-compat.spec
.venv-compat/bin/python tools/archive_mac.py --compat "$version"
