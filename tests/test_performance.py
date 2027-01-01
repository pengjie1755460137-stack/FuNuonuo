import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from funuonuo import Pet
from idle import CACHE
from performance import Performance, rate
from snapshots import snapshot, restore_settings, read_json


class PerformanceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.path = self.home/'performance.json'
        self.pet = Pet(idle_folder=CACHE, settings_path=self.home/'window.json')
        self.addCleanup(self.pet.hide)
        self.perf = self.pet.performance

    def test_modes(self):
        for source in ('ac', 'battery', 'unknown'):
            self.assertEqual(rate('quality', source, 24), 24)
            self.assertEqual(rate('eco', source, 24), 12)
            self.assertEqual(rate('auto', source, 24, True), 24)
            self.assertEqual(rate('auto', source, 24), 12 if source == 'battery' else 24)
            self.assertEqual(rate('eco', source, 8), 8)

    def test_power_wake_and_hide(self):
        with patch('performance.power', return_value='battery') as power:
            self.pet.show()
            self.assertTrue(self.perf.poll.isActive())
            self.assertEqual(self.perf.target(24), 12)
            self.pet.feedback.enter('tap')
            self.assertEqual(self.perf.target(24), 24)
            self.pet.feedback.enter('idle')
            power.return_value = 'ac'
            self.pet.settings.last -= 60
            self.pet.settings.check_wake()
            self.assertEqual(self.perf.target(24), 24)
            self.pet.hide()
            self.assertFalse(self.perf.poll.isActive())
            self.perf.choose('eco')
            self.pet.show()
            self.assertFalse(self.perf.poll.isActive())

    def test_corrupt(self):
        for data in ('[]','null','bad','{"mode": []}','{"mode":"other"}','['*2000):
            self.path.write_text(data)
            self.assertEqual(Performance(self.pet, self.path).mode, 'auto')

    def test_backup(self):
        self.perf.choose('eco')
        values = snapshot(self.home)
        self.perf.choose('quality')
        restore_settings(self.home, values)
        self.assertEqual(Performance(self.pet, self.path).mode, 'eco')
        self.assertEqual(read_json(self.path), {'mode':'eco'})

    def test_failed_save(self):
        with patch('performance.atomic_json', side_effect=OSError):
            self.perf.choose('eco')
        self.assertFalse(self.perf.saved)
        self.assertEqual(self.perf.mode, 'eco')

    def test_monitor(self):
        self.pet.open_panel(4)
        ui = self.pet.panel
        self.addCleanup(ui.close)
        self.assertFalse(ui.sampler.isActive())
        ui.monitor.click()
        ui.sample()
        self.assertTrue(ui.export.isEnabled())
        self.assertNotIn('/', json.dumps(ui.report))
        self.assertNotIn('path', ui.report)
        ui.tabs.button(0).click()
        self.assertFalse(ui.sampler.isActive())
        self.assertFalse(ui.export.isEnabled())

    def test_proc_api_and_pointer_cache(self):
        from performance import proc_api, resident
        import sys
        if sys.platform == 'darwin':
            self.assertIs(proc_api(), proc_api())
            self.assertIsNotNone(resident())
        self.pet.show()
        pf = self.pet.pointer
        self.assertTrue(pf.hit(self.pet.rect().center()) in (True, False))
        self.assertIsNotNone(pf._hit_cache[0])
        pf.stop()
        self.assertEqual(pf._hit_cache, (None, None))
        self.assertIsNone(pf._last_state)

    def test_active_actions_stay_full_rate_on_battery(self):
        with patch('performance.power', return_value='battery'):
            self.pet.show()
            self.assertEqual(self.perf.mode, 'auto')
            self.assertEqual(self.perf.source, 'battery')
            # Pure idle breathes at 12fps on battery.
            self.assertEqual(self.perf.target(24), 12)
            # Active clip keeps full 24fps even after TAP feedback returns to idle.
            self.pet.idle.actions.active = 'A08'
            self.assertEqual(self.perf.target(24), 24)
            self.pet.idle.actions.active = 'E03'
            self.assertEqual(self.perf.target(24), 24)
            self.pet.idle.actions.active = None
            self.assertEqual(self.perf.target(24), 12)
            # Drag run gait stays full rate on battery.
            self.pet.idle.actions.run.gait = object()
            self.assertEqual(self.perf.target(24), 24)
            self.pet.idle.actions.run.gait = None
            # Pang snacking stays full 24fps on battery.
            self.pet.idle.plush_eating = True
            self.assertEqual(self.perf.target(24), 24)
            # Explicit eco mode still caps at 12fps.
            self.perf.choose('eco')
            self.assertEqual(self.perf.target(24), 12)
            self.pet.idle.plush_eating = False

    def test_hidden_panel_and_outfit_menu_avoid_disk_scans_on_idle_changed(self):
        p = self.pet
        p.show()
        if p.idle.job:
            p.idle.job[1].result(timeout=10)
            p.idle.finish()
        p.idle.ready.stop()
        p.idle.begin()
        p.open_panel(0)
        self.addCleanup(p.panel.close)
        p.panel.close()
        with patch.object(p.idle.library, 'storage', wraps=p.idle.library.storage) as st, \
                patch.object(p.idle.library, 'choices', wraps=p.idle.library.choices) as ch:
            for _ in range(5):
                p.idle.changed.emit()
            self.assertEqual(st.call_count, 0)
            self.assertEqual(ch.call_count, 0)
        # Showing WardrobePanel refreshes storage once and caches immutable built-in size.
        p.open_panel(2)
        p.panel.section_button.click()
        self.assertIn('内置动画', p.panel.resources.storage.text())
        self.assertIsNotNone(p.idle.library._inner_size)
