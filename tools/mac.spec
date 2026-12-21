from pathlib import Path
import re
import sys

root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
from click_voice import NORMAL, PROTEST
version = re.search(r'^VERSION = "([0-9.]+)"', (root/'funuonuo.py').read_text(), re.M)[1]
portrait = 'work/red'
a = Analysis([str(root/'funuonuo.py')],
             binaries=[(str(root/"work/voice.dylib"), "."), (str(root/"work/glass.dylib"), "."), (str(root/"work/landing.dylib"), "."), (str(root/"work/pang.dylib"), ".")],
             datas=[(str(root/"work/voices"/(key+".wav")), "voices") for key in NORMAL + PROTEST] + [(str(root/'CHANGELOG.md'), '.'), (str(root/portrait/'正面.png'), portrait),
                    (str(root/'work/characters/phoebe.jpg'), 'work/characters'),
                    (str(root/'work/characters/pang.png'), 'work/characters'),
                    (str(root/'work/characters/pang_side.png'), 'work/characters'),
                    (str(root/'work/idle'), 'idle'), (str(root/'work/actions'), 'actions'),
                    (str(root/'work/run'), 'run')])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='弗糯糯', console=False)
coll = COLLECT(exe, a.binaries, a.datas, name='弗糯糯')
app = BUNDLE(coll, name='弗糯糯.app', bundle_identifier='local.funuonuo.pet',
             version=version, info_plist={'CFBundleVersion': version})
