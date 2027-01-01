"""Opt-in Cocoa hit-test and gesture regression through the real Pet window."""
import json
import traceback
from PySide6.QtCore import QTimer, QEvent, Qt, QPoint
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget


def start(pet, folder):
    out = folder/'input-check'
    out.mkdir(parents=True, exist_ok=True)
    results = {'version': QApplication.applicationVersion(), 'backend': QApplication.platformName()}
    under = QWidget(None, Qt.FramelessWindowHint | Qt.Tool)
    under.setAttribute(Qt.WA_ShowWithoutActivating)
    under.setStyleSheet("background: #354151")
    under.setFixedSize(pet.width()+32, pet.height()+32)

    def send(kind, local, button=Qt.LeftButton):
        held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
        QApplication.sendEvent(pet, QMouseEvent(kind, local, pet.mapToGlobal(local),
                              Qt.NoButton if kind == QEvent.MouseMove else button, held, Qt.NoModifier))

    def sequence():
        # Keep the hit-test fixture away from a user's running pet at the default corner.
        launch = pet.pos()
        pet.move(QApplication.primaryScreen().availableGeometry().center()-pet.rect().center())
        under.move(pet.pos()-QPoint(16,16))
        under.show()
        pet.raise_()
        yield 250
        center = pet.rect().center()
        corner = QPoint(3, 3)
        pet.pointer.timer.stop()
        results['hit_map'] = pet.pointer.hit(center) and not pet.pointer.hit(corner)
        if pet.pointer.mac:
            from mac_mouse import c, lib, message, window, ptr
            class Point(c.Structure):
                _fields_ = [('x',c.c_double), ('y',c.c_double)]
            lib.objc_getClass.argtypes = [c.c_char_p]
            lib.objc_getClass.restype = ptr
            cls = lib.objc_getClass(b'NSWindow')
            at = message('windowNumberAtPoint:belowWindowWithWindowNumber:', c.c_long, Point, c.c_long)
            number = message('windowNumber', c.c_long)
            def target(pos):
                g = pet.mapToGlobal(pos)
                return at(cls, Point(g.x(), QApplication.primaryScreen().geometry().height()-g.y()), 0)
            for key, pos, expected in [('solid',center,pet),('corner',corner,under),
                                       ('side',QPoint(15,85),under),('return',center,pet)]:
                pet.pointer.update_point(pos)
                yield 130
                results[key+'_flag'] = pet.pointer.mac.is_ignored(pet) == (expected is under)
                results[key+'_target'] = target(pos) == number(window(int(expected.winId())))
            # Deliver native right presses only to our own test window.
            event_cls = lib.objc_getClass(b'NSEvent')
            app = message('sharedApplication', ptr)(lib.objc_getClass(b'NSApplication'))
            create = message('mouseEventWithType:location:modifierFlags:timestamp:windowNumber:context:eventNumber:clickCount:pressure:',
                             ptr, c.c_ulong, Point, c.c_ulong, c.c_double, c.c_long, ptr,
                             c.c_long, c.c_long, c.c_float)
            dispatch = message('sendEvent:',None,ptr)
            def right(pos):
                local = under.mapFromGlobal(pet.mapToGlobal(pos))
                loc = Point(local.x(), under.height()-local.y())
                for kind in (3,4):
                    ev = create(event_cls, kind, loc, 0, 0., number(window(int(under.winId()))),
                                None, 1, 1, 1.)
                    dispatch(app,ev)
            pet.can_hide = lambda: True
            try:
                pet.settings.set_through(True)
                yield 100
                results['right_monitors'] = pet.pointer.right_watch.registered
                results['through_target'] = target(center) == number(window(int(under.winId())))
                right(corner)
                yield 100
                results['through_corner'] = pet.settings.through
                right(center)
                yield 150
                results['through_right_unlock'] = (not pet.settings.through and
                    not pet.settings.pass_action.isChecked() and not pet.pointer.right_watch
                    and pet.pointer.timer.isActive())
                pet.pointer.update_point(center)
                results['through_recovered'] = not pet.pointer.mac.is_ignored(pet)
            finally:
                del pet.can_hide
                pet.settings.set_through(False)
        under.hide()
        pet.move(launch)
        home = pet.pos()
        # Warm up Qt's image writer before sampling a sub-second spring.
        pet.grab().save(str(out/'front.png'))
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseMove, center + QPoint(1,0))
        send(QEvent.MouseButtonRelease, center)
        yield max(1, 90-pet.feedback.clock.elapsed())
        compressed = pet.grab()
        results['compression_ms'] = pet.feedback.clock.elapsed()
        results['compression'] = pet.feedback.to_source.m22() > 1.025 and pet.pos()==home
        yield max(1, 310-pet.feedback.clock.elapsed())
        results['tap'] = pet.feedback.state == 'tap' and pet.pos()==home
        rebound = pet.grab()
        results['rebound_ms'] = pet.feedback.clock.elapsed()
        results['rebound'] = pet.feedback.to_source.m22() < .995
        compressed.save(str(out/'compression.png'))
        rebound.save(str(out/'tap.png'))
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseMove, center-QPoint(38,42))
        yield 450
        pet.pointer.update_point(corner)
        results['capture'] = not pet.pointer.passthrough
        results['held'] = pet.feedback.state=='held' and pet.pos()==home-QPoint(38,42)
        results['spring_cancelled'] = pet.feedback.to_source.isIdentity()
        pet.grab().save(str(out/'held.png'))
        send(QEvent.MouseButtonRelease,center)
        results['land'] = pet.feedback.state == 'land'
        yield 70
        send(QEvent.MouseButtonPress,center)
        send(QEvent.MouseMove,center+QPoint(18,20))
        results['interrupt'] = pet.feedback.state=='lift'
        send(QEvent.MouseButtonRelease,center)
        yield 420
        results['idle'] = pet.feedback.state=='idle' and pet.idle.timer.isActive()
        send(QEvent.MouseButtonPress,center,Qt.RightButton)
        results['menu'] = pet.menu.isVisible()
        pet.menu.hide()
        pet.reset_action.trigger()
        yield 100
        area = QApplication.primaryScreen().availableGeometry()
        results['launch_position'] = home.toTuple()
        results['after_reset'] = pet.pos().toTuple()
        results['reset'] = pet.pos() == area.bottomRight()-QPoint(pet.width()+19,pet.height()+19)
        run = pet.idle.actions.run
        pet.move(QApplication.primaryScreen().availableGeometry().center()-center)
        origin = pet.pos()
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseMove, center+QPoint(14, 14))
        results['horizontal_start'] = bool(run.gait and run.gait.held)
        yield 45
        pet.grab().save(str(out/'start.png'))
        for i in range(18):
            send(QEvent.MouseMove, center+QPoint(4, 0))
            yield 20
        results['right'] = (run.gait.state == 'run' and run.gait.yaw == 1
                            and pet.pos() == origin + QPoint(86,14))
        pet.grab().save(str(out/'run-right.png'))
        send(QEvent.MouseMove, center-QPoint(3, 0))
        results['jitter'] = run.gait.direction == 1
        for i in range(25):
            send(QEvent.MouseMove, center-QPoint(6, 0))
            yield 20
        # The midpoint may have been presented between two mouse samples.
        middle = run.turns.get(5)
        results['turn'] = middle is not None and run.gait.yaw == -1 and run.gait.state == 'run'
        if middle:
            middle.save(str(out/'pivot.png'))
        pet.grab().save(str(out/'run-left.png'))
        yield 335
        results['hold'] = run.gait.state == 'hold' and pet.offset is not None
        pet.grab().save(str(out/'side.png'))
        for i in range(12):
            send(QEvent.MouseMove, center-QPoint(5, 0))
            yield 20
        results['restart'] = run.gait.state == 'run'
        stopped = pet.pos()
        send(QEvent.MouseButtonRelease, center)
        yield 55
        results['brake'] = run.gait.state == 'brake' and pet.offset is None
        pet.grab().save(str(out/'brake.png'))
        yield 320
        results['stopped'] = (pet.pos() == stopped and not run.gait and pet.voice.count == 0
                              and not pet.idle.actions.active and pet.idle.timer.isActive())
        pet.grab().save(str(out/'returned.png'))
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseButtonRelease, center)
        from actions import CLICK_NORMAL
        results['wave_after_run'] = pet.idle.actions.active in CLICK_NORMAL and pet.voice.count == 1
        pet.open_panel(0)
        yield 120
        buttons = pet.panel.run_styles
        results['default_run'] = buttons.checkedId() == 0
        buttons.button(1).click()
        yield 80
        results['wheel_selected'] = pet.settings.whirlwind and buttons.checkedId() == 1
        pet.panel.grab().save(str(out/'style.png'))
        pet.panel.close()
        pet.move(origin-QPoint(140,0))
        send(QEvent.MouseButtonPress, center)
        for i in range(22):
            send(QEvent.MouseMove, center+QPoint(12,0))
            yield 18
        results['wheel_right'] = run.gait.whirlwind and run.gait.state == 'run'
        pet.grab().save(str(out/'wheel-right.png'))
        for i in range(24):
            send(QEvent.MouseMove, center-QPoint(11,0))
            yield 18
        results['wheel_left'] = run.gait.whirlwind and run.gait.yaw == -1
        pet.grab().save(str(out/'wheel-left.png'))
        send(QEvent.MouseButtonRelease, center)
        yield 55
        results['wheel_brake'] = bool(run.gait and run.gait.state == 'brake'
                                      and run.gait.whirlwind and pet.offset is None)
        pet.grab().save(str(out/'wheel-brake.png'))
        yield 320
        results['wheel_stopped'] = not run.gait and not pet.voice.count
        buttons.button(0).click()
        results['back_to_normal'] = not pet.settings.whirlwind
        results['end_slot'] = pet.idle.slot

    checks = sequence()
    def run():
        try:
            delay = next(checks)
        except StopIteration:
            pass
        except Exception:
            results['error'] = traceback.format_exc()
        else:
            QTimer.singleShot(delay, run)
            return
        under.hide()
        pet.quit_action.trigger()
        results['exit'] = not pet.isVisible()
        (out/'report.json').write_text(json.dumps(results,indent=2))
    QTimer.singleShot(450, run)
