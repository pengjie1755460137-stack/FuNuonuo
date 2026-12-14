"""Packaged checks in an isolated profile. No app replacement or login changes."""
import json
from pathlib import Path
import sys
import tempfile
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QTextBrowser
from snapshots import Backups, atomic_json, read_json, restore_settings


def start(pet, folder):
    folder.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.TemporaryDirectory(dir=folder)
    profile = Path(tmp.name)
    c = pet.updates
    c.profile = profile
    c.home = profile/'updates'
    c.downloads = c.home/'downloads'
    c.backups = Backups(profile,c.backups.bundle,c.tag)
    report = dict(version=QApplication.applicationVersion())

    def wait():
        for _ in range(900):
            if not c.job:
                return
            yield 100
        raise RuntimeError('timeout')

    def sequence():
        pet.open_panel(3)
        ui = pet.panel.updater
        yield 400
        report['offline'] = not c.job and not any(c.options[k] for k in ('auto','startup','interval'))
        report['ahead'] = c.candidate() is None
        pet.panel.grab().save(str(folder/'panel.png'))
        def dismiss():
            d = QApplication.activeModalWidget()
            if d:
                b = d.findChild(QTextBrowser)
                report['log'] = bool(b and c.tag in b.toPlainText() and 'v0.0.1' in b.toPlainText())
                d.reject()
        QTimer.singleShot(250, dismiss)
        ui.changelog()
        def select_old():
            from PySide6.QtWidgets import QListWidget
            d = QApplication.activeModalWidget()
            if d:
                d.findChild(QListWidget).setCurrentRow(1)
                d.accept()
        QTimer.singleShot(200,select_old)
        ui.history_dialog()
        report['selection'] = ui.selected == c.visible()[1] and not c.job
        ui.selected = None
        ui.refresh()
        if '--check-github' in sys.argv:
            ui.check.click()
            yield from wait()
            report['online'] = c.source
            report['message'] = c.message
            report['releases'] = [r.tag for r in c.visible()]
            pet.panel.grab().save(str(folder/'online.png'))
        config = profile/'window-v2.json'
        atomic_json(config,dict(scale=93))
        ui.copy.click()
        yield from wait()
        report['first'] = c.backups.info() is not None
        atomic_json(config,dict(scale=107))
        c.backup()
        yield from wait()
        report['rotated'] = (c.backups.info()['values']['window-v2.json']['scale']==107 and
                             len(list(c.home.rglob('application.zip')))==1)
        pet.panel.grab().save(str(folder/'backup.png'))
        atomic_json(config,dict(scale=147))
        app,values = c.backups.restore()
        restore_settings(profile,values)
        report['restored'] = app.is_dir() and read_json(config)==dict(scale=107)
    steps = sequence()
    def run():
        try:
            delay = next(steps)
        except StopIteration:
            pass
        except Exception:
            report['error'] = traceback.format_exc()
            report['status'] = c.message
        else:
            QTimer.singleShot(delay,run)
            return
        (folder/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        tmp.cleanup()
        pet.quit_action.trigger()
    QTimer.singleShot(400,run)
