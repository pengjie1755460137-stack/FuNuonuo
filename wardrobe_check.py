"""Isolated release checks. Use copies of shipped display frames only."""
import json
from pathlib import Path
import tempfile
import traceback
import zipfile
from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from characters import NUONUO, ORIGINAL, PANG, PHOEBE, appearance, current
from wardrobe import BUILTIN


def sample(library, path):
    m = library.info(BUILTIN)
    indexes = range(0,120,2)
    m.update(id='red-sample', version='1.0.0', name='初始红衣 · 导入示例', title='待机示例', fps=12,
             sha256=[m['sha256'][i] for i in indexes], kind='idle')
    m.pop('source', None)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('manifest.json', json.dumps(m, ensure_ascii=False, indent=2))
        for j, i in enumerate(indexes):
            z.write(library.builtin / f'{i:03}.webp', f'{j:03}.webp')


def start(pet, folder):
    folder.mkdir(parents=True, exist_ok=True)
    temp = tempfile.TemporaryDirectory(dir=folder)
    a = pet.idle
    a.library.root = Path(temp.name)
    report = dict(version=QApplication.applicationVersion(), backend=QApplication.platformName())

    def wait():
        for _ in range(300):
            if not a.job:
                return
            yield 30
        raise RuntimeError("resource job timeout")

    def sequence():
        yield from wait()
        pet.open_panel(2)
        pet.panel.section_button.click()
        ui = pet.panel.resources
        yield 400
        report['default'] = len(a.frames) == 120 and a.timer.isActive()
        pet.panel.grab().save(str(folder/'wardrobe.png'))
        people = pet.panel.character_buttons
        pet.motion_items['E01'].trigger()
        yield 160
        assert a.actions.active == 'E01'
        start_pos = pet.pos()
        people[PHOEBE].click()
        yield 250
        report['person'] = (a.character == current(a.library.root) == PHOEBE
                            and pet.panel.static_page.isVisible() and pet.pos() == start_pos
                            and pet.windowTitle() == '弗糯糯')
        report['no_animation'] = not (a.actions.active or a.actions.run.gait or a.frames
                                      or a.timer.isActive() or a.ready.isActive() or a.sample.isActive())
        report['no_motion_menu'] = not pet.motion_menu.menuAction().isVisible()
        pet.panel.grab().save(str(folder/'phoebe-settings.png'))
        pet.grab().save(str(folder/'phoebe-desktop.png'))
        point = pet.rect().center()
        report['alpha'] = pet.pointer.hit(point) and not pet.pointer.hit(QPoint(2, 2))
        def send(kind, delta=QPoint()):
            button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
            held = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
            event = QMouseEvent(kind, point+delta, pet.mapToGlobal(point+delta), button, held, Qt.NoModifier)
            QApplication.sendEvent(pet, event)
        send(QEvent.MouseButtonPress)
        send(QEvent.MouseButtonRelease)
        report['silent'] = not pet.voice.count and pet.feedback.state == 'idle'
        send(QEvent.MouseButtonPress)
        send(QEvent.MouseMove, QPoint(-42,-24))
        yield 175
        report['move_only'] = (pet.pos() == start_pos-QPoint(42,24) and pet.feedback.state == 'idle'
                               and not a.actions.run.gait and pet.picture is a.phoebe)
        send(QEvent.MouseButtonRelease)
        pet.hide()
        pet.show()
        yield 250
        report['static_resume'] = pet.picture is a.phoebe and not a.timer.isActive()
        # Reopen against the same isolated preferences, with no cached
        # action thumbnails. This is the cold-switch regression path.
        fresh = type(pet)(idle_folder=a.library.builtin, resource_root=a.library.root)
        fresh.show()
        fresh.open_panel(2)
        yield 150
        assert fresh.idle.character == PHOEBE and not fresh.panel.library.loaded
        fresh.panel.character_buttons[NUONUO].click()
        assert fresh.idle.job and not fresh.panel.library.loaded
        for _ in range(200):
            if fresh.idle.timer.isActive():
                break
            yield 30
        report['cold_return'] = (fresh.idle.actions.playable() and fresh.panel.library.loaded
                                 and all(not c.icon().isNull() for c in fresh.panel.library.clips.values()))
        fresh.panel.grab().save(str(folder/'cold-return.png'))
        fresh.panel.close()
        fresh.hide()
        fresh.deleteLater()
        people[NUONUO].click()
        yield from wait()
        yield 320
        report['original_actions'] = (a.is_nuonuo and a.actions.playable() and ui.isVisible()
                                      and pet.motion_menu.menuAction().isVisible())
        looks = pet.panel.look_buttons
        pet.motion_items['E02'].trigger()
        yield 180
        assert a.actions.active == 'E02'
        before = pet.pos()
        pet.sync_outfit_menu()
        top_texts = [act.text() for act in pet.menu.actions() if act.text()]
        assert '装扮' in top_texts and '装扮与动作…' not in top_texts
        pet.outfit_items[PANG].trigger()
        yield 160
        assert a.is_pang and pet.outfit_items[PANG].isChecked()
        pet.outfit_items['original'].trigger()
        yield from wait()
        yield 200
        report['outfit_menu_switch'] = a.uses_outfit and pet.outfit_items['original'].isChecked()
        looks[PANG].click()
        yield 160
        report['pang'] = (a.is_nuonuo and a.is_pang and a.appearance == appearance(a.library.root) == PANG
                          and pet.pos() == before and a.still is a.pang and a.plush_running()
                          and pet.panel.library.isVisible() and pet.panel.library.loaded_look == PANG
                          and not pet.panel.run_row.isHidden() and not pet.panel.section_button.isVisible()
                          and set(people) == {NUONUO, PHOEBE} and pet.motion_menu.menuAction().isVisible())
        report['pang_alpha'] = pet.pointer.hit(point) and not pet.pointer.hit(QPoint(2, 2))
        pet.panel.grab().save(str(folder/'pang-settings.png'))
        pet.grab().save(str(folder/'pang-desktop.png'))
        # Verify the chip-eating pose directly through the live plush renderer synchronously.
        saved_pic = pet.picture
        pet.picture = a.plush.frame(6.5, 0.0, 2.30, large=pet.width() > 220, chips=4)
        pet.grab().save(str(folder/'pang-snack.png'))
        pet.picture = saved_pic
        pet.update()
        send(QEvent.MouseButtonPress)
        send(QEvent.MouseButtonRelease)
        yield 85
        report['pang_tap'] = (pet.voice.count == 1 and pet.feedback.state == 'tap'
                              and a.plush_running() and a.actions.active in ('A02', 'A06', 'A07', 'A08', 'A09'))
        pet.grab().save(str(folder/'pang-tap.png'))
        yield 850
        a.actions.cancel()
        send(QEvent.MouseButtonPress)
        send(QEvent.MouseMove, QPoint(-28, -8))
        yield 120
        report['pang_move'] = (pet.pos() == before-QPoint(28,8) and a.still is a.pang
                               and a.plush_running() and a.actions.run.gait is not None)
        send(QEvent.MouseButtonRelease)
        yield 400
        a.actions.cancel()
        report['pang_actions'] = (a.actions.manual_play('A02') and a.actions.active == 'A02'
                                  and a.actions.manual_play('E03') and a.actions.active == 'E03' and a.plush_eating
                                  and a.actions.manual_play('R02') and a.actions.run.gait is not None
                                  and a.actions.run.gait.whirlwind)
        a.actions.cancel()
        fresh = type(pet)(idle_folder=a.library.builtin, resource_root=a.library.root)
        fresh.show()
        fresh.open_panel(2)
        yield 150
        report['pang_reopen'] = (fresh.idle.still is fresh.idle.pang and fresh.idle.plush_running()
                                 and fresh.panel.look_buttons[PANG].isChecked()
                                 and fresh.panel.library.loaded_look == PANG and not fresh.idle.job)
        fresh.panel.close()
        fresh.hide()
        fresh.deleteLater()
        looks[ORIGINAL].click()
        yield from wait()
        yield 300
        report['pang_return'] = a.actions.playable() and ui.isVisible() and len(a.frames) == 120
        ui.toggle.click()
        yield 80
        report['disabled'] = not a.enabled and not a.frames and not a.timer.isActive()
        report['static_builtin'] = pet.picture.cacheKey() == a.original.cacheKey()
        pet.grab().save(str(folder/'static.png'))
        ui.preview.click()
        yield from wait()
        yield 300
        report['preview'] = a.previewing and a.sample.isActive() and not a.timer.isActive()
        ui.preview.click()
        report['released'] = not a.frames
        ui.toggle.click()
        yield from wait()
        source = folder/'example.zip'
        sample(a.library, source)
        a.install(source)
        yield from wait()
        key = 'red-sample@1.0.0'
        report['install'] = a.library.info(key)['fps'] == 12 and a.key == BUILTIN
        a.select(key)
        yield from wait()
        yield 400
        report['switched'] = len(a.frames) == 60 and a.slot > 0 and a.key == key
        pet.panel.grab().save(str(folder/'sample.png'))
        saved = (a.library.root/'selection.json').read_bytes()
        looks[PANG].click()
        assert a.still is a.pang and a.plush_running()
        people[PHOEBE].click()
        yield 200
        assert a.character == PHOEBE and not a.frames and a.plush is None
        people[NUONUO].click()
        report['pang_remembered'] = a.still is a.pang and a.plush_running() and looks[PANG].isChecked()
        looks[ORIGINAL].click()
        yield from wait()
        yield 300
        report['outfit_preserved'] = (len(a.frames) == 60 and a.key == key and a.timer.isActive()
                                      and (a.library.root/'selection.json').read_bytes() == saved)
        ui.toggle.click()
        report['static_external'] = not a.frames and not a.enabled and a.still is pet.picture
        ui.toggle.click()
        yield from wait()
        a.check()
        yield from wait()
        report['integrity'] = '校验通过' in a.message
        a.install(source)
        yield from wait()
        report['duplicate'] = '已安装' in a.message and a.key == key
        a.clean()
        report['preserved'] = a.library.info(key)['fps'] == 12
        (a.library.folder(key)/'002.webp').write_bytes(b'bad')
        a.check()
        yield from wait()
        yield 300
        report['recovered'] = a.key == BUILTIN and len(a.frames) == 120 and a.timer.isActive()
        pet.hide()
        a.trim()
        report['trim'] = not a.frames
        pet.show()
        yield from wait()
        yield 350
        report['resume'] = a.timer.isActive()
        report['complete'] = True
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
        temp.cleanup()
        pet.quit_action.trigger()
    QTimer.singleShot(200, run)
