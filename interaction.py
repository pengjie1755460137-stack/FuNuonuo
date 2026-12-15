"""Pointer gestures and lightweight feedback layered over the approved idle."""
from actions import DRAG
from math import cos, pi, sin
import sys

from PySide6.QtCore import QObject, QPointF, QRectF, QElapsedTimer, QTimer, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication


def smooth(t):
    t = min(1., max(0., t))
    return t * t * (3 - 2 * t)


class Feedback(QObject):
    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.state = 'idle'
        self.clock = QElapsedTimer()
        self.height = self.start_height = 0.
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    def enter(self, state):
        self.state = state
        if state == "tap":
            self.height = 0.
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
        elif self.state == 'tap' and t >= 820:
            self.enter('idle')
        self.pet.update()

    def offset_y(self):
        if self.pet.idle and self.pet.idle.actions.active in DRAG:
            return 0.
        return round(self.height*self.pet.height()/100)/2

    def draw(self, painter):
        if self.state == 'idle' or (self.pet.idle and self.pet.idle.actions.active in DRAG):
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
        painter.translate(0, -round(self.height*scale*2)/2)
        painter.drawPixmap(self.pet.rect(), self.pet.picture)
        painter.restore()
        if self.state != 'tap':
            return
        painter.scale(scale, scale)
        for i, (x, y, size) in enumerate(((145, 68, 1.), (39, 56, .75), (158, 94, .65))):
            u = (self.clock.elapsed() - 95*i)/630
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


class PointerFilter(QObject):
    """Do not clip antialiased edges with a one-bit QWidget mask."""
    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.passthrough = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        if sys.platform == 'darwin' and QApplication.platformName() == 'cocoa':
            from mac_mouse import MacMouse
            self.mac = MacMouse()
        else:
            self.mac = None

    def hit(self, local):
        p = self.pet
        x, y = local.x(), local.y() + p.feedback.offset_y()
        if not (0 <= x < p.width() and 0 <= y < p.height()):
            return False
        im = p.picture.toImage()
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
        point = self.pet.mapFromGlobal(QCursor.pos())
        self.update_point(point)
        near = self.pet.rect().adjusted(-48, -48, 48, 48).contains(point)
        delay = 12 if near else (48 if self.pet.rect().adjusted(-250,-250,250,250).contains(point) else 90)
        if self.timer.interval() != delay or not self.timer.isActive():
            self.timer.start(delay)

    def stop(self):
        self.timer.stop()
        self.apply(False)
