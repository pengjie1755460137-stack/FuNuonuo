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
            # Guard lower blue iris range of the 3D plush portrait (y=642).
            for sx in (340, 380, 420, 745, 785, 825):
                ix, iy = to_xy(sx, 642)
                ic = im.pixelColor(ix, iy)
                self.assertLess(ic.blue() - ic.red(), 10, (sec, sx, 642, ic.getRgb()))

    def test_four_chips_are_genuinely_varied(self):
        im1 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 1.50, large=False, chips=4).toImage()
        im3 = self.plush.frame(6.5, 0.0, pang_motion.INTRO + 2 * pang_motion.CHIP_DUR + 1.50, large=False, chips=4).toImage()
        self.assertNotEqual(im1.bits().tobytes(), im3.bits().tobytes())

    def test_all_21_actions_render_distinct_with_planted_feet_and_headroom(self):
        rest_bytes = self.plush.render_action(0.4, 0.0, 'A01', large=False).toImage().bits().tobytes()
        grounded = ('E01', 'E02', 'I05', 'I02', 'I01', 'I04',
                    'A02', 'A06', 'A07', 'A08', 'A10', 'A05', 'A11')
        seen = {}
        for key in grounded:
            peak = pang_motion.THUMB_POSE[key]
            im_large = self.plush.render_action(0.4, 0.0, key, progress=peak, large=True).toImage()
            for x in (265, 472):
                foot = max(y for y in range(im_large.height()) if im_large.pixelColor(x, y).alpha() > 127)
                self.assertEqual(foot, 739, (key, x, foot))
            raw = self.plush.render_action(0.4, 0.0, key, progress=peak, large=False).toImage().bits().tobytes()
            self.assertNotEqual(raw, rest_bytes, key)
            self.assertNotIn(raw, seen.values(), key)
            seen[key] = raw
        # A03b seamless pendulum loop + A09/A03a headroom
        a0 = self.plush.render_action(0.4, 0.0, 'A03b', progress=0.0, large=True).toImage().bits().tobytes()
        a1 = self.plush.render_action(0.4, 0.0, 'A03b', progress=1.0, large=True).toImage().bits().tobytes()
        self.assertEqual(a0, a1)
        for key, prog in (('A09', 0.38), ('A03a', 1.0), ('A03b', 0.0)):
            im = self.plush.render_action(0.4, 0.0, key, progress=prog, large=True).toImage()
            top = min(y for y in range(im.height()) if any(im.pixelColor(x, y).alpha() > 16 for x in range(100, 640)))
            self.assertGreaterEqual(top, 10, (key, prog, top))
        # R01 / R02 both directions render distinctly from rest and each other
        r01_l = self.plush.render_action(0.4, 0.0, 'R01', 0.25, -1.0, 1.0, 0.8, large=False).toImage().bits().tobytes()
        r01_r = self.plush.render_action(0.4, 0.0, 'R01', 0.25, 1.0, 1.0, 0.8, large=False).toImage().bits().tobytes()
        r02_r = self.plush.render_action(0.4, 0.0, 'R02', 0.25, 1.0, 1.0, 1.0, large=False).toImage().bits().tobytes()
        self.assertNotEqual(r01_l, r01_r)
        self.assertNotEqual(r01_r, r02_r)
        self.assertNotEqual(r02_r, rest_bytes)

    def test_side_run_and_uniform_round_ball_arms(self):
        # Verify side-profile art loads cleanly and R02/R01 render distinctly left vs right with safe headroom.
        side = characters.pang_side_portrait()
        if not side.isNull():
            self.assertNotEqual(self.plush.side_pixels, 0)
            for key in ('R01', 'R02'):
                for yaw in (1.0, -1.0):
                    im = self.plush.render_action(0.4, 0.0, key, 0.25, yaw, 1.0, 1.0, large=True).toImage()
                    top = min(y for y in range(im.height()) if any(im.pixelColor(x, y).alpha() > 16 for x in range(20, 716)))
                    self.assertGreaterEqual(top, 10, (key, yaw, top))
                r_bytes = self.plush.render_action(0.4, 0.0, key, 0.25, 1.0, 1.0, 1.0, large=False).toImage().bits().tobytes()
                l_bytes = self.plush.render_action(0.4, 0.0, key, 0.25, -1.0, 1.0, 1.0, large=False).toImage().bits().tobytes()
                self.assertNotEqual(r_bytes, l_bytes, key)
            # Slow upright walk (speed=0.10) and side hold (drive=0.0) stay distinct from fast sprint with safe headroom.
            for yaw in (1.0, -1.0):
                im_walk = self.plush.render_action(0.4, 0.0, 'R01', 0.25, yaw, 1.0, 0.10, large=True).toImage()
                im_run = self.plush.render_action(0.4, 0.0, 'R01', 0.25, yaw, 1.0, 0.85, large=True).toImage()
                im_hold = self.plush.render_action(0.4, 0.0, 'R01', 0.50, yaw, 0.0, 0.0, large=True).toImage()
                self.assertNotEqual(im_walk.bits().tobytes(), im_run.bits().tobytes())
                for lbl, imc in (('walk', im_walk), ('hold', im_hold)):
                    top = min(y for y in range(imc.height()) if any(imc.pixelColor(x, y).alpha() > 16 for x in range(20, 716)))
                    self.assertGreaterEqual(top, 10, (lbl, yaw, top))
            from run_motion import Gait
            g = Gait(1, 0.0, False)
            g.yaw, g.drive, g.speed, g.phase = 1.0, 1.0, 0.10, 0.25
            p0 = self.plush.render_run(g, large=False, offset_x=0.0).toImage().bits().tobytes()
            p1 = self.plush.render_run(g, large=False, offset_x=0.8).toImage().bits().tobytes()
            self.assertNotEqual(p0, p1)
        # Verify A01 idle (zero arm offset) keeps native resting round plush paws intact.
        a01 = self.plush.render_action(0.0, 0.0, 'A01', 0.0, large=True).toImage()
        raw = self.portrait.toImage()
        l_paw = a01.pixelColor(210, 500)
        r_paw = a01.pixelColor(515, 500)
        self.assertLessEqual(abs(l_paw.red() - raw.pixelColor(210, 500).red()), 4)
        self.assertLessEqual(abs(r_paw.red() - raw.pixelColor(515, 500).red()), 4)

    def test_v47_armless_and_textured_9slice_arm_seamless_trigger(self):
        # Confirm armless body & 512x256 plush capsule arm texture load properly.
        self.assertNotEqual(self.plush.armless_pixels, 0)
        self.assertNotEqual(self.plush.arm_pixels, 0)
        self.assertEqual((self.plush.arm_w, self.plush.arm_h), (512, 256))

        # Check smooth 24fps frame-to-frame transition over trigger window (no sudden pop).
        def mean_abs_diff(im1, im2):
            b1 = im1.bits().tobytes()
            b2 = im2.bits().tobytes()
            # Sample every 16th byte across the full RGBA frame for fast deterministic check.
            step = 16
            return sum(abs(b1[i] - b2[i]) for i in range(0, len(b1), step)) / (len(b1) / step)

        for key, p0, p1, dur in (('E01', 0.25, 0.42, 6.5), ('A07', 0.00, 0.25, 2.25), ('I05', 0.00, 0.25, 3.5)):
            n_frames = max(4, int(round((p1 - p0) * dur * 24)))
            prev = None
            for k in range(n_frames + 1):
                prog = p0 + (p1 - p0) * (k / n_frames)
                cur = self.plush.render_action(0.4, 0.0, key, progress=prog, large=False).toImage()
                if prev is not None:
                    self.assertLess(mean_abs_diff(prev, cur), 6.0, (key, k, prog))
                prev = cur

        # Confirm resting right-paw area switches cleanly to armless chest during E01? No, E01 moves LEFT paw;
        # A07 moves both paws outward so the old resting-paw lower-shadow zone matches the armless chest tone.
        a07_peak = self.plush.render_action(0.4, 0.0, 'A07', progress=0.42, large=True).toImage()
        armless = self.plush.armless_source
        # Below the lifted left paw (original left paw shadow zone near canvas 210, 560).
        diff_shadow = abs(a07_peak.pixelColor(210, 560).red() - armless.pixelColor(210, 560).red())
        self.assertLess(diff_shadow, 22, (a07_peak.pixelColor(210, 560).getRgb(), armless.pixelColor(210, 560).getRgb()))

        # Confirm legacy C ABI entrypoints render_plush and render_plush_action_v2 remain callable.
        import ctypes as c
        buf = self.plush._small
        ptr = self.plush._small_ptr
        self.plush.draw(self.plush.pixels, ptr, 2, 0.4, 0.0, -1.0, 4)
        self.plush.draw_action_v2(self.plush.pixels, self.plush.side_pixels, ptr, 2, 0.4, 0.0,
                                  pang_motion.ACTION_IDS['A07'], 0.42, 0.0, 0.0, 0.0, 4)
        self.assertGreater(buf.pixelColor(184, 200).alpha(), 200)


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
        self.assertTrue(p.motion_menu.menuAction().isVisible())
        self.assertTrue(a.actions.playable())
        self.assertEqual(a.active_fps(), 24)
        self.assertEqual(metrics(p, mark(p))['action'], 'PANG_IDLE')
        self.assertTrue(a.actions.manual_play('E03'))
        self.assertEqual(metrics(p, mark(p))['action'], 'E03')
        self.assertTrue(a.plush_eating)
        self.assertTrue(a.actions.manual_play('E04'))
        self.assertEqual(metrics(p, mark(p))['action'], 'E04')
        self.assertFalse(a.plush_eating)
        # Verify upgraded Pang Dreamina sprites decode cleanly at 368x400.
        for dk in ('A02', 'E02', 'E03', 'E04'):
            self.assertTrue(a.actions.manual_play(dk))
            pix = a.actions.frame_pixmap(f'P_{dk}', 12)
            self.assertFalse(pix.isNull())
            self.assertEqual((pix.width(), pix.height()), (368, 400))
        # Click response routing (normal / protest / furious) & head-pet A10.
        a.actions.cancel()
        self.assertFalse(a.plush_eating)
        self.assertTrue(a.actions.click_response(0))
        self.assertIn(a.actions.active, ('A02', 'A06', 'A07', 'A08', 'A09'))
        self.assertTrue(a.actions.click_response(1))
        self.assertEqual(a.actions.active, 'A05')
        self.assertTrue(a.actions.click_response(3))
        self.assertEqual(a.actions.active, 'A11')
        self.assertTrue(a.actions.pet_head())
        self.assertEqual(a.actions.active, 'A10')
        # Custom idle interval & mode apply to Pang too.
        self.assertEqual(a.actions.set_idle_interval(12), 12)
        self.assertTrue(a.actions.set_idle_mode('I05'))
        self.assertEqual(a.actions.active, 'I05')
        # Lift / land and R01 / R02 drag-run work natively on Pang.
        a.actions.lift()
        self.assertEqual(a.actions.active, 'A03a')
        a.actions.land()
        self.assertEqual(a.actions.active, 'A04')
        self.assertTrue(a.actions.manual_play('R01'))
        self.assertIsNotNone(a.actions.run.gait)
        self.assertFalse(a.actions.run.gait.whirlwind)
        self.assertTrue(a.actions.manual_play('R02'))
        self.assertTrue(a.actions.run.gait.whirlwind)
        # Cancel active snack & run on dock.
        p.dock_to('right', animate=False)
        self.assertFalse(a.plush_eating)
        self.assertIsNone(a.actions.run.gait)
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
