"""Real Pet rendering and mouse dispatch, using an isolated packaged profile."""
import sys
import time
import traceback
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from actions import ACTION_FPS, CLICK_NORMAL, COUNTS, IDLE_INTERVAL_DEFAULT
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
        send(QEvent.MouseMove, Qt.LeftButton, QPoint(-20,-24))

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
        if '--natural' in sys.argv:
            before = time.monotonic()
            yield from until(lambda: clips.active is not None, 62)
            seconds = time.monotonic()-before
            assert clips.active == 'I05' and 9 < seconds < 22
            report['natural_I05'] = round(seconds, 2)
            yield from until(lambda: clips.index >= 29)
            capture('auto-giggle')
            yield from until(lambda: clips.active is None)
            assert not idle.message
        clips.manual_play('I05')
        yield from until(lambda: clips.index >= 25)
        assert clips.active=='I05' and pet.panel is None
        drag()
        assert clips.active=='A03a'
        release()
        yield from until(lambda: clips.active is None)
        report['giggle_drag_interrupt'] = True
        clips.manual_play('I02')
        yield 120
        assert clips.active == 'I02' and pet.panel is None
        drag()
        assert clips.active == 'A03a'
        release()
        yield from until(lambda: clips.active is None)
        report['listen_drag_interrupt'] = True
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
        for i, count in enumerate((17, 6, 7, 6)):
            ui.filters.button(i).click()
            yield 45
            assert sum(card.isVisible() for card in ui.clips.values()) == count
            if i == 2:
                pet.panel.grab().save(str(folder/'click-library.png'))
            elif i == 3:
                pet.panel.grab().save(str(folder/'interactive-library.png'))
        ui.filters.button(0).click()
        pet.panel.close()
        report['library'] = True
        pet.menu.popup(pet.pos()-QPoint(230,50))
        yield 200
        assert pet.motion_menu.isEnabled()
        assert '边缘贴靠' not in [a.text() for a in pet.menu.actions()]
        assert '皮肤' in [a.text() for a in pet.menu.actions()]
        assert '配饰' in [a.text() for a in pet.menu.actions()]
        assert '皮肤与动作…' not in [a.text() for a in pet.menu.actions()]
        assert '装扮' not in [a.text() for a in pet.menu.actions()]
        pet.menu.grab().save(str(folder/'menu.png'))
        report['menu_material'] = pet.menu.glass
        pet.menu.setActiveAction(pet.outfit_menu.menuAction())
        yield from until(pet.outfit_menu.isVisible, 2)
        report['outfit_menu'] = [a.text() for a in pet.outfit_menu.actions() if a.text()]
        assert report['outfit_menu'][:2] == ['原版', '胖糯糯'] and report['outfit_menu'][-1] == '打开皮肤与动作…'
        pet.outfit_menu.grab().save(str(folder/'outfit-menu.png'))
        pet.outfit_menu.hide()
        pet.menu.setActiveAction(pet.motion_menu.menuAction())
        yield from until(pet.motion_menu.isVisible, 2)
        assert [a.text() for a in pet.motion_menu.actions()] == ['待机', '点击回应', '互动动作']
        pet.motion_menu.grab().save(str(folder/'categories.png'))
        group=pet.motion_menu.actions()[0].menu()
        pet.motion_menu.setActiveAction(group.menuAction())
        yield from until(group.isVisible, 2)
        report['idle_mode_menu'] = [a.text() for a in group.actions() if a.text()]
        assert report['idle_mode_menu'] == ['自动轮播','自然呼吸','吃薯片','偷吃大福','掩嘴偷笑','左右寻声','好奇歪头','困到点头']
        assert all(a.isCheckable() for a in group.actions() if a.text())
        group.grab().save(str(folder/'idle.png'))
        ctrl = pet.idle_interval_control
        ctrl.slider.setValue(30)
        yield 40
        assert clips.idle_interval == 30 and ctrl.field.value() == 30, (clips.idle_interval, ctrl.field.value())
        ctrl.field.setFocus()
        ctrl.field.selectAll()
        QTest.keyClicks(ctrl.field, '45')
        QTest.keyClick(ctrl.field, Qt.Key_Return)
        yield 40
        assert clips.idle_interval == 45 and ctrl.slider.value() == 45, (clips.idle_interval, ctrl.slider.value())
        ctrl.slider.setValue(IDLE_INTERVAL_DEFAULT)
        yield 30
        assert clips.idle_interval == IDLE_INTERVAL_DEFAULT
        report['idle_interval_menu'] = True
        group.hide()
        group = next(item.menu() for item in pet.motion_menu.actions() if item.text() == '点击回应')
        pet.motion_menu.setActiveAction(group.menuAction())
        yield from until(group.isVisible, 2)
        report['click_menu'] = [a.text() for a in group.actions() if a.text()]
        assert report['click_menu'] == ['挥手','俏皮眨眼歪头','双手开心轻晃','小害羞低头脸红','惊喜小跳眨眼','气鼓鼓抗议','超生气抗议']
        group.grab().save(str(folder/'click-menu.png'))
        group.hide()
        group = next(item.menu() for item in pet.motion_menu.actions() if item.text() == '互动动作')
        pet.motion_menu.setActiveAction(group.menuAction())
        yield from until(group.isVisible, 2)
        report['interactive_menu'] = [a.text() for a in group.actions()]
        assert report['interactive_menu'] == ['摸头眯眼享受', '扔雪球', '挥舞彼岸花法杖', '吃薯片', '偷吃大福', '大吃特吃']
        group.grab().save(str(folder/'interactive-menu.png'))
        for menu in (group,pet.motion_menu,pet.menu):
            menu.hide()
        for key in ('R01', 'R02'):
            clips.manual_play(key)
            yield 100
            pos, style = pet.pos(), pet.settings.whirlwind
            g = clips.run.gait
            assert g.whirlwind == (key == 'R02')
            for side in (1, -1):
                yield from until(lambda: g.state == 'run' and g.yaw == side)
                yield 180
                capture(key+('-right' if side == 1 else '-left'))
                assert pet.pos() == pos and pet.offset is None
            yield from until(lambda: clips.run.gait is None)
            assert not clips.active and idle.timer.isActive() and not pet.panel.isVisible()
            assert pet.settings.whirlwind == style and pet.pos() == pos
            report[key] = True
        assert pet.voice.count == 0
        report['menu_without_settings'] = True
        pos = pet.pos()
        assert not pet.settings.whirlwind
        clips.manual_play('R02')
        yield from until(lambda: clips.run.gait is not None and clips.run.gait.state == 'run')
        assert clips.run.gait.whirlwind and clips.run.demo_start is not None
        press()
        send(QEvent.MouseMove, Qt.LeftButton, QPoint(-24, 0))
        assert (clips.run.gait is not None and clips.run.gait.direction == -1
                and not clips.run.gait.whirlwind and clips.run.demo_start is None
                and not clips.active and not clips.manual)
        for _ in range(4):
            send(QEvent.MouseMove, Qt.LeftButton, QPoint(-10, 0))
            yield 20
        release()
        yield from until(lambda: clips.run.gait is None)
        assert not pet.settings.whirlwind and pet.voice.count == 0
        pet.move(pos)
        report['manual_run_drag_interrupt'] = True
        pet.open_panel(2)
        report['menu_entries']=len(pet.motion_items)
        for key, target in [('E03',78),('I05',41),('I02',63),('I01',45),('I04',51),
                            ('A02',46),('A06',31),('A07',74),('A08',54),('A09',75),('A05',130),('A11',130),('A10',39),
                            ('E04',98),('E05',108),('E01',64),('E02',58)]:
            ui.clips[key].click()
            assert clips.active==key
            if key=='I02':
                start_at = time.monotonic()
                assert ui.clips[key].isChecked()
            yield from until(lambda: clips.index>=target)
            capture(key)
            if key=='I02':
                yield from until(lambda: clips.index>=68)
                capture('I02-right')
            yield from until(lambda: not clips.active, max(7, COUNTS[key] / ACTION_FPS.get(key, 24) + 6))
            if key=='E04':
                assert pet.snow.launch_count >= 1
                report['snow_overlay'] = True
                pet.snow.stop()
            if key=='I02':
                report['listen_duration'] = round(time.monotonic()-start_at, 3)
                assert 3.85 < report['listen_duration'] < 4.35
                assert not ui.clips[key].isChecked()
            assert not idle.message and idle.timer.isActive()
            report[key] = True
        pet.panel.close()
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
                assert time.monotonic()-started<220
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
        clips.due = idle.slot - clips.origin + 3
        expected = 'I02' if '--natural' in sys.argv else 'I05'
        yield from until(lambda: clips.active==expected)
        if expected != 'I02':
            clips.manual_play('I02')
        assert clips.active == 'I02'
        press()
        release()
        assert clips.active in CLICK_NORMAL
        yield 300
        press()
        release()
        assert clips.index>=5
        idle.enable(False)
        assert not clips.active and not idle.timer.isActive()
        report['interrupt_hide_auto_and_disable'] = True
        if '--natural' in sys.argv:
            idle.enable(True)
            yield from until(lambda: idle.timer.isActive() and pet.feedback.state == 'idle')
            # The first interval ran on the real clock. Exercise the rest of
            # the cycle by scheduling only the remaining idle gaps early.
            # Deadlines are relative to the end of the previous gesture.
            report['rotation'] = ['I05','I02']
            for key in ('I01', 'I04', 'E01', 'E03', 'I05'):
                clips.due = idle.slot - clips.origin + 3
                yield from until(lambda: clips.active is not None)
                report['rotation'].append(clips.active)
                assert clips.active == key
                yield from until(lambda: not clips.active, max(7, COUNTS[key] / ACTION_FPS.get(key, 24) + 6))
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
            idle.enable(True)
            yield from until(lambda: idle.timer.isActive())
            changes = {}
            for n in range(1, 66):
                old = voice.current
                send(QEvent.MouseButtonDblClick if n%2==0 else QEvent.MouseButtonPress, Qt.LeftButton)
                send(QEvent.MouseButtonRelease, Qt.NoButton, stamp=n*20)
                assert voice.count == n, (n, voice.count)
                assert voice.tier == sum(n >= t for t in (10, 15, 20, 60)), (n, voice.tier)
                if n == 1:
                    assert clips.active in CLICK_NORMAL, clips.active
                elif n in (10, 19):
                    assert clips.active == 'A05', (n, clips.active)
                elif n in (20, 60):
                    assert clips.active == 'A11', (n, clips.active)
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
            assert clips.active in CLICK_NORMAL, clips.active
            report['click_combo_action'] = True
            clips.cancel()
            rub = pet.pointer.rub
            rub.reset()
            w, h = pet.width(), pet.height()
            y = int(h * 0.25)
            # Single straight pass must not trigger head-rub petting.
            for idx, fx in enumerate((0.30, 0.45, 0.60, 0.72)):
                assert not rub.feed(int(w * fx), y, w, h, True, 10000 + idx * 60)
            rub.reset()
            fired = False
            for idx, fx in enumerate((0.30, 0.70, 0.30, 0.70)):
                fired = rub.feed(int(w * fx), y, w, h, True, 12000 + idx * 80) or fired
            assert fired and clips.pet_head() and clips.active == 'A10'
            report['head_pet_trigger'] = True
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
