"""Isolated release checks. Use copies of shipped display frames only."""
import json
from pathlib import Path
import tempfile
import traceback
import zipfile
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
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
    report = dict(version=QApplication.applicationVersion())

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
