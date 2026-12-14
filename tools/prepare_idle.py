"""Read-only checks on A01 v1.0, then build the 2x display cache."""
import hashlib
import sys
import json
from pathlib import Path

from PIL import Image
from PySide6.QtGui import QImage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wardrobe import builtin_manifest, SOURCE as APPROVED_HASH
SOURCE = ROOT / "local/第一阶段/01_待机/A01_v1.0_红衣原画分层"
TARGET = ROOT / 'work/idle'
PORTRAIT = ROOT / 'local/角色基准/01_弗糯糯红衣/正面.png'


def verify():
    names = {f'frames/{n:03}.png' for n in range(120)}
    assert {str(p.relative_to(SOURCE)) for p in (SOURCE/'frames').glob('*.png')} == names
    names.update(['A01_透明循环.apng', 'A01_预览.mp4'])
    hashes = {}
    for line in (SOURCE/'QA/SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ')
        assert name in names
        with (SOURCE/name).open('rb') as f:
            assert hashlib.file_digest(f, 'sha256').hexdigest() == digest, name
        hashes[name] = digest
    assert set(hashes) == names
    base = Image.open(PORTRAIT).convert('RGBA')
    feet = (0, 1052, 1205, 1305)
    apng = Image.open(SOURCE/'A01_透明循环.apng')
    assert apng.n_frames == 120 and apng.info['loop'] == 0
    head, eyes, frames = [], [], set()
    for n in range(120):
        apng.seek(n)
        assert abs(apng.info['duration'] - 1000/24) < .001
        im = Image.open(SOURCE/f'frames/{n:03}.png')
        assert im.mode == 'RGBA' and im.size == (1205, 1305)
        assert apng.tobytes() == im.tobytes()
        if not n:
            assert im.tobytes() == base.tobytes()
        assert im.crop(feet).tobytes() == base.crop(feet).tobytes()
        frames.add(hashlib.sha256(im.tobytes()).digest())
        alpha = im.crop((520,0,680,170)).getchannel('A')
        head.append(sum(i*v for i,v in enumerate(alpha.histogram())) / (255*160))
        eyes.append(sum(r>g+40 and b>g+10 for r,g,b in im.crop((430,430,770,555)).convert('RGB').get_flattened_data()))
    assert len(frames)==120 and eyes[75]==0 and eyes[79]>.95*eyes[0]
    print('122 checksums, 120 unique RGBA frames, APNG, frame zero and y>=1052 OK',
          'peak',head.index(max(head)),max(head)-head[0], 'iris count',eyes[72:80],flush=True)
    return hashes['A01_透明循环.apng']


def build():
    assert verify() == APPROVED_HASH
    TARGET.mkdir(exist_ok=True,parents=True)
    hashes = []
    for n in range(120):
        src = Image.open(SOURCE/f'frames/{n:03}.png')
        frame = src.resize((368,400), Image.Resampling.LANCZOS)
        path = TARGET/f'{n:03}.webp'
        frame.save(path,lossless=True,method=2,exact=True)
        assert Image.open(path).tobytes()==frame.tobytes()
        assert not QImage(str(path)).isNull()
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
    (TARGET/'manifest.json').write_text(json.dumps(builtin_manifest(hashes),indent=2))
    print(sum(p.stat().st_size for p in TARGET.iterdir()),'bytes')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError("Run without -O for asset validation")
    build()
