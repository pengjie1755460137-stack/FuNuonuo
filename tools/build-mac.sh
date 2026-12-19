set -eu
cd "$(dirname "$0")/.."
mkdir -p work
export PYINSTALLER_CONFIG_DIR="$PWD/work/pyi"
version=$(.venv/bin/python -c 'from funuonuo import VERSION; print(VERSION)')
dest="dist/v$version"
if [ -e "releases/v$version" ] || [ -e "$dest" ]; then
    echo "v$version 已有构建或备份，停止以免覆盖。请使用新版本号。" >&2
    exit 1
fi
test -s "docs/版本记录/v$version.md" || { echo "请先写本版说明" >&2; exit 1; }
.venv/bin/python tools/prepare_idle.py
clang++ -std=c++17 -O3 -dynamiclib tools/landing.cpp -o work/landing.dylib
clang++ -std=c++17 -O3 -dynamiclib tools/pang.cpp -o work/pang.dylib
clang -O2 -dynamiclib -fobjc-arc -framework AppKit -framework QuartzCore tools/glass.m -o work/glass.dylib
clang -O2 -dynamiclib -fobjc-arc -framework AVFoundation -framework Foundation tools/voice.m -o work/voice.dylib
.venv/bin/python tools/prepare_voices.py
.venv/bin/python tools/prepare_actions.py
.venv/bin/python tools/prepare_run.py
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
.venv/bin/python -m PyInstaller --distpath "$dest" --log-level WARN tools/mac.spec
.venv/bin/python tools/archive_mac.py "$version"
