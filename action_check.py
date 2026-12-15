"""Real Pet rendering and mouse dispatch, using an isolated packaged profile."""
import sys
import time
import traceback
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from snapshots import atomic_json


def start(pet, folder):
    report = dict(version=QApplication.applicationVersion(), backend=QApplication.platformName())
    idle = pet.idle
    clips = idle.actions
    center = pet.rect().center()

    def send(kind, held, offset=QPoint()):
        button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
        event = QMouseEvent(kind,center,pet.pos()+center+offset,button,held,Qt.NoModifier)
        QApplication.sendEvent(pet,event)

    def press():
        send(QEvent.MouseButtonPress, Qt.LeftButton)

    def drag():
        press()
        send(QEvent.MouseMove, Qt.LeftButton, QPoint(-24,-20))

    def release():
        send(QEvent.MouseButtonRelease, Qt.NoButton)

    def until(fn, timeout=7):
        end = time.monotonic()+timeout
        while not fn():
            if time.monotonic()>end:
                raise TimeoutError((clips.active,clips.index,idle.message))
            yield 5

    def capture(name):
        px = pet.grab()
        assert px.toImage().pixelColor(0,0).alpha()==0
        assert px.save(str(folder/(name+'.png')))

    def sequence():
        yield from until(idle.timer.isActive)
        pet.open_panel(2)
        yield 300
        ui = pet.panel.resources
        pet.panel.grab().save(str(folder/'panel.png'))
        for key, target in [('I01',38),('I04',58),('A02',24)]:
            if key=='A02':
                pet.panel.close()
                press()
                release()
            else:
                ui.clips[key].click()
            assert clips.active==key
            yield from until(lambda: clips.index>=target)
            capture(key)
            yield from until(lambda: not clips.active)
            assert not idle.message and idle.timer.isActive()
            report[key] = True
        for name, key, index in [('early','A03a',5),('right','A03b',12),('left','A03b',36)]:
            drag()
            assert clips.active=='A03a'
            yield from until(lambda: clips.active==key and clips.index>=index)
            capture(name)
            before=pet.picture.cacheKey()
            release()
            assert clips.active=='A04' and pet.picture.cacheKey()==before
            seen=set()
            while clips.active:
                if clips.index==11 and 11 not in seen:
                    capture(name+'-landing')
                seen.add(clips.index)
                assert time.monotonic()-started<60
                yield 5
            assert not idle.message and 11 in seen and len(seen)>=20, (seen,idle.message)
            report[name]=sorted(seen)
        drag()
        yield 260
        release()
        yield 100
        drag()
        assert clips.active=='A03a'
        yield 600
        assert clips.active=='A03b'
        release()
        pet.hide()
        assert not clips.active and not idle.timer.isActive() and clips.recovery is None
        pet.show()
        yield from until(idle.timer.isActive)
        yield 350
        clips.due = idle.slot+3
        yield from until(lambda: clips.active=='I01')
        press()
        release()
        assert clips.active=='A02'
        yield 300
        press()
        release()
        assert clips.index>=5
        idle.enable(False)
        assert not clips.active and not idle.timer.isActive()
        report['interrupt_hide_auto_and_disable'] = True
        if '--natural' in sys.argv:
            idle.enable(True)
            yield from until(idle.timer.isActive)
            for key in ('I04', 'I01'):
                before = time.monotonic()
                yield from until(lambda: clips.active==key, 62)
                seconds = time.monotonic()-before
                assert 29 < seconds < 57
                report['natural_'+key]=round(seconds, 2)
                yield from until(lambda: not clips.active)
        report['complete']=True

    started=time.monotonic()
    task=sequence()
    def step():
        try:
            delay=next(task)
        except StopIteration:
            pass
        except Exception:
            report['error']=traceback.format_exc()
        else:
            QTimer.singleShot(delay,step)
            return
        atomic_json(folder/'report.json',report)
        pet.quit_action.trigger()
    QTimer.singleShot(300,step)
