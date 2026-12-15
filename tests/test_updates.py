import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
from threading import Event
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication
from updates import (Release,number,ordered,from_api,bundled,transfer,Paused,UpdateError,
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
        self.c=Center(self.pet,self.home,'0.0.9')
        self.data=b'abc'*90000
        self.release=Release('v0.0.10','测试','2026-12-14','',len(self.data),hashlib.sha256(self.data).hexdigest())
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
        again=Center(self.pet,self.home,'0.0.9')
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
            self.assertEqual(feed()[0][0].digest,bundled()[0].digest)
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
