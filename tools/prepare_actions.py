"""Build all display clips from the same B portrait and projection."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

from PIL import Image
from PySide6.QtGui import QImage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from actions import BLINK_FRAMES, CATALOG, COUNTS, DRAG
from landing import draw_pose, lift, loop, land, BASE
from prepare_idle import MASTER, PORTRAIT, STUDIO, display, save_frame

LISTEN_SHA256 = '790d2811fac3acbd04e416b27e254b2d6c22eabaaef3695e9871d1f30f28d9f9'
DREAMINA_CLIPS = {k: True for k in CATALOG}
DREAMINA_CLIPS.update({f'P_{k}': False for k in CATALOG})


def build():
    target = ROOT/'work/actions'
    target.mkdir(parents=True, exist_ok=True)
    # Use the 4x lossless B masters, before the original preview's WebP encoding.
    digest = hashlib.sha256()
    for i in range(108):
        digest.update((MASTER/f'frames/{i:03}.png').read_bytes())
    assert digest.hexdigest() == LISTEN_SHA256
    original = QImage(str(PORTRAIT)).convertToFormat(QImage.Format_RGBA8888)
    rest = display(MASTER/'frames/000.png')
    feet = (0,344,368,400)
    fixed = rest.crop(feet).tobytes()
    poses = {'A03a':lift, 'A03b':loop, 'A04':lambda i: land(BASE,i)}
    def convert(key, i):
        if key in DREAMINA_CLIPS:
            path = target / f'{key}-{i:03}.webp'
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            with Image.open(path) as saved:
                assert saved.size == (368, 400) and saved.mode == 'RGBA', (key, i)
                base_key = key[2:] if key.startswith('P_') else key
                if DREAMINA_CLIPS[key] and i in (0, COUNTS[base_key] - 1):
                    assert saved.tobytes() == rest.tobytes(), (key, i)
            from wardrobe import decode
            decode(data, digest, i)
            return digest
        if key in DRAG:
            image = draw_pose(target.parent, original.copy(), poses[key](i))
            raw = Image.frombytes('RGBA', (736,800), bytes(image.constBits()))
            frame = raw.resize((368,400), Image.Resampling.LANCZOS)
        else:
            folder = MASTER/'frames' if key=='I02' else STUDIO/key
            frame = display(folder/f'{i:03}.png')
            assert frame.crop(feet).tobytes() == fixed, (key,i)
            if i==0 or (key!='I02' and i==COUNTS[key]-1):
                assert frame.tobytes()==rest.tobytes(), (key,i)
        return save_frame(target/f'{key}-{i:03}.webp',i,frame)
    eyes = {}
    for i in BLINK_FRAMES:
        frame = display(STUDIO/f'eyes/{i:03}.png')
        base = display(STUDIO/f'A01/{i:03}.png')
        for band in ((0,0,368,85),(0,185,368,400)):
            assert frame.crop(band).tobytes() == base.crop(band).tobytes()
        eyes[i] = save_frame(target/f'eye-{i:03}.webp',i,frame)
    (target/'eyes.json').write_text(json.dumps(eyes))
    manifest = {}
    with ThreadPoolExecutor(4) as workers:
        for key, count in COUNTS.items():
            manifest[key] = list(workers.map(convert, [key]*count, range(count)))
            print(key, count, 'verified', flush=True)
        for key in CATALOG:
            pkey = f'P_{key}'
            count = COUNTS[key]
            manifest[pkey] = list(workers.map(convert, [pkey]*count, range(count)))
            print(pkey, count, 'verified', flush=True)
    assert len(set(manifest['I02'])) >= COUNTS['I02'] - 2
    assert manifest['A03a'][0] == manifest['A04'][-1] == manifest['A02'][0]
    assert manifest['A03a'][-1] == manifest['A03b'][0] == manifest['A04'][0]
    (target/'actions.json').write_text(json.dumps(manifest))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Asset checks require assertions')
    build()
