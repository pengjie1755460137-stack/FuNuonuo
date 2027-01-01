"""Explicit packaged checks with disposable profiles and no real user input."""
import time
import traceback
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from performance import mark, metrics, resident
from snapshots import atomic_json
from wardrobe import BUILTIN
from wardrobe_check import sample


def start(pet, folder, endurance):
    idle = pet.idle
    report = dict(version=QApplication.applicationVersion(), backend=QApplication.platformName(),
                  samples=[], complete=False)
    output = folder/'report.json'
    atomic_json(output, report)

    def wait():
        deadline = time.monotonic()+15
        while idle.job or not idle.timer.isActive():
            if time.monotonic() > deadline:
                raise TimeoutError('playback')
            yield 25

    def long_run():
        yield from wait()
        yield 1500
        baseline = mark(pet)
        previous = baseline
        report['initial_mib'] = resident()
        while True:
            yield 30000
            now = mark(pet)
            report['samples'].append(metrics(pet, previous))
            previous = now
            report.update(elapsed_s=round(now[0]-baseline[0], 3),
                          overall=metrics(pet, baseline), frames=now[2]-baseline[2])
            atomic_json(output, report)
            assert idle.timer.isActive() and len(idle.frames) == 120 and not idle.failed
            if now[0] - baseline[0] >= 1800:
                break

    def stress():
        idle.actions.auto = False
        yield from wait()
        pet.open_panel(4)
        ui = pet.panel
        yield 250
        assert not ui.sampler.isActive()
        ui.monitor.click()
        for mode in ('eco', 'quality', 'auto'):
            ui.choices[mode].click()
            yield 400
            t = mark(pet)
            yield 4200
            data = report[mode] = metrics(pet, t)
            assert abs(data['painted_fps']-data['target_fps']) < 2
            assert ui.export.isEnabled() and ui.report['mode'] == mode
            ui.grab().save(str(folder/(mode+'.png')))
        ui.tabs.button(1).click()
        assert not ui.sampler.isActive()
        ui.close()
        for i in range(200):
            pet.hide()
            assert not any(t.isActive() for t in (idle.timer, idle.ready, pet.pointer.timer,
                                                   pet.performance.poll, pet.feedback.timer))
            yield 5
            pet.show()
            yield 5
            assert pet.isVisible() and pet.pointer.timer.isActive()
            report['visibility'] = i+1
        for i in range(200):
            pet.settings.resize_to(50+(i*17)%151, preview=True)
            yield 6
            assert pet.settings.scale == 50+(i*17)%151
            report['resizes'] = i+1
        pet.settings.resize_to(100)
        source = idle.library.root.parent/'sample.zip'
        sample(idle.library, source)
        idle.install(source)
        while idle.job:
            yield 25
        for i in range(100):
            key = BUILTIN if i%2 else 'red-sample@1.0.0'
            idle.select(key)
            yield from wait()
            assert idle.key == key and len(idle.frames) == (120 if i%2 else 60)
            report['switches'] = i+1
            if i%10 == 9:
                report['samples'].append(resident())
                atomic_json(output, report)
        for i in range(100):
            pet.open_panel(4)
            ui.monitor.click()
            yield 8
            assert ui.isVisible() and ui.sampler.isActive()
            ui.close()
            assert not ui.sampler.isActive()
            report['panels'] = i+1
        pet.reset_position()
        point = pet.rect().center()

        def send(kind, button, held, pos):
            QApplication.sendEvent(pet, QMouseEvent(kind, point, pos+point, button, held, Qt.NoModifier))

        for i in range(500):
            origin = pet.pos()
            dest = origin
            send(QEvent.MouseButtonPress, Qt.LeftButton, Qt.LeftButton, origin)
            if i%2:
                # Exercise both axes of the real drag gesture in pairs.
                delta = QPoint(40,30) if i%8 < 4 else QPoint(30,40)
                dest = origin - delta if i%4 == 1 else origin + delta
                send(QEvent.MouseMove, Qt.NoButton, Qt.LeftButton, dest)
            send(QEvent.MouseButtonRelease, Qt.LeftButton, Qt.NoButton, dest)
            assert pet.offset is None and pet.pos() == dest
            if i%2 and i%8 < 4:
                assert idle.actions.run.gait and not idle.actions.run.gait.held
            else:
                assert pet.feedback.state == ('land' if i%2 else 'tap')
            report['gestures'] = i+1
            yield 5
        yield 1000
        for mode in ('quality', 'eco'):
            pet.performance.choose(mode)
            yield 500
            t = mark(pet)
            yield 10000
            report[mode+'_idle'] = metrics(pet, t)
        pet.hide()
        yield 17000
        assert not idle.frames
        report['trimmed_mib'] = resident()
        pet.show()
        yield from wait()
        report['resumed'] = len(idle.frames) == 120

    steps = long_run() if endurance else stress()
    timer = QTimer(pet)
    timer.setSingleShot(True)
    timer.setTimerType(Qt.PreciseTimer)
    def run():
        try:
            delay = next(steps)
        except StopIteration:
            report['complete'] = True
        except Exception:
            report['error'] = traceback.format_exc()
        else:
            timer.start(delay)
            return
        atomic_json(output, report)
        pet.quit_action.trigger()
    timer.timeout.connect(run)
    timer.start(400)
