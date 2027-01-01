"""FuNuonuo — local, animated desktop companion."""
from pathlib import Path
import os
import sys
import logging
import time
from click_voice import ClickVoice, MacVoice
from runtime import Instance, begin_log
from settings_panel import Panel
from glass import GlassMenu
from actions import (CATALOG, CATEGORIES, CLICK_FURIOUS, CLICK_NORMAL,
                     CLICK_PROTEST, IDLE_AUTO, IDLE_INTERVAL_DEFAULT,
                     IDLE_INTERVAL_MAX, IDLE_INTERVAL_MIN, IDLE_MODES,
                     IDLE_REST, MENU_INTERACTIVE)
from accessories import CATALOG as ACCESSORY_CATALOG
from window_controls import IdleIntervalControl
import characters
from wardrobe import BUILTIN
log = logging.getLogger("pet")

from PySide6.QtCore import QEvent, QPoint, Qt, QStandardPaths, QTimer
from PySide6.QtGui import QActionGroup, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QMessageBox, QSystemTrayIcon,
                               QWidget, QWidgetAction)

from preferences import WindowSettings, available, fit_position, home, restore, screen_for
from edge_dock import EdgeDock, edge_x, inward_delta, pull_threshold, snap_edge
from idle import CACHE, Idle
from performance import Performance
from interaction import Feedback, PointerFilter
from snow_effect import SnowSplatOverlay

VERSION = "0.1.0"
PORTRAIT = Path(__file__).resolve().parent / "work/red/正面.png"


class Pet(QWidget):
    offset = None

    def __init__(self, portrait=PORTRAIT, idle_folder=None, settings_path=None, resource_root=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("弗糯糯")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.picture = QPixmap(str(portrait))
        if self.picture.isNull():
            raise ValueError(f"无法读取正面图，请检查文件：\n{portrait}")
        self.setFixedSize(self.picture.size().scaled(200, 200, Qt.KeepAspectRatio))
        self.idle = Idle(self, idle_folder, resource_root, VERSION) if idle_folder is not None else None
        self.painted = 0
        self.last_painted = None
        self.performance = Performance(self, settings_path.parent/'performance.json' if settings_path else None)
        self.placed = False
        self.voice = ClickVoice()
        self.dock = EdgeDock(self)
        self.feedback = Feedback(self)
        self.pointer = PointerFilter(self)
        self.snow = SnowSplatOverlay(self)
        self.probe = None
        self.offset = None
        self.dragged = False
        self.menu = GlassMenu(self)
        self.updates = None
        self.panel = self.tray = self.login = self.log_dir = None
        self.menu.addAction("弗糯糯 v"+VERSION).setEnabled(False)
        self.panel_action = self.menu.addAction("设置…", self.open_panel)
        self.outfit_menu = self.menu.addMenu("皮肤")
        self.outfit_menu.aboutToShow.connect(self.sync_outfit_menu)
        self.outfit_group = QActionGroup(self)
        self.outfit_group.setExclusive(True)
        self.outfit_items = {}
        self._outfit_sig = None
        self.accessory_menu = self.menu.addMenu("配饰")
        self.accessory_menu.aboutToShow.connect(self.sync_accessory_menu)
        self.accessory_items = {}
        for acc_key, info in ACCESSORY_CATALOG.items():
            act = self.accessory_menu.addAction(
                info['name'], lambda checked=False, k=acc_key: self._toggle_accessory(k))
            act.setCheckable(True)
            self.accessory_items[acc_key] = act
        self.motion_menu = self.menu.addMenu("手动动作")
        self.motion_items = {}
        self.idle_mode_group = QActionGroup(self)
        self.idle_mode_group.setExclusive(True)
        self.idle_mode_items = {}
        self.idle_submenu = idle_submenu = self.motion_menu.addMenu("待机")
        for mode, title in IDLE_MODES:
            act = idle_submenu.addAction(title, lambda checked=False, m=mode: self.idle.actions.set_idle_mode(m))
            act.setCheckable(True)
            self.idle_mode_group.addAction(act)
            self.idle_mode_items[mode] = act
            if mode == IDLE_REST:
                idle_submenu.addSeparator()
        idle_submenu.addSeparator()
        initial_interval = self.idle.actions.idle_interval if self.idle else IDLE_INTERVAL_DEFAULT
        self.idle_interval_control = IdleIntervalControl(IDLE_INTERVAL_MIN, IDLE_INTERVAL_MAX, initial_interval)
        self.idle_interval_control.changed.connect(self._set_idle_interval)
        self.idle_interval_action = QWidgetAction(idle_submenu)
        self.idle_interval_action.setDefaultWidget(self.idle_interval_control)
        idle_submenu.addAction(self.idle_interval_action)
        click_submenu = self.motion_menu.addMenu("点击回应")
        for key in (*CLICK_NORMAL, CLICK_PROTEST, CLICK_FURIOUS):
            if key == CLICK_PROTEST:
                click_submenu.addSeparator()
            self.motion_items[key] = click_submenu.addAction(
                CATALOG[key][1], lambda checked=False, k=key: self.idle.actions.manual_play(k))
        interactive_submenu = self.motion_menu.addMenu("互动动作")
        for key in MENU_INTERACTIVE:
            self.motion_items[key] = interactive_submenu.addAction(
                CATALOG[key][1], lambda checked=False, k=key: self.idle.actions.manual_play(k))
        self.menu.aboutToShow.connect(self.sync_visibility)
        self.menu.aboutToHide.connect(lambda: self.dock.update_cursor(QCursor.pos()))
        self.motion_menu.setEnabled(False)
        if self.idle:
            self.idle.changed.connect(self.sync_motion_menu)
        self.visibility_action = self.menu.addAction("隐藏桌宠", self.toggle_visible)
        self.visibility_action.setEnabled(False)
        self.menu.addSeparator()
        self.settings = WindowSettings(self, settings_path)
        self.reset_action = self.menu.addAction("回到主屏右下角", self.find_pet)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("退出弗糯糯", self.close)
        self.sync_outfit_menu()
        self.sync_accessory_menu()

    def open_panel(self, index=0):
        if self.panel is None:
            self.panel = Panel(self)
        self.panel.open_page(int(index))

    def can_hide(self):
        return bool(self.tray and self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable())

    def _set_idle_interval(self, seconds):
        if self.idle and seconds != self.idle.actions.idle_interval:
            self.idle.actions.set_idle_interval(seconds)

    def _select_outfit(self, appearance, pack_key=None):
        idle = self.idle
        if not idle or idle.job:
            return
        if appearance == characters.PANG:
            idle.select_appearance(characters.PANG)
        else:
            if idle.appearance != characters.ORIGINAL:
                if not idle.select_appearance(characters.ORIGINAL):
                    return
            if pack_key is not None and idle.key != pack_key:
                idle.select(pack_key)
        self.sync_outfit_menu()

    def _toggle_accessory(self, acc_key):
        idle = self.idle
        if not idle or idle.job:
            self.sync_accessory_menu()
            return
        idle.accessories.toggle(acc_key, animate=True)
        self.sync_accessory_menu()

    def sync_accessory_menu(self):
        idle = self.idle
        enabled = bool(idle and not idle.job)
        self.accessory_menu.setEnabled(enabled)
        for acc_key, act in self.accessory_items.items():
            act.setEnabled(enabled)
            act.setChecked(bool(idle and idle.accessories.has(acc_key)))

    def sync_outfit_menu(self):
        menu = self.outfit_menu
        idle = self.idle
        if not idle:
            if self._outfit_sig != ('none',):
                for act in list(self.outfit_group.actions()):
                    self.outfit_group.removeAction(act)
                menu.clear()
                self.outfit_items = {}
                menu.addAction("打开皮肤与动作…", lambda: self.open_panel(2))
                self._outfit_sig = ('none',)
            return
        busy = bool(idle.job)
        extra_keys = tuple(k for k in idle.library.choices() if k != BUILTIN)
        # Check disk presence only — never trigger lazy idle.pang decoding at startup.
        pang_ok = characters.PANG_ART.exists()
        struct_sig = (extra_keys, pang_ok)
        full_sig = (idle.appearance, idle.key, busy, extra_keys, pang_ok)
        if self._outfit_sig == full_sig:
            return
        # Update checks/enabled states in place when the structure hasn't changed
        # (especially while the submenu is open so actions are never torn down under cursor).
        if self._outfit_sig is not None and self._outfit_sig[3:] == struct_sig and self.outfit_items:
            self.outfit_group.setExclusive(False)
            for item_key, act in self.outfit_items.items():
                if item_key == 'original':
                    act.setChecked(idle.uses_outfit and idle.key == BUILTIN)
                    act.setEnabled(not busy)
                elif item_key == characters.PANG:
                    act.setChecked(idle.is_pang)
                    act.setEnabled(pang_ok and not busy)
                else:
                    act.setChecked(idle.uses_outfit and idle.key == item_key)
                    act.setEnabled(not busy)
            self.outfit_group.setExclusive(True)
            self._outfit_sig = full_sig
            return
        for act in list(self.outfit_group.actions()):
            self.outfit_group.removeAction(act)
        menu.clear()
        self.outfit_items = {}

        def add_choice(item_key, title, checked, enabled, appearance, pack_key=None):
            act = menu.addAction(
                title, lambda checked=False, ap=appearance, pk=pack_key: self._select_outfit(ap, pk))
            act.setCheckable(True)
            act.setChecked(checked)
            act.setEnabled(enabled and not busy)
            self.outfit_group.addAction(act)
            self.outfit_items[item_key] = act
            return act

        add_choice('original', characters.APPEARANCES[characters.ORIGINAL],
                   idle.uses_outfit and idle.key == BUILTIN, True,
                   characters.ORIGINAL, BUILTIN)
        for key in extra_keys:
            try:
                name = idle.library.info(key)['name']
            except Exception:
                name = key
            add_choice(key, name, idle.uses_outfit and idle.key == key, True,
                       characters.ORIGINAL, key)
        pang_act = add_choice(characters.PANG, characters.APPEARANCES[characters.PANG],
                              idle.is_pang, pang_ok, characters.PANG)
        if not pang_ok:
            pang_act.setToolTip('图片不可用')
        menu.addSeparator()
        menu.addAction("打开皮肤与动作…", lambda: self.open_panel(2))
        self._outfit_sig = full_sig

    def sync_motion_menu(self):
        idle = self.idle
        if idle:
            head = (idle.appearance, idle.key, bool(idle.job))
            if self._outfit_sig is None or self._outfit_sig[:3] != head:
                self.sync_outfit_menu()
            self.sync_accessory_menu()
        self.motion_menu.menuAction().setVisible(True)
        enabled = bool(idle and idle.actions.playable())
        self.motion_menu.setEnabled(enabled)
        if idle and hasattr(self, 'idle_mode_items'):
            current = idle.actions.idle_mode
            if current in self.idle_mode_items:
                self.idle_mode_items[current].setChecked(True)
        if idle and hasattr(self, 'idle_interval_control'):
            self.idle_interval_control.sync(idle.actions.idle_interval)
            self.idle_interval_control.setEnabled(enabled)

    def sync_visibility(self):
        self.sync_outfit_menu()
        self.sync_accessory_menu()
        self.sync_motion_menu()
        self.dock.update_cursor(QCursor.pos())
        self.settings.pass_action.setEnabled(self.can_hide() or self.settings.through)
        self.visibility_action.setText("隐藏桌宠" if self.isVisible() else "显示桌宠")
        self.visibility_action.setEnabled(self.can_hide() or not self.isVisible())
        if self.panel and self.panel.isVisible():
            self.panel.sync()

    def dock_to(self, side, animate=True, peek=1.0):
        self.offset = None
        self.dragged = False
        if self.idle:
            self.idle.note_interaction()
            self.idle.cancel_plush_snack()
            self.idle.actions.cancel()
        self.feedback.enter("idle")
        self.dock.dock(side, animate=animate, peek=peek)
        self.settings.save()

    def undock_from_edge(self, animate=True):
        self.offset = None
        self.dragged = False
        self.dock.undock_to_screen(animate=animate)
        self.settings.save()

    def reveal(self):
        self.show()
        self.settings.recover()
        self.raise_()
        log.info("显示桌宠")

    def toggle_visible(self):
        if not self.isVisible():
            self.reveal()
        elif self.can_hide():
            self.hide()
            log.info("隐藏桌宠")

    def find_pet(self):
        if self.settings.through:
            self.settings.set_through(False)
        self.reveal()
        self.reset_position()

    def showEvent(self, event):
        super().showEvent(event)
        self.performance.refresh()
        self.sync_visibility()
        if not self.placed:
            areas = available()
            if areas:
                self.move(restore(self.settings.saved, self.size(), areas))
                if (self.settings.saved_dock in ("left", "right")
                        and self.settings.saved is not None
                        and screen_for(self.settings.saved, self.size(), areas) is not None):
                    self.dock.dock(self.settings.saved_dock, animate=False, peek=0.0)
            self.placed = True
        if self.idle:
            self.idle.start()
        if QApplication.platformName() != "offscreen":
            self.settings.apply_level()
            self.pointer.refresh()

    def hideEvent(self, event):
        self.voice.reset()
        self.performance.poll.stop()
        self.pointer.stop()
        self.offset = None
        self.dock.stop()
        self.snow.stop()
        self.feedback.enter("idle")
        if self.idle:
            self.idle.stop()
        super().hideEvent(event)
        self.sync_visibility()

    def reset_position(self):
        self.offset = None
        self.dock.undock(animate=False)
        if self.idle:
            self.idle.actions.cancel()
        self.feedback.enter("idle")
        areas = available()
        if areas:
            self.move(home(self.size(), areas[0]))
            self.raise_()
            self.settings.save()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            self.feedback.draw(painter)

        if self.idle and self.idle.timer.isActive() and self.last_painted != self.idle.slot:
            self.painted += 1
            self.last_painted = self.idle.slot
        if self.probe and self.idle and self.idle.slot >= 0:
            self.probe.record(self.idle.slot)

    def cancel_gesture(self):
        self.pointer.rub.reset()
        captured = self.offset is not None and self.dragged
        self.offset = None
        self.dock.set_pull(0.0)
        if self.idle and (captured or self.idle.actions.run.gait):
            self.idle.actions.cancel()
        if captured:
            self.settings.save()
        self.feedback.enter('idle')

    def event(self, event):
        if (event.type() in (QEvent.UngrabMouse, QEvent.WindowDeactivate)
                and self.offset is not None):
            self.cancel_gesture()
        return super().event(event)

    def mousePressEvent(self, event):
        self.pointer.rub.reset()
        point = event.globalPosition().toPoint()
        if event.button() == Qt.RightButton and self.pointer.unlock_at(event.position()):
            return
        if event.button() == Qt.RightButton and self.offset is not None:
            self.cancel_gesture()
            self.menu.popup(point)
            return
        if self.settings.through or not self.pointer.hit(event.position()):
            return
        self.pointer.apply(False)
        if self.idle and self.idle.actions.run.gait:
            self.cancel_gesture()
        if event.button() == Qt.LeftButton:
            if self.idle:
                self.idle.note_interaction()
            self.press_point = point
            self.dragged = False
            self.offset = point - self.pos()
        elif event.button() == Qt.RightButton:
            self.offset = None
            if self.feedback.state in ("held", "lift"):
                if self.idle:
                    self.idle.actions.land()
                self.feedback.enter("land")
            self.menu.popup(point)

    def mouseMoveEvent(self, event):
        if self.offset is None:
            return
        if not event.buttons() & Qt.LeftButton:
            self.cancel_gesture()
            return
        point = event.globalPosition().toPoint()
        if self.settings.locked:
            return
        if self.dock.docked:
            if not self.dragged:
                if (point - self.press_point).manhattanLength() < QApplication.startDragDistance():
                    return
                self.voice.reset()
                self.dragged = True
            areas = available()
            if not areas:
                return
            area = (QApplication.screenAt(point).availableGeometry()
                    if QApplication.screenAt(point)
                    else (screen_for(self.pos(), self.size(), areas) or areas[0]))
            inward = inward_delta(self.dock.side, point.x() - self.press_point.x())
            threshold = pull_threshold(self.width())
            if inward < threshold:
                x = edge_x(self.dock.side, self.size(), area)
                y = fit_position(QPoint(x, point.y() - self.offset.y()), self.size(), area).y()
                self.move(x, y)
                self.dock.set_pull(max(0., inward) / threshold)
                return
            self.dock.undock(animate=True)
            self.move(fit_position(point - self.offset, self.size(), area))
            clips = self.idle.actions if self.idle else None
            if clips:
                clips.lift()
            self.feedback.enter("lift")
            return
        first = not self.dragged
        if first:
            delta = point - self.press_point
            if delta.manhattanLength() < QApplication.startDragDistance():
                return
            self.voice.reset()
            self.dragged = True
        old_x = self.x()
        screen = QApplication.screenAt(point)
        if screen:
            self.move(fit_position(point - self.offset, self.size(), screen.availableGeometry()))
        clips = self.idle.actions if self.idle else None
        if first:
            if (clips and abs(delta.x()) >= abs(delta.y())
                    and clips.run.begin(delta.x())):
                return
            if clips:
                clips.lift()
            self.feedback.enter("lift")
        elif clips and clips.run.gait:
            clips.run.move(self.x()-old_x, self.height())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.offset is not None:
            self.offset = None
            if self.idle:
                self.idle.note_interaction()
            if self.dragged:
                if self.dock.docked:
                    self.dock.set_pull(0.0)
                    self.settings.save()
                else:
                    areas = available()
                    area = screen_for(self.pos(), self.size(), areas) or (areas[0] if areas else None)
                    edge = snap_edge(self.pos(), self.size(), area) if (self.settings.edge_dock and area) else None
                    if edge is not None:
                        if self.idle:
                            self.idle.actions.cancel()
                        self.feedback.enter("idle")
                        self.dock.dock(edge, animate=True, peek=1.0)
                        self.settings.save()
                    elif self.idle and self.idle.actions.run.gait:
                        self.idle.actions.run.gait.release()
                        self.idle.timer.start(1)
                        self.settings.save()
                    else:
                        if self.idle:
                            self.idle.actions.land()
                        self.feedback.enter("land")
                        self.settings.save()
            elif ((event.globalPosition().toPoint()-self.press_point).manhattanLength()
                  < QApplication.startDragDistance() and self.pointer.hit(event.position())):
                now = event.timestamp() or time.monotonic_ns() // 1_000_000
                self.voice.click(now)
                self.feedback.enter("tap")
                if self.idle:
                    self.idle.actions.click_response(self.voice.tier)

    def closeEvent(self, event):
        self.voice.reset()
        self.performance.poll.stop()
        self.pointer.stop()
        self.dock.stop()
        self.snow.stop()
        self.feedback.enter("idle")
        self.settings.heartbeat.stop()
        self.settings.recheck.stop()
        if self.idle:
            self.idle.stop()
            self.idle.release.stop()
        if self.panel is not None:
            self.panel.close()
        if self.updates is not None:
            self.updates.stop.set()
            self.updates.poll.stop()
            self.updates.period.stop()
        self.settings.save()
        self.menu.hide()
        event.accept()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("弗糯糯")
    app.setApplicationVersion(VERSION)
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    checks = {"--verify-a01", "--verify-input", "--verify-settings", "--verify-restart"}
    checks.update({"--verify-manager", "--verify-wardrobe"})
    checks.update({"--verify-updates", "--verify-endurance", "--verify-stress"})
    endurance = "--verify-endurance" in sys.argv
    stress = "--verify-stress" in sys.argv
    update_test = "--verify-updates" in sys.argv
    wardrobe_test = "--verify-wardrobe" in sys.argv
    checks.add("--verify-actions")
    action_test = "--verify-actions" in sys.argv
    checks.add("--verify-edge")
    edge_test = "--verify-edge" in sys.argv
    testing = bool(checks.intersection(sys.argv))
    if testing:
        # Route every verifier, including its update cache, away from live settings.
        folder = Path(os.environ.get("FUNUONUO_VERIFY_ROOT") or folder / "verification")
        folder.mkdir(parents=True, exist_ok=True)
    manager = "--verify-manager" in sys.argv
    if stress or endurance:
        import tempfile
        folder = folder / ("stress-check" if stress else "endurance-check")
        folder.mkdir(parents=True, exist_ok=True)
        isolated = tempfile.TemporaryDirectory(dir=folder)
    if action_test:
        folder = folder / 'action-check'
        folder.mkdir(parents=True, exist_ok=True)
    if edge_test:
        folder = folder / 'edge-check'
        folder.mkdir(parents=True, exist_ok=True)
    if manager:
        folder = folder / "manager-check"
    if update_test:
        folder = folder / "update-check"
    app.setQuitOnLastWindowClosed(False)
    if not testing or manager:
        try:
            instance = Instance(folder)
            if not instance.acquire(lambda: pet.reveal()):
                return 0
        except OSError:
            QMessageBox.warning(None, "无法启动", "请检查弗糯糯配置目录的读写权限。")
            return 1
        logged = begin_log(folder / "logs", VERSION)
        app.aboutToQuit.connect(lambda: log.info("退出"))

    settings_path = None if testing and not manager else folder / "window.json"
    if not testing:
        settings_path = folder / "window-v2.json"
    if "--verify-settings" in sys.argv or "--verify-restart" in sys.argv:
        settings_path = folder / "settings-check" / "window.json"
    if stress or endurance:
        settings_path = Path(isolated.name) / "window.json"
    try:
        root = folder / "wardrobe" if not testing else None
        if stress or endurance:
            root = Path(isolated.name) / "wardrobe"
        if wardrobe_test:
            root = folder / "wardrobe-check" / "library"
        pet = Pet(idle_folder=CACHE, settings_path=settings_path, resource_root=root)
    except ValueError as error:
        log.error("正面图加载失败")
        QMessageBox.critical(None, "弗糯糯无法启动", str(error))
        return 1
    if (not testing or action_test or wardrobe_test) and app.platformName() == "cocoa":
        try:
            pet.voice.player = MacVoice(volume=0 if testing else 0.65)
            QTimer.singleShot(350, pet.voice.player.warm)
        except (OSError, AttributeError):
            log.warning("点击音效不可用，继续静音运行")
    if testing and not (stress or endurance):
        pet.performance.mode = "quality"
    if not testing:
        from runtime import track_session
        track_session(app, folder)
    if not testing or manager:
        if logged:
            pet.log_dir = folder / "logs"
        app.aboutToQuit.connect(pet.settings.save)
        if pet.pointer.mac and getattr(sys, 'frozen', False):
            from mac_services import Login, on_reopen
            app.reopen_handler = on_reopen(pet.reveal)
            try:
                from runtime import LoginPreference
                pet.login = LoginPreference(Login(), Path.home() / "Library/LaunchAgents",
                                            Path(sys.executable).parents[2])
            except (OSError, AttributeError):
                log.warning("系统登录项不可用")
    from update_center import Center, WORKER as UPDATE_WORKER
    pet.updates = Center(pet,folder,VERSION,schedule=not testing)
    app.aboutToQuit.connect(pet.updates.stop.set)
    def shutdown_pools():
        from idle import POOL as IDLE_POOL
        from actions import POOL as ACTION_POOL
        for pool in (IDLE_POOL, ACTION_POOL, UPDATE_WORKER):
            pool.shutdown(wait=False, cancel_futures=True)
    app.aboutToQuit.connect(shutdown_pools)
    app_icon = QIcon(pet.idle.original)
    app.setWindowIcon(app_icon)
    if "--verify-a01" in sys.argv or endurance:
        pet.idle.actions.auto = False
    if "--verify-a01" in sys.argv:
        from playback_check import Probe
        pet.probe = Probe(pet, folder)
    if "--verify-input" in sys.argv:
        from input_check import start
        start(pet, folder)
    tray = None
    if settings_path is not None and QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(app_icon, pet)
        tray.setToolTip("弗糯糯")
        tray.setContextMenu(pet.menu)
        pet.tray = tray
        tray.show()
        pet.updates.notice.connect(lambda msg: tray.showMessage("弗糯糯",msg))
    if manager:
        from manager_check import start as verify_manager
        verify_manager(pet, folder)
    if "--verify-settings" in sys.argv or "--verify-restart" in sys.argv:
        from settings_check import start
        start(pet, "--verify-restart" in sys.argv, tray)
    if wardrobe_test:
        from wardrobe_check import start as check_resources
        check_resources(pet, root.parent)
    if update_test:
        from update_check import start as check_updates
        check_updates(pet, folder)
    if stress or endurance:
        from performance_check import start as check_performance
        check_performance(pet, folder, endurance)
    if action_test:
        from action_check import start as check_actions
        check_actions(pet, folder)
    if edge_test:
        from edge_check import start as check_edge
        check_edge(pet, folder)
    pet.show()
    if not testing and "--settings" in sys.argv:
        pet.open_panel(2)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
