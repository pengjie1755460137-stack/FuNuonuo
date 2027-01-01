import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication

import characters
from actions import IDLE_AUTO, IDLE_REST
from edge_dock import snap_edge
from funuonuo import Pet
from idle import CACHE
from preferences import load_settings
from run_motion import Gait
from run_rig import foot, ground, stance
from wander import WalkLeg, WalkSession, Wander, safe_bounds


class FakePet:
    def __init__(self, x=450, y=300, width=184, height=200):
        self._pos = QPoint(x, y)
        self._size = QSize(width, height)

    def x(self):
        return self._pos.x()

    def y(self):
        return self._pos.y()

    def pos(self):
        return QPoint(self._pos)

    def size(self):
        return QSize(self._size)

    def width(self):
        return self._size.width()

    def height(self):
        return self._size.height()

    def move(self, x, y=None):
        if isinstance(x, QPoint):
            self._pos = QPoint(x)
        else:
            self._pos = QPoint(int(x), int(y))


class WanderUnitTests(unittest.TestCase):
    def test_organic_intervals_are_varied_and_defer_backs_off(self):
        now = [100.0]
        w = Wander(rng=random.Random(42), clock=lambda: now[0])
        self.assertTrue(108.0 <= w.next_at <= 114.0)
        delays = []
        for _ in range(30):
            w.finish(now[0])
            delays.append(w.next_at - now[0])
        self.assertGreater(max(delays) - min(delays), 25.0)
        self.assertGreaterEqual(min(delays), 9.0)
        self.assertLessEqual(max(delays), 80.0)
        w.next_at = 101.0
        w.defer(100.0)
        self.assertGreaterEqual(w.next_at, 114.0)

    def test_all_four_styles_stay_in_safe_bounds_and_walk_pace(self):
        area = QRect(0, 25, 1440, 875)
        for style in ('short', 'long', 'hesitate', 'turn_back'):
            rng = random.Random(7)
            pet = FakePet(x=620, y=540, width=184, height=200)
            w = Wander(rng=rng, clock=lambda: 0.0)
            with patch('wander.available', return_value=[area]):
                session = w.plan(pet, now=0.0, style=style)
                self.assertIsNotNone(session, style)
                self.assertEqual(session.style, style)
                g = Gait(session.first_direction, 0.0, whirlwind=False)
                states = []
                saw_hold = False
                saw_turn = False
                saw_both_dirs = set()
                max_speed = 0.0
                # Simulate at 48 fps up to 25 seconds
                t = 0.0
                for step_i in range(1, 48 * 25):
                    t = step_i / 48.0
                    before_x = pet.x()
                    session.step(t, pet, g)
                    g.step(t)
                    # Window y must never change; x must stay strictly outside edge-dock snap zone.
                    self.assertEqual(pet.y(), 540, style)
                    self.assertIsNone(snap_edge(pet.pos(), pet.size(), area), (style, pet.x()))
                    self.assertFalse(g.whirlwind)
                    max_speed = max(max_speed, g.speed)
                    states.append(g.state)
                    if g.state == 'hold':
                        saw_hold = True
                    if g.state == 'turn' and g.turn_to:
                        saw_turn = True
                        # Never slide horizontally while turning in place.
                        self.assertEqual(pet.x(), before_x, (style, step_i))
                    if g.state == 'run' and abs(g.yaw) == 1.0:
                        saw_both_dirs.add(1 if g.yaw > 0 else -1)
                    if g.state == 'idle':
                        break
                self.assertTrue(session.completed, (style, session.phase, g.state))
                self.assertEqual((g.state, g.yaw, g.drive), ('idle', 0.0, 0.0), style)
                self.assertLessEqual(max_speed, 0.30, (style, max_speed))
                if style == 'hesitate':
                    self.assertTrue(saw_hold, 'hesitate must pause in side-facing hold')
                    self.assertEqual(len(saw_both_dirs), 1)
                if style == 'turn_back':
                    self.assertTrue(saw_turn, 'turn_back must use planted in-place turn')
                    self.assertEqual(saw_both_dirs, {-1, 1})

    def test_walk_ground_contact_has_no_foot_slip(self):
        area = QRect(0, 25, 1440, 875)
        pet = FakePet(x=300, y=540, width=184, height=200)
        min_x, max_x = safe_bounds(area, pet.size())
        session = WalkSession([WalkLeg(1, 260.0, 0.12)], 300.0, min_x, max_x, 0.0, style='short', rng=random.Random(1))
        g = Gait(1, 0.0, whirlwind=False)
        contacts = 0
        with patch('wander.available', return_value=[area]):
            for n in range(1, 48 * 10):
                t = n / 48.0
                session.step(t, pet, g)
                old_p, old_u, old_r = g.phase, g.speed, g.reach
                dist = g.distance
                g.step(t)
                if g.state == 'run' and dist > 0:
                    for offset in (0.0, 0.5):
                        a, b = (old_p + offset) % 1.0, (g.phase + offset) % 1.0
                        if a < stance(old_u) / old_r and a < b < stance(g.speed) / g.reach:
                            x0, _, roll0 = foot(a, old_u, old_r)
                            x1, _, roll1 = foot(b, g.speed, g.reach)
                            moved = x1 - ground(roll1)[1] - x0 + ground(roll0)[1]
                            self.assertLess(abs(moved - dist) * 200 / 1512, 0.15)
                            contacts += 1
                if g.state == 'idle':
                    break
        self.assertGreater(contacts, 10)
        self.assertGreater(pet.x(), 500)

    def test_smooth_60fps_walk_has_zero_frozen_frames_and_no_end_slowdown(self):
        area = QRect(0, 25, 1440, 875)
        pet = FakePet(x=400, y=540, width=184, height=200)
        min_x, max_x = safe_bounds(area, pet.size())
        session = WalkSession([WalkLeg(1, 180.0, 0.08)], 400.0, min_x, max_x, 0.0, style='short', rng=random.Random(3))
        g = Gait(1, 0.0, whirlwind=False)
        dphases = []
        last_phase = g.phase
        dt = 1.0 / 60.0
        with patch('wander.available', return_value=[area]):
            for n in range(1, 60 * 10):
                t = n * dt
                moved_x = session.step(t, pet, g, defer_move=True)
                self.assertLessEqual(abs(session.sub_x), 0.501)
                if moved_x is not None:
                    pet.move(moved_x, pet.y())
                g.step(t)
                if g.state == 'run':
                    dp = (g.phase - last_phase) % 1.0
                    self.assertGreater(dp, 0.005, (n, dp, g.speed, session.leg_traveled))
                    dphases.append(dp)
                last_phase = g.phase
                if g.state == 'idle':
                    break
        self.assertTrue(session.completed)
        self.assertGreater(len(dphases), 60)
        self.assertLess(max(dphases) / min(dphases), 1.35, (min(dphases), max(dphases)))
        mid = dphases[len(dphases) // 2 - 7 : len(dphases) // 2 + 8]
        tail = dphases[-15:]
        self.assertGreaterEqual(sum(tail) / len(tail), 0.90 * (sum(mid) / len(mid)), (mid, tail))
        self.assertEqual(pet.x(), 580)
        self.assertEqual(pet.y(), 540)


@unittest.skipUnless((CACHE / '000.webp').exists() and (CACHE.parent / 'run/left.json').exists(),
                     'local idle and run assets required')
class WanderIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings_path = self.root / 'window-v2.json'
        self.pet = Pet(idle_folder=CACHE, settings_path=self.settings_path, resource_root=self.root / 'wardrobe')
        self.addCleanup(self.pet.hide)
        self.addCleanup(self.pet.menu.hide)
        self.idle = self.pet.idle
        self.idle.frames = [QPixmap(str(CACHE / '000.webp'))] * 120
        self.pet.show()
        self.pet.move(400, 300)
        self.idle.ready.stop()
        self.idle.begin()

    def test_scope_guards_and_interruptions(self):
        p, a = self.pet, self.idle
        clips = a.actions
        w = clips.wander

        # Eligible on original built-in red outfit
        self.assertTrue(w.can_start(p, clips))

        # Blocked when auto_walk=False, locked=True, actions.auto=False; ALLOWED in IDLE_REST & E03!
        p.settings.set_auto_walk(False)
        self.assertFalse(w.can_start(p, clips))
        p.settings.set_auto_walk(True)
        p.settings.set_locked(True)
        self.assertFalse(w.can_start(p, clips))
        p.settings.set_locked(False)
        clips.set_idle_mode(IDLE_REST)
        self.assertTrue(w.can_start(p, clips))
        clips.set_idle_mode(IDLE_AUTO)
        clips.auto = False
        self.assertFalse(w.can_start(p, clips))
        clips.auto = True

        # Allowed on Pang plush as well (all FuNuonuo outfits stay synced!).
        if characters.PANG_ART.exists():
            self.assertTrue(a.select_appearance(characters.PANG))
            self.assertTrue(w.can_start(p, clips))
            self.assertTrue(a.select_appearance(characters.ORIGINAL))
            a.job[1].result(timeout=5)
            a.finish()
            a.ready.stop()
            a.begin()

        # Start autonomous walk even when settings.whirlwind=True -> gait must stay whirlwind=False
        p.settings.set_whirlwind(True)
        p.move(400, 300)
        area = QRect(0, 25, 1440, 875)
        with patch('wander.available', return_value=[area]):
            session = w.plan(p, style='short')
            self.assertTrue(clips.run.begin_wander(session))
            self.assertTrue(clips.run.wandering)
            self.assertFalse(clips.run.gait.whirlwind)

            # Left-click mid-walk cancels autonomous walk cleanly and triggers tap
            center = p.rect().center()
            self.app.sendEvent(p, QMouseEvent(QEvent.MouseButtonPress, center, p.mapToGlobal(center),
                                              Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            self.assertFalse(clips.run.wandering)
            self.assertIsNone(clips.run.gait)
            self.app.sendEvent(p, QMouseEvent(QEvent.MouseButtonRelease, center, p.mapToGlobal(center),
                                              Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(p.feedback.state, 'tap')

            # Disabling auto_walk or locking position or resizing cancels active walk immediately
            p.feedback.enter('idle')
            clips.cancel()
            self.assertTrue(clips.run.begin_wander(w.plan(p, style='short')))
            p.settings.set_auto_walk(False)
            self.assertFalse(clips.run.wandering)
            p.settings.set_auto_walk(True)

            self.assertTrue(clips.run.begin_wander(w.plan(p, style='short')))
            p.settings.set_locked(True)
            self.assertFalse(clips.run.wandering)
            p.settings.set_locked(False)

            self.assertTrue(clips.run.begin_wander(w.plan(p, style='short')))
            p.settings.resize_to(125)
            self.assertFalse(clips.run.wandering)

    def test_auto_walk_persistence_and_settings_panel_sync(self):
        p = self.pet
        self.assertTrue(p.settings.auto_walk)
        self.assertTrue(p.settings.walk_action.isChecked())
        p.open_panel(0)
        self.addCleanup(p.panel.close)
        self.assertTrue(p.panel.auto_walk.isChecked())

        # Toggle off via Settings panel -> updates menu & JSON
        p.panel.auto_walk.click()
        self.assertFalse(p.settings.auto_walk)
        self.assertFalse(p.settings.walk_action.isChecked())
        extras = {}
        load_settings(self.settings_path, extras)
        self.assertFalse(extras['auto_walk'])

        # Reload from saved JSON preserves auto_walk=False
        other = Pet(idle_folder=CACHE, settings_path=self.settings_path, resource_root=self.root / 'wardrobe')
        self.addCleanup(other.hide)
        self.assertFalse(other.settings.auto_walk)
        self.assertFalse(other.settings.walk_action.isChecked())

        # defaults() restores auto_walk=True
        p.panel.defaults()
        self.assertTrue(p.settings.auto_walk)
        self.assertTrue(p.panel.auto_walk.isChecked())
        self.assertTrue(p.settings.walk_action.isChecked())

    def test_automatic_idle_clips_never_starve_wander_even_at_5s_E03(self):
        """Regression test for v0.0.54 starvation bug: short 5s E03 or 15s auto loops must allow strolls."""
        from actions import COUNTS
        area = QRect(0, 25, 1440, 875)
        for mode, interval in (('E03', 5), (IDLE_AUTO, 15), (IDLE_REST, 15)):
            p, a = self.pet, self.idle
            clips = a.actions
            clips.cancel()
            p.move(500, 300)
            clock = [0.0]
            clips.wander = Wander(rng=random.Random(11), clock=lambda: clock[0])
            clips.set_idle_interval(interval)
            clips.set_idle_mode(mode)
            # Re-seat wander initial delay at t=0 (simulating fresh launch with saved mode/interval)
            clips.wander.reset(0.0)
            clips.cancel(defer_wander=False)
            clips.wander.next_at = 10.0
            a.slot = 0
            clips.origin = 0
            clips.defer(0)
            triggered = False
            with patch('wander.available', return_value=[area]), \
                    patch.object(clips.wander, '_pointer_close', return_value=False):
                # Simulate up to 60 seconds at 24 fps
                for slot in range(1, 60 * 24):
                    clock[0] = slot / 24.0
                    a.slot = slot
                    clips.picture(slot)
                    if clips.run.wandering:
                        triggered = True
                        break
            self.assertTrue(triggered, f'wander starved under mode={mode} interval={interval}s')
            clips.cancel()

    def test_single_shot_timer_firing_inside_idle_tick_starts_and_moves_pet(self):
        """Regression test for v0.0.55 single-shot timer bug: Idle.tick() runs while timer.isActive() is False."""
        from PySide6.QtTest import QTest
        area = QRect(0, 25, 1440, 875)
        p, a = self.pet, self.idle
        clips = a.actions
        p.move(500, 300)
        start_x = p.x()
        with patch('wander.available', return_value=[area]), \
                patch.object(clips.wander, '_pointer_close', return_value=False):
            # Simulate the exact state when QTimer(singleShot=True) fires Idle.tick(): timer is NOT active!
            a.timer.stop()
            self.assertFalse(a.timer.isActive())
            clips.wander.next_at = clips.wander.clock() - 1.0
            a.slot = -1
            a.tick()
            self.assertTrue(clips.run.wandering, 'begin_wander failed inside single-shot Idle.tick()')
            self.assertTrue(a.timer.isActive(), 'wander must re-arm Idle.timer')
            # Run real Qt timer ticks briefly and confirm window actually translates horizontally.
            QTest.qWait(900)
            self.assertNotEqual(p.x(), start_x, 'pet did not move horizontally during live timer ticks')
            self.assertEqual(p.y(), 300)
            clips.cancel()

    def test_walk_frequency_and_distance_presets_and_persistence(self):
        from snapshots import snapshot, restore_settings
        from wander import WALK_DIST_PRESETS, WALK_FREQ_PRESETS
        area = QRect(0, 25, 1920, 1055)
        # 1) Frequency bands strictly separate high < normal < low.
        avg_delays = {}
        for freq in ('high', 'normal', 'low'):
            now = [100.0]
            w = Wander(rng=random.Random(19), clock=lambda: now[0], freq=freq)
            preset = WALK_FREQ_PRESETS[freq]
            lo_init, hi_init = preset['initial']
            self.assertTrue(lo_init <= w.next_at - now[0] <= hi_init, (freq, w.next_at - now[0]))
            delays = []
            lo_all = preset['bands'][0][1]
            hi_all = preset['bands'][-1][2]
            for _ in range(80):
                w.finish(now[0])
                d = w.next_at - now[0]
                self.assertTrue(lo_all <= d <= hi_all, (freq, d))
                delays.append(d)
            avg_delays[freq] = sum(delays) / len(delays)
        self.assertLess(avg_delays['high'], avg_delays['normal'])
        self.assertLess(avg_delays['normal'], avg_delays['low'])

        # 2) Distance presets strictly increase short < medium < long while staying in safe_bounds.
        avg_dists = {}
        with patch('wander.available', return_value=[area]):
            for dist in ('short', 'medium', 'long'):
                rng = random.Random(23)
                w = Wander(rng=rng, clock=lambda: 0.0, dist=dist)
                pet = FakePet(x=960, y=540, width=184, height=200)
                min_x, max_x = safe_bounds(area, pet.size())
                totals = []
                for _ in range(120):
                    sess = w.plan(pet, now=0.0)
                    self.assertIsNotNone(sess)
                    x = float(pet.x())
                    for leg in sess.legs:
                        x += leg.direction * leg.distance
                        self.assertTrue(min_x - 0.5 <= x <= max_x + 0.5, (dist, x, min_x, max_x))
                    totals.append(sum(leg.distance for leg in sess.legs))
                avg_dists[dist] = sum(totals) / len(totals)
        self.assertLess(avg_dists['short'], avg_dists['medium'])
        self.assertLess(avg_dists['medium'], avg_dists['long'])

        # 3) Settings panel, right-click submenu, immediate reschedule, persistence & fallback.
        p = self.pet
        self.assertEqual((p.settings.walk_freq, p.settings.walk_dist), ('normal', 'medium'))
        self.assertTrue(p.settings.walk_freq_menu.isEnabled())
        self.assertTrue(p.settings.walk_dist_menu.isEnabled())
        p.open_panel(0)
        self.addCleanup(p.panel.close)
        self.assertTrue(p.panel.walk_options.isEnabled())
        p.settings.set_walk_freq('low')
        p.panel.walk_freq_buttons['high'].click()
        p.panel.walk_dist_buttons['long'].click()
        self.assertEqual((p.settings.walk_freq, p.settings.walk_dist), ('high', 'long'))
        self.assertTrue(p.settings.walk_freq_actions['high'].isChecked())
        self.assertTrue(p.settings.walk_dist_actions['long'].isChecked())
        rem = p.idle.actions.wander.next_at - p.idle.actions.wander.clock()
        self.assertLessEqual(rem, 7.5)

        extras = {}
        load_settings(self.settings_path, extras)
        self.assertEqual((extras['walk_freq'], extras['walk_dist']), ('high', 'long'))

        # Snapshot/restore round-trip.
        saved = snapshot(self.root)
        p.panel.defaults()
        self.assertEqual((p.settings.walk_freq, p.settings.walk_dist), ('normal', 'medium'))
        self.assertTrue(p.panel.walk_freq_buttons['normal'].isChecked())
        self.assertTrue(p.panel.walk_dist_buttons['medium'].isChecked())
        restore_settings(self.root, saved)
        reloaded = Pet(idle_folder=CACHE, settings_path=self.settings_path, resource_root=self.root / 'wardrobe')
        self.addCleanup(reloaded.hide)
        self.assertEqual((reloaded.settings.walk_freq, reloaded.settings.walk_dist), ('high', 'long'))

        # Disabling auto_walk disables submenus & option pills.
        reloaded.settings.set_auto_walk(False)
        self.assertFalse(reloaded.settings.walk_freq_menu.isEnabled())
        self.assertFalse(reloaded.settings.walk_dist_menu.isEnabled())
        p.settings.set_auto_walk(False)
        self.assertFalse(p.panel.walk_options.isEnabled())
        p.settings.set_auto_walk(True)
        self.assertTrue(p.panel.walk_options.isEnabled())

        # Invalid JSON values safely fall back to defaults.
        bad_path = self.root / 'bad-window.json'
        data = json.loads(self.settings_path.read_text(encoding='utf-8'))
        data['walk_freq'] = 'bogus'
        data['walk_dist'] = 123
        bad_path.write_text(json.dumps(data), encoding='utf-8')
        bad_extras = {}
        load_settings(bad_path, bad_extras)
        self.assertEqual((bad_extras['walk_freq'], bad_extras['walk_dist']), ('normal', 'medium'))

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_pang_and_custom_outfit_autonomous_walking(self):
        from PySide6.QtTest import QTest
        area = QRect(0, 25, 1440, 875)
        p, a = self.pet, self.idle
        clips = a.actions

        # 1) Pang plush triggers autonomous walking inside single-shot Idle.tick() and moves smoothly.
        self.assertTrue(a.select_appearance(characters.PANG))
        self.assertTrue(a.is_pang and a.plush_running())
        p.move(520, 300)
        start_x = p.x()
        with patch('wander.available', return_value=[area]), \
                patch.object(clips.wander, '_pointer_close', return_value=False):
            a.timer.stop()
            clips.wander.next_at = clips.wander.clock() - 1.0
            a.slot = -1
            a.tick()
            self.assertTrue(clips.run.wandering, 'Pang failed to start autonomous walking')
            self.assertFalse(clips.run.gait.whirlwind)
            self.assertTrue(a.timer.isActive())
            QTest.qWait(800)
            self.assertNotEqual(p.x(), start_x, 'Pang did not move horizontally during live wander')
            self.assertEqual(p.y(), 300)
            clips.cancel()
            self.assertFalse(clips.run.wandering)
            self.assertFalse(a.plush_eating)

        # 2) Custom imported FuNuonuo outfit (key != BUILTIN) also triggers autonomous walking cleanly.
        self.assertTrue(a.select_appearance(characters.ORIGINAL))
        a.job[1].result(timeout=5)
        a.finish()
        a.ready.stop()
        a.begin()
        a.key = 'custom-pack@1.0.0'
        p.move(520, 300)
        start_x = p.x()
        with patch('wander.available', return_value=[area]), \
                patch.object(clips.wander, '_pointer_close', return_value=False):
            self.assertTrue(clips.wander.can_start(p, clips))
            a.timer.stop()
            clips.wander.next_at = clips.wander.clock() - 1.0
            a.slot = -1
            a.tick()
            self.assertTrue(clips.run.wandering, 'Custom outfit failed to start autonomous walking')
            QTest.qWait(700)
            self.assertNotEqual(p.x(), start_x, 'Custom outfit did not move horizontally during live wander')
            self.assertEqual(p.y(), 300)
            clips.cancel()

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_pang_wander_preserves_60fps_timer_and_gaze_weight_short_circuits(self):
        area = QRect(0, 25, 1440, 875)
        p, a = self.pet, self.idle
        clips = a.actions
        # 1) Far from next walk -> gaze_weight must not enumerate screens via available().
        clips.wander.next_at = clips.wander.clock() + 60.0
        with patch('wander.available', side_effect=AssertionError('must not query screens')) as avail:
            self.assertEqual(clips.wander.gaze_weight(p, clips), 1.0)
            avail.assert_not_called()
        # 2) Pang starting autonomous walk inside Idle.tick() keeps 60 fps (~17ms) timer intact.
        self.assertTrue(a.select_appearance(characters.PANG))
        p.move(520, 300)
        with patch('wander.available', return_value=[area]), \
                patch.object(clips.wander, '_pointer_close', return_value=False):
            a.timer.stop()
            clips.wander.next_at = clips.wander.clock() - 1.0
            a.slot = -1
            a.tick()
            self.assertTrue(clips.run.wandering)
            self.assertTrue(a.timer.isActive())
            self.assertLessEqual(a.timer.interval(), 20)
            clips.cancel()
