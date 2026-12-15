"""Scrollable action library using one static thumbnail per action."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QWidget, QToolButton, QPushButton, QButtonGroup,
                               QScrollArea, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QFrame, QSizePolicy)
from actions import CATALOG, CATEGORIES, COUNTS, LABELS
from wardrobe import BUILTIN, decode, file_bytes


class ActionLibrary(QWidget):
    def __init__(self, idle):
        super().__init__()
        from settings_panel import label
        self.idle = idle
        self.clips = {}
        self.loaded = False
        self.filters = QButtonGroup(self)
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(12)
        line = QHBoxLayout()
        for n, text in enumerate(('全部', *CATEGORIES)):
            option = QPushButton(text)
            option.setCheckable(True)
            option.setObjectName('filter')
            self.filters.addButton(option, n)
            line.addWidget(option)
        self.filters.button(0).setChecked(True)
        self.filters.idClicked.connect(self.filter)
        line.addStretch()
        box.addLayout(line)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.grid = QGridLayout(content)
        self.grid.setContentsMargins(1,1,8,1)
        self.grid.setSpacing(10)
        self.grid.setAlignment(Qt.AlignTop)
        for i in range(3):
            self.grid.setColumnStretch(i,1)
        for key, (category,title,_) in CATALOG.items():
            card = QToolButton()
            card.setObjectName('clip')
            card.setText(title)
            card.setCheckable(True)
            card.setAccessibleName('播放'+title)
            length = COUNTS.get(key,120)/24
            card.setToolTip(f'{category} · {length:g} 秒' + ('，随后自动落地' if key in ('A03a','A03b') else ''))
            card.setIconSize(QSize(88,94))
            card.setFixedHeight(132)
            card.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            card.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            card.setCursor(Qt.PointingHandCursor)
            card.clicked.connect(lambda _,k=key: self.play(k))
            self.clips[key]=card
        self.scroll.setWidget(content)
        box.addWidget(self.scroll,1)
        self.status = label('', 'muted')
        box.addWidget(self.status)
        self.filter(0)
        self.refresh()

    def filter(self, n):
        shown=0
        for key,card in self.clips.items():
            self.grid.removeWidget(card)
            match = not n or CATALOG[key][0] == CATEGORIES[n-1]
            if match:
                self.grid.addWidget(card,shown//3,shown%3)
                shown+=1
            card.setVisible(match)
        self.scroll.verticalScrollBar().setValue(0)

    def play(self, key):
        self.idle.actions.manual_play(key)
        self.refresh()

    def showEvent(self,event):
        super().showEvent(event)
        if not self.loaded:
            clips=self.idle.actions
            for key,card in self.clips.items():
                pix=self.idle.original
                if key!='A01':
                    i=CATALOG[key][2]
                    try:
                        data=file_bytes(clips.folder/f'{key}-{i:03}.webp')
                        pix=QPixmap.fromImage(decode(data,clips.hashes[key][i],i))
                    except (OSError,ValueError,TypeError,KeyError,IndexError):
                        pass
                thumb=pix.scaled(176,188,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                thumb.setDevicePixelRatio(2)
                card.setIcon(QIcon(thumb))
            self.loaded=True
        self.refresh()

    def refresh(self):
        a=self.idle
        ready=a.actions.playable()
        current=a.actions.active or 'A01'
        for key,card in self.clips.items():
            card.setEnabled(ready)
            card.setChecked(ready and key==current)
        if a.job:
            text='正在读取资源…'
        elif a.key!=BUILTIN or not a.enabled or a.failed:
            text='在「装扮管理」中选择初始红衣并开启待机动画，即可播放。'
        elif not a.pet.isVisible():
            text='请先显示桌宠。'
        elif a.message and '资源异常' in a.message:
            text=a.message
        else:
            text=f'正在播放 · {LABELS[current]}     点击卡片切换动作'
        self.status.setText(text)
