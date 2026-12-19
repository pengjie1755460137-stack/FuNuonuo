"""Opt-in packaged Cocoa check for screen-edge docking and cursor-approach peek."""
import time
import traceback
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from edge_dock import edge_x, pull_threshold
from preferences import available
from snapshots import atomic_json


def start(pet, folder):
    report = dict(version=QApplication.applicationVersion(), backend=QApplication.platformName())
    area = available()[0]

    def send(kind, local, button=Qt.LeftButton):
        held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
        QApplication.sendEvent(pet, QMouseEvent(kind, local, pet.mapToGlobal(local),
                               Qt.NoButton if kind == QEvent.MouseMove else button,
                               held, Qt.NoModifier))

    def until(fn, timeout=5):
        end = time.monotonic() + timeout
        while not fn():
            if time.monotonic() > end:
                raise TimeoutError((pet.dock.side, pet.dock.amount, pet.dock.peek, pet.pos().toTuple()))
            yield 16

    def sequence():
        yield from until(lambda: pet.idle.timer.isActive() and bool(pet.idle.frames))
        pet.pointer.timer.stop()
        # 1. Verify Window Settings switch
        pet.open_panel(1)
        yield 220
        assert pet.panel.edge_dock.isChecked()
        pet.panel.grab().save(str(folder / 'window-settings.png'))
        pet.panel.edge_dock.click()
        assert not pet.settings.edge_dock
        pet.panel.edge_dock.click()
        assert pet.settings.edge_dock
        pet.panel.close()
        report['settings_switch'] = True

        # 2. Verify right-click 边缘贴靠 submenu
        pet.menu.popup(pet.pos() - QPoint(220, 40))
        yield 180
        pet.menu.setActiveAction(pet.dock_menu.menuAction())
        yield from until(pet.dock_menu.isVisible, 2)
        report['dock_menu'] = [a.text() for a in pet.dock_menu.actions() if a.text()]
        assert report['dock_menu'] == ['贴到左边缘', '贴到右边缘', '回到桌面']
        pet.dock_menu.grab().save(str(folder / 'dock-menu.png'))
        pet.dock_menu.hide()
        pet.menu.hide()

        # 3. Drag to right edge -> auto-dock
        c = pet.rect().center()
        pet.move(area.right() - pet.width() - 30, area.center().y() - pet.height() // 2)
        send(QEvent.MouseButtonPress, c)
        send(QEvent.MouseMove, c + QPoint(35, 0))
        send(QEvent.MouseButtonRelease, c)
        yield from until(lambda: pet.dock.amount == 1.0 and pet.dock.peek == 1.0)
        assert pet.dock.side == 'right' and pet.x() == edge_x('right', pet.size(), area)
        pet.grab().save(str(folder / 'right-peek.png'))
        report['right_auto_dock'] = True

        # 4. Move cursor away -> dwell & tuck back
        pet.dock.update_cursor(QPoint(pet.x() - 400, pet.y() + pet.height() // 2))
        yield from until(lambda: pet.dock.peek == 0.0, 4)
        pet.grab().save(str(folder / 'right-tucked.png'))
        report['right_tucked'] = True

        # 5. Move cursor near -> smoothly peek back out
        pet.dock.update_cursor(QPoint(pet.x() + pet.width() - 40, pet.y() + pet.height() // 2))
        yield from until(lambda: pet.dock.peek == 1.0, 4)
        report['right_repeek'] = True

        # 6. Hit-test tilted peeking head vs transparent side
        hit_pt = QPoint(round(pet.width() * 0.78), round(pet.height() * 0.48))
        miss_pt = QPoint(4, 4)
        report['solid_hit'] = pet.pointer.hit(hit_pt)
        report['empty_miss'] = not pet.pointer.hit(miss_pt)
        assert report['solid_hit'] and report['empty_miss']
        if pet.pointer.mac:
            pet.pointer.update_point(hit_pt)
            yield 80
            report['solid_captured'] = not pet.pointer.mac.is_ignored(pet)
            pet.pointer.update_point(miss_pt)
            yield 80
            report['empty_ignored'] = pet.pointer.mac.is_ignored(pet)
            assert report['solid_captured'] and report['empty_ignored']

        # 7. Left-click while docked -> bounce + voice, stay docked
        pet.voice.reset()
        send(QEvent.MouseButtonPress, hit_pt)
        send(QEvent.MouseButtonRelease, hit_pt)
        yield 120
        assert pet.dock.side == 'right' and pet.feedback.state == 'tap' and pet.voice.count == 1
        pet.grab().save(str(folder / 'edge-tap.png'))
        report['dock_click'] = True

        # 8. Vertical slide along right edge
        sx, sy = pet.x(), pet.y()
        send(QEvent.MouseButtonPress, hit_pt)
        send(QEvent.MouseMove, hit_pt + QPoint(0, 52))
        send(QEvent.MouseButtonRelease, hit_pt + QPoint(0, 52))
        assert pet.dock.side == 'right' and pet.x() == sx and pet.y() == sy + 52
        report['vertical_slide'] = True

        # 9. Inward pull detaches smoothly
        pull = pull_threshold(pet.width()) + 16
        send(QEvent.MouseButtonPress, hit_pt)
        send(QEvent.MouseMove, hit_pt - QPoint(pull, 0))
        send(QEvent.MouseButtonRelease, hit_pt - QPoint(pull, 0))
        yield from until(lambda: not pet.dock.active, 4)
        pet.grab().save(str(folder / 'detached.png'))
        report['inward_detach'] = True

        # 10. Left-edge auto-dock -> peek & tuck -> menu 回到桌面
        pet.move(area.left() + 30, area.center().y() - pet.height() // 2)
        send(QEvent.MouseButtonPress, c)
        send(QEvent.MouseMove, c + QPoint(-35, 0))
        send(QEvent.MouseButtonRelease, c)
        yield from until(lambda: pet.dock.amount == 1.0 and pet.dock.peek == 1.0)
        assert pet.dock.side == 'left' and pet.x() == edge_x('left', pet.size(), area)
        pet.grab().save(str(folder / 'left-peek.png'))
        pet.dock.update_cursor(QPoint(pet.x() + pet.width() + 400, pet.y() + pet.height() // 2))
        yield from until(lambda: pet.dock.peek == 0.0, 4)
        pet.grab().save(str(folder / 'left-tucked.png'))
        report['left_auto_dock'] = True
        pet.undock_action.trigger()
        yield from until(lambda: not pet.dock.active, 4)
        assert pet.dock.side is None and pet.x() > area.left() + 20
        report['menu_undock'] = True

        # 11. Whirlwind held at right wall keeps spinning until release -> docks
        clips = pet.idle.actions
        pet.settings.set_whirlwind(True)
        pet.move(area.right() - pet.width() - 10, area.center().y() - pet.height() // 2)
        send(QEvent.MouseButtonPress, c)
        send(QEvent.MouseMove, c + QPoint(24, 0))
        yield 120
        assert clips.run.gait is not None and clips.run.gait.whirlwind
        p0 = clips.run.gait.phase
        yield 380
        assert clips.run.gait is not None and clips.run.gait.state == 'run' and clips.run.gait.phase != p0
        pet.grab().save(str(folder / 'wall-spin.png'))
        send(QEvent.MouseButtonRelease, c + QPoint(24, 0))
        assert clips.run.gait is None and pet.dock.side == 'right'
        yield from until(lambda: pet.dock.amount == 1.0, 3)
        report['wall_whirlwind_hold_and_dock'] = True
        pet.undock_action.trigger()
        yield from until(lambda: not pet.dock.active, 4)
        pet.settings.set_whirlwind(False)

        # 12. Normal trot held at left wall keeps running until release -> docks
        pet.move(area.left() + 10, area.center().y() - pet.height() // 2)
        send(QEvent.MouseButtonPress, c)
        send(QEvent.MouseMove, c + QPoint(-24, 0))
        yield 120
        assert clips.run.gait is not None and not clips.run.gait.whirlwind
        p0 = clips.run.gait.phase
        yield 380
        assert clips.run.gait is not None and clips.run.gait.state == 'run' and clips.run.gait.phase != p0
        pet.grab().save(str(folder / 'wall-trot.png'))
        send(QEvent.MouseButtonRelease, c + QPoint(-24, 0))
        assert clips.run.gait is None and pet.dock.side == 'left'
        yield from until(lambda: pet.dock.amount == 1.0, 3)
        report['wall_normal_hold_and_dock'] = True
        pet.undock_action.trigger()
        yield from until(lambda: not pet.dock.active, 4)

        # 13. Vertical lift held at right wall keeps looping until release -> docks
        pet.move(area.right() - pet.width() - 4, area.center().y() - pet.height() // 2)
        send(QEvent.MouseButtonPress, c)
        send(QEvent.MouseMove, c + QPoint(6, -24))
        yield 600
        assert clips.active == 'A03b'
        send(QEvent.MouseButtonRelease, c + QPoint(6, -24))
        assert clips.active is None and pet.dock.side == 'right'
        report['wall_lift_hold_and_dock'] = True
        report['complete'] = True

    task = sequence()
    def step():
        try:
            delay = next(task)
        except StopIteration:
            pass
        except Exception:
            report['error'] = traceback.format_exc()
        else:
            QTimer.singleShot(delay, step)
            return
        atomic_json(folder / 'report.json', report)
        pet.quit_action.trigger()
    QTimer.singleShot(350, step)
