"""Build verified 2x frames from the independent red outfit masters."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wardrobe import decode
from actions import COUNTS

LISTEN = ROOT/'local/待机实验/左右寻声-重制02-腰裙微调/腰裙微调B.webp'
LISTEN_SHA256 = '4395f5a51dc3956a8f3ddb2c686e5e7e207843c93b5bfb0112a223445bd5ab1d'

DRAG = '03_提起与悬空/A03A04_v1.0_拖动整组/'
SOURCES = {
    'A03a': (DRAG+'A03a',12),
    'A03b': (DRAG+'A03b',48),
    'A04': (DRAG+'A04',24),
    'A02': ('02_点击/A02_v1.2_全身挥手/frames', 48),
    'I01': ('01_待机/I01_v1.1_好奇歪头/frames', 72),
    'I04': ('01_待机/I04_v1.0_困到点头/frames', 120),
}


def save_frame(target, key, i, frame):
    out = target/f'{key}-{i:03}.webp'
    frame.save(out, lossless=True, method=2, exact=True)
    data = out.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with Image.open(out) as saved:
        assert saved.tobytes() == frame.tobytes()
    decode(data, digest, i)
    return digest


def prepare_listen(target):
    # The chosen Retina master is already at display resolution. Split it
    # sequentially so WebP delta frames are composited before random access.
    assert hashlib.sha256(LISTEN.read_bytes()).hexdigest() == LISTEN_SHA256
    digests = []
    with Image.open(LISTEN) as clip:
        assert clip.n_frames == COUNTS['I02'] and clip.size == (368,400)
        for i in range(clip.n_frames):
            clip.seek(i)
            clip.load()
            assert clip.mode == 'RGBA'
            assert clip.info['duration'] == round((i+1)*1000/24) - round(i*1000/24)
            # Exactly two transparent rows separate the B and A01 baselines.
            assert clip.getchannel('A').getbbox()[1] >= 2
            frame = clip.crop((0, 2, 368, 402))
            # Transparent WebP pixels can have different invisible RGB values.
            shoes = frame.crop((0, 348, 368, 400)).convert('RGBa').tobytes()
            if i == 0:
                fixed = shoes
            assert shoes == fixed
            for x in (0, 184):
                foot = frame.getchannel('A').crop((x, 0, x+184, 400))
                assert foot.point(lambda a: 255 if a >= 128 else 0).getbbox()[3] == 371
            digests.append(save_frame(target, 'I02', i, frame))
    assert len(set(digests)) == COUNTS['I02']
    print('I02 · 左右寻声 B', len(digests), 'verified', flush=True)
    return digests


def build():
    target = ROOT/'work/actions'
    target.mkdir(parents=True, exist_ok=True)
    source = ROOT/'local/第一阶段'
    base = Image.open(source/'01_待机/A01_v1.0_红衣原画分层/frames/000.png')
    feet = (0, 1134, 1205, 1305)
    baseline = base.crop(feet).tobytes()
    original = base.tobytes()
    manifest = {'I02': prepare_listen(target)}
    for key, (folder, count) in SOURCES.items():
        def convert(i):
            im = Image.open(source/folder/f'{i:03}.png')
            assert im.mode == 'RGBA' and im.size == base.size
            if not folder.startswith(DRAG):
                assert im.crop(feet).tobytes() == baseline
                if i in (0, count-1):
                    assert im.tobytes() == original
            scaled = im.resize((368,400), Image.Resampling.LANCZOS)
            return save_frame(target, key, i, scaled)
        with ThreadPoolExecutor(4) as workers:
            manifest[key] = list(workers.map(convert, range(count)))
        print(key, count, 'verified', flush=True)
    assert {key: len(values) for key, values in manifest.items()} == COUNTS
    assert manifest['A03a'][0] == manifest['A04'][-1] == manifest['A02'][0]
    assert manifest['A03a'][-1] == manifest['A03b'][0] == manifest['A04'][0]
    (target/'actions.json').write_text(json.dumps(manifest))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Asset checks require assertions')
    build()
