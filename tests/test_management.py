from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
from unittest.mock import Mock, patch
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtGui import QPixmap
from funuonuo import Pet
from preferences import load_settings
from runtime import Instance, begin_log
import sys
import logging


class Management(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/'window.json'
        self.path.write_text('{"scale":125,"top":false,"x":32,"y":45}')
        image = QPixmap(100,120)
        image.fill()
        pic = self.folder/'pet.png'
        image.save(str(pic))
        self.pet = Pet(pic, settings_path=self.path)
        self.pet.show()
        self.addCleanup(self.pet.hide)
        self.pet.open_panel()
        self.ui = self.pet.panel
        self.addCleanup(self.ui.close)

    def test_old_profile_and_position_opt_out(self):
        self.assertEqual(load_settings(self.path), (125, False, QPoint(32,45), True))
        self.ui.remember.click()
        self.assertEqual(load_settings(self.path), (125, False, None, False))
        self.assertEqual(json.loads(self.path.read_text())['x'], 0)
        self.ui.defaults()
        self.assertEqual(load_settings(self.path), (100, True, self.pet.pos(), True))

    def test_menu_sync(self):
        self.ui.scale.slider.setValue(200)
        self.assertTrue(self.pet.settings.actions[200].isChecked())
        self.pet.settings.actions[50].trigger()
        self.assertEqual(self.ui.scale.field.text(), '50%')
        self.pet.settings.pin.trigger()
        self.assertTrue(self.ui.pin.isChecked())
        self.ui.pin.click()
        self.assertFalse(self.pet.settings.pin.isChecked())
        self.ui.close()
        self.pet.open_panel(3)
        self.assertEqual(self.ui.pages.currentIndex(), 3)

    def test_visibility_guard(self):
        self.pet.toggle_visible()
        self.assertTrue(self.pet.isVisible())
        with patch.object(self.pet, 'can_hide', return_value=True):
            self.pet.toggle_visible()
            self.ui.pin.click()
            self.assertFalse(self.pet.isVisible())
            self.pet.find_pet()
            self.assertTrue(self.pet.isVisible())

    def test_invalid_config(self):
        for data in ('{','null','{"scale":125,"x":0,"y":0,"top":true,"remember":1}'):
            self.path.write_text(data)
            self.assertEqual(load_settings(self.path), (100, True, None, True))

    def test_login_status(self):
        login = self.pet.login = Mock()
        login.status.return_value = 0
        self.ui.refresh_login()
        login.set_enabled.assert_not_called()
        login.status.return_value = 2
        self.ui.startup.click()
        login.set_enabled.assert_called_once_with(True)
        self.assertIn('批准', self.ui.login_hint.text())
        login.status.return_value = 0
        self.ui.startup.click()
        login.set_enabled.assert_called_with(False)
        self.assertFalse(self.ui.startup.isChecked())

    def test_reopen(self):
        owner = Instance(self.folder)
        self.addCleanup(owner.lock.unlock)
        self.assertTrue(owner.acquire(self.pet.reveal))
        self.pet.hide()
        self.assertFalse(Instance(self.folder).acquire(lambda: None))
        QTest.qWait(950)
        self.assertTrue(self.pet.isVisible())

    def test_logs(self):
        logger = logging.getLogger('pet')
        old = sys.excepthook
        self.addCleanup(setattr, sys, 'excepthook', old)
        self.assertTrue(begin_log(self.folder, 'test'))
        handler = logger.handlers[-1]
        self.addCleanup(handler.close)
        self.addCleanup(logger.removeHandler, handler)
        handler.maxBytes = 180
        for _ in range(12):
            sys.excepthook(ValueError, ValueError('private content'), None)
        files = list(self.folder.glob('pet.log*'))
        self.assertEqual(len(files),4)
        self.assertFalse(any('private content' in f.read_text() for f in files))

    def test_local_login_preference(self):
        from runtime import LoginPreference
        import plistlib
        system = Mock()
        system.status.return_value = 3
        pref = LoginPreference(system, self.folder, self.folder/'弗糯糯.app')
        self.assertEqual(pref.status(), 6)
        self.assertFalse(pref.path.exists())
        self.assertTrue(pref.set_enabled(True))
        data = plistlib.loads(pref.path.read_bytes())
        self.assertEqual(data['ProgramArguments'], ['/usr/bin/open', str(pref.bundle)])
        self.assertTrue(data['RunAtLoad'])
        pref.bundle = self.folder/'new.app'
        self.assertEqual(pref.status(), 5)
        self.assertTrue(pref.set_enabled(False))
        self.assertFalse(pref.path.exists())
        pref.path.write_bytes(b'foreign data')
        self.assertFalse(pref.set_enabled(True))
        self.assertEqual(pref.path.read_bytes(), b'foreign data')

    def test_numeric_input_and_slider(self):
        from PySide6.QtCore import Qt
        self.ui.tabs.button(1).click()
        w = self.ui.scale
        w.field.setFocus()
        w.field.selectAll()
        QTest.keyClicks(w.field, '137')
        QTest.keyClick(w.field, Qt.Key_Return)
        self.assertEqual((self.pet.settings.scale, w.slider.value()), (137,137))
        self.assertFalse(any(a.isChecked() for a in self.pet.settings.actions.values()))
        w.slider.setSliderDown(True)
        for v in range(50,201):
            w.slider.setValue(v)
            self.assertEqual(self.pet.size(), self.pet.settings.base*(v/100))
            self.assertEqual(w.field.value(),v)
        self.assertEqual(load_settings(self.path)[0],137)
        w.slider.setSliderDown(False)
        self.assertEqual(load_settings(self.path)[0],200)

    def test_migration_and_restore(self):
        v2 = self.folder/'window-v2.json'
        old = self.path.read_bytes()
        pet = Pet(self.folder/'pet.png',settings_path=v2)
        self.assertEqual(pet.settings.scale,125)
        pet.settings.resize_to(93)
        pet.settings.set_locked(True)
        pet.settings.set_opacity(62)
        other = Pet(self.folder/'pet.png',settings_path=v2)
        self.assertEqual(other.settings.scale,93)
        self.assertEqual(other.settings.opacity,62)
        self.assertTrue(other.settings.locked)
        self.assertEqual(self.path.read_bytes(),old)

    def test_through_guard_and_recovery(self):
        p = self.pet
        p.settings.set_through(True)
        self.assertFalse(p.settings.through)
        with patch.object(p,'can_hide',return_value=True):
            self.ui.sync()
            self.ui.through.click()
            self.assertTrue(p.pointer.passthrough)
            self.assertFalse(p.pointer.timer.isActive())
            p.find_pet()
            self.assertFalse(p.settings.through)
            self.assertFalse(self.ui.through.isChecked())

    def test_unlock_only_on_visible_pixels_after_stationary_cursor(self):
        p = self.pet
        from PySide6.QtGui import QPainter
        from PySide6.QtCore import Qt
        p.picture.fill(Qt.transparent)
        with QPainter(p.picture) as painter:
            painter.fillRect(20,20,60,80,Qt.white)
        center = p.rect().center()
        with patch.object(p,'can_hide',return_value=True), patch('interaction.QCursor.pos' ,return_value=p.mapToGlobal(center)):
            p.pointer.refresh()
            p.settings.set_through(True)
            self.assertFalse(p.pointer.unlock_at(QPoint(0,0)))
            self.assertTrue(p.pointer.passthrough)
            self.assertTrue(p.pointer.unlock_at(center))
            self.assertFalse(p.pointer.passthrough or p.settings.through)
            self.assertFalse(self.ui.through.isChecked() or p.settings.pass_action.isChecked())
            self.assertTrue(p.pointer.timer.isActive())

    def test_locked_drag(self):
        from PySide6.QtCore import Qt
        p = self.pet
        self.ui.lock.click()
        before = p.pos()
        center = p.rect().center()
        QTest.mousePress(p, Qt.LeftButton, pos=center)
        QTest.mouseMove(p, center+QPoint(30,20))
        QTest.mouseRelease(p,Qt.LeftButton,pos=center+QPoint(30,20))
        self.assertEqual(p.pos(),before)
        QTest.mouseClick(p,Qt.LeftButton,pos=center)
        self.assertEqual(p.feedback.state,'tap')

    def test_screen_cycle(self):
        from PySide6.QtCore import QRect
        from preferences import home
        a,b=QRect(0,0,900,700),QRect(-900,-20,900,700)
        with patch('preferences.available',return_value=[a,b]):
            self.pet.settings.next_screen()
            self.assertEqual(self.pet.pos(), home(self.pet.size(),b))
            self.pet.settings.next_screen()
            self.assertEqual(self.pet.pos(), home(self.pet.size(),a))
