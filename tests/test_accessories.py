import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtWidgets import QApplication

import accessories
from accessories import BATON, SUNGLASSES, TRANSITION_COUNT, TRANSITION_FPS, TRANSITION_OFF, TRANSITION_ON
import actions
import characters
from characters import ORIGINAL, PANG
from funuonuo import Pet, PORTRAIT
from idle import CACHE
from run_motion import Gait
from snapshots import PROFILE, restore_settings, snapshot

APP = QApplication.instance() or QApplication([])
HAS_ASSETS = (Path(__file__).resolve().parent.parent / 'work/accessories/manifest.json').exists()


def _pixel_diff(pix_a, pix_b):
    im_a = pix_a.toImage()
    im_b = pix_b.toImage()
    if im_a.size() != im_b.size():
        return 999.0
    ba = im_a.constBits().tobytes()
    bb = im_b.constBits().tobytes()
    return sum(abs(x - y) for x, y in zip(ba, bb)) / max(1, len(ba))


class AccessoriesTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pet = Pet(PORTRAIT, CACHE, self.root / 'window.json', self.root / 'wardrobe')
        self.addCleanup(self.pet.close)
        self.idle = self.pet.idle
        self.acc = self.idle.accessories

    def test_persistence_and_snapshot_roundtrip(self):
        self.assertIn('wardrobe/accessories.json', PROFILE)
        self.assertEqual(self.acc.equipped(ORIGINAL), ())
        self.assertEqual(self.acc.equipped(PANG), ())

        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=False))
        self.assertTrue(self.acc.has(SUNGLASSES, ORIGINAL))
        self.assertFalse(self.acc.has(SUNGLASSES, PANG))

        loaded = accessories.load_equipped(self.root / 'wardrobe')
        self.assertEqual(loaded, {ORIGINAL: [SUNGLASSES], PANG: []})

        # Corrupt / unknown keys are ignored gracefully
        (self.root / 'wardrobe/accessories.json').write_text(
            '{"original": ["sunglasses", "bogus"], "pang": ["sunglasses", "sunglasses"]}', encoding='utf-8')
        loaded2 = accessories.load_equipped(self.root / 'wardrobe')
        self.assertEqual(loaded2, {ORIGINAL: [SUNGLASSES], PANG: [SUNGLASSES]})

        # Snapshot and restore preserves accessories.json
        snap = snapshot(self.root)
        self.assertIn('wardrobe/accessories.json', snap)
        (self.root / 'wardrobe/accessories.json').write_text('{"original": [], "pang": []}', encoding='utf-8')
        restore_settings(self.root, snap)
        self.assertEqual(accessories.load_equipped(self.root / 'wardrobe'),
                         {ORIGINAL: [SUNGLASSES], PANG: [SUNGLASSES]})

    def test_menu_and_settings_rename_and_sync(self):
        top_texts = [a.text() for a in self.pet.menu.actions() if a.text()]
        self.assertIn('皮肤', top_texts)
        self.assertIn('配饰', top_texts)
        self.assertNotIn('装扮', top_texts)
        self.assertIn(SUNGLASSES, self.pet.accessory_items)
        self.assertFalse(self.pet.accessory_items[SUNGLASSES].isChecked())

        self.pet.open_panel(2)
        self.assertEqual(self.pet.panel.tabs.button(2).text(), '皮肤与动作')
        self.assertEqual(self.pet.panel.section_button.text(), '皮肤管理')
        self.assertIn(SUNGLASSES, self.pet.panel.accessory_buttons)
        self.assertFalse(self.pet.panel.accessory_buttons[SUNGLASSES].isChecked())

        # Toggle from right-click menu updates settings button
        self.pet.accessory_items[SUNGLASSES].trigger()
        self.assertTrue(self.acc.has(SUNGLASSES, ORIGINAL))
        self.assertTrue(self.pet.accessory_items[SUNGLASSES].isChecked())
        self.assertTrue(self.pet.panel.accessory_buttons[SUNGLASSES].isChecked())

        # Toggle from settings button turns off cleanly
        self.pet.panel.accessory_buttons[SUNGLASSES].click()
        self.assertFalse(self.acc.has(SUNGLASSES, ORIGINAL))
        self.assertFalse(self.pet.accessory_items[SUNGLASSES].isChecked())

    @unittest.skipUnless(HAS_ASSETS, 'requires local accessory assets')
    def test_red_put_on_take_off_and_overlay(self):
        a = self.idle
        self.pet.show()
        if a.job:
            a.job[1].result(timeout=5)
            a.finish()
        a.ready.stop()
        a.begin()

        bare_rest = a.frames[0]
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=True))
        self.assertEqual(a.actions.active, TRANSITION_ON)
        self.assertEqual(a.playback_fps(), TRANSITION_FPS)

        # Mid-transition frame is valid X01 animation
        mid_pix = a.actions.picture(a.actions.start + 50)
        self.assertFalse(mid_pix.isNull())
        self.assertGreater(_pixel_diff(bare_rest, mid_pix), 1.0)

        # Mid-transition reversal switches smoothly to TRANSITION_OFF without jumping to end
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, False, animate=True))
        self.assertEqual(a.actions.active, TRANSITION_OFF)
        self.assertFalse(self.acc.has(SUNGLASSES, ORIGINAL))

        # Re-equip and finish transition into sunglasses-wearing idle & actions
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=True))
        a.actions.cancel()
        self.assertIsNone(a.actions.active)
        self.assertGreater(_pixel_diff(bare_rest, self.pet.picture), 1.5)

        # Verify tracked overlay on Dreamina action + A01 gaze + side walk/run
        a.actions.begin('E05', manual=True)
        e05_with = a.actions.picture(a.actions.start + 100)
        e05_bare = a.actions.frame_pixmap('E05', 100)
        self.assertGreater(_pixel_diff(e05_bare, e05_with), 1.0)
        a.actions.cancel()

        # Verify Red side walk/run applies side sunglasses cleanly
        self.assertTrue(a.actions.run.prepare(a.actions))
        a.actions.run.gait = Gait(1, 0.0, False)
        a.actions.run.gait.yaw = 1.0
        a.actions.run.gait.drive = 1.0
        run_with = a.actions.run.frame(bare_rest, 200)
        self.acc.set_equipped(SUNGLASSES, False, animate=False)
        run_bare = a.actions.run.frame(bare_rest, 200)
        self.assertGreater(_pixel_diff(run_bare, run_with), 1.0)
        a.actions.run.cancel()

    @unittest.skipUnless(HAS_ASSETS and characters.PANG_ART.exists(), 'requires local pang + accessory assets')
    def test_pang_put_on_take_off_and_overlay(self):
        a = self.idle
        self.pet.show()
        if a.job:
            a.job[1].result(timeout=5)
            a.finish()
        self.assertTrue(a.select_appearance(PANG))
        a.start()
        self.assertTrue(a.is_pang)

        bare_still = a.still
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=True))
        self.assertEqual(a.actions.active, TRANSITION_ON)
        self.assertEqual(self.acc.clip_length('P_X01'), TRANSITION_COUNT)
        mid_pix = a.actions.picture(a.actions.start + 50)
        self.assertFalse(mid_pix.isNull())
        self.assertGreater(_pixel_diff(bare_still.scaled(368, 400), mid_pix), 1.0)

        a.actions.cancel()
        self.assertTrue(self.acc.has(SUNGLASSES, PANG))
        self.assertFalse(self.acc.has(SUNGLASSES, ORIGINAL))  # Per-skin isolation!

        # Verify Pang action overlay + Pang side walk/run + Pang drag swing
        p_e04_bare = a.actions.frame_pixmap('P_E04', 38)
        p_e04_with = self.acc.apply_tracked(p_e04_bare, PANG, 'P_E04', 38)
        self.assertGreater(_pixel_diff(p_e04_bare, p_e04_with), 1.5)

        gait = Gait(1, 0.0, False)
        gait.yaw = 1.0
        gait.drive = 1.0
        a.actions.run.gait = gait
        p_run_with = a.actions.run.frame(a.still, 200)
        self.acc.set_equipped(SUNGLASSES, False, animate=False)
        p_run_bare = a.actions.run.frame(a.still, 200)
        self.assertGreater(_pixel_diff(p_run_bare, p_run_with), 1.5)
        a.actions.run.cancel()

    def test_missing_assets_fallback_gracefully(self):
        # Point accessories to an empty temp directory; toggling must still succeed cleanly without crash!
        self.acc.folder = self.root / 'missing_acc'
        self.acc._manifest = None
        self.acc._tracks = None
        self.acc._occ_index = None
        self.acc._occ_atlas = None
        self.acc._sprites.clear()
        self.assertFalse(self.acc.clip_available(SUNGLASSES))
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=True))
        self.assertTrue(self.acc.has(SUNGLASSES, ORIGINAL))
        self.assertIsNotNone(self.acc.apply_rest(self.pet.picture))

    @unittest.skipUnless(HAS_ASSETS, 'requires local accessory assets')
    def test_a11_two_eye_lock_and_e05_foreground_occlusion(self):
        tracks = self.acc._ensure_tracks()['clips']
        # A11 early frame #28 must stay centered (no rightward sleeve drift)
        dx28, dy28, ang28, _, _ = tracks['A11'][28]
        self.assertLess(abs(dx28), 3.0)
        self.assertLess(abs(ang28), 3.0)
        # A11 tilted protest #144 must track rightward head turn with realistic tilt (-20..-8 deg)
        dx144, _, ang144, _, _ = tracks['A11'][144]
        self.assertGreater(dx144, 10.0)
        self.assertTrue(-20.0 <= ang144 <= -8.0, ang144)

        # E05 #127, P_E05 #122, P_E04 #100 must have valid foreground occlusion masks that preserve
        # foreground pixels while still rendering unoccluded sunglasses lenses!
        self.acc.set_equipped(SUNGLASSES, True, animate=False)
        self.assertIsNotNone(self.acc._occlusion_for('E05', 127))
        self.assertIsNotNone(self.acc._occlusion_for('P_E05', 122))
        self.assertIsNotNone(self.acc._occlusion_for('P_E04', 100))
        e05_bare = self.idle.actions.frame_pixmap('E05', 127)
        e05_with = self.acc.apply_tracked(e05_bare, ORIGINAL, 'E05', 127)
        # Glasses MUST remain visible (not erased globally)
        self.assertGreater(_pixel_diff(e05_bare, e05_with), 1.5)
        # Check that occluded baton/flower pixels in front of lenses stay preserved (not covered black)
        im_with = e05_with.toImage()
        im_bare = e05_bare.toImage()
        atlas, (mx, my, mw, mh, ax, ay) = self.acc._occlusion_for('E05', 127)
        preserved = 0
        for yy in range(mh):
            for xx in range(mw):
                if atlas.pixelColor(ax + xx, ay + yy).alpha() > 240:
                    c1 = im_bare.pixelColor(mx + xx, my + yy)
                    c2 = im_with.pixelColor(mx + xx, my + yy)
                    if abs(c1.red() - c2.red()) <= 8 and abs(c1.green() - c2.green()) <= 8:
                        preserved += 1
        self.assertGreater(preserved, 80)

    @unittest.skipUnless(HAS_ASSETS and characters.PANG_ART.exists(), 'requires local pang + accessory assets')
    def test_conductor_baton_dual_skin_combo_handoff_and_ui(self):
        a = self.idle
        self.pet.show()
        if a.job:
            a.job[1].result(timeout=5)
            a.finish()
        a.ready.stop()
        a.begin()

        # Right-click menu and settings panel expose both Sunglasses and Conductor Baton with custom icons
        self.assertIn(BATON, self.pet.accessory_items)
        self.pet.open_panel(2)
        self.assertIn(BATON, self.pet.panel.accessory_buttons)
        self.assertFalse(self.acc.icon_pixmap(BATON, ORIGINAL).isNull())
        self.assertFalse(self.acc.icon_pixmap(BATON, PANG).isNull())

        # Equipping baton triggers resonance petal FX without interrupting ongoing actions
        self.assertTrue(self.acc.set_equipped(BATON, True, animate=True))
        self.assertTrue(self.acc.has(BATON, ORIGINAL))
        self.assertFalse(self.acc.has(BATON, PANG))
        self.assertIsNotNone(self.acc._baton_fx)
        self.assertIsNone(a.actions.active)
        self.assertTrue(self.pet.accessory_items[BATON].isChecked())
        self.assertTrue(self.pet.panel.accessory_buttons[BATON].isChecked())

        # Simultaneous SUNGLASSES + BATON combo works seamlessly on rest, tracked clips, X01 transition, and side run
        self.acc.stop_fx()
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=False))
        self.assertEqual(self.acc.equipped(ORIGINAL), (BATON, SUNGLASSES))
        bare_rest = a.frames[0]
        both_rest = self.acc.apply_rest(bare_rest, ORIGINAL, static=True)
        self.assertGreater(_pixel_diff(bare_rest, both_rest), 2.0)

        # X01 sunglasses put-on cleanly petal-stows baton at #8 (hand transition) and hides at #52 (both hands on rims!)
        x01_early = self.acc.clip_pixmap('X01', 4)
        x01_early_with = self.acc.apply_transition_extras(x01_early, ORIGINAL, suppress_acc=SUNGLASSES, frame_idx=4, total=97)
        self.assertGreater(_pixel_diff(x01_early, x01_early_with), 0.2)
        x01_mid = self.acc.clip_pixmap('X01', 52)
        x01_mid_with = self.acc.apply_transition_extras(x01_mid, ORIGINAL, suppress_acc=SUNGLASSES, frame_idx=52, total=97)
        self.assertEqual(_pixel_diff(x01_mid, x01_mid_with), 0.0)

        # Verify embedded per-frame hand tracks cover large-amplitude jumps (A09) & turns (I02, P_A02, P_I02)
        hands = self.acc._ensure_tracks().get('hands') or {}
        for ck in ('A01', 'A07', 'A09', 'I02', 'turn', 'P_A02', 'P_A07', 'P_A09', 'P_I02'):
            self.assertIn(ck, hands)
        # Occupied-hand actions (E03 chips, A11 crossed arms) cleanly stow baton during busy middle frames (0 clipping!)
        self.acc.set_equipped(SUNGLASSES, False, animate=False)
        e03_mid_bare = a.actions.frame_pixmap('E03', 78)
        self.assertEqual(_pixel_diff(e03_mid_bare, self.acc.apply_tracked(e03_mid_bare, ORIGINAL, 'E03', 78)), 0.0)
        # Large-amplitude A09 jump holds baton cleanly in hand!
        a09_jump_bare = a.actions.frame_pixmap('A09', 74)
        self.assertGreater(_pixel_diff(a09_jump_bare, self.acc.apply_tracked(a09_jump_bare, ORIGINAL, 'A09', 74, static=True)), 0.5)

        # E05 handoff: baton is visible at #0, hidden at #108 (no duplicate staff!), and returns by #168
        e05_0_bare = a.actions.frame_pixmap('E05', 0)
        e05_0_with = self.acc.apply_tracked(e05_0_bare, ORIGINAL, 'E05', 0)
        self.assertGreater(_pixel_diff(e05_0_bare, e05_0_with), 0.5)
        e05_mid_bare = a.actions.frame_pixmap('E05', 108)
        e05_mid_with = self.acc.apply_tracked(e05_mid_bare, ORIGINAL, 'E05', 108)
        self.assertEqual(_pixel_diff(e05_mid_bare, e05_mid_with), 0.0)
        e05_end_bare = a.actions.frame_pixmap('E05', 168)
        e05_end_with = self.acc.apply_tracked(e05_end_bare, ORIGINAL, 'E05', 168)
        self.assertGreater(_pixel_diff(e05_end_bare, e05_end_with), 0.5)
        # Static thumbnail for E05 also suppresses duplicate baton
        self.assertEqual(_pixel_diff(e05_mid_bare, self.acc.apply_tracked(e05_mid_bare, ORIGINAL, 'E05', 108, static=True)), 0.0)

        # Red side-run bone-locks baton cleanly inside run_rig front_arm palm!
        self.assertTrue(a.actions.run.prepare(a.actions))
        gait = Gait(1, 0.0, False)
        gait.yaw = 1.0
        gait.drive = 1.0
        a.actions.run.gait = gait
        red_run_baton = a.actions.run.frame(bare_rest, 200)
        self.acc.set_equipped(BATON, False, animate=False)
        red_run_bare = a.actions.run.frame(bare_rest, 200)
        self.assertGreater(_pixel_diff(red_run_bare, red_run_baton), 0.5)
        a.actions.run.cancel()

        # Switch to Pang: independent per-skin combo, P_E05 handoff, and side-run baton
        self.assertTrue(a.select_appearance(PANG))
        a.start()
        self.assertTrue(self.acc.set_equipped(BATON, True, animate=False))
        self.assertTrue(self.acc.set_equipped(SUNGLASSES, True, animate=False))
        self.assertEqual(set(self.acc.equipped(PANG)), {BATON, SUNGLASSES})
        self.assertEqual(accessories.load_equipped(self.root / 'wardrobe')[PANG], [BATON, SUNGLASSES])

        p_e05_mid_bare = a.actions.frame_pixmap('P_E05', 108)
        self.acc.set_equipped(SUNGLASSES, False, animate=False)
        self.assertEqual(_pixel_diff(p_e05_mid_bare, self.acc.apply_tracked(p_e05_mid_bare, PANG, 'P_E05', 108)), 0.0)

        a.actions.run.gait = gait
        pang_run_baton = a.actions.run.frame(a.still, 200)
        self.acc.set_equipped(BATON, False, animate=False)
        pang_run_bare = a.actions.run.frame(a.still, 200)
        self.assertGreater(_pixel_diff(pang_run_bare, pang_run_baton), 0.5)
        a.actions.run.cancel()


if __name__ == '__main__':
    unittest.main()
