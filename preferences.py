"""Window preferences in logical screen coordinates."""
import json
import logging
from PySide6.QtCore import Signal

log = logging.getLogger("pet")
from time import time

from PySide6.QtCore import QObject, QPoint, QSaveFile, QIODevice, QTimer, Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QApplication

SCALES = (50, 75, 100, 125, 150, 175, 200)


def fit_position(pos, size, area):
    return QPoint(
        max(area.x(), min(pos.x(), area.x() + area.width() - size.width())),
        max(area.y(), min(pos.y(), area.y() + area.height() - size.height())),
    )


def home(size, area):
    return fit_position(area.bottomRight(), size, area.adjusted(0, 0, -20, -20))


def screen_for(pos, size, areas):
    center = pos + QPoint(size.width()//2, size.height()//2)
    return next((area for area in areas if area.contains(center)), None)


def restore(pos, size, areas):
    area = screen_for(pos, size, areas) if pos is not None else None
    return fit_position(pos, size, area) if area else home(size, areas[0])


def available():
    app = QApplication.instance()
    primary = app.primaryScreen()
    return [s.availableGeometry() for s in [primary] + [s for s in app.screens() if s != primary]
            if s and s.availableGeometry().isValid()]


def load_settings(path):
    default = (100, True, None, True)
    if path is None:
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        scale, top, x, y = (data[key] for key in ("scale", "top", "x", "y"))
        if (type(scale) is int and scale in SCALES and type(top) is bool
                and all(type(v) is int and abs(v) < 1_000_000 for v in (x, y))):
            remember = data.get("remember", True)
            if type(remember) is bool:
                return scale, top, QPoint(x, y) if remember else None, remember
    except FileNotFoundError:
        return default
    except (OSError, ValueError, KeyError, TypeError):
        pass
    log.warning("窗口设置无法读取，已恢复默认值")
    return default


def read_settings(path):
    return load_settings(path)[:3]


class WindowSettings(QObject):
    changed = Signal()

    def __init__(self, pet, path):
        super().__init__(pet)
        self.pet = pet
        self.path = path
        self.base = pet.size()
        self.scale, self.top, self.saved, self.remember = load_settings(path)
        pet.setFixedSize(self.base * (self.scale/100))
        pet.setWindowFlag(Qt.WindowStaysOnTopHint, self.top)
        self.sizes = pet.menu.addMenu("角色大小")
        self.group = QActionGroup(self)
        self.actions = {}
        for scale in SCALES:
            action = self.sizes.addAction(f"{scale}%" + ("（默认）" if scale == 100 else ""))
            self.group.addAction(action)
            action.setCheckable(True)
            action.setChecked(scale == self.scale)
            action.triggered.connect(lambda _, value=scale: self.resize_to(value))
            self.actions[scale] = action
        self.pin = pet.menu.addAction("始终置顶")
        self.pin.setCheckable(True)
        self.pin.setChecked(self.top)
        self.pin.triggered.connect(self.set_top)
        self.notice = pet.menu.addAction("设置保存失败，仅本次有效")
        self.notice.setEnabled(False)
        self.notice.setVisible(False)
        pet.menu.addSeparator()
        self.recheck = QTimer(self)
        self.recheck.setSingleShot(True)
        self.recheck.timeout.connect(self.recover)
        app = QApplication.instance()
        for screen in app.screens():
            self.watch(screen)
        app.screenAdded.connect(self.watch)
        app.screenRemoved.connect(self.schedule)
        app.primaryScreenChanged.connect(self.schedule)
        app.applicationStateChanged.connect(self.schedule)
        self.last = time()
        self.heartbeat = QTimer(self)
        self.heartbeat.timeout.connect(self.check_wake)
        self.heartbeat.start(2000)

    def watch(self, screen):
        screen.availableGeometryChanged.connect(self.schedule)
        screen.geometryChanged.connect(self.schedule)
        self.schedule()

    def schedule(self):
        self.recheck.start(250)

    def check_wake(self):
        now = time()
        if now - self.last > 6:
            self.schedule()
        self.last = now

    def set_remember(self, value):
        self.remember = value
        self.save()

    def save(self):
        self.changed.emit()
        if self.path is None:
            return
        p = self.pet.pos() if self.remember else QPoint()
        data = dict(scale=self.scale, top=self.top, x=p.x(), y=p.y(), remember=self.remember)
        payload = json.dumps(data, indent=2).encode()
        try:
            self.path.parent.mkdir(exist_ok=True, parents=True)
            f = QSaveFile(str(self.path))
            ok = (f.open(QIODevice.WriteOnly) and f.write(payload) == len(payload)
                  and f.commit())
        except OSError:
            ok = False
        if not ok and not self.notice.isVisible():
            log.warning("无法写入窗口设置")
        self.notice.setVisible(not ok)

    def recover(self):
        p = self.pet
        areas = available()
        if not areas or not p.isVisible():
            return
        if p.offset is not None:
            self.schedule()
            return
        pos = restore(p.pos(), p.size(), areas)
        if p.pos() != pos:
            log.info("屏幕变化后恢复窗口位置")
            p.move(pos)
            self.save()
        self.apply_level()

    def resize_to(self, scale):
        p = self.pet
        areas = available()
        if not areas:
            return
        area = screen_for(p.pos(), p.size(), areas) or areas[0]
        # Preserve the shoe baseline and horizontal centre except at screen edges.
        size = self.base * (scale/100)
        pos = p.pos() + QPoint(p.width()//2 - size.width()//2,
                               round(p.height()*1209/1305) - round(size.height()*1209/1305))
        self.scale = scale
        self.actions[scale].setChecked(True)
        p.setFixedSize(size)
        p.move(fit_position(pos, size, area))
        p.update()
        self.save()

    def apply_level(self):
        if self.pet.pointer.mac:
            self.pet.pointer.mac.set_top(self.pet, self.top)

    def set_top(self, enabled):
        p = self.pet
        self.top = enabled
        self.pin.setChecked(enabled)
        if p.pointer.mac:
            # Qt.Tool creates a floating NSPanel even without the Qt topmost flag.
            self.apply_level()
        else:
            pos = p.pos()
            visible = p.isVisible()
            p.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
            if visible:
                p.show()
            p.move(pos)
        self.save()
