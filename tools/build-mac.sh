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
case "${1:-}" in
    "") .venv/bin/python tools/prepare_idle.py ;;
    --from-runtime) .venv/bin/python -c 'from tools.release_assets import asset_files; print(len(asset_files("work")), "runtime files verified")' ;;
    *) echo "用法 sh tools/build-mac.sh [--from-runtime]" >&2; exit 2 ;;
esac
sh tools/build-native.sh
if [ -z "${1:-}" ]; then
    .venv/bin/python tools/prepare_voices.py
    .venv/bin/python tools/prepare_actions.py
    .venv/bin/python tools/prepare_run.py
fi
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
.venv/bin/python -m PyInstaller --distpath "$dest" --log-level WARN tools/mac.spec
.venv/bin/python tools/archive_mac.py "$version"
