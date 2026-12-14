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
