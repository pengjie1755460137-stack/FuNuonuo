"""Two independent app launches with isolated settings. No user profile writes."""
import json
import traceback

from PySide6.QtCore import QTimer, Qt, QPoint, QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QMouseEvent
from preferences import available, home, read_settings


def start(pet, restart, tray):
    settings = pet.settings
    folder = settings.path.parent
    folder.mkdir(parents=True, exist_ok=True)
    report = dict(version=QApplication.applicationVersion(), backend=QApplication.platformName(),
                  tray=bool(tray and tray.isVisible() and tray.contextMenu() == pet.menu))

    def level():
        if pet.pointer.mac:
            from mac_mouse import window, get_level
            return get_level(window(int(pet.winId())))
        return int(bool(pet.windowFlags() & Qt.WindowStaysOnTopHint))

    def sequence():
        if restart:
            first = json.loads((folder/'save.json').read_text())
            report['restored_position'] = list(pet.pos().toTuple()) == first['saved']
            report['restored_size'] = pet.size() == settings.base*1.5 and settings.actions[150].isChecked()
            report['restored_level'] = level() == 0 and not settings.pin.isChecked()
            settings.pin.trigger()
            yield 350
            report['raised'] = level() > 0
            pet.reset_action.trigger()
            yield 100
            report['home'] = pet.pos() == home(pet.size(),available()[0])
            report['playing'] = pet.idle.timer.isActive()
            return

        settings.actions[100].trigger()
        if not settings.top:
            settings.pin.trigger()
        pet.reset_action.trigger()
        area = available()[0]
        pet.move(area.center() - pet.rect().center())
        yield 150
        baseline = pet.y()+pet.height()*1209/1305
        report['levels'] = [level()]
        report['scales'] = []
        for scale, action in settings.actions.items():
            action.trigger()
            yield 100
            point = pet.rect().center()
            ok = (abs(pet.y()+pet.height()*1209/1305-baseline) < 2 and
                  pet.pointer.hit(point) and not pet.pointer.hit(QPoint(2,2)) and
                  pet.size() == settings.base*(scale/100) and action.isChecked())
            if ok:
                report['scales'].append(scale)
        settings.actions[150].trigger()
        settings.pin.trigger()
        yield 320
        report['levels'].append(level())
        report['lowered'] = report['levels'][0] > 0 and level() == 0
        center = pet.rect().center()
        old = pet.pos()
        shift = QPoint(-34, 23)
        def send(kind, pos, button, held):
            QApplication.sendEvent(pet, QMouseEvent(kind, pos, pet.mapToGlobal(pos), button, held, Qt.NoModifier))
        send(QEvent.MouseButtonPress, center, Qt.LeftButton, Qt.LeftButton)
        send(QEvent.MouseMove, center+shift, Qt.NoButton, Qt.LeftButton)
        send(QEvent.MouseButtonRelease, center, Qt.LeftButton, Qt.NoButton)
        yield 450
        report['saved'] = pet.pos().toTuple()
        report['drag_saved'] = pet.pos() == old+shift and read_settings(settings.path) == (150,False,pet.pos())
        pet.grab().save(str(folder/'150.png'))
        pet.hide()
        yield 100
        pet.show()
        yield 340
        report['reshow'] = pet.pos() == old+shift and level() == 0 and pet.idle.timer.isActive()
        report['visible'] = pet.isVisible()

    steps = sequence()
    def run():
        try:
            delay = next(steps)
        except StopIteration:
            pass
        except Exception:
            report['error'] = traceback.format_exc()
        else:
            QTimer.singleShot(delay, run)
            return
        name = 'restart.json' if restart else 'save.json'
        (folder/name).write_text(json.dumps(report, indent=2))
        pet.quit_action.trigger()
    QTimer.singleShot(600, run)
