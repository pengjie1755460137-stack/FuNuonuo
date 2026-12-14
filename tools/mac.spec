from pathlib import Path

root = Path(SPECPATH).parent
portrait = 'local/角色基准/01_弗糯糯红衣'
a = Analysis([str(root/'funuonuo.py')],
             datas=[(str(root/portrait/'正面.png'), portrait),
                    (str(root/'work/idle'), 'idle')])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='弗糯糯', console=False)
coll = COLLECT(exe, a.binaries, a.datas, name='弗糯糯')
app = BUNDLE(coll, name='弗糯糯.app', bundle_identifier='local.funuonuo.pet',
             version='0.0.3', info_plist={'CFBundleVersion': '0.0.3'})
