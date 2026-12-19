"""Pointer gestures and lightweight feedback layered over the approved idle."""
from actions import DRAG
from math import cos, exp, pi, sin, tanh
import sys
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QElapsedTimer, QTimer, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QApplication


def smooth(t):
    t = min(1., max(0., t))
    return t * t * (3 - 2 * t)


TAP_MS = 820  # The last note fades out at 190 + 630 ms.
SOLE = 371 / 400  # Contact line in the red outfit's idle and wave frames.


def spring(phase, ms):
    """Damped displacement and its quadrature, carried across successive taps."""
    x, v = phase
    t = ms / 1000
    c, s = cos(14.4*t), sin(14.4*t)
    decay = exp(-5.6*t) * smooth((TAP_MS-ms)/180)
    return decay*(x*c + v*s), decay*(v*c - x*s)


class Feedback(QObject):
    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.state = 'idle'
        self.clock = QElapsedTimer()
        self.phase = (0., 0.)
        self.to_source = QTransform()
        self.height = self.start_height = 0.
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    def enter(self, state):
        if state != 'idle' and self.pet.idle and not self.pet.idle.is_nuonuo:
            return
        if state == "tap":
            # Keep the current pose, add a bounded impulse, leave A02's clock alone.
            x, v = spring(self.phase, self.clock.elapsed()) if self.state == 'tap' else (0., 0.)
            self.phase = (x, min(.108, max(.047, .086 + .55*v)))
            self.height = 0.
            if self.pet.dock.active:
                self.to_source = self.pet.dock.to_source(bounce=x / 0.08)
        else:
            self.to_source = QTransform()
        self.state = state
        self.start_height = self.height
        self.clock.start()
        if state == 'idle':
            self.timer.stop()
            self.height = 0.
        else:
            self.timer.start()
        self.pet.update()

    def tick(self):
        t = self.clock.elapsed()
        if self.state == 'lift':
            self.height = self.start_height + (7 - self.start_height) * smooth(t / 180)
            if t >= 180:
                self.enter('held')
        elif self.state == 'held':
            self.height = 7 + 1.3 * (1 - cos(2*pi*t/1600))
        elif self.state == 'land':
            self.height = self.start_height * (1-smooth(t/145))
            if t >= 145:
                self.height = 1.4 * sin(pi * min(1., (t-145)/175))**2
            if t >= 320:
                self.enter('idle')
        elif self.state == 'tap' and t >= TAP_MS:
            self.enter('idle')
        self.pet.update()

    def offset_y(self):
        if self.pet.idle and self.pet.idle.actions.active in DRAG:
            return 0.
        return round(self.height*self.pet.height()/100)/2

    def draw(self, painter):
        if self.pet.dock.active:
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setRenderHint(painter.RenderHint.SmoothPixmapTransform)
            scale = self.pet.height() / 200
            ms = self.clock.elapsed() if self.state == 'tap' else 0
            bounce = (spring(self.phase, ms)[0] / 0.08) if self.state == 'tap' else 0.0
            transform = self.pet.dock.transform(bounce=bounce)
            self.to_source = transform.inverted()[0]
            painter.save()
            painter.setClipRect(self.pet.rect())
            painter.setWorldTransform(transform, True)
            painter.drawPixmap(self.pet.rect(), self.pet.picture)
            painter.restore()
            if self.state != 'tap':
                return
            painter.save()
            painter.scale(scale, scale)
            shift = -34 if (self.pet.dock.side or self.pet.dock.last_side) == 'right' else 34
            for i, (x, y, size) in enumerate(((122, 62, .92), (76, 48, .72), (138, 92, .62))):
                u = (ms - 95 * i) / 630
                if not 0 < u < 1:
                    continue
                painter.save()
                painter.setOpacity(smooth(u * 6) * smooth((1 - u) * 3))
                painter.translate(x + shift + 4 * sin(2 * pi * u), y - 28 * u)
                painter.rotate(-15 + 22 * u)
                painter.scale(size, size)
                note = QPainterPath()
                note.moveTo(2, 0)
                note.lineTo(2, -14)
                note.cubicTo(3, -10, 12, -10, 8, -4)
                note.cubicTo(8, -7, 6, -7, 5, -7)
                note.lineTo(5, 0)
                note.cubicTo(5, 6, -6, 7, -5, 2)
                note.cubicTo(-5, 0, -2, -2, 2, 0)
                note.closeSubpath()
                painter.setPen(QPen(QColor('#fff9ed'), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(QColor('#c52b44'))
                painter.drawPath(note)
                painter.restore()
            painter.restore()
            return
        if self.state == 'idle' or (self.pet.idle and self.pet.idle.actions.active in DRAG):
            if self.state == 'tap':
                self.to_source = QTransform()
            # This is the only layer in the transparent window during idle.
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            painter.drawPixmap(self.pet.rect(), self.pet.picture)
            return
        # Feedback has no input area of its own.
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        scale = self.pet.height()/200
        if self.height > 0:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(62, 29, 38, int(50*smooth(self.height/6))))
            painter.drawEllipse(QPointF(self.pet.width()/2, self.pet.height()-14*scale), 27*scale, 3*scale)
        painter.save()
        if self.state == 'tap':
            ms = self.clock.elapsed()
            x, _ = spring(self.phase, ms)
            squeeze = .07 * tanh(x/.07)
            widen = .8 * squeeze
            transform = QTransform(1 + widen, 0, 0, 1 - squeeze,
                                   -widen*self.pet.width()/2, squeeze*self.pet.height()*SOLE)
            # Hit-test the pose actually painted, even between timer ticks.
            self.to_source = transform.inverted()[0]
            painter.setWorldTransform(transform, True)
        else:
            painter.translate(0, -round(self.height*scale*2)/2)
        painter.drawPixmap(self.pet.rect(), self.pet.picture)
        painter.restore()
        if self.state != 'tap':
            return
        painter.scale(scale, scale)
        for i, (x, y, size) in enumerate(((145, 68, 1.), (39, 56, .75), (158, 94, .65))):
            u = (ms - 95*i)/630
            if not 0 < u < 1:
                continue
            painter.save()
            painter.setOpacity(smooth(u*6)*smooth((1-u)*3))
            painter.translate(x + 4*sin(2*pi*u), y-34*u)
            painter.rotate(-15 + 22*u)
            painter.scale(size, size)
            note = QPainterPath()
            note.moveTo(2, 0)
            note.lineTo(2,-14)
            note.cubicTo(3,-10,12,-10,8,-4)
            note.cubicTo(8,-7,6,-7,5,-7)
            note.lineTo(5, 0)
            note.cubicTo(5, 6,-6, 7,-5, 2)
            note.cubicTo(-5, 0,-2,-2,2,0)
            note.closeSubpath()
            painter.setPen(QPen(QColor('#fff9ed'), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(QColor('#c52b44'))
            painter.drawPath(note)
            painter.restore()


class HeadRub:
    """Detect gentle back-and-forth horizontal rubbing across the head zone."""
    def __init__(self, window_ms=1200, cooldown_ms=1800):
        self.window_ms = window_ms
        self.cooldown_ms = cooldown_ms
        self.last_trigger_ms = None
        self.reset()

    def reset(self):
        self.last_x = None
        self.last_ms = None
        self.direction = 0
        self.leg = 0.0
        self.travel = 0.0
        self.turns = 0

    def feed(self, x, y, w, h, hit, now_ms):
        if not hit or not (0.18 * w <= x <= 0.82 * w and 0.06 * h <= y <= 0.46 * h):
            self.reset()
            return False
        if self.last_ms is None or now_ms - self.last_ms > self.window_ms or now_ms < self.last_ms:
            self.reset()
            self.last_x = x
            self.last_ms = now_ms
            return False
        dx = x - self.last_x
        self.last_x = x
        self.last_ms = now_ms
        if abs(dx) < 2.0:
            return False
        self.travel += abs(dx)
        step_dir = 1 if dx > 0 else -1
        min_leg = max(8.0, 0.07 * w)
        min_travel = max(50.0, 0.50 * w)
        if self.direction == 0:
            self.direction = step_dir
            self.leg = abs(dx)
        elif step_dir == self.direction:
            self.leg += abs(dx)
        elif self.leg >= min_leg:
            self.turns += 1
            self.direction = step_dir
            self.leg = abs(dx)
        if self.turns >= 2 and self.travel >= min_travel:
            if self.last_trigger_ms is None or now_ms - self.last_trigger_ms >= self.cooldown_ms:
                self.last_trigger_ms = now_ms
                self.reset()
                return True
        return False


class PointerFilter(QObject):
    """Do not clip antialiased edges with a one-bit QWidget mask."""
    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.passthrough = False
        self.rub = HeadRub()
        self._hit_cache = (None, None)
        self._last_state = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        if sys.platform == 'darwin' and QApplication.platformName() == 'cocoa':
            from mac_mouse import MacMouse
            self.mac = MacMouse()
        else:
            self.mac = None

    def _hit_image(self):
        pic = self.pet.picture
        key = pic.cacheKey()
        if self._hit_cache[0] != key:
            self._hit_cache = (key, pic.toImage())
        return self._hit_cache[1]

    def hit(self, local):
        p = self.pet
        if p.dock.active:
            if not (0 <= local.x() < p.width() and 0 <= local.y() < p.height()):
                return False
            inv = p.feedback.to_source if p.feedback.state == 'tap' else p.dock.to_source()
            pt = inv.map(QPointF(local))
            x, y = pt.x(), pt.y()
            if not (0 <= x < p.width() and 0 <= y < p.height()):
                return False
            im = self._hit_image()
            return im.pixelColor(int(x * im.width() / p.width()), int(y * im.height() / p.height())).alpha() >= 16
        if p.feedback.state == 'tap':
            local = p.feedback.to_source.map(QPointF(local))
        x, y = local.x(), local.y() + p.feedback.offset_y()
        if not (0 <= x < p.width() and 0 <= y < p.height()):
            return False
        im = self._hit_image()
        return im.pixelColor(int(x*im.width()/p.width()), int(y*im.height()/p.height())).alpha() >= 16

    def apply(self, ignore):
        if ignore == self.passthrough:
            return
        if self.mac:
            self.mac.set_ignore(self.pet, ignore)
        else:
            self.pet.windowHandle().setFlag(Qt.WindowTransparentForInput, ignore)
        self.passthrough = ignore

    def update_point(self, point):
        p = self.pet
        # Keep capture while dragging, even when the pointer leaves the artwork.
        self.apply(p.offset is None and not p.menu.isVisible() and not self.hit(point))

    def refresh(self):
        if self.pet.settings.through:
            self.timer.stop()
            self.apply(True)
            return
        p = self.pet
        gpos = QCursor.pos()
        p.dock.update_cursor(gpos)
        point = p.mapFromGlobal(gpos)
        quiet = (p.offset is None and not p.menu.isVisible() and not p.dock.active
                 and p.feedback.state == 'idle')
        state = (gpos.x(), gpos.y(), p.x(), p.y(), p.picture.cacheKey())
        if quiet and state == self._last_state:
            pass
        else:
            is_hit = self.hit(point)
            self.apply(p.offset is None and not p.menu.isVisible() and not is_hit)
            if quiet and p.idle and p.idle.actions.playable():
                if self.rub.feed(point.x(), point.y(), p.width(), p.height(),
                                 is_hit, time.monotonic_ns() // 1_000_000):
                    p.idle.actions.pet_head()
                self._last_state = state
            else:
                self.rub.reset()
                self._last_state = None
        near = p.rect().adjusted(-48, -48, 48, 48).contains(point)
        mid = p.rect().adjusted(-250, -250, 250, 250).contains(point)
        if p.dock.docked and p.rect().adjusted(-180, -100, 180, 100).contains(point):
            delay = 16
        else:
            delay = 16 if near else (50 if mid else 120)
        if self.timer.interval() != delay or not self.timer.isActive():
            self.timer.start(delay)

    def stop(self):
        self.timer.stop()
        self.rub.reset()
        self._hit_cache = (None, None)
        self._last_state = None
        self.apply(False)
