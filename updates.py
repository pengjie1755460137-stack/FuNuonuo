"""Anonymous, GitHub-only release discovery and resumable transfers."""
from dataclasses import dataclass
import hashlib
import html
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import ssl
import sys
import time
import urllib.request as net
from urllib.error import HTTPError
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

REPO = 'pengjie1755460137-stack/FuNuonuo'
SITE = 'https://github.com/'+REPO
API = 'https://api.github.com/repos/'+REPO+'/releases'
LIMIT = 1024*1024**2
TAG = r'v(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})'
# Public releases with independently checked local hashes. Never include private builds.
PINNED = {
    'v0.0.1': ('初代静态桌宠', 30767067, '243d27dd7f9cd2b438e51dd4c08f7c6f42b63c78df5dec33c33a37f74292c1c6'),
    'v0.0.2': ('自然待机', 40972602, '2fb163cd9c569f531585f265614ea736a57301c9e0e2576f212fc01c8e0d6403'),
    'v0.0.3': ('基础交互', 41117909, '3f8ea6bda0ff9732443c53686d57ec99cba633c8fde7e2358ab7eec48647f445'),
    'v0.0.4': ('窗口与偏好', 41127746, 'b93ec9f9a22cebbbbd3521042bf76ceb120dcfd4abf22a0ba4e0066f973a0a61'),
    'v0.0.8': ('更新与版本管理', 42009882, 'a16e985070503ca717639321ccb980e20924e7e4d83f2107c15156a06243e490'),
    'v0.0.14': ('互动动作与点击语音', 69763877, '587fb598e7bd905a254a59a9d86655040485d7e100c78079405bbbce9dd89339'),
    'v0.0.40': ('三套形象与吃薯片重做', 189964341, 'd0006f33d10811445fc0d3f1bd2409f9508bcb0e4fa7a4e70adba326beafba09'),
    'v0.0.47': ('胖糯糯毛绒手臂重做', 193386894, '3c6af40aa6884c03c3ef872c8deb0a34b07ce1218138b5aefec0fc98ee4f1dd5'),
}
# Compat (macOS 12-15) public releases with independently checked local hashes.
PINNED_COMPAT = {}
# Use GitHub's published_at (UTC), as in from_api.
PUBLISHED = {'v0.0.14': '2026-12-15', 'v0.0.40': '2026-12-19', 'v0.0.47': '2026-12-21'}


def _pinned_for(variant):
    return PINNED_COMPAT if variant == 'compat' else PINNED


class UpdateError(Exception):
    pass


class Paused(UpdateError):
    pass


def require(ok, reason):
    if not ok:
        raise UpdateError(reason)


def number(tag):
    match = isinstance(tag, str) and re.fullmatch(TAG, tag)
    require(match, '版本号格式无效')
    return tuple(map(int, match.groups()))


def current_variant():
    """Return 'compat' when running from the macOS 12–15 compatibility bundle."""
    if getattr(sys, 'frozen', False):
        try:
            info = plistlib.loads((Path(sys.executable).parents[1]/'Info.plist').read_bytes())
            if info.get('FNNVariant') == 'compat':
                return 'compat'
        except (OSError, ValueError, plistlib.InvalidFileException, IndexError):
            pass
    return 'main'


def asset_filename(tag, variant='main'):
    suffix = 'macOS-compat-arm64.zip' if variant == 'compat' else 'macOS-arm64.zip'
    return f'FuNuonuo-{tag}-{suffix}'


@dataclass(frozen=True)
class Release:
    tag: str
    title: str
    date: str
    notes: str
    size: int
    digest: str
    preview: bool = False
    asset_name: str = ''

    def __post_init__(self):
        number(self.tag)
        require(all(isinstance(s, str) for s in (self.title, self.date, self.notes, self.digest, self.asset_name))
                and type(self.preview) is bool, '版本记录格式无效')
        allowed = ('', asset_filename(self.tag, 'main'), asset_filename(self.tag, 'compat'))
        require(self.asset_name in allowed, '安装包文件名与版本不符')
        require(type(self.size) is int and 0 < self.size <= LIMIT and
                re.fullmatch('[0-9a-f]{64}', self.digest), '缺少可信的文件大小或校验值')
        if self.tag in PINNED and self.filename == asset_filename(self.tag, 'main'):
            require(PINNED[self.tag][1:] == (self.size, self.digest), '历史附件与归档不一致')
        if self.tag in PINNED_COMPAT and self.filename == asset_filename(self.tag, 'compat'):
            require(PINNED_COMPAT[self.tag][1:] == (self.size, self.digest), '历史附件与归档不一致')

    @property
    def filename(self):
        return self.asset_name or asset_filename(self.tag, 'main')

    @property
    def url(self):
        return f'{SITE}/releases/download/{self.tag}/{self.filename}'


def bundled(variant=None):
    chosen = current_variant() if variant is None else variant
    table = _pinned_for(chosen)
    return [Release(t, n, PUBLISHED.get(t, '2026-12-14'), n, size, h,
                    False, '' if chosen == 'main' else asset_filename(t, chosen))
            for t, (n, size, h) in reversed(table.items())]


def ordered(rows):
    return sorted({r.tag:r for r in rows}.values(), key=lambda r:number(r.tag), reverse=True)


class Redirect(net.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        dest = urlsplit(url)
        require(dest.scheme == 'https' and dest.netloc in
                ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')
                and (req.full_url.startswith(SITE+'/releases/download/') or
                     urlsplit(req.full_url).hostname == dest.hostname), '拒绝非官方附件跳转')
        return super().redirect_request(req, fp, code, msg, headers, url)


def request(url, offset=0):
    require(url.startswith((API+'?', SITE+'/releases/')) or url == SITE+'/releases.atom',
            '仅允许项目 GitHub 仓库')
    ca = '/etc/ssl/cert.pem'
    context = ssl.create_default_context(cafile=ca if Path(ca).is_file() else None)
    opener = net.build_opener(Redirect(), net.HTTPSHandler(context=context))
    headers = {'User-Agent':'FuNuonuo-Desktop', 'Accept-Encoding':'identity'}
    if offset:
        headers['Range'] = f'bytes={offset}-'
    return opener.open(net.Request(url, headers=headers), timeout=15)


def read_small(url):
    with request(url) as stream:
        data = stream.read(2_000_001)
        require(len(data) <= 2_000_000, '版本清单过大')
        return data.decode('utf-8')


def from_api(rows, variant=None):
    chosen = current_variant() if variant is None else variant
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('assets'), list):
            continue
        t = row.get('tag_name','')
        if row.get('draft') or not isinstance(t, str) or not re.fullmatch(TAG, t):
            continue
        wanted = asset_filename(t, chosen)
        for a in row.get('assets', []):
            if not isinstance(a, dict) or a.get('name') != wanted:
                continue
            if type(a.get('size')) is not int or not 0 < a['size'] <= LIMIT:
                continue
            digest = (a.get('digest') or '').removeprefix('sha256:')
            pinned = _pinned_for(chosen)
            if not digest and t in pinned:
                digest = pinned[t][2]
            if not digest:
                continue
            release = Release(t, row.get('name') or t, (row.get('published_at') or '')[:10],
                              (row.get('body') or '')[:5000], a['size'], digest,
                              bool(row.get('prerelease')), '' if chosen == 'main' else wanted)
            require(a['browser_download_url'] == release.url, '附件地址与项目不符')
            yield release


def feed(variant=None):
    # Only previously verified releases are eligible via Atom. It lacks the
    # prerelease flag, exact file size and digest needed for new releases.
    chosen = current_variant() if variant is None else variant
    table = _pinned_for(chosen)
    if not table:
        require(False, 'GitHub 请求受限，暂无法校验 Mac 兼容版更新，请稍后重试'
                if chosen == 'compat' else '未取得公开版本')
    doc = ET.fromstring(read_small(SITE+'/releases.atom'))
    rows = []
    unknown = False
    for entry in doc.findall('{*}entry'):
        node = entry.find('{*}link')
        if node is None:
            continue
        link = node.get('href', '')
        t = link.split('/')[-1]
        if link != SITE+'/releases/tag/'+t or not re.fullmatch(TAG, t):
            continue
        if t not in table:
            unknown = True
            continue
        notes = html.unescape(re.sub('<[^>]*>', '', entry.findtext('{*}content','')))
        asset_name = '' if chosen == 'main' else asset_filename(t, chosen)
        rows.append(Release(t, entry.findtext('{*}title',t), entry.findtext('{*}updated','')[:10],
                            notes[:5000], table[t][1], table[t][2], False, asset_name))
    require(rows, '未取得可校验的 Mac 兼容版' if chosen == 'compat' else '未取得公开版本')
    return ordered(rows), ('订阅有未核验版本，稍后重试' if unknown else 'GitHub 订阅 · 本地校验值')


_limited_until = 0


def discover(variant=None):
    global _limited_until
    chosen = current_variant() if variant is None else variant
    if time.time() < _limited_until:
        return feed(chosen)
    rows = []
    try:
        for page in range(1, 101):
            result = json.loads(read_small(f'{API}?per_page=100&page={page}'))
            require(isinstance(result, list), '版本清单无效')
            rows.extend(from_api(result, chosen))
            if len(result) < 100:
                break
    except HTTPError as e:
        if e.code not in (403,429):
            raise
        if e.code==429 or e.headers.get('X-RateLimit-Remaining') == '0':
            reset = e.headers.get('X-RateLimit-Reset','')
            _limited_until = int(reset) if reset.isdigit() else time.time()+60
        return feed(chosen)
    require(rows, '未找到可校验的 Mac 兼容版' if chosen == 'compat' else '未找到可校验的 Mac 版本')
    return ordered(rows), 'GitHub Releases'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def transfer(release, folder, stop, progress, fetch=request):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/release.filename
    part = target.with_suffix('.zip.part')
    require(not part.is_symlink() and not target.is_symlink(), '下载目录存在异常链接')
    total = release.size
    if target.exists():
        if target.stat().st_size == total and sha(target) == release.digest:
            return target
        raise UpdateError('已有文件与发布记录不符，请先从更新目录移走该文件')
    size = part.stat().st_size if part.exists() else 0
    require(size <= total, '临时文件异常，请取消后重新下载')
    require(shutil.disk_usage(folder).free >= total-size+10_000_000, '磁盘空间不足')
    if size < total:
        with fetch(release.url, size) as stream:
            if size:
                require(stream.status == 206 and
                        stream.headers.get('Content-Range') == f'bytes {size}-{total-1}/{total}',
                        '服务器未续传，已保留进度。取消后可从头下载。')
            else:
                require(stream.status == 200, '下载请求失败')
            length = stream.headers.get('Content-Length')
            require(length is None or int(length) == total-size, '附件大小与发布信息不符')
            start, base = time.monotonic(), size
            with part.open('ab') as f:
                while size < total:
                    if stop.is_set():
                        raise Paused('已暂停，进度已保留')
                    block = stream.read(min(131072, total-size))
                    require(block, '连接中断，可继续下载')
                    f.write(block)
                    size += len(block)
                    progress(size, total, (size-base)/max(.1,time.monotonic()-start))
    if sha(part) != release.digest:
        part.unlink()
        raise UpdateError('SHA-256 不匹配，已丢弃损坏文件')
    os.replace(part, target)
    return target
