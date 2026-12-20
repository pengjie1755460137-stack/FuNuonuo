import unittest
from unittest.mock import Mock, patch

from click_voice import ClickVoice, NORMAL, PROTEST, SOURCE, source_file


class VoiceTests(unittest.TestCase):
    @unittest.skipUnless(SOURCE.parent.is_dir(), 'requires local recording assets')
    def test_approved_b_set(self):
        import hashlib
        # Pin the exact files heard in the B column, including their voice IDs.
        digest = hashlib.sha256()
        for key in sorted(NORMAL + PROTEST):
            digest.update(key.encode() + source_file(key).read_bytes())
        self.assertEqual(digest.hexdigest(),
                         '0ac72a551ccb0b739c7f3e17e3a7362477aef53964c28dfad56eb7131ee495ac')

    @unittest.skipUnless(SOURCE.parent.is_dir(), 'requires local recording assets')
    def test_remastered_clips(self):
        import struct
        import wave
        for key in NORMAL + PROTEST:
            with self.subTest(key=key):
                path = source_file(key)
                previous = SOURCE.parent/'人声版'/path.relative_to(SOURCE)
                with wave.open(str(path)) as f, wave.open(str(previous)) as old:
                    self.assertEqual(f.getparams(), old.getparams())
                    data = f.readframes(f.getnframes())
                    self.assertNotEqual(data, old.readframes(old.getnframes()))
                    samples = struct.unpack(f'<{f.getnframes()}h', data)
                    self.assertEqual((samples[0], samples[-1]), (0, 0))
                    self.assertTrue(0 < max(map(abs, samples)) < 32767)

    def setUp(self):
        self.player = Mock()
        self.player.playing.return_value = False
        self.voice = ClickVoice(self.player)

    def test_all_clicks(self):
        with patch('click_voice.random.choice', side_effect=NORMAL) as choose:
            heard = [self.voice.click(n*100) for n in range(70)]
        self.assertEqual(choose.call_count, 9)
        self.assertEqual(heard[:9], list(NORMAL))
        self.assertEqual(heard[9:14], ['V02-03']*5)
        self.assertEqual(heard[14:19], ['V02-04']*5)
        self.assertEqual(heard[19:59], ['V06-10']*40)
        self.assertEqual(heard[59:], ['V01-07']*11)

    def test_intervals(self):
        for now, count in [(0,1),(10,2),(1010,3),(1019,1),(2020,2),(7020,3),(12021,1)]:
            self.voice.click(now)
            self.assertEqual(self.voice.count,count)

    def test_five_seconds_renewed_each_click(self):
        for n in range(9):
            self.assertIn(self.voice.click(n * 5000), NORMAL)
        self.assertEqual(self.voice.click(45000), 'V02-03')
        self.assertIn(self.voice.click(50001), NORMAL)
        self.assertEqual(self.voice.count, 1)

    def test_fast_and_break(self):
        self.player.playing.return_value = True
        heard = [(n,key) for n in range(1,27) if (key:=self.voice.click(n*10))]
        self.assertIn(heard[0][1], NORMAL)
        self.assertEqual(len(heard), 26)
        self.assertEqual(self.player.play.call_count,26)
        self.assertIn(self.voice.click(5261), NORMAL)
        self.voice.reset()
        self.player.stop.assert_called_once()
        self.assertEqual(self.voice.count,0)

    def test_failed_sound_is_optional(self):
        self.player.play.side_effect = FileNotFoundError()
        with self.assertLogs('pet', level='WARNING'):
            self.assertIsNone(self.voice.click(100))
        self.assertIsNone(ClickVoice().click(100))

    def test_tier_tracks_without_player_and_resets(self):
        silent = ClickVoice()
        tiers = []
        for n in range(1, 66):
            self.assertIsNone(silent.click(n * 100))
            tiers.append(silent.tier)
        self.assertEqual(tiers[0], 0)
        self.assertEqual(tiers[8], 0)
        self.assertEqual(tiers[9], 1)
        self.assertEqual(tiers[14], 2)
        self.assertEqual(tiers[19], 3)
        self.assertEqual(tiers[59], 4)
        self.assertEqual(tiers[64], 4)
        silent.click(65 * 100 + 5001)
        self.assertEqual((silent.count, silent.tier), (1, 0))
        silent.click(65 * 100 + 5001 + 100)
        silent.reset()
        self.assertEqual((silent.count, silent.tier), (0, 0))

    @unittest.skipUnless(SOURCE.parent.is_dir(), 'requires local recording assets')
    def test_mac_voice_warm_and_cached_play(self):
        import sys
        import time
        from pathlib import Path
        from click_voice import MacVoice
        if sys.platform != 'darwin' or not Path('work/voice.dylib').exists():
            self.skipTest('requires macOS voice.dylib')
        mv = MacVoice(volume=0.0)
        mv.warm()
        time.sleep(0.25)
        for key in NORMAL[:4] + PROTEST[:2]:
            self.assertTrue(mv.play(key), key)
        mv.stop()
        self.assertFalse(mv.playing())
