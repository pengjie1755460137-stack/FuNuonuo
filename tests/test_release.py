import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import release_assets as assets
from tools.restore_runtime import restore
from tools.archive_mac import check_source, source_paths, ROOT


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root/'work'
        (self.work/'actions').mkdir(parents=True)

    def manifest(self, data):
        (self.work/'actions/actions.json').write_text(json.dumps(data))

    def test_foreign_keys_never_become_filenames(self):
        self.manifest({'../foreign': []})
        with self.assertRaisesRegex(ValueError, '动作清单'):
            assets.asset_files(self.work)

    def test_wrong_count_corrupt_and_linked_frames(self):
        with patch.object(assets,'COUNTS',{'test':1}), patch.object(assets,'CATALOG',{}):
            self.manifest({'test': []})
            with self.assertRaisesRegex(ValueError, '帧数'):
                assets.asset_files(self.work)
            self.manifest({'test':[hashlib.sha256(b'good').hexdigest()]})
            frame = self.work/'actions/test-000.webp'
            frame.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'内容不符'):
                assets.asset_files(self.work)
            frame.unlink()
            other = self.root/'other'
            other.write_bytes(b'good')
            frame.symlink_to(other)
            with self.assertRaisesRegex(ValueError, '链接'):
                assets.asset_files(self.work)

    def test_restore_never_overwrites_work(self):
        with self.assertRaises(FileExistsError):
            restore(self.root/'missing', self.root)

    def test_source_scope_and_privacy(self):
        files = set(source_paths(ROOT))
        self.assertTrue({'funuonuo.py','tools/build-native.sh','licenses/NOTICE.md'} <= files)
        self.assertFalse({'HANDOFF.md','work/secrets.py','.env'} & files)
        for name in files:
            check_source(name, (ROOT/name).read_bytes())
        for content in ('https://jimeng.'+'jianying.com/ai-tool/ai-canvas/example',
                        'node_'+'1234abcdef', '/Users'+'/someone/private',
                        '-----BEGIN '+'PRIVATE KEY-----'):
            with self.assertRaises(ValueError):
                check_source('README.md', content.encode())
        import re
        for lock in ('requirements-macos-arm64.lock', 'requirements-macos-compat-arm64.lock'):
            lines = [l.strip() for l in (ROOT/lock).read_text('utf-8').splitlines() if l.strip()]
            self.assertGreaterEqual(len(lines), 8, lock)
            for line in lines:
                self.assertRegex(line, r'^[A-Za-z0-9_.-]+==[0-9.]+ --hash=sha256:[0-9a-f]{64}$', (lock, line))

    @unittest.skipUnless((ROOT/'work/actions/actions.json').exists(), 'requires matching app assets')
    def test_exact_runtime_set(self):
        files = assets.asset_files(ROOT/'work')
        self.assertEqual(sum(name.endswith('.webp') for name in files),
                         sum(assets.COUNTS.values()) + sum(assets.COUNTS[k] for k in assets.CATALOG)
                         + len(assets.BLINK_FRAMES) + 120 + 22 + 2 * assets.TRANSITION_COUNT)
        self.assertIn('actions/P_A05-239.webp',files)
        self.assertIn('actions/P_E01-149.webp',files)
        self.assertIn('accessories/X01-096.webp', files)
        self.assertIn('accessories/P_X01-096.webp', files)
        self.assertIn('accessories/glasses_red_front.png', files)
        self.assertIn('accessories/baton_red.png', files)
        self.assertIn('accessories/baton_pang.png', files)
        self.assertIn('accessories/tracks.json', files)
        self.assertIn('accessories/occlusions.png', files)
        self.assertIn('accessories/occlusions.json', files)
        self.assertNotIn('actions/E01-150.webp',files)
        self.assertEqual(assets.bundle_path('red/正面.png'),'work/red/正面.png')
