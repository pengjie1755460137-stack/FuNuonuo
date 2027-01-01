"""The user confirms each install. The running bundle is never overwritten."""
from pathlib import Path
import time

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout,
    QListWidget, QMessageBox, QProgressBar, QTextBrowser, QVBoxLayout)
from window_controls import Switch
from settings_panel import label, button, row
from updates import SITE, current_variant, number
from snapshots import restore_settings

STYLE = """
QDialog {background:#fffcfa;color:#29272b}
QTextBrowser,QListWidget {background:white;color:#29272b;border:1px solid #e5d8d8;
 border-radius:9px;padding:6px;selection-color:white;selection-background-color:#a22c40}
QListWidget::item {padding:7px;color:#29272b}
QListWidget::item:selected {background:#a22c40;color:white;border-radius:5px}
QProgressBar {background:#eee2df;border:0;border-radius:3px}
QProgressBar::chunk {background:#a22c40;border-radius:3px}
QPushButton#primary:enabled {background:#a22c40;color:white;border:1px solid #a22c40}
QPushButton#primary:hover {background:#89243a}
"""


def actions(*items):
    layout = QHBoxLayout()
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


class UpdatePanel(QFrame):
    def __init__(self, center):
        super().__init__()
        self.c = center
        self.setStyleSheet(STYLE)
        self.selected = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(11)
        card = QFrame()
        card.setObjectName('row')
        header = QVBoxLayout(card)
        header.setContentsMargins(16,13,16,13)
        self.check = button('检查更新',center.check)
        self.check.setObjectName('primary')
        header.addLayout(actions(label('弗糯糯  '+center.tag,'brand'),None,self.check))
        self.state = label('')
        self.source = label('', 'muted')
        header.addWidget(self.state)
        header.addWidget(self.source)
        box.addWidget(card)
        self.history = button('公开版本',self.history_dialog)
        self.log = button('更新日志',self.changelog)
        self.prefs = button('更新偏好',self.preferences)
        box.addLayout(actions(self.history,self.log,self.prefs))
        self.current = label('')
        self.size = label('','muted')
        self.fetch = button('下载',self.fetch_click)
        self.fetch.setObjectName('primary')
        self.cancel = button('取消',self.cancel_click)
        box.addLayout(actions(self.current,None,self.size,self.cancel,self.fetch))
        self.bar = QProgressBar()
        self.bar.setRange(0,1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        box.addWidget(self.bar)
        self.note = label('','muted')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(35)
        box.addWidget(self.note)
        slot = QFrame()
        slot.setObjectName('row')
        backup = QVBoxLayout(slot)
        backup.setContentsMargins(16,12,16,12)
        self.record = label('','muted')
        self.copy = button('立即备份',self.backup)
        self.restore = button('恢复…',self.restore_click)
        backup.addLayout(actions(label('本地备份'),None,self.copy,self.restore))
        backup.addWidget(self.record)
        box.addWidget(slot)
        self.folder = button('打开更新目录',self.open_home)
        box.addLayout(actions(label('仅从项目 GitHub 仓库获取更新','muted'),None,self.folder))
        center.changed.connect(self.refresh)
        center.prepared.connect(self.show_ready)
        self.refresh()

    def dialog(self,title,w=490,h=380):
        d = QDialog(self)
        d.setWindowTitle(title)
        d.resize(w,h)
        d.setStyleSheet(STYLE)
        layout = QVBoxLayout(d)
        layout.setContentsMargins(18,18,18,18)
        layout.setSpacing(10)
        layout.addWidget(label(title,'brand'))
        return d,layout

    def preferences(self):
        c = self.c
        d,box = self.dialog('更新偏好',480,490)
        for key,title,hint in (
                ('startup','启动时检查','只获取公开发布信息'),
                ('notify','新版提醒','自动检查发现更新时提醒'),
                ('preview','包含预发布版','仅显示带兼容 Mac 附件的版本'),
                ('auto','自动下载新版','会使用网络流量，安装仍需手动确认'),
                ('backup','安装前备份','新备份通过校验后替换旧备份')):
            toggle = Switch(title)
            toggle.setChecked(c.options[key])
            toggle.clicked.connect(lambda value,k=key: c.set_options(**{k:value}))
            box.addWidget(row(title,hint,toggle))
        box.addWidget(label('定期检查','muted'))
        periods = []
        def interval(days):
            c.set_options(interval=days)
            for k,b in periods:
                b.setChecked(k == c.options['interval'])
        for days,name in [(0,'关闭'),(1,'每天'),(3,'3 天'),(7,'每周'),(30,'30 天')]:
            b = button(name,lambda v=days:interval(v))
            b.setCheckable(True)
            b.setChecked(c.options['interval']==days)
            b.setStyleSheet('QPushButton:checked {background:#a22c40;color:white}')
            periods.append((days,b))
        box.addLayout(actions(*(b for _,b in periods)))
        box.addLayout(actions(button('清除跳过与稍后提醒',lambda:c.set_options(skip='',later=0)),
                              None,button('完成',d.accept)))
        d.exec()
        d.deleteLater()

    def history_dialog(self):
        c = self.c
        compat = current_variant() == 'compat'
        title = '公开版本 · macOS 12–15 兼容版' if compat else '公开版本 · macOS Apple Silicon'
        d,box = self.dialog(title,550,490)
        items = c.visible()
        listing = QListWidget()
        detail = QTextBrowser()
        detail.setOpenLinks(False)
        for r in items:
            flags = ('  ·  当前' if r.tag==c.tag else '')+('  ·  预发布' if r.preview else '')
            listing.addItem(f'{r.tag}    {r.date}    {r.size/1e6:.2f} MB{flags}')
        def describe(i):
            if 0<=i<len(items):
                r = items[i]
                detail.setPlainText(r.title+'\n\n'+r.notes)
        listing.currentRowChanged.connect(describe)
        if items:
            listing.setCurrentRow(0)
        else:
            detail.setPlainText('当前为兼容通道（macOS 12–15），尚未加载公开版本，请先点击「检查更新」联网获取兼容版清单。'
                                if compat else '暂无匹配的公开版本，请点击「检查更新」获取最新清单。')
        box.addWidget(listing)
        box.addWidget(detail)
        box.addWidget(label('选择后返回更新页，确认下载才会获取安装包。','muted'))
        choose = button('选择此版本',d.accept)
        choose.setEnabled(bool(items))
        box.addLayout(actions(button('在 GitHub 查看',lambda:QDesktopServices.openUrl(QUrl(SITE+'/releases'))),
                              None,button('取消',d.reject),choose))
        if d.exec() and listing.currentRow()>=0:
            self.selected=items[listing.currentRow()]
            c.message=''
            self.refresh()
        d.deleteLater()

    def changelog(self):
        d,box = self.dialog('更新日志 · 离线可读',580,525)
        text = QTextBrowser()
        text.setOpenLinks(False)
        import re
        content = Path(__file__).with_name('CHANGELOG.md').read_text('utf8')
        text.setMarkdown(re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',content))
        box.addWidget(text)
        box.addWidget(button('关闭',d.accept))
        d.exec()
        d.deleteLater()

    def refresh(self):
        c = self.c
        rows = c.visible()
        kind = c.job[0] if c.job else ''
        downloading = kind=='下载'
        if downloading:
            self.selected = c.transfer_item
        elif self.selected not in rows or self.selected is None:
            self.selected = c.candidate()
        r = self.selected
        self.state.setText(c.summary())
        stamp = time.strftime('%m-%d %H:%M',time.localtime(c.checked)) if c.checked else '尚未联网检查'
        self.source.setText(c.source+'   ·   '+stamp)
        self.current.setText('已选 '+r.tag if r else '安装包')
        self.size.setText(f'{r.size/1e6:.2f} MB' if r else '可从公开版本选择')
        for w in (self.check,self.history,self.copy,self.prefs):
            w.setEnabled(not kind)
        record = c.backups.info()
        self.restore.setEnabled(bool(record) and not kind)
        self.record.setText(f"{record['tag']}  ·  {record['date']}  ·  {record['size']/1e6:.1f} MB"
                            if record else '保留最近 1 份应用和设置，暂时还没有备份')
        self.fetch.setEnabled(downloading or not kind)
        self.cancel.setVisible(downloading)
        self.bar.setVisible(downloading)
        msg = kind+'中…' if kind else c.message
        self.fetch.setText('选择版本')
        if r:
            file = c.downloads/r.filename
            part = file.with_suffix('.zip.part')
            self.cancel.setVisible(downloading or (not kind and part.exists()))
            self.fetch.setText('暂停' if downloading else '准备安装' if file.is_file()
                               else '继续下载' if part.exists() else '下载')
        if downloading and c.progress:
            size,total,speed = c.progress
            self.bar.setValue(int(size*1000/total))
            msg = f'{size/1e6:.1f} / {total/1e6:.1f} MB   ·   {speed/1e6:.2f} MB/s   ·   约 {(total-size)/max(speed,1):.0f} 秒'
        elif downloading:
            self.bar.setValue(0)
        idle_note = '自动检查已开启，安装前需确认。' if c.options['startup'] or c.options['interval'] else '手动检查更新，安装前需确认。不会自动降级。'
        self.note.setText(msg or idle_note)

    def fetch_click(self):
        c,r = self.c,self.selected
        if c.job:
            c.pause()
            return
        if not r:
            self.history_dialog()
            return
        dest = c.downloads/r.filename
        older = number(r.tag)<number(c.tag)
        warning = ('这是旧版，部分功能和资源可能无法使用。\n' if older else '')
        if dest.is_file():
            info = ('将备份当前应用与设置，覆盖上一份用户备份。' if c.options['backup']
                    else '已关闭安装前备份。')
            if QMessageBox.question(self,'准备安装 '+r.tag+'？',warning+info+
                    '\n校验通过后会打开独立目录，由你确认替换。') == QMessageBox.Yes:
                c.stage(r)
            return
        msg = QMessageBox(self)
        msg.setTextFormat(Qt.PlainText)
        msg.setWindowTitle('下载确认')
        arch_label = 'Mac ARM64 · 兼容版 (macOS 12–15)' if r.filename.endswith('-compat-arm64.zip') else 'Mac ARM64 · 正式版 (macOS 26+)'
        msg.setText(f'{r.tag}  ·  {r.size/1e6:.2f} MB  ·  {arch_label}\n'+warning+r.notes[:260])
        msg.setDetailedText(r.notes+'\nSHA-256  '+r.digest)
        yes = msg.addButton('确认下载', QMessageBox.AcceptRole)
        skip = later = None
        if r==c.candidate():
            skip = msg.addButton('跳过此版',QMessageBox.ActionRole)
            later = msg.addButton('明天提醒',QMessageBox.ActionRole)
        msg.addButton('取消',QMessageBox.RejectRole)
        msg.exec()
        clicked = msg.clickedButton()
        if clicked is yes:
            c.download(r)
        elif skip and clicked is skip:
            c.set_options(skip=r.tag)
        elif later and clicked is later:
            c.message = '已安排 24 小时后提醒，应用运行时生效'
            c.set_options(later=int(time.time())+86400)

    def cancel_click(self):
        c = self.c
        if QMessageBox.question(self,'取消下载？','将清除本次未完成的下载进度。') != QMessageBox.Yes:
            return
        if c.job:
            c.pause(True)
        elif self.selected:
            try:
                (c.downloads/self.selected.filename).with_suffix('.zip.part').unlink(missing_ok=True)
                c.message='已清除下载进度'
            except OSError:
                c.message='无法清除下载进度'
            self.refresh()

    def open_home(self):
        try:
            self.c.home.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.c.home)))
        except OSError:
            self.note.setText('无法打开更新目录')

    def backup(self):
        c = self.c
        if c.backups.info() and QMessageBox.question(self,'更新本地备份？',
                '只保留最近 1 份。校验完成后会替换上一份用户备份。') != QMessageBox.Yes:
            return
        c.backup()

    def restore_click(self):
        c = self.c
        if QMessageBox.question(self,'准备恢复？','将核验备份并解压到新目录。之后可以选择是否恢复设置。') == QMessageBox.Yes:
            c.submit('恢复', c.backups.restore)

    def show_ready(self, ready):
        app,values = ready
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(app.parent)))
        msg = ('已打开访达。请先退出当前桌宠，再将解压的「弗糯糯」移到固定位置，确认后打开。'
               '\n应用为本地签名，未经 Apple 公证。已安装的皮肤资源保留在原位置。')
        if values is None:
            QMessageBox.information(self,'已校验，等待手动安装',msg)
        elif QMessageBox.question(self,'恢复备份设置并退出？',msg+
                '\n\n选“是”将用备份中的设置覆盖对应配置并退出。选“否”仅取出应用。')==QMessageBox.Yes:
            try:
                restore_settings(self.c.profile, values)
            except Exception:
                QMessageBox.warning(self,'恢复失败','未能写入设置，请检查配置目录。')
                return
            self.c.pet.settings.path = None
            self.c.pet.close()
