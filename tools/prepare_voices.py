"""Only stage approved WAVs for local Mac builds."""
import shutil
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from click_voice import NORMAL, PROTEST, source_file

for key in NORMAL + PROTEST:
    src = source_file(key)
    with wave.open(str(src)) as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (24000, 1, 2) or not f.getnframes():
            raise ValueError(f'无效音效 {key}')
    dest = ROOT/'work/voices'/f'{key}.wav'
    dest.parent.mkdir(exist_ok=True)
    shutil.copyfile(src, dest)
