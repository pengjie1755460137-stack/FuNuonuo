"""Procedural playback for the plush look. Only the approved still is stored."""
import ctypes as c
from functools import cache
from pathlib import Path
import random
import sys
import time

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QPainter, QPixmap

FPS = 24
INTERVAL = 5.0
INTRO = 0.80
CHIP_DUR = 3.40
OUTRO = 1.00
CHIP_CHOICES = (4, 5)
ROOT = Path(__file__).resolve().parent
LIBRARY = (ROOT if getattr(sys, 'frozen', False) else ROOT/'work')/'pang.dylib'

ACTION_IDS = {
    'A01': 0,
    'E03': 1,
    'E01': 2,
    'E02': 3,
    'I05': 4,
    'I02': 5,
    'I01': 6,
    'I04': 7,
    'A02': 8,
    'A06': 9,
    'A07': 10,
    'A08': 11,
    'A09': 12,
    'A10': 13,
    'A05': 14,
    'A11': 15,
    'A03a': 16,
    'A03b': 17,
    'A04': 18,
    'R01': 19,
    'R02': 20,
}

# Representative progress (or snack seconds for E03) for action-library thumbnails.
THUMB_POSE = {
    'E03': INTRO + 1.50,
    'E01': 0.45,
    'I05': 0.42,
    'I02': 0.25,
    'I01': 0.50,
    'I04': 0.58,
    'A02': 0.42,
    'A06': 0.45,
    'A07': 0.42,
    'A08': 0.48,
    'A09': 0.34,
    'A05': 0.42,
    'A11': 0.42,
    'A10': 0.42,
    'E02': 0.22,
}

# Actions that close or squint the eyes naturally — suppress idle blinks during them.
BLINK_SUPPRESSED = frozenset({'E03', 'E01', 'E02', 'I05', 'I04', 'A06', 'A07', 'A09', 'A10', 'A03a', 'A03b'})


def session_length(chips):
    return INTRO + chips * CHIP_DUR + OUTRO


SNACK_LENGTH = session_length(4)


@cache
def renderer():
    fn = c.CDLL(str(LIBRARY)).render_plush
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_int, c.c_double, c.c_double, c.c_double, c.c_int)
    fn.restype = None
    return fn


@cache
def action_renderer():
    fn = c.CDLL(str(LIBRARY)).render_plush_action
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_int, c.c_double, c.c_double,
                   c.c_int, c.c_double, c.c_double, c.c_double, c.c_double, c.c_int)
    fn.restype = None
    return fn


@cache
def action_renderer_v2():
    fn = c.CDLL(str(LIBRARY)).render_plush_action_v2
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_void_p, c.c_int, c.c_double, c.c_double,
                   c.c_int, c.c_double, c.c_double, c.c_double, c.c_double, c.c_int)
    fn.restype = None
    return fn


@cache
def action_renderer_v3():
    fn = c.CDLL(str(LIBRARY)).render_plush_action_v3
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_void_p, c.c_void_p, c.c_int, c.c_int,
                   c.c_void_p, c.c_int, c.c_double, c.c_double,
                   c.c_int, c.c_double, c.c_double, c.c_double, c.c_double, c.c_int)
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
        return 0.92 < u < 3.26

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
    def __init__(self, portrait, side_portrait=None, armless_portrait=None, arm_texture=None):
        self.draw = renderer()
        self.draw_action = action_renderer()
        self.draw_action_v2 = action_renderer_v2()
        self.draw_action_v3 = action_renderer_v3()
        self.timeline = Timeline()
        self._epoch = time.monotonic()
        self._blink_at = self.timeline.blink_at
        self._thumbs = {}
        self.source = portrait.toImage().convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        if (self.source.width(), self.source.height(), self.source.bytesPerLine()) != (736, 800, 2944):
            raise ValueError('unexpected plush portrait dimensions')
        self.pixels = c.addressof(c.c_char.from_buffer(self.source.bits()))
        self.side_source = None
        self.side_pixels = 0
        if side_portrait is None:
            try:
                import characters
                side_portrait = characters.pang_side_portrait()
            except Exception:
                side_portrait = None
        if side_portrait is not None and not side_portrait.isNull():
            sim = side_portrait.toImage().convertToFormat(QImage.Format_RGBA8888_Premultiplied)
            if (sim.width(), sim.height(), sim.bytesPerLine()) == (736, 800, 2944):
                self.side_source = sim
                self.side_pixels = c.addressof(c.c_char.from_buffer(self.side_source.bits()))
        self.armless_source = None
        self.armless_pixels = 0
        if armless_portrait is None:
            try:
                import characters
                armless_portrait = characters.pang_armless_portrait()
            except Exception:
                armless_portrait = None
        if armless_portrait is not None and not armless_portrait.isNull():
            aim = armless_portrait.toImage().convertToFormat(QImage.Format_RGBA8888_Premultiplied)
            if (aim.width(), aim.height(), aim.bytesPerLine()) == (736, 800, 2944):
                self.armless_source = aim
                self.armless_pixels = c.addressof(c.c_char.from_buffer(self.armless_source.bits()))
        self.arm_source = None
        self.arm_pixels = 0
        self.arm_w = 0
        self.arm_h = 0
        if arm_texture is None:
            try:
                import characters
                arm_texture = characters.pang_arm_texture()
            except Exception:
                arm_texture = None
        if arm_texture is not None and not arm_texture.isNull():
            arm_img = arm_texture.toImage() if hasattr(arm_texture, 'toImage') else arm_texture
            arm_img = arm_img.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
            if arm_img.width() >= 64 and arm_img.height() >= 32 and arm_img.bytesPerLine() == arm_img.width() * 4:
                self.arm_source = arm_img
                self.arm_pixels = c.addressof(c.c_char.from_buffer(self.arm_source.bits()))
                self.arm_w = arm_img.width()
                self.arm_h = arm_img.height()
        self._small = QImage(368, 400, self.source.format())
        self._large = QImage(736, 800, self.source.format())
        self._small_shift = QImage(368, 400, self.source.format())
        self._large_shift = QImage(736, 800, self.source.format())
        self._small_ptr = c.addressof(c.c_char.from_buffer(self._small.bits()))
        self._large_ptr = c.addressof(c.c_char.from_buffer(self._large.bits()))

    def reset(self):
        self.timeline.reset()
        self._epoch = time.monotonic()
        self._blink_at = random.uniform(2.2, 4.1)

    def continuous_time(self):
        return max(0.0, time.monotonic() - self._epoch)

    def next_blink(self, now, suppress=False):
        if suppress:
            if self._blink_at <= now + 0.5:
                self._blink_at = now + random.uniform(1.8, 3.6)
            return 0.0
        if now - self._blink_at > .30:
            self._blink_at = now + random.uniform(3.1, 6.2)
        dt = now - self._blink_at
        return smooth(dt / .105) * smooth((.30 - dt) / .15)

    def frame(self, time, blink, snack, large=False, chips=4):
        scale = 1 if large else 2
        image = self._large if large else self._small
        ptr = self._large_ptr if large else self._small_ptr
        act_id = ACTION_IDS['E03'] if snack >= 0.0 else ACTION_IDS['A01']
        self.draw_action_v3(self.pixels, self.side_pixels, self.armless_pixels, self.arm_pixels,
                            self.arm_w, self.arm_h, ptr, scale, float(time), float(blink),
                            int(act_id), float(snack), 0.0, 0.0, 0.0, int(chips))
        return QPixmap.fromImage(image)

    def render_action_image(self, seconds, blink, key, progress=0.0, yaw=0.0, drive=0.0,
                            speed=0.0, large=False, chips=4):
        scale = 1 if large else 2
        image = self._large if large else self._small
        ptr = self._large_ptr if large else self._small_ptr
        act_id = ACTION_IDS.get(key, 0)
        self.draw_action_v3(self.pixels, self.side_pixels, self.armless_pixels, self.arm_pixels,
                            self.arm_w, self.arm_h, ptr, scale, float(seconds), float(blink),
                            int(act_id), float(progress), float(yaw), float(drive),
                            float(speed), int(chips))
        return image

    def render_action(self, seconds, blink, key, progress=0.0, yaw=0.0, drive=0.0,
                      speed=0.0, large=False, chips=4):
        return QPixmap.fromImage(self.render_action_image(
            seconds, blink, key, progress=progress, yaw=yaw, drive=drive,
            speed=speed, large=large, chips=chips))

    def render_run(self, gait, large=False, offset_x=0.0):
        key = 'R02' if gait.whirlwind else 'R01'
        now = self.continuous_time()
        drive = smooth(gait.drive)
        src_img = self.render_action_image(now, 0.0, key, progress=gait.phase,
                                           yaw=gait.yaw, drive=drive, speed=gait.speed,
                                           large=large)
        if abs(offset_x) < 1e-3:
            return QPixmap.fromImage(src_img)
        buf = self._large_shift if large else self._small_shift
        buf.fill(0)
        p = QPainter(buf)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QPointF(offset_x, 0.0), src_img)
        p.end()
        return QPixmap.fromImage(buf)

    def thumbnail(self, key):
        pix = self._thumbs.get(key)
        if pix is None:
            progress = THUMB_POSE.get(key, 0.45)
            pix = self.render_action(0.4, 0.0, key, progress=progress, large=False, chips=4)
            self._thumbs[key] = pix
        return pix

    def step(self, now, busy=False, large=False):
        blink, snack = self.timeline.pose(now, busy=busy)
        return self.frame(now, blink, snack, large=large, chips=self.timeline.chips), self.timeline.eating
