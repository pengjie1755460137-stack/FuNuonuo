import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

import characters
from characters import NUONUO, ORIGINAL, PANG
from funuonuo import Pet
from idle import CACHE
from snapshots import atomic_json, snapshot


class CharacterPreferences(unittest.TestCase):
    def test_appearance_preferences_and_legacy_character_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'wardrobe'
            self.assertEqual(characters.appearance(root), ORIGINAL)
            for value in (None, [], {}, {NUONUO: 'unknown'}, {NUONUO: [PANG]}):
                atomic_json(root/'appearance.json', value)
                self.assertEqual(characters.appearance(root), ORIGINAL)
            characters.remember_appearance(root, PANG)
            self.assertEqual(characters.appearance(root), PANG)
            # Legacy profiles that previously saved a removed character fall back cleanly to FuNuonuo.
            for value in (None, [], {}, {'id': 'unknown'}, {'id': 'phoebe'}, {'id': ['phoebe']}):
                atomic_json(root/'character.json', value)
                self.assertEqual(characters.current(root), NUONUO)
            self.assertEqual(snapshot(Path(tmp))['wardrobe/appearance.json'], {NUONUO: PANG})
            self.assertFalse((root/'selection.json').exists())


@unittest.skipUnless((CACHE/'000.webp').exists(), 'local idle art required')
class CharacterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pet = self.create()
        self.idle = self.pet.idle
        self.idle.frames = [QPixmap(str(CACHE/'000.webp'))]*120
        self.pet.show()
        self.idle.ready.stop()
        self.idle.begin()

    def create(self):
        obj = Pet(idle_folder=CACHE, resource_root=self.root)
        self.addCleanup(obj.hide)
        return obj

    def test_settings_at_launch_only_decode_after_worker_signals(self):
        p = self.pet
        with patch.object(self.idle, 'job', ('load', None)):
            p.open_panel(2)
            self.addCleanup(p.panel.close)
            self.assertFalse(hasattr(p.panel, 'character_buttons'))
            self.assertFalse(p.panel.library.loaded)
            self.assertNotIn('pang', vars(self.idle))
            self.assertFalse(p.panel.look_buttons[PANG].isEnabled())
            self.assertFalse(self.idle.select_appearance(PANG))
        self.idle.changed.emit()
        self.assertTrue(p.panel.library.loaded)
        self.assertTrue(p.panel.look_buttons[PANG].isEnabled())

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_pang_switch_actions_and_restart(self):
        p, a = self.pet, self.idle
        self.assertTrue(a.actions.manual_play('R02'))
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        self.assertFalse(hasattr(p.panel, 'character_buttons'))
        p.panel.look_buttons[PANG].click()
        self.assertTrue(a.is_nuonuo and not a.uses_outfit and a.is_pang)
        self.assertEqual(a.appearance, PANG)
        self.assertIs(a.still, a.pang)
        self.assertIsNotNone(a.plush)
        self.assertTrue(a.timer.isActive())
        self.assertFalse(a.actions.active or a.actions.run.gait or a.frames)
        self.assertTrue(p.motion_menu.menuAction().isVisible())
        self.assertFalse(p.panel.run_row.isHidden())
        self.assertFalse(p.panel.section_button.isVisible())
        self.assertTrue(p.panel.library.isVisible())
        self.assertEqual(p.panel.library.loaded_look, PANG)
        self.assertTrue(a.actions.manual_play('A02'))
        self.assertEqual(a.actions.active, 'A02')
        self.assertTrue(a.actions.pet_head())
        self.assertEqual(a.actions.active, 'A10')
        self.assertTrue(a.actions.manual_play('R02'))
        self.assertIsNotNone(a.actions.run.gait)
        a.actions.cancel()
        a.preview()
        a.enable(False)
        a.select('bad')
        self.assertFalse(a.previewing or a.job or (self.root/'selection.json').exists())
        other = self.create()
        other.show()
        self.assertIs(other.idle.still, other.idle.pang)
        self.assertTrue(other.idle.timer.isActive() and other.idle.plush is not None)
        self.assertFalse(other.idle.job or other.idle.frames)
        self.assertTrue(other.idle.select_appearance(ORIGINAL))
        self.assertIsNone(other.idle.plush)
        self.assertEqual(characters.appearance(self.root), ORIGINAL)
        other.idle.job[1].result(timeout=5)
        other.idle.finish()
        self.assertEqual(len(other.idle.frames), 120)

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_pang_anchor_and_disabled_outfit_restored(self):
        a = self.idle
        a.enable(False)
        prefs = (self.root/'selection.json').read_bytes()
        self.assertTrue(a.select_appearance(PANG))
        pic = a.still.toImage()
        self.assertEqual(pic.size().toTuple(), (736, 800))
        self.assertGreaterEqual(pic.pixelColor(368, 400).alpha(), 250)
        for xy in [(368, 8), (30, 440), (720, 476), (502, 760)]:
            self.assertEqual(pic.pixelColor(*xy).alpha(), 0)
        for x in (265, 472):
            foot = max(y for y in range(pic.height()) if pic.pixelColor(x, y).alpha() > 127)
            self.assertLessEqual(abs(foot - 741), 3)
        live = self.pet.picture.toImage()
        self.assertEqual(live.size().toTuple(), (368, 400))
        for x in (132, 236):
            foot = max(y for y in range(live.height()) if live.pixelColor(x, y).alpha() > 127)
            self.assertLessEqual(abs(foot - 370), 2)
        self.assertTrue(a.select_appearance(ORIGINAL))
        self.assertFalse(a.enabled or a.frames or a.job)
        self.assertIs(self.pet.picture, a.original)
        self.assertEqual((self.root/'selection.json').read_bytes(), prefs)

    def test_missing_pang_art_never_replaces_the_original(self):
        with patch.object(characters, 'PANG_ART', self.root/'absent.png'):
            characters.remember_appearance(self.root, PANG)
            self.assertTrue(self.create().idle.uses_outfit)
            self.assertFalse(self.idle.select_appearance(PANG))
            self.assertTrue(self.idle.uses_outfit and self.idle.timer.isActive())

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_cold_switch_from_pang_waits_for_first_loop_before_loading_icons(self):
        characters.remember_appearance(self.root, PANG)
        p = self.create()
        p.show()
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        self.assertEqual(p.panel.library.loaded_look, PANG)
        p.panel.look_buttons[ORIGINAL].click()
        a = p.idle
        self.assertIsNotNone(a.job)
        self.assertEqual(p.panel.library.loaded_look, PANG)
        a.job[1].result(timeout=5)
        a.finish()
        self.assertEqual(p.panel.library.loaded_look, ORIGINAL)
        self.assertTrue(all(not c.icon().isNull() for c in p.panel.library.clips.values()))

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_right_click_outfit_submenu_switches_looks_directly(self):
        p, a = self.pet, self.idle
        top_texts = [act.text() for act in p.menu.actions() if act.text()]
        self.assertIn('皮肤', top_texts)
        self.assertIn('配饰', top_texts)
        self.assertNotIn('装扮', top_texts)
        self.assertNotIn('皮肤与动作…', top_texts)
        p.sync_outfit_menu()
        self.assertEqual(set(p.outfit_items), {'original', PANG})
        self.assertTrue(p.outfit_items['original'].isChecked())
        self.assertFalse(p.outfit_items[PANG].isChecked())
        p.outfit_items[PANG].trigger()
        self.assertTrue(a.is_pang)
        self.assertTrue(p.outfit_items[PANG].isChecked())
        self.assertEqual(characters.appearance(self.root), PANG)
        p.outfit_items['original'].trigger()
        self.assertTrue(a.uses_outfit)
        a.job[1].result(timeout=5)
        a.finish()
        self.assertTrue(p.outfit_items['original'].isChecked())

    def test_outfit_menu_does_not_decode_pang_on_cold_launch(self):
        p = self.create()
        p.sync_outfit_menu()
        self.assertNotIn('pang', vars(p.idle))
