"""Scrollable action library using one static thumbnail per action."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget, QToolButton, QPushButton, QButtonGroup,
                               QComboBox, QScrollArea, QVBoxLayout, QHBoxLayout,
                               QGridLayout, QFrame, QSizePolicy)
from actions import (CATALOG, CATEGORIES, CLICK_FURIOUS, CLICK_NORMAL,
                     CLICK_PROTEST, COUNTS, HEAD_PET, IDLE_MODES, LABELS,
                     matches_category)
from characters import ORIGINAL, PANG


class ActionLibrary(QWidget):
    def __init__(self, idle):
        super().__init__()
        from settings_panel import label
        self.idle = idle
        self.clips = {}
        self.loaded_look = None
        self.filters = QButtonGroup(self)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        line = QHBoxLayout()
        line.setSpacing(6)
        for n, text in enumerate(('全部', *CATEGORIES)):
            option = QPushButton(text)
            option.setCheckable(True)
            option.setObjectName('filter')
            self.filters.addButton(option, n)
            line.addWidget(option)
        self.filters.button(0).setChecked(True)
        self.filters.idClicked.connect(self.filter)
        line.addStretch()
        line.addWidget(label('待机', 'muted'))
        self.idle_picker = QComboBox()
        self.idle_picker.setObjectName('idleMode')
        self.idle_picker.setAccessibleName('待机模式')
        for mode, title in IDLE_MODES:
            self.idle_picker.addItem(title, mode)
        self.idle_picker.currentIndexChanged.connect(self._on_idle_mode_changed)
        line.addWidget(self.idle_picker)
        box.addLayout(line)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.grid = QGridLayout(content)
        self.grid.setContentsMargins(1, 1, 8, 1)
        self.grid.setSpacing(10)
        self.grid.setAlignment(Qt.AlignTop)
        for i in range(2):
            self.grid.setColumnStretch(i, 1)
        for key, (category, title, _) in CATALOG.items():
            card = QToolButton()
            card.setObjectName('clip')
            card.setText(title)
            card.setCheckable(True)
            card.setAccessibleName('播放' + title)
            length = COUNTS[key] / 24
            if key in CLICK_NORMAL:
                hint = '日常点击随机触发'
            elif key == CLICK_PROTEST:
                hint = '连击 10–19 次触发'
            elif key == CLICK_FURIOUS:
                hint = '连击 ≥20 次触发'
            elif key == HEAD_PET:
                hint = '互动动作 · 在头顶轻搓抚摸触发'
            elif key == 'E03':
                hint = '待机 / 互动动作 · 连续悠闲吃 4 片薯片'
            elif key == 'E01':
                hint = '待机 / 互动动作 · 待机时也会悄悄触发'
            elif key == 'E02':
                hint = '互动动作 · 双手炫大福与团子'
            else:
                hint = category
            card.setToolTip(f'{hint} · {length:.2f} 秒')
            card.setIconSize(QSize(88, 94))
            card.setFixedHeight(132)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            card.setCursor(Qt.PointingHandCursor)
            card.clicked.connect(lambda _, k=key: self.play(k))
            self.clips[key] = card
        self.scroll.setWidget(content)
        box.addWidget(self.scroll, 1)
        self.status = label('', 'muted')
        box.addWidget(self.status)
        self.filter(0)
        self.refresh()

    @property
    def loaded(self):
        return self.loaded_look is not None

    def _on_idle_mode_changed(self, index):
        mode = self.idle_picker.itemData(index)
        if mode and mode != self.idle.actions.idle_mode:
            self.idle.actions.set_idle_mode(mode)
            self.refresh()

    def filter(self, n):
        shown = 0
        for key, card in self.clips.items():
            self.grid.removeWidget(card)
            match = not n or matches_category(key, CATEGORIES[n - 1])
            if match:
                self.grid.addWidget(card, shown // 2, shown % 2)
                shown += 1
            card.setVisible(match)
        self.scroll.verticalScrollBar().setValue(0)

    def play(self, key):
        self.idle.actions.manual_play(key)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        a = self.idle
        # Sync idle mode combo without firing recursive signals.
        mode = a.actions.idle_mode
        idx = self.idle_picker.findData(mode)
        if idx >= 0 and self.idle_picker.currentIndex() != idx:
            self.idle_picker.blockSignals(True)
            self.idle_picker.setCurrentIndex(idx)
            self.idle_picker.blockSignals(False)
        # On a cold switch from Phoebe, the worker is still reading A01.
        # Delay the first PNG/WebP thumbnail pass until Idle.finish signals
        # completion. Concurrent plugin discovery can deadlock on the GIL.
        target_look = PANG if a.is_pang else (ORIGINAL if a.uses_outfit else None)
        if self.isVisible() and target_look is not None and not a.job and self.loaded_look != target_look:
            if target_look == PANG:
                plush = a.plush or a.ensure_plush()
                if plush is not None:
                    for key, card in self.clips.items():
                        pix = a.still
                        try:
                            pix = plush.thumbnail(key)
                        except (OSError, ValueError, TypeError, KeyError, IndexError):
                            pass
                        thumb = pix.scaled(176, 188, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        thumb.setDevicePixelRatio(2)
                        card.setIcon(QIcon(thumb))
                    self.loaded_look = PANG
            else:
                clips = self.idle.actions
                for key, card in self.clips.items():
                    pix = self.idle.original
                    i = CATALOG[key][2]
                    try:
                        pix = clips.frame_pixmap(key, i)
                    except (OSError, ValueError, TypeError, KeyError, IndexError):
                        pass
                    thumb = pix.scaled(176, 188, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    thumb.setDevicePixelRatio(2)
                    card.setIcon(QIcon(thumb))
                self.loaded_look = ORIGINAL
        ready = a.actions.playable()
        self.idle_picker.setEnabled(a.is_nuonuo and not a.job and (a.uses_outfit or not a.plush_failed))
        current = a.actions.active
        for key, card in self.clips.items():
            card.setEnabled(ready)
            card.setChecked(ready and key == current)
        if a.job:
            text = '正在读取资源…'
        elif not a.is_nuonuo:
            text = '切回弗糯糯后即可使用动作库。'
        elif a.is_pang and a.plush_failed:
            text = '胖糯糯动态不可用，当前仅展示静态图。'
        elif a.uses_outfit and (a.key != 'red' or not a.enabled or a.failed):
            text = '在「装扮管理」中选择初始红衣并开启待机动画，即可播放。'
        elif not a.pet.isVisible():
            text = '请先显示桌宠。'
        elif a.message and '资源异常' in a.message:
            text = a.message
        elif not current:
            text = f'点击卡片预览播放 · 待机间隔 {a.actions.idle_interval} 秒（右键「待机」可调 5–120 秒）'
        else:
            text = f'正在播放 · {LABELS.get(current, current)}     点击卡片切换动作'
        self.status.setText(text)
