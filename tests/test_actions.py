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
        self.assertEqual(COUNTS['I02'], 108)
        self.assertEqual(len(a.hashes['I02']), 108)
        rest = self.idle.frames[0] = QPixmap(str(CACHE/'000.webp'))
        rest.setDevicePixelRatio(2)
        a.active = 'I02'
        for i in range(108):
            pic = a.picture(i)
            self.assertEqual((a.active, a.index), ('I02', i))
            self.assertEqual(pic.devicePixelRatio(), 2)
            # Frame 107 is the last moving sample, the wrap is at 108.
            stored = QPixmap(str(a.folder/f'I02-{i:03}.webp'))
            stored.setDevicePixelRatio(2)
            self.assertEqual(pic.toImage(), stored.toImage())
            im = pic.toImage()
            self.assertEqual(im.pixelColor(0,0).alpha(), 0)
            self.assertGreaterEqual(im.pixelColor(184,160).alpha(), 250)
            for x in (156,210):
                self.assertGreaterEqual(im.pixelColor(x,370).alpha(), 128)
                self.assertLess(im.pixelColor(x,371).alpha(), 128)

        self.assertIs(a.picture(108), rest)

    def test_shared_red_pose(self):
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        import hashlib
        rest = hashlib.sha256((CACHE/'000.webp').read_bytes()).hexdigest()
        for key in ('I01', 'I02', 'I04', 'I05', 'A02', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'E01', 'E02', 'E03', 'A03a'):
            self.assertEqual(a.hashes[key][0], rest, key)
        for key in ('I01', 'I04', 'I05', 'A02', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'E01', 'E02', 'E03', 'A04'):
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
        self.assertEqual(COUNTS['I05'], 84)
        self.assertEqual(len(a.hashes['I05']), 84)
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        def frame(i):
            return Image.alpha_composite(matte, Image.open(a.folder/f'I05-{i:03}.webp').convert('RGBA')).convert('RGB')
        # Ensure anticipation/engagement/release/settle boundaries have no sudden pop.
        for i, j in ((0, 1), (8, 9), (74, 75), (82, 83)):
            mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
            self.assertLess(mean, 2.0, (i, j, mean))
        # At the peak giggle pose (#031), the outer-left shoulder retains white blouse
        # pixels alongside the raised red sleeve (not erased into a solid red tube).
        peak = Image.open(a.folder/'I05-031.webp').convert('RGBA')
        shoulder = [peak.getpixel((x, y)) for y in range(214, 244) for x in range(114, 146)]
        white_blouse = [p for p in shoulder if p[3] > 220 and p[0] > 215 and p[1] > 195 and p[2] > 185]
        red_sleeve = [p for p in shoulder if p[3] > 220 and p[0] > 170 and p[1] < 105]
        self.assertGreaterEqual(len(white_blouse), 20)
        self.assertGreaterEqual(len(red_sleeve), 40)
        # Viewer-right white sleeve participates in the unified body chain (not frozen).
        right_arm = (215, 235, 290, 315)
        right_diff = sum(ImageStat.Stat(ImageChops.difference(frame(0).crop(right_arm), frame(31).crop(right_arm))).mean) / 3
        self.assertGreater(right_diff, 3.0)

    def test_pout_continuity_expression_and_arms(self):
        from PIL import Image, ImageChops, ImageStat
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        self.assertEqual(COUNTS['A05'], 54)
        self.assertEqual(len(a.hashes['A05']), 54)
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        def frame(i):
            return Image.alpha_composite(matte, Image.open(a.folder/f'A05-{i:03}.webp').convert('RGBA')).convert('RGB')
        for i, j, limit in ((0, 1, 2.0), (7, 8, 6.0), (13, 14, 1.0), (39, 40, 1.0), (52, 53, 2.0)):
            mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
            self.assertLess(mean, limit, (i, j, mean))
        face = (115, 110, 255, 210)
        left_arm = (70, 200, 145, 295)
        right_arm = (225, 200, 300, 295)
        for name, box, threshold in (('face', face, 5.0), ('left_arm', left_arm, 5.0), ('right_arm', right_arm, 5.0)):
            diff = sum(ImageStat.Stat(ImageChops.difference(frame(0).crop(box), frame(21).crop(box))).mean) / 3
            self.assertGreater(diff, threshold, (name, diff))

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
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        specs = [('A06', 48, 22), ('A07', 54, 22), ('A08', 56, 26),
                 ('A09', 46, 11), ('A10', 60, 22), ('A11', 56, 20)]
        for key, count, peak in specs:
            with self.subTest(key=key):
                self.assertEqual(COUNTS[key], count)
                self.assertEqual(len(a.hashes[key]), count)
                def frame(i):
                    return Image.alpha_composite(matte, Image.open(a.folder/f'{key}-{i:03}.webp').convert('RGBA')).convert('RGB')
                for i, j in ((0, 1), (count - 2, count - 1)):
                    mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                    self.assertLess(mean, 3.0, (key, i, j, mean))
                face_diff = sum(ImageStat.Stat(ImageChops.difference(
                    frame(0).crop((115, 110, 255, 210)), frame(peak).crop((115, 110, 255, 210)))).mean) / 3
                self.assertGreater(face_diff, 5.0, (key, face_diff))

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
        a = self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        matte = Image.new('RGBA', (368, 400), (255, 255, 255, 255))
        for key, count, peak in (('E01', 156, 62), ('E02', 174, 41)):
            with self.subTest(key=key):
                self.assertEqual(COUNTS[key], count)
                self.assertEqual(len(a.hashes[key]), count)
                def frame(i):
                    return Image.alpha_composite(matte, Image.open(a.folder/f'{key}-{i:03}.webp').convert('RGBA')).convert('RGB')
                for i, j in ((0, 1), (count - 2, count - 1)):
                    mean = sum(ImageStat.Stat(ImageChops.difference(frame(i), frame(j))).mean) / 3
                    self.assertLess(mean, 2.5, (key, i, j, mean))
                face_diff = sum(ImageStat.Stat(ImageChops.difference(
                    frame(0).crop((110, 110, 260, 250)), frame(peak).crop((110, 110, 260, 250)))).mean) / 3
                self.assertGreater(face_diff, 8.0, (key, face_diff))
        # E03: 吃薯片 (432f = 18.00s, continuous varied 4-chip narrative)
        with self.subTest(key='E03'):
            self.assertEqual(COUNTS['E03'], 432)
            self.assertEqual(len(a.hashes['E03']), 432)
            def e03(i):
                return Image.alpha_composite(matte, Image.open(a.folder/f'E03-{i:03}.webp').convert('RGBA')).convert('RGB')
            for i, j in ((0, 1), (430, 431)):
                mean = sum(ImageStat.Stat(ImageChops.difference(e03(i), e03(j))).mean) / 3
                self.assertLess(mean, 2.5, ('E03', i, j, mean))
            bag_diff = sum(ImageStat.Stat(ImageChops.difference(
                e03(0).crop((170, 220, 270, 320)), e03(76).crop((170, 220, 270, 320)))).mean) / 3
            self.assertGreater(bag_diff, 12.0, bag_diff)
            # Confirm chip 1 vs chip 3 are genuinely varied (not copy-pasted loops).
            chip_var = sum(ImageStat.Stat(ImageChops.difference(
                e03(76).crop((80, 100, 290, 340)), e03(260).crop((80, 100, 290, 340)))).mean) / 3
            self.assertGreater(chip_var, 2.0, chip_var)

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
