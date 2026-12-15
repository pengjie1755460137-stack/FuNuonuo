"""One AppKit material per visible surface. No screen capture or repaint loop."""
import ctypes
from functools import cache
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QMenu


@cache
def native():
    root = Path(__file__).resolve().parent
    if not getattr(sys, 'frozen', False):
        root /= 'work'
    fn = ctypes.CDLL(str(root/'glass.dylib')).installGlass
    fn.argtypes = (ctypes.c_void_p, ctypes.c_double)
    fn.restype = ctypes.c_int
    return fn


def install(widget, radius):
    if QApplication.platformName() == 'cocoa':
        try:
            return native()(int(widget.winId()), radius)
        except (OSError, AttributeError):
            pass
    return 0


def backdrop(widget, radius=0):
    with QPainter(widget) as p:
        p.setRenderHint(QPainter.Antialiasing)
        tint = QLinearGradient(0, 0, widget.width(), widget.height())
        alpha = (149 if radius else 127) if widget.glass else 255
        for at, color in [(0, '#fff4f3'), (.43, '#faf9ff'), (1, '#dceff4')]:
            c = QColor(color)
            c.setAlpha(alpha)
            tint.setColorAt(at, c)
        p.setPen(QPen(QColor(255,255,255,200), 1))
        p.setBrush(tint)
        p.drawRoundedRect(widget.rect().adjusted(0,0,-1,-1), radius, radius)


MENU = """
QMenu {background:transparent; color:#262330; border:0; padding:6px; font-size:14px}
QMenu::item {padding:5px 29px 5px 13px; border-radius:8px; background:transparent}
QMenu::item:selected {background:#286fe6; color:white}
QMenu::item:disabled {color:#787480}
QMenu::separator {height:1px; background:rgba(80,68,95,40); margin:5px 9px}
"""


class GlassMenu(QMenu):
    def __init__(self, parent, title=''):
        super().__init__(title, parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(MENU)
        self.glass = 0

    def addMenu(self, title):
        if isinstance(title, str):
            submenu = GlassMenu(self, title)
            super().addMenu(submenu)
            return submenu
        return super().addMenu(title)

    def showEvent(self, event):
        super().showEvent(event)
        self.glass = install(self, 14)

    def paintEvent(self, event):
        backdrop(self, 14)
        super().paintEvent(event)
