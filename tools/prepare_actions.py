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

DRAG = '03_提起与悬空/A03A04_v1.0_拖动整组/'
SOURCES = {
    'A03a': (DRAG+'A03a',12),
    'A03b': (DRAG+'A03b',48),
    'A04': (DRAG+'A04',24),
    'A02': ('02_点击/A02_v1.2_全身挥手/frames', 48),
    'I01': ('01_待机/I01_v1.1_好奇歪头/frames', 72),
    'I04': ('01_待机/I04_v1.0_困到点头/frames', 120),
}


def build():
    target = ROOT/'work/actions'
    target.mkdir(parents=True, exist_ok=True)
    source = ROOT/'local/第一阶段'
    base = Image.open(source/'01_待机/A01_v1.0_红衣原画分层/frames/000.png')
    feet = (0, 1134, 1205, 1305)
    baseline = base.crop(feet).tobytes()
    original = base.tobytes()
    manifest = {}
    for key, (folder, count) in SOURCES.items():
        def convert(i):
            im = Image.open(source/folder/f'{i:03}.png')
            assert im.mode == 'RGBA' and im.size == base.size
            if not folder.startswith(DRAG):
                assert im.crop(feet).tobytes() == baseline
                if i in (0, count-1):
                    assert im.tobytes() == original
            out = target/f'{key}-{i:03}.webp'
            scaled = im.resize((368,400), Image.Resampling.LANCZOS)
            scaled.save(out, lossless=True, method=2, exact=True)
            data = out.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            assert Image.open(out).tobytes() == scaled.tobytes()
            return digest
        with ThreadPoolExecutor(4) as workers:
            manifest[key] = list(workers.map(convert, range(count)))
        for i, digest in enumerate(manifest[key]):
            decode((target/f"{key}-{i:03}.webp").read_bytes(), digest, i)
        print(key, count, 'verified', flush=True)
    assert manifest['A03a'][0] == manifest['A04'][-1] == manifest['A02'][0]
    assert manifest['A03a'][-1] == manifest['A03b'][0] == manifest['A04'][0]
    (target/'actions.json').write_text(json.dumps(manifest))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Asset checks require assertions')
    build()
