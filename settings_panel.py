"""Management window shared by the pet and the menu bar."""
from PySide6.QtCore import Qt, QUrl, QTimer, QSize
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from characters import APPEARANCES, ORIGINAL, PANG
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QButtonGroup)
from window_controls import Switch, Percent
from glass import backdrop, install
from wander import WALK_DISTS, WALK_FREQS

REPO = 'https://github.com/pengjie1755460137-stack/FuNuonuo'
STYLE = """
QWidget {font-size:14px;color:#29272b;background:transparent}
QFrame#side {background:rgba(255,255,255,94);border:1px solid rgba(255,255,255,192);border-radius:21px}
QFrame#row {background:rgba(255,255,255,153);border:1px solid rgba(255,255,255,235);border-radius:16px}
QToolButton#clip {border:1px solid rgba(255,255,255,230);background:rgba(255,255,255,135);border-radius:17px;font-size:13px}
QToolButton#clip:hover {background:rgba(255,255,255,224);border:1px solid #e9bfcf}
QToolButton#clip:checked {background:rgba(255,236,242,191);color:#992744;border:2px solid #bc526b;font-weight:600}
QToolButton#clip:disabled {color:#797785}
QPushButton#filter {background:rgba(255,255,255,132);border:1px solid rgba(255,255,255,200);padding:5px 11px;border-radius:13px;font-size:13px}
QPushButton#filter:checked {background:#a32f4b;color:#fff}
QPushButton#filter:hover:!checked {background:rgba(255,255,255,235)}
QPushButton#person {padding:3px 14px;border-radius:15px;border:1px solid rgba(255,255,255,210);background:rgba(255,255,255,144)}
QPushButton#person:hover {background:rgba(255,255,255,225);border-color:#e9bfcf}
QPushButton#person:checked {background:rgba(255,236,242,191);color:#992744;border:2px solid #bc526b;font-weight:600}
QLabel#heading {font-size:23px;font-weight:700}
QLabel#brand {font-size:17px;font-weight:600}
QLabel#muted {font-size:12px;color:#585262}
QLabel#alert {font-size:12px;color:#a32a41}
QPushButton {padding:6px 12px;border-radius:12px;border:1px solid rgba(121,93,103,45);background:rgba(255,255,255,176)}
QPushButton:hover {background:#f9e8e7}
QPushButton:pressed {background:#f3d7d5}
QPushButton#nav {text-align:left;background:transparent;padding:10px 14px;border:0;border-radius:16px}
QPushButton#nav:hover {background:#eee2df}
QPushButton#mode:checked,QPushButton#nav:checked {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #c44764,stop:1 #a12949);color:white;font-weight:600}
QPushButton:disabled,QCheckBox:disabled {color:#958a89}
QSpinBox, QSpinBox QLineEdit {background:#fff;color:#28232a;selection-background-color:#932b40;selection-color:#fff}
QSpinBox {border:1px solid #c7b5bc;border-radius:7px;font-size:15px;font-weight:600}
QSpinBox:focus {border:2px solid #ac3d52}
QSlider::groove:horizontal {height:5px;background:#e2dadd;border-radius:2px}
QSlider::sub-page:horizontal {background:#ad4054;border-radius:2px}
QSlider::handle:horizontal {background:white;border:2px solid #9d3147;width:14px;margin:-7px 0;border-radius:9px}
QSlider::handle:horizontal:focus {background:#f9e0e5}
QPushButton:focus {border:1px solid #a22c40}
QPushButton#edgeChip {padding:4px 10px;border-radius:10px;font-size:12px;border:1px solid rgba(121,93,103,45);background:rgba(255,255,255,176)}
QPushButton#edgeChip:hover:!checked {background:#f9e8e7}
QPushButton#edgeChip:checked {background:#a32f4b;color:#fff;border-color:#a32f4b;font-weight:600}
QComboBox#idleMode {padding:4px 24px 4px 10px;border-radius:12px;border:1px solid rgba(188,162,172,140);background:rgba(255,255,255,210);font-size:13px;color:#29272b;min-width:96px}
QComboBox#idleMode:hover {background:rgba(255,255,255,240);border-color:#c68798}
QComboBox#idleMode::drop-down {border:0;width:20px}
QComboBox#idleMode QAbstractItemView {background:rgba(255,255,255,245);border:1px solid #e2cdd4;border-radius:10px;selection-background-color:#a32f4b;selection-color:#fff;padding:4px}
QScrollBar:vertical {background:transparent;width:8px;margin:2px 0 2px 0}
QScrollBar::handle:vertical {background:rgba(130,104,116,95);border-radius:4px;min-height:36px}
QScrollBar::handle:vertical:hover {background:rgba(163,47,75,145)}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;background:none;border:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent}
"""


def label(text, style=''):
    item = QLabel(text)
    item.setObjectName(style)
    return item


def button(text, slot):
    item = QPushButton(text)
    item.clicked.connect(lambda: slot())
    return item


def row(title, subtitle, control):
    frame = QFrame()
    frame.setObjectName('row')
    box = QHBoxLayout(frame)
    box.setContentsMargins(15, 9, 15, 9)
    info = QVBoxLayout()
    info.addWidget(label(title))
    info.addWidget(label(subtitle, 'muted'))
    box.addLayout(info, 1)
    control.setAccessibleName(title)
    box.addWidget(control)
    return frame


class Panel(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.glass = 0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName('panel')
        self.setAccessibleName('弗糯糯设置')
        self.setWindowTitle('弗糯糯设置')
        self.setStyleSheet(STYLE)
        self.resize(756, 612)
        shell = QHBoxLayout(self)
        shell.setContentsMargins(12, 12, 0, 12)
        shell.setSpacing(0)
        side = QFrame()
        side.setObjectName('side')
        side.setFixedWidth(174)
        shell.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(14, 20, 14, 20)
        nav.setSpacing(6)
        logo = QLabel()
        pix = (pet.idle.original if pet.idle else pet.picture).scaledToHeight(152, Qt.SmoothTransformation)
        pix.setDevicePixelRatio(2)
        logo.setPixmap(pix)
        logo.setFixedHeight(78)
        logo.setAlignment(Qt.AlignCenter)
        nav.addWidget(logo)
        nav.addWidget(label('弗糯糯', 'brand'), 0, Qt.AlignCenter)
        nav.addSpacing(14)
        self.pages = QStackedWidget()
        shell.addWidget(self.pages, 1)
        self.tabs = QButtonGroup(self)
        self.tabs.idClicked.connect(self.pages.setCurrentIndex)
        self.pages.currentChanged.connect(lambda i: self.tabs.button(i).setChecked(True))
        for i, title in enumerate(('常规设置', '窗口设置', '皮肤与动作', '更新与版本', '运行与性能', '关于项目')):
            tab = QPushButton(title)
            tab.setObjectName('nav')
            tab.setCheckable(True)
            self.tabs.addButton(tab, i)
            nav.addWidget(tab)
            page = QWidget()
            body = QVBoxLayout(page)
            body.setContentsMargins(24, 14, 24, 12)
            body.setSpacing(12)
            if i != 2 or not pet.idle:
                body.addWidget(label(title, 'heading'))
                body.addSpacing(2)
            getattr(self, ('general', 'window_page', 'wardrobe', 'update_page', 'diagnostics', 'about')[i])(body)
            if i != 2:
                body.addStretch()
            self.pages.addWidget(page)
        nav.addStretch()
        nav.addWidget(label('v' + QApplication.applicationVersion(), 'muted'), 0, Qt.AlignCenter)
        pet.settings.changed.connect(self.sync)
        pet.settings.notice.changed.connect(self.sync)
        if pet.idle:
            pet.idle.changed.connect(self.sync)
        self.sync()

    def showEvent(self, event):
        super().showEvent(event)
        self.glass = install(self, 0)
        self.update()

    def paintEvent(self,event):
        backdrop(self)

    def general(self, box):
        self.visible_button = Switch('显示桌宠')
        self.visible_button.clicked.connect(self.pet.toggle_visible)
        box.addWidget(row('显示桌宠', '隐藏后从菜单栏或本窗口找回', self.visible_button))
        self.startup = Switch('登录时启动')
        self.startup.clicked.connect(self.change_login)
        box.addWidget(row('登录 Mac 时启动', '建议先将应用移入「应用程序」', self.startup))
        self.login_hint = label('', 'muted')
        self.login_hint.setWordWrap(True)
        box.addWidget(self.login_hint)
        self.remember = Switch('记住位置')
        self.remember.clicked.connect(self.pet.settings.set_remember)
        box.addWidget(row('记住上次位置', '关闭后从主屏右下角启动', self.remember))
        styles = QWidget()
        line = QHBoxLayout(styles)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        self.run_styles = QButtonGroup(self)
        for i, name in enumerate(('普通跑', '旋风腿')):
            choice = QPushButton(name)
            choice.setObjectName('mode')
            choice.setCheckable(True)
            choice.setMinimumWidth(85)
            self.run_styles.addButton(choice, i)
            line.addWidget(choice)
        self.run_styles.idClicked.connect(self.pet.settings.set_whirlwind)
        self.run_row = row('拖动移动方式', '左右拖动角色时的跑姿，切换后下次拖动生效', styles)
        box.addWidget(self.run_row)
        self.auto_walk = Switch('自主走动')
        self.auto_walk.clicked.connect(self.pet.settings.set_auto_walk)
        walk_card = QFrame()
        walk_card.setObjectName('row')
        walk_outer = QVBoxLayout(walk_card)
        walk_outer.setContentsMargins(15, 9, 15, 10)
        walk_outer.setSpacing(8)
        walk_top = QHBoxLayout()
        walk_top.setContentsMargins(0, 0, 0, 0)
        walk_info = QVBoxLayout()
        walk_info.addWidget(label('自主走动'))
        walk_info.addWidget(label('待机间隙自动在桌面散步，原版与胖糯糯等皮肤同步支持（锁定位置时暂停）', 'muted'))
        walk_top.addLayout(walk_info, 1)
        self.auto_walk.setAccessibleName('自主走动')
        walk_top.addWidget(self.auto_walk)
        walk_outer.addLayout(walk_top)
        self.walk_options = QWidget()
        walk_opts = QHBoxLayout(self.walk_options)
        walk_opts.setContentsMargins(0, 2, 0, 0)
        walk_opts.setSpacing(6)
        walk_opts.addWidget(label('走动频率', 'muted'))
        self.walk_freq_group = QButtonGroup(self)
        self.walk_freq_buttons = {}
        for key, title in WALK_FREQS:
            btn = QPushButton(title)
            btn.setObjectName('edgeChip')
            btn.setCheckable(True)
            btn.setAccessibleName('走动频率：' + title)
            btn.clicked.connect(lambda checked=False, k=key: self.pet.settings.set_walk_freq(k))
            self.walk_freq_group.addButton(btn)
            self.walk_freq_buttons[key] = btn
            walk_opts.addWidget(btn)
        walk_opts.addSpacing(18)
        walk_opts.addWidget(label('走动距离', 'muted'))
        self.walk_dist_group = QButtonGroup(self)
        self.walk_dist_buttons = {}
        for key, title in WALK_DISTS:
            btn = QPushButton(title)
            btn.setObjectName('edgeChip')
            btn.setCheckable(True)
            btn.setAccessibleName('走动距离：' + title)
            btn.clicked.connect(lambda checked=False, k=key: self.pet.settings.set_walk_dist(k))
            self.walk_dist_group.addButton(btn)
            self.walk_dist_buttons[key] = btn
            walk_opts.addWidget(btn)
        walk_opts.addStretch(1)
        walk_outer.addWidget(self.walk_options)
        box.addWidget(walk_card)
        self.warning = label('', 'alert')
        box.addWidget(self.warning)

    def window_page(self, box):
        s = self.pet.settings
        self.scale = Percent('角色大小', 50, 200)
        self.opacity = Percent('不透明度', 20, 100)
        for editor, title, hint, slot in (
                (self.scale, '角色大小', '50% – 200%', s.resize_to),
                (self.opacity, '不透明度', '20% – 100%', s.set_opacity)):
            editor.changed.connect(lambda value, w=editor, apply=slot:
                                   apply(value, preview=w.slider.isSliderDown()))
            editor.slider.sliderReleased.connect(s.save)
            box.addWidget(row(title, hint, editor))
        self.pin = Switch('始终置顶')
        self.lock = Switch('锁定位置')
        self.edge_dock = Switch('贴边嵌入')
        self.through = Switch('鼠标穿透')
        for control, title, hint, slot in (
                (self.pin, '始终置顶', '在普通窗口上方显示', s.set_top),
                (self.lock, '锁定位置', '禁止拖动，仍可点击角色', s.set_locked)):
            control.clicked.connect(slot)
            box.addWidget(row(title, hint, control))
        self.edge_dock.clicked.connect(s.set_edge_dock)
        edge_ctrl = QWidget()
        edge_line = QHBoxLayout(edge_ctrl)
        edge_line.setContentsMargins(0, 0, 0, 0)
        edge_line.setSpacing(6)
        self.dock_left_button = QPushButton('贴左')
        self.dock_left_button.setObjectName('edgeChip')
        self.dock_left_button.setCheckable(True)
        self.dock_left_button.setAccessibleName('贴到左边缘')
        self.dock_left_button.clicked.connect(lambda: self._toggle_dock('left'))
        self.dock_right_button = QPushButton('贴右')
        self.dock_right_button.setObjectName('edgeChip')
        self.dock_right_button.setCheckable(True)
        self.dock_right_button.setAccessibleName('贴到右边缘')
        self.dock_right_button.clicked.connect(lambda: self._toggle_dock('right'))
        edge_line.addWidget(self.dock_left_button)
        edge_line.addWidget(self.dock_right_button)
        edge_line.addSpacing(4)
        edge_line.addWidget(self.edge_dock)
        box.addWidget(row('贴边嵌入', '拖到屏幕左右边缘松手时自动嵌入，靠近时探头', edge_ctrl))
        self.through.clicked.connect(s.set_through)
        box.addWidget(row('鼠标穿透', '右键点桌宠解除，也可从菜单栏关闭', self.through))
        actions = QHBoxLayout()
        actions.addWidget(button('回到主屏', self.pet.find_pet))
        actions.addWidget(button('移到下一屏', s.next_screen))
        self.next_button = actions.itemAt(1).widget()
        actions.addStretch()
        actions.addWidget(button('恢复窗口默认设置', self.defaults))
        box.addLayout(actions)
        self.window_warning = label('', 'alert')
        box.addWidget(self.window_warning)

    def _toggle_dock(self, side):
        if self.pet.dock.side == side:
            self.pet.undock_from_edge()
        else:
            self.pet.dock_to(side)
        self.sync()

    def defaults(self):
        s = self.pet.settings
        s.set_through(False)
        s.set_locked(False)
        s.set_auto_walk(True)
        s.set_walk_freq('normal')
        s.set_walk_dist('medium')
        s.set_edge_dock(True)
        s.set_opacity(100)
        s.set_remember(True)
        s.resize_to(100)
        s.set_top(True)
        self.pet.find_pet()

    def wardrobe(self, box):
        if self.pet.idle:
            from wardrobe_panel import WardrobePanel
            self.resources = WardrobePanel(self.pet.idle, self.sync)
            from action_library import ActionLibrary
            self.library = ActionLibrary(self.pet.idle)
            self.sections = QStackedWidget()
            self.sections.addWidget(self.library)
            self.sections.addWidget(self.resources)
            self.section_title = label('动作库','heading')
            self.section_button = button('皮肤管理', self.switch_section)
            header = QHBoxLayout()
            header.addWidget(self.section_title)
            header.addStretch()
            header.addWidget(self.section_button)
            box.addLayout(header)
            self.look_row = QWidget()
            looks = QHBoxLayout(self.look_row)
            looks.setContentsMargins(0, 0, 0, 0)
            looks.setSpacing(10)
            looks.addWidget(label('皮肤'))
            self.look_group = QButtonGroup(self)
            self.look_buttons = {}
            for key, name in APPEARANCES.items():
                choice = QPushButton(name)
                choice.setObjectName('filter')
                choice.setAccessibleName('切换弗糯糯皮肤到'+name)
                choice.setIconSize(QSize(24, 26))
                choice.setCheckable(True)
                choice.clicked.connect(lambda checked=False, k=key: self.pet.idle.select_appearance(k))
                self.look_group.addButton(choice)
                self.look_buttons[key] = choice
                looks.addWidget(choice)
            looks.addStretch()
            self.look_buttons[ORIGINAL].setIcon(QIcon(self.pet.idle.original))
            box.addWidget(self.look_row)
            self.accessory_row = QWidget()
            accs = QHBoxLayout(self.accessory_row)
            accs.setContentsMargins(0, 0, 0, 0)
            accs.setSpacing(10)
            accs.addWidget(label('配饰'))
            from accessories import CATALOG as ACCESSORY_CATALOG
            self.accessory_buttons = {}
            for acc_key, info in ACCESSORY_CATALOG.items():
                btn = QPushButton(info['name'])
                btn.setObjectName('filter')
                btn.setAccessibleName('配饰：' + info['name'])
                btn.setIconSize(QSize(22, 22))
                btn.setCheckable(True)
                btn.clicked.connect(lambda checked=False, k=acc_key: self.pet.idle.accessories.set_equipped(k, checked, animate=True))
                self.accessory_buttons[acc_key] = btn
                accs.addWidget(btn)
            accs.addStretch()
            self._acc_icons_look = None
            box.addWidget(self.accessory_row)
            self.portraits = {}
            self.character_note = label('', 'alert')
            self.character_note.setVisible(False)
            box.addWidget(self.character_note)
            self.outfit_section = 0
            box.addWidget(self.sections, 1)
        else:
            box.addWidget(label('未配置动作资源。', 'muted'))

    def _pang_status_label(self):
        from actions import LABELS
        active = self.pet.idle.actions.active
        return LABELS.get(active, active) if active else '自然待机'

    def switch_section(self):
        self.outfit_section = 1-self.outfit_section
        self.sync_character()

    def sync_character(self):
        idle = self.pet.idle
        # Settings may be opened at launch, during the first outfit read.
        # Keep portrait and thumbnail initialization out of that interval.
        busy = bool(idle.job)
        if not busy and PANG not in self.portraits:
            pic = idle.pang
            choice = self.look_buttons[PANG]
            if pic.isNull():
                choice.setToolTip('图片不可用')
            else:
                choice.setIcon(QIcon(pic))
                self.portraits[PANG] = True
        self.look_buttons[idle.appearance].setChecked(True)
        self.look_row.setVisible(True)
        for key, choice in self.look_buttons.items():
            choice.setEnabled(not busy and (key == ORIGINAL or key in self.portraits))
        if not busy and getattr(self, '_acc_icons_look', None) != idle.appearance:
            for acc_key, btn in self.accessory_buttons.items():
                icon_pix = idle.accessories.icon_pixmap(acc_key, idle.appearance)
                if icon_pix is not None and not icon_pix.isNull():
                    btn.setIcon(QIcon(icon_pix))
            self._acc_icons_look = idle.appearance
        for acc_key, btn in self.accessory_buttons.items():
            btn.setChecked(idle.accessories.has(acc_key))
            btn.setEnabled(not busy)
        self.run_row.setVisible(True)
        self.section_button.setVisible(idle.uses_outfit)
        n = self.outfit_section if idle.uses_outfit else 0
        self.section_title.setText(('动作库', '皮肤管理')[n])
        self.section_button.setText(('皮肤管理', '返回动作库')[n])
        self.sections.setCurrentIndex(n)
        self.character_note.setText(idle.message)
        self.character_note.setVisible(bool(idle.message))

    def update_page(self, box):
        if self.pet.updates:
            from update_panel import UpdatePanel
            self.updater = UpdatePanel(self.pet.updates)
            box.addWidget(self.updater)
        else:
            box.addWidget(label('更新服务未运行。', 'muted'))

    def diagnostics(self, box):
        from performance import MODES
        self.status = label('')
        self.status.setTextFormat(Qt.PlainText)
        box.addWidget(row('当前状态', '隐藏后暂停桌宠播放和鼠标检测', self.status))
        if self.pet.idle:
            self.modes = QButtonGroup(self)
            self.choices = {}
            choices = QHBoxLayout()
            choices.addWidget(label('播放模式'))
            choices.addStretch()
            for key, title in MODES.items():
                control = button(title, lambda mode=key: self.pet.performance.choose(mode))
                control.setObjectName('mode')
                control.setCheckable(True)
                self.modes.addButton(control)
                self.choices[key] = control
                choices.addWidget(control)
            box.addLayout(choices)
            self.hint = label('', 'muted')
            self.hint.setWordWrap(True)
            box.addWidget(self.hint)
            self.pet.performance.changed.connect(self.sync)
            self.monitor = Switch('性能监测')
            self.monitor.toggled.connect(self.monitoring)
            self.sampler = QTimer(self)
            self.sampler.timeout.connect(self.sample)
            box.addWidget(row('性能监测', '每两秒采样一次，离开本页自动关闭', self.monitor))
            self.stats = label('', 'muted')
            self.stats.setMinimumHeight(46)
            box.addWidget(self.stats)
            self.export = button('导出诊断报告', self.export_report)
            self.pages.currentChanged.connect(lambda _: self.monitor.setChecked(False))
            self.monitoring(False)
        self.logs = button('打开日志目录', self.open_logs)
        self.logs.setEnabled(self.pet.log_dir is not None)
        actions = QHBoxLayout()
        actions.addWidget(self.logs)
        if self.pet.idle:
            actions.addWidget(self.export)
        box.addLayout(actions)
        box.addWidget(label('诊断报告只含版本、运行状态与性能数据。日志和报告均保存在本机。', 'muted'))

    def monitoring(self, enabled):
        from performance import mark
        self.export.setEnabled(False)
        self.sampler.stop()
        self.stats.setText('正在采样…' if enabled else '开启后可查看 CPU、内存、待机帧率、帧缓存和运行时间。')
        if enabled:
            self.previous = mark(self.pet)
            self.sampler.start(2000)

    def sample(self):
        from performance import mark, metrics
        data = metrics(self.pet, self.previous)
        self.previous = mark(self.pet)
        self.report = dict(version=QApplication.applicationVersion(), **data)
        rss = '不可用' if data['rss_mib'] is None else f"{data['rss_mib']:.1f} MiB"
        h, rest = divmod(data['uptime_s'], 3600)
        self.stats.setText(f"CPU  {data['cpu_pct']:.2f}%     内存  {rss}     绘制  {data['painted_fps']:.1f} fps\n"
                           f"帧缓存  {data['cache_mib']} MiB     已运行  {h:02}:{rest//60:02}:{rest%60:02}")
        self.export.setEnabled(True)

    def export_report(self):
        import json
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from PySide6.QtCore import QSaveFile, QIODevice
        payload = json.dumps(self.report, indent=2).encode()
        path, _ = QFileDialog.getSaveFileName(self, '保存诊断报告', 'FuNuonuo.json', 'JSON (*.json)')
        if path:
            out = QSaveFile(path)
            if not (out.open(QIODevice.WriteOnly) and out.write(payload) == len(payload) and out.commit()):
                QMessageBox.warning(self, '保存失败', '请检查目录权限与可用空间。')

    def hideEvent(self, event):
        if hasattr(self, 'monitor'):
            self.monitor.setChecked(False)
        super().hideEvent(event)

    def open_logs(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pet.log_dir)))

    def about(self, box):
        box.addWidget(label('弗糯糯桌宠  /  FuNuonuo', 'brand'))
        box.addWidget(label('v' + QApplication.applicationVersion() + '    ·    EclipsePeng'))
        box.addWidget(label('《鸣潮》弗洛洛非官方同人桌宠', 'muted'))
        box.addSpacing(12)
        for title, path in [('项目主页', ''), ('已发布版本', '/releases'), ('反馈问题', '/issues')]:
            box.addWidget(button(title, lambda url=REPO+path: QDesktopServices.openUrl(QUrl(url))))

    def sync(self):
        p = self.pet
        if hasattr(self, 'library'):
            self.sync_character()
            self.library.refresh()
        self.visible_button.setChecked(p.isVisible())
        self.visible_button.setEnabled(p.can_hide() or not p.isVisible())
        perf = p.performance
        if p.idle:
            self.choices[perf.mode].setChecked(True)
            power = {'ac': '接电', 'battery': '电池供电', 'unknown': '电源未知，按原帧率播放'}[perf.source]
            hint = {'auto': f'当前{power}。使用电池时待机最高 12 fps，互动时恢复原帧率。',
                    'eco': '待机动画最高 12 fps，循环时长不变。点击与拖动反馈独立播放。',
                    'quality': '按素材原帧率播放。内置红衣待机为 24 fps，每轮 5 秒。'}[perf.mode]
            self.hint.setText(hint if perf.saved else '保存失败，当前模式仅本次有效。')
        self.status.setText('已暂停' if not p.isVisible() else
                            '贴边嵌入' if p.dock.docked else
                            '自主散步' if p.idle and p.idle.actions.run.wandering else
                            '拖动 · 侧身跟跑' if p.idle and p.idle.actions.run.gait else
                            f"胖糯糯 · {self._pang_status_label()} · {perf.idle_rate(p.idle.active_fps())} fps" if p.idle and p.idle.plush_running() else
                            f"{p.idle.actions.active or p.idle.meta['action']} · 待机 {perf.idle_rate(p.idle.meta['fps'])} fps" if p.idle and p.idle.frames and p.idle.enabled else '静态显示')
        self.scale.sync(p.settings.scale)
        self.opacity.sync(p.settings.opacity)
        self.lock.setChecked(p.settings.locked)
        self.edge_dock.setChecked(p.settings.edge_dock)
        if hasattr(self, 'dock_left_button'):
            self.dock_left_button.setEnabled(p.settings.edge_dock)
            self.dock_right_button.setEnabled(p.settings.edge_dock)
            self.dock_left_button.setChecked(p.dock.side == 'left')
            self.dock_right_button.setChecked(p.dock.side == 'right')
        self.through.setChecked(p.settings.through)
        self.through.setEnabled(p.can_hide() or p.settings.through)
        self.next_button.setEnabled(len(QApplication.screens()) > 1)
        self.pin.setChecked(p.settings.top)
        self.remember.setChecked(p.settings.remember)
        self.auto_walk.setChecked(p.settings.auto_walk)
        self.walk_options.setEnabled(p.settings.auto_walk)
        if p.settings.walk_freq in self.walk_freq_buttons:
            self.walk_freq_buttons[p.settings.walk_freq].setChecked(True)
        if p.settings.walk_dist in self.walk_dist_buttons:
            self.walk_dist_buttons[p.settings.walk_dist].setChecked(True)
        self.run_styles.button(int(p.settings.whirlwind)).setChecked(True)
        for warning in (self.warning, self.window_warning):
            warning.setText('设置保存失败，本次修改仅在退出前有效。' if p.settings.notice.isVisible() else '')

    def refresh_login(self):
        status = self.pet.login.status() if self.pet.login else 3
        self.startup.setChecked(status in (1, 2, 4, 5))
        self.startup.setEnabled(status != 3)
        self.login_hint.setText({0: '登录时不会自动启动。', 1: '已在系统中注册。',
                                 4: '已添加用户登录项。移动应用前请先关闭，移好后重新开启。',
                                 5: '登录项指向其他版本或位置。如需改用本版，请关闭后重新开启。',
                                 6: '此版使用用户登录项。开启后，下次登录时从当前位置打开。',
                                 2: '等待批准，请在系统设置 → 通用 → 登录项与扩展中允许。'
                                 }.get(status, '登录项不可用，请检查应用位置和现有配置。'))

    def change_login(self, enabled):
        ok = self.pet.login.set_enabled(enabled)
        self.refresh_login()
        if not ok:
            self.login_hint.setText('更改失败，请检查系统设置中的登录项和应用位置。')
        else:
            QTimer.singleShot(600, self.refresh_login)

    def changeEvent(self, event):
        from PySide6.QtCore import QEvent
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, 'startup'):
            self.refresh_login()

    def open_page(self, index):
        if index==2 and hasattr(self,'sections') and self.outfit_section and self.pet.idle.uses_outfit:
            self.switch_section()
        self.pages.setCurrentIndex(index)
        self.sync()
        self.refresh_login()
        self.showNormal()
        self.raise_()
        self.activateWindow()
