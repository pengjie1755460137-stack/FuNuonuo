import tempfile
from pathlib import Path
import unittest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidgetAction
from PySide6.QtGui import QPixmap
from actions import (CATALOG, CATEGORIES, IDLE_AUTO, IDLE_INTERVAL_DEFAULT,
                     IDLE_MODES, IDLE_REST, MENU_INTERACTIVE, matches_category)
from funuonuo import Pet, PORTRAIT
from idle import CACHE
from window_controls import IdleIntervalControl


@unittest.skipUnless(PORTRAIT.exists() and (CACHE.parent/'actions/actions.json').exists(),
                     'local red outfit assets required')
class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pet = p = Pet(idle_folder=CACHE, resource_root=Path(tmp.name)/'wardrobe')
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

    def test_categories_idle_modes_and_removed_entries(self):
        p = self.pet
        labels = [act.text().strip('…') for act in p.menu.actions()]
        self.assertFalse({'更新与版本','关于弗糯糯','项目主页','反馈问题','边缘贴靠'} & set(labels))
        self.assertIn('手动动作', labels)
        self.assertEqual(tuple(act.text() for act in p.motion_menu.actions()), CATEGORIES)
        self.assertEqual(CATEGORIES, ('待机', '点击回应', '互动动作'))
        self.assertEqual(set(CATALOG), set(self.ui.clips))
        self.assertEqual(len(CATALOG), 15)
        # Idle submenu is a checkable radio mode selector (not one-shot triggers).
        idle_menu = p.motion_menu.actions()[0].menu()
        self.assertEqual([a.text() for a in idle_menu.actions() if a.text()],
                         [t for _, t in IDLE_MODES])
        self.assertTrue(all(a.isCheckable() for a in idle_menu.actions() if a.text()))
        self.assertTrue(p.idle_mode_items[IDLE_AUTO].isChecked())
        # Triggering mode in right-click menu updates library combo bidirectionally.
        p.idle_mode_items['E03'].trigger()
        self.assertEqual(self.clips.idle_mode, 'E03')
        self.assertEqual(self.clips.active, 'E03')
        self.assertEqual(self.ui.idle_picker.currentData(), 'E03')
        # Changing combo back to rest updates menu check state and stops auto action.
        idx_rest = self.ui.idle_picker.findData(IDLE_REST)
        self.ui.idle_picker.setCurrentIndex(idx_rest)
        self.assertEqual(self.clips.idle_mode, IDLE_REST)
        self.assertTrue(p.idle_mode_items[IDLE_REST].isChecked())
        self.assertIsNone(self.clips.active)
        # Click & interactive submenus.
        click_menu = p.motion_menu.actions()[1].menu()
        self.assertEqual([a.text() for a in click_menu.actions() if a.text()],
                         ['挥手','俏皮眨眼歪头','双手开心轻晃','小害羞低头脸红','惊喜小跳眨眼','气鼓鼓抗议','超生气抗议'])
        food_menu = p.motion_menu.actions()[2].menu()
        self.assertEqual([a.text() for a in food_menu.actions()],
                         [CATALOG[k][1] for k in MENU_INTERACTIVE])
        p.panel.close()
        for k, item in p.motion_items.items():
            item.trigger()
            self.assertEqual(self.clips.active, k)
            self.assertTrue(self.ui.clips[k].isChecked())
            self.assertFalse(p.panel.isVisible())

    def test_filter_and_management(self):
        expected_counts = (15, 6, 7, 4)
        for i, count in enumerate(expected_counts):
            self.ui.filters.button(i).click()
            visible = {k for k, b in self.ui.clips.items() if not b.isHidden()}
            if i == 0:
                self.assertEqual(visible, set(CATALOG))
            else:
                self.assertEqual(visible, {k for k in CATALOG if matches_category(k, CATEGORIES[i-1])})
            self.assertEqual(len(visible), count)
        self.pet.panel.section_button.click()
        self.assertTrue(self.pet.panel.resources.isVisible())
        self.pet.panel.section_button.click()
        self.assertTrue(self.ui.isVisible())

    def test_idle_interval_control_in_submenu(self):
        p = self.pet
        idle_menu = p.motion_menu.actions()[0].menu()
        widget_actions = [a for a in idle_menu.actions() if isinstance(a, QWidgetAction)]
        self.assertEqual(len(widget_actions), 1)
        ctrl = widget_actions[0].defaultWidget()
        self.assertIsInstance(ctrl, IdleIntervalControl)
        self.assertEqual(ctrl.slider.value(), IDLE_INTERVAL_DEFAULT)
        self.assertEqual(ctrl.field.value(), IDLE_INTERVAL_DEFAULT)
        # Slider drag updates model and spinbox.
        ctrl.slider.setValue(42)
        self.assertEqual(self.clips.idle_interval, 42)
        self.assertEqual(ctrl.field.value(), 42)
        # Direct keyboard input commits valid value and clamps out-of-range inputs.
        for typed, expected in (('88', 88), ('3', 5), ('200', 120)):
            ctrl.field.setFocus()
            ctrl.field.selectAll()
            QTest.keyClicks(ctrl.field, typed)
            QTest.keyClick(ctrl.field, Qt.Key_Return)
            self.assertEqual(self.clips.idle_interval, expected, typed)
            self.assertEqual(ctrl.slider.value(), expected, typed)
            self.assertEqual(ctrl.field.value(), expected, typed)
        # Mode items remain strictly unaffected.
        self.assertEqual([a.text() for a in idle_menu.actions() if a.text()],
                         [t for _, t in IDLE_MODES])

    def test_hidden_and_custom(self):
        self.pet.hide()
        self.assertFalse(self.pet.motion_menu.isEnabled())
        self.assertFalse(self.ui.clips['A02'].isEnabled())
        self.idle.key = 'custom@1.0.0'
        self.pet.show()
        self.idle.ready.stop()
        self.idle.begin()
        self.assertFalse(self.clips.manual_play('A02'))
        self.assertFalse(self.pet.motion_menu.isEnabled())
        self.assertFalse(self.ui.clips['A02'].isEnabled())
