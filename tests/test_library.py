import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap
from actions import CATALOG, CATEGORIES
from funuonuo import Pet, PORTRAIT
from idle import CACHE


@unittest.skipUnless(PORTRAIT.exists() and (CACHE.parent/'actions/actions.json').exists(),
                     'local red outfit assets required')
class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = p = Pet(idle_folder=CACHE)
        self.addCleanup(p.hide)
        a = self.idle = p.idle
        a.frames = [QPixmap(str(CACHE/'000.webp'))]*120
        p.show()
        a.ready.stop()
        a.begin()
        self.clips = a.actions
        p.open_panel(2)
        self.addCleanup(p.panel.close)
        self.ui = p.panel.library

    def test_categories_and_removed_entries(self):
        p = self.pet
        labels = [act.text().strip('…') for act in p.menu.actions()]
        self.assertFalse({'更新与版本','关于弗糯糯','项目主页','反馈问题'} & set(labels))
        self.assertIn('手动动作',labels)
        self.assertEqual(tuple(act.text() for act in p.motion_menu.actions()), CATEGORIES)
        self.assertEqual(set(CATALOG),set(p.motion_items))
        self.assertEqual(set(CATALOG),set(self.ui.clips))
        self.assertEqual(set(CATALOG), {'I01','I02','I04','I05','A02','A05','A06','A07','A08','A09','A10','A11','E01','E02','A03a','R01','R02'})
        click_menu = p.motion_menu.actions()[CATEGORIES.index('点击回应')].menu()
        self.assertEqual([a.text() for a in click_menu.actions()],
                         ['挥手','俏皮眨眼歪头','双手开心轻晃','小害羞低头脸红','惊喜小跳眨眼','气鼓鼓抗议','超生气抗议'])
        pet_menu = p.motion_menu.actions()[CATEGORIES.index('抚摸')].menu()
        self.assertEqual([a.text() for a in pet_menu.actions()], ['摸头眯眼享受'])
        food_menu = p.motion_menu.actions()[CATEGORIES.index('互动动作')].menu()
        self.assertEqual([a.text() for a in food_menu.actions()], ['偷吃大福','大吃特吃'])
        drag = p.motion_menu.actions()[CATEGORIES.index('拖拽')].menu()
        self.assertEqual([a.text() for a in drag.actions()], ['提起与落地','正常小跑','旋风腿'])
        self.assertEqual(p.motion_items['I02'].text(), '左右寻声')
        self.assertEqual(self.ui.clips['I02'].text(), '左右寻声')
        self.assertFalse(any(b.isChecked() for b in self.ui.clips.values()))
        p.panel.close()
        for k, item in p.motion_items.items():
            item.trigger()
            self.assertEqual(self.clips.active, k)
            self.assertTrue(self.ui.clips[k].isChecked())
            self.assertFalse(p.panel.isVisible())

    def test_filter_and_management(self):
        for i, category in enumerate(CATEGORIES,1):
            self.ui.filters.button(i).click()
            visible={k for k,b in self.ui.clips.items() if not b.isHidden()}
            self.assertEqual(visible,{k for k,v in CATALOG.items() if v[0]==category})
        self.pet.panel.section_button.click()
        self.assertTrue(self.pet.panel.resources.isVisible())
        self.pet.panel.section_button.click()
        self.assertTrue(self.ui.isVisible())

    def test_running_cards_can_interrupt_each_other_and_return_to_clips(self):
        for key, wheel in [('R02', True), ('R01', False)]:
            card = self.ui.clips[key]
            card.click()
            self.assertTrue(card.isChecked())
            self.assertTrue(self.clips.manual)
            self.assertEqual(self.clips.run.gait.whirlwind, wheel)
            self.assertIn(card.text(), self.ui.status.text())
        self.ui.clips['A03a'].click()
        self.assertIsNone(self.clips.run.gait)
        self.assertEqual(self.clips.active, 'A03a')
        self.assertEqual(self.pet.voice.count, 0)

    def test_manual_clips_land(self):
        card = self.ui.clips['A03a']
        card.click()
        for slot, key in [(0,'A03a'),(12,'A03b'),(58,'A03b'),(59,'A04'),(82,'A04'),(83,None)]:
            self.clips.picture(slot)
            self.assertEqual(self.clips.active,key)
            self.assertEqual(card.isChecked(),bool(key))
        card.click()
        self.clips.picture(65)
        self.assertEqual(self.clips.active,'A04')
        self.clips.lift()
        self.clips.picture(160)
        self.assertEqual(self.clips.active,'A03b')

    def test_early_release_unlocks_manual_actions(self):
        self.pet.offset=self.pet.rect().center()
        self.pet.dragged=True
        self.clips.lift()
        self.assertFalse(self.ui.clips['I01'].isEnabled())
        self.pet.offset=None
        self.clips.land()
        self.assertTrue(self.ui.clips['I01'].isEnabled())

    def test_hidden_and_custom(self):
        self.pet.hide()
        self.assertFalse(self.pet.motion_menu.isEnabled())
        self.assertFalse(self.ui.clips['A02'].isEnabled())
        self.idle.key='custom@1.0.0'
        self.pet.show()
        self.idle.ready.stop()
        self.idle.begin()
        self.assertFalse(self.clips.manual_play('A02'))
        self.assertFalse(self.pet.motion_menu.isEnabled())
        self.assertFalse(self.ui.clips['A02'].isEnabled())
