import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
from threading import Event
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication
from updates import (LIMIT, Release,number,ordered,from_api,bundled,transfer,Paused,UpdateError,
                     request,feed,Redirect,SITE)
from snapshots import read_json,atomic_json,snapshot,restore_settings,Backups
from update_center import Center


class Response(io.BytesIO):
    def __init__(self, data, offset):
        super().__init__(data[offset:])
        self.status=206 if offset else 200
        self.headers={'Content-Length':str(len(data)-offset),
                      'Content-Range':f'bytes {offset}-{len(data)-1}/{len(data)}'}


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.pet=QObject()
        self.c=Center(self.pet,self.home,'0.0.99')
        self.data=b'abc'*90000
        self.release=Release('v0.0.100','测试','2026-12-14','',len(self.data),hashlib.sha256(self.data).hexdigest())
        self.stop=Event()
        self.fetch=Mock(side_effect=lambda url,start:Response(self.data,start))

    def download(self, progress=lambda *_:None):
        return transfer(self.release,self.home,self.stop,progress,self.fetch)

    def test_order(self):
        self.assertGreater(number('v0.0.10'),number('v0.0.9'))
        self.assertGreater(number('v0.1.0'),number('v0.0.99'))
        self.assertIsNone(self.c.candidate())
        self.assertIn('领先',self.c.summary())
        self.c.rows=ordered(bundled()+[self.release])
        self.assertEqual(self.c.candidate(),self.release)
        self.c.set_options(skip=self.release.tag)
        self.assertIn('已跳过',self.c.summary())

    def test_offline_defaults(self):
        with patch.object(self.c,'check') as check:
            self.c.at_start()
            self.c.due()
            check.assert_not_called()
        self.assertFalse(self.c.options['auto'])
        self.assertTrue(self.c.options['backup'])

    def test_preferences(self):
        self.c.set_options(interval=7,startup=True,notify=False)
        again=Center(self.pet,self.home,'0.0.99')
        self.assertEqual(again.options,self.c.options)

    def test_filter(self):
        r=self.release
        asset={'name':r.filename,'size':r.size,'digest':'sha256:'+r.digest,'browser_download_url':r.url}
        row=dict(tag_name=r.tag,assets=[asset],prerelease=True)
        self.c.rows=list(from_api([row,dict(row,draft=True)]))
        self.assertEqual(len(self.c.rows),1)
        self.assertFalse(self.c.visible())
        self.c.set_options(preview=True)
        self.assertEqual(self.c.candidate().tag,r.tag)
        asset['browser_download_url']='https://example.invalid/'
        with self.assertRaises(UpdateError):
            list(from_api([row]))

    def test_wrong_source(self):
        with self.assertRaises(UpdateError):
            request('https://example.invalid/')
        with self.assertRaises(UpdateError):
            Redirect().redirect_request(Mock(full_url=self.release.url),None,302,'',{},'https://example.invalid/')
        with self.assertRaises(UpdateError):
            number('v1.0.0/../other')

    def test_feed(self):
        xml=f'<feed><entry><link href="{SITE}/releases/tag/v0.0.8"/><title>test</title></entry></feed>'
        with patch('updates.read_small',return_value=xml):
            self.assertEqual(feed()[0][0].digest,next(r.digest for r in bundled() if r.tag=='v0.0.8'))
        with patch('updates.read_small',return_value=xml.replace('0.0.8','0.0.9')):
            with self.assertRaises(UpdateError):
                feed()

    def test_partial_feed(self):
        xml = '<feed>'+''.join(f'<entry><link href="{SITE}/releases/tag/v0.0.{i}"/></entry>'
                               for i in (9, 8))+'</feed>'
        with patch('updates.read_small', return_value=xml):
            rows, source = feed()
            self.assertIn('未核验',source)
            self.assertEqual([r.tag for r in rows], ['v0.0.8'])

    def test_pause_resume_reuse(self):
        with self.assertRaises(Paused):
            self.download(lambda *_:self.stop.set())
        size=next(self.home.glob('*.part')).stat().st_size
        self.assertGreater(size,0)
        self.stop.clear()
        self.assertEqual(self.download().read_bytes(),self.data)
        self.fetch.assert_called_with(self.release.url,size)
        self.download()
        self.assertEqual(self.fetch.call_count,2)

    def test_refuse_restart(self):
        with self.assertRaises(Paused):
            self.download(lambda *_:self.stop.set())
        self.stop.clear()
        self.fetch.side_effect=lambda *_:Response(self.data,0)
        with self.assertRaises(UpdateError):
            self.download()
        self.assertTrue(list(self.home.glob('*.part')))

    def test_reject_corruption(self):
        self.fetch.side_effect=lambda *_:Response(b'x'*len(self.data),0)
        with self.assertRaises(UpdateError):
            self.download()
        self.assertFalse(list(self.home.iterdir()))

    def test_settings_preserve_assets(self):
        path=self.home/'window-v2.json'
        asset=self.home/'wardrobe/test.webp'
        asset.parent.mkdir()
        asset.write_bytes(b'ok')
        atomic_json(path,dict(scale=99))
        saved=snapshot(self.home)
        atomic_json(path,dict(scale=150))
        restore_settings(self.home,saved)
        self.assertEqual(read_json(path)['scale'],99)
        self.assertEqual(asset.read_bytes(),b'ok')
        with self.assertRaises(UpdateError):
            restore_settings(self.home,{'../bad':{}})

    def test_recover_interrupted_rotation(self):
        path=self.home/'updates/.previous/record.json'
        atomic_json(path,dict(tag='v0.0.7',date='test',size=1,values={},digest='test'))
        b=Backups(self.home,None,'v0.0.8')
        self.assertEqual(b.info()['tag'],'v0.0.7')

    def test_public_baseline(self):
        records = bundled()
        self.assertEqual([r.tag for r in records], ['v0.0.'+str(i) for i in (47,40,14,8,4,3,2,1)])
        self.assertEqual(records[0].date, '2026-12-21')
        old = Center(self.pet, self.home, '0.0.40')
        self.assertEqual(old.candidate(), records[0])
        self.assertIsNone(Center(self.pet, self.home, '0.0.47').candidate())

    def test_cache_invalid_types_fall_back_to_bundled(self):
        for column, invalid in [('title', []), ('date', 1), ('notes', None), ('preview', 'yes'),
                                ('digest', {}), ('tag', []), ('size', True)]:
            with self.subTest(column=column):
                row = vars(self.release) | {column: invalid}
                atomic_json(self.home/'updates/cache.json', {'checked': 1, 'items': [row]})
                self.assertEqual(Center(self.pet, self.home, '0.0.63').rows, bundled())

    def test_incompatible_release_does_not_hide_history(self):
        r = self.release
        asset = dict(name=r.filename, size=r.size, digest='sha256:'+r.digest, browser_download_url=r.url)
        rows = [None, {}, {'tag_name': [], 'assets': []},
                dict(tag_name=r.tag, assets=[None, dict(asset, size=LIMIT + 1)]),
                dict(tag_name=r.tag, assets=[asset])]
        self.assertEqual([x.tag for x in from_api(rows)], [r.tag])

    def test_release_size_limit_allows_future_growth_up_to_1gib(self):
        from snapshots import MAX_EXTRACT_SIZE
        self.assertEqual(LIMIT, 1024 * 1024**2)
        self.assertGreaterEqual(MAX_EXTRACT_SIZE, 2 * LIMIT)
        h = hashlib.sha256(b'large').hexdigest()
        # Packages above the old 512 MiB mark up to 1 GiB are accepted cleanly.
        big = Release('v0.0.100', '大包', '2026-12-31', '', 640 * 1024**2, h)
        self.assertEqual(big.size, 640 * 1024**2)
        edge = Release('v0.0.100', '上限', '2026-12-31', '', LIMIT, h)
        self.assertEqual(edge.size, LIMIT)
        with self.assertRaises(UpdateError):
            Release('v0.0.100', '超限', '2026-12-31', '', LIMIT + 1, h)

    def test_silent_due_reminder(self):
        self.c.rows = [self.release]
        self.c.set_options(later=1,notify=False)
        received = []
        self.c.notice.connect(received.append)
        self.c.due()
        self.assertEqual(received, [])
        self.assertEqual(self.c.options['later'], 0)

    def test_backup_checks_peak_space_and_keeps_old_slot(self):
        app = self.home/'弗糯糯.app'
        app.mkdir()
        with (app/'large.bin').open('wb') as f:
            f.truncate(230_000_000)
        b = Backups(self.home,app,'v0.0.63')
        old = b.current/'record.json'
        atomic_json(old, {'test':'kept'})
        with patch('snapshots.validate_bundle'), patch('snapshots.run') as run, \
                patch('snapshots.shutil.disk_usage',return_value=Mock(free=400_000_000)):
            with self.assertRaisesRegex(UpdateError,'备份空间不足'):
                b.create()
            run.assert_not_called()
        self.assertEqual(read_json(old), {'test':'kept'})

    def test_compat_variant_tracks_compat_assets_only(self):
        from updates import asset_filename
        tag = 'v0.0.100'
        h_main = hashlib.sha256(b'main').hexdigest()
        h_compat = hashlib.sha256(b'compat').hexdigest()
        main_name = asset_filename(tag, 'main')
        compat_name = asset_filename(tag, 'compat')
        row = dict(tag_name=tag, name=tag, published_at='2026-12-28', body='notes', prerelease=False, assets=[
            dict(name=main_name, size=1000, digest='sha256:'+h_main,
                 browser_download_url=f'{SITE}/releases/download/{tag}/{main_name}'),
            dict(name=compat_name, size=2000, digest='sha256:'+h_compat,
                 browser_download_url=f'{SITE}/releases/download/{tag}/{compat_name}'),
        ])
        m = list(from_api([row], variant='main'))
        c = list(from_api([row], variant='compat'))
        self.assertEqual(len(m), 1)
        self.assertEqual(len(c), 1)
        self.assertEqual((m[0].filename, m[0].digest), (main_name, h_main))
        self.assertEqual((c[0].filename, c[0].digest), (compat_name, h_compat))
        # Compat variant never falls back to a macOS 26-only main asset.
        main_only = dict(row, assets=[row['assets'][0]])
        self.assertEqual(list(from_api([main_only], variant='compat')), [])

    def test_shared_cache_never_cross_contaminates_main_and_compat(self):
        from updates import asset_filename
        h = hashlib.sha256(b'x').hexdigest()
        r_compat = Release('v0.0.100', 't', '2026-12-28', 'n', 1000, h, False, asset_filename('v0.0.100', 'compat'))
        # Compat cache must be ignored by main edition.
        atomic_json(self.home/'updates/cache.json', {'variant': 'compat', 'checked': 1700000000, 'items': [vars(r_compat)]})
        self.assertIsNone(Center(self.pet, self.home, '0.0.70').candidate())
        # Legacy cache without variant field containing compat asset must also be filtered by main.
        atomic_json(self.home/'updates/cache.json', {'checked': 1700000000, 'items': [vars(r_compat)]})
        self.assertIsNone(Center(self.pet, self.home, '0.0.70').candidate())
        # Main cache must be ignored by compat edition.
        r_main = Release('v0.0.100', 't', '2026-12-28', 'n', 1000, h, False, '')
        atomic_json(self.home/'updates/cache.json', {'variant': 'main', 'checked': 1700000000, 'items': [vars(r_main)]})
        with patch('update_center.current_variant', return_value='compat'):
            self.assertIsNone(Center(self.pet, self.home, '0.0.70').candidate())
        # Matching compat cache loads cleanly in compat edition.
        atomic_json(self.home/'updates/cache.json', {'variant': 'compat', 'checked': 1700000000, 'items': [vars(r_compat)]})
        with patch('update_center.current_variant', return_value='compat'):
            cand = Center(self.pet, self.home, '0.0.70').candidate()
            self.assertIsNotNone(cand)
            self.assertEqual(cand.filename, asset_filename('v0.0.100', 'compat'))

    def test_compat_offline_poisoned_cache_and_rate_limit_never_leak_main_builds(self):
        from urllib.error import HTTPError
        import updates
        from updates import asset_filename, discover
        from update_panel import UpdatePanel

        # 1) Fresh offline compat start must not leak main PINNED (v0.0.1..v0.0.47) builds.
        self.assertEqual(bundled('compat'), [])
        with patch('update_center.current_variant', return_value='compat'):
            c_off = Center(self.pet, self.home, '0.0.74')
            self.assertEqual(c_off.rows, [])
            self.assertIsNone(c_off.candidate())
            self.assertEqual(c_off.summary(), '暂无匹配的公开版本')
            panel = UpdatePanel(c_off)
            self.assertEqual(panel.state.text(), '暂无匹配的公开版本')
            panel.deleteLater()

        # 2) Even a poisoned compat cache containing a main PINNED tag (v0.0.47) must be stripped.
        main_v47 = next(r for r in bundled('main') if r.tag == 'v0.0.47')
        atomic_json(self.home/'updates/cache.json', {
            'variant': 'compat', 'checked': 1700000000, 'items': [vars(main_v47)]
        })
        with patch('update_center.current_variant', return_value='compat'):
            c_poison = Center(self.pet, self.home, '0.0.40')
            self.assertEqual(c_poison.rows, [])
            self.assertIsNone(c_poison.candidate())

        # 3) Rate-limited GitHub API (403/429) in compat must NEVER fall back to main Atom PINNED entries.
        err_429 = HTTPError(updates.API, 429, 'rate limited', {'X-RateLimit-Remaining': '0'}, None)
        with patch('updates.read_small', side_effect=err_429), patch.object(updates, '_limited_until', 0):
            with self.assertRaisesRegex(UpdateError, '兼容版'):
                discover('compat')

        # 4) Once PINNED_COMPAT has a verified compat release, bundled/feed/discover serve strictly compat assets.
        h_c = hashlib.sha256(b'compat-v75').hexdigest()
        compat_xml = f'<feed><entry><link href="{SITE}/releases/tag/v0.0.75"/><title>v0.0.75</title></entry></feed>'
        with patch.dict(updates.PINNED_COMPAT, {'v0.0.75': ('兼容正式版', 123456, h_c)}, clear=True):
            b_compat = bundled('compat')
            self.assertEqual(len(b_compat), 1)
            self.assertEqual(b_compat[0].filename, asset_filename('v0.0.75', 'compat'))
            with patch('updates.read_small', return_value=compat_xml):
                rows, _ = feed('compat')
                self.assertEqual(len(rows), 1)
                self.assertEqual((rows[0].tag, rows[0].filename, rows[0].digest),
                                 ('v0.0.75', asset_filename('v0.0.75', 'compat'), h_c))
