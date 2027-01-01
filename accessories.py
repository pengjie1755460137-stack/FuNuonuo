"""Extensible per-skin accessory system (sunglasses + Phrolova conductor baton) with tracking and equip animations."""
from collections import OrderedDict
import json
import logging
import math
from pathlib import Path
import sys
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from characters import APPEARANCES, ORIGINAL, PANG
from snapshots import atomic_json, read_json
from wardrobe import decode, file_bytes

log = logging.getLogger('pet')

SUNGLASSES = 'sunglasses'
BATON = 'baton'
TRANSITION_ON = 'ACC_ON'
TRANSITION_OFF = 'ACC_OFF'
TRANSITION_KEYS = frozenset({TRANSITION_ON, TRANSITION_OFF})
TRANSITION_FPS = 30
TRANSITION_COUNT = 97
BATON_SUMMON_S = 0.78
BATON_DISSOLVE_S = 0.62
CACHE_LIMIT = 36

CATALOG = {
    SUNGLASSES: {
        'name': '墨镜',
        'slot': 'eyes',
        'clip': 'X01',
        'pang_clip': 'P_X01',
        'fps': TRANSITION_FPS,
        'count': TRANSITION_COUNT,
    },
    BATON: {
        'name': '指挥棒',
        'slot': 'companion',
        'effect': 'petal_summon',
    },
}

SPRITE_FILES = (
    'glasses_red_front.png',
    'glasses_red_side.png',
    'glasses_pang_front.png',
    'glasses_pang_side.png',
    'baton_red.png',
    'baton_pang.png',
)

DEFAULT_ANCHORS = {
    ORIGINAL: {'cx': 183.0, 'cy': 155.0, 'w': 160.0, 'side_cx': 212.0, 'side_cy': 150.0, 'side_w': 112.0, 'side_sy': 1.06},
    PANG: {'cx': 183.0, 'cy': 179.0, 'w': 214.0, 'side_cx': 288.0, 'side_cy': 163.0, 'side_w': 162.0, 'side_sy': 1.06},
}

# Calibrated HAND-HELD conductor baton anchors in 368x400 logical space (Qt CW degrees).
# Pivoted directly at the measured lower-shaft grip point (grip_u, grip_v) inside the hand/paw socket!
BATON_ANCHORS = {
    ORIGINAL: {
        'hx': 109.0, 'hy': 274.0, 'h': 154.0, 'ang': -26.0,
        'grip_u': 0.415, 'grip_v': 0.770,
        'cap_ox': 1.5, 'cap_oy': 1.0, 'cap_rx': 8.5, 'cap_ry': 7.5,
        'handoff_hx': 112.0, 'handoff_hy': 256.0, 'handoff_ang': -32.0,
    },
    PANG: {
        'hx': 101.0, 'hy': 248.0, 'h': 150.0, 'ang': -22.0,
        'grip_u': 0.550, 'grip_v': 0.790,
        'cap_ox': 2.0, 'cap_oy': 1.5, 'cap_rx': 17.5, 'cap_ry': 15.0,
        'side_paw_x': 224.0, 'side_paw_y': 231.0, 'side_h': 148.0, 'side_ang': -38.0,
        'side_grip_v': 0.805, 'side_cap_ox': 3.0, 'side_cap_oy': 2.0, 'side_cap_rx': 18.5, 'side_cap_ry': 16.0,
        'handoff_hx': 114.0, 'handoff_hy': 254.0, 'handoff_ang': -28.0,
    },
}

# Two-handed / prop / mouth-cover / arms-crossed clips where hands are physically occupied:
# baton smoothly stows into crimson spider-lily petals at start and coalesces back into hand at end (0 clipping!).
OCCUPIED_HAND_CLIPS = frozenset({
    'E01', 'E02', 'E03', 'E04', 'I05', 'A11',
    'P_E01', 'P_E02', 'P_E03', 'P_E04', 'P_I05', 'P_A11',
})

# Pang portrait-to-canvas constants mirrored from tools/pang.cpp
_PANG_K = 705.0 / 1334.0
_PANG_PIVOT_X = 660.0
_PANG_PIVOT_Y = 1090.0

_PETAL_COLORS = (
    QColor(228, 34, 62),
    QColor(246, 74, 96),
    QColor(202, 24, 52),
    QColor(255, 134, 152),
)


def _smooth(x):
    u = max(0.0, min(1.0, float(x)))
    return u * u * (3.0 - 2.0 * u)


def _ease_out_back(x):
    u = max(0.0, min(1.0, float(x)))
    c1 = 1.70158
    c3 = c1 + 1.0
    t = u - 1.0
    return 1.0 + c3 * t * t * t + c1 * t * t


def _mix(a, b, t):
    return a + (b - a) * t


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _env_smooth(p, a, b, c, d):
    return _smooth((p - a) / max(1e-5, b - a)) * (1.0 - _smooth((p - c) / max(1e-5, d - c)))


def _e05_handoff(clip_key, frame_idx):
    """Return (alpha, blend_inward) so held baton seamlessly hands off into E05/P_E05 staff."""
    i = int(frame_idx)
    if clip_key == 'E05':
        fade_start, fade_end = 0, 15
        return_start, return_end = 140, 156
    elif clip_key == 'P_E05':
        fade_start, fade_end = 0, 18
        return_start, return_end = 140, 156
    else:
        return 1.0, 0.0
    if i <= fade_end:
        t = _smooth((i - fade_start) / max(1.0, float(fade_end - fade_start)))
        return 1.0 - t, t
    if i < return_start:
        return 0.0, 1.0
    t = _smooth((i - return_start) / max(1.0, float(return_end - return_start)))
    return t, 1.0 - t


def _occupied_stow(frame_idx, total):
    """Return (alpha, stow_fx) for temporary petal stow when both hands are occupied.
    stow_fx is None or (equip_bool, progress_u) for subtle petal puff at start/end.
    """
    n = max(1, int(total))
    i = max(0, min(n - 1, int(frame_idx)))
    fade_out = min(14, max(8, n // 10))
    fade_in = min(16, max(10, n // 8))
    if i <= fade_out:
        u = i / max(1.0, float(fade_out))
        return 1.0 - _smooth(min(1.0, u * 1.25)), (False, u)
    ret_start = n - 1 - fade_in
    if i < ret_start:
        return 0.0, None
    u = (i - ret_start) / max(1.0, float(fade_in))
    return _smooth(max(0.0, (u - 0.12) / 0.88)), (True, u)


def _petal_path(length, width):
    """Slender curved spider-lily petal teardrop centered at origin pointing along +x."""
    path = QPainterPath()
    path.moveTo(-length * 0.45, 0.0)
    path.cubicTo(-length * 0.10, -width * 0.95, length * 0.35, -width * 0.55, length * 0.55, -width * 0.12)
    path.cubicTo(length * 0.30, width * 0.48, -length * 0.12, width * 0.65, -length * 0.45, 0.0)
    return path


def load_equipped(root):
    """Read per-skin equipped accessories from wardrobe/accessories.json safely."""
    state = {skin: [] for skin in APPEARANCES}
    if not root:
        return state
    raw = read_json(Path(root) / 'accessories.json')
    if not isinstance(raw, dict):
        return state
    for skin in APPEARANCES:
        items = raw.get(skin)
        if isinstance(items, list):
            seen = []
            for key in items:
                if isinstance(key, str) and key in CATALOG and key not in seen:
                    seen.append(key)
            state[skin] = seen
    return state


def save_equipped(root, state):
    if not root:
        return
    clean = {}
    for skin in APPEARANCES:
        items = state.get(skin, [])
        clean[skin] = [k for k in items if k in CATALOG]
    atomic_json(Path(root) / 'accessories.json', clean)


def _folder_for(idle_folder):
    if getattr(sys, 'frozen', False):
        return Path(__file__).resolve().parent / 'accessories'
    return Path(idle_folder).parent / 'accessories'


class Accessories:
    """Manages per-skin equipped accessories, sprites, head tracks, and put-on/take-off clips."""

    def __init__(self, idle, folder=None):
        self.idle = idle
        self.folder = Path(folder) if folder is not None else _folder_for(idle.library.bundled)
        root = getattr(getattr(idle, 'library', None), 'root', None)
        self.state = load_equipped(root)
        self._manifest = None
        self._tracks = None
        self._occ_index = None
        self._occ_atlas = None
        self._sprites = {}
        self._icons = {}
        self._red_side_rig_img = None
        self._clip_cache = OrderedDict()
        self._scratch = {}
        self._gl_scratch = {}
        self._baton_fx = None
        self._fx_timer = QTimer(idle if isinstance(idle, QObject) else None)
        self._fx_timer.setInterval(33)
        self._fx_timer.timeout.connect(self._tick_static_fx)

    def _active_look(self, look=None):
        if look in APPEARANCES:
            return look
        return PANG if getattr(self.idle, 'is_pang', False) else ORIGINAL

    def equipped(self, look=None):
        return tuple(self.state.get(self._active_look(look), ()))

    def has(self, acc_key=SUNGLASSES, look=None):
        return acc_key in self.state.get(self._active_look(look), ())

    def active_any(self, look=None):
        return bool(self.state.get(self._active_look(look), ()))

    def stop_fx(self):
        self._baton_fx = None
        self._fx_timer.stop()

    def _tick_static_fx(self):
        idle = self.idle
        pet = getattr(idle, 'pet', None)
        if not self._baton_fx or pet is None or not pet.isVisible() or idle.timer.isActive():
            self._fx_timer.stop()
            return
        t0, equip, skin = self._baton_fx
        dur = BATON_SUMMON_S if equip else BATON_DISSOLVE_S
        if time.monotonic() - t0 >= dur:
            self._baton_fx = None
            self._fx_timer.stop()
        pet.picture = self.apply_rest(idle.still, skin)
        pet.update()

    def trim(self):
        self.stop_fx()
        self._clip_cache.clear()
        self._scratch.clear()
        self._gl_scratch.clear()

    def _ensure_manifest(self):
        if self._manifest is None:
            data = read_json(self.folder / 'manifest.json', {})
            self._manifest = data if isinstance(data, dict) else {}
        return self._manifest

    def _ensure_tracks(self):
        if self._tracks is None:
            data = read_json(self.folder / 'tracks.json', {})
            if isinstance(data, dict) and isinstance(data.get('clips'), dict):
                self._tracks = data
            else:
                self._tracks = {'anchors': DEFAULT_ANCHORS, 'clips': {}}
        return self._tracks

    def _occlusion_for(self, clip_key, frame_idx):
        """Return (atlas_alpha_qimage, [x0, y0, mw, mh, ax, ay]) if foreground occludes glasses."""
        if self._occ_index is None:
            idx = read_json(self.folder / 'occlusions.json', {})
            self._occ_index = idx if isinstance(idx, dict) else {}
        clip_map = self._occ_index.get(clip_key)
        if not clip_map:
            return None
        entry = clip_map.get(str(int(frame_idx)))
        if not entry or len(entry) != 6:
            return None
        if self._occ_atlas is None:
            path = self.folder / 'occlusions.png'
            if not path.is_file():
                self._occ_atlas = False
                return None
            try:
                manifest = self._ensure_manifest()
                digest = (manifest.get('occlusions') or {}).get('atlas')
                data = file_bytes(path)
                if digest:
                    import hashlib
                    if hashlib.sha256(data).hexdigest() != digest:
                        log.warning('配饰遮罩校验失败')
                        self._occ_atlas = False
                        return None
                raw = QImage.fromData(data, 'PNG')
                if raw.isNull():
                    self._occ_atlas = False
                    return None
                self._occ_atlas = raw.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            except (OSError, ValueError, TypeError):
                self._occ_atlas = False
                return None
        if not self._occ_atlas:
            return None
        return self._occ_atlas, entry

    def anchor(self, look=None):
        skin = self._active_look(look)
        tracks = self._ensure_tracks()
        anchors = tracks.get('anchors', {})
        return anchors.get(skin, DEFAULT_ANCHORS[skin])

    def _sprite_image(self, filename):
        img = self._sprites.get(filename)
        if img is not None:
            return img
        path = self.folder / filename
        if not path.is_file():
            return None
        try:
            manifest = self._ensure_manifest()
            digest = (manifest.get('sprites') or {}).get(filename)
            data = file_bytes(path)
            if digest:
                import hashlib
                if hashlib.sha256(data).hexdigest() != digest:
                    log.warning('配饰贴图校验失败 %s', filename)
                    return None
            im = QImage.fromData(data, 'PNG')
            if im.isNull():
                return None
            im = im.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            self._sprites[filename] = im
            return im
        except (OSError, ValueError, TypeError):
            log.warning('配饰贴图读取失败 %s', filename)
            return None

    def front_sprite(self, look=None):
        skin = self._active_look(look)
        name = 'glasses_pang_front.png' if skin == PANG else 'glasses_red_front.png'
        return self._sprite_image(name)

    def side_sprite(self, look=None):
        skin = self._active_look(look)
        name = 'glasses_pang_side.png' if skin == PANG else 'glasses_red_side.png'
        return self._sprite_image(name)

    def baton_sprite(self, look=None):
        skin = self._active_look(look)
        name = 'baton_pang.png' if skin == PANG else 'baton_red.png'
        return self._sprite_image(name)

    def baton_anchor(self, look=None):
        skin = self._active_look(look)
        return BATON_ANCHORS[skin]

    def icon_pixmap(self, acc_key, look=None):
        """Return a crisp 44x44 (@2x) miniature icon pixmap for an accessory button."""
        skin = self._active_look(look)
        cache_key = (acc_key, skin)
        cached = self._icons.get(cache_key)
        if cached is not None:
            return cached
        sp = self.baton_sprite(skin) if acc_key == BATON else self.front_sprite(skin)
        if sp is None or sp.isNull():
            return None
        canvas = QImage(44, 44, QImage.Format_ARGB32_Premultiplied)
        canvas.fill(0)
        p = QPainter(canvas)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if acc_key == BATON:
            # Diagonal presentation showcases blooming spider-lily crown + slender shaft clearly
            p.translate(22.0, 22.0)
            p.rotate(26.0)
            bh = 42.0
            bw = bh * sp.width() / max(1, sp.height())
            p.drawImage(QRectF(-bw * 0.5, -bh * 0.5, bw, bh), sp)
        else:
            gw = 40.0
            gh = gw * sp.height() / max(1, sp.width())
            p.drawImage(QRectF((44.0 - gw) * 0.5, (44.0 - gh) * 0.5, gw, gh), sp)
        p.end()
        pix = QPixmap.fromImage(canvas)
        pix.setDevicePixelRatio(2.0)
        self._icons[cache_key] = pix
        return pix

    def red_side_rig_image(self):
        """Return left-facing side sunglasses QImage for run_rig.Rig.draw(), or None if unequipped."""
        if not self.has(SUNGLASSES, ORIGINAL):
            return None
        if self._red_side_rig_img is None:
            im = self.side_sprite(ORIGINAL)
            if im is None:
                return None
            # Rig's canonical head layer faces LEFT; mirror right-facing sprite cleanly once.
            self._red_side_rig_img = (im.flipped(Qt.Horizontal) if hasattr(im, 'flipped')
                                      else im.mirrored(True, False))
        return self._red_side_rig_img

    def red_side_rig_baton_image(self):
        """Return Red's conductor baton QImage for bone-locked run_rig.Rig.front_arm(), or None."""
        if not self.has(BATON, ORIGINAL):
            return None
        return self.baton_sprite(ORIGINAL)

    def clip_key_for(self, acc_key=SUNGLASSES, look=None):
        info = CATALOG.get(acc_key)
        if not info or 'clip' not in info:
            return None
        skin = self._active_look(look)
        return info.get('pang_clip') if skin == PANG else info.get('clip')

    def clip_length(self, clip_key):
        clips = self._ensure_manifest().get('clips') or {}
        hashes = clips.get(clip_key)
        return len(hashes) if isinstance(hashes, list) else 0

    def clip_available(self, acc_key=SUNGLASSES, look=None):
        ck = self.clip_key_for(acc_key, look)
        if not ck:
            return False
        n = self.clip_length(ck)
        return n > 0 and (self.folder / f'{ck}-000.webp').is_file()

    def clip_pixmap(self, clip_key, i):
        clips = self._ensure_manifest().get('clips') or {}
        hashes = clips[clip_key]
        digest = hashes[i]
        cache_key = (clip_key, i, digest)
        pix = self._clip_cache.get(cache_key)
        if pix is not None:
            self._clip_cache.move_to_end(cache_key)
            return pix
        data = file_bytes(self.folder / f'{clip_key}-{i:03}.webp')
        pix = QPixmap.fromImage(decode(data, digest, i))
        self._clip_cache[cache_key] = pix
        while len(self._clip_cache) > CACHE_LIMIT:
            self._clip_cache.popitem(last=False)
        return pix

    def _baton_fx_state(self, skin, static=False, now=None):
        """Return (active, equip, progress_u) for baton summon/dissolve resonance FX."""
        if static or not self._baton_fx:
            return False, False, 1.0
        t0, equip, fx_skin = self._baton_fx
        if fx_skin != skin:
            return False, False, 1.0
        cur = time.monotonic() if now is None else now
        dur = BATON_SUMMON_S if equip else BATON_DISSOLVE_S
        u = (cur - t0) / max(1e-4, dur)
        if u >= 1.0:
            self._baton_fx = None
            return False, equip, 1.0
        return True, equip, max(0.0, u)

    def _baton_visible(self, skin, static=False, now=None):
        if self.has(BATON, skin):
            return True
        active, _, _ = self._baton_fx_state(skin, static=static, now=now)
        return active

    def set_equipped(self, acc_key, enabled, animate=True):
        if acc_key not in CATALOG:
            return False
        idle = self.idle
        if getattr(idle, 'job', None):
            return False
        skin = self._active_look()
        cur = list(self.state.get(skin, []))
        want = bool(enabled)
        changed = (acc_key in cur) != want
        if want and acc_key not in cur:
            cur.append(acc_key)
        elif not want and acc_key in cur:
            cur.remove(acc_key)
        self.state[skin] = cur
        root = getattr(getattr(idle, 'library', None), 'root', None)
        try:
            save_equipped(root, self.state)
        except OSError:
            idle.message = '配饰设置保存失败，仅本次有效'
        if not changed:
            idle.changed.emit()
            return True
        info = CATALOG[acc_key]
        if acc_key == BATON:
            pet = getattr(idle, 'pet', None)
            if animate and pet is not None and pet.isVisible() and self.baton_sprite(skin) is not None:
                self._baton_fx = (time.monotonic(), want, skin)
                if not idle.timer.isActive():
                    self._fx_timer.start()
            else:
                self.stop_fx()
            if pet is not None:
                if idle.timer.isActive() and idle.actions.available():
                    if not idle.actions.active and not idle.actions.run.gait:
                        pet.picture = idle.actions._rest_picture()
                        pet.update()
                else:
                    pet.picture = self.apply_rest(idle.still, skin)
                    pet.update()
            idle.changed.emit()
            return True
        if animate and 'clip' in info and idle.actions.begin_accessory_transition(want, acc_key):
            return True
        # Instant seamless fallback when hidden, paused, or on custom non-builtin outfit.
        pet = getattr(idle, 'pet', None)
        if pet is not None:
            if idle.timer.isActive() and idle.actions.available():
                pet.picture = idle.actions._rest_picture()
            else:
                pet.picture = self.apply_rest(idle.still, skin)
            pet.update()
        idle.changed.emit()
        return True

    def toggle(self, acc_key=SUNGLASSES, animate=True):
        return self.set_equipped(acc_key, not self.has(acc_key), animate=animate)

    # ---- Fast QPainter Compositors ----

    def _scratch_for(self, w, h, dpr):
        key = (w, h)
        buf = self._scratch.get(key)
        if buf is None:
            buf = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
            self._scratch[key] = buf
        buf.setDevicePixelRatio(1.0)
        buf.fill(0)
        return buf

    def _gl_scratch_for(self, w, h):
        key = (w, h)
        buf = self._gl_scratch.get(key)
        if buf is None:
            buf = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
            self._gl_scratch[key] = buf
        buf.setDevicePixelRatio(1.0)
        buf.fill(0)
        return buf

    def _draw_glasses_layer(self, p, pw, ph, sx, sy, spec):
        sprite, cx368, cy368, w368, h368, angle_deg, flip_x, occlusion = spec
        if sprite is None or sprite.isNull():
            return
        cx = cx368 * sx
        cy = cy368 * sy
        gw = max(2.0, w368 * sx)
        gh = max(2.0, h368 * sy)
        if occlusion is None:
            # Subtle grounded soft shadow directly beneath frame (clipped inside character alpha!)
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.setOpacity(0.18)
            p.translate(cx, cy + 2.2 * sy)
            if abs(angle_deg) > 0.05:
                p.rotate(angle_deg)
            if flip_x:
                p.scale(-1.0, 1.0)
            p.drawImage(QRectF(-gw * 0.5, -gh * 0.5, gw, gh), sprite)
            p.restore()
            # Main crisp sunglasses sprite
            p.save()
            p.translate(cx, cy)
            if abs(angle_deg) > 0.05:
                p.rotate(angle_deg)
            if flip_x:
                p.scale(-1.0, 1.0)
            p.drawImage(QRectF(-gw * 0.5, -gh * 0.5, gw, gh), sprite)
            p.restore()
            return
        # Foreground occlusion path (e.g. E05 staff/red sleeve, P_E04 giant snowball):
        # render glasses on separate layer, punch out foreground mask via DestinationOut, then composite!
        atlas, (mx, my, mw, mh, ax, ay) = occlusion
        gl_buf = self._gl_scratch_for(pw, ph)
        gp = QPainter(gl_buf)
        gp.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        gp.save()
        gp.setOpacity(0.18)
        gp.translate(cx, cy + 2.2 * sy)
        if abs(angle_deg) > 0.05:
            gp.rotate(angle_deg)
        if flip_x:
            gp.scale(-1.0, 1.0)
        gp.drawImage(QRectF(-gw * 0.5, -gh * 0.5, gw, gh), sprite)
        gp.restore()
        gp.save()
        gp.translate(cx, cy)
        if abs(angle_deg) > 0.05:
            gp.rotate(angle_deg)
        if flip_x:
            gp.scale(-1.0, 1.0)
        gp.drawImage(QRectF(-gw * 0.5, -gh * 0.5, gw, gh), sprite)
        gp.restore()
        gp.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        gp.drawImage(QRectF(mx * sx, my * sy, mw * sx, mh * sy),
                     atlas, QRectF(ax, ay, mw, mh))
        gp.end()
        p.drawImage(0, 0, gl_buf)

    def _draw_baton_petal_fx(self, p, core_x, core_y, sx, sy, equip, u):
        """Draw crimson spider-lily resonance ring, swirling petals, and rose-gold motes."""
        scale = 0.5 * (sx + sy)
        if equip:
            # 1) Expanding resonance halo ring at flower core as petals converge
            if 0.14 <= u <= 0.72:
                ru = (u - 0.14) / 0.58
                rad = _mix(6.0, 42.0, _smooth(ru)) * scale
                ring_a = math.sin(ru * math.pi) * 0.58
                p.save()
                p.setOpacity(ring_a)
                pen = QPen(QColor(255, 196, 152, 230), max(1.2, 2.2 * scale * (1.0 - 0.45 * ru)))
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(core_x, core_y), rad, rad)
                grad = QRadialGradient(core_x, core_y, rad * 1.15)
                grad.setColorAt(0.0, QColor(255, 170, 185, int(130 * ring_a)))
                grad.setColorAt(0.55, QColor(225, 36, 68, int(85 * ring_a)))
                grad.setColorAt(1.0, QColor(225, 36, 68, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(grad)
                p.drawEllipse(QPointF(core_x, core_y), rad * 1.15, rad * 1.15)
                p.restore()
            # 2) 9 curved spider-lily petals spiraling INWARD into the crown
            if u < 0.70:
                pu = _smooth(u / 0.70)
                for idx in range(9):
                    base_a = idx * 2.39996 + 0.35
                    ang = base_a + (1.0 - pu) * 2.25
                    r = _mix(54.0 + (idx % 3) * 9.0, 2.0, pu) * scale
                    px = core_x + math.cos(ang) * r
                    py = core_y + math.sin(ang) * r
                    pa = math.sin(min(1.0, u / 0.70) * math.pi) * 0.96
                    plen = _mix(16.5, 7.5, pu) * scale
                    pwid = _mix(6.0, 2.9, pu) * scale
                    p.save()
                    p.setOpacity(pa)
                    p.translate(px, py)
                    p.rotate(math.degrees(ang) + 65.0)
                    p.setPen(Qt.NoPen)
                    p.setBrush(_PETAL_COLORS[idx % len(_PETAL_COLORS)])
                    p.drawPath(_petal_path(plen, pwid))
                    p.restore()
            # 3) 6 golden-rose resonance star motes drifting gently outward
            if u > 0.30:
                mu = (u - 0.30) / 0.70
                for idx in range(6):
                    ang = idx * 1.0472 - 0.55 + mu * 0.45
                    r = _mix(10.0, 38.0 + (idx % 2) * 10.0, _smooth(mu)) * scale
                    mx = core_x + math.cos(ang) * r
                    my = core_y + math.sin(ang) * r - mu * 10.0 * scale
                    ma = math.sin(mu * math.pi) * 0.92
                    ms = _mix(5.4, 2.2, mu) * scale
                    p.save()
                    p.setOpacity(ma)
                    p.translate(mx, my)
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 224, 178) if idx % 2 == 0 else QColor(255, 118, 146))
                    star = QPainterPath()
                    star.moveTo(0, -ms)
                    star.lineTo(ms * 0.32, -ms * 0.32)
                    star.lineTo(ms, 0)
                    star.lineTo(ms * 0.32, ms * 0.32)
                    star.lineTo(0, ms)
                    star.lineTo(-ms * 0.32, ms * 0.32)
                    star.lineTo(-ms, 0)
                    star.lineTo(-ms * 0.32, -ms * 0.32)
                    star.closeSubpath()
                    p.drawPath(star)
                    p.restore()
            return

        # Dissolve: 9 crimson petals burst gently outward & drift away
        if u > 0.04:
            du = (u - 0.04) / 0.96
            eu = _smooth(du)
            for idx in range(9):
                base_a = idx * 2.39996 - 0.4
                ang = base_a + du * 1.40
                r = _mix(4.0, 58.0 + (idx % 3) * 9.0, eu) * scale
                px = core_x + math.cos(ang) * r
                py = core_y + math.sin(ang) * r - du * 15.0 * scale
                pa = (1.0 - _smooth(max(0.0, (du - 0.25) / 0.75))) * min(1.0, du * 5.0) * 0.94
                plen = _mix(15.5, 8.2, eu) * scale
                pwid = _mix(5.6, 3.0, eu) * scale
                p.save()
                p.setOpacity(pa)
                p.translate(px, py)
                p.rotate(math.degrees(ang) + du * 140.0)
                p.setPen(Qt.NoPen)
                p.setBrush(_PETAL_COLORS[idx % len(_PETAL_COLORS)])
                p.drawPath(_petal_path(plen, pwid))
                p.restore()

    def _baton_pose_geometry(self, skin, spec, sx, sy):
        """Compute exact hand-pivoted screen coordinates, dimensions, angle, and flower core."""
        (hx368, hy368, h368, ang_deg, flip_x, alpha_mul, static, now,
         glow_boost, behind, cap_spec, grip_v_override, stow_fx) = spec
        ba = self.baton_anchor(skin)
        sp = self.baton_sprite(skin)
        fx_active, fx_equip, fx_u = self._baton_fx_state(skin, static=static, now=now)
        if not fx_active and stow_fx is not None and not static:
            fx_active, (fx_equip, fx_u) = True, stow_fx
        fx_alpha = 1.0
        fx_scale = 1.0
        fx_ang = 0.0
        if fx_active and stow_fx is None:
            if fx_equip:
                mu = _clamp((fx_u - 0.14) / 0.66, 0.0, 1.0)
                fx_alpha = _smooth(_clamp((fx_u - 0.10) / 0.36, 0.0, 1.0))
                fx_scale = _mix(0.42, 1.0, _ease_out_back(mu))
                fx_ang = _mix(14.0, 0.0, _smooth(mu))
            else:
                du = _clamp(fx_u / 0.68, 0.0, 1.0)
                fx_alpha = 1.0 - _smooth(du)
                fx_scale = _mix(1.0, 0.56, _smooth(du))
                fx_ang = _mix(0.0, -12.0, _smooth(du))

        alpha = max(0.0, min(1.0, alpha_mul * fx_alpha))
        if static:
            wrist_sway = 0.0
            pulse = 0.65
        else:
            t = time.monotonic() if now is None else now
            # Strictly rotational micro wrist breath around palm pivot (0.0 px handle detachment!)
            wrist_sway = math.sin(t * 2.05) * 1.15
            pulse = 0.5 + 0.5 * math.sin(t * 2.9)

        hx = hx368 * sx
        hy = hy368 * sy
        bh = max(4.0, h368 * fx_scale * sy)
        bw = bh * (sp.width() / max(1, sp.height())) * (sx / max(1e-5, sy))
        ang = ang_deg + wrist_sway + fx_ang
        gu = ba['grip_u']
        gv = ba['grip_v'] if grip_v_override is None else grip_v_override

        # Flower core sits along shaft at local (0, -(gv - 0.24)*bh) relative to grip pivot
        rad_a = math.radians(ang)
        arm_len = (gv - 0.24) * bh
        core_x = hx + math.sin(rad_a) * arm_len
        core_y = hy - math.cos(rad_a) * arm_len
        return dict(sp=sp, hx=hx, hy=hy, bw=bw, bh=bh, ang=ang, flip_x=flip_x,
                    gu=gu, gv=gv, alpha=alpha, pulse=pulse, glow_boost=glow_boost,
                    core_x=core_x, core_y=core_y, behind=behind, cap_spec=cap_spec,
                    fx_active=fx_active, fx_equip=fx_equip, fx_u=fx_u,
                    is_stow=(stow_fx is not None))

    def _draw_baton_sprite(self, p, g):
        if g['alpha'] <= 0.005:
            return
        # Soft luminous crimson-rose resonance aura behind the spider-lily flower crown
        glow_r = g['bh'] * (0.24 + 0.04 * g['glow_boost'])
        glow_a = g['alpha'] * min(0.52, 0.20 + 0.09 * g['pulse'] + 0.16 * g['glow_boost'])
        p.save()
        grad = QRadialGradient(g['core_x'], g['core_y'], glow_r)
        grad.setColorAt(0.0, QColor(255, 198, 210, int(210 * glow_a)))
        grad.setColorAt(0.45, QColor(228, 38, 72, int(130 * glow_a)))
        grad.setColorAt(1.0, QColor(228, 38, 72, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawEllipse(QPointF(g['core_x'], g['core_y']), glow_r, glow_r)
        p.restore()

        # Draw baton pivoted strictly at the hand grip socket (grip_u, grip_v)!
        p.save()
        p.setOpacity(g['alpha'])
        p.translate(g['hx'], g['hy'])
        if abs(g['ang']) > 0.05:
            p.rotate(g['ang'])
        if g['flip_x']:
            p.scale(-1.0, 1.0)
        p.drawImage(QRectF(-g['bw'] * g['gu'], -g['bh'] * g['gv'], g['bw'], g['bh']), g['sp'])
        p.restore()

    def _compose_overlays(self, pix, glasses=None, baton=None):
        if pix is None or pix.isNull() or (glasses is None and baton is None):
            return pix
        pw, ph = pix.width(), pix.height()
        if pw <= 0 or ph <= 0:
            return pix
        dpr = pix.devicePixelRatio()
        sx = pw / 368.0
        sy = ph / 400.0
        buf = self._scratch_for(pw, ph, dpr)
        p = QPainter(buf)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)

        g_baton = None
        if baton is not None:
            skin_b, b_spec = baton
            if self.baton_sprite(skin_b) is not None:
                g_baton = self._baton_pose_geometry(skin_b, b_spec, sx, sy)

        # 1) Behind-body baton (e.g. left-turn I02 / P_I02 / turn where right hand passes behind torso!)
        if g_baton is not None and g_baton['behind']:
            self._draw_baton_sprite(p, g_baton)

        # 2) Base character frame
        p.drawPixmap(QRectF(0.0, 0.0, pw, ph), pix, QRectF(0.0, 0.0, pw, ph))

        # 3) Sunglasses (with optional foreground occlusion mask)
        if glasses is not None:
            self._draw_glasses_layer(p, pw, ph, sx, sy, glasses)

        # 4) Foreground hand-held baton + real hand/paw wrap directly over the grip shaft!
        if g_baton is not None and not g_baton['behind']:
            self._draw_baton_sprite(p, g_baton)
            cap = g_baton['cap_spec']
            if cap is not None and g_baton['alpha'] > 0.08:
                cox, coy, crx, cry = cap
                p.save()
                clip = QPainterPath()
                clip.addEllipse(QPointF(g_baton['hx'] + cox * sx, g_baton['hy'] + coy * sy),
                                crx * sx, cry * sy)
                p.setClipPath(clip)
                p.drawPixmap(QRectF(0.0, 0.0, pw, ph), pix, QRectF(0.0, 0.0, pw, ph))
                p.restore()

        # 5) Resonance petal summon / dissolve / temporary stow FX on top
        if g_baton is not None and g_baton['fx_active']:
            # During temporary stow on occupied-hand actions, center smaller petals right at hand/flower!
            if g_baton['is_stow']:
                self._draw_baton_petal_fx(p, g_baton['core_x'], g_baton['core_y'],
                                          sx * 0.72, sy * 0.72, g_baton['fx_equip'], g_baton['fx_u'])
            else:
                self._draw_baton_petal_fx(p, g_baton['core_x'], g_baton['core_y'],
                                          sx, sy, g_baton['fx_equip'], g_baton['fx_u'])

        p.end()
        out = QPixmap.fromImage(buf)
        out.setDevicePixelRatio(dpr)
        return out

    def _compose_sprite(self, pix, sprite, cx368, cy368, w368, h368, angle_deg=0.0,
                        flip_x=False, occlusion=None):
        if sprite is None or sprite.isNull():
            return pix
        return self._compose_overlays(
            pix, glasses=(sprite, cx368, cy368, w368, h368, angle_deg, flip_x, occlusion))

    def _make_baton(self, skin, hx, hy, h, ang, *, flip_x=False, alpha=1.0, static=False,
                    now=None, glow=0.0, behind=False, cap=None, grip_v=None, stow_fx=None):
        ba = self.baton_anchor(skin)
        if cap is None and not behind:
            cap = (ba['cap_ox'], ba['cap_oy'], ba['cap_rx'], ba['cap_ry'])
        return (skin, (hx, hy, h, ang, flip_x, alpha, static, now, glow, behind, cap, grip_v, stow_fx))

    def apply_rest(self, pix, look=None, static=False):
        skin = self._active_look(look)
        now = None if static else time.monotonic()
        glasses = None
        if self.has(SUNGLASSES, skin):
            sp = self.front_sprite(skin)
            if sp is not None:
                anc = self.anchor(skin)
                gw = anc['w']
                gh = gw * sp.height() / max(1, sp.width())
                glasses = (sp, anc['cx'], anc['cy'], gw, gh, 0.0, False, None)
        baton = None
        if self._baton_visible(skin, static=static, now=now) and self.baton_sprite(skin) is not None:
            ba = self.baton_anchor(skin)
            baton = self._make_baton(skin, ba['hx'], ba['hy'], ba['h'], ba['ang'],
                                     static=static, now=now)
        return self._compose_overlays(pix, glasses=glasses, baton=baton)

    def apply_transition_extras(self, pix, look=None, suppress_acc=SUNGLASSES, frame_idx=None, total=None):
        """Gracefully petal-stow held baton while both hands lift/remove sunglasses in X01/P_X01."""
        skin = self._active_look(look)
        if suppress_acc == BATON:
            return pix
        now = time.monotonic()
        if not self._baton_visible(skin, static=False, now=now) or self.baton_sprite(skin) is None:
            return pix
        ba = self.baton_anchor(skin)
        if frame_idx is not None and total:
            b_alpha, stow_fx = _occupied_stow(frame_idx, total)
            if b_alpha <= 0.005 and stow_fx is None:
                return pix
            baton = self._make_baton(skin, ba['hx'], ba['hy'], ba['h'], ba['ang'],
                                     alpha=b_alpha, now=now, stow_fx=stow_fx)
            return self._compose_overlays(pix, baton=baton)
        baton = self._make_baton(skin, ba['hx'], ba['hy'], ba['h'], ba['ang'], now=now)
        return self._compose_overlays(pix, baton=baton)

    def apply_gaze_idle(self, pix, look, frame_idx=0, gaze_yaw=0.0, gaze_pitch=0.0):
        skin = self._active_look(look)
        now = time.monotonic()
        want_gl = self.has(SUNGLASSES, skin)
        want_bt = self._baton_visible(skin, static=False, now=now)
        if not want_gl and not want_bt:
            return pix
        tracks = self._ensure_tracks()
        dx = dy = ang = yaw = 0.0
        sc = 1.0
        if skin == ORIGINAL:
            rows = tracks.get('clips', {}).get('A01')
            if rows:
                dx, dy, ang, sc, yaw = rows[frame_idx % len(rows)]
        glasses = None
        if want_gl:
            sp = self.front_sprite(skin)
            if sp is not None:
                anc = self.anchor(skin)
                g_turn = gaze_yaw * (11.0 if skin == PANG else 8.5)
                g_nod = gaze_pitch * (6.0 if skin == PANG else 4.5)
                g_tilt = -gaze_yaw * 1.0
                total_yaw = yaw + gaze_yaw * 8.0
                fx = 1.0 - 0.12 * min(1.0, abs(total_yaw) / 18.0)
                gw = anc['w'] * sc * fx
                gh = anc['w'] * sc * sp.height() / max(1, sp.width())
                glasses = (sp, anc['cx'] + dx + g_turn, anc['cy'] + dy + g_nod, gw, gh, ang + g_tilt, False, None)
        baton = None
        if want_bt and self.baton_sprite(skin) is not None:
            ba = self.baton_anchor(skin)
            hx, hy, bang = ba['hx'], ba['hy'], ba['ang']
            if skin == ORIGINAL:
                hrows = tracks.get('hands', {}).get('A01')
                if hrows:
                    hx, hy, bang, _ = hrows[frame_idx % len(hrows)]
            # Subtle torso-coupled gaze shift (hands sit below the gaze warp pivot so displacement is minimal!)
            hx += gaze_yaw * (2.5 if skin == PANG else 1.8)
            hy += gaze_pitch * (1.2 if skin == PANG else 0.8)
            bang += gaze_yaw * 1.4
            baton = self._make_baton(skin, hx, hy, ba['h'], bang, now=now)
        return self._compose_overlays(pix, glasses=glasses, baton=baton)

    def apply_tracked(self, pix, look, clip_key, frame_idx, static=False, baton_yaw=None):
        skin = self._active_look(look)
        now = None if static else time.monotonic()
        want_gl = self.has(SUNGLASSES, skin)
        want_bt = self._baton_visible(skin, static=static, now=now)
        if not want_gl and not want_bt:
            return pix
        tracks = self._ensure_tracks()
        rows = tracks.get('clips', {}).get(clip_key)
        if not rows:
            return self.apply_rest(pix, skin, static=static)
        total = len(rows)
        idx = max(0, min(total - 1, int(frame_idx)))
        dx, dy, ang, sc, yaw = rows[idx]

        glasses = None
        if want_gl:
            sp = self.front_sprite(skin)
            if sp is not None:
                anc = self.anchor(skin)
                fx = 1.0 - 0.12 * min(1.0, abs(yaw) / 18.0)
                gw = anc['w'] * sc * fx
                gh = anc['w'] * sc * sp.height() / max(1, sp.width())
                occ = self._occlusion_for(clip_key, idx)
                glasses = (sp, anc['cx'] + dx, anc['cy'] + dy, gw, gh, ang, False, occ)

        baton = None
        if want_bt and self.baton_sprite(skin) is not None:
            ba = self.baton_anchor(skin)
            if clip_key in ('E05', 'P_E05'):
                if static:
                    b_alpha, b_blend = 0.0, 1.0
                else:
                    b_alpha, b_blend = _e05_handoff(clip_key, idx)
                if b_alpha > 0.005:
                    hx = _mix(ba['hx'], ba['handoff_hx'], b_blend)
                    hy = _mix(ba['hy'], ba['handoff_hy'], b_blend)
                    bh = ba['h'] * _mix(1.0, 0.72, b_blend)
                    bang = _mix(ba['ang'], ba['handoff_ang'], b_blend)
                    baton = self._make_baton(skin, hx, hy, bh, bang, alpha=b_alpha,
                                             static=static, now=now, glow=b_blend * 0.9)
            elif clip_key in OCCUPIED_HAND_CLIPS:
                # Two-handed / snack / snowball / mouth-cover / crossed-arms: cleanly petal-stow (0 clipping!)
                if not static:
                    b_alpha, stow_fx = _occupied_stow(idx, total)
                    if b_alpha > 0.005 or stow_fx is not None:
                        hx = ba['hx'] + dx * 0.65
                        hy = ba['hy'] + dy * 0.65
                        baton = self._make_baton(skin, hx, hy, ba['h'], ba['ang'] + ang * 0.35,
                                                 alpha=b_alpha, now=now, stow_fx=stow_fx)
            else:
                hrows = tracks.get('hands', {}).get(clip_key)
                if hrows:
                    hx, hy, bang, behind = hrows[min(idx, len(hrows) - 1)]
                    b_sc = _clamp(sc, 0.92, 1.06)
                    baton = self._make_baton(skin, hx, hy, ba['h'] * b_sc, bang,
                                             static=static, now=now, behind=bool(behind))
                else:
                    hx = ba['hx'] + dx * 0.85
                    hy = ba['hy'] + dy * 0.85
                    baton = self._make_baton(skin, hx, hy, ba['h'], ba['ang'] + ang * 0.45,
                                             static=static, now=now)
        return self._compose_overlays(pix, glasses=glasses, baton=baton)

    def apply_pang_drag(self, pix, key, progress, lift_amt=1.0, swing_amt=0.0):
        """Analytical head + right-paw lock for Pang's procedural A03a / A03b / A04."""
        now = time.monotonic()
        want_gl = self.has(SUNGLASSES, PANG)
        want_bt = self._baton_visible(PANG, static=False, now=now)
        if not want_gl and not want_bt:
            return pix
        p = max(0.0, min(1.0, float(progress)))
        jump_y = 0.0
        dy_extra = 0.0
        swing = 0.0
        squash_x = 1.0
        squash_y = 1.0
        if key == 'A03a':
            u = _smooth(p)
            dy_extra = -8.0 * u
            jump_y = 18.0 * u
            squash_y = _mix(1.0, 1.028, u)
            squash_x = _mix(1.0, 0.972, u)
        elif key == 'A03b':
            w = 2.0 * math.pi * (progress - math.floor(progress))
            jump_y = 18.0 + 5.0 * math.cos(w)
            swing = 0.105 * math.sin(w)
            squash_y = 1.028
            squash_x = 0.972
        elif key == 'A04':
            down = 1.0 - _smooth(p / 0.38)
            impact = _env_smooth(p, 0.28, 0.44, 0.52, 0.76)
            rebound = _env_smooth(p, 0.62, 0.74, 0.80, 0.96)
            la = max(0.0, float(lift_amt))
            jump_y = (18.0 * la) * down
            swing = float(swing_amt) * (1.0 - _smooth(p / 0.48))
            squash_y = 1.0 + 0.028 * la * down - 0.078 * impact + 0.028 * rebound
            squash_x = 1.0 - 0.024 * la * down + 0.062 * impact - 0.020 * rebound

        def warp_logical(sx0, sy0):
            # Exact inverse of tools/pang.cpp sampleBodyWarp(p, wx, wy, false)
            # (canvas -> source: y1=wy+jumpY, rot(-swing around 588,92), inv-squash around 588,1322, sy=y-chin*dy)
            t_chin = _clamp((sy0 - 1250.0) / (790.0 - 1250.0), 0.0, 1.0)
            chin = t_chin * t_chin * (3.0 - 2.0 * t_chin)
            y3 = sy0 + chin * dy_extra
            x2 = 588.0 + (sx0 - 588.0) * squash_x
            y2 = 1322.0 + (y3 - 1322.0) * squash_y
            if abs(swing) > 1e-4:
                px, py = x2 - 588.0, y2 - 92.0
                cs, sn = math.cos(swing), math.sin(swing)
                wx = 588.0 + px * cs - py * sn
                y1 = 92.0 + px * sn + py * cs
            else:
                wx, y1 = x2, y2
            return wx, y1 - jump_y

        def warp_pt(x368, y368):
            sx0 = (x368 * 2.0 - 56.0) / _PANG_K
            sy0 = (y368 * 2.0 - 41.0) / _PANG_K
            wx, wy = warp_logical(sx0, sy0)
            return (wx * _PANG_K + 56.0) * 0.5, (wy * _PANG_K + 41.0) * 0.5

        glasses = None
        if want_gl:
            sp = self.front_sprite(PANG)
            if sp is not None:
                anc = self.anchor(PANG)
                cx368, cy368 = warp_pt(anc['cx'], anc['cy'])
                gw = anc['w'] * squash_x
                gh = anc['w'] * squash_y * sp.height() / max(1, sp.width())
                glasses = (sp, cx368, cy368, gw, gh, math.degrees(swing), False, None)

        baton = None
        if want_bt and self.baton_sprite(PANG) is not None:
            ba = self.baton_anchor(PANG)
            # Mirror tools/pang.cpp computeArmEndpoints(p, left=True) line-for-line:
            # root = bodyPointOnCanvas(REST_PAW_L={291, 869}), tip = root + rot(now - REST_PAW_L, +swing)
            rx0, ry0 = 291.0, 869.0
            root_cx, root_cy = warp_logical(rx0, ry0)
            if key == 'A03a':
                u = _smooth(p)
                now_x, now_y = _mix(rx0, 218.0, u), _mix(ry0, 895.0, u)
            elif key == 'A03b':
                w = 2.0 * math.pi * (progress - math.floor(progress))
                now_x, now_y = 218.0 - 18.0 * math.sin(w - 0.3), 895.0
            elif key == 'A04':
                down = 1.0 - _smooth(p / 0.38)
                now_x, now_y = _mix(rx0, 218.0, down), _mix(ry0, 895.0, down)
            else:
                now_x, now_y = rx0, ry0
            ddx, ddy = now_x - rx0, now_y - ry0
            if abs(swing) > 5e-4:
                cs, sn = math.cos(swing), math.sin(swing)
                ddx, ddy = ddx * cs - ddy * sn, ddx * sn + ddy * cs
            tip_cx = root_cx + ddx
            tip_cy = root_cy + ddy
            hx = (tip_cx * _PANG_K + 56.0) * 0.5
            hy = (tip_cy * _PANG_K + 41.0) * 0.5
            bang = ba['ang'] + math.degrees(swing) * 1.15
            baton = self._make_baton(PANG, hx, hy, ba['h'], bang, now=now)
        return self._compose_overlays(pix, glasses=glasses, baton=baton)

    def apply_red_run_baton(self, pix, gait, offset_x_368=0.0):
        """Compatibility helper (Red side-run baton is now bone-locked inside run_rig.Rig.front_arm)."""
        return pix

    def apply_pang_run(self, pix, gait, offset_x_368=0.0):
        """Analytical head + paw-locked conductor baton for Pang's R01 / R02 walk/run."""
        if gait is None:
            return pix
        now = time.monotonic()
        want_gl = self.has(SUNGLASSES, PANG)
        want_bt = self._baton_visible(PANG, static=False, now=now)
        if not want_gl and not want_bt:
            return pix
        anc = self.anchor(PANG)
        whirlwind = bool(gait.whirlwind)
        d = _smooth(gait.drive)
        omega = 2.0 * math.pi * (gait.phase % 1.0)
        walk_w = 0.0 if whirlwind else (1.0 - _smooth(gait.speed / 0.50))

        glasses = None
        baton = None
        # Mirrors tools/pang.cpp line 2032: sideSrc active when |runYaw| >= 0.25
        if abs(gait.yaw) >= 0.25:
            flip_x = (gait.yaw < 0.0)
            bounce = (6.0 * math.cos(2.0 * omega) * d if whirlwind
                      else _mix(22.0, 9.0, walk_w) * abs(math.sin(omega)) * d)
            jump_y = ((22.0 if whirlwind else _mix(6.0, 1.0, walk_w)) * d) + bounce
            base_pitch = ((0.055 * d) if whirlwind
                          else _mix(0.032 * d, -0.078 * max(d, 0.55), walk_w))
            pitch = base_pitch * (-1.0 if flip_x else 1.0)
            pivot_x = (1176.0 - _PANG_PIVOT_X) if flip_x else _PANG_PIVOT_X
            pivot_y = _PANG_PIVOT_Y

            def map_side_pt(cx368, cy368):
                sx_s = (cx368 * 2.0 - 56.0) / _PANG_K
                sy_s = (cy368 * 2.0 - 41.0) / _PANG_K
                rx = (1176.0 - sx_s) if flip_x else sx_s
                ry = sy_s
                px, py = rx - pivot_x, ry - pivot_y
                cs, sn = math.cos(pitch), math.sin(pitch)
                x_can = pivot_x + px * cs - py * sn
                y_can = pivot_y + px * sn + py * cs - jump_y
                return (x_can * _PANG_K + 56.0) * 0.5 + offset_x_368, (y_can * _PANG_K + 41.0) * 0.5

            if want_gl:
                sp = self.side_sprite(PANG)
                if sp is not None:
                    cx368, cy368 = map_side_pt(anc['side_cx'], anc['side_cy'])
                    gw = anc['side_w']
                    gh = gw * sp.height() / max(1, sp.width()) * anc.get('side_sy', 1.06)
                    glasses = (sp, cx368, cy368, gw, gh, math.degrees(pitch), flip_x, None)

            if want_bt and self.baton_sprite(PANG) is not None:
                ba = self.baton_anchor(PANG)
                paw_x, paw_y = map_side_pt(ba['side_paw_x'], ba['side_paw_y'])
                swing_ang = math.sin(omega) * (3.2 if whirlwind else 5.0) * d * (-1.0 if flip_x else 1.0)
                bang = (-ba['side_ang'] if flip_x else ba['side_ang']) + math.degrees(pitch) + swing_ang
                cap_ox = -ba['side_cap_ox'] if flip_x else ba['side_cap_ox']
                cap = (cap_ox, ba['side_cap_oy'], ba['side_cap_rx'], ba['side_cap_ry'])
                baton = self._make_baton(PANG, paw_x, paw_y, ba['side_h'], bang,
                                         flip_x=flip_x, now=now, glow=0.35 if whirlwind else 0.0,
                                         cap=cap, grip_v=ba['side_grip_v'])
            return self._compose_overlays(pix, glasses=glasses, baton=baton)

        # Front transition frame (|runYaw| < 0.25)
        pace_k = _mix(1.0, 0.42, walk_w)
        bounce = (4.0 * math.cos(2.0 * omega) * d if whirlwind
                  else _mix(16.0, 7.0, walk_w) * abs(math.sin(omega)) * d)
        jump_y = ((26.0 if whirlwind else _mix(6.0, 1.5, walk_w)) * d) + bounce
        dx_p = gait.yaw * (14.0 if whirlwind else 12.0 * pace_k) * d
        swing = gait.yaw * (0.115 if whirlwind else 0.068 * pace_k) * max(d, abs(gait.yaw) * 0.55)

        def map_front_pt(cx368, cy368):
            sx0 = (cx368 * 2.0 - 56.0) / _PANG_K + dx_p
            sy0 = (cy368 * 2.0 - 41.0) / _PANG_K
            px, py = sx0 - 588.0, sy0 - 1140.0
            cs, sn = math.cos(swing), math.sin(swing)
            return (((588.0 + px * cs - py * sn) * _PANG_K + 56.0) * 0.5 + offset_x_368,
                    ((1140.0 + px * sn + py * cs - jump_y) * _PANG_K + 41.0) * 0.5)

        if want_gl:
            sp = self.front_sprite(PANG)
            if sp is not None:
                cx368, cy368 = map_front_pt(anc['cx'], anc['cy'])
                fx = 1.0 - 0.10 * min(1.0, abs(gait.yaw))
                gw = anc['w'] * fx
                gh = anc['w'] * sp.height() / max(1, sp.width())
                glasses = (sp, cx368, cy368, gw, gh, math.degrees(swing), False, None)

        if want_bt and self.baton_sprite(PANG) is not None:
            ba = self.baton_anchor(PANG)
            hx, hy = map_front_pt(ba['hx'], ba['hy'])
            baton = self._make_baton(PANG, hx, hy, ba['h'], ba['ang'] + math.degrees(swing), now=now)
        return self._compose_overlays(pix, glasses=glasses, baton=baton)
