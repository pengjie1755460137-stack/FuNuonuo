from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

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
        for key in ['I01','I04','I01']:
            self.assertIn(a.due,range(720,1321,120))
            n=a.origin+a.due
            self.assertEqual(a.picture(n-1),119)
            self.assertFalse(a.picture(n).isNull())
            self.assertEqual(a.active,key)
            self.idle.slot=n+COUNTS[key]
            self.assertEqual(a.picture(self.idle.slot),0)
            self.assertIsNone(a.active)
            self.assertEqual(a.picture(self.idle.slot+1),1)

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
