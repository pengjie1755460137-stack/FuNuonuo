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


def load_settings(path, extras=None):
    default = (100, True, None, True)
    if path is None:
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        scale, top, x, y = (data[key] for key in ("scale", "top", "x", "y"))
        if (type(scale) is int and 50 <= scale <= 200 and type(top) is bool
                and all(type(v) is int and abs(v) < 1_000_000 for v in (x, y))):
            remember = data.get("remember", True)
            if type(remember) is bool:
                if extras is not None:
                    opacity = data.get("opacity")
                    if type(opacity) is int and 20 <= opacity <= 100:
                        extras["opacity"] = opacity
                    extras["locked"] = data.get("locked") is True
                    extras["whirlwind"] = data.get("whirlwind") is True
                    extras["auto_walk"] = data.get("auto_walk", True) is True
                    from wander import (WALK_DIST_DEFAULT, WALK_DIST_KEYS,
                                        WALK_FREQ_DEFAULT, WALK_FREQ_KEYS)
                    walk_freq = data.get("walk_freq", WALK_FREQ_DEFAULT)
                    extras["walk_freq"] = walk_freq if walk_freq in WALK_FREQ_KEYS else WALK_FREQ_DEFAULT
                    walk_dist = data.get("walk_dist", WALK_DIST_DEFAULT)
                    extras["walk_dist"] = walk_dist if walk_dist in WALK_DIST_KEYS else WALK_DIST_DEFAULT
                    extras["edge_dock"] = data.get("edge_dock", True) is True
                    dock = data.get("dock")
                    extras["dock"] = dock if (remember and dock in ("left", "right")) else None
                return scale, top, QPoint(x, y) if remember else None, remember
    except FileNotFoundError:
        return default
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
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
        extras = {}
        # Import old preferences once. Earlier builds only accept seven preset values.
        if path and path.name == "window-v2.json" and not path.exists():
            path = path.with_name("window.json")
        self.scale, self.top, self.saved, self.remember = load_settings(path, extras)
        self.locked = extras.get("locked", False)
        self.whirlwind = extras.get("whirlwind", False)
        from wander import WALK_DIST_DEFAULT, WALK_DISTS, WALK_FREQ_DEFAULT, WALK_FREQS
        self.auto_walk = extras.get("auto_walk", True)
        self.walk_freq = extras.get("walk_freq", WALK_FREQ_DEFAULT)
        self.walk_dist = extras.get("walk_dist", WALK_DIST_DEFAULT)
        self.edge_dock = extras.get("edge_dock", True)
        self.saved_dock = extras.get("dock")
        self.opacity = extras.get("opacity", 100)
        self.through = False
        pet.setWindowOpacity(self.opacity / 100)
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
        self.sizes.addSeparator()
        self.custom = self.sizes.addAction("自定义…", lambda: pet.open_panel(1))
        self.sync_scale()
        self.walk_menu = pet.menu.addMenu("自主走动")
        self.walk_action = self.walk_menu.addAction("开启自主走动")
        self.walk_action.setCheckable(True)
        self.walk_action.setChecked(self.auto_walk)
        self.walk_action.triggered.connect(self.set_auto_walk)
        self.walk_menu.addSeparator()
        self.walk_freq_menu = self.walk_menu.addMenu("走动频率")
        self.walk_freq_group = QActionGroup(self)
        self.walk_freq_group.setExclusive(True)
        self.walk_freq_actions = {}
        for key, title in WALK_FREQS:
            act = self.walk_freq_menu.addAction(title + ("（默认）" if key == WALK_FREQ_DEFAULT else ""))
            act.setCheckable(True)
            act.setChecked(key == self.walk_freq)
            act.triggered.connect(lambda _, value=key: self.set_walk_freq(value))
            self.walk_freq_group.addAction(act)
            self.walk_freq_actions[key] = act
        self.walk_dist_menu = self.walk_menu.addMenu("走动距离")
        self.walk_dist_group = QActionGroup(self)
        self.walk_dist_group.setExclusive(True)
        self.walk_dist_actions = {}
        for key, title in WALK_DISTS:
            act = self.walk_dist_menu.addAction(title + ("（默认）" if key == WALK_DIST_DEFAULT else ""))
            act.setCheckable(True)
            act.setChecked(key == self.walk_dist)
            act.triggered.connect(lambda _, value=key: self.set_walk_dist(value))
            self.walk_dist_group.addAction(act)
            self.walk_dist_actions[key] = act
        self._sync_walk_menus()
        self._sync_wander(reschedule=True)
        self.lock_action = pet.menu.addAction("锁定位置")
        self.lock_action.setCheckable(True)
        self.lock_action.setChecked(self.locked)
        self.lock_action.triggered.connect(self.set_locked)
        self.pass_action = pet.menu.addAction("鼠标穿透")
        self.pass_action.setCheckable(True)
        self.pass_action.setEnabled(False)
        self.pass_action.triggered.connect(self.set_through)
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
            self.pet.performance.refresh()
        self.last = now

    def set_remember(self, value):
        self.remember = value
        self.save()

    def set_whirlwind(self, enabled):
        self.whirlwind = bool(enabled)
        self.save()

    def _sync_walk_menus(self):
        self.walk_action.setChecked(self.auto_walk)
        self.walk_freq_menu.setEnabled(self.auto_walk)
        self.walk_dist_menu.setEnabled(self.auto_walk)
        if self.walk_freq in self.walk_freq_actions:
            self.walk_freq_actions[self.walk_freq].setChecked(True)
        if self.walk_dist in self.walk_dist_actions:
            self.walk_dist_actions[self.walk_dist].setChecked(True)

    def _sync_wander(self, reschedule=False):
        if self.pet.idle:
            self.pet.idle.actions.wander.configure(
                freq=self.walk_freq, dist=self.walk_dist, reschedule=reschedule)

    def set_auto_walk(self, enabled):
        self.auto_walk = bool(enabled)
        self._sync_walk_menus()
        if not self.auto_walk and self.pet.idle and self.pet.idle.actions.run.wandering:
            self.pet.idle.actions.cancel()
        self.save()

    def set_walk_freq(self, freq):
        from wander import WALK_FREQ_KEYS
        if freq not in WALK_FREQ_KEYS:
            return
        self.walk_freq = freq
        self._sync_walk_menus()
        self._sync_wander(reschedule=True)
        self.save()

    def set_walk_dist(self, dist):
        from wander import WALK_DIST_KEYS
        if dist not in WALK_DIST_KEYS:
            return
        self.walk_dist = dist
        self._sync_walk_menus()
        self._sync_wander(reschedule=False)
        self.save()

    def set_edge_dock(self, enabled):
        self.edge_dock = bool(enabled)
        if not self.edge_dock and hasattr(self.pet, 'dock') and self.pet.dock.docked:
            self.pet.dock.undock_to_screen(animate=True)
        self.save()

    def save(self):
        self.changed.emit()
        if self.path is None:
            return
        p = self.pet.pos() if self.remember else QPoint()
        dock = self.pet.dock.side if (self.remember and hasattr(self.pet, "dock")) else None
        data = dict(scale=self.scale, top=self.top, x=p.x(), y=p.y(), remember=self.remember,
                    opacity=self.opacity, locked=self.locked, whirlwind=self.whirlwind,
                    auto_walk=self.auto_walk, walk_freq=self.walk_freq, walk_dist=self.walk_dist,
                    edge_dock=self.edge_dock, dock=dock)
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
        if p.panel and p.panel.isVisible():
            p.panel.sync()
        if not areas or not p.isVisible():
            return
        if p.offset is not None:
            self.schedule()
            return
        if p.dock.docked:
            area = screen_for(p.pos(), p.size(), areas)
            if area is None:
                p.dock.undock(animate=False)
                p.move(home(p.size(), areas[0]))
                self.save()
            else:
                old = p.pos()
                p.dock.snap_window(p.dock.side, area)
                if p.pos() != old:
                    self.save()
            self.apply_level()
            return
        pos = restore(p.pos(), p.size(), areas)
        if p.pos() != pos:
            log.info("屏幕变化后恢复窗口位置")
            p.move(pos)
            self.save()
        self.apply_level()

    def set_locked(self, enabled):
        if enabled:
            self.pet.cancel_gesture()
        self.locked = enabled
        self.lock_action.setChecked(enabled)
        self.save()

    def set_through(self, enabled):
        p = self.pet
        self.through = bool(enabled and p.can_hide())
        self.pass_action.setChecked(self.through)
        if p.isVisible():
            if self.through:
                p.cancel_gesture()
            p.pointer.refresh()
        self.changed.emit()

    def next_screen(self):
        areas = available()
        if len(areas) < 2:
            return
        p = self.pet
        old = screen_for(p.pos(), p.size(), areas)
        dest = areas[(areas.index(old)+1) % len(areas)] if old else areas[0]
        p.dock.undock(animate=False)
        p.show()
        p.move(home(p.size(), dest))
        p.raise_()
        self.save()

    def set_opacity(self, value, preview=False):
        self.opacity = max(20, min(100, value))
        self.pet.setWindowOpacity(self.opacity / 100)
        if preview:
            self.changed.emit()
        else:
            self.save()

    def sync_scale(self):
        self.sizes.setTitle(f"角色大小 · {self.scale}%")
        self.group.setExclusive(False)
        for value, action in self.actions.items():
            action.setChecked(value == self.scale)
        self.group.setExclusive(True)

    def resize_to(self, scale, preview=False):
        scale = max(50, min(200, scale))
        p = self.pet
        if p.idle and p.idle.actions.run.wandering:
            p.idle.actions.cancel()
        areas = available()
        if not areas:
            return
        area = screen_for(p.pos(), p.size(), areas) or areas[0]
        # Preserve the shoe baseline and horizontal centre except at screen edges.
        size = self.base * (scale/100)
        if p.dock.docked:
            from edge_dock import edge_x
            x = edge_x(p.dock.side, size, area)
            pos = QPoint(x, p.y() + p.height() // 2 - size.height() // 2)
        else:
            pos = p.pos() + QPoint(p.width()//2 - size.width()//2,
                                   round(p.height()*1209/1305) - round(size.height()*1209/1305))
        self.scale = scale
        self.sync_scale()
        p.setFixedSize(size)
        p.move(fit_position(pos, size, area))
        p.update()
        if preview:
            self.changed.emit()
        else:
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
