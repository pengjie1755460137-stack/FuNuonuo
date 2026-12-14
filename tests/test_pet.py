import unittest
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
        self.assertEqual(len(pet.idle.frames), 120)
        pet.show()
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
