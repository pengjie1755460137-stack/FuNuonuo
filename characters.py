"""Built-in people, independent of the user's FuNuonuo outfit selection."""
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QBitmap, QImage, QImageReader, QPainter, QPixmap, QRegion

from snapshots import atomic_json, read_json

NUONUO = 'funuonuo'
PHOEBE = 'phoebe'
NAMES = {NUONUO: '弗糯糯', PHOEBE: '菲比啾比'}
ORIGINAL = 'original'
PANG = 'pang'
APPEARANCES = {ORIGINAL: '原版', PANG: '胖糯糯'}
SHEET = Path(__file__).resolve().parent / 'work/characters/phoebe.jpg'
PANG_ART = SHEET.with_name('pang.png')
PANG_SIDE_ART = SHEET.with_name('pang_side.png')


def current(root):
    prefs = read_json(root/'character.json') if root else None
    return PHOEBE if isinstance(prefs, dict) and prefs.get('id') == PHOEBE else NUONUO


def remember(root, character):
    if root:
        atomic_json(root/'character.json', {'id': character})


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


def phoebe_portrait():
    """Render just the front sprite on the same 184×200 logical canvas as A01."""
    reader = QImageReader(str(SHEET))
    if reader.size() != QSize(2048, 1152):
        return QPixmap()
    reader.setClipRect(QRect(46, 200, 558, 716))
    front = reader.read()
    if front.isNull():
        return QPixmap()
    # Use the closed ink contour for clipping. Only outside-connected
    # pixels are transparent, so the white coat, hat and socks stay solid.
    ink = front.convertToFormat(QImage.Format_Mono, Qt.ThresholdDither)
    mask = QRegion(QBitmap.fromImage(ink.createHeuristicMask()))
    if not mask.contains(front.rect().center()):
        return QPixmap()
    canvas = QPixmap(736, 800)
    canvas.fill(Qt.transparent)
    with QPainter(canvas) as painter:
        painter.translate(89, 38)
        painter.setClipRegion(mask)
        painter.drawImage(0, 0, front)
    return canvas
