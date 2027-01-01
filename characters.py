"""Built-in FuNuonuo appearances, independent of custom outfit pack selection."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap

from snapshots import atomic_json, read_json

NUONUO = 'funuonuo'
NAMES = {NUONUO: '弗糯糯'}
ORIGINAL = 'original'
PANG = 'pang'
APPEARANCES = {ORIGINAL: '原版', PANG: '胖糯糯'}
CHAR_DIR = Path(__file__).resolve().parent / 'work/characters'
PANG_ART = CHAR_DIR / 'pang.png'
PANG_SIDE_ART = CHAR_DIR / 'pang_side.png'
PANG_ARMLESS_ART = CHAR_DIR / 'pang_armless.png'
PANG_ARM_ART = CHAR_DIR / 'pang_arm.png'


def current(root):
    # Legacy profiles that saved a removed character fall back cleanly to FuNuonuo.
    if root:
        read_json(root/'character.json')
    return NUONUO


def remember(root, character=NUONUO):
    if root:
        atomic_json(root/'character.json', {'id': NUONUO})


def appearance(root):
    prefs = read_json(root/'appearance.json') if root else None
    return PANG if isinstance(prefs, dict) and prefs.get(NUONUO) == PANG else ORIGINAL


def remember_appearance(root, value):
    if root:
        atomic_json(root/'appearance.json', {NUONUO: value})


def _load_pang_canvas(path):
    front = QImageReader(str(path)).read()
    if front.width() not in (1179, 1280) or front.height() != 1334 or not front.hasAlphaChannel():
        return QPixmap()
    # The solid silhouette spans y=24..1323. At 705 pixels the head and
    # feet align with y=53 and y=739, leaving room for tap feedback.
    sprite = front.scaledToHeight(705, Qt.SmoothTransformation)
    canvas = QPixmap(736, 800)
    canvas.fill(Qt.transparent)
    with QPainter(canvas) as painter:
        painter.drawImage((canvas.width()-sprite.width())//2, 41, sprite)
    return canvas


def pang_portrait():
    """Place the transparent plush on the red portrait's canvas and contact line."""
    return _load_pang_canvas(PANG_ART)


def pang_side_portrait():
    """Place the 3/4 right-facing side-run plush sprite on the same 736×800 canvas."""
    if not PANG_SIDE_ART.exists():
        return QPixmap()
    return _load_pang_canvas(PANG_SIDE_ART)


def pang_armless_portrait():
    """Place the aligned armless plush chest patch on the same 736×800 canvas."""
    if not PANG_ARMLESS_ART.exists():
        return QPixmap()
    return _load_pang_canvas(PANG_ARMLESS_ART)


def pang_arm_texture():
    """Load the normalized 3D plush capsule arm texture as premultiplied RGBA8888."""
    if not PANG_ARM_ART.exists():
        return QImage()
    img = QImageReader(str(PANG_ARM_ART)).read()
    if img.isNull() or img.width() < 64 or img.height() < 32 or not img.hasAlphaChannel():
        return QImage()
    return img.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
