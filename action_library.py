"""Scrollable action library using one static thumbnail per action."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QWidget, QToolButton, QPushButton, QButtonGroup,
                               QScrollArea, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QFrame, QSizePolicy)
from actions import (CATALOG, CATEGORIES, CLICK_FURIOUS, CLICK_NORMAL,
                     CLICK_PROTEST, COUNTS, DRAG, DRAG_LENGTH, HEAD_PET, LABELS)
from run_motion import RUN_MODES
from run_rig import Rig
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
        for i in range(2):
            self.grid.setColumnStretch(i,1)
        for key, (category,title,_) in CATALOG.items():
            card = QToolButton()
            card.setObjectName('clip')
            card.setText(title)
            card.setCheckable(True)
            card.setAccessibleName('播放'+title)
            if key in RUN_MODES:
                card.setToolTip('原地向右跑 → 转身向左跑 → 收步 · 约 4 秒')
            else:
                length = (DRAG_LENGTH if key in DRAG else COUNTS[key])/24
                if key in DRAG:
                    hint = '提起 → 悬空轻晃 → 轻轻落地'
                elif key in CLICK_NORMAL:
                    hint = '日常点击随机触发'
                elif key == CLICK_PROTEST:
                    hint = '连击 10–19 次触发'
                elif key == CLICK_FURIOUS:
                    hint = '连击 ≥20 次触发'
                elif key == HEAD_PET:
                    hint = '在头顶轻搓抚摸触发'
                elif key == 'E01':
                    hint = '互动动作 · 待机时也会悄悄触发'
                elif key == 'E02':
                    hint = '互动动作 · 双手炫大福与团子'
                else:
                    hint = category
                card.setToolTip(f'{hint} · {length:.2f} 秒')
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
                self.grid.addWidget(card,shown//2,shown%2)
                shown+=1
            card.setVisible(match)
        self.scroll.verticalScrollBar().setValue(0)

    def play(self, key):
        self.idle.actions.manual_play(key)
        self.refresh()

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        a=self.idle
        # On a cold switch from Phoebe, the worker is still reading A01.
        # Delay the first PNG/WebP thumbnail pass until Idle.finish signals
        # completion. Concurrent plugin discovery can deadlock on the GIL.
        if self.isVisible() and a.uses_outfit and not a.job and not self.loaded:
            clips=self.idle.actions
            rig = None
            for key,card in self.clips.items():
                pix=self.idle.original
                i=CATALOG[key][2]
                try:
                    if key in RUN_MODES:
                        if rig is None:
                            rig = clips.run.rigs.get(1) or Rig(clips.folder.parent/'run', True)
                        wheel = RUN_MODES[key]
                        pix = QPixmap.fromImage(rig.frame(.29 if wheel else .03,
                                                1. if wheel else .52, 376, whirlwind=wheel))
                    else:
                        pix = clips.frame_pixmap(key, i)
                except (OSError,ValueError,TypeError,KeyError,IndexError):
                    pass
                thumb=pix.scaled(176,188,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                thumb.setDevicePixelRatio(2)
                card.setIcon(QIcon(thumb))
            self.loaded=True
        ready=a.actions.playable()
        current=a.actions.active
        selected='A03a' if current in DRAG else current
        for key,card in self.clips.items():
            card.setEnabled(ready)
            card.setChecked(ready and key==selected)
        if a.job:
            text='正在读取资源…'
        elif a.key!=BUILTIN or not a.enabled or a.failed:
            text='在「装扮管理」中选择初始红衣并开启待机动画，即可播放。'
        elif not a.pet.isVisible():
            text='请先显示桌宠。'
        elif a.message and '资源异常' in a.message:
            text=a.message
        elif not current:
            text='点击卡片播放动作，结束后自动回到待机。'
        else:
            text=f'正在播放 · {LABELS[current]}     点击卡片切换动作'
        self.status.setText(text)
