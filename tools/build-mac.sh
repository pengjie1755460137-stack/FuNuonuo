set -eu
.venv/bin/python -m PyInstaller --windowed --onedir --name 弗糯糯 --specpath work --workpath build --distpath dist/v0.0.1 --osx-bundle-identifier local.funuonuo.pet --add-data "$PWD/local/角色基准/01_弗糯糯红衣/正面.png:local/角色基准/01_弗糯糯红衣" --log-level WARN funuonuo.py
