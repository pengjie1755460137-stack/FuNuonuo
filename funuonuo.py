"""FuNuonuo v0.0.2 — local, animated desktop companion."""
from pathlib import Path
import sys

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QWidget

from idle import CACHE, Idle

VERSION = "0.0.2"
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
        self.probe = None
        self.offset = None
        self.menu = QMenu(self)
        self.reset_action = self.menu.addAction("回到主屏右下角", self.reset_position)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("退出弗糯糯", self.close)

    def showEvent(self, event):
        super().showEvent(event)
        self.reset_position()
        if self.idle:
            self.idle.start()

    def hideEvent(self, event):
        if self.idle:
            self.idle.stop()
        super().hideEvent(event)

    def reset_position(self):
        self.offset = None
        area = QApplication.primaryScreen().availableGeometry()
        self.move(fit_position(area.bottomRight(), self.size(),
                               area.adjusted(0, 0, -20, -20)))

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(self.rect(), self.picture)

        if self.probe and self.idle.slot >= 0:
            self.probe.record(self.idle.slot)

    def mousePressEvent(self, event):
        point = event.globalPosition().toPoint()
        if event.button() == Qt.LeftButton:
            self.offset = point - self.pos()
        elif event.button() == Qt.RightButton:
            self.offset = None
            self.menu.popup(point)

    def mouseMoveEvent(self, event):
        if self.offset is None or not event.buttons() & Qt.LeftButton:
            return
        point = event.globalPosition().toPoint()
        screen = QApplication.screenAt(point)
        if screen:
            self.move(fit_position(point - self.offset, self.size(), screen.availableGeometry()))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.offset = None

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
    pet.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
