import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication

import characters
from characters import NUONUO, ORIGINAL, PANG, PHOEBE
from funuonuo import Pet
from idle import CACHE
from snapshots import atomic_json, snapshot
from wardrobe import BUILTIN


class CharacterPreferences(unittest.TestCase):
    def test_appearance_is_independent_of_character_and_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'wardrobe'
            self.assertEqual(characters.appearance(root), ORIGINAL)
            for value in (None, [], {}, {NUONUO:'unknown'}, {NUONUO:[PANG]}):
                atomic_json(root/'appearance.json', value)
                self.assertEqual(characters.appearance(root), ORIGINAL)
            characters.remember_appearance(root, PANG)
            characters.remember(root, PHOEBE)
            self.assertEqual(characters.appearance(root), PANG)
            self.assertEqual(snapshot(Path(tmp)), {'wardrobe/character.json': {'id':PHOEBE},
                                                  'wardrobe/appearance.json': {NUONUO:PANG}})

    def test_unknown_or_malformed_selection_uses_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'wardrobe'
            for value in (None, [], {}, {'id':'unknown'}, {'id':['phoebe']}):
                atomic_json(root/'character.json', value)
                self.assertEqual(characters.current(root), NUONUO)
            characters.remember(root, PHOEBE)
            self.assertEqual(snapshot(Path(tmp)), {'wardrobe/character.json': {'id':PHOEBE}})
            self.assertFalse((root/'selection.json').exists())


@unittest.skipUnless(characters.SHEET.exists() and (CACHE/'000.webp').exists(),
                     'local character art required')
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

    def test_ink_mask_keeps_whites_and_gap_between_feet(self):
        pic = self.idle.phoebe.toImage()
        self.assertEqual(pic.size().toTuple(), (736,800))
        for xy in [(0,0),(368,25),(368,721),(729,444),(368,763)]:
            self.assertEqual(pic.pixelColor(*xy).alpha(),0,xy)
        for xy in [(358,102),(367,396),(375,539),(315,685),(416,684)]:
            self.assertEqual(pic.pixelColor(*xy).alpha(),255,xy)

    def test_switch_in_mid_run_and_relaunch(self):
        p,a = self.pet,self.idle
        self.assertTrue(a.actions.manual_play('R02'))
        p.voice.click(1000)
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        p.panel.character_buttons[PHOEBE].click()
        self.assertEqual(p.windowTitle(),'弗糯糯')
        self.assertEqual(a.character,PHOEBE)
        self.assertFalse(a.frames or a.actions.active or a.actions.run.gait)
        self.assertFalse(a.timer.isActive() or a.ready.isActive() or p.voice.count)
        self.assertFalse(p.motion_menu.menuAction().isVisible())
        self.assertTrue(p.panel.static_page.isVisible())
        self.assertFalse(p.panel.section_button.isVisible())
        self.assertFalse(a.actions.manual_play('A02'))
        self.assertFalse(a.actions.pet_head())
        for key in p.motion_items:
            p.motion_items[key].trigger()
            self.assertFalse(a.actions.active or a.actions.run.gait)
        other = self.create()
        other.show()
        self.assertEqual(other.idle.character, PHOEBE)
        self.assertEqual(other.picture.toImage(), p.picture.toImage())
        self.assertFalse(other.idle.job or other.idle.timer.isActive())
        self.assertFalse((self.root/'selection.json').exists())

    def test_no_tap_sound_or_lift_but_window_can_move(self):
        p = self.pet
        p.idle.select_character(PHOEBE)
        p.move(230,230)
        def mouse(kind, delta=QPoint()):
            point = p.rect().center()+delta
            down = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
            button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
            self.app.sendEvent(p, QMouseEvent(kind, point, p.mapToGlobal(point), button, down, Qt.NoModifier))
        self.assertTrue(p.pointer.hit(p.rect().center()))
        self.assertFalse(p.pointer.hit(QPoint(2,2)))
        for offset in (QPoint(),QPoint(54,0),QPoint(0,41)):
            pos = p.pos()
            mouse(QEvent.MouseButtonPress)
            mouse(QEvent.MouseMove, offset)
            self.assertEqual(p.feedback.state, 'idle')
            mouse(QEvent.MouseButtonRelease)
            self.assertEqual(p.pos(),pos+offset)
            self.assertEqual(p.feedback.state, 'idle')
            self.assertFalse(p.voice.count or self.idle.actions.run.gait)
            self.assertIs(p.picture, self.idle.phoebe)

    def test_outfit_and_disabled_idle_survive_hidden_character_switch(self):
        a=self.idle
        a.enable(False)
        saved=(self.root/'selection.json').read_bytes()
        self.pet.hide()
        a.select_character(PHOEBE)
        self.pet.show()
        a.enable(True)
        a.preview()
        a.select('other@1.0.0')
        self.assertFalse(a.job or a.previewing or a.timer.isActive())
        self.assertTrue(a.select_character(NUONUO))
        self.assertEqual(a.key,BUILTIN)
        self.assertFalse(a.enabled)
        self.assertIs(self.pet.picture,a.original)
        self.assertEqual((self.root/'selection.json').read_bytes(),saved)

    def test_missing_sprite_and_busy_job_do_not_displace_pet(self):
        a=self.idle
        with patch.object(characters, 'SHEET', self.root/'missing.jpg'):
            characters.remember(self.root,PHOEBE)
            self.assertEqual(self.create().idle.character,NUONUO)
            self.assertFalse(a.select_character(PHOEBE))
        with patch.object(a,'job',('load',None)):
            self.assertFalse(a.select_character(PHOEBE))
        self.assertTrue(a.is_nuonuo and a.timer.isActive())

    def test_settings_at_launch_only_decode_after_worker_signals(self):
        p = self.pet
        with patch.object(self.idle, 'job', ('load', None)):
            p.open_panel(2)
            self.addCleanup(p.panel.close)
            self.assertFalse(p.panel.library.loaded)
            self.assertNotIn('phoebe', vars(self.idle))
            self.assertNotIn('pang', vars(self.idle))
            self.assertFalse(p.panel.look_buttons[PANG].isEnabled())
            self.assertFalse(self.idle.select_appearance(PANG))
            self.assertFalse(p.panel.character_buttons[PHOEBE].isEnabled())
        self.idle.changed.emit()
        self.assertTrue(p.panel.library.loaded)
        self.assertFalse(p.panel.static_portrait.pixmap().isNull())
        self.assertTrue(p.panel.character_buttons[PHOEBE].isEnabled())

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_pang_stops_rig_and_survives_person_switch_and_restart(self):
        p,a = self.pet,self.idle
        self.assertTrue(a.actions.manual_play('R02'))
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        p.panel.look_buttons[PANG].click()
        self.assertEqual(set(p.panel.character_buttons), {NUONUO, PHOEBE})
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
        p.panel.character_buttons[PHOEBE].click()
        self.assertFalse(p.panel.look_row.isVisible())
        self.assertFalse(a.select_appearance(ORIGINAL))
        self.assertIsNone(a.plush)
        self.assertFalse(a.timer.isActive())
        p.panel.character_buttons[NUONUO].click()
        self.assertTrue(p.panel.look_buttons[PANG].isChecked())
        self.assertIs(a.still, a.pang)
        self.assertTrue(a.timer.isActive() and a.plush is not None)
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
        self.assertEqual(pic.size().toTuple(), (736,800))
        # Smooth downsampling of the plush leaves near-solid interior alpha.
        self.assertGreaterEqual(pic.pixelColor(368,400).alpha(), 250)
        for xy in [(368,8),(30,440),(720,476),(502,760)]:
            self.assertEqual(pic.pixelColor(*xy).alpha(),0)
        for x in (265,472):
            foot = max(y for y in range(pic.height()) if pic.pixelColor(x,y).alpha() > 127)
            self.assertLessEqual(abs(foot - 741), 3)
        live = self.pet.picture.toImage()
        self.assertEqual(live.size().toTuple(), (368, 400))
        for x in (132, 236):
            foot = max(y for y in range(live.height()) if live.pixelColor(x, y).alpha() > 127)
            self.assertLessEqual(abs(foot - 370), 2)
        self.assertTrue(a.select_appearance(ORIGINAL))
        self.assertFalse(a.enabled or a.frames or a.job)
        self.assertIs(self.pet.picture,a.original)
        self.assertEqual((self.root/'selection.json').read_bytes(), prefs)

    def test_missing_pang_art_never_replaces_the_original(self):
        with patch.object(characters, 'PANG_ART', self.root/'absent.png'):
            characters.remember_appearance(self.root, PANG)
            self.assertTrue(self.create().idle.uses_outfit)
            self.assertFalse(self.idle.select_appearance(PANG))
            self.assertTrue(self.idle.uses_outfit and self.idle.timer.isActive())

    def test_cold_switch_waits_for_first_loop_before_loading_run_icons(self):
        characters.remember(self.root, PHOEBE)
        p = self.create()
        p.show()
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        self.assertFalse(p.panel.library.loaded)
        p.panel.character_buttons[NUONUO].click()
        a = p.idle
        self.assertIsNotNone(a.job)
        self.assertFalse(p.panel.library.loaded)
        a.job[1].result(timeout=5)
        a.finish()
        self.assertTrue(p.panel.library.loaded)
        self.assertTrue(all(not c.icon().isNull() for c in p.panel.library.clips.values()))

    @unittest.skipUnless(characters.PANG_ART.exists(), 'local plush art required')
    def test_right_click_outfit_submenu_switches_looks_directly(self):
        p, a = self.pet, self.idle
        top_texts = [act.text() for act in p.menu.actions() if act.text()]
        self.assertIn('装扮', top_texts)
        self.assertNotIn('装扮与动作…', top_texts)
        p.sync_outfit_menu()
        self.assertEqual(set(p.outfit_items), {'original', PANG})
        self.assertTrue(p.outfit_items['original'].isChecked())
        self.assertFalse(p.outfit_items[PANG].isChecked())
        # Direct switch to 胖糯糯 without opening Settings panel.
        p.outfit_items[PANG].trigger()
        self.assertTrue(a.is_pang)
        self.assertTrue(p.outfit_items[PANG].isChecked())
        self.assertEqual(characters.appearance(self.root), PANG)
        # Switch to Phoebe -> shows disabled hint, keeps panel entry.
        a.select_character(PHOEBE)
        p.sync_outfit_menu()
        self.assertEqual(p.outfit_items, {})
        outfit_texts = [act.text() for act in p.outfit_menu.actions() if act.text()]
        self.assertEqual(outfit_texts, ['当前人物暂无其他装扮', '打开装扮与动作…'])
        self.assertFalse(p.outfit_menu.actions()[0].isEnabled())
        # Switch back to FuNuonuo and return to 原版 via right-click menu.
        a.select_character(NUONUO)
        p.sync_outfit_menu()
        self.assertTrue(p.outfit_items[PANG].isChecked())
        p.outfit_items['original'].trigger()
        self.assertTrue(a.uses_outfit)
        a.job[1].result(timeout=5)
        a.finish()
        self.assertTrue(p.outfit_items['original'].isChecked())

    def test_outfit_menu_does_not_decode_pang_on_cold_launch(self):
        p = self.create()
        p.sync_outfit_menu()
        self.assertNotIn('pang', vars(p.idle))
