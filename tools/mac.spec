from pathlib import Path
import re
import sys

root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
from tools.release_assets import datas
from tools.make_icon import build
version = re.search(r'^VERSION = "([0-9.]+)"', (root/'funuonuo.py').read_text(), re.M)[1]
media = datas(root/'work')
icon = build(root/'work')
a = Analysis([str(root/'funuonuo.py')],
             binaries=[(str(root/"work/voice.dylib"), "."), (str(root/"work/glass.dylib"), "."), (str(root/"work/landing.dylib"), "."), (str(root/"work/pang.dylib"), ".")],
             datas=media + [(str(root/'CHANGELOG.md'), '.'),
                            (str(root/'licenses/NOTICE.md'), 'licenses')] +
                   [(str(root/'licenses'/name), 'licenses') for name in (
                       'CPython.txt', 'PyInstaller.txt', 'Pillow.txt', 'OpenSSL.txt',
                       'Zstandard.txt', 'LGPL-3.0-only.txt', 'GPL-3.0-only.txt')])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='弗糯糯', console=False)
coll = COLLECT(exe, a.binaries, a.datas, name='弗糯糯')
app = BUNDLE(coll, name='弗糯糯.app', bundle_identifier='local.funuonuo.pet',
             version=version, icon=str(icon),
             info_plist={'CFBundleVersion': version, 'LSMinimumSystemVersion': '26.0',
                         'CFBundleDisplayName': '弗糯糯'})
