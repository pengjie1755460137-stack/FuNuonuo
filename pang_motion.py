"""Procedural playback for the plush look. Only the approved still is stored."""
import ctypes as c
from functools import cache
from pathlib import Path
import random
import sys

from PySide6.QtGui import QImage, QPixmap

FPS = 24
INTERVAL = 5.0
SNACK_LENGTH = 3.32
ROOT = Path(__file__).resolve().parent
LIBRARY = (ROOT if getattr(sys, 'frozen', False) else ROOT/'work')/'pang.dylib'


@cache
def renderer():
    fn = c.CDLL(str(LIBRARY)).render_plush
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_int, c.c_double, c.c_double, c.c_double)
    fn.restype = None
    return fn


def smooth(x):
    u = max(0., min(x, 1.))
    return u*u*(3-2*u)


class Timeline:
    """One monotonic time base, independent breathing, blinks and snacks."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.blink_at = random.uniform(2.2, 4.1)
        self.next_action = INTERVAL
        self.started = -INTERVAL
        self.eating = False

    def defer(self, now):
        self.next_action = now + INTERVAL

    def cancel_snack(self, now):
        self.started = -INTERVAL
        self.eating = False
        self.next_action = now + INTERVAL

    def pose(self, now, busy=False):
        if busy:
            self.defer(now)
        if now >= self.next_action:
            if now - self.next_action >= INTERVAL:
                # Don't catch up missed actions after sleep or a long UI stall.
                self.next_action = now + INTERVAL
            else:
                self.started = self.next_action
                self.next_action += INTERVAL
        age = now - self.started
        self.eating = 0 <= age < SNACK_LENGTH
        if now - self.blink_at > .30:
            self.blink_at = now + random.uniform(3.1, 6.2)
        # Keep the blink out of the bite and satisfied squint.
        if .98 < self.blink_at-self.started < 2.74:
            self.blink_at = self.started + random.uniform(3.3, 4.7)
        dt = now-self.blink_at
        blink = smooth(dt/.105)*smooth((.30-dt)/.15)
        return blink, age if self.eating else -1.


class Plush:
    def __init__(self, portrait):
        self.draw = renderer()
        self.timeline = Timeline()
        self.source = portrait.toImage().convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        if (self.source.width(), self.source.height(), self.source.bytesPerLine()) != (736, 800, 2944):
            raise ValueError('unexpected plush portrait dimensions')
        self.pixels = c.addressof(c.c_char.from_buffer(self.source.bits()))
        self._small = QImage(368, 400, self.source.format())
        self._large = QImage(736, 800, self.source.format())
        self._small_ptr = c.addressof(c.c_char.from_buffer(self._small.bits()))
        self._large_ptr = c.addressof(c.c_char.from_buffer(self._large.bits()))

    def reset(self):
        self.timeline.reset()

    def frame(self, time, blink, snack, large=False):
        scale = 1 if large else 2
        image = self._large if large else self._small
        ptr = self._large_ptr if large else self._small_ptr
        self.draw(self.pixels, ptr, scale, time, blink, snack)
        return QPixmap.fromImage(image)

    def step(self, now, busy=False, large=False):
        blink, snack = self.timeline.pose(now, busy=busy)
        return self.frame(now, blink, snack, large=large), self.timeline.eating
