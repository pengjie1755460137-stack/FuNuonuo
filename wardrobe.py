"""Offline FuNuonuo outfits and idle loops. No executable content or path extraction."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import zipfile

from PySide6.QtCore import QBuffer, QIODevice, QSize
from PySide6.QtGui import QImage, QImageReader

SOURCE = 'c81292411b25345ed666ca8ab308f6e347a4634eb10ba30fedf124562b2a3435'
BUDGET = 128 * 1024**2
PIXELS = 368 * 400 * 4
BUILTIN = 'red'
VERSION_RE = r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}'
KEY_RE = r'[a-z][a-z0-9-]{0,31}@' + VERSION_RE
MAX_FILE = 1024**2
MAX_ZIP = 64 * MAX_FILE


class Invalid(ValueError):
    pass


def check(condition, message):
    if not condition:
        raise Invalid(message)


def builtin_manifest(digests):
    return dict(schema=1, character='funuonuo', kind='outfit', id=BUILTIN,
                name='初始红衣', author='EclipsePeng', version='2.0.0', minimum='0.0.7',
                action='A01', title='自然待机', action_version='2.1.0',
                fps=24, loop=True, baseline=371, sha256=digests, source=SOURCE)


def parse(raw, version):
    check(len(raw) <= 32768, '清单过大')
    m = json.loads(raw)
    check(isinstance(m, dict) and m.get('schema') == 1 and m.get('character') == 'funuonuo'
          and m.get('kind') in ('outfit', 'idle'), '仅支持弗糯糯皮肤或待机包')
    for key in ('name', 'author', 'title'):
        val = m.get(key)
        check(isinstance(val, str) and val.isprintable() and val.strip() and len(val) <= 24
              and not any(c in val for c in '<>&'), '资源名称或作者无效')
    for key in ('version', 'minimum', 'action_version'):
        check(re.fullmatch(VERSION_RE, m[key]), '资源版本无效')
    check(tuple(map(int, m['minimum'].split('.'))) <= tuple(map(int, version.split('.'))),
          '需要桌宠 v' + m['minimum'] + ' 或更高版本')
    check(re.fullmatch(r'[a-z][a-z0-9-]{0,31}', m['id']) and
          re.fullmatch(r'A[0-9]{2,3}', m['action']), '资源编号无效')
    check(type(m['fps']) is int and 1 <= m['fps'] <= 60 and m['loop'] is True
          and m['baseline'] == 371, '帧率、循环模式或脚底基准不兼容')
    hashes = m['sha256']
    check(isinstance(hashes, list) and 1 <= len(hashes) <= BUDGET // PIXELS
          and all(isinstance(h, str) and re.fullmatch('[0-9a-f]{64}', h) for h in hashes),
          '帧清单不正确或超过 128 MiB 预算')
    return m


def decode(data, digest, index):
    check(hashlib.sha256(data).hexdigest() == digest, f'第 {index+1} 帧校验失败')
    buf = QBuffer()
    buf.setData(data)
    buf.open(QIODevice.ReadOnly)
    reader = QImageReader(buf, b'webp')
    reader.setAutoDetectImageFormat(False)
    check(reader.size() == QSize(368, 400) and reader.imageCount() == 1,
          f'第 {index+1} 帧需要单帧 368×400 WebP')
    image = reader.read()
    check(not image.isNull() and image.hasAlphaChannel() and image.depth() == 32,
          f'第 {index+1} 帧无法读取透明通道')
    if image.format() != QImage.Format_ARGB32_Premultiplied:
        image.convertTo(QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(2)
    return image


def file_bytes(path, limit=MAX_FILE):
    check(not path.is_symlink() and path.is_file() and path.stat().st_size <= limit,
          '文件缺失或大小异常')
    with path.open('rb') as stream:
        return stream.read(limit+1)


class Library:
    def __init__(self, builtin, root, version):
        self.builtin, self.root, self.version = builtin, root, version
        self._inner_size = None

    def folder(self, key):
        if key == BUILTIN:
            return self.builtin
        check(self.root and re.fullmatch(KEY_RE, key), '资源路径无效')
        folder = self.root / key
        check(not folder.is_symlink(), '资源目录无效')
        return folder

    def info(self, key):
        folder = self.folder(key)
        raw = file_bytes(folder/'manifest.json', 32768)
        if key == BUILTIN:
            legacy = json.loads(raw)
            if isinstance(legacy, dict) and set(legacy) == {'source','sha256'} and legacy['source'] == SOURCE:
                raw = json.dumps(builtin_manifest(legacy['sha256'])).encode()
        m = parse(raw, self.version)
        if key == BUILTIN:
            check(m.get('source') == SOURCE and len(m['sha256']) == 120 and
                  m['fps'] == 24 and m['id'] == BUILTIN, '内置 A01 清单异常')
        else:
            check(key == m['id']+'@'+m['version'], '资源版本与目录不符')
        return m

    def choices(self):
        yield BUILTIN
        if self.root and self.root.is_dir():
            for p in sorted(self.root.iterdir()):
                if re.fullmatch(KEY_RE, p.name) and p.is_dir() and not p.is_symlink():
                    yield p.name

    def read(self, key, verify_only=False, still_only=False):
        m = self.info(key)
        folder = self.folder(key)
        frames = []
        for i, digest in enumerate(m['sha256']):
            image = decode(file_bytes(folder/f'{i:03}.webp'), digest, i)
            if not verify_only:
                frames.append(image)
                if still_only:
                    break
        return m, frames

    def install(self, source):
        check(self.root is not None and source.is_file() and source.stat().st_size <= MAX_ZIP,
              '资源包不可用或超过 64 MiB')
        with zipfile.ZipFile(source) as z:
            items = z.infolist()
            check(len(items) <= 1+BUDGET//PIXELS and
                  sum(i.file_size for i in items) <= MAX_ZIP, '资源包过大')
            for i in items:
                check(i.file_size <= MAX_FILE and i.compress_type in (0, 8)
                      and not i.flag_bits & 1 and not stat.S_ISLNK(i.external_attr >> 16)
                      and i.orig_filename == i.filename, '不支持的压缩包条目')
            check('manifest.json' in z.namelist(), '缺少 manifest.json')
            raw = z.read('manifest.json')
            m = parse(raw, self.version)
            check(m['id'] != BUILTIN, '内置红衣编号不可覆盖')
            expected = {f'{i:03}.webp' for i in range(len(m['sha256']))} | {'manifest.json'}
            check(len(items) == len(expected) and set(z.namelist()) == expected,
                  '存在多余、缺失或重复文件')
            key = m['id']+'@'+m['version']
            target = self.folder(key)
            check(not target.exists(), '该版本已安装，请在列表中选择')
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.stage-', dir=self.root) as tmp:
                stage = Path(tmp)
                (stage/'manifest.json').write_bytes(raw)
                for i, digest in enumerate(m['sha256']):
                    name = f'{i:03}.webp'
                    data = z.read(name)
                    decode(data, digest, i)
                    (stage/name).write_bytes(data)
                stage.rename(target)
            return key, m

    def storage(self):
        def size(path):
            try:
                return sum(p.stat().st_size for p in path.iterdir()
                           if not p.is_symlink() and p.is_file())
            except OSError:
                return 0
        if self._inner_size is None:
            self._inner_size = size(self.builtin) + size(self.builtin.parent/"actions")
        extra = sum(size(self.folder(k)) for k in self.choices() if k != BUILTIN)
        return self._inner_size, extra, sum(size(p) for p in self.stages())

    def stages(self):
        if self.root and self.root.is_dir():
            for p in self.root.iterdir():
                if re.fullmatch(r'\.stage-[a-z0-9_]{8}', p.name) and p.is_dir() and not p.is_symlink():
                    yield p

    def clean(self):
        for p in self.stages():
            if all(f.is_file() and not f.is_symlink() and re.fullmatch(
                    r'manifest\.json|[0-9]{3}\.webp', f.name) for f in p.iterdir()):
                shutil.rmtree(p)

    def preferences(self):
        if self.root:
            try:
                d = json.loads(file_bytes(self.root/'selection.json', 4096))
                if isinstance(d, dict) and isinstance(d.get('key'), str):
                    return d['key'], d.get('enabled') is not False
            except (ValueError, OSError, RecursionError):
                pass
        return BUILTIN, True

    def remember(self, key, enabled):
        if self.root:
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as f:
                f.write(json.dumps(dict(key=key, enabled=enabled)).encode())
            os.replace(f.name, self.root/'selection.json')
