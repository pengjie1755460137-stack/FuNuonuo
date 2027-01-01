import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt, QEvent, QPoint
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication

from funuonuo import Pet
from idle import CACHE
from run_motion import Gait, MAX_HZ, advance, speed_for
from run_rig import Rig, cadence, stride, foot, ground, stance, wheel_foot
from preferences import read_settings


class TrajectoryTests(unittest.TestCase):
    def test_speed_inverse_and_cap(self):
        for i in range(11):
            u = i / 10
            self.assertAlmostEqual(speed_for(stride(u)*cadence(u)), u)
            self.assertAlmostEqual(advance(.25, stride(u)*.05, u, u, .1), .30)
        self.assertEqual(speed_for(1e6), 1.)
        self.assertLessEqual(advance(0., 1e6, 1., 1., .01), MAX_HZ*.01)
        self.assertLessEqual(advance(0., 1e6, 1., 1., .5), .22)

    def test_sprint_ground_contact_including_coalesced_moves(self):
        for speed in (300, 500, 750, 900):
            g = Gait(1, 0.)
            contacts = 0
            for n in range(1, 241):
                dx = round(speed*n/120)-round(speed*(n-1)/120)
                g.move(dx, 160, n/120)
                if n % 2:
                    continue
                old, rate, reach = g.phase, g.speed, g.reach
                distance = g.distance
                g.step(n/120)
                if n<60:
                    continue
                for offset in (0, .5):
                    a, b = (old+offset)%1, (g.phase+offset)%1
                    if a < stance(rate)/reach and a < b < stance(g.speed)/g.reach:
                        x0, _, roll0 = foot(a, rate, reach)
                        x1, _, roll1 = foot(b, g.speed, g.reach)
                        moved = x1-ground(roll1)[1] - x0+ground(roll0)[1]
                        self.assertLess(abs(moved-distance)*160/1512, .1)
                        contacts += 1
            self.assertGreater(contacts, 10)

    def test_wheel_orbit_and_cadence(self):
        for u in (0., .5, 1.):
            self.assertGreater(wheel_foot(.05, u)[0], wheel_foot(0, u)[0])
            self.assertAlmostEqual(wheel_foot(.25, u)[2], -90)
            self.assertAlmostEqual(wheel_foot(.75, u)[2], 90)
            self.assertAlmostEqual(abs(wheel_foot(.5, u)[2]), 180)
            for a,b in zip(wheel_foot(0,u), wheel_foot(1,u)):
                self.assertAlmostEqual(a,b)
        g = Gait(-1, 0., True)
        for n in range(1, 50):
            g.move(-1, 160, n/48)
            g.step(n/48)
        self.assertTrue(g.whirlwind)
        self.assertEqual(g.state, 'run')
        # Whirlwind keeps advancing smoothly on intermediate moving ticks even with zero distance.
        before_phase = g.phase
        g.step(50/48)
        self.assertNotEqual(g.phase, before_phase)
        seq = []
        for n in range(51, 99):
            g.move(12, 160, n/48)
            g.step(n/48)
            seq.append((g.state, g.yaw))
        self.assertIn(('brake', -1), seq)
        self.assertIn(('turn', 0), seq)
        self.assertEqual(seq[-1], ('run', 1))
        g.release()
        g.step(99/48)
        self.assertEqual(g.state, 'brake')
        for n in range(100, 121):
            g.step(n/48)
        self.assertEqual((g.state, g.yaw, g.drive), ('idle', 0, 0))
        stopped_phase = g.phase
        g.step(122/48)
        self.assertEqual(g.phase, stopped_phase)

    def test_turn_must_plant_then_pass_through_front(self):
        for fps in (12, 48):
            g = Gait(-1, 0.)
            for n in range(1, fps):
                g.move(-10, 160, n/fps)
                g.step(n/fps)
            self.assertEqual((g.yaw, g.drive), (-1, 1))
            for dx in [2, -2]*20:
                g.move(dx, 160, 1.)
            self.assertEqual(g.direction, -1)
            sequence = []
            for n in range(fps, 2*fps):
                g.move(12, 160, n/fps)
                g.step(n/fps)
                sequence.append((g.yaw, g.drive))
                if abs(g.yaw) != 1.:
                    self.assertEqual(g.drive, 0.)
            self.assertIn((-1., 0.), sequence)
            self.assertIn((0., 0.), sequence)
            self.assertEqual(sequence[-1], (1., 1.))

    def test_pause_restart_brake_and_rapid_reversals(self):
        g = Gait(1, 0.)
        for i in range(1, 60):
            g.move(5, 200, i/50)
            g.step(i/50)
        g.step(1.28)
        self.assertEqual(g.state, 'run')
        for i in range(65, 90):
            g.step(i/50)
        self.assertEqual((g.state, g.drive, g.yaw), ('hold', 0, 1))
        for i in range(90, 110):
            g.move(4, 200, i/50)
            g.step(i/50)
        self.assertEqual(g.state, 'run')
        for i in range(110, 140):
            g.move(20 if i%2 else -20, 200, i/50)
            g.step(i/50)
        g.release()
        for i in range(140, 156):
            g.step(i/50)
        self.assertEqual((g.state, g.yaw, g.drive), ('idle', 0, 0))

    def test_release_in_flight_and_during_pivot(self):
        for stop in range(1, 100):
            g = Gait(1, 0.)
            for i in range(1, stop+1):
                g.move(10 if i < 40 else -10, 160, i/48)
                g.step(i/48)
            g.release()
            for i in range(stop+1, stop+16):
                g.step(i/48)
            self.assertEqual(g.state, 'idle')


@unittest.skipUnless((CACHE.parent/'run/left.json').exists(), 'run artwork required')
class WindowRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'window.json'
        self.p = p = Pet(idle_folder=CACHE, settings_path=self.path)
        self.addCleanup(p.hide)
        self.addCleanup(p.menu.hide)
        self.clips = p.idle.actions
        self.runner = self.clips.run
        p.idle.frames = [QPixmap(str(CACHE/'000.webp'))]*120
        p.show()
        p.move(300, 230)
        p.idle.ready.stop()
        p.idle.begin()

    def send(self, kind, dx=0, dy=0, button=Qt.LeftButton):
        p = self.p
        pos = p.rect().center()+QPoint(dx,dy)
        held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
        self.app.sendEvent(p, QMouseEvent(kind, pos, p.mapToGlobal(pos),
                           Qt.NoButton if kind == QEvent.MouseMove else button,
                           held, Qt.NoModifier))

    def drag(self, x=30, y=0):
        self.send(QEvent.MouseButtonPress)
        self.send(QEvent.MouseMove, x, y)

    def test_direction_lock_release_click_and_save(self):
        self.clips.play('I05')
        self.drag(-24, -24)
        self.assertFalse(self.clips.active)
        self.assertEqual(self.runner.gait.direction, -1)
        self.assertFalse(self.clips.manual_play('A02'))
        self.send(QEvent.MouseMove, 0, 120)
        self.assertTrue(self.runner.gait)
        dest = self.p.pos()
        self.send(QEvent.MouseButtonRelease)
        self.assertEqual(read_settings(self.path)[2], dest)
        self.assertFalse(self.runner.gait.held)
        self.assertEqual(self.p.voice.count, 0)
        self.send(QEvent.MouseButtonPress)
        self.send(QEvent.MouseButtonRelease)
        self.assertIsNone(self.runner.gait)
        from actions import CLICK_NORMAL
        self.assertIn(self.clips.active, CLICK_NORMAL)
        self.assertEqual(self.p.voice.count, 1)
        self.drag(20, 31)
        self.send(QEvent.MouseMove, -110, 0)
        self.assertIsNone(self.runner.gait)
        self.assertEqual((self.clips.active, self.p.voice.count), ('A03a', 0))

    def test_manual_runs_turn_stop_and_do_not_change_preference_or_position(self):
        p = self.p
        p.settings.set_locked(True)
        for key, wheel, fps in [('R01', False, 48), ('R02', True, 12)]:
            p.settings.set_whirlwind(not wheel)
            config = self.path.read_bytes()
            pos = p.pos()
            with patch('run_motion.time.monotonic', return_value=10.) as clock:
                p.idle.actions.manual_play(key)
                self.assertTrue(self.clips.manual)
                self.assertEqual(self.runner.gait.whirlwind, wheel)
                poses = set()
                for i in range(1, fps*5):
                    clock.return_value = 10+i/fps
                    p.idle.tick()
                    if not self.runner.gait:
                        break
                    g = self.runner.gait
                    poses.add((g.state,g.yaw))
                    self.assertEqual(pos, p.pos())
                    self.assertIsNone(p.offset)
                self.assertTrue({('run',1),('turn',0),('run',-1)} <= poses)
                self.assertIsNone(self.clips.active)
                self.assertIsNone(self.runner.gait)
                self.assertIsNone(self.runner.demo_start)
                self.assertTrue(p.idle.timer.isActive())
            self.assertIsNone(p.panel)
            self.assertEqual(p.voice.count, 0)
            self.assertEqual(p.settings.whirlwind, not wheel)
            self.assertEqual(self.path.read_bytes(), config)

    def test_real_drag_replaces_manual_run_with_saved_style(self):
        self.assertTrue(self.clips.manual_play('R02'))
        self.assertEqual(self.runner.rate(), 60)
        self.drag()
        self.assertFalse(self.runner.gait.whirlwind)
        self.assertIsNone(self.runner.demo_start)
        self.assertIsNone(self.clips.active)
        self.assertFalse(self.clips.manual_play('R02'))
        self.send(QEvent.MouseButtonRelease)
        self.p.settings.set_whirlwind(True)
        self.assertTrue(self.clips.manual_play('R01'))
        self.drag()
        self.assertTrue(self.runner.gait.whirlwind)
        self.assertIsNone(self.runner.demo_start)
        self.assertIsNone(self.clips.active)
        self.send(QEvent.MouseButtonRelease)
        self.assertTrue(self.clips.manual_play('R02'))
        self.drag(0, -30)
        self.assertIsNone(self.runner.gait)
        self.assertEqual(self.clips.active, 'A03a')
        self.send(QEvent.MouseButtonRelease)
        self.p.settings.set_whirlwind(False)

    def test_missing_run_art_keeps_idle_playable(self):
        with patch('run_motion.Rig', side_effect=OSError):
            self.assertFalse(self.clips.manual_play('R01'))
        self.assertIsNone(self.runner.gait)
        self.assertTrue(self.clips.manual_play('A02'))

    def test_wheel_frame_closes_and_differs_from_normal(self):
        from run_rig import clear_wheel_cache, img
        rig = Rig(CACHE.parent/'run', True)
        w0 = rig.frame(0., .8, 400, 1., 0., 0., True, 1., True)
        w1 = rig.frame(1., .8, 400, 1., 0., 0., True, 1., True)
        plain = rig.frame(0., .8, 400, 1., 0., 0., True, 1., False)
        scratch = img(round(400 * .92), 400)
        reused = rig.render_into(scratch, 0., .8, 1., 0., 0., True, 1., False)
        self.assertEqual(w0, w1)
        self.assertNotEqual(w0, plain)
        self.assertEqual(reused, plain)
        clear_wheel_cache()
        self.assertEqual(rig.frame(0., .8, 400, 1., 0., 0., True, 1., True), w0)
        self.runner._scratch = scratch
        self.runner.turn_hashes = ['dummy']
        self.runner.gait = None
        self.runner.trim()
        self.assertIsNone(self.runner._scratch)
        self.assertIsNone(self.runner.turn_hashes)

    def test_slow_walk_posture_upright_and_rigid_head_neck_coupling(self):
        from run_rig import _body_kinematics
        # Hold and slow strolling stay upright (positive pitch, no forward hunch).
        hold = _body_kinematics(0.5, 0.0, 0.0, 0.0, 0.0, 1.0, False)
        self.assertGreater(hold['pitch'], 2.5)
        self.assertAlmostEqual(hold['walk_w'], 1.0, places=6)
        for u in (0.04, 0.10, 0.22):
            dx_vals, dy_vals = [], []
            for k in range(24):
                kin = _body_kinematics(k / 24.0, u, 1.0, 0.0, 0.0, 1.0, False)
                self.assertGreater(kin['pitch'], 0.0, (u, k, kin['pitch']))
                self.assertLess(abs(kin['head_angle'] - kin['torso_ang']), 1.0)
                dx_vals.append(kin['head_pivot'].x() - kin['neck_world'].x())
                dy_vals.append(kin['head_pivot'].y() - kin['neck_world'].y())
            # Zero phase drift between head pivot and rotated torso neck across the entire cycle.
            self.assertLess(max(dx_vals) - min(dx_vals), 1e-6, (u, dx_vals))
            self.assertLess(max(dy_vals) - min(dy_vals), 1e-6, (u, dy_vals))
        # Dip during start/brake must move head and torso rigidly together.
        k0 = _body_kinematics(0.5, 0.10, 0.5, 0.0, 0.0, 1.0, False)
        k1 = _body_kinematics(0.5, 0.10, 0.5, 1.0, 0.0, 1.0, False)
        self.assertAlmostEqual(k0['head_pivot'].y() - k0['neck_world'].y(),
                               k1['head_pivot'].y() - k1['neck_world'].y(), places=6)
        # Sprint and whirlwind smoothly blend out upright offset and close seamlessly on both sides.
        sprint = _body_kinematics(0.25, 0.85, 1.0, 0.0, 0.0, 1.0, False)
        whirl = _body_kinematics(0.25, 0.85, 1.0, 0.0, 0.0, 1.0, True)
        self.assertAlmostEqual(sprint['walk_w'], 0.0, places=6)
        self.assertAlmostEqual(whirl['walk_w'], 0.0, places=6)
        for right in (True, False):
            rig = Rig(CACHE.parent/'run', right)
            f0 = rig.frame(0.0, 0.10, 400, 1.0, 0.0, 0.0, True, 1.0, False)
            f1 = rig.frame(1.0, 0.10, 400, 1.0, 0.0, 0.0, True, 1.0, False)
            self.assertEqual(f0, f1)
            self.assertEqual(f0.pixelColor(0, 0).alpha(), 0)
            self.assertEqual(max(f0.pixelColor(x, 0).alpha() for x in range(f0.width())), 0)

    def test_whirlwind_keeps_spinning_when_held_still_and_turns_immediately_on_release(self):
        g = Gait(1, 0., True)
        for n in range(1, 20):
            g.move(10, 160, n / 60)
            g.step(n / 60)
        self.assertEqual((g.state, g.yaw), ('run', 1))
        # Holding stationary for 1.5s anywhere on screen must keep spinning (never 'hold').
        start_phase = g.phase
        for n in range(20, 110):
            g.step(n / 60)
            self.assertEqual(g.state, 'run')
            self.assertEqual(g.yaw, 1)
        self.assertNotEqual(g.phase, start_phase)
        # Releasing starts turning toward front IMMEDIATELY in parallel with brake (no pause).
        g.release()
        g.step(111 / 60)
        self.assertEqual(g.state, 'brake')
        self.assertLess(g.yaw, 1.0)
        self.assertGreater(g.yaw, 0.0)
        for n in range(112, 125):
            g.step(n / 60)
        self.assertEqual((g.state, g.yaw, g.drive), ('idle', 0, 0))

    def test_style_is_manual_persistent_and_isolated_per_drag(self):
        self.assertFalse(self.p.settings.whirlwind)
        self.p.open_panel(0)
        self.addCleanup(self.p.panel.close)
        buttons = self.p.panel.run_styles
        buttons.button(1).click()
        self.p.panel.close()
        saved = Pet(idle_folder=CACHE, settings_path=self.path)
        self.addCleanup(saved.hide)
        self.assertTrue(saved.settings.whirlwind)
        self.drag()
        self.assertTrue(self.runner.gait.whirlwind)
        self.p.settings.set_whirlwind(False)
        self.assertTrue(self.runner.gait.whirlwind)
        self.send(QEvent.MouseButtonRelease)
        self.drag()
        self.assertFalse(self.runner.gait.whirlwind)

    def test_directed_turns_have_distinct_midpoints(self):
        self.drag()
        g = self.runner.gait
        g.state, g.yaw = 'turn', 0.
        for d in (-1,1):
            g.turn_to = d
            self.assertIsNotNone(self.runner.turning_frame(g))
        self.assertNotEqual(self.runner.turns[5].toImage(), self.runner.turns[16].toImage())

    def test_wall_keeps_running_until_release_and_dock(self):
        p = self.p
        area = self.app.primaryScreen().availableGeometry()
        for wheel, side in ((True, 'right'), (False, 'left')):
            p.dock.undock(animate=False)
            p.settings.set_whirlwind(wheel)
            p.settings.set_edge_dock(True)
            if side == 'left':
                p.move(area.left() + 4, 190)
                dx = -24
            else:
                p.move(area.right() - p.width() - 4, 190)
                dx = 24
            with patch('run_motion.time.monotonic', return_value=10.) as clock:
                self.drag(dx, 0)
                g = self.runner.gait
                self.assertEqual(g.whirlwind, wheel)
                self.assertTrue(self.runner.at_wall())
                start_phase = g.phase
                for i in range(1, 25):
                    clock.return_value = 10. + i * 0.02
                    p.idle.tick()
                self.assertEqual(g.state, 'run')
                self.assertNotEqual(g.phase, start_phase)
                # Pulling back away from the wall reverses cleanly
                self.send(QEvent.MouseMove, -dx * 2, 0)
                self.assertEqual(g.direction, -1 if side == 'right' else 1)
                self.assertFalse(self.runner.at_wall())
                self.send(QEvent.MouseButtonRelease)
            p.dock.undock(animate=False)
            # Releasing at the wall stops running immediately and docks
            if side == 'left':
                p.move(area.left() + 4, 190)
            else:
                p.move(area.right() - p.width() - 4, 190)
            with patch('run_motion.time.monotonic', return_value=20.) as clock:
                self.drag(dx, 0)
                for i in range(1, 15):
                    clock.return_value = 20. + i * 0.02
                    p.idle.tick()
                self.assertEqual(self.runner.gait.state, 'run')
                self.send(QEvent.MouseButtonRelease)
                self.assertIsNone(self.runner.gait)
                self.assertEqual(p.dock.side, side)
        # Releasing at the wall with edge_dock disabled stops cleanly upright
        p.dock.undock(animate=False)
        p.settings.set_edge_dock(False)
        p.move(area.left(), 190)
        self.drag(-18, 0)
        self.assertTrue(self.runner.at_wall())
        self.send(QEvent.MouseButtonRelease)
        self.assertIsNone(p.dock.side)
        self.assertFalse(self.runner.gait.held)
        # Pausing in the middle of the screen still enters 'hold'
        p.move(area.center().x(), 190)
        self.drag(-18, 0)
        g = self.runner.gait
        self.assertFalse(self.runner.at_wall())
        for _ in range(4):
            g.step(g.last + .06)
        g.step(g.last + .12)
        self.assertEqual((g.distance, g.state), (0, 'hold'))
        self.send(QEvent.MouseButtonRelease)

    def test_stop_on_lock_through_menu_and_capture_loss(self):
        p = self.p
        self.drag()
        p.settings.set_locked(True)
        self.assertIsNone(self.runner.gait)
        origin = p.pos()
        self.drag()
        self.assertEqual(p.pos(), origin)
        self.send(QEvent.MouseButtonRelease)
        p.settings.set_locked(False)
        self.drag()
        self.send(QEvent.MouseButtonPress, -150, 0, Qt.RightButton)
        self.assertTrue(p.menu.isVisible())
        self.assertIsNone(self.runner.gait)
        p.menu.hide()
        for event in (QEvent.UngrabMouse, QEvent.WindowDeactivate):
            self.drag()
            self.assertIsNotNone(self.runner.gait)
            self.app.sendEvent(p, QEvent(event))
            self.assertIsNone(p.offset)
            self.assertIsNone(self.runner.gait)
        self.drag()
        with patch.object(p, 'can_hide', return_value=True):
            p.settings.set_through(True)
        self.assertIsNone(p.offset)
        self.assertIsNone(self.runner.gait)

    def test_absent_art_falls_back_to_lift(self):
        with patch('run_motion.Rig', side_effect=OSError):
            self.drag()
        self.assertEqual(self.clips.active, 'A03a')
        self.assertIsNone(self.runner.gait)

    def test_hide_and_disable(self):
        self.drag()
        self.p.idle.enable(False)
        self.assertIsNone(self.runner.gait)
        self.assertIsNone(self.p.offset)
        self.send(QEvent.MouseButtonRelease)
        self.assertEqual(self.p.feedback.state, 'idle')
        self.p.hide()
        self.assertFalse(self.p.idle.timer.isActive())
        self.assertIsNone(self.p.offset)


if __name__ == '__main__':
    unittest.main()
