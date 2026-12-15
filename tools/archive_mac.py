"""Archive a local macOS build without overwriting an existing release."""
from pathlib import Path
import hashlib
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = {
    "0.0.1": "9a7ec4f3dd86b4bef34bb433e772b59d7da6d6a7",
    "0.0.2": "6ff7419d70cc35634daf41b5daa6559215b4aa2a",
    "0.0.3": "005d7d78f94fb760962f09b49f323688932005da",
}


def run(*args):
    subprocess.run(args, check=True)


def sources(target, version):
    tree = HISTORICAL.get(version)
    if tree:
        run("git", "archive", "--format=zip", "--output", target, tree)
    else:
        patterns = ("*.py", "README.md", ".gitignore", "requirements*.txt", "requirements*.lock",
                    "assets/portrait.png", "assets/blink.png", "assets/tap.png", "assets/held.png",
                    "CHANGELOG.md", "tests/*.py", "tests/*.mjs", "tools/*.cpp", "tools/*.m", "tools/*.py", "tools/*.spec", "tools/*.sh",
                    "tools/*.mjs", "docs/**/*.md")
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            for pattern in patterns:
                for file in sorted(ROOT.glob(pattern)):
                    if not file.is_symlink() and file.is_file():
                        z.write(file, file.relative_to(ROOT))
    with zipfile.ZipFile(target) as z:
        if z.testzip() or f'VERSION = "{version}"' not in z.read("funuonuo.py").decode():
            raise ValueError("源码版本或完整性不符")
    return f"本地 Git 树 {tree}，按版本号匹配，未证明与旧二进制逐字节可复现" if tree else "打包时项目源码快照"


def archive(version):
    os.chdir(ROOT)
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError("需要 x.y.z 版本号")
    tag = 'v'+version
    dest = ROOT/'releases'/tag
    if dest.exists():
        raise FileExistsError(f"{tag} 已归档，禁止覆盖")
    notes = (ROOT/f'docs/版本记录/{tag}.md').read_text()
    app = ROOT/'dist'/tag/'弗糯糯.app'
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    if info['CFBundleShortVersionString'] != ('0.0.0' if version=='0.0.1' else version):
        raise ValueError('应用版本不符')
    run('codesign','--verify','--deep','--strict',app)
    dest.parent.mkdir(exist_ok=True)
    (ROOT/'work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
        stage = Path(tmp)/tag
        stage.mkdir()
        prefix = f"FuNuonuo-{tag}"
        origin = sources(stage/f'{prefix}-source.zip', version)
        package = stage/f'{prefix}-macOS-arm64.zip'
        run('ditto','-c','-k','--norsrc','--keepParent',app,package)
        restored = Path(tmp)/'restore'
        run('ditto','-x','-k',package,restored)
        run('codesign','--verify','--deep','--strict',restored/app.name)
        (stage/'说明.md').write_text(notes+'\n源码来源为'+origin+'。源码不含私人角色素材。应用包含角色素材，仅限本地试用。\n')
        with (stage/'SHA256SUMS').open('w') as sums:
            for file in sorted(stage.iterdir()):
                if file.name != 'SHA256SUMS':
                    with file.open('rb') as stream:
                        print(hashlib.file_digest(stream,'sha256').hexdigest(),file.name,sep='  ',file=sums)
        stage.rename(dest)
        print(f"{tag} 归档已通过解压及签名检查", flush=True)


if __name__ == '__main__':
    archive(sys.argv[1])
