from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication
from actions import Actions, COUNTS
from idle import CACHE
from landing import BASE, land, lift, loop
from wardrobe import BUILTIN


class ActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = SimpleNamespace(offset=None, feedback=SimpleNamespace(state='idle'),
                                   menu=Mock(), update=Mock(), isVisible=lambda: True)
        self.pet.menu.isVisible.return_value = False
        self.idle = SimpleNamespace(uses_outfit=True, key=BUILTIN, pet=self.pet, enabled=True, failed=False,
                                    frames=list(range(120)), slot=0, ready=Mock(), changed=Mock())
        self.idle.ready.isActive.return_value = False
        self.actions = Actions(self.idle,CACHE.parent/'actions')

    def test_release_endpoints(self):
        self.assertEqual(lift(11),BASE)
        self.assertEqual(loop(0),loop(48))
        for poses in (map(lift,range(12)),map(loop,range(48))):
            for pose in poses:
                self.assertEqual(land(pose,0),pose)
                self.assertEqual(land(pose,6)[5:8],(0,0,0))
                self.assertEqual(land(pose,23),(0,)*11)

    def test_alternating_insertions(self):
        if not self.actions.hashes:
            self.skipTest('local masters required')
        a=self.actions
        self.idle.frames[0] = QPixmap(str(CACHE/'000.webp'))
        for key in ['I05','I02','I01','I04','E01','E03','I05']:
            self.assertIn(a.due,range(240,481,120))
            n=a.origin+a.due
            self.assertEqual(a.picture(n-1),119)
            self.assertFalse(a.picture(n).isNull())
            self.assertEqual(a.active,key)
            self.idle.slot=n+COUNTS[key]
            self.assertIs(a.picture(self.idle.slot),self.idle.frames[0])
            self.assertIsNone(a.active)
            self.assertEqual(a.picture(self.idle.slot+1),1)

    def test_listen_alignment_and_endpoints(self):
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.assertEqual(COUNTS['I02'], 96)
        self.assertEqual(len(a.hashes['I02']), 96)
        rest = self.idle.frames[0] = QPixmap(str(CACHE/'000.webp'))
        rest.setDevicePixelRatio(2)
        a.active = 'I02'
        for i in range(96):
            pic = a.picture(i)
            self.assertEqual((a.active, a.index), ('I02', i))
            self.assertEqual(pic.devicePixelRatio(), 2)
            stored = QPixmap(str(a.folder/f'I02-{i:03}.webp'))
            stored.setDevicePixelRatio(2)
            self.assertEqual(pic.toImage(), stored.toImage())
            im = pic.toImage()
            self.assertEqual(im.pixelColor(0, 0).alpha(), 0)
            self.assertGreaterEqual(im.pixelColor(184, 160).alpha(), 250)
        self.assertIs(a.picture(96), rest)

    def test_shared_red_pose(self):
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        import hashlib
        rest = hashlib.sha256((CACHE/'000.webp').read_bytes()).hexdigest()
        for key in ('I01', 'I02', 'I04', 'I05', 'A02', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'E01', 'E02', 'E03', 'E04', 'E05', 'A03a'):
            self.assertEqual(a.hashes[key][0], rest, key)
        for key in ('I01', 'I02', 'I04', 'I05', 'A02', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'E01', 'E02', 'E03', 'E04', 'E05', 'A04'):
            self.assertEqual(a.hashes[key][-1], rest, key)
        self.assertEqual(a.hashes['A03a'][-1], a.hashes['A03b'][0])
        self.assertEqual(a.hashes['A03b'][0], a.hashes['A04'][0])

    def test_recovery_uses_new_portrait(self):
        from funuonuo import PORTRAIT
        from PySide6.QtGui import QImage
        from landing import recovery
        if not PORTRAIT.exists() or not (CACHE.parent/'landing.dylib').exists():
            self.skipTest('local portrait and native sampler required')
        im = QImage(str(PORTRAIT)).convertToFormat(QImage.Format_RGBA8888)
        self.assertEqual((im.width(), im.height()), (736,800))
        rest = recovery(CACHE.parent, im, BASE, 23)
        for pose in (lift(4), loop(12), loop(36)):
            self.assertNotEqual(recovery(CACHE.parent, im, pose, 1), rest)
            self.assertEqual(recovery(CACHE.parent, im, pose, 23), rest)

    def test_missing_listen_recovers_and_advances(self):
        with TemporaryDirectory() as tmp:
            a = Actions(self.idle, Path(tmp))
            a.rotation = iter(('I02','I01'))
            self.idle.slot = a.due
            self.assertEqual(a.picture(a.due), 0)
            self.assertIsNone(a.active)
            self.assertIn('左右寻声', self.idle.message)
            self.assertEqual(next(a.rotation), 'I01')

    def test_drag_and_outfit_exclusion(self):
        a=self.actions
        self.pet.offset=1
        self.assertEqual(a.picture(a.due),0)
        self.assertIsNone(a.active)
        self.pet.offset=None
        self.idle.key='imported'
        self.assertFalse(a.available())
        self.assertEqual(a.picture(a.due),0)
        self.assertIsNone(a.active)

    def test_damaged_clip(self):
        with TemporaryDirectory() as tmp:
            a=Actions(self.idle,Path(tmp))
            a.active='A02'
            self.assertEqual(a.picture(10),0)
            self.assertIsNone(a.active)
            self.assertIn('恢复自然待机',self.idle.message)

    def test_blinks_are_independent_of_body_and_action_slots(self):
        a = self.actions
        if not a.eyes:
            self.skipTest('local blink frames required')
        a.auto = False
        self.assertEqual(a.picture(75), 75)
        for centre in (37,75,94):
            self.assertIsInstance(a.picture(120+centre), QPixmap)
        self.assertEqual(a.picture(120+98), 98)
        self.assertEqual(a.picture(240+75), 75)
        a.eyes = {}
        self.assertEqual(a.picture(360+37), 37)
        self.assertIsNone(a.active)

    def test_giggle_interrupt_and_menu_deferral(self):
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.pet.menu.isVisible.return_value = True
        due = a.due
        self.assertEqual(a.picture(due), 0)
        self.assertIn(a.due-due, (240,360,480))
        self.pet.menu.isVisible.return_value = False
        self.assertFalse(a.picture(a.due).isNull())
        self.assertEqual(a.active, 'I05')
        self.idle.slot = a.due+30
        self.assertFalse(a.picture(self.idle.slot).isNull())
        a.cancel()
        self.assertEqual(a.picture(self.idle.slot), 0)
        self.assertIsNone(a.active)

    def test_giggle_arm_continuity_and_shoulder_detail(self):
        from PIL import Image, ImageChops, ImageStat
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.assertEqual(COUNTS['I05'], 120)
        self.assertEqual(len(a.hashes['I05']), 120)
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        for prefix, peak in (('I05', 41), ('P_I05', 42)):
            def frame(i, p=prefix):
                return Image.alpha_composite(matte, Image.open(a.folder/f'{p}-{i:03}.webp').convert('RGBA')).convert('RGB')
            for i, j in ((0, 1), (118, 119)):
                mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                self.assertLess(mean, 4.0, (prefix, i, j, mean))
            diff = sum(ImageStat.Stat(ImageChops.difference(frame(0), frame(peak))).mean) / 3
            self.assertGreater(diff, 8.0, (prefix, diff))

    def test_pout_continuity_expression_and_arms(self):
        from PIL import Image, ImageChops, ImageStat
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        from actions import CATALOG, PANG_THUMB_FRAMES
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        for prefix in ('A05', 'A11', 'P_A05', 'P_A11'):
            key = prefix.removeprefix('P_')
            peak = PANG_THUMB_FRAMES[key] if prefix != key else CATALOG[key][2]
            self.assertEqual(COUNTS[key], 240)
            self.assertEqual(len(a.hashes[prefix]), 240)
            rest = 'P_A02' if prefix != key else 'A02'
            self.assertEqual(a.hashes[prefix][0], a.hashes[rest][0])
            self.assertEqual(a.hashes[prefix][-1], a.hashes[rest][0])
            def frame(i, p=prefix):
                return Image.alpha_composite(matte, Image.open(a.folder/f'{p}-{i:03}.webp').convert('RGBA')).convert('RGB')
            for i, j in ((0, 1), (238, 239)):
                mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                self.assertLess(mean, 4.0, (prefix, i, j, mean))
            diff = sum(ImageStat.Stat(ImageChops.difference(frame(0), frame(peak))).mean) / 3
            self.assertGreater(diff, 12.0, (prefix, diff))

    def test_protest_60fps_playback_and_rebasing(self):
        from actions import ACTION_FPS
        from performance import mark, metrics
        from funuonuo import Pet
        import characters

        pet = Pet(idle_folder=CACHE)
        self.addCleanup(pet.hide)
        idle = pet.idle
        if not idle.actions.hashes:
            self.skipTest('local masters required')
        idle.frames = [idle.still] * 120
        idle.meta = {'fps': 24, 'action': 'A01'}
        idle.actions.auto = False
        pet.show()
        idle.ready.stop()

        now_ns = [0]
        idle.clock.nsecsElapsed = lambda: now_ns[0]
        idle.clock.start = lambda: None
        idle.begin()

        for appearance in (characters.ORIGINAL, characters.PANG):
            if appearance == characters.PANG:
                if idle.pang.isNull() or not idle.ensure_plush():
                    continue
                idle.appearance = characters.PANG
                idle.plush.reset()
                idle.actions.reset()
                idle.reset_clock(-1)
                idle.tick()
            for key in ('A05', 'A11'):
                self.assertEqual(ACTION_FPS[key], 60)
                self.assertEqual(COUNTS[key], 240)
                now_ns[0] = 0
                self.assertTrue(idle.actions.begin(key, manual=True))
                self.assertEqual(idle.playback_fps(), 60)
                self.assertEqual(metrics(pet, mark(pet))['target_fps'], 60)
                # Step through 4.00 s at 60 fps (240 frames).
                for k in (1, 60, 120, 180, 239):
                    now_ns[0] = (k * 1_000_000_000 + 59) // 60
                    idle.tick()
                    self.assertEqual(idle.actions.active, key)
                    self.assertEqual(idle.actions.index, k)
                # At t = 4.00 s (frame 240), clip ends and seamlessly returns to 24 fps.
                now_ns[0] = 4_000_000_000
                idle.tick()
                self.assertIsNone(idle.actions.active)
                self.assertEqual(idle.playback_fps(), 24)

    def test_protests_keep_hair_in_frame_and_feet_grounded(self):
        from PIL import Image
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        for prefix in ('A05', 'A11', 'P_A05', 'P_A11'):
            baseline = None
            for i in range(COUNTS[prefix.removeprefix('P_')]):
                with Image.open(a.folder/f'{prefix}-{i:03}.webp') as frame:
                    alpha = frame.getchannel('A')
                x0, y0, x1, y1 = alpha.getbbox()
                self.assertGreater(min(x0, y0, alpha.width-x1, alpha.height-y1), 0,
                                   (prefix, i))
                foot = alpha.point(lambda x: 255 if x > 95 else 0).getbbox()[3]
                if baseline is None:
                    baseline = foot
                self.assertLessEqual(abs(foot-baseline), 2, (prefix, i, foot))

    def test_click_response_routing(self):
        from actions import CLICK_NORMAL
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.idle.timer = Mock()
        self.idle.timer.isActive.return_value = True
        self.idle.clock = Mock()
        self.idle.tick = Mock()
        self.assertTrue(a.click_response(0))
        first = a.active
        self.assertIn(first, CLICK_NORMAL)
        self.assertTrue(a.click_response(0))
        self.assertEqual(a.active, first)
        self.assertEqual(self.idle.tick.call_count, 1)
        self.assertTrue(a.click_response(1))
        self.assertEqual(a.active, 'A05')
        self.assertTrue(a.click_response(2))
        self.assertEqual(a.active, 'A05')
        self.assertEqual(self.idle.tick.call_count, 2)
        self.assertTrue(a.click_response(3))
        self.assertEqual(a.active, 'A11')
        self.assertTrue(a.click_response(4))
        self.assertEqual(a.active, 'A11')
        self.assertEqual(self.idle.tick.call_count, 3)
        self.assertTrue(a.click_response(0))
        self.assertIn(a.active, CLICK_NORMAL)
        seen = []
        for _ in range(15):
            a.active = None
            self.assertTrue(a.click_response(0))
            seen.append(a.active)
        for x, y in zip(seen, seen[1:]):
            self.assertNotEqual(x, y, seen)
        self.assertTrue(a.pet_head())
        self.assertEqual(a.active, 'A10')

    def test_new_interactive_clips_integrity(self):
        from PIL import Image, ImageChops, ImageStat
        from actions import CATALOG, PANG_THUMB_FRAMES
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        expected_counts = {'A06': 120, 'A07': 120, 'A08': 96, 'A09': 120, 'A10': 120, 'A11': 240}
        for key in ('A06', 'A07', 'A08', 'A09', 'A10', 'A11'):
            count = COUNTS[key]
            self.assertEqual(count, expected_counts[key], key)
            for prefix, peak in ((key, CATALOG[key][2]), (f'P_{key}', PANG_THUMB_FRAMES[key])):
                with self.subTest(prefix=prefix):
                    self.assertEqual(len(a.hashes[prefix]), count)
                    def frame(i, p=prefix):
                        return Image.alpha_composite(matte, Image.open(a.folder/f'{p}-{i:03}.webp').convert('RGBA')).convert('RGB')
                    for i, j in ((0, 1), (count - 2, count - 1)):
                        mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                        self.assertLess(mean, 4.0, (prefix, i, j, mean))
                    raw_peak = Image.open(a.folder/f'{prefix}-{peak:03}.webp').convert('RGBA')
                    bb = raw_peak.getchannel('A').getbbox()
                    self.assertTrue(bb[0] >= 1 and bb[1] >= 1 and bb[2] <= 367 and bb[3] <= 399, (prefix, bb))
                    px = raw_peak.tobytes()
                    gl = sum(1 for o in range(0, len(px), 4) if px[o+3] > 30 and px[o+1] - max(px[o], px[o+2]) > 24)
                    self.assertLessEqual(gl, 12, (prefix, gl))
                    full_diff = sum(ImageStat.Stat(ImageChops.difference(frame(0), frame(peak))).mean) / 3
                    self.assertGreater(full_diff, 8.0, (prefix, full_diff))

    def test_head_rub_gesture(self):
        from interaction import HeadRub
        rub = HeadRub()
        w, h = 184, 200
        # Single straight pass does not trigger
        for i, fx in enumerate((0.28, 0.45, 0.62, 0.78)):
            self.assertFalse(rub.feed(int(w * fx), int(h * 0.25), w, h, True, 100 + i * 60))
        # Outside head zone or transparent pixel does not trigger
        rub.reset()
        for i, fx in enumerate((0.30, 0.70, 0.30, 0.70)):
            self.assertFalse(rub.feed(int(w * fx), int(h * 0.72), w, h, True, 500 + i * 80))
        for i, fx in enumerate((0.30, 0.70, 0.30, 0.70)):
            self.assertFalse(rub.feed(int(w * fx), int(h * 0.25), w, h, False, 1000 + i * 80))
        # Expired pause does not trigger
        rub.reset()
        self.assertFalse(rub.feed(int(w * 0.30), int(h * 0.25), w, h, True, 2000))
        self.assertFalse(rub.feed(int(w * 0.70), int(h * 0.25), w, h, True, 2100))
        self.assertFalse(rub.feed(int(w * 0.30), int(h * 0.25), w, h, True, 3500))
        self.assertFalse(rub.feed(int(w * 0.70), int(h * 0.25), w, h, True, 3600))
        # Valid back-and-forth head rub triggers
        rub.reset()
        fired = [rub.feed(int(w * fx), int(h * 0.25), w, h, True, 5000 + i * 80)
                 for i, fx in enumerate((0.30, 0.70, 0.30, 0.70))]
        self.assertTrue(any(fired), fired)

    def test_bounded_action_and_blink_cache(self):
        from unittest.mock import patch
        from actions import ACTION_CACHE_LIMIT
        a = self.actions
        if not a.hashes or not a.eyes:
            self.skipTest('local masters required')
        with patch('actions.file_bytes', wraps=__import__('wardrobe').file_bytes) as fb:
            p1 = a.frame_pixmap('A02', 10)
            p2 = a.frame_pixmap('A02', 10)
            self.assertIs(p1, p2)
            self.assertEqual(fb.call_count, 1)
        # Fill beyond ACTION_CACHE_LIMIT and confirm bounded eviction
        for i in range(48):
            a.frame_pixmap('A02', i)
        for i in range(40):
            a.frame_pixmap('A05', i)
        self.assertEqual(len(a._cache), ACTION_CACHE_LIMIT)
        # Blink cache hits on repeated resting blink frame
        from actions import BLINKS
        from itertools import cycle
        a.auto = False
        a.beat = None
        a.blinks = cycle([(37, 94)])
        with patch('actions.file_bytes', wraps=__import__('wardrobe').file_bytes) as fb:
            b1 = a.resting(120 + 37)
            b2 = a.resting(120 + 37)
            self.assertIs(b1, b2)
            self.assertEqual(fb.call_count, 1)
        # trim_actions clears action cache only; trim clears both
        a.trim_actions()
        self.assertEqual(len(a._cache), 0)
        self.assertGreater(len(a._eye_cache), 0)
        a.trim()
        self.assertEqual(len(a._eye_cache), 0)

    def test_food_clips_integrity(self):
        from PIL import Image, ImageChops, ImageStat
        from actions import CATALOG, PANG_THUMB_FRAMES
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        expected_food = {'E01': 150, 'E02': 150, 'E03': 120}
        for key in ('E01', 'E02', 'E03'):
            count = COUNTS[key]
            self.assertEqual(count, expected_food[key], key)
            for prefix, peak in ((key, CATALOG[key][2]), (f'P_{key}', PANG_THUMB_FRAMES[key])):
                with self.subTest(prefix=prefix):
                    self.assertEqual(len(a.hashes[prefix]), count)
                    def frame(i, p=prefix):
                        return Image.alpha_composite(matte, Image.open(a.folder/f'{p}-{i:03}.webp').convert('RGBA')).convert('RGB')
                    for i, j in ((0, 1), (count - 2, count - 1)):
                        mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                        self.assertLess(mean, 4.0, (prefix, i, j, mean))
                    raw_peak = Image.open(a.folder/f'{prefix}-{peak:03}.webp').convert('RGBA')
                    bb = raw_peak.getchannel('A').getbbox()
                    self.assertTrue(bb[0] >= 1 and bb[1] >= 1 and bb[2] <= 367 and bb[3] <= 399, (prefix, bb))
                    px = raw_peak.tobytes()
                    gl = sum(1 for o in range(0, len(px), 4) if px[o+3] > 30 and px[o+1] - max(px[o], px[o+2]) > 24)
                    self.assertLessEqual(gl, 12, (prefix, gl))
                    full_diff = sum(ImageStat.Stat(ImageChops.difference(frame(0), frame(peak))).mean) / 3
                    self.assertGreater(full_diff, 10.0, (prefix, full_diff))

    def test_idle_mode_persistence_rest_and_locked_repeat(self):
        from actions import IDLE_AUTO, IDLE_INTERVAL_DEFAULT, IDLE_REST, load_idle_mode
        from snapshots import snapshot, restore_settings
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'wardrobe'
            self.idle.library = SimpleNamespace(root=root)
            self.idle.job = None
            self.idle.timer = Mock()
            self.idle.timer.isActive.return_value = True
            self.idle.clock = Mock()
            self.idle.tick = Mock()
            a = Actions(self.idle, CACHE.parent/'actions')
            self.assertEqual(a.idle_mode, IDLE_AUTO)
            self.assertEqual(a.idle_interval, IDLE_INTERVAL_DEFAULT)
            # Rest mode stops automatic insertions.
            self.assertTrue(a.set_idle_mode(IDLE_REST))
            self.assertEqual(load_idle_mode(root), IDLE_REST)
            a.due = 0
            a.picture(10)
            self.assertIsNone(a.active)
            # Locked mode plays immediately then repeats at idle_interval (default 15s = 360 slots).
            self.idle.frames[0] = QPixmap(str(CACHE/'000.webp'))
            self.assertTrue(a.set_idle_mode('E03'))
            self.assertEqual(a.active, 'E03')
            self.assertEqual(load_idle_mode(root), 'E03')
            saved = snapshot(Path(tmp))
            self.assertEqual(saved['wardrobe/idle_mode.json'], {'red': 'E03', 'interval': 15})
            a.set_idle_mode(IDLE_AUTO)
            restore_settings(Path(tmp), saved)
            self.assertEqual(load_idle_mode(root), 'E03')
            a.idle_mode = 'E03'
            a.active = None
            a.origin = 0
            a.defer(0)
            self.assertEqual(a.due, 360)
            self.assertFalse(a.picture(360).isNull())
            self.assertEqual(a.active, 'E03')

    def test_idle_interval_bounds_persistence_and_scheduling(self):
        from actions import (IDLE_INTERVAL_DEFAULT, IDLE_INTERVAL_MAX,
                             IDLE_INTERVAL_MIN, clamp_idle_interval,
                             load_idle_interval)
        from snapshots import atomic_json, restore_settings, snapshot
        self.assertEqual(clamp_idle_interval(1), IDLE_INTERVAL_MIN)
        self.assertEqual(clamp_idle_interval(5), 5)
        self.assertEqual(clamp_idle_interval(37), 37)
        self.assertEqual(clamp_idle_interval(120), 120)
        self.assertEqual(clamp_idle_interval(999), IDLE_INTERVAL_MAX)
        self.assertEqual(clamp_idle_interval('bad'), IDLE_INTERVAL_DEFAULT)
        self.assertEqual(clamp_idle_interval(True), IDLE_INTERVAL_DEFAULT)
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'wardrobe'
            atomic_json(root / 'idle_mode.json', {'red': 'auto', 'interval': 'oops'})
            self.assertEqual(load_idle_interval(root), IDLE_INTERVAL_DEFAULT)
            self.idle.library = SimpleNamespace(root=root)
            self.idle.slot = 0
            a = Actions(self.idle, CACHE.parent / 'actions')
            self.assertEqual(a.idle_interval, IDLE_INTERVAL_DEFAULT)
            self.assertEqual(a.set_idle_interval(2), 5)
            self.assertEqual(a.due, 120)
            self.assertEqual(load_idle_interval(root), 5)
            self.assertEqual(a.set_idle_interval(250), 120)
            self.assertEqual(a.due, 2880)
            self.assertEqual(load_idle_interval(root), 120)
            self.assertEqual(a.set_idle_interval(7), 7)
            self.assertEqual(a.due, 168)
            saved = snapshot(Path(tmp))
            self.assertEqual(saved['wardrobe/idle_mode.json'], {'red': 'auto', 'interval': 7})
            a.set_idle_interval(30)
            restore_settings(Path(tmp), saved)
            self.assertEqual(load_idle_interval(root), 7)
            # Changing from 120s down to 5s immediately reschedules due relative to current slot.
            a.origin = 100
            self.idle.slot = 148
            a.set_idle_interval(120)
            self.assertEqual(a.due, 48 + 2880)
            a.set_idle_interval(5)
            self.assertEqual(a.due, 48 + 120)

    def test_lift_boundary(self):
        a=self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        a.active='A03a'
        for slot, key, index in [(11,'A03a',11),(12,'A03b',1),(58,'A03b',47),(59,'A03b',0)]:
            self.assertFalse(a.picture(slot).isNull())
            self.assertEqual((a.active,a.index),(key,index))

    def test_e03_playback_rate_and_continuous_slot_rebasing(self):
        from unittest.mock import patch
        from funuonuo import Pet
        from idle import E03_FPS, E03_RIG_FPS
        from performance import mark, metrics
        import characters
        if not self.actions.hashes:
            self.skipTest('local masters required')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pet = Pet(idle_folder=CACHE, settings_path=root/'window.json', resource_root=root/'wardrobe')
            self.addCleanup(pet.hide)
            pet.settings.set_auto_walk(False)
            pet.show()
            idle = pet.idle
            clips = idle.actions
            while idle.job:
                self.app.processEvents()
            if idle.ready.isActive():
                idle.ready.stop()
                idle.begin()
            idle.timer.stop()
            clips.set_idle_interval(5)
            clips.idle_mode = 'E03'
            clips.active = None
            clips.origin = 0
            clips.due = 120

            now_ns = [0]
            class FakeClock:
                def start(self): now_ns[0] = 0
                def nsecsElapsed(self): return now_ns[0]
                def elapsed(self): return now_ns[0] // 1_000_000

            idle.clock = FakeClock()
            idle.reset_clock(-1)
            self.assertEqual(idle.playback_fps(), 24)

            # 1) A01 runs at 24fps from t=0.0s up to t=4.96s (slots 0..119).
            slots = []
            for step in range(120):
                now_ns[0] = (step * 1_000_000_000 + 23) // 24
                idle.tick()
                slots.append(idle.slot)
            self.assertEqual(slots, list(range(120)))
            self.assertIsNone(clips.active)
            self.assertEqual(idle.playback_fps(), 24)

            # 2) At t=5.00s (slot 120), E03 auto-starts at native E03_FPS (24fps) with zero slot jump.
            now_ns[0] = 5_000_000_000
            idle.tick()
            self.assertEqual(clips.active, 'E03')
            self.assertEqual(idle.slot, 120)
            self.assertEqual(clips.index, 0)
            self.assertEqual(idle.playback_fps(), E03_FPS)
            self.assertEqual(E03_FPS, 24)
            self.assertEqual(metrics(pet, mark(pet))['target_fps'], E03_FPS)
            pet.performance.choose('eco')
            self.assertEqual(metrics(pet, mark(pet))['target_fps'], 12)
            pet.performance.choose('quality')

            # 3) Advance through all 120 E03 frames at 24fps (takes exactly 5.00s, finishing at t=10.00s).
            e03_indices = [0]
            for k in range(1, COUNTS['E03']):
                now_ns[0] = 5_000_000_000 + (k * 1_000_000_000 + E03_FPS - 1) // E03_FPS
                idle.tick()
                self.assertEqual(clips.active, 'E03')
                self.assertEqual(idle.slot, 120 + k)
                e03_indices.append(clips.index)
            self.assertEqual(e03_indices, list(range(COUNTS['E03'])))

            # 4) At t=10.00s (slot 240), E03 finishes and returns cleanly to A01 at 24fps.
            now_ns[0] = 5_000_000_000 + (COUNTS['E03'] * 1_000_000_000 + E03_FPS - 1) // E03_FPS
            idle.tick()
            self.assertIsNone(clips.active)
            self.assertEqual(idle.slot, 240)
            self.assertEqual(idle.playback_fps(), 24)

            # 5) Next A01 frame advances after 1/24s (~41.7ms).
            now_ns[0] += 25_000_000
            idle.tick()
            self.assertEqual(idle.slot, 240)
            now_ns[0] += 17_000_000
            idle.tick()
            self.assertEqual(idle.slot, 241)

            # 6) Upgraded E02 plays at 30fps, while A02 & Pang E03 stay at native 24fps.
            clips.active = 'E02'
            self.assertEqual(idle.playback_fps(), 30)
            clips.active = 'A02'
            self.assertEqual(idle.playback_fps(), 24)
            clips.active = None
            idle.select_appearance(characters.PANG)
            self.assertEqual(idle.active_fps(), 24)
            self.assertEqual(idle.playback_fps(), 24)
            clips.active = 'E02'
            self.assertEqual(idle.playback_fps(), 30)
            clips.active = 'E03'
            self.assertEqual(idle.active_fps(), 24)
            self.assertEqual(idle.playback_fps(), E03_RIG_FPS)
            self.assertEqual(E03_RIG_FPS, 24)

    def test_e04_snowball_red_pang_and_splat_overlay(self):
        from PIL import Image, ImageChops, ImageStat
        from PySide6.QtCore import QRect, Qt
        from PySide6.QtGui import QImage, QPainter
        from actions import CATALOG, COUNTS, MENU_INTERACTIVE, SNOWBALL_LAUNCH_FRAME
        from funuonuo import Pet
        from snow_effect import FLY_DURATION, MELT_START, TOTAL_DURATION
        import characters

        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.assertEqual(COUNTS['E04'], 135)
        self.assertIn('E04', MENU_INTERACTIVE)
        self.assertEqual(CATALOG['E04'][0:2], ('互动动作', '扔雪球'))
        for key in ('E04', 'P_E04'):
            self.assertEqual(len(a.hashes[key]), 135, key)
            # Sample across bend, scoop, roll, windup, throw, giggle, return:
            # zero border clipping and zero green-screen leakage.
            for idx in (0, 22, 35, 58, 98, 100, 101, 102, 115, 134):
                im = Image.open(a.folder / f'{key}-{idx:03}.webp').convert('RGBA')
                self.assertEqual(im.size, (368, 400))
                bb = im.getchannel('A').getbbox()
                self.assertIsNotNone(bb)
                self.assertGreaterEqual(bb[0], 2, (key, idx, bb))
                self.assertGreaterEqual(bb[1], 2, (key, idx, bb))
                self.assertLessEqual(bb[2], 366, (key, idx, bb))
                self.assertLessEqual(bb[3], 398, (key, idx, bb))
                px = im.tobytes()
                gl = sum(1 for o in range(0, len(px), 4)
                         if px[o + 3] > 30 and px[o + 1] - max(px[o], px[o + 2]) > 24)
                self.assertLessEqual(gl, 8, (key, idx, gl))
            # Motion amplitude during bend (35) and throw (100) is genuine whole-body animation.
            matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
            f0 = Image.alpha_composite(matte, Image.open(a.folder / f'{key}-000.webp').convert('RGBA')).convert('RGB')
            f35 = Image.alpha_composite(matte, Image.open(a.folder / f'{key}-035.webp').convert('RGBA')).convert('RGB')
            f100 = Image.alpha_composite(matte, Image.open(a.folder / f'{key}-100.webp').convert('RGBA')).convert('RGB')
            self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(f0, f35)).mean) / 3, 10.0, key)
            self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(f0, f100)).mean) / 3, 10.0, key)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pet = Pet(idle_folder=CACHE, settings_path=root / 'window.json', resource_root=root / 'wardrobe')
            self.addCleanup(pet.hide)
            pet.settings.set_auto_walk(False)
            pet.show()
            idle = pet.idle
            while idle.job:
                self.app.processEvents()
            if idle.ready.isActive():
                idle.ready.stop()
                idle.begin()

            # Click-through overlay window flags verified.
            self.assertTrue(bool(pet.snow.windowFlags() & Qt.WindowTransparentForInput))
            self.assertTrue(pet.snow.testAttribute(Qt.WA_TransparentForMouseEvents))
            self.assertTrue(pet.snow.testAttribute(Qt.WA_ShowWithoutActivating))

            # 1) Original Red triggers snow overlay exactly once at SNOWBALL_LAUNCH_FRAME.
            self.assertTrue(idle.actions.manual_play('E04'))
            idle.timer.stop()
            self.assertEqual(pet.snow.launch_count, 0)
            idle.actions.picture(idle.actions.start + SNOWBALL_LAUNCH_FRAME - 1)
            self.assertEqual(pet.snow.launch_count, 0)
            idle.actions.picture(idle.actions.start + SNOWBALL_LAUNCH_FRAME)
            self.assertEqual(pet.snow.launch_count, 1)
            self.assertTrue(pet.snow.active)
            idle.actions.picture(idle.actions.start + SNOWBALL_LAUNCH_FRAME + 2)
            self.assertEqual(pet.snow.launch_count, 1)

            # Verify overlay renders visible snow pixels across fly, impact, slide, and melt phases.
            for phase_name, t in (('fly', FLY_DURATION * 0.5), ('impact', FLY_DURATION + 0.05),
                                  ('slide', 0.90), ('melt', MELT_START + 0.35)):
                self.assertEqual(pet.snow.phase(t), phase_name)
                canvas = QImage(640, 480, QImage.Format_ARGB32_Premultiplied)
                canvas.fill(0)
                p = QPainter(canvas)
                pet.snow.render_frame(p, QRect(0, 0, 640, 480), t)
                p.end()
                raw = canvas.bits().tobytes()
                opaque = sum(1 for o in range(3, len(raw), 4) if raw[o] > 30)
                self.assertGreater(opaque, 200, (phase_name, opaque))

            # 2) Pang plush look ALSO plays unified E04 (P_E04) and triggers snow overlay!
            pet.snow.stop()
            self.assertFalse(pet.snow.active)
            idle.select_appearance(characters.PANG)
            self.assertTrue(idle.actions.manual_play('E04'))
            idle.timer.stop()
            idle.actions.picture(idle.actions.start + SNOWBALL_LAUNCH_FRAME - 1)
            self.assertEqual(pet.snow.launch_count, 1)
            pix_pang = idle.actions.picture(idle.actions.start + SNOWBALL_LAUNCH_FRAME)
            self.assertFalse(pix_pang.isNull())
            self.assertEqual(pet.snow.launch_count, 2)
            self.assertTrue(pet.snow.active)
            pet.hide()
            self.assertFalse(pet.snow.active)
            self.assertEqual(pet.snow.phase(TOTAL_DURATION + 0.1), 'done')

    def test_upgraded_30fps_actions_playback_and_zero_exact_dups(self):
        from actions import ACTION_FPS
        from performance import mark, metrics
        from funuonuo import Pet
        import characters

        pet = Pet(idle_folder=CACHE)
        self.addCleanup(pet.hide)
        idle = pet.idle
        if not idle.actions.hashes:
            self.skipTest('local masters required')
        idle.frames = [idle.still] * 120
        idle.meta = {'fps': 24, 'action': 'A01'}
        idle.actions.auto = False
        pet.show()
        idle.ready.stop()

        now_ns = [0]
        idle.clock.nsecsElapsed = lambda: now_ns[0]
        idle.clock.start = lambda: None
        idle.begin()

        upgraded_30 = ('A06', 'A07', 'A09', 'A10', 'I05', 'E01', 'E02', 'E04')
        for key in upgraded_30:
            self.assertEqual(ACTION_FPS[key], 30, key)
            for prefix in (key, f'P_{key}'):
                hashes = idle.actions.hashes[prefix]
                self.assertEqual(len(hashes), COUNTS[key], prefix)
                # Interior frames must never repeat exact identical hashes (zero freeze duplicates).
                for i in range(1, len(hashes) - 1):
                    self.assertNotEqual(hashes[i], hashes[i - 1], (prefix, i))

        for appearance in (characters.ORIGINAL, characters.PANG):
            if appearance == characters.PANG:
                if idle.pang.isNull() or not idle.ensure_plush():
                    continue
                idle.appearance = characters.PANG
                idle.plush.reset()
                idle.actions.reset()
                idle.reset_clock(-1)
                idle.tick()
            for key in ('A06', 'E01', 'E04'):
                n = COUNTS[key]
                now_ns[0] = 0
                self.assertTrue(idle.actions.begin(key, manual=True))
                self.assertEqual(idle.playback_fps(), 30)
                self.assertEqual(metrics(pet, mark(pet))['target_fps'], 30)
                for k in (1, n // 2, n - 1):
                    now_ns[0] = (k * 1_000_000_000 + 29) // 30
                    idle.tick()
                    self.assertEqual(idle.actions.active, key)
                    self.assertEqual(idle.actions.index, k)
                now_ns[0] = (n * 1_000_000_000 + 29) // 30
                idle.tick()
                self.assertIsNone(idle.actions.active)
                self.assertEqual(idle.playback_fps(), 24)
                pet.snow.stop()

    def test_e05_spider_lily_staff_red_and_pang(self):
        from PIL import Image, ImageChops, ImageStat
        from actions import ACTION_FPS, CATALOG, COUNTS, MENU_INTERACTIVE, PANG_THUMB_FRAMES
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.assertEqual(COUNTS['E05'], 169)
        self.assertEqual(ACTION_FPS.get('E05', 24), 24)
        self.assertIn('E05', MENU_INTERACTIVE)
        self.assertEqual(CATALOG['E05'][0:2], ('互动动作', '挥舞彼岸花法杖'))
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        for key, thumb in (('E05', CATALOG['E05'][2]), ('P_E05', PANG_THUMB_FRAMES['E05'])):
            self.assertEqual(len(a.hashes[key]), 169, key)
            for i in range(1, len(a.hashes[key]) - 1):
                self.assertNotEqual(a.hashes[key][i], a.hashes[key][i - 1], (key, i))
            rest = 'P_A02' if key.startswith('P_') else 'A02'
            self.assertEqual(a.hashes[key][0], a.hashes[rest][0], key)
            self.assertEqual(a.hashes[key][-1], a.hashes[rest][0], key)
            for idx in (0, 16, 36, 68, 92, thumb, 126, 142, 156, 168):
                im = Image.open(a.folder / f'{key}-{idx:03}.webp').convert('RGBA')
                self.assertEqual(im.size, (368, 400))
                bb = im.getchannel('A').getbbox()
                self.assertIsNotNone(bb)
                self.assertGreaterEqual(bb[0], 2, (key, idx, bb))
                self.assertGreaterEqual(bb[1], 2, (key, idx, bb))
                self.assertLessEqual(bb[2], 366, (key, idx, bb))
                self.assertLessEqual(bb[3], 398, (key, idx, bb))
                px = im.tobytes()
                gl = sum(1 for o in range(0, len(px), 4)
                         if px[o + 3] > 30 and px[o + 1] - max(px[o], px[o + 2]) > 24)
                self.assertLessEqual(gl, 6, (key, idx, gl))
            def frame(i, k=key):
                return Image.alpha_composite(matte, Image.open(a.folder / f'{k}-{i:03}.webp').convert('RGBA')).convert('RGB')
            for i, j in ((0, 1), (167, 168)):
                mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                self.assertLess(mean, 4.0, (key, i, j, mean))
            peak_diff = sum(ImageStat.Stat(ImageChops.difference(frame(0), frame(thumb))).mean) / 3
            self.assertGreater(peak_diff, 18.0, (key, peak_diff))

    def test_pang_missing_e05_recovers_headrub_walk_guard_and_snow_dirty_rect(self):
        from unittest.mock import patch
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QImage, QPainter
        from funuonuo import Pet
        import characters
        if not characters.PANG_ART.exists() or not self.actions.hashes:
            self.skipTest('local plush and action assets required')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pet = Pet(idle_folder=CACHE, settings_path=root / 'window.json', resource_root=root / 'wardrobe')
            self.addCleanup(pet.hide)
            pet.settings.set_auto_walk(False)
            pet.show()
            idle = pet.idle
            while idle.job:
                self.app.processEvents()
            if idle.ready.isActive():
                idle.ready.stop()
                idle.begin()
            # 1) Missing P_E05 frame must recover cleanly to idle (never silently fall back to A01).
            self.assertTrue(idle.select_appearance(characters.PANG))
            self.assertTrue(idle.actions.manual_play('E05'))
            idle.timer.stop()
            with patch.object(idle.actions, 'frame_pixmap', side_effect=OSError('missing')):
                idle.actions.picture(idle.actions.start + 5)
            self.assertIsNone(idle.actions.active)
            self.assertIn('资源异常', idle.message)
            # 2) HeadRub is suppressed while run.gait is active.
            idle.timer.start(42)
            self.assertTrue(idle.actions.manual_play('R01'))
            self.assertIsNotNone(idle.actions.run.gait)
            with patch.object(pet.pointer.rub, 'feed', side_effect=AssertionError('rub during walk')):
                pet.pointer.refresh()
            idle.actions.cancel()
            # 3) SnowSplatOverlay dirty rect clips 0 pixels during slide/melt.
            pet.snow.launch(pet, seed=7, target=(400, 300))
            w, h = pet.snow.width(), pet.snow.height()
            for t in (1.40, 1.85, 2.25):
                dirty = pet.snow._dirty_rect(t)
                full = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
                full.fill(0)
                pf = QPainter(full)
                pf.setRenderHint(QPainter.Antialiasing, True)
                pet.snow.render_frame(pf, QRect(0, 0, w, h), t)
                pf.end()
                clipped = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
                clipped.fill(0)
                pc = QPainter(clipped)
                pc.setRenderHint(QPainter.Antialiasing, True)
                pc.setClipRect(dirty)
                pet.snow.render_frame(pc, QRect(0, 0, w, h), t)
                pc.end()
                self.assertEqual(full.constBits().tobytes(), clipped.constBits().tobytes(), t)
            pet.snow.stop()
