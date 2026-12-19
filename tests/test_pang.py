"""Tests for pang plush live animation timeline, multi-chip rendering, and app wiring."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

import characters
from characters import PANG
from funuonuo import Pet
from idle import CACHE
import pang_motion
from performance import mark, metrics


class PangTimelineTests(unittest.TestCase):
    def test_multi_chip_cadence_reset_busy_and_stall_skip(self):
        tl = pang_motion.Timeline(chips=4)
        dur = pang_motion.session_length(4)
        self.assertAlmostEqual(dur, 0.80 + 4 * 3.40 + 1.00, places=5)
        # Before 5s: idle.
        _, sn = tl.pose(0.0)
        self.assertEqual(sn, -1.0)
        _, sn = tl.pose(4.99)
        self.assertEqual(sn, -1.0)
        # First 4-chip session starts at 5.0s and stays active across all 4 chips.
        _, sn = tl.pose(5.0)
        self.assertAlmostEqual(sn, 0.0, places=5)
        self.assertTrue(tl.eating)
        for k in range(4):
            t_mid = 5.0 + pang_motion.INTRO + k * pang_motion.CHIP_DUR + 1.0
            _, sn = tl.pose(t_mid)
            self.assertGreater(sn, 0.0)
            self.assertTrue(tl.eating)
        # Ends right at 5.0 + dur, then waits 5.0s cooldown before next bag.
        _, sn = tl.pose(5.0 + dur + 0.02)
        self.assertEqual(sn, -1.0)
        self.assertFalse(tl.eating)
        _, sn = tl.pose(5.0 + dur + 4.9)
        self.assertEqual(sn, -1.0)
        _, sn = tl.pose(5.0 + dur + 5.0)
        self.assertAlmostEqual(sn, 0.0, places=5)
        self.assertTrue(tl.eating)
        # Busy during idle resets next_action to now + INTERVAL.
        tl.reset()
        tl.pose(4.0, busy=True)
        _, sn = tl.pose(5.0)
        self.assertEqual(sn, -1.0)
        _, sn = tl.pose(9.0)
        self.assertAlmostEqual(sn, 0.0, places=5)
        # Sleep/UI stall jump (>= INTERVAL past next_action) does not catch up.
        tl.reset()
        _, sn = tl.pose(12.5)
        self.assertEqual(sn, -1.0)
        self.assertAlmostEqual(tl.next_action, 17.5, places=5)
        # cancel_snack immediately clears active session and restarts 5s cadence.
        tl.pose(17.5)
        self.assertTrue(tl.eating)
        tl.cancel_snack(18.2)
        self.assertFalse(tl.eating)
        self.assertAlmostEqual(tl.next_action, 23.2, places=5)

    def test_random_chip_count_is_four_or_five(self):
        tl = pang_motion.Timeline()
        counts = set()
        t = 0.0
        for _ in range(25):
            tl.reset()
            tl.pose(5.0)
            counts.add(tl.chips)
        self.assertTrue(counts.issubset({4, 5}))
        self.assertEqual(counts, {4, 5})

    def test_blink_stays_out_of_bite_and_happy_squint(self):
        tl = pang_motion.Timeline(chips=5)
        tl.blink_at = 5.0 + pang_motion.INTRO + 2 * pang_motion.CHIP_DUR + 1.2
        tl.pose(5.0)
        self.assertFalse(tl._in_squint_window(tl.blink_at))


@unittest.skipUnless(characters.PANG_ART.exists() and pang_motion.LIBRARY.exists(),
                     'local plush art and dylib required')
class PangRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.portrait = characters.pang_portrait()
        cls.plush = pang_motion.Plush(cls.portrait)

    def test_buffer_reuse_returns_independent_pixmaps(self):
        small1 = self.plush.frame(0.0, 0.0, -1.0, large=False, chips=4)
        small2 = self.plush.frame(1.9, 0.0, -1.0, large=False, chips=4)
        self.assertEqual((small1.width(), small1.height()), (368, 400))
        self.assertEqual((small2.width(), small2.height()), (368, 400))
        self.assertNotEqual(small1.cacheKey(), small2.cacheKey())
        self.assertNotEqual(small1.toImage().bits().tobytes(), small2.toImage().bits().tobytes())
        large = self.plush.frame(1.3, 0.0, 1.3, large=True, chips=4)
        self.assertEqual((large.width(), large.height()), (736, 800))

    def test_feet_stay_planted_across_idle_blink_and_multi_chip(self):
        total = pang_motion.session_length(4)
        poses = [(0.0, 0.0, -1.0), (1.9, 0.0, -1.0), (3.5, 1.0, -1.0),
                 (5.8, 0.0, pang_motion.INTRO + 0.58),
                 (6.5, 0.0, pang_motion.INTRO + 1.50),
                 (7.0, 0.0, pang_motion.INTRO + 2.20),
                 (10.2, 0.0, pang_motion.INTRO + pang_motion.CHIP_DUR + 1.50),
                 (13.8, 0.0, pang_motion.INTRO + 2 * pang_motion.CHIP_DUR + 2.20),
                 (17.2, 0.0, pang_motion.INTRO + 3 * pang_motion.CHIP_DUR + 1.50),
                 (19.8, 0.0, total - 0.40)]
        for sec, bl, sn in poses:
            im = self.plush.frame(sec, bl, sn, large=True, chips=4).toImage()
            for x in (265, 472):
                foot = max(y for y in range(im.height()) if im.pixelColor(x, y).alpha() > 127)
                self.assertEqual(foot, 739, (sec, bl, sn, x, foot))

    def test_breathing_expands_belly_sideways(self):
        def belly_width(sec):
            im = self.plush.frame(sec, 0.0, -1.0, large=True, chips=4).toImage()
            row = [x for x in range(im.width()) if im.pixelColor(x, 580).alpha() > 127]
            return row[-1] - row[0]
        w0 = belly_width(0.0)
        w1 = max(belly_width(t / 10.0) for t in range(12, 26))
        self.assertGreater(w1, w0 + 6)

    def test_bangs_stay_in_front_and_no_blue_iris_in_happy_squint(self):
        def to_xy(sx, sy):
            return int(round(55.5 + (sx + 0.5) * 623 / 1179)), int(round(40.5 + (sy + 0.5) * 705 / 1334))

        for sec, bl, sn in ((3.5, 1.0, -1.0), (7.0, 0.0, pang_motion.INTRO + 2.20)):
            im = self.plush.frame(sec, bl, sn, large=True, chips=4).toImage()
            bx, by = to_xy(401, 480)
            bc = im.pixelColor(bx, by)
            self.assertLess(abs(bc.red() - bc.blue()), 18, (sec, bc.getRgb()))
            for sx in (365, 401, 435, 755, 791, 825):
                ix, iy = to_xy(sx, 616)
                ic = im.pixelColor(ix, iy)
                self.assertLess(ic.blue() - ic.red(), 10, (sec, sx, ic.getRgb()))

    def test_four_chips_are_genuinely_varied(self):
        im1 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 1.50, large=False, chips=4).toImage()
        im3 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 2 * pang_motion.CHIP_DUR + 1.50, large=False, chips=4).toImage()
        self.assertNotEqual(im1.bits().tobytes(), im3.bits().tobytes())


    def test_four_chips_are_genuinely_varied(self):
        im1 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 1.50, large=False, chips=4).toImage()
        im3 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 2 * pang_motion.CHIP_DUR + 1.50, large=False, chips=4).toImage()
        self.assertNotEqual(im1.bits().tobytes(), im3.bits().tobytes())


@unittest.skipUnless(characters.PANG_ART.exists() and pang_motion.LIBRARY.exists()
                     and (CACHE/'000.webp').exists(), 'local plush and red assets required')
class PangIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        characters.remember_appearance(self.root, PANG)
        self.pet = Pet(idle_folder=CACHE, resource_root=self.root)
        self.addCleanup(self.pet.hide)
        self.idle = self.pet.idle

    def test_lifecycle_metrics_and_interaction_defer(self):
        p, a = self.pet, self.idle
        p.show()
        self.assertTrue(a.is_pang and a.plush_running())
        self.assertEqual(a.active_fps(), 24)
        self.assertEqual(metrics(p, mark(p))['action'], 'PANG_IDLE')
        a.plush.timeline.pose(5.0)
        self.assertEqual(metrics(p, mark(p))['action'], 'PANG_SNACK')
        before = a.plush.timeline.next_action
        pt = p.rect().center()
        self.app.sendEvent(p, QMouseEvent(QEvent.MouseButtonPress, pt, p.mapToGlobal(pt),
                                          Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        self.app.sendEvent(p, QMouseEvent(QEvent.MouseButtonRelease, pt, p.mapToGlobal(pt),
                                          Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertLessEqual(before, a.plush.timeline.next_action)
        # Cancel active snack on dock.
        p.dock_to('right', animate=False)
        self.assertFalse(a.plush.timeline.eating)
        p.hide()
        self.assertFalse(a.timer.isActive())
        a.trim()
        self.assertIsNone(a.plush)
        p.show()
        self.assertTrue(a.plush_running())

    def test_missing_dylib_falls_back_to_static_pang(self):
        self.pet.hide()
        self.idle.plush = None
        self.idle.plush_failed = False
        with patch.object(pang_motion, 'Plush', side_effect=OSError('missing dylib')):
            self.pet.show()
        self.assertTrue(self.idle.plush_failed)
        self.assertIsNone(self.idle.plush)
        self.assertFalse(self.idle.timer.isActive())
        self.assertIs(self.pet.picture, self.idle.pang)
        self.assertIn('静态图', self.idle.message)
