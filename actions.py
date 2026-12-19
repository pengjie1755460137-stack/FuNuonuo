"""Short native red-outfit clips. Only decode frames actually displayed."""
from collections import OrderedDict
import logging
import random
from itertools import cycle
from concurrent.futures import ThreadPoolExecutor
from landing import lift, loop, BASE, Recovery
from run_motion import DragRun, RUN_MODES

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QPixmap

from snapshots import read_json
from wardrobe import BUILTIN, decode, file_bytes

POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix='landing')
ACTION_CACHE_LIMIT = 72
DRAG = ('A03a','A03b','A04')
COUNTS = {'A03a': 12, 'A03b': 48, 'A04': 24, 'A02': 48, 'A05': 54,
          'A06': 48, 'A07': 54, 'A08': 56, 'A09': 46, 'A10': 60, 'A11': 56,
          'E01': 96, 'E02': 96,
          'I01': 72, 'I02': 108, 'I04': 120, 'I05': 84}
# Category, title, representative frame. Shared by the menu and the library.
CATALOG = {
    'I05': ('待机', '掩嘴偷笑', 30),
    'I02': ('待机', '左右寻声', 29),
    'I01': ('待机', '好奇歪头', 38),
    'I04': ('待机', '困到点头', 58),
    'A02': ('点击回应', '挥手', 24),
    'A06': ('点击回应', '俏皮眨眼歪头', 22),
    'A07': ('点击回应', '双手开心轻晃', 22),
    'A08': ('点击回应', '小害羞低头脸红', 26),
    'A09': ('点击回应', '惊喜小跳眨眼', 11),
    'A05': ('点击回应', '气鼓鼓抗议', 21),
    'A11': ('点击回应', '超生气抗议', 20),
    'A10': ('抚摸', '摸头眯眼享受', 22),
    'E01': ('互动动作', '偷吃大福', 37),
    'E02': ('互动动作', '大吃特吃', 22),
    'A03a': ('拖拽', '提起与落地', 9),
    'R01': ('拖拽', '正常小跑', None),
    'R02': ('拖拽', '旋风腿', None),
}
IDLE_ROTATION = ('I05', 'I02', 'I01', 'I04', 'E01')
CLICK_NORMAL = ('A02', 'A06', 'A07', 'A08', 'A09')
CLICK_PROTEST = 'A05'
CLICK_FURIOUS = 'A11'
HEAD_PET = 'A10'
# Alternate only six affected frames per blink. All choices use the same
# body pose as the cached loop. Preserve the cadence across interruptions.
BLINKS = ((75,), (37,94), (75,), (37,), (75,), (94,), (37,), (75,))
BLINK_FRAMES = {i:centre for centre in (37,75,94) for i in range(centre-2,centre+4)}
CATEGORIES = tuple(dict.fromkeys(row[0] for row in CATALOG.values()))
LABELS = {k: row[1] for k, row in CATALOG.items()}
LABELS.update(A01='自然待机', A03a='提起', A03b='悬空轻晃', A04='轻轻落地')
# The last lift frame is the first pose of the swing.
LIFT_END = COUNTS['A03a'] - 1
DRAG_LENGTH = LIFT_END + COUNTS['A03b'] + COUNTS['A04']


class Actions:
    def __init__(self, idle, folder):
        self.idle = idle
        self.folder = folder
        self.hashes = read_json(folder/'actions.json', {})
        self.recovery = None
        self.auto = True
        self.rotation = cycle(IDLE_ROTATION)
        self.blinks = cycle(BLINKS)
        self.eyes = read_json(folder/'eyes.json', {})
        self.run = DragRun(idle)
        self.last_click = None
        self._cache = OrderedDict()
        self._eye_cache = {}
        self._cache_trim = QTimer(idle if isinstance(idle, QObject) else None)
        self._cache_trim.setSingleShot(True)
        self._cache_trim.timeout.connect(self.trim_actions)
        self.reset()

    def trim_actions(self):
        self._cache_trim.stop()
        self._cache.clear()

    def trim(self):
        self.trim_actions()
        self._eye_cache.clear()
        self.run.trim()

    def frame_pixmap(self, key, i):
        digest = self.hashes[key][i]
        cache_key = (key, i, digest)
        pix = self._cache.get(cache_key)
        if pix is not None:
            self._cache.move_to_end(cache_key)
            return pix
        data = file_bytes(self.folder/f'{key}-{i:03}.webp')
        pix = QPixmap.fromImage(decode(data, digest, i))
        self._cache[cache_key] = pix
        while len(self._cache) > ACTION_CACHE_LIMIT:
            self._cache.popitem(last=False)
        return pix

    def release_work(self):
        if self.recovery:
            self.recovery.stop()
            self.recovery = None

    def reset(self):
        self.run.cancel()
        self.release_work()
        self.active = None
        self.beat = None
        self.manual = False
        self.index = -1
        self.start = self.origin = 0
        self.defer(0)

    def defer(self, slot):
        # Always start spontaneous gestures at the resting pose of A01.
        self.due = (slot//120 + random.randint(2, 4))*120

    def available(self):
        a = self.idle
        return (a.uses_outfit and a.key == BUILTIN and a.enabled and not a.failed and
                bool(a.frames) and a.pet.isVisible() and not a.ready.isActive())

    def playable(self):
        pet = self.idle.pet
        # Release clears capture before the feedback state changes to land.
        return self.available() and not self.idle.job and not (pet.offset is not None and pet.dragged)

    def manual_play(self, key):
        a = self.idle
        if key not in CATALOG or not self.playable() or not a.timer.isActive():
            return False
        dock = getattr(a.pet, 'dock', None)
        if dock and dock.docked:
            a.pet.undock_from_edge(animate=False)
        if key in RUN_MODES:
            if self.run.begin(1, manual_key=key):
                return True
            a.message = '跑姿资源异常，请检查初始红衣资源'
            a.changed.emit()
            return False
        return self.begin(key, manual=True)

    def play(self, key):
        a = self.idle
        if (key not in COUNTS or key in DRAG or not self.available() or not a.timer.isActive()
                or a.pet.feedback.state in ('lift','held')):
            return False
        if key == self.active:
            return True
        return self.begin(key)

    def click_response(self, tier=0):
        if tier >= 3:
            return self.play(CLICK_FURIOUS)
        if tier >= 1:
            return self.play(CLICK_PROTEST)
        if self.active in CLICK_NORMAL:
            return self.play(self.active)
        choices = [k for k in CLICK_NORMAL if k != self.last_click] or list(CLICK_NORMAL)
        key = random.choice(choices)
        if self.play(key):
            self.last_click = key
            return True
        return False

    def pet_head(self):
        return self.play(HEAD_PET)

    def begin(self, key, manual=False):
        self._cache_trim.stop()
        self.run.cancel()
        self.manual = manual
        a = self.idle
        self.release_work()
        self.active = key
        self.start = self.origin = 0
        a.clock.start()
        self.index = -1
        a.slot = -1
        a.tick()
        a.changed.emit()
        return self.active == key

    def lift(self):
        if self.available() and self.idle.timer.isActive():
            self.begin('A03a')

    def land(self):
        a = self.idle
        if self.active not in ('A03a','A03b'):
            return
        pose = (lift if self.active == 'A03a' else loop)(self.index)
        if not any(pose):
            self.cancel()
            return
        self.active = 'A04'
        self.start = self.origin = self.index = a.slot = 0
        a.clock.start()
        if pose != BASE:
            self.recovery = Recovery(self.folder.parent, a.original, pose, POOL)
        # Frame zero is the image the user released. Do not replace it.
        a.timer.start(max(1, 42 - a.clock.elapsed()))
        a.changed.emit()

    def cancel(self):
        self.manual = False
        self.release_work()
        if self.run.gait:
            # Run frames have their own cadence. Restart the A01 time base.
            self.run.cancel()
            self.idle.clock.start()
            self.idle.slot = -1
        elif not self.active:
            self.defer(max(0, self.idle.slot)-self.origin)
            return
        self.beat = None
        self.origin = max(0, self.idle.slot)
        self.active = None
        self.index = -1
        self.idle.pet.picture = self.idle.frames[0]
        self.idle.pet.update()
        self.idle.changed.emit()
        self.defer(max(0,self.idle.slot)-self.origin)
        if self._cache:
            self._cache_trim.start(15000)

    def resting(self, local):
        lap, i = divmod(local, len(self.idle.frames))
        if lap != self.beat:
            self.beat = lap
            self.pattern = next(self.blinks)
        centre = BLINK_FRAMES.get(i)
        if centre is not None and ((centre in self.pattern) != (centre == 75)):
            try:
                digest = self.eyes[str(i)]
                cache_key = (i, digest)
                pix = self._eye_cache.get(cache_key)
                if pix is None:
                    data = file_bytes(self.folder/f'eye-{i:03}.webp')
                    pix = QPixmap.fromImage(decode(data, digest, i))
                    self._eye_cache[cache_key] = pix
                return pix
            except (OSError, ValueError, KeyError, TypeError):
                # Retain the complete base loop if a variant is unavailable.
                pass
        return self.idle.frames[i]

    def picture(self, slot):
        a = self.idle
        if a.key != BUILTIN:
            return a.frames[slot % len(a.frames)]
        local = slot-self.origin
        if self.auto and not self.active and local >= self.due:
            p = a.pet
            dock = getattr(p, 'dock', None)
            if p.offset is not None or p.feedback.state != 'idle' or p.menu.isVisible() or (dock and dock.active) or local-self.due>3:
                self.defer(local)
            else:
                self.active, self.start = next(self.rotation), slot
                a.changed.emit()
        key = self.active
        if not key:
            return self.resting(local)
        i = slot-self.start
        if key == 'A03a' and i > LIFT_END:
            self.active = key = 'A03b'
            self.start += LIFT_END
            i -= LIFT_END
            a.changed.emit()
        # A menu or library gesture swings once. A real drag waits for release.
        if self.manual and key == 'A03b' and i >= COUNTS[key]:
            self.start += COUNTS[key]
            i = slot-self.start
            self.active = key = 'A04'
            a.changed.emit()
        if key == 'A03b':
            i %= COUNTS[key]
        if i < COUNTS[key]:
            try:
                if key == 'A04' and self.recovery and i < self.recovery.until:
                    if i == 0:
                        return a.pet.picture
                    image = self.recovery.frame(i)
                    if image is None:
                        return a.pet.picture
                    self.index = i
                    return QPixmap.fromImage(image)
                pix = self.frame_pixmap(key, i)
                self.index = i
                return pix
            except (OSError, AttributeError, ValueError, KeyError, IndexError, TypeError):
                logging.getLogger('pet').warning('动作 %s 第 %d 帧不可用', key, i)
                a.message = LABELS.get(key, '拖动')+'资源异常，已恢复自然待机'
        self.cancel()
        return a.frames[0]
