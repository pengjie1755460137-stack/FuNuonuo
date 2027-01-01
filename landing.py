"""Reconstruct the A04 recovery from the last displayed lift/swing pose."""
import ctypes as c
import math
from functools import cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def smooth(i, a, b):
    t = max(0, min(1, (i-a)/(b-a)))
    return t*t*(3-2*t)


BASE = (-57, -60, -54, -55, -40, -44, 1, 0, 0, 0, 0)


def lift(i):
    starts = (.6, 0, 2.4, 2, 1.9, 2.3, 1)
    ends = (8, 7, 11, 10, 10, 9, 10)
    return tuple(x*smooth(i, a, b) for x, a, b in zip(BASE, starts, ends)) + (0,)*4


def loop(i):
    t = math.tau*(i % 48)/48
    swing = math.sin(t)
    lag = math.cos(2*t)-math.cos(t)
    return BASE[:7] + (23*swing, 11*(swing+.085*lag), 14*(swing+.235*lag), 0)


def land(p, i):
    if i == 0:
        return p
    strength = min(1, abs(p[1])/42)

    def rebound(j, peak, amount):
        settle = strength*amount*smooth(i, 4, peak)*(1-smooth(i, peak, 23))
        return p[j]*(1-smooth(i, 0, peak-1)) + settle

    return (rebound(0, 11, 25), rebound(1, 11, 28), rebound(2, 14, 32),
            rebound(3, 13, 24), rebound(4, 12, 30),
            p[5]*(1-smooth(i, 0, 6)), p[6]*(1-smooth(i, 0, 6)),
            p[7]*(1-smooth(i, 0, 6)), p[8]*(1-smooth(i, 0, 11)),
            p[9]*(1-smooth(i, 0, 14)), strength*smooth(i, 5, 11)*(1-smooth(i, 11, 22)))


@cache
def drawing(path):
    fn = c.CDLL(str(path)).draw_red_b
    fn.argtypes = (c.c_void_p, c.c_void_p, c.POINTER(c.c_double))
    fn.restype = None
    return fn


def _draw_pose_ptr(folder, src_ptr, v):
    fn = drawing(folder/'landing.dylib')
    dst = QImage(736, 800, QImage.Format_RGBA8888)
    dst.fill(Qt.transparent)
    fn(src_ptr,
       c.addressof(c.c_char.from_buffer(dst.bits())),
       (c.c_double*11)(*v))
    return dst


def draw_pose(folder, original, v):
    # Only use the bundled library. User resource packages contain no code.
    if (original.width() != 736 or original.height() != 800 or
            original.bytesPerLine() != 736 * 4 or original.format() != QImage.Format_RGBA8888):
        raise ValueError('unexpected portrait size')
    return _draw_pose_ptr(folder, c.addressof(c.c_char.from_buffer(original.bits())), v)


def _scale_recovery(dst):
    pix = dst.scaled(368, 400, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    pix.setDevicePixelRatio(2)
    return pix


def recovery(folder, original, pose, index):
    return _scale_recovery(draw_pose(folder, original, land(pose, index)))


def _recovery_ptr(folder, src_ptr, pose, index):
    return _scale_recovery(_draw_pose_ptr(folder, src_ptr, land(pose, index)))


class Recovery:
    """Keep at most three future frames pending, never wait in the UI thread."""
    def __init__(self, folder, original, pose, pool):
        self.pose = pose
        self.folder = folder
        self.src = original.toImage().convertToFormat(QImage.Format_RGBA8888)
        if (self.src.width() != 736 or self.src.height() != 800 or
                self.src.bytesPerLine() != 736 * 4):
            raise ValueError('unexpected portrait size')
        # Pin immutable source buffer address once on the UI thread (draw_red_b only reads src).
        self._src_ptr = c.addressof(c.c_char.from_buffer(self.src.bits()))
        self.pool = pool
        self.pending = {}
        self.until = 14 if pose[:7] == BASE[:7] else 23
        self.queue(1)

    def queue(self, first):
        for i in range(first, min(first+3, self.until)):
            if i not in self.pending:
                self.pending[i] = self.pool.submit(_recovery_ptr, self.folder, self._src_ptr, self.pose, i)

    def frame(self, i):
        self.queue(i)
        for k in list(self.pending):
            if k < i:
                self.pending.pop(k).cancel()
        task = self.pending[i]
        return task.result() if task.done() else None

    def stop(self):
        for task in self.pending.values():
            task.cancel()
        self.pending.clear()
