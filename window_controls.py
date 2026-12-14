"""Theme-independent controls for the light settings surface."""
from PySide6.QtCore import Qt, QRectF, QSignalBlocker, QSize, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QSlider, QSpinBox, QWidget, QHBoxLayout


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
