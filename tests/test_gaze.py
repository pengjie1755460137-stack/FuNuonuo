import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QPoint
from PySide6.QtGui import QPixmap
import gaze
import characters
import pang_motion


class TestGaze(unittest.TestCase):
    def test_radius_hold_and_relax(self):
        g = gaze.Gaze()
        self.assertEqual(g.step(0, .02, 0), (0, 0))
        for i in range(1, 25):
            x, y = g.step(i/24, -1, 1)
        self.assertLess(x, -.69)
        self.assertAlmostEqual(y, -x)
        self.assertEqual(g.step(1.25, 3, 0), (x, y))
        self.assertLess(g.step(1.4, 3, 0)[1], y)
        self.assertEqual(g.step(3, 3, 0), (0, 0))

    def test_fps(self):
        def move(fps):
            g = gaze.Gaze()
            g.step(0, 0, 0)
            for i in range(1, fps+1):
                g.step(i/fps, 1, 0)
            return g.x
        self.assertAlmostEqual(move(12), move(24))

    @unittest.skipUnless(pang_motion.LIBRARY.exists() and characters.PANG_ART.exists(), 'local art')
    def test_live_coordinates_and_source(self):
        app = QApplication.instance() or QApplication([])
        pet = QWidget()
        pet.resize(184, 200)
        pet.offset = None
        pet.menu = QWidget()
        p = pang_motion.Plush(characters.pang_portrait())
        for plush, pix in [(False, QPixmap('work/idle/000.webp')),
                           (True, p.render_action(0, 0, 'A01')),
                           (True, p.render_action(0, 0, 'A01', large=True))]:
            g = gaze.Gaze()
            original = pix.toImage().copy()
            with patch('gaze.QCursor') as cursor:
                cursor.pos.return_value = pet.mapToGlobal(QPoint(-80, 80))
                out = g.follow(pet, pix, 0, plush, 1)
                self.assertLess(g.x, 0)
                self.assertNotEqual(original, out.toImage())
                self.assertEqual(original, pix.toImage())
                closed = g.follow(pet, pix, 1, plush, 0)
                self.assertEqual(closed.toImage(), gaze.shift(pix, plush, 0, 0, g.yaw, g.pitch).toImage())
                self.assertLess(abs(g.yaw), abs(g.x))
                self.assertIs(g.follow(pet, pix, 2, plush, 1, 0), pix)
                bottom = pix.height()*7//10
                self.assertEqual(original.copy(0, bottom, pix.width(), 40),
                                 out.toImage().copy(0, bottom, pix.width(), 40))
                pet.offset = QPoint()
                self.assertIs(g.follow(pet, pix, 2, plush, 1), pix)
                pet.offset = None
        # shift_image matches shift bit-for-bit and clear_cache releases scratch buffers.
        for plush, pix in [(False, QPixmap('work/idle/000.webp')),
                           (True, p.render_action(0, 0, 'A01')),
                           (True, p.render_action(0, 0, 'A01', large=True))]:
            via_pix = gaze.shift(pix, plush, 0.3, -0.2, 0.2, -0.1).toImage()
            via_img = gaze.shift_image(pix.toImage(), plush, 0.3, -0.2, 0.2, -0.1).toImage()
            self.assertEqual(via_pix.convertToFormat(via_img.format()), via_img)
        self.assertTrue(gaze._BUFFERS)
        gaze.clear_cache()
        self.assertFalse(gaze._BUFFERS)
