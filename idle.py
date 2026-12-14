"""A01 display cache. Decode only the 2x assets, never the source APNG."""
import hashlib
import json
from pathlib import Path
import sys

from PySide6.QtCore import QElapsedTimer, QObject, QTimer, Qt
from PySide6.QtGui import QPixmap

SOURCE = '49c5df85646aa1f5f8d28d160cd5ea535ad480ca46ba3dc96d34237722a40647'
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'idle' if getattr(sys, 'frozen', False) else ROOT / 'work/idle'
FPS, COUNT = 24, 120


def load_frames(folder):
    try:
        meta = json.loads((folder / 'manifest.json').read_bytes())
        if meta['source'] != SOURCE or len(meta['sha256']) != COUNT:
            return []
        frames = []
        for n, digest in enumerate(meta['sha256']):
            data = (folder / f'{n:03}.webp').read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                return []
            pix = QPixmap()
            if not pix.loadFromData(data, 'WEBP') or not pix.hasAlphaChannel():
                return []
            if (pix.width(), pix.height()) != (368, 400):
                return []
            pix.setDevicePixelRatio(2)
            frames.append(pix)
        return frames
    except (OSError, ValueError, KeyError, TypeError):
        return []


class Idle(QObject):
    def __init__(self, pet, folder):
        super().__init__(pet)
        self.pet = pet
        self.frames = load_frames(folder)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.slot = -1
        self.ready = QTimer(self)
        self.ready.setSingleShot(True)
        self.ready.timeout.connect(self.begin)

    def start(self):
        if self.frames:
            self.pet.picture = self.frames[0]
            self.ready.start(150)

    def begin(self):
        self.clock.start()
        self.tick()

    def stop(self):
        self.ready.stop()
        self.timer.stop()

    def tick(self):
        # Derive both frame and next deadline from one monotonic epoch.
        elapsed = self.clock.nsecsElapsed()
        self.slot = elapsed * FPS // 1_000_000_000
        self.pet.picture = self.frames[self.slot % COUNT]
        self.pet.update()
        delay = (self.slot + 1) * 1_000_000_000 // FPS - elapsed
        self.timer.start(max(1, (delay + 999_999) // 1_000_000))
