"""Opt-in Cocoa hit-test and gesture regression through the real Pet window."""
import json
import traceback
from PySide6.QtCore import QTimer, QEvent, Qt, QPoint, QStandardPaths
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget
from pathlib import Path


def start(pet):
    out = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'input-check'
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
        under.hide()
        home = pet.pos()
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseMove, center + QPoint(1,0))
        send(QEvent.MouseButtonRelease, center)
        yield 90
        pet.grab().save(str(out/'compression.png'))
        results['compression'] = pet.feedback.to_source.m22() > 1.025 and pet.pos()==home
        yield 220
        results['tap'] = pet.feedback.state == 'tap' and pet.pos()==home
        pet.grab().save(str(out/'tap.png'))
        results['rebound'] = pet.feedback.to_source.m22() < .995
        send(QEvent.MouseButtonPress, center)
        send(QEvent.MouseMove, center-QPoint(42,38))
        yield 450
        pet.pointer.update_point(corner)
        results['capture'] = not pet.pointer.passthrough
        results['held'] = pet.feedback.state=='held' and pet.pos()==home-QPoint(42,38)
        results['spring_cancelled'] = pet.feedback.to_source.isIdentity()
        pet.grab().save(str(out/'held.png'))
        send(QEvent.MouseButtonRelease,center)
        results['land'] = pet.feedback.state == 'land'
        yield 70
        send(QEvent.MouseButtonPress,center)
        send(QEvent.MouseMove,center+QPoint(20,20))
        results['interrupt'] = pet.feedback.state=='lift'
        send(QEvent.MouseButtonRelease,center)
        yield 420
        results['idle'] = pet.feedback.state=='idle' and pet.idle.timer.isActive()
        send(QEvent.MouseButtonPress,center,Qt.RightButton)
        results['menu'] = pet.menu.isVisible()
        pet.menu.hide()
        pet.reset_action.trigger()
        yield 100
        results['reset'] = pet.pos()==home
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
