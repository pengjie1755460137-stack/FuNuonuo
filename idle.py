"""One decoded loop shared by the desktop and an independent settings preview."""
from concurrent.futures import ThreadPoolExecutor
from functools import cached_property
import logging
from pathlib import Path
import sys

from PySide6.QtCore import QElapsedTimer, QObject, QTimer, Qt, Signal
from PySide6.QtGui import QPixmap, QImageReader
from actions import Actions
import characters
from wardrobe import BUILTIN, Library, SOURCE, Invalid, builtin_manifest

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'idle' if getattr(sys, 'frozen', False) else ROOT / 'work/idle'
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='outfit')
log = logging.getLogger('pet')


def pixmaps(images):
    # Release each CPU image as its display pixmap takes over.
    result = []
    while images:
        result.append(QPixmap.fromImage(images.pop()))
    result.reverse()
    return result


def load_frames(folder):
    try:
        return pixmaps(Library(folder, None, '0.0.7').read(BUILTIN)[1])
    except Exception:
        return []


class Idle(QObject):
    changed = Signal()
    preview_frame = Signal(QPixmap)

    def __init__(self, pet, folder, root=None, version='0.0.7'):
        super().__init__(pet)
        self.pet = pet
        self.original = self.still = pet.picture
        # Initialize image plugins on the GUI thread before worker decoding.
        QImageReader.supportedImageFormats()
        self.library = Library(folder, root, version)
        self.character = characters.current(root)
        self.appearance = characters.appearance(root)
        self.key, self.enabled = self.library.preferences()
        self.meta = builtin_manifest([])
        self.frames = []
        self.plush = None
        self.plush_failed = False
        self.plush_eating = False
        self.message = ''
        self.failed = False
        self.job = None
        self.previewing = False
        self.clock = QElapsedTimer()
        self.preview_clock = QElapsedTimer()
        self.slot = -1
        self.actions = Actions(self, Path(folder).parent/'actions')
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.ready = QTimer(self)
        self.ready.setSingleShot(True)
        self.ready.timeout.connect(self.begin)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.finish)
        self.release = QTimer(self)
        self.release.setSingleShot(True)
        self.release.timeout.connect(self.trim)
        self.sample = QTimer(self)
        self.sample.timeout.connect(self.preview_tick)
        if not self.is_nuonuo and self.phoebe.isNull():
            self.character = characters.NUONUO
            self.message = '菲比啾比图片不可用，已显示弗糯糯'
        if self.is_nuonuo and self.appearance == characters.PANG and self.pang.isNull():
            self.appearance = characters.ORIGINAL
            self.message = '胖糯糯图片不可用，已显示原版'
        if not self.uses_outfit:
            self.still = self.pet.picture = self.pang if self.is_nuonuo else self.phoebe
        elif not self.enabled and self.key == BUILTIN:
            try:
                self.meta = self.library.info(BUILTIN)
            except Exception:
                self.failed = True
                self.message = '内置待机清单异常，使用静态图'

    @property
    def is_nuonuo(self):
        return self.character == characters.NUONUO

    @property
    def is_pang(self):
        return self.is_nuonuo and self.appearance == characters.PANG

    @property
    def uses_outfit(self):
        return self.is_nuonuo and self.appearance == characters.ORIGINAL

    def plush_running(self):
        return bool(self.is_pang and self.plush and not self.plush_failed and self.timer.isActive())

    def active_fps(self):
        if self.is_pang:
            import pang_motion
            return pang_motion.FPS
        return self.meta['fps']

    def ensure_plush(self):
        if self.plush is not None:
            return self.plush
        if self.plush_failed or self.pang.isNull():
            return None
        try:
            import pang_motion
            self.plush = pang_motion.Plush(self.pang)
            return self.plush
        except Exception as error:
            log.warning('胖糯糯动态不可用 %s', type(error).__name__)
            self.plush_failed = True
            self.message = '胖糯糯动态不可用，已使用静态图'
            self.changed.emit()
            return None

    def note_interaction(self):
        if self.is_pang and self.plush and not self.plush_failed:
            self.plush.timeline.defer(self.clock.nsecsElapsed() / 1_000_000_000)

    def cancel_plush_snack(self):
        if self.is_pang and self.plush and not self.plush_failed:
            was_eating = self.plush_eating
            self.plush.timeline.cancel_snack(self.clock.nsecsElapsed() / 1_000_000_000)
            self.plush_eating = False
            if was_eating:
                self.changed.emit()

    @cached_property
    def pang(self):
        return characters.pang_portrait()

    @cached_property
    def phoebe(self):
        return characters.phoebe_portrait()

    def select_character(self, character):
        if self.job or character not in characters.NAMES:
            return False
        if character == self.character:
            return True
        if character == characters.PHOEBE and self.phoebe.isNull():
            self.message = '菲比啾比图片不可用'
            self.changed.emit()
            return False
        appearance = self.appearance
        if character == characters.NUONUO and appearance == characters.PANG and self.pang.isNull():
            appearance = characters.ORIGINAL
        return self._switch(character, appearance)

    def select_appearance(self, appearance):
        if self.job or not self.is_nuonuo or appearance not in characters.APPEARANCES:
            return False
        if appearance == self.appearance:
            return True
        if appearance == characters.PANG and self.pang.isNull():
            self.message = '胖糯糯图片不可用'
            self.changed.emit()
            return False
        return self._switch(self.character, appearance)

    def _switch(self, character, appearance):
        # Both selectors wait for any outstanding outfit load. Drop the
        # current gesture and frames before the new portrait becomes visible.
        changing_person = character != self.character
        self.pet.cancel_gesture()
        self.pet.voice.reset()
        self.stop_preview()
        self.clear()
        self.character = character
        self.appearance = appearance
        self.plush = None
        self.plush_failed = False
        self.plush_eating = False
        self.failed = False
        self.message = ''
        try:
            if changing_person:
                characters.remember(self.library.root, character)
            else:
                characters.remember_appearance(self.library.root, appearance)
        except OSError:
            self.message = '选择未能保存，仅本次有效'
        if self.uses_outfit:
            self.restore_outfit()
        else:
            self.still = self.pet.picture = self.pang if self.is_nuonuo else self.phoebe
            if self.is_pang and self.pet.isVisible():
                self.start()
            self.pet.update()
            self.changed.emit()
        return True

    def save(self):
        try:
            self.library.remember(self.key, self.enabled)
        except OSError:
            self.message = '偏好保存失败，仅本次有效'

    def submit(self, kind, fn, *args):
        if self.job or not self.uses_outfit:
            return
        self.job = kind, POOL.submit(fn, *args)
        self.poll.start(25)
        self.changed.emit()

    def finish(self):
        kind, future = self.job
        if not future.done():
            return
        self.poll.stop()
        self.job = None
        try:
            value = future.result()
        except Exception as error:
            why = str(error) if isinstance(error, Invalid) else '文件缺失或格式异常'
            log.warning('资源 %s %s %s', kind, type(error).__name__, why)
            if kind in ('load', 'check'):
                self.fallback(why)
            else:
                self.message = '导入失败 · '+why
                self.changed.emit()
            return
        if kind == 'install':
            key, meta = value
            self.message = '已安装 '+meta['name']+'，可从列表选择'
        elif kind == 'check':
            self.message = '校验通过 · 全部帧可读取'
        else:
            self.meta, images = value
            self.frames = pixmaps(images)
            self.failed = False
            self.still = self.frames[0] if self.key != BUILTIN else self.original
            if self.key != BUILTIN and not self.enabled and not self.previewing:
                self.frames.clear()
            self.pet.picture = self.still
            self.pet.update()
            if self.pet.isVisible() and self.enabled:
                self.start()
            if self.previewing:
                self.begin_preview()
            elif not self.enabled or not self.pet.isVisible():
                self.trim()
        self.changed.emit()
        if kind != 'load' and self.enabled and self.pet.isVisible() and not self.frames:
            self.start()

    def fallback(self, why):
        self.stop_preview()
        self.clear()
        if self.key != BUILTIN:
            self.key = BUILTIN
            self.message = why+'，已恢复初始红衣'
            self.save()
            self.load()
        else:
            self.failed = True
            self.message = why+'，已回退静态图'
            self.meta = builtin_manifest([])
            self.changed.emit()

    def clear(self):
        self.stop()
        self.release.stop()
        self.actions.trim()
        self.frames.clear()
        self.still = self.pet.picture = self.original
        self.pet.update()
        self.slot = -1

    def load(self):
        self.submit('load', self.library.read, self.key, False,
                    not self.enabled and not self.previewing)

    def select(self, key):
        if self.job or not self.uses_outfit:
            return
        self.stop_preview()
        self.clear()
        self.key = key
        self.failed = False
        self.message = ''
        self.save()
        self.restore_outfit()

    def restore_outfit(self):
        if self.key == BUILTIN and not self.enabled:
            try:
                self.meta = self.library.info(self.key)
            except Exception:
                self.fallback('内置待机清单异常')
                return
            self.changed.emit()
        else:
            self.load()

    def enable(self, enabled):
        if not self.uses_outfit:
            return
        self.enabled = enabled
        self.message = ''
        self.save()
        if enabled and self.pet.isVisible():
            self.failed = False
            self.start()
        elif not enabled:
            self.stop()
            self.trim()
        self.changed.emit()

    def check(self):
        if self.failed:
            self.select(self.key)
        else:
            self.submit('check', self.library.read, self.key, True)

    def install(self, path):
        self.submit('install', self.library.install, path)

    def clean(self):
        if self.job:
            return
        self.stop_preview()
        self.trim()
        try:
            self.library.clean()
            self.message = '已清理临时文件，保留正在使用的资源'
        except OSError:
            self.message = '部分临时文件无法清理'
        self.changed.emit()

    def start(self):
        self.release.stop()
        if self.is_pang:
            if not self.pet.isVisible():
                return
            plush = self.ensure_plush()
            if plush is None:
                self.pet.picture = self.still
                self.pet.update()
                return
            plush.reset()
            self.plush_eating = False
            self.slot = -1
            self.pet.last_painted = None
            self.clock.start()
            self.tick()
            self.changed.emit()
            return
        if not self.uses_outfit or self.failed:
            return
        if not self.frames and (self.enabled or (self.key != BUILTIN and self.still is self.original)):
            if not self.job:
                self.load()
        elif self.enabled and self.frames:
            self.pet.picture = self.frames[0]
            self.ready.start(150)

    def begin(self):
        self.actions.reset()
        self.slot = -1
        self.pet.last_painted = None
        self.clock.start()
        self.tick()
        self.changed.emit()

    def stop(self):
        if self.actions.run.gait:
            self.pet.cancel_gesture()
        self.actions.reset()
        self.ready.stop()
        self.timer.stop()
        if self.is_pang and self.plush is not None:
            self.plush.reset()
            self.plush_eating = False
        self.release.start(15000)

    def trim(self):
        if self.is_pang:
            if not self.pet.isVisible():
                self.plush = None
                self.plush_eating = False
                self.pet.picture = self.still
                self.pet.update()
                self.changed.emit()
            return
        self.actions.trim_actions()
        self.actions.run.trim()
        if not self.enabled or not self.pet.isVisible():
            self.actions.trim()
            self.pet.picture = self.still
            self.pet.update()
            if not self.previewing:
                self.frames.clear()
                self.changed.emit()

    def preview(self):
        if self.job or not self.uses_outfit:
            return
        if self.previewing:
            self.stop_preview()
            return
        self.previewing = True
        if self.frames:
            self.begin_preview()
        else:
            self.message = ''
            self.load()

    def begin_preview(self):
        self.preview_clock.start()
        self.sample.start(max(8, 500//self.meta['fps']))
        self.preview_tick()
        self.changed.emit()

    def preview_tick(self):
        i = self.preview_clock.elapsed()*self.meta['fps']//1000
        if i >= len(self.frames):
            self.stop_preview()
        else:
            self.preview_frame.emit(self.frames[i])

    def stop_preview(self):
        if self.previewing:
            self.previewing = False
            self.sample.stop()
            self.preview_frame.emit(self.still)
            self.trim()
            self.changed.emit()

    def tick(self):
        if self.is_pang:
            if not self.plush or self.plush_failed:
                return
            import pang_motion
            elapsed = self.clock.nsecsElapsed()
            now = elapsed / 1_000_000_000
            fps = pang_motion.FPS
            target = self.pet.performance.target(fps)
            slot = elapsed * fps // 1_000_000_000
            if slot != self.slot:
                self.slot = slot
                p = self.pet
                docked = bool(getattr(p, 'dock', None) and p.dock.active)
                if docked and self.plush_eating:
                    self.plush.timeline.cancel_snack(now)
                busy = (p.offset is not None or p.feedback.state != 'idle'
                        or p.menu.isVisible() or docked)
                pix, eating = self.plush.step(now, busy=busy, large=p.width() > 220)
                p.picture = pix
                p.update()
                if eating != self.plush_eating:
                    self.plush_eating = eating
                    self.changed.emit()
            period = elapsed * target // 1_000_000_000
            delay = (period + 1) * 1_000_000_000 // target - self.clock.nsecsElapsed()
            self.timer.start(max(1, (delay + 999_999) // 1_000_000))
            return
        if not self.frames:
            return
        if self.actions.run.gait:
            self.actions.run.tick()
            return
        elapsed = self.clock.nsecsElapsed()
        fps = self.meta['fps']
        # Always select by original elapsed time, even after a mode change or wake.
        target = self.pet.performance.target(fps)
        slot = elapsed * fps // 1_000_000_000
        if slot != self.slot:
            self.slot = slot
            self.pet.picture = self.actions.picture(slot)
            self.pet.update()
        period = elapsed * target // 1_000_000_000
        delay = (period + 1) * 1_000_000_000 // target - self.clock.nsecsElapsed()
        self.timer.start(max(1, (delay + 999_999) // 1_000_000))
