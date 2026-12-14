"""Packaged smoke check with an isolated profile; never change system login items."""
import json
import time
import traceback
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


def start(pet, folder):
    report = dict(version=QApplication.applicationVersion())
    def sequence():
        pet.panel_action.trigger()
        yield 450
        ui = pet.panel
        report['login_status'] = pet.login.status() if pet.login else None
        report['tray'] = pet.can_hide()
        for n in range(5):
            ui.tabs.button(n).click()
            yield 120
            ui.grab().save(str(folder/f'page{n}.png'))
        ui.tabs.button(1).click()
        report['theme'] = QApplication.styleHints().colorScheme().name
        ui.scale.field.selectAll()
        ui.scale.field.lineEdit().insert('137')
        ui.scale.field.interpretText()
        ui.opacity.slider.setValue(68)
        ui.lock.click()
        yield 200
        report['custom'] = (pet.settings.scale == ui.scale.field.value() == ui.scale.slider.value() == 137 and
                            abs(pet.windowOpacity() - .68) < .01 and pet.settings.locked)
        ui.grab().save(str(folder/'custom.png'))
        ui.through.click()
        yield 200
        report['through'] = pet.settings.through and pet.pointer.mac.is_ignored(pet)
        pet.settings.pass_action.trigger()
        report['restored'] = not pet.settings.through and not ui.through.isChecked()
        ui.scale.field.setValue(125)
        ui.pin.click()
        yield 200
        report['sync'] = pet.settings.scale == 125 and ui.pin.isChecked() == pet.settings.top
        ui.defaults()
        ui.close()
        yield 250
        for i in range(50):
            pet.visibility_action.trigger()
            yield 20
            assert not pet.isVisible()
            assert not any(t.isActive() for t in (pet.idle.ready, pet.idle.timer,
                                                  pet.pointer.timer, pet.feedback.timer))
            pet.visibility_action.trigger()
            yield 30
            assert pet.isVisible() and pet.pointer.timer.isActive()
            report['cycles'] = i+1
        for state in ('visible', 'hidden'):
            if state == 'hidden':
                pet.visibility_action.trigger()
            yield 400
            before = time.process_time(), time.monotonic()
            yield 5000
            report[state+'_cpu_pct'] = round(100*(time.process_time()-before[0])/(time.monotonic()-before[1]),2)
        pet.reveal()
        yield 350
        report['resumed'] = pet.idle.timer.isActive() and pet.pointer.timer.isActive()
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
        (folder/'report.json').write_text(json.dumps(report, indent=2))
        pet.quit_action.trigger()
    QTimer.singleShot(500, run)
