"""Local one-slot rollback. Never replace a live application."""
import json
import os
from pathlib import Path
import plistlib
import posixpath
import shutil
import stat
import subprocess
import tempfile
import zipfile

from updates import require, sha, number, UpdateError

APP = '弗糯糯.app'
PROFILE = ('window.json','window-v2.json','wardrobe/selection.json','wardrobe/character.json',
           'wardrobe/appearance.json','wardrobe/idle_mode.json','wardrobe/accessories.json',
           'updates/options.json','performance.json')
BUNDLE_ID = 'local.funuonuo.pet'
MAX_EXTRACT_SIZE = 2 * 1024**3
MAX_EXTRACT_FILES = 30000


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(f.name, path)


def read_json(path, default=None):
    try:
        return json.loads(path.read_text('utf8'))
    except (OSError, ValueError, RecursionError):
        return default


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.PIPE, timeout=150)


def validate_bundle(bundle, tag):
    number(tag)
    info = plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
    expected = '0.0.0' if tag == 'v0.0.1' else tag[1:]
    require(info.get('CFBundleIdentifier') == BUNDLE_ID and
            info.get('CFBundleShortVersionString') == expected and
            info.get('CFBundleExecutable') == '弗糯糯', '应用身份或版本不匹配')
    with (bundle/'Contents/MacOS/弗糯糯').open('rb') as stream:
        require(stream.read(8) == bytes.fromhex('cffaedfe0c000001'), '仅支持 Apple Silicon 安装包')
    run('/usr/bin/codesign','--verify','--deep','--strict',bundle)


def extract(package, tag, digest, dest):
    require(sha(package) == digest, '安装包校验失败，请重新下载')
    with zipfile.ZipFile(package, metadata_encoding='utf-8') as z:
        files = z.infolist()
        size = sum(i.file_size for i in files)
        require(0 < size < MAX_EXTRACT_SIZE and len(files) < MAX_EXTRACT_FILES, '安装包大小异常')
        require(shutil.disk_usage(dest).free > size+16_000_000, '解压空间不足')
        links = set()
        names = set()
        for item in files:
            name = item.filename.rstrip('/')
            require(name.split('/')[0] == APP and not any(
                seg in ('','..','.') for seg in name.split('/')) and name not in names
                and ':' not in name and '\\' not in name, '安装包目录结构异常')
            names.add(name)
            if stat.S_ISLNK(item.external_attr>>16):
                require(item.file_size < 4096, '链接过长')
                target = z.read(item).decode()
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                require(resolved.startswith(APP+'/') and ':' not in target, '应用链接超出目录')
                links.add(name)
        for name in names:
            require(not any(p.as_posix() in links for p in Path(name).parents), '安装包包含链接写入')
    run('/usr/bin/ditto','-x','-k',package,dest)
    app = dest/APP
    require(not app.is_symlink(), '应用路径异常')
    for item in app.rglob('*'):
        if item.is_symlink():
            require(item.resolve().is_relative_to(app.resolve()), '链接超出应用目录')
    validate_bundle(app,tag)
    return app


def snapshot(profile):
    values = {}
    for rel in PROFILE:
        path = profile/rel
        if path.exists():
            value = read_json(path)
            require(isinstance(value,dict), '设置文件异常，未覆盖旧备份')
            values[rel] = value
    return values


def restore_settings(profile, values):
    require(isinstance(values,dict) and all(k in PROFILE and isinstance(v,dict)
            for k,v in values.items()), '备份设置不兼容')
    old = snapshot(profile)
    written = []
    try:
        for k,v in values.items():
            atomic_json(profile/k, v)
            written.append(k)
    except OSError:
        for k in written:
            if k in old:
                atomic_json(profile/k,old[k])
            else:
                (profile/k).unlink(missing_ok=True)
        raise


class Backups:
    def __init__(self, profile, bundle, tag):
        self.profile, self.bundle, self.tag = profile, bundle, tag
        self.home = profile/'updates'
        self.current = self.home/'backup'
        self.previous = self.home/'.previous'
        if self.previous.is_dir() and not self.current.exists():
            self.previous.rename(self.current)

    def info(self):
        record = read_json(self.current/'record.json')
        if (isinstance(record,dict) and isinstance(record.get('tag'),str)
                and isinstance(record.get('date'),str) and type(record.get('size')) is int
                and isinstance(record.get('values'),dict) and isinstance(record.get('digest'),str)):
            try:
                number(record['tag'])
                return record
            except UpdateError:
                pass
        return None

    def create(self):
        require(self.bundle and self.bundle.is_dir(), '请使用独立 Mac 应用创建备份')
        validate_bundle(self.bundle, self.tag)
        self.home.mkdir(parents=True, exist_ok=True)
        # The old slot stays in place until both the ZIP and its verified
        # extraction exist. Count regular files once per path, never follow links.
        size = sum(p.stat().st_size for p in self.bundle.rglob('*')
                   if not p.is_symlink() and p.is_file())
        needed = 2 * size + 32 * 1024**2
        require(shutil.disk_usage(self.home).free >= needed,
                f'备份空间不足，请至少留出 {(needed + 1024**2 - 1) // 1024**2} MiB')
        with tempfile.TemporaryDirectory(dir=self.home) as tmp:
            folder = Path(tmp)/'backup'
            folder.mkdir()
            archive = folder/'application.zip'
            run('/usr/bin/ditto','-c','-k','--norsrc','--keepParent',self.bundle,archive)
            digest = sha(archive)
            dest = Path(tmp)/'test'
            dest.mkdir()
            extract(archive,self.tag,digest,dest)
            from datetime import datetime
            record = dict(tag=self.tag, date=datetime.now().strftime('%Y-%m-%d %H:%M'),
                          size=archive.stat().st_size, digest=digest, values=snapshot(self.profile))
            atomic_json(folder/'record.json',record)
            if self.previous.exists():
                require(self.info() and (self.previous/'record.json').is_file(), '请检查备份目录')
                shutil.rmtree(self.previous)
            if self.current.exists():
                require(self.info() is not None, '旧备份记录异常，已保留')
                self.current.rename(self.previous)
            try:
                folder.rename(self.current)
            except OSError:
                if self.previous.exists():
                    self.previous.rename(self.current)
                raise
            if self.previous.exists():
                shutil.rmtree(self.previous)
            return record

    def prepare(self, package, tag, digest):
        self.home.mkdir(parents=True,exist_ok=True)
        number(tag)
        dest = Path(tempfile.mkdtemp(prefix=tag+'-', dir=self.home))
        try:
            return extract(package,tag,digest,dest)
        except Exception:
            shutil.rmtree(dest,ignore_errors=True)
            raise

    def restore(self):
        record = self.info()
        require(record is not None,'没有可用备份')
        app = self.prepare(self.current/'application.zip',record['tag'],record['digest'])
        return app, record['values']
