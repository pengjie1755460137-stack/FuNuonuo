import unittest
import time
from tempfile import TemporaryDirectory
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QEvent
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from funuonuo import Pet, fit_position


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.asset = Path(cls.tmp.name) / "test.png"
        pix = QPixmap(120, 160)
        pix.fill(Qt.transparent)
        image = pix.toImage()
        for x in range(40, 80):
            for y in range(60, 100):
                image.setPixelColor(x, y, Qt.red)
        assert image.save(str(cls.asset))

    def setUp(self):
        self.pet = Pet(self.asset)
        self.pet.show()
        self.app.processEvents()
        self.addCleanup(self.pet.hide)
        self.addCleanup(self.pet.menu.hide)

    def test_alpha(self):
        self.assertTrue(self.pet.windowFlags() & Qt.FramelessWindowHint)
        self.assertTrue(self.pet.windowFlags() & Qt.WindowStaysOnTopHint)
        image = self.pet.grab().toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(image.rect().center()).alpha(), 255)

    def test_drag_and_release(self):
        pet = self.pet
        origin = pet.pos()
        grab = pet.rect().center()
        delta = QPoint(-40, -30)
        QTest.mousePress(pet, Qt.LeftButton, pos=grab)
        self.assertEqual(pet.pos(), origin)
        event = QMouseEvent(QEvent.MouseMove, grab + delta, origin + grab + delta,
                            Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(pet, event)
        self.assertEqual(pet.pos(), origin + delta)
        QTest.mouseRelease(pet, Qt.LeftButton, pos=grab)
        self.assertIsNone(pet.offset)

    def test_menu(self):
        pet = self.pet
        home = pet.pos()
        pet.move(home - QPoint(70, 20))
        QTest.mouseClick(pet, Qt.RightButton)
        self.assertTrue(pet.menu.isVisible())
        pet.menu.hide()
        pet.reset_action.trigger()
        self.app.processEvents()
        self.assertEqual(pet.pos(), home)
        pet.quit_action.trigger()
        self.assertFalse(pet.isVisible())

    def test_secondary_display(self):
        area = QRect(-1600, -100, 1600, 900)
        size = QSize(180, 200)
        self.assertEqual(fit_position(QPoint(10, 950), size, area), QPoint(-180, 600))
        self.assertEqual(fit_position(QPoint(-2000, -300), size, area), area.topLeft())

    def test_missing(self):
        with self.assertRaises(ValueError):
            Pet(self.asset.with_suffix(".missing"))

    def test_missing_idle_keeps_portrait(self):
        pet = Pet(self.asset, Path(self.tmp.name))
        original = pet.picture.cacheKey()
        pet.show()
        self.app.processEvents()
        self.assertFalse(pet.idle.timer.isActive())
        self.assertEqual(pet.picture.cacheKey(), original)
        pet.hide()

    def test_a01_cache(self):
        from idle import CACHE
        from funuonuo import PORTRAIT
        if not PORTRAIT.exists() or not CACHE.exists():
            self.skipTest('requires private A01 cache')
        pet = Pet(idle_folder=CACHE)
        self.addCleanup(pet.hide)
        self.assertFalse(pet.idle.frames)
        pet.show()
        for _ in range(300):
            if pet.idle.frames:
                break
            self.app.processEvents()
            time.sleep(.01)
        self.assertEqual(len(pet.idle.frames), 120)
        self.app.processEvents()
        QTest.qWait(220)
        self.assertTrue(pet.idle.timer.isActive())
        feet = pet.idle.frames[0].toImage().copy(0, 324, 368, 76)
        for frame in pet.idle.frames:
            image = frame.toImage()
            self.assertEqual(image.copy(0, 324, 368, 76), feet)
            self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        pet.hide()
        self.assertFalse(pet.idle.timer.isActive())

    def test_corrupt_idle_is_not_partially_played(self):
        import json
        from idle import SOURCE, load_frames
        folder = Path(self.tmp.name)
        (folder/'manifest.json').write_text(json.dumps(
            dict(source=SOURCE, sha256=['0'*64]*120)))
        (folder/'000.webp').write_bytes(b'bad')
        self.assertEqual(load_frames(folder), [])

    def test_transparent_and_jitter(self):
        p = self.pet
        home = p.pos()
        QTest.mouseClick(p, Qt.LeftButton, pos=QPoint(3, 3))
        self.assertEqual(p.feedback.state,'idle')
        center = p.rect().center()
        QTest.mousePress(p, Qt.LeftButton, pos=center)
        QTest.mouseMove(p, center + QPoint(1,1))
        QTest.mouseRelease(p, Qt.LeftButton, pos=center + QPoint(1,1))
        self.assertEqual(p.pos(),home)
        self.assertEqual(p.feedback.state,'tap')
        QTest.qWait(900)
        self.assertEqual(p.feedback.state,'idle')

    def test_drag_does_not_click(self):
        p = self.pet
        center = p.rect().center()
        for i in range(2):
            QTest.mousePress(p, Qt.LeftButton, pos=center)
            QTest.mouseMove(p,center-QPoint(28,28))
            self.assertEqual(p.feedback.state,'lift')
            QTest.qWait(230)
            self.assertEqual(p.feedback.state,'held')
            QTest.mouseRelease(p, Qt.LeftButton, pos=center)
            self.assertEqual(p.feedback.state,'land')
        QTest.qWait(400)
        self.assertEqual(p.feedback.state,'idle')
        self.assertEqual(p.feedback.height,0)

    def test_click_spring_and_alpha_follow_painted_pose(self):
        from interaction import SOLE, TAP_MS
        from PySide6.QtCore import QPointF

        class Clock:
            def start(self):
                self.ms = 0

            def elapsed(self):
                return self.ms

        p = self.pet
        f = p.feedback
        f.clock = Clock()
        origin = p.geometry()
        top = QPointF(p.width()/2, p.height()*.385)
        side = QPointF(p.width()*.33, p.height()/2)
        sole = QPointF(p.width()/2, p.height()*SOLE)
        self.assertTrue(p.pointer.hit(top))
        self.assertFalse(p.pointer.hit(side))
        QTest.mouseClick(p, Qt.LeftButton, pos=p.rect().center())
        f.clock.ms = 90
        p.grab()
        self.assertAlmostEqual(f.to_source.map(sole).y(), sole.y())
        self.assertTrue(.95 < 1/f.to_source.m22() < .965)
        self.assertFalse(p.pointer.hit(top))
        self.assertTrue(p.pointer.hit(side))
        f.clock.ms = 310
        self.assertFalse(p.pointer.hit(top))  # No repaint yet.
        p.grab()
        self.assertTrue(1.01 < 1/f.to_source.m22() < 1.025)
        self.assertTrue(p.pointer.hit(top))
        self.assertFalse(p.pointer.hit(side))
        for ms in [10, 90, 165, 290, 750]*12:
            f.clock.ms = ms
            p.grab()
            before = f.to_source
            self.assertLess(abs(1 - 1/before.m22()), .07)
            QTest.mouseClick(p, Qt.LeftButton, pos=p.rect().center())
            p.grab()
            self.assertAlmostEqual(f.to_source.m22(), before.m22())
        f.clock.ms = TAP_MS
        f.tick()
        self.assertEqual(f.state, 'idle')
        self.assertFalse(f.timer.isActive())
        self.assertTrue(f.to_source.isIdentity())
        self.assertEqual(p.geometry(), origin)

    def test_resize_round_trip(self):
        from preferences import SCALES
        p = self.pet
        p.move(self.app.primaryScreen().availableGeometry().center()-p.rect().center())
        original = p.pos()
        for scale in (*SCALES, 100):
            p.settings.actions[scale].trigger()
            self.assertEqual(p.size(), p.settings.base*(scale/100))
        self.assertEqual(p.pos(), original)

    def test_prefs(self):
        from preferences import read_settings
        path = Path(self.tmp.name)/'prefs.json'
        path.write_text('{')
        self.assertEqual(read_settings(path), (100, True, None))
        path.write_text('{"scale":999,"x":true,"y":0,"top":"yes"}')
        self.assertEqual(read_settings(path), (100, True, None))
        p = self.pet
        p.settings.path = path
        p.settings.actions[125].trigger()
        p.settings.pin.trigger()
        self.assertEqual(read_settings(path), (125, False, p.pos()))

    def test_disconnect(self):
        from preferences import restore, home
        a, b = QRect(0,30,1400,850), QRect(-1400,0,1400,850)
        size = QSize(184,200)
        pos = QPoint(-1200,250)
        self.assertEqual(restore(pos,size,[a,b]),pos)
        self.assertEqual(restore(pos,size,[a]),home(size,a))
        self.assertEqual(restore(QPoint(1200,10),size,[a]),QPoint(1200,30))

    def test_wake_rechecks_bounds(self):
        p = self.pet
        p.move(-3000,-3000)
        p.settings.last -= 15
        p.settings.check_wake()
        QTest.qWait(360)
        self.assertTrue(self.app.primaryScreen().availableGeometry().contains(p.geometry()))

    def test_close_event_stops_timers_and_dock_empty_screens_safe(self):
        from unittest.mock import patch
        p = self.pet
        p.open_panel(0)
        self.assertTrue(p.panel.isVisible())
        # Docked drag with empty screen list must not raise IndexError.
        p.dock.dock('right', animate=False, peek=1.0)
        p.offset = QPoint(10, 10)
        p.press_point = p.mapToGlobal(p.rect().center())
        p.dragged = True
        with patch('funuonuo.available', return_value=[]), \
                patch.object(QApplication, 'screenAt', return_value=None):
            ev = QMouseEvent(QEvent.MouseMove, p.rect().center(), p.press_point + QPoint(-20, 0),
                             Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
            p.mouseMoveEvent(ev)
        p.offset = None
        # Closing even while hidden cleans up timers, panel, and pointer watcher.
        p.hide()
        p.close()
        self.assertFalse(p.panel.isVisible())
        self.assertFalse(p.settings.heartbeat.isActive())
        self.assertFalse(p.settings.recheck.isActive())
        self.assertFalse(p.pointer.timer.isActive())
        self.assertFalse(p.dock.timer.isActive())
