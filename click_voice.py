"""Local voice responses for completed left clicks on the pet."""
import ctypes
import logging
import random
import sys
from pathlib import Path

NORMAL = ('V06-08', 'V06-14', 'V06-19', 'V06-03', 'V06-04', 'V06-07',
          'V02-01', 'V06-01', 'V06-15')
PROTEST = ('V02-03', 'V02-04', 'V06-10', 'V01-07')
THRESHOLDS = (10, 15, 20, 60)
ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'local/互动音效/点击语音B版'
log = logging.getLogger('pet')


def source_file(key):
    matches = list(SOURCE.glob(f'*/{key}_*.wav'))
    if len(matches) != 1:
        raise FileNotFoundError(f'{key} 需要唯一的人声音效文件')
    return matches[0]


class MacVoice:
    def __init__(self, volume=0.65):
        self.volume = volume
        self._paths = {}
        base = ROOT if getattr(sys, 'frozen', False) else ROOT/'work'
        self.lib = ctypes.CDLL(str(base/'voice.dylib'))
        self.lib.playVoice.argtypes = [ctypes.c_char_p, ctypes.c_float]
        self.lib.playVoice.restype = ctypes.c_int
        self.lib.voicePlaying.argtypes = []
        self.lib.voicePlaying.restype = ctypes.c_int
        self.lib.stopVoice.argtypes = []
        self.lib.stopVoice.restype = None
        if hasattr(self.lib, 'warmVoice'):
            self.lib.warmVoice.argtypes = [ctypes.c_char_p, ctypes.c_float]
            self.lib.warmVoice.restype = None

    def _path(self, key):
        path = self._paths.get(key)
        if path is not None:
            return path
        if getattr(sys, 'frozen', False):
            path = ROOT/'voices'/f'{key}.wav'
        elif not SOURCE.is_dir() and key in NORMAL + PROTEST:
            path = ROOT/'work/voices'/f'{key}.wav'
        else:
            path = source_file(key)
        self._paths[key] = path
        return path

    def warm(self):
        if not hasattr(self.lib, 'warmVoice'):
            return
        for key in NORMAL + PROTEST:
            try:
                self.lib.warmVoice(bytes(self._path(key)), self.volume)
            except OSError:
                pass

    def playing(self):
        return bool(self.lib.voicePlaying())

    def stop(self):
        self.lib.stopVoice()

    def play(self, key):
        return bool(self.lib.playVoice(bytes(self._path(key)), self.volume))


class ClickVoice:
    def __init__(self, player=None):
        self.player = player
        self.count = 0
        self.last_ms = None
        self.current = None
        self.tier = 0

    def reset(self):
        self.last_ms = self.current = None
        self.count = 0
        self.tier = 0
        if self.player:
            self.player.stop()

    def click(self, now_ms, *, silent=False):
        if self.last_ms is None or not 10 <= now_ms - self.last_ms <= 5000:
            self.count = 0
        self.last_ms = now_ms
        self.count += 1
        self.tier = tier = sum(self.count >= n for n in THRESHOLDS)
        if silent or not self.player:
            return
        key = PROTEST[tier - 1] if tier else random.choice(NORMAL)
        try:
            if self.player.play(key):
                self.current = tier
                return key
        except OSError:
            pass
        log.warning('点击音效 %s 播放失败', key)
