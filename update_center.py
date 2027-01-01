"""Offline-first update state. I/O runs on a separate worker from animation."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
import sys
import time
from threading import Event
from urllib.error import HTTPError, URLError

from PySide6.QtCore import QObject, QTimer, Signal
from snapshots import Backups, read_json, atomic_json
from updates import (Release, asset_filename, bundled, current_variant,
                     discover, ordered, number, transfer, UpdateError, Paused)

WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='updates')
DEFAULTS = dict(startup=False, interval=0, auto=False, notify=True, preview=False,
                skip='', later=0, backup=True)


class Center(QObject):
    changed = Signal()
    prepared = Signal(object)
    notice = Signal(str)

    def __init__(self, pet, profile, version, schedule=False):
        super().__init__(pet)
        self.pet = pet
        self.profile = profile
        self.tag = 'v'+version
        bundle = Path(sys.executable).parents[2] if getattr(sys,'frozen',False) else None
        self.backups = Backups(profile, bundle, self.tag)
        self.home = self.backups.home
        self.downloads = self.home/'downloads'
        self.options = DEFAULTS.copy()
        saved = read_json(self.home/'options.json')
        if isinstance(saved,dict):
            self.options.update({k:v for k,v in saved.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])})
        variant = current_variant()
        base = bundled(variant)
        self.rows = base
        self.source = ('内置公开记录' if base else
                       ('兼容通道（macOS 12–15）' if variant == 'compat' else '内置公开记录'))
        self.checked = 0
        try:
            cache = read_json(self.home/'cache.json',{})
            if cache.get('variant', 'main') == variant:
                raw_rows = [Release(**r) for r in cache['items']]
                rows = ordered([r for r in raw_rows
                                if r.filename == asset_filename(r.tag, variant)])
                if rows and type(cache.get('checked')) is int and 0<cache['checked']<=time.time()+3600:
                    self.checked = cache['checked']
                    self.rows = ordered(base + rows)
                    self.source = '上次检查与内置记录' if base else '上次检查记录'
        except (ValueError, KeyError, TypeError, UpdateError):
            pass
        self.job = self.transfer_item = self.ready = None
        self.stop = Event()
        self.cancelled = False
        self.progress = None
        self.message = ''
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.tick)
        self.period = QTimer(self)
        self.period.timeout.connect(self.due)
        self.last_attempt = 0
        if schedule:
            self.period.start(900000)
            QTimer.singleShot(3500, self.at_start)

    def at_start(self):
        if self.options['startup']:
            self.check(True)
        else:
            self.due()

    def due(self):
        if self.options['later'] and time.time() >= self.options['later'] and not self.job:
            item = self.candidate()
            if self.options['notify'] and item and self.options['skip'] != item.tag:
                self.notice.emit('已到提醒时间，可查看 '+item.tag+' 的更新。')
            self.set_options(later=0)
        days = self.options['interval']
        if days in (1,3,7,30) and time.time()-self.checked >= days*86400 and time.time()-self.last_attempt >= 3600:
            self.check(True)

    def visible(self):
        return [r for r in self.rows if not r.preview or self.options['preview']]

    def candidate(self):
        rows = self.visible()
        if rows and number(rows[0].tag) > number(self.tag):
            return rows[0]

    def summary(self):
        rows = self.visible()
        if not rows:
            return '暂无匹配的公开版本'
        latest = rows[0].tag
        if self.candidate():
            return '发现新版 '+latest + (' · 已跳过' if self.options['skip']==latest else '')
        if self.tag == latest:
            return '与公开版本一致'
        return '当前版本领先公开版 '+latest

    def set_options(self, **kwargs):
        options = self.options | kwargs
        try:
            atomic_json(self.home/'options.json', options)
            self.options = options
        except OSError:
            self.message = '偏好保存失败，请检查目录权限'
        self.changed.emit()

    def submit(self, kind, fn, *args):
        if self.job:
            return
        self.stop.clear()
        self.cancelled = False
        self.progress = None
        self.message = ''
        self.job = kind, WORKER.submit(fn, *args)
        self.poll.start(160)
        self.changed.emit()

    def check(self, auto=False):
        if not self.job:
            self.last_attempt = time.time()
            self.submit('定时检查' if auto else '检查更新', discover, current_variant())

    def download(self, release):
        if self.job:
            return
        self.transfer_item = release
        self.submit('下载', transfer, release, self.downloads, self.stop, self.set_progress)

    def set_progress(self, size, total, speed):
        self.progress = size, total, speed

    def pause(self, cancel=False):
        if self.job and self.job[0]=='下载':
            self.cancelled = cancel
            self.stop.set()

    def backup(self):
        if not self.job:
            self.pet.settings.save()
            self.submit('备份', self.backups.create)

    def stage(self, release):
        if self.job:
            return
        self.pet.settings.save()
        automatic = self.options['backup']
        def prepare():
            import shutil
            package = self.downloads/release.filename
            try:
                result = self.backups.prepare(package, release.tag, release.digest)
            except UpdateError:
                from updates import sha
                if package.is_file() and not package.is_symlink() and sha(package)!=release.digest:
                    package.rename(package.with_suffix('.damaged-'+str(time.time_ns())))
                raise
            try:
                if automatic:
                    self.backups.create()
            except Exception:
                shutil.rmtree(result.parent,ignore_errors=True)
                raise
            return result, None
        self.submit('准备安装', prepare)

    def tick(self):
        kind, future = self.job
        if not future.done():
            if kind == '下载':
                self.changed.emit()
            return
        self.poll.stop()
        self.job = None
        try:
            value = future.result()
            if kind in ('检查更新','定时检查'):
                self.rows, self.source = value
                self.checked = int(time.time())
                atomic_json(self.home/'cache.json', dict(
                    variant=current_variant(), checked=self.checked,
                    items=[asdict(r) for r in self.rows]))
                self.message = '检查完成 · '+self.source
                candidate = self.candidate()
                if candidate and candidate.tag != self.options['skip'] and time.time() >= self.options['later']:
                    if self.options['notify'] and kind=='定时检查':
                        self.notice.emit('可更新至 '+candidate.tag+'，请打开「更新与版本」查看。')
                    if self.options['auto']:
                        self.download(candidate)
            elif kind == '下载':
                self.message = self.transfer_item.tag+' 已通过 SHA-256 校验，点「准备安装」继续'
            elif kind == '备份':
                self.message = '已备份当前应用和设置 · '+value['date']
            elif kind in ('恢复','准备安装'):
                self.message = '应用已解压并通过校验，请在访达中完成安装'
                self.ready = value
                self.prepared.emit(value)
        except Paused:
            self.message = '已暂停，选择同一版本可继续下载'
        except UpdateError as e:
            self.message = str(e)
        except HTTPError as e:
            self.message = f'GitHub 暂时不可用（{e.code}），请稍后重试'
        except (URLError, TimeoutError, ConnectionError):
            self.message = '网络连接失败，已保留本地记录和下载进度'
        except OSError:
            self.message = '读写失败，请检查目录权限和可用空间'
        except Exception as e:
            self.message = kind+'失败，未替换应用。请检查文件或重试。'
            import logging
            logging.getLogger('pet').warning('更新 %s %s',kind,type(e).__name__)
        if kind=='下载' and self.cancelled:
            try:
                (self.downloads/self.transfer_item.filename).with_suffix('.zip.part').unlink(missing_ok=True)
                self.message = '下载已结束，已清除未完成的文件'
            except OSError:
                self.message = '临时文件未能清除'
        self.changed.emit()
