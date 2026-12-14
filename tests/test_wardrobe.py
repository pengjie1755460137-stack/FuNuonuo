import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from wardrobe import Library, Invalid, builtin_manifest, parse, BUDGET, PIXELS
from funuonuo import VERSION


class ResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.lib = Library(self.folder/'builtin', self.folder/'outfits', VERSION)
        self.source = self.folder/'test.zip'
        pix = QImage(368,400,QImage.Format_ARGB32)
        pix.fill(Qt.transparent)
        pix.setPixelColor(160,120,Qt.red)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        self.assertTrue(pix.save(buf,'WEBP',100))
        self.data = bytes(buf.data())
        self.meta = builtin_manifest([hashlib.sha256(self.data).hexdigest()])
        self.meta['id'] = 'red-test'

    def pack(self, extra=None):
        with zipfile.ZipFile(self.source, 'w') as z:
            z.writestr('manifest.json', json.dumps(self.meta))
            z.writestr('000.webp', self.data)
            if extra:
                z.writestr(extra, 'bad')
        return self.lib.install(self.source)[0]

    def test_install_and_duplicate(self):
        key = self.pack()
        self.assertEqual(len(self.lib.read(key)[1]),1)
        with self.assertRaises(Invalid):
            self.pack()
        self.lib.remember(key, False)
        self.assertEqual(self.lib.preferences(), (key,False))
        self.lib.clean()
        self.assertTrue(self.lib.folder(key).exists())

    def test_extensions_and_traversal(self):
        for extra in ('../escape','run.sh','/file','bad.exe','extra.webp'):
            with self.assertRaises(Invalid):
                self.pack(extra)
        self.assertFalse((self.folder/'escape').exists())

    def test_corrupt_and_interrupted(self):
        key = self.pack()
        self.meta['version'] = '1.1.0'
        with patch('wardrobe.Path.rename',side_effect=OSError):
            with self.assertRaises(OSError):
                self.pack()
        self.data = b'wrong hash'
        with self.assertRaises(Invalid):
            self.pack()
        self.assertEqual(list(self.lib.choices()),['red',key])
        self.assertFalse(list(self.lib.stages()))

    def test_versions_character_budget(self):
        for update in [dict(minimum='99.0.0'),dict(character='other'),dict(fps=0),
                       dict(sha256=['0'*64]*(1+BUDGET//PIXELS)),dict(baseline=999)]:
            with self.assertRaises(Invalid):
                parse(json.dumps(self.meta|update).encode(), VERSION)

    def test_clean_only_own_temporary_files(self):
        self.pack()
        paths = [self.lib.root/n for n in ('.stage-12345678','.stage-abcdefgh','other')]
        for path in paths:
            path.mkdir()
        (paths[0]/'000.webp').write_bytes(b'partial')
        (paths[1]/'private.txt').write_bytes(b'keep')
        self.lib.clean()
        self.assertFalse(paths[0].exists())
        self.assertTrue(paths[1].exists() and paths[2].exists())

    def test_import_dialog_and_cancel(self):
        from wardrobe_panel import WardrobePanel
        from PySide6.QtWidgets import QMessageBox
        from unittest.mock import Mock
        self.pack()
        view = Mock()
        view.lib = self.lib
        with patch('wardrobe_panel.QFileDialog.getOpenFileName',return_value=(str(self.source),'')), \
                patch('wardrobe_panel.QMessageBox.question',return_value=QMessageBox.No) as confirm:
            WardrobePanel.import_zip(view)
            view.idle.install.assert_not_called()
            confirm.return_value = QMessageBox.Yes
            WardrobePanel.import_zip(view)
            view.idle.install.assert_called_once_with(self.source)

    def test_bad_frame_content(self):
        self.data = b'not an image'
        self.meta['sha256'] = [hashlib.sha256(self.data).hexdigest()]
        with self.assertRaises(Invalid):
            self.pack()
        self.assertEqual(list(self.lib.choices()), ['red'])
