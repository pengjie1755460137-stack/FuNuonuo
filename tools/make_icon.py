"""Package the existing transparent portrait as a multi-resolution macOS icon."""
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageOps


def build(work):
    work = Path(work)
    target = work/'FuNuonuo.icns'
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        icons = Path(tmp)/'FuNuonuo.iconset'
        icons.mkdir()
        with Image.open(work/'red/正面.png') as portrait:
            art = portrait.convert('RGBA')
            for points in (16, 32, 128, 256, 512):
                for scale, suffix in ((1, ''), (2, '@2x')):
                    pixels = points * scale
                    image = ImageOps.pad(art, (pixels, pixels), method=Image.Resampling.LANCZOS)
                    image.save(icons/f'icon_{points}x{points}{suffix}.png')
        out = Path(tmp)/target.name
        subprocess.run(['/usr/bin/iconutil', '-c', 'icns', '-o', out, icons], check=True)
        out.replace(target)
    return target
