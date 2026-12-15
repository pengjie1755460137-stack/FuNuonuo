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

    def send(kind, held, offset=QPoint(), stamp=0):
        button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
        event = QMouseEvent(kind,center,pet.pos()+center+offset,button,held,Qt.NoModifier)
        event.setTimestamp(stamp)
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
        assert pet.panel is None
        pet.motion_items['I01'].trigger()
        yield 120
        assert clips.active == 'I01' and pet.panel is None
        pet.open_panel(2)
        yield 300
        ui = pet.panel.library
        pet.panel.grab().save(str(folder/'panel.png'))
        report['material'] = pet.panel.glass
        if report['backend'] == 'cocoa':
            import ctypes
            from mac_mouse import message, window
            report['title_hidden'] = message('titleVisibility', ctypes.c_long)(window(int(pet.panel.winId()))) == 1
            assert report['title_hidden']
        for i, count in enumerate((4,2,1,1)):
            ui.filters.button(i).click()
            yield 45
            assert sum(card.isVisible() for card in ui.clips.values()) == count
        ui.filters.button(0).click()
        ui.clips['A03a'].click()
        for key in ('A03a','A03b','A04',None):
            yield from until(lambda: clips.active == key)
            assert ui.clips['A03a'].isChecked() == bool(key)
        pet.panel.close()
        report['library'] = True
        pet.menu.popup(pet.pos()-QPoint(230,50))
        yield 200
        assert pet.motion_menu.isEnabled()
        pet.menu.grab().save(str(folder/'menu.png'))
        report['menu_material'] = pet.menu.glass
        pet.menu.setActiveAction(pet.motion_menu.menuAction())
        yield from until(pet.motion_menu.isVisible, 2)
        pet.motion_menu.grab().save(str(folder/'categories.png'))
        group=pet.motion_menu.actions()[0].menu()
        pet.motion_menu.setActiveAction(group.menuAction())
        yield from until(group.isVisible, 2)
        group.grab().save(str(folder/'idle.png'))
        for menu in (group,pet.motion_menu,pet.menu):
            menu.hide()
        for key, action in pet.motion_items.items():
            action.trigger()
            yield 100
            assert clips.active == key and not pet.panel.isVisible()
        assert pet.voice.count == 0
        report['menu_without_settings'] = True
        pet.open_panel(2)
        report['menu_entries']=len(pet.motion_items)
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
            assert pet.voice.count == 0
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
        if report['backend'] == 'cocoa':
            from click_voice import NORMAL, PROTEST
            voice = pet.voice
            voice.reset()
            assert voice.player.volume == 0
            for key in NORMAL + PROTEST:
                assert voice.player.play(key), key
                yield 40
                assert voice.player.playing(), key
            voice.reset()
            report['decoded'] = NORMAL + PROTEST
            changes = {}
            for n in range(1, 66):
                old = voice.current
                send(QEvent.MouseButtonDblClick if n%2==0 else QEvent.MouseButtonPress, Qt.LeftButton)
                send(QEvent.MouseButtonRelease, Qt.NoButton, stamp=n*20)
                assert voice.count == n, (n, voice.count)
                if voice.current != old:
                    changes[n] = voice.current
                yield 20
            assert changes == {1:0,10:1,15:2,20:3,60:4}, changes
            report['voice_tiers'] = changes
            stamp = voice.last_ms
            report['click_gaps_ms'] = []
            for gap, count, tier in [(1001,66,4), (5000,67,4), (5000,68,4), (5001,1,0)]:
                stamp += gap
                press()
                send(QEvent.MouseButtonRelease, Qt.NoButton, stamp=stamp)
                assert (voice.count, voice.current) == (count, tier)
                report['click_gaps_ms'].append([gap, voice.count, voice.current])
            pet.hide()
            assert not voice.player.playing() and not voice.count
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
