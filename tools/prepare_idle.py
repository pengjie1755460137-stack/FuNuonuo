"""Render the built-in outfit on the approved B rig, leaving all masters untouched."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wardrobe import builtin_manifest, SOURCE, decode

MASTER = ROOT/'local/待机实验/左右寻声-重制02-腰裙微调'
TARGET = ROOT/'work/idle'
STUDIO = ROOT/'work/red-motion'
PORTRAIT = ROOT/'work/red/正面.png'


def render():
    checks = {
        MASTER/'src/red.png': '2c5f01f7bb18964f70bd0783a0411facdd789e56a3cc34b22947b611bd734091',
        MASTER/'src/rig.cpp': 'edffe05506989a93dabb88a52b46064053f3bf9b3e197f82cd31ea4980b40205',
        MASTER/'frames/000.png': SOURCE,
        ROOT/'local/第一阶段/01_待机/I01_v1.1_好奇歪头/src/tracks.h':
            'eee635b2a3cc7b92a8314e692c2d908449dacba5b1f04619ec4c9cbfca0fa60b',
        ROOT/'local/第一阶段/02_点击/A02_v1.2_全身挥手/src/tracks.h':
            'cecb8c0b0ee28ef2297e536f3c6aa2e748c720479afacfc813edbacbcf37f173',
    }
    for path, digest in checks.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    STUDIO.mkdir(parents=True, exist_ok=True)
    renderer = STUDIO/'render'
    subprocess.run(['clang++', '-std=c++17', '-O3', ROOT/'tools/red_motion.cpp',
                    '-framework', 'CoreGraphics', '-framework', 'CoreFoundation',
                    '-framework', 'ImageIO', '-o', renderer], check=True)
    def job(item):
        key, count = item
        output = STUDIO/key
        output.mkdir(exist_ok=True)
        subprocess.run([renderer, key, '0', str(count), output], cwd=MASTER,
                       env={k:v for k,v in os.environ.items() if k != 'BLOCK'}, check=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(job, [('A01',121), ('I01',72), ('I04',120), ('A02',48), ('I05',84), ('A05',54),
                            ('A06',48), ('A07',54), ('A08',56), ('A09',46), ('A10',60), ('A11',56),
                            ('E01',156), ('E02',174), ('E03',432), ('eyes',98)]))


def aligned(path):
    with Image.open(path) as im:
        assert im.mode == 'RGBA' and im.size == (736,800)
        assert im.getchannel('A').getbbox()[1] > 4
        # Preserve the existing y=371 Retina baseline.
        return im.crop((0,4,736,804))


def display(path):
    return aligned(path).resize((368,400), Image.Resampling.LANCZOS)


def save_frame(path, i, frame):
    frame.save(path, lossless=True, quality=100, method=5, exact=True)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with Image.open(path) as saved:
        assert saved.tobytes() == frame.tobytes()
    decode(data, digest, i)
    return digest


def build():
    render()
    TARGET.mkdir(exist_ok=True, parents=True)
    PORTRAIT.parent.mkdir(exist_ok=True, parents=True)
    ref = aligned(MASTER/'frames/000.png')
    ref.save(PORTRAIT)
    for n in (0,120):
        assert aligned(STUDIO/f'A01/{n:03}.png').tobytes() == ref.tobytes()
    rest = display(MASTER/'frames/000.png')
    feet = (0,324,368,400)
    def convert(i):
        frame = display(STUDIO/f'A01/{i:03}.png')
        assert frame.crop(feet).tobytes() == rest.crop(feet).tobytes(), i
        return save_frame(TARGET/f'{i:03}.webp', i, frame)
    with ThreadPoolExecutor(4) as pool:
        hashes = list(pool.map(convert, range(120)))
    assert len(set(hashes)) == 120
    (TARGET/'manifest.json').write_text(json.dumps(builtin_manifest(hashes),indent=2))
    print('B · A01 120 frames, fixed feet, exact loop and portrait OK', flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Asset checks require assertions')
    build()
