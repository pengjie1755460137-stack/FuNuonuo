"""Management window shared by the pet and the menu bar."""
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QButtonGroup)
from window_controls import Switch, Percent

REPO = 'https://github.com/pengjie1755460137-stack/FuNuonuo'
STYLE = """
QWidget {font-size:14px;color:#29272b;background:transparent}
QWidget#panel {background:#fffcfa}
QFrame#side {background:#f5eeec;border-right:1px solid #e6ddda}
QFrame#row {background:white;border:1px solid #e9e1dd;border-radius:11px}
QLabel#heading {font-size:23px;font-weight:700}
QLabel#brand {font-size:17px;font-weight:600}
QLabel#muted {font-size:12px;color:#73696b}
QLabel#alert {font-size:12px;color:#a32a41}
QPushButton {padding:6px 12px;border-radius:7px;border:1px solid #dfd6d3;background:white}
QPushButton:hover {background:#f9e8e7}
QPushButton:pressed {background:#f3d7d5}
QPushButton#nav {text-align:left;background:transparent;padding:10px 14px;border:0}
QPushButton#nav:hover {background:#eee2df}
QPushButton#nav:checked {background:#a22c40;color:white;font-weight:600}
QPushButton:disabled,QCheckBox:disabled {color:#958a89}
QSpinBox, QSpinBox QLineEdit {background:#fff;color:#28232a;selection-background-color:#932b40;selection-color:#fff}
QSpinBox {border:1px solid #c7b5bc;border-radius:7px;font-size:15px;font-weight:600}
QSpinBox:focus {border:2px solid #ac3d52}
QSlider::groove:horizontal {height:5px;background:#e2dadd;border-radius:2px}
QSlider::sub-page:horizontal {background:#ad4054;border-radius:2px}
QSlider::handle:horizontal {background:white;border:2px solid #9d3147;width:14px;margin:-7px 0;border-radius:9px}
QSlider::handle:horizontal:focus {background:#f9e0e5}
QPushButton:focus {border:1px solid #a22c40}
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
        self.setObjectName('panel')
        self.setWindowTitle('弗糯糯设置')
        self.setStyleSheet(STYLE)
        self.resize(698, 526)
        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        side = QFrame()
        side.setObjectName('side')
        side.setFixedWidth(165)
        shell.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(14, 20, 14, 20)
        nav.setSpacing(6)
        logo = QLabel()
        pix = pet.picture.scaledToHeight(152, Qt.SmoothTransformation)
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
        for i, title in enumerate(('常规设置', '窗口设置', '装扮与动作', '更新与版本', '运行与日志', '关于项目')):
            tab = QPushButton(title)
            tab.setObjectName('nav')
            tab.setCheckable(True)
            self.tabs.addButton(tab, i)
            nav.addWidget(tab)
            page = QWidget()
            body = QVBoxLayout(page)
            body.setContentsMargins(26, 24, 26, 22)
            body.setSpacing(12)
            body.addWidget(label(title, 'heading'))
            body.addSpacing(2)
            getattr(self, ('general', 'window_page', 'wardrobe', 'update_page', 'diagnostics', 'about')[i])(body)
            body.addStretch()
            self.pages.addWidget(page)
        nav.addStretch()
        nav.addWidget(label('v' + QApplication.applicationVersion(), 'muted'), 0, Qt.AlignCenter)
        pet.settings.changed.connect(self.sync)
        pet.settings.notice.changed.connect(self.sync)
        self.sync()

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
        self.through = Switch('鼠标穿透')
        for control, title, hint, slot in (
                (self.pin, '始终置顶', '在普通窗口上方显示', s.set_top),
                (self.lock, '锁定位置', '禁止拖动，仍可点击角色', s.set_locked),
                (self.through, '鼠标穿透', '本次运行有效，可从菜单栏关闭', s.set_through)):
            control.clicked.connect(slot)
            box.addWidget(row(title, hint, control))
        actions = QHBoxLayout()
        actions.addWidget(button('回到主屏', self.pet.find_pet))
        actions.addWidget(button('移到下一屏', s.next_screen))
        self.next_button = actions.itemAt(1).widget()
        actions.addStretch()
        actions.addWidget(button('恢复窗口默认设置', self.defaults))
        box.addLayout(actions)
        self.window_warning = label('', 'alert')
        box.addWidget(self.window_warning)

    def defaults(self):
        s = self.pet.settings
        s.set_through(False)
        s.set_locked(False)
        s.set_opacity(100)
        s.set_remember(True)
        s.resize_to(100)
        s.set_top(True)
        self.pet.find_pet()

    def wardrobe(self, box):
        if self.pet.idle:
            from wardrobe_panel import WardrobePanel
            self.resources = WardrobePanel(self.pet.idle, self.sync)
            box.addWidget(self.resources)
        else:
            box.addWidget(label('未配置动作资源。', 'muted'))

    def update_page(self, box):
        if self.pet.updates:
            from update_panel import UpdatePanel
            self.updater = UpdatePanel(self.pet.updates)
            box.addWidget(self.updater)
        else:
            box.addWidget(label('更新服务未运行。', 'muted'))

    def diagnostics(self, box):
        self.status = label('')
        box.addWidget(row('当前状态', '隐藏时暂停动画与鼠标检测', self.status))
        self.logs = button('打开日志目录', self.open_logs)
        self.logs.setEnabled(self.pet.log_dir is not None)
        box.addWidget(row('本地日志', '最多 4 份，每份 256 KiB', self.logs))
        box.addWidget(label('仅在本机记录启动、退出与异常，不自动上传。', 'muted'))
        box.addWidget(label('反馈问题时，请附上发生时间和当时的操作。', 'muted'))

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
        self.visible_button.setChecked(p.isVisible())
        self.visible_button.setEnabled(p.can_hide() or not p.isVisible())
        self.status.setText('已暂停' if not p.isVisible() else
                            f"{p.idle.meta['action']} · {p.idle.meta['fps']} fps" if p.idle and p.idle.frames and p.idle.enabled else '静态显示')
        self.scale.sync(p.settings.scale)
        self.opacity.sync(p.settings.opacity)
        self.lock.setChecked(p.settings.locked)
        self.through.setChecked(p.settings.through)
        self.through.setEnabled(p.can_hide() or p.settings.through)
        self.next_button.setEnabled(len(QApplication.screens()) > 1)
        self.pin.setChecked(p.settings.top)
        self.remember.setChecked(p.settings.remember)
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
        self.pages.setCurrentIndex(index)
        self.sync()
        self.refresh_login()
        self.showNormal()
        self.raise_()
        self.activateWindow()
