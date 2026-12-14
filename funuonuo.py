"""FuNuonuo v0.0.3 — local, animated desktop companion."""
from pathlib import Path
import sys

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QWidget

from idle import CACHE, Idle
from interaction import Feedback, PointerFilter

VERSION = "0.0.3"
PORTRAIT = Path(__file__).resolve().parent / "local/角色基准/01_弗糯糯红衣/正面.png"


def fit_position(pos, size, area):
    """Keep the whole window in one available screen, including negative origins."""
    return QPoint(
        max(area.x(), min(pos.x(), area.x() + area.width() - size.width())),
        max(area.y(), min(pos.y(), area.y() + area.height() - size.height())),
    )


class Pet(QWidget):
    def __init__(self, portrait=PORTRAIT, idle_folder=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("弗糯糯")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.picture = QPixmap(str(portrait))
        if self.picture.isNull():
            raise ValueError(f"无法读取正面图，请检查文件：\n{portrait}")
        self.setFixedSize(self.picture.size().scaled(200, 200, Qt.KeepAspectRatio))
        self.idle = Idle(self, idle_folder) if idle_folder is not None else None
        self.placed = False
        self.feedback = Feedback(self)
        self.pointer = PointerFilter(self)
        self.probe = None
        self.offset = None
        self.menu = QMenu(self)
        self.reset_action = self.menu.addAction("回到主屏右下角", self.reset_position)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("退出弗糯糯", self.close)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.placed:
            self.reset_position()
            self.placed = True
        if self.idle:
            self.idle.start()
        if QApplication.platformName() != "offscreen":
            self.pointer.refresh()

    def hideEvent(self, event):
        self.pointer.stop()
        self.offset = None
        self.feedback.enter("idle")
        if self.idle:
            self.idle.stop()
        super().hideEvent(event)

    def reset_position(self):
        self.offset = None
        self.feedback.enter("idle")
        area = QApplication.primaryScreen().availableGeometry()
        self.move(fit_position(area.bottomRight(), self.size(),
                               area.adjusted(0, 0, -20, -20)))

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            self.feedback.draw(painter)

        if self.probe and self.idle.slot >= 0:
            self.probe.record(self.idle.slot)

    def mousePressEvent(self, event):
        point = event.globalPosition().toPoint()
        if not self.pointer.hit(event.position()):
            return
        self.pointer.apply(False)
        if event.button() == Qt.LeftButton:
            self.press_point = point
            self.dragged = False
            self.offset = point - self.pos()
        elif event.button() == Qt.RightButton:
            self.offset = None
            if self.feedback.state in ("held", "lift"):
                self.feedback.enter("land")
            self.menu.popup(point)

    def mouseMoveEvent(self, event):
        if self.offset is None or not event.buttons() & Qt.LeftButton:
            return
        point = event.globalPosition().toPoint()
        if not self.dragged:
            if (point - self.press_point).manhattanLength() < QApplication.startDragDistance():
                return
            self.dragged = True
            self.feedback.enter("lift")
        screen = QApplication.screenAt(point)
        if screen:
            self.move(fit_position(point - self.offset, self.size(), screen.availableGeometry()))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.offset is not None:
            self.offset = None
            if self.dragged:
                self.feedback.enter("land")
            elif ((event.globalPosition().toPoint()-self.press_point).manhattanLength()
                  < QApplication.startDragDistance() and self.pointer.hit(event.position())):
                self.feedback.enter("tap")

    def closeEvent(self, event):
        self.menu.hide()
        event.accept()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("弗糯糯")
    app.setApplicationVersion(VERSION)
    try:
        pet = Pet(idle_folder=CACHE)
    except ValueError as error:
        QMessageBox.critical(None, "弗糯糯无法启动", str(error))
        return 1
    app.setWindowIcon(QIcon(pet.picture))
    if "--verify-a01" in sys.argv:
        from playback_check import Probe
        pet.probe = Probe(pet)
    if "--verify-input" in sys.argv:
        from input_check import start
        start(pet)
    pet.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
