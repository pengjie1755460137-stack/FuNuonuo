"""Theme-independent controls for the light settings surface."""
import re
import sys

from PySide6.QtCore import Qt, QRectF, QSignalBlocker, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QValidator
from PySide6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel,
                               QSlider, QSpinBox, QVBoxLayout, QWidget)


class Switch(QCheckBox):
    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setFixedSize(46, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_MacShowFocusRect, False)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        on = self.isChecked()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(.45)
            if self.hasFocus():
                p.setPen(QPen(QColor('#a22c40'), 1))
                p.drawRoundedRect(QRectF(.5, .5, 45, 27), 14, 14)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#a22c40' if on else '#e5dfe2'))
            p.drawRoundedRect(QRectF(2, 2, 42, 24), 12, 12)
            p.setBrush(QColor('#ffffff' if on else '#82777e'))
            p.drawEllipse(QRectF(23 if on else 5, 5, 18, 18))


class Percent(QWidget):
    changed = Signal(int)

    def __init__(self, name, low, high):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimumWidth(144)
        self.slider.setFixedHeight(30)
        self.slider.setPageStep(5)
        self.field = QSpinBox()
        self.field.setFixedSize(80, 34)
        self.field.setButtonSymbols(QSpinBox.NoButtons)
        self.field.setAlignment(Qt.AlignCenter)
        self.field.setSuffix('%')
        self.field.setKeyboardTracking(False)
        for item in (self.slider, self.field):
            item.setRange(low, high)
            item.setAccessibleName(name)
            item.setToolTip(f'{low}% – {high}%')
            item.valueChanged.connect(self.update_value)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.field)

    def update_value(self, value):
        self.sync(value)
        self.changed.emit(value)

    def sync(self, value):
        for item in (self.slider, self.field):
            if item.value() != value:
                with QSignalBlocker(item):
                    item.setValue(value)


MENU_INTERVAL_STYLE = """
QLabel#intervalTitle {color:#262330; font-size:13px; background:transparent}
QLabel#intervalBound {color:#766f7a; font-size:11px; background:transparent}
QSpinBox#intervalField {
    background:#ffffff; color:#28232a; border:1px solid #c7b5bc;
    border-radius:6px; font-size:13px; font-weight:600; padding:1px 4px;
    selection-background-color:#a32f4b; selection-color:#ffffff;
}
QSpinBox#intervalField:focus {border:2px solid #a32f4b}
QSpinBox#intervalField QLineEdit {
    background:transparent; color:#28232a;
    selection-background-color:#a32f4b; selection-color:#ffffff;
}
QSlider#intervalSlider::groove:horizontal {height:4px; background:#dfd5d9; border-radius:2px}
QSlider#intervalSlider::sub-page:horizontal {background:#a32f4b; border-radius:2px}
QSlider#intervalSlider::handle:horizontal {
    background:#ffffff; border:2px solid #a32f4b;
    width:12px; height:12px; margin:-6px 0; border-radius:7px;
}
QSlider#intervalSlider::handle:horizontal:disabled {border-color:#b8aeb2; background:#f2eef0}
"""


class _MenuSpinBox(QSpinBox):
    def __init__(self, low, high):
        super().__init__()
        self._low = low
        self._high = high
        self.setObjectName('intervalField')
        self.setRange(low, high)
        self.setSuffix(' 秒')
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setAlignment(Qt.AlignCenter)
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_MacShowFocusRect, False)

    def _digits(self, text):
        raw = text
        suffix = self.suffix()
        if suffix and raw.endswith(suffix):
            raw = raw[:-len(suffix)]
        return raw.strip()

    def validate(self, text, pos):
        raw = self._digits(text)
        if not raw:
            return (QValidator.Intermediate, text, pos)
        if not re.fullmatch(r'\d{1,4}', raw):
            return (QValidator.Invalid, text, pos)
        val = int(raw)
        if self._low <= val <= self._high:
            return (QValidator.Acceptable, text, pos)
        return (QValidator.Intermediate, text, pos)

    def fixup(self, text):
        raw = self._digits(text)
        if not raw or not raw.isdigit():
            return str(self.value())
        val = max(self._low, min(self._high, int(raw)))
        return str(val)

    def valueFromText(self, text):
        raw = self._digits(text)
        if raw.isdigit():
            return max(self._low, min(self._high, int(raw)))
        return self.value()

    def mousePressEvent(self, event):
        if sys.platform == 'darwin' and QApplication.platformName() == 'cocoa':
            try:
                from mac_mouse import activate_app
                activate_app()
            except (OSError, AttributeError):
                pass
        win = self.window()
        if win is not None:
            win.activateWindow()
        self.setFocus(Qt.MouseFocusReason)
        super().mousePressEvent(event)
        self.selectAll()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.interpretText()
            self.editingFinished.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class IdleIntervalControl(QWidget):
    changed = Signal(int)

    def __init__(self, low=5, high=120, value=15):
        super().__init__()
        self.setObjectName('idleInterval')
        self.setFixedWidth(212)
        self.setStyleSheet(MENU_INTERVAL_STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 6, 12, 8)
        outer.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        title = QLabel('触发间隔')
        title.setObjectName('intervalTitle')
        self.field = _MenuSpinBox(low, high)
        self.field.setFixedSize(68, 26)
        self.field.setAccessibleName('待机触发间隔秒数')
        self.field.setToolTip(f'输入 {low}–{high} 秒后按回车确认')
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.field)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)
        lo_lbl = QLabel(f'{low}s')
        lo_lbl.setObjectName('intervalBound')
        hi_lbl = QLabel(f'{high}s')
        hi_lbl.setObjectName('intervalBound')
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setObjectName('intervalSlider')
        self.slider.setRange(low, high)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(5)
        self.slider.setFixedHeight(24)
        self.slider.setAccessibleName('待机触发间隔滑块')
        self.slider.setToolTip(f'拖动调整 {low}–{high} 秒')
        bottom.addWidget(lo_lbl)
        bottom.addWidget(self.slider, 1)
        bottom.addWidget(hi_lbl)
        outer.addLayout(top)
        outer.addLayout(bottom)
        self.sync(value)
        for item in (self.slider, self.field):
            item.valueChanged.connect(self.update_value)

    def update_value(self, value):
        self.sync(value)
        self.changed.emit(value)

    def sync(self, value):
        for item in (self.slider, self.field):
            if item.value() != value:
                with QSignalBlocker(item):
                    item.setValue(value)
