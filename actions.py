"""Short native red-outfit clips. Only decode frames actually displayed."""
import logging
import random
from concurrent.futures import ThreadPoolExecutor
from landing import lift, loop, BASE, Recovery

from PySide6.QtGui import QPixmap

from snapshots import read_json
from wardrobe import BUILTIN, decode, file_bytes

POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix='landing')
DRAG = ('A03a','A03b','A04')
COUNTS = {'A03a': 12, 'A03b': 48, 'A04': 24, 'A02': 48, 'I01': 72, 'I04': 120}
LABELS = {'A02': '挥手', 'I01': '好奇歪头', 'I04': '困到点头'}


class Actions:
    def __init__(self, idle, folder):
        self.idle = idle
        self.folder = folder
        self.hashes = read_json(folder/'actions.json', {})
        self.recovery = None
        self.auto = True
        self.next = 'I01'
        self.reset()

    def release_work(self):
        if self.recovery:
            self.recovery.stop()
            self.recovery = None

    def reset(self):
        self.release_work()
        self.active = None
        self.index = -1
        self.start = self.origin = 0
        self.defer(0)

    def defer(self, slot):
        # Always start spontaneous gestures at the resting pose of A01.
        self.due = (slot//120 + random.randint(6, 11))*120

    def available(self):
        a = self.idle
        return (a.key == BUILTIN and a.enabled and not a.failed and
                bool(a.frames) and a.pet.isVisible() and not a.ready.isActive())

    def play(self, key):
        a = self.idle
        if (key not in LABELS or not self.available() or not a.timer.isActive()
                or a.pet.feedback.state in ('lift','held')):
            return False
        if key == self.active:
            return True
        return self.begin(key)

    def begin(self, key):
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
        self.release_work()
        if self.active:
            self.origin = max(0, self.idle.slot)
            self.active = None
            self.index = -1
            self.idle.pet.picture = self.idle.frames[0]
            self.idle.pet.update()
            self.idle.changed.emit()
        self.defer(max(0,self.idle.slot)-self.origin)

    def picture(self, slot):
        a = self.idle
        if a.key != BUILTIN:
            return a.frames[slot % len(a.frames)]
        local = slot-self.origin
        if self.auto and not self.active and local >= self.due:
            p = a.pet
            if p.offset is not None or p.feedback.state != 'idle' or p.menu.isVisible() or local-self.due>3:
                self.defer(local)
            else:
                self.active, self.start = self.next, slot
                self.next = 'I04' if self.next == 'I01' else 'I01'
                a.changed.emit()
        key = self.active
        if not key:
            return a.frames[local % len(a.frames)]
        i = slot-self.start
        if key == 'A03a' and i >= 12:
            self.active = key = 'A03b'
            self.start += 11
            i -= 11
            a.changed.emit()
        if key == 'A03b':
            i %= 48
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
                data = file_bytes(self.folder/f'{key}-{i:03}.webp')
                image = decode(data, self.hashes[key][i], i)
                self.index = i
                return QPixmap.fromImage(image)
            except (OSError, AttributeError, ValueError, KeyError, IndexError, TypeError):
                logging.getLogger('pet').warning('动作 %s 第 %d 帧不可用', key, i)
                a.message = LABELS.get(key, '拖动')+'资源异常，已恢复自然待机'
        self.cancel()
        return a.frames[0]
