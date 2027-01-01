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


# Keep production notes, personal paths and material identifiers out of exported text.
PRIVATE = re.compile(r'/(?:Users|private/var|var/folders)/|jimeng\.jianying\.com/ai-tool/'
                     r'|\bnode_(?!modules\b)[a-z0-9]{6,}\b|(?:resource|project)Id\s*[:=]'
                     r'|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\bgh[pousr]_[a-z0-9]{24,}', re.I)


def check_source(name, data):
    if name.endswith('.png'):
        if not data.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError(f'截图格式异常 {name}')
    elif PRIVATE.search(data.decode('utf-8')):
        raise ValueError(f'源码包含本机路径、私有素材标识或密钥，请检查 {name}')


def source_paths(root):
    names = (root/'tools/source-files.txt').read_text().splitlines()
    if len(set(names)) != len(names):
        raise ValueError('源码清单重复')
    for path in sorted((root/'docs/版本记录').glob('v*.md')):
        if re.fullmatch(r'v\d+\.\d+\.\d+\.md', path.name):
            names.append(path.relative_to(root).as_posix())
    for name in names:
        file = root/name
        if (not name or Path(name).is_absolute() or '..' in Path(name).parts or
                Path(name).parts[0] in ('work','local','releases','dist','HANDOFF.md') or
                file.resolve() != file or not file.is_file()):
            raise ValueError(f'源码路径异常或缺少文件 {name}')
        yield name


def sources(target, version):
    tree = HISTORICAL.get(version)
    if tree:
        run("git", "archive", "--format=zip", "--output", target, tree)
    else:
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            for name in source_paths(ROOT):
                data = (ROOT/name).read_bytes()
                check_source(name, data)
                z.writestr(name, data)
    with zipfile.ZipFile(target) as z:
        if z.testzip() or f'VERSION = "{version}"' not in z.read("funuonuo.py").decode():
            raise ValueError("源码版本或完整性不符")
    return f"本地 Git 树 {tree}，按版本号匹配，未证明与旧二进制逐字节可复现" if tree else "打包时项目源码快照"


def check_macho(app, max_minos=None):
    """Verify every Mach-O in the bundle is ARM64 and (optionally) within max_minos."""
    for p in sorted(app.rglob('*')):
        if not p.is_file() or p.is_symlink():
            continue
        if p.read_bytes()[:4] not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe',
                                      b'\xbe\xba\xfe\xca', b'\xfe\xed\xfa\xcf'):
            continue
        out_h = subprocess.check_output(['otool', '-hv', str(p)], text=True, stderr=subprocess.DEVNULL)
        if 'ARM64' not in out_h or 'ARM64E' in out_h:
            raise ValueError(f'Mach-O 架构不符合 Apple Silicon 通用要求：{p.relative_to(app)}')
        if max_minos is not None:
            out_l = subprocess.check_output(['otool', '-arch', 'arm64', '-l', str(p)], text=True, stderr=subprocess.DEVNULL)
            for line in out_l.splitlines():
                s = line.strip()
                if s.startswith('minos '):
                    ver = tuple(int(x) for x in s.split()[1].split('.')[:2])
                    if ver > max_minos:
                        raise ValueError(f'兼容版二进制最低系统版本超限：{p.relative_to(app)} minos={s.split()[1]}')


def write_sums(folder):
    with (folder/'SHA256SUMS').open('w') as sums:
        for file in sorted(folder.iterdir()):
            if file.name != 'SHA256SUMS' and file.is_file():
                with file.open('rb') as stream:
                    print(hashlib.file_digest(stream, 'sha256').hexdigest(), file.name, sep='  ', file=sums)


def verify_package(package, tag, version, tmp):
    sys.path.insert(0, str(ROOT))
    from snapshots import extract
    from updates import LIMIT, sha
    from tools.release_assets import asset_files
    if package.stat().st_size > LIMIT:
        raise ValueError('安装包大小不符合内置更新要求')
    restored = Path(tmp)/'restore'
    restored.mkdir()
    tested = extract(package, tag, sha(package), restored)
    resources = tested/'Contents/Resources'
    approved = asset_files(ROOT/'work')
    received = asset_files(resources, packaged=True)
    if any(sha(p) != sha(received[key]) for key, p in approved.items()):
        raise ValueError('安装包中的资源与构建时不一致')
    included = set(received.values())
    for name in ('actions', 'voices', 'idle', 'run', 'work'):
        unexpected = [p for p in (resources/name).rglob('*') if p.is_file()
                      and p not in included]
        if unexpected:
            raise ValueError(f'发现未登记的资源 {unexpected[0].name}')
    if (resources/'CHANGELOG.md').read_bytes() != (ROOT/'CHANGELOG.md').read_bytes():
        raise ValueError('更新日志不一致')
    return tested


def release_body(tag, notes, origin):
    return (
        notes.rstrip() + '\n\n'
        '## 下载选择（macOS · Apple Silicon M1–M5，不支持 Intel）\n\n'
        '正式版与向下兼容版**独立构建、互不合并不降质**，请先点击左上角  →「关于本机」确认系统版本：\n\n'
        '| 通道 | 适用系统 | 附件文件名 | 说明 |\n'
        '| --- | --- | --- | --- |\n'
        f'| **正式版（推荐）** | **macOS 26.0 及以上** | `FuNuonuo-{tag}-macOS-arm64.zip` | 原生 Qt 6.12 + macOS 26 液态玻璃，以最高质量为主 |\n'
        f'| **向下兼容版** | **macOS 12.0 – 15.x** | `FuNuonuo-{tag}-macOS-compat-arm64.zip` | 适配 Monterey / Ventura / Sonoma / Sequoia，内置更新器自动跟踪兼容通道 |\n'
        f'| **源码与校验** | 开发者重建 / 完整性核验 | `FuNuonuo-{tag}-source.zip`、`SHA256SUMS` | 源码来源：{origin}（不含角色素材） |\n\n'
        '> Windows 工程独立维护，本 Release 仅包含 macOS 双轨安装包。\n\n'
        '## 安装与首次打开（未公证应用放行指引）\n\n'
        '1. 下载对应通道的 ZIP 并核验完整性：`shasum -a 256 -c SHA256SUMS`。\n'
        '2. 解压后将「弗糯糯.app」拖入「应用程序」文件夹。\n'
        '3. 应用使用本地临时签名（未经过 Apple 公证），首次从浏览器下载解压后若被 macOS Gatekeeper 拦截：\n'
        '   - **提示「无法验证开发者」**：打开「系统设置 → 隐私与安全性」，在底部安全性栏目点击「仍要打开」。\n'
        '   - **提示「已损坏，无法打开」**：在终端执行下方命令清除下载隔离属性后再双击启动：\n'
        '     ```sh\n'
        '     xattr -cr /Applications/弗糯糯.app\n'
        '     ```\n\n'
        '## 许可与二创声明\n\n'
        '- 本项目原创源码按仓库根目录 `LICENSE`（MIT）开源，第三方运行组件许可见 `licenses/NOTICE.md`。\n'
        '- 应用包内含以《鸣潮》角色「弗洛洛」为原型的非官方二创形象、动画与语音素材，版权归库洛游戏及相应权利人所有，仅供免费非商用同人交流体验，严禁任何商业用途。\n'
    )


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
        if version in HISTORICAL:
            restored = Path(tmp)/'restore'
            run('ditto','-x','-k',package,restored)
            run('codesign','--verify','--deep','--strict',restored/app.name)
        else:
            if info.get('CFBundleVersion') != version:
                raise ValueError('版本号不符合内置更新要求')
            verify_package(package, tag, version, tmp)
        (stage/'说明.md').write_text(release_body(tag, notes, origin))
        write_sums(stage)
        stage.rename(dest)
        print(f"{tag} 归档已通过解压及签名检查", flush=True)


def archive_compat(version):
    os.chdir(ROOT)
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError("需要 x.y.z 版本号")
    tag = 'v'+version
    dest = ROOT/'releases'/tag
    if not dest.is_dir():
        raise FileNotFoundError(f"未找到正式版归档目录 releases/{tag}，请先构建正式版")
    package_final = dest/f"FuNuonuo-{tag}-macOS-compat-arm64.zip"
    if package_final.exists():
        raise FileExistsError(f"{package_final.name} 已存在，禁止覆盖")
    app = ROOT/'dist'/f'{tag}-compat'/'弗糯糯.app'
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    if (info.get('CFBundleShortVersionString') != version or info.get('CFBundleVersion') != version
            or info.get('FNNVariant') != 'compat' or info.get('LSMinimumSystemVersion') != '12.0'):
        raise ValueError('兼容版 Info.plist 元数据不符')
    run('codesign', '--verify', '--deep', '--strict', app)
    check_macho(app, max_minos=(12, 0))
    (ROOT/'work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
        staged_zip = Path(tmp)/package_final.name
        run('ditto', '-c', '-k', '--norsrc', '--keepParent', app, staged_zip)
        tested = verify_package(staged_zip, tag, version, tmp)
        check_macho(tested, max_minos=(12, 0))
        staged_zip.rename(package_final)
    write_sums(dest)
    print(f"{tag} 兼容版（macOS 12.0–15.x）归档已通过解压、签名与 minos<=12.0 检查", flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--compat':
        archive_compat(sys.argv[2])
    else:
        archive(sys.argv[1])
