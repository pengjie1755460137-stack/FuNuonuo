"""Cursor response shared by the two built-in idle looks."""
import ctypes as c
from functools import cache
from math import exp, hypot

from PySide6.QtGui import QCursor, QImage, QPixmap
from pang_motion import LIBRARY, smooth


@cache
def sampler():
    try:
        fn = c.CDLL(str(LIBRARY)).idle_turn
    except (AttributeError, OSError):
        return None
    fn.argtypes = (c.c_void_p, c.c_void_p, c.c_int, c.c_int, c.c_float, c.c_float, c.c_float, c.c_float)
    fn.restype = None
    return fn


_BUFFERS = {}
_PREMUL_32 = (QImage.Format_ARGB32_Premultiplied, QImage.Format_RGBA8888_Premultiplied)


def clear_cache():
    _BUFFERS.clear()


def shift_image(src, plush, x, y, yaw=0., pitch=0.):
    fn = sampler()
    if (abs(x)+abs(y)+abs(yaw)+abs(pitch) < .015 or (src.width(), src.height()) not in
            ((368, 400), (736, 800)) or not fn):
        return QPixmap.fromImage(src)
    # idle_turn blends all 4 premultiplied channels symmetrically, so native
    # ARGB32_Premultiplied (BGRA) and RGBA8888_Premultiplied both work bit-exact
    # without per-frame RGB<->BGR swizzling.
    fmt = src.format()
    if fmt not in _PREMUL_32:
        src = src.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        fmt = src.format()
    w, h = src.width(), src.height()
    key = (w, h, fmt)
    dst = _BUFFERS.get(key)
    if dst is None:
        dst = QImage(w, h, fmt)
        _BUFFERS[key] = dst
    dst.setDevicePixelRatio(src.devicePixelRatio())
    split = (270 if plush else 224) * (w // 368)
    row_bytes = w * 4
    sptr = c.addressof(c.c_char.from_buffer(src.bits()))
    dptr = c.addressof(c.c_char.from_buffer(dst.bits()))
    c.memmove(dptr + split * row_bytes, sptr + split * row_bytes, (h - split) * row_bytes)
    fn(sptr, dptr, w, plush, x, y, yaw, pitch)
    return QPixmap.fromImage(dst)


def shift(pix, plush, x, y, yaw=0., pitch=0.):
    if (abs(x)+abs(y)+abs(yaw)+abs(pitch) < .015 or (pix.width(), pix.height()) not in
            ((368, 400), (736, 800)) or not sampler()):
        return pix
    return shift_image(pix.toImage(), plush, x, y, yaw, pitch)


class Gaze:
    def __init__(self):
        self.x = self.y = self.yaw = self.pitch = 0.
        self.last = self.seen = -100.

    def step(self, now, x, y):
        # Distance in pet heights. Hold briefly at the boundary before easing home.
        d = hypot(x, y)
        dt = now-self.last
        if dt > .45 or dt < 0:
            self.__init__()
            dt = 1/24
        self.last = now
        near = d <= 2.5
        if near:
            self.seen = now
        elif now-self.seen < .32:
            return self.x, self.y
        gain = smooth((d-.04)/.48)/max(d, .001) if near else 0.
        a = 1-exp(-dt/(.105 if near else .25))
        self.x += (gain*x-self.x)*a
        self.y += (gain*y-self.y)*a
        # Neck motion trails the quicker eyes, independently of eyelid closure.
        b = 1-exp(-dt/.19)
        self.yaw += (self.x-self.yaw)*b
        self.pitch += (self.y-self.pitch)*b
        return self.x, self.y

    def sample(self, pet, slot, eye_y):
        dock = getattr(pet, "dock", None)
        if (not hasattr(pet, "mapFromGlobal") or pet.offset is not None
                or pet.menu.isVisible() or (dock and dock.active)):
            self.__init__()
            return 0., 0.
        pt = pet.mapFromGlobal(QCursor.pos())
        return self.step(slot/24, (pt.x()-pet.width()*.495)/pet.height(),
                         pt.y()/pet.height()-eye_y)

    def follow(self, pet, pix, slot, plush, openness, weight=1.):
        x, y = self.sample(pet, slot, .4475 if plush else .39)
        return shift(pix, plush, x*openness*weight, y*openness*weight,
                     self.yaw*weight, self.pitch*weight)

    def follow_image(self, pet, image, slot, plush, openness, weight=1.):
        x, y = self.sample(pet, slot, .4475 if plush else .39)
        return shift_image(image, plush, x*openness*weight, y*openness*weight,
                           self.yaw*weight, self.pitch*weight)
