"""Opt-in packaged smoke test. Captures only the pet widget."""
from pathlib import Path
import json

from PySide6.QtCore import QPoint, Qt, QTimer, QEvent, QStandardPaths
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication


class Probe:
    def __init__(self, pet):
        self.pet = pet
        self.out = Path(QStandardPaths.writableLocation(
            QStandardPaths.AppLocalDataLocation)) / 'A01-check'
        self.out.mkdir(parents=True, exist_ok=True)
        self.slots = set()
        self.capturing = False
        self.results = {}
        QTimer.singleShot(67000, self.finish)

    def record(self, slot):
        if self.capturing or slot in self.slots:
            return
        self.slots.add(slot)
        if slot in (0, 1, 53, 75, 79, 118, 119, 120):
            QTimer.singleShot(0, lambda: self.capture(slot))
        if slot == 1440:
            QTimer.singleShot(0, self.finish)

    def capture(self, slot):
        self.capturing = True
        if self.pet.idle.slot == slot:
            self.pet.grab().save(str(self.out / f'{slot:03}.png'))
        self.capturing = False

    def finish(self):
        p = self.pet
        result = self.results
        result.update(version=QApplication.applicationVersion(), backend=QApplication.platformName(),
                      dpr=p.devicePixelRatioF(), frames=len(p.idle.frames),
                      elapsed_ms=p.idle.clock.elapsed() if p.idle.frames else 0,
                      missing=sorted(set(range(1440)) - self.slots))
        home = p.pos()
        result['home'] = home.toTuple()
        result['area'] = QApplication.primaryScreen().availableGeometry().getRect()
        point = p.rect().center()
        def send(kind, button, held, pos):
            QApplication.sendEvent(p, QMouseEvent(kind, point, pos+point, button, held, Qt.NoModifier))
        dest = home - QPoint(35, 29)
        send(QEvent.MouseButtonPress, Qt.LeftButton, Qt.LeftButton, home)
        send(QEvent.MouseMove, Qt.NoButton, Qt.LeftButton, dest)
        send(QEvent.MouseButtonRelease, Qt.LeftButton, Qt.NoButton, dest)
        result['drag'] = p.pos() == dest and p.offset is None
        send(QEvent.MouseButtonPress, Qt.RightButton, Qt.RightButton, dest)
        result['menu'] = p.menu.isVisible()
        p.menu.hide()
        p.reset_action.trigger()
        QApplication.processEvents()
        result['after_reset'] = p.pos().toTuple()
        area = QApplication.primaryScreen().availableGeometry()
        result['reset'] = home == p.pos() == area.bottomRight() - QPoint(p.width()+19,p.height()+19)
        p.hide()
        result['paused'] = not p.idle.timer.isActive()
        p.show()
        result['resumed'] = p.idle.ready.isActive()
        p.quit_action.trigger()
        result['closed'] = not p.isVisible()
        (self.out/'report.json').write_text(json.dumps(result, indent=2))
