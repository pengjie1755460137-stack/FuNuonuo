"""Left/right screen-edge docking with tucked resting and cursor-approach peek."""
from PySide6.QtCore import QElapsedTimer, QObject, QPoint, QTimer, Qt
from PySide6.QtGui import QTransform

from preferences import available, fit_position, screen_for

SNAP_MARGIN = 8
DWELL_MS = 320


def smooth(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


def snap_edge(pos, size, area, margin=SNAP_MARGIN):
    """Return 'left' or 'right' when released within margin px of a screen edge."""
    if pos.x() <= area.x() + margin:
        return 'left'
    if pos.x() + size.width() >= area.x() + area.width() - margin:
        return 'right'
    return None


def edge_x(side, size, area):
    return area.x() if side == 'left' else area.x() + area.width() - size.width()


def inward_delta(side, dx):
    return dx if side == 'left' else -dx


def pull_threshold(width):
    return max(36, round(width * 0.24))


def dock_transform(width, height, side, amount, peek, pull=0.0, bounce=0.0):
    """Map upright widget pixels into the tilted, edge-embedded pose without mirroring."""
    s = 1. if side == 'right' else -1.
    u = smooth(amount)
    k = min(1.15, smooth(peek) + 0.16 * min(1., max(0., pull)))
    deg = -s * u * (38.0 - 6.0 * k)
    offset_x = (0.45 - 0.17 * k) * width
    tx = width * 0.5 + s * u * offset_x - s * u * bounce * width * 0.055
    ty = height * (0.50 + 0.03 * u)
    t = QTransform()
    t.translate(tx, ty)
    t.rotate(deg)
    t.translate(-width * 0.5, -height * 0.5)
    return t


class EdgeDock(QObject):
    """Animates edge embed/detach and hover peek without running an idle timer."""

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.side = None
        self.last_side = 'right'
        self.amount = 0.0
        self.target_amount = 0.0
        self.peek = 0.0
        self.target_peek = 0.0
        self.pull = 0.0
        self.near = False
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.dwell = QTimer(self)
        self.dwell.setSingleShot(True)
        self.dwell.timeout.connect(self.tuck)
        self.clock = QElapsedTimer()
        self.last_ms = 0

    @property
    def docked(self):
        return self.side is not None

    @property
    def active(self):
        return self.side is not None or self.amount > 0.001

    def tuck(self):
        if self.side is not None and not self.near:
            self.target_peek = 0.0
            self.ensure_animating()

    def ensure_animating(self):
        if self.amount != self.target_amount or self.peek != self.target_peek:
            if not self.timer.isActive():
                self.clock.start()
                self.last_ms = 0
                self.timer.start()

    def snap_window(self, side, area=None):
        p = self.pet
        areas = available()
        if area is None:
            area = (screen_for(p.pos(), p.size(), areas) or areas[0]) if areas else None
        if area is None:
            return
        x = edge_x(side, p.size(), area)
        y = fit_position(QPoint(x, p.y()), p.size(), area).y()
        p.move(x, y)

    def dock(self, side, animate=True, peek=None):
        if side not in ('left', 'right'):
            return
        self.dwell.stop()
        self.side = side
        self.last_side = side
        self.pull = 0.0
        self.target_amount = 1.0
        if not animate:
            self.amount = 1.0
        if peek is not None:
            p = float(max(0., min(1., peek)))
            self.target_peek = p
            if not animate:
                self.peek = p
        self.snap_window(side)
        if animate:
            self.ensure_animating()
        else:
            self.timer.stop()
        self.pet.sync_visibility()
        self.pet.update()

    def undock(self, animate=True):
        self.dwell.stop()
        self.side = None
        self.near = False
        self.pull = 0.0
        self.target_amount = 0.0
        self.target_peek = 0.0
        if not animate:
            self.amount = 0.0
            self.peek = 0.0
            self.timer.stop()
        else:
            self.ensure_animating()
        self.pet.sync_visibility()
        self.pet.update()

    def undock_to_screen(self, animate=True):
        p = self.pet
        if self.side is not None:
            areas = available()
            if areas:
                area = screen_for(p.pos(), p.size(), areas) or areas[0]
                inward = 42 if self.side == 'left' else -42
                p.move(fit_position(p.pos() + QPoint(inward, 0), p.size(), area))
        self.undock(animate=animate)

    def set_pull(self, ratio):
        value = max(0., min(1., float(ratio)))
        if value != self.pull:
            self.pull = value
            self.pet.update()

    def in_proximity(self, global_pos):
        if self.side is None:
            return False
        p = self.pet
        reach = max(125, int(p.width() * 0.92))
        if not (p.y() - 36 <= global_pos.y() <= p.y() + p.height() + 36):
            return False
        if self.side == 'left':
            return p.x() - 12 <= global_pos.x() <= p.x() + reach
        right_edge = p.x() + p.width()
        return right_edge - reach <= global_pos.x() <= right_edge + 12

    def update_cursor(self, global_pos):
        if self.side is None:
            return
        p = self.pet
        if p.settings.through:
            self.near = False
            self.dwell.stop()
            if self.target_peek != 0.0:
                self.target_peek = 0.0
                self.ensure_animating()
            return
        want = (self.in_proximity(global_pos) or p.menu.isVisible()
                or p.offset is not None or p.feedback.state == 'tap')
        self.near = want
        if want:
            self.dwell.stop()
            if self.target_peek != 1.0:
                self.target_peek = 1.0
                self.ensure_animating()
        elif self.target_peek > 0.0 and not self.dwell.isActive():
            self.dwell.start(DWELL_MS)

    def transform(self, bounce=0.0):
        p = self.pet
        side = self.side or self.last_side
        return dock_transform(p.width(), p.height(), side, self.amount,
                              self.peek, self.pull, bounce)

    def to_source(self, bounce=0.0):
        return self.transform(bounce).inverted()[0]

    def tick(self):
        now = self.clock.elapsed()
        dt = max(0.001, min(0.05, (now - self.last_ms) / 1000))
        self.last_ms = now
        if self.amount < self.target_amount:
            self.amount = min(self.target_amount, self.amount + dt / 0.20)
        elif self.amount > self.target_amount:
            self.amount = max(self.target_amount, self.amount - dt / 0.18)
        if self.peek < self.target_peek:
            self.peek = min(self.target_peek, self.peek + dt / 0.18)
        elif self.peek > self.target_peek:
            self.peek = max(self.target_peek, self.peek - dt / 0.28)
        if self.amount == self.target_amount and self.peek == self.target_peek:
            self.timer.stop()
        self.pet.update()

    def stop(self):
        self.timer.stop()
        self.dwell.stop()
