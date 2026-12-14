set -eu
mkdir -p work
export PYINSTALLER_CONFIG_DIR="$PWD/work/pyi"
.venv/bin/python tools/prepare_idle.py
.venv/bin/python -m PyInstaller --distpath dist/v0.0.2 --log-level WARN tools/mac.spec
codesign --verify --deep --strict dist/v0.0.2/弗糯糯.app
