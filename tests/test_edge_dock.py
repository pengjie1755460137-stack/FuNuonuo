"""Tests for screen-edge docking, peek-on-hover, persistence, and gestures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from edge_dock import dock_transform, edge_x, pull_threshold, snap_edge
from funuonuo import Pet
from idle import CACHE
from preferences import home, load_settings


class EdgeGeometryTests(unittest.TestCase):
    def test_snap_edge_and_home_exclusion(self):
        area = QRect(0, 30, 1512, 860)
        size = QSize(184, 200)
        self.assertEqual(snap_edge(QPoint(0, 200), size, area), 'left')
        self.assertEqual(snap_edge(QPoint(8, 200), size, area), 'left')
        self.assertIsNone(snap_edge(QPoint(9, 200), size, area))
        self.assertEqual(snap_edge(QPoint(1512 - 184, 200), size, area), 'right')
        self.assertEqual(snap_edge(QPoint(1512 - 184 - 8, 200), size, area), 'right')
        self.assertIsNone(snap_edge(QPoint(1512 - 184 - 9, 200), size, area))
        # home() keeps a 20px gap so it must never auto-snap
        self.assertIsNone(snap_edge(home(size, area), size, area))

    def test_dock_transform_preserves_chirality_and_differs_on_peek(self):
        tl0 = dock_transform(184, 200, 'left', 1., 0.)
        tl1 = dock_transform(184, 200, 'left', 1., 1.)
        tr0 = dock_transform(184, 200, 'right', 1., 0.)
        tr1 = dock_transform(184, 200, 'right', 1., 1.)
        # Determinant stays positive (rotation + translation only, no mirroring!)
        for t in (tl0, tl1, tr0, tr1):
            self.assertGreater(t.determinant(), 0.99)
        self.assertGreater(tl1.m31(), tl0.m31())
        self.assertLess(tr1.m31(), tr0.m31())


@unittest.skipUnless((CACHE.parent / 'actions/actions.json').exists(), 'local assets required')
class EdgeDockWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'window-v2.json'
        self.area = QRect(0, 30, 1200, 760)
        self.p = p = Pet(idle_folder=CACHE, settings_path=self.path)
        self.addCleanup(p.hide)
        self.addCleanup(p.menu.hide)
        p.idle.frames = [QPixmap(str(CACHE / '000.webp'))] * 120
        p.show()
        p.idle.ready.stop()
        p.idle.begin()
        p.move(400, 300)

    def send(self, kind, local, button=Qt.LeftButton):
        p = self.p
        held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
        self.app.sendEvent(p, QMouseEvent(kind, local, p.mapToGlobal(local),
                           Qt.NoButton if kind == QEvent.MouseMove else button,
                           held, Qt.NoModifier))

    def test_auto_dock_both_edges_and_disable_switch(self):
        p = self.p
        area = self.app.primaryScreen().availableGeometry()
        # Right edge auto-dock
        p.move(area.right() - p.width() - 30, 260)
        c = p.rect().center()
        self.send(QEvent.MouseButtonPress, c)
        self.send(QEvent.MouseMove, c + QPoint(35, 0))
        self.send(QEvent.MouseButtonRelease, c)
        self.assertEqual(p.dock.side, 'right')
        self.assertEqual(p.x(), edge_x('right', p.size(), area))
        # Left edge auto-dock after undocking
        p.undock_from_edge(animate=False)
        self.assertIsNone(p.dock.side)
        p.move(area.left() + 30, 260)
        self.send(QEvent.MouseButtonPress, c)
        self.send(QEvent.MouseMove, c + QPoint(-35, 0))
        self.send(QEvent.MouseButtonRelease, c)
        self.assertEqual(p.dock.side, 'left')
        self.assertEqual(p.x(), edge_x('left', p.size(), area))
        # Turning off edge_dock while docked automatically undocks cleanly.
        p.dock.dock('right', animate=False, peek=1.0)
        self.assertEqual(p.dock.side, 'right')
        p.settings.set_edge_dock(False)
        self.assertIsNone(p.dock.side)
        # Turning off edge_dock prevents auto-docking on release
        p.move(area.left() + 20, 260)
        self.send(QEvent.MouseButtonPress, c)
        self.send(QEvent.MouseMove, c + QPoint(-35, 0))
        self.send(QEvent.MouseButtonRelease, c)
        self.assertIsNone(p.dock.side)

    def test_menu_actions_settings_sync_and_persistence(self):
        p = self.p
        # Right-click menu no longer lists 边缘贴靠 separately.
        self.assertNotIn('边缘贴靠', [a.text() for a in p.menu.actions()])
        p.open_panel(1)
        self.addCleanup(p.panel.close)
        self.assertTrue(p.panel.edge_dock.isChecked())
        p.panel.dock_right_button.click()
        self.assertEqual(p.dock.side, 'right')
        self.assertTrue(p.panel.dock_right_button.isChecked())
        self.assertEqual(p.panel.status.text(), '贴边嵌入')
        extras = {}
        load_settings(self.path, extras)
        self.assertTrue(extras['edge_dock'])
        self.assertEqual(extras['dock'], 'right')
        # Re-open fresh instance restores docked state tucked at peek=0.0
        second = Pet(idle_folder=CACHE, settings_path=self.path)
        self.addCleanup(second.hide)
        second.idle.frames = [QPixmap(str(CACHE / '000.webp'))] * 120
        second.show()
        self.assertEqual(second.dock.side, 'right')
        self.assertEqual(second.dock.peek, 0.0)
        # Clicking active chip returns inside desktop
        p.panel.dock_right_button.click()
        self.assertIsNone(p.dock.side)
        self.assertFalse(p.panel.dock_right_button.isChecked())
        # Toggle off disables quick chips and persists
        p.panel.edge_dock.click()
        self.assertFalse(p.panel.dock_left_button.isEnabled())
        self.assertFalse(p.panel.dock_right_button.isEnabled())
        extras2 = {}
        load_settings(self.path, extras2)
        self.assertFalse(extras2['edge_dock'])
        self.assertIsNone(extras2['dock'])

    def test_hover_peek_and_dwell_tuck_and_passthrough(self):
        p = self.p
        p.dock.dock('right', animate=False, peek=0.0)
        # Cursor approaches right edge proximity
        near = QPoint(p.x() + p.width() - 40, p.y() + p.height() // 2)
        p.dock.update_cursor(near)
        self.assertEqual(p.dock.target_peek, 1.0)
        # Leaving proximity starts dwell before tucking back
        far = QPoint(p.x() - 400, p.y() + p.height() // 2)
        p.dock.update_cursor(far)
        self.assertTrue(p.dock.dwell.isActive())
        p.dock.tuck()
        self.assertEqual(p.dock.target_peek, 0.0)
        # Passthrough forces tucked
        p.dock.update_cursor(near)
        self.assertEqual(p.dock.target_peek, 1.0)
        with patch.object(p, 'can_hide', return_value=True):
            p.settings.set_through(True)
            p.dock.update_cursor(near)
            self.assertEqual(p.dock.target_peek, 0.0)

    def test_click_vertical_slide_and_inward_detach(self):
        p = self.p
        p.dock.dock('right', animate=False, peek=1.0)
        # Hit test on tilted peeking head succeeds, far transparent corner fails
        hit_pt = QPoint(round(p.width() * 0.78), round(p.height() * 0.48))
        miss_pt = QPoint(4, 4)
        self.assertTrue(p.pointer.hit(hit_pt))
        self.assertFalse(p.pointer.hit(miss_pt))
        # Left click bounces + plays voice while staying docked
        self.send(QEvent.MouseButtonPress, hit_pt)
        self.send(QEvent.MouseButtonRelease, hit_pt)
        self.assertEqual(p.dock.side, 'right')
        self.assertEqual(p.feedback.state, 'tap')
        self.assertEqual(p.voice.count, 1)
        # Vertical drag slides along right edge without detaching
        start_x, start_y = p.x(), p.y()
        self.send(QEvent.MouseButtonPress, hit_pt)
        self.send(QEvent.MouseMove, hit_pt + QPoint(0, 48))
        self.send(QEvent.MouseButtonRelease, hit_pt + QPoint(0, 48))
        self.assertEqual(p.dock.side, 'right')
        self.assertEqual(p.x(), start_x)
        self.assertEqual(p.y(), start_y + 48)
        # Inward drag past threshold detaches smoothly and enters lift
        pull = pull_threshold(p.width()) + 12
        self.send(QEvent.MouseButtonPress, hit_pt)
        self.send(QEvent.MouseMove, hit_pt - QPoint(pull, 0))
        self.assertIsNone(p.dock.side)
        self.assertEqual(p.feedback.state, 'lift')
        self.send(QEvent.MouseButtonRelease, hit_pt - QPoint(pull, 0))

    def test_resize_reset_manual_action_and_spontaneous_defer(self):
        p = self.p
        area = self.app.primaryScreen().availableGeometry()
        p.dock.dock('left', animate=False, peek=0.0)
        # Spontaneous action defers while docked
        clips = p.idle.actions
        clips.due = 0
        clips.picture(10)
        self.assertIsNone(clips.active)
        # Resize keeps left edge flush
        p.settings.resize_to(125)
        self.assertEqual(p.dock.side, 'left')
        self.assertEqual(p.x(), area.x())
        # Manual action undocks cleanly
        self.assertTrue(clips.manual_play('A02'))
        self.assertIsNone(p.dock.side)
        # Reset undocks
        p.dock.dock('right', animate=False, peek=0.0)
        p.reset_position()
        self.assertIsNone(p.dock.side)

    def test_vertical_lift_at_wall_keeps_looping_until_release(self):
        p = self.p
        area = self.app.primaryScreen().availableGeometry()
        p.move(area.right() - p.width() - 4, 260)
        c = p.rect().center()
        self.send(QEvent.MouseButtonPress, c)
        self.send(QEvent.MouseMove, c + QPoint(8, -28))
        self.assertEqual(p.idle.actions.active, 'A03a')
        # Advancing past A03a enters looping A03b and never stops while held
        p.idle.actions.picture(20)
        self.assertEqual(p.idle.actions.active, 'A03b')
        p.idle.actions.picture(80)
        self.assertEqual(p.idle.actions.active, 'A03b')
        self.send(QEvent.MouseButtonRelease, c + QPoint(8, -28))
        self.assertIsNone(p.idle.actions.active)
        self.assertEqual(p.dock.side, 'right')


if __name__ == '__main__':
    unittest.main()
