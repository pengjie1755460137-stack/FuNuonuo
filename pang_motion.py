"""Procedural playback for the plush look. Only the approved still is stored."""
import ctypes as c
from functools import cache
from pathlib import Path
import random
import sys

from PySide6.QtGui import QImage, QPixmap

FPS = 24
INTERVAL = 5.0
INTRO = 0.45
CHIP_DUR = 2.05
OUTRO = 0.62
CHIP_CHOICES = (4, 5)
ROOT = Path(__file__).resolve().parent
LIBRARY = (ROOT if getattr(sys, 'frozen', False) else ROOT/'work')/'pang.dylib'


def session_length(chips):
    return INTRO + chips * CHIP_DUR + OUTRO


SNACK_LENGTH = session_length(4)


@cache
def renderer():
    fn = c.CDLL(str(LIBRARY)).render_plush
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_int, c.c_double, c.c_double, c.c_double, c.c_int)
    fn.restype = None
    return fn


def smooth(x):
    u = max(0., min(x, 1.))
    return u*u*(3-2*u)


class Timeline:
    """One monotonic time base, independent breathing, blinks and 4-5 chip sessions."""
    def __init__(self, chips=None):
        self._fixed_chips = chips
        self.reset()

    def _pick_chips(self):
        if self._fixed_chips is not None:
            return self._fixed_chips
        return random.choice(CHIP_CHOICES)

    def reset(self):
        self.blink_at = random.uniform(2.2, 4.1)
        self.next_action = INTERVAL
        self.started = -100.0
        self.chips = self._pick_chips()
        self.eating = False

    def duration(self):
        return session_length(self.chips)

    def defer(self, now):
        self.next_action = max(self.next_action, now + INTERVAL) if self.eating else now + INTERVAL

    def cancel_snack(self, now):
        self.started = -100.0
        self.eating = False
        self.next_action = now + INTERVAL

    def _in_squint_window(self, t):
        ct = t - (self.started + INTRO)
        if ct < 0 or ct >= self.chips * CHIP_DUR:
            return False
        u = ct % CHIP_DUR
        return 0.55 < u < 1.98

    def pose(self, now, busy=False):
        if busy:
            self.defer(now)
        if not self.eating and now >= self.next_action:
            if now - self.next_action >= INTERVAL:
                # Don't catch up missed actions after sleep or a long UI stall.
                self.next_action = now + INTERVAL
            else:
                self.started = self.next_action
                self.chips = self._pick_chips()
                self.next_action = self.started + self.duration() + INTERVAL
        age = now - self.started
        self.eating = 0 <= age < self.duration()
        if now - self.blink_at > .30:
            self.blink_at = now + random.uniform(3.1, 6.2)
        # Keep natural blinks out of each chip's bite and satisfied squint window.
        if self.eating and self._in_squint_window(self.blink_at):
            self.blink_at = self.started + self.duration() + random.uniform(0.6, 2.0)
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

    def frame(self, time, blink, snack, large=False, chips=4):
        scale = 1 if large else 2
        image = self._large if large else self._small
        ptr = self._large_ptr if large else self._small_ptr
        self.draw(self.pixels, ptr, scale, time, blink, snack, int(chips))
        return QPixmap.fromImage(image)

    def step(self, now, busy=False, large=False):
        blink, snack = self.timeline.pose(now, busy=busy)
        return self.frame(now, blink, snack, large=large, chips=self.timeline.chips), self.timeline.eating
