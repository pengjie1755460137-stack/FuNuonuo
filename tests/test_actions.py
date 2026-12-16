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
        self.idle = SimpleNamespace(key=BUILTIN, pet=self.pet, enabled=True, failed=False,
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
        for key in ['I02','I01','I04','I02']:
            self.assertIn(a.due,range(720,1321,120))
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
        for key in ('I01', 'I02', 'I04', 'A02', 'A03a'):
            self.assertEqual(a.hashes[key][0], rest, key)
        for key in ('I01', 'I04', 'A02', 'A04'):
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

    def test_lift_boundary(self):
        a=self.actions
        if not a.hashes:
            self.skipTest('local masters required')
        a.active='A03a'
        for slot, key, index in [(11,'A03a',11),(12,'A03b',1),(58,'A03b',47),(59,'A03b',0)]:
            self.assertFalse(a.picture(slot).isNull())
            self.assertEqual((a.active,a.index),(key,index))
