from pathlib import Path
import zipfile

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QVBoxLayout, QLabel, QMenu,
                               QFileDialog, QMessageBox)
from window_controls import Switch
from wardrobe import BUILTIN, PIXELS, Invalid, parse, MAX_ZIP


class WardrobePanel(QFrame):
    def __init__(self, idle, sync):
        super().__init__()
        from settings_panel import button, label
        self.idle = idle
        self.lib = idle.library
        self.sync = sync
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        hero = QFrame()
        hero.setObjectName('row')
        top = QHBoxLayout(hero)
        top.setContentsMargins(16, 10, 16, 10)
        top.setSpacing(20)
        self.image = QLabel()
        self.image.setFixedSize(122, 138)
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setStyleSheet('background:#faf0ed;border-radius:9px')
        top.addWidget(self.image)
        info = QVBoxLayout()
        info.setSpacing(7)
        self.name = label('', 'brand')
        self.name.setWordWrap(True)
        self.detail = label('', 'muted')
        self.detail.setWordWrap(True)
        self.choose = button('切换资源  ▾', self.choose_pack)
        self.preview = button('预览一次', idle.preview)
        info.addStretch()
        info.addWidget(self.name)
        info.addWidget(self.detail)
        info.addSpacing(3)
        actions = QHBoxLayout()
        actions.addWidget(self.choose)
        actions.addWidget(self.preview)
        actions.addStretch()
        info.addLayout(actions)
        info.addStretch()
        top.addLayout(info, 1)
        box.addWidget(hero)
        action = QFrame()
        action.setObjectName('row')
        line = QHBoxLayout(action)
        line.setContentsMargins(16, 12, 16, 12)
        data = QVBoxLayout()
        self.title = label('')
        self.spec = label('', 'muted')
        data.addWidget(self.title)
        data.addWidget(self.spec)
        line.addLayout(data, 1)
        self.toggle = Switch('桌面待机动画')
        self.toggle.clicked.connect(idle.enable)
        line.addWidget(self.toggle)
        box.addWidget(action)
        from actions import LABELS
        quick = QHBoxLayout()
        quick.addWidget(label('桌面试看', 'muted'))
        self.clips = {}
        for key, text in LABELS.items():
            item = button(text, lambda k=key: idle.actions.play(k))
            self.clips[key] = item
            quick.addWidget(item)
        box.addLayout(quick)
        self.storage = label('', 'muted')
        self.storage.setWordWrap(True)
        box.addWidget(self.storage)
        tools = QHBoxLayout()
        self.controls = []
        for title, fn in [('导入 ZIP', self.import_zip), ('检查完整性', idle.check),
                          ('清理缓存', idle.clean), ('资源目录', self.open_folder)]:
            item = button(title, fn)
            self.controls.append(item)
            tools.addWidget(item)
        self.controls[0].setStyleSheet('QPushButton:enabled {background:#a22c40;color:white}')
        box.addLayout(tools)
        self.note = label('', 'muted')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(38)
        box.addWidget(self.note)
        idle.changed.connect(self.refresh)
        idle.preview_frame.connect(self.paint_sample)
        self.refresh()

    def paint_sample(self, pix):
        small = pix.scaled(222, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        small.setDevicePixelRatio(2)
        self.image.setPixmap(small)

    def refresh(self):
        a = self.idle
        m = a.meta
        if not a.previewing:
            self.paint_sample(a.still)
        self.name.setText(m['name'])
        source = '应用内置' if a.key == BUILTIN else '本地安装'
        self.detail.setText(f"{source}  ·  v{m['version']}  ·  {m['author']}")
        self.title.setText(f"{m['action']}   {m['title']}  ·  v{m['action_version']}")
        self.title.setWordWrap(True)
        n = len(m['sha256'])
        self.spec.setText(f"{n} 帧   /   {m['fps']} fps   /   {n/m['fps']:g} 秒循环" if n else '静态显示')
        self.preview.setText('停止预览' if a.previewing else '预览一次')
        for key, item in self.clips.items():
            item.setEnabled(a.actions.available() and not a.job)
            item.setStyleSheet('background:#f9e8e7;color:#922e45' if key==a.actions.active else '')
        self.toggle.setChecked(a.enabled and not a.failed)
        for w in [self.choose, self.preview, self.toggle, *self.controls]:
            w.setEnabled(not a.job)
        self.preview.setEnabled(not a.job and not a.failed)
        self.toggle.setEnabled(not a.job and not a.failed)
        if not self.lib.root:
            self.controls[0].setEnabled(False)
            self.controls[-1].setEnabled(False)
        try:
            inner, extra, temp = self.lib.storage()
            self.storage.setText(f'内置动画 {inner/1e6:.2f} MB     本地安装 {extra/1e6:.2f} MB     临时文件 {temp/1e6:.2f} MB\n'
                                 f'动画帧缓存 {len(a.frames)*PIXELS/2**20:.1f} / 128 MiB')
        except OSError:
            self.storage.setText('无法读取本地资源目录')
        busy = dict(load='正在加载动作…', check='正在逐帧检查…', install='正在校验并安装…')
        self.note.setText(busy[a.job[0]] if a.job else a.message or
                          ('桌面待机已关闭。预览不会改变桌面设置。' if not a.enabled else
                           '显示内置红衣后可在桌面试看。' if not a.actions.available() else
                           '轻点挥手，待机时偶尔歪头或打瞌睡。'))
        if hasattr(self.window(), 'status'):
            self.sync()

    def choose_pack(self):
        menu = QMenu(self)
        menu.setStyleSheet('QMenu {background:#fff;color:#29272b;border:1px solid #dfd6d3}'
                           'QMenu::item {padding:6px 18px;color:#29272b;background:#fff}'
                           'QMenu::item:selected {background:#a22c40;color:white}')
        try:
            for key in self.lib.choices():
                try:
                    m = self.lib.info(key)
                    title = f"{m['name']} · {m['title']} · v{m['version']}"
                except Exception:
                    title = '初始红衣（静态回退）' if key == BUILTIN else '异常资源 · '+key
                action = menu.addAction(title)
                action.setCheckable(True)
                action.setChecked(key == self.idle.key)
                action.setData(key)
            chosen = menu.exec(self.choose.mapToGlobal(self.choose.rect().bottomLeft()))
            if chosen:
                self.idle.select(chosen.data())
        except OSError:
            self.note.setText('请检查资源目录权限')
        finally:
            menu.deleteLater()

    def import_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择弗糯糯资源包', '', '资源包 (*.zip)')
        if not path:
            return
        try:
            file = Path(path)
            if file.stat().st_size > MAX_ZIP:
                raise Invalid('资源包超过 64 MiB')
            with zipfile.ZipFile(file) as z:
                info = z.getinfo('manifest.json')
                if info.file_size > 32768 or info.compress_type not in (0, 8):
                    raise Invalid('清单过大或压缩方式不支持')
                m = parse(z.read(info), self.lib.version)
                size = sum(i.file_size for i in z.infolist())
            desc = (f"{m['name']} · v{m['version']}\n{m['title']} · {len(m['sha256'])} 帧"
                    f" · {size/1e6:.2f} MB\n作者：{m['author']}\n\n安装后可在「切换资源」中选用。")
            if QMessageBox.question(self, '安装到本地资源库？', desc) == QMessageBox.Yes:
                self.idle.install(file)
        except Invalid as e:
            self.note.setText(str(e))
        except Exception:
            self.note.setText('无法读取资源包，请选择包含清单和动画帧的 ZIP。')

    def open_folder(self):
        try:
            self.lib.root.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.lib.root)))
        except OSError:
            self.note.setText('无法打开本地资源目录')

    def hideEvent(self, event):
        self.idle.stop_preview()
        super().hideEvent(event)
