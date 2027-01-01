"""Full-screen click-through snowball throw & glass-splat overlay effect."""
import math
import random
import sys
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget

from preferences import available, screen_for

FLY_DURATION = 0.19
IMPACT_END = 0.35
CLING_END = 0.68
MELT_START = 1.62
TOTAL_DURATION = 2.45
SLIDE_DISTANCE = 44.0


def _clamp(value, lo=0.0, hi=1.0):
    return max(lo, min(hi, value))


def _smoothstep(edge0, edge1, x):
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = _clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def _build_splat_geometry(seed):
    rng = random.Random(seed)
    # Primary smashed snow patty lobes + splatter fingers for an organic snow-on-glass silhouette.
    lobes = []
    count = 15
    for i in range(count):
        base_angle = (2.0 * math.pi * i) / count + rng.uniform(-0.14, 0.14)
        dist = rng.uniform(0.32, 0.72)
        rx = rng.uniform(0.36, 0.56)
        ry = rng.uniform(0.28, 0.48)
        lobes.append((base_angle, dist, rx, ry))

    # Organic chunky snow splatter drops & puffy outer tufts pressed against glass (no stiff rods).
    streaks = []
    for i in range(13):
        angle = (2.0 * math.pi * i) / 13 + rng.uniform(-0.22, 0.22)
        start_r = rng.uniform(0.56, 0.80)
        length = rng.uniform(0.28, 0.64)
        width = rng.uniform(0.14, 0.26)
        tip_blob = rng.uniform(0.10, 0.22)
        streaks.append((angle, start_r, length, width, tip_blob))

    # Inner tactile snow clumps giving soft packed-snow relief.
    clumps = []
    for _ in range(12):
        angle = rng.uniform(0.0, 2.0 * math.pi)
        dist = rng.uniform(0.05, 0.68)
        rad = rng.uniform(0.14, 0.30)
        shade = rng.uniform(0.0, 1.0)
        clumps.append((angle, dist, rad, shade))

    # Delicate frosted ice-crystal micro-cracks radiating faintly on the glass halo.
    frost_rays = []
    for i in range(9):
        angle = (2.0 * math.pi * i) / 9 + rng.uniform(-0.18, 0.18)
        r0 = rng.uniform(0.72, 0.92)
        r1 = rng.uniform(1.25, 1.72)
        bend = rng.uniform(-0.14, 0.14)
        frost_rays.append((angle, r0, r1, bend))

    # Static peripheral snow crumbs stuck around the splat.
    crumbs = []
    for _ in range(28):
        angle = rng.uniform(0.0, 2.0 * math.pi)
        dist = rng.uniform(0.95, 1.85)
        rad = rng.uniform(2.5, 9.5)
        aspect = rng.uniform(0.65, 1.35)
        crumbs.append((angle, dist, rad, aspect))

    # Dynamic burst particles launched outward on impact.
    burst = []
    for i in range(34):
        angle = (2.0 * math.pi * i) / 34 + rng.uniform(-0.18, 0.18)
        speed = rng.uniform(230.0, 740.0)
        rad = rng.uniform(3.2, 12.5)
        drag = rng.uniform(2.1, 3.6)
        gravity = rng.uniform(520.0, 860.0)
        sparkle = (i % 4 == 0)
        burst.append((angle, speed, rad, drag, gravity, sparkle))

    # Loose snow bits that detach and slowly slide/fall down the glass after impact.
    drips = []
    for _ in range(12):
        ox = rng.uniform(-0.78, 0.78)
        oy = rng.uniform(0.15, 0.72)
        delay = rng.uniform(0.18, 0.85)
        speed = rng.uniform(45.0, 135.0)
        rad = rng.uniform(3.0, 7.5)
        drips.append((ox, oy, delay, speed, rad))

    return {
        'lobes': lobes,
        'streaks': streaks,
        'clumps': clumps,
        'frost_rays': frost_rays,
        'crumbs': crumbs,
        'burst': burst,
        'drips': drips,
    }


def _choose_impact(screen_rect, start_local, seed):
    rng = random.Random(seed)
    w = max(320.0, float(screen_rect.width()))
    h = max(240.0, float(screen_rect.height()))
    tx = w * (0.50 + rng.uniform(-0.07, 0.07))
    ty = h * (0.45 + rng.uniform(-0.06, 0.06))
    # Nudge slightly away if the pet is already sitting right on the exact screen center
    # so the splat feels clearly thrown in front of the user without hiding her face.
    dx = tx - start_local.x()
    dy = ty - start_local.y()
    if math.hypot(dx, dy) < min(180.0, w * 0.16):
        shift = min(220.0, w * 0.18)
        tx = tx - shift if start_local.x() >= w * 0.5 else tx + shift
    tx = _clamp(tx, w * 0.22, w * 0.78)
    ty = _clamp(ty, h * 0.24, h * 0.68)
    return QPointF(tx, ty)


class SnowSplatOverlay(QWidget):
    """Frameless, click-through screen overlay for FuNuonuo's snowball throw."""

    def __init__(self, pet=None):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                 | Qt.WindowTransparentForInput)
        super().__init__(None, flags)
        self.pet = pet
        self.setWindowTitle("弗糯糯雪球特效")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)

        self._mac = None
        if sys.platform == "darwin" and QApplication.platformName() == "cocoa":
            try:
                from mac_mouse import MacMouse
                self._mac = MacMouse()
            except OSError:
                self._mac = None

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)

        self.active = False
        self.elapsed = 0.0
        self._started = 0.0
        self._seed = 1
        self._geom = _build_splat_geometry(self._seed)
        self._start_pt = QPointF(600.0, 520.0)
        self._impact_pt = QPointF(640.0, 380.0)
        self._base_radius = 96.0
        self._last_dirty = None
        self.launch_count = 0

    def _target_screen_geometry(self, pet):
        if pet is not None:
            areas = available()
            if areas:
                area = screen_for(pet.pos(), pet.size(), areas)
                if area is not None:
                    for scr in QApplication.screens():
                        if scr.availableGeometry() == area:
                            return scr.geometry()
                    return area
        scr = QApplication.primaryScreen()
        if scr is not None:
            return scr.geometry()
        return QRectF(0, 0, 1280, 800).toRect()

    def launch(self, pet=None, seed=None, target=None, origin_frac=(0.28, 0.38)):
        """Start a snowball throw from the pet's hands straight into the user's screen."""
        pet = pet or self.pet
        geom = self._target_screen_geometry(pet)
        self.setGeometry(geom)

        if pet is not None:
            fx, fy = origin_frac
            gx = pet.x() + pet.width() * fx
            gy = pet.y() + pet.height() * fy
            self._start_pt = QPointF(gx - geom.x(), gy - geom.y())
        else:
            self._start_pt = QPointF(geom.width() * 0.72, geom.height() * 0.72)

        self._seed = int(seed) if seed is not None else random.randrange(1, 10_000_000)
        self._geom = _build_splat_geometry(self._seed)
        if target is not None:
            self._impact_pt = QPointF(float(target[0]), float(target[1]))
        else:
            self._impact_pt = _choose_impact(geom, self._start_pt, self._seed)

        short_edge = min(geom.width(), geom.height())
        self._base_radius = _clamp(short_edge * 0.115, 76.0, 118.0)
        self.elapsed = 0.0
        self._started = time.monotonic()
        self._last_dirty = None
        self.active = True
        self.launch_count += 1

        self.show()
        self.raise_()
        if self._mac is not None:
            try:
                self._mac.set_ignore(self, True)
                self._mac.set_top(self, True)
            except Exception:
                pass
        self._timer.start(16)
        self.update()
        return True

    def stop(self):
        self._timer.stop()
        self.active = False
        self.elapsed = 0.0
        self._last_dirty = None
        if self.isVisible():
            self.hide()

    def phase(self, elapsed=None):
        t = self.elapsed if elapsed is None else float(elapsed)
        if not self.active and elapsed is None:
            return 'idle'
        if t < FLY_DURATION:
            return 'fly'
        if t < IMPACT_END:
            return 'impact'
        if t < MELT_START:
            return 'slide'
        if t < TOTAL_DURATION:
            return 'melt'
        return 'done'

    def _dirty_rect(self, elapsed):
        dt = elapsed - FLY_DURATION
        if dt < 1.15:
            return self.rect()
        # After burst particles finish (dt >= 1.15s), only the splat halo, crumbs,
        # smear trail and falling snow drips around _impact_pt are painted.
        R = self._base_radius
        cx = self._impact_pt.x()
        cy0 = self._impact_pt.y()
        slide_u = _smoothstep(CLING_END - FLY_DURATION, TOTAL_DURATION - FLY_DURATION, dt)
        cy = cy0 + SLIDE_DISTANCE * (slide_u ** 1.45)
        pad_x = R * 2.05 + 24.0
        top = cy0 - R * 1.95 - 24.0
        bottom = cy + R * 2.05 + 24.0
        for _, oy, delay, speed, rad in self._geom['drips']:
            if dt >= delay:
                ddt = dt - delay
                if ddt < 1.55:
                    dy = cy + oy * R + speed * (ddt ** 1.35) + rad * 1.5 + 8.0
                    if dy > bottom:
                        bottom = dy
        rect = QRectF(cx - pad_x, top, pad_x * 2.0, bottom - top).toAlignedRect()
        return rect.intersected(self.rect())

    def _tick(self):
        if not self.active:
            self._timer.stop()
            return
        self.elapsed = time.monotonic() - self._started
        if self.elapsed >= TOTAL_DURATION:
            self.stop()
            return
        dirty = self._dirty_rect(self.elapsed)
        region = dirty.united(self._last_dirty) if self._last_dirty is not None else dirty
        self._last_dirty = dirty
        self.update(region)

    def paintEvent(self, event):
        if not self.active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        self.render_frame(painter, self.rect(), self.elapsed)
        painter.end()

    def render_frame(self, painter, rect, elapsed):
        t = float(elapsed)
        if t < 0.0 or t >= TOTAL_DURATION:
            return
        if t < FLY_DURATION:
            self._draw_flying_snowball(painter, t)
        else:
            self._draw_splat(painter, t - FLY_DURATION)

    def _draw_flying_snowball(self, painter, t):
        u = _clamp(t / FLY_DURATION)
        # Accelerating perspective launch straight toward the viewer's glass.
        ease = u ** 1.48
        arc_y = -48.0 * math.sin(math.pi * u)
        cx = self._start_pt.x() + (self._impact_pt.x() - self._start_pt.x()) * ease
        cy = self._start_pt.y() + (self._impact_pt.y() - self._start_pt.y()) * ease + arc_y
        radius = 32.0 + (self._base_radius * 0.78 - 32.0) * (u ** 1.30)

        # Soft icy motion trail & trailing snow dust behind the thrown ball.
        painter.save()
        for k in range(1, 7):
            tu = _clamp(u - k * 0.055)
            if tu <= 0.0:
                continue
            te = tu ** 1.48
            tx = self._start_pt.x() + (self._impact_pt.x() - self._start_pt.x()) * te
            ty = self._start_pt.y() + (self._impact_pt.y() - self._start_pt.y()) * te - 48.0 * math.sin(math.pi * tu)
            tr = max(3.5, radius * (0.48 - k * 0.055))
            alpha = int(115 * (1.0 - k / 7.2) * (0.4 + 0.6 * u))
            grad = QRadialGradient(QPointF(tx, ty), tr)
            grad.setColorAt(0.0, QColor(255, 255, 255, alpha))
            grad.setColorAt(0.6, QColor(224, 241, 255, int(alpha * 0.55)))
            grad.setColorAt(1.0, QColor(210, 234, 255, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(tx, ty), tr, tr)

        # Main 3D-shaded fluffy snowball approaching the lens.
        center = QPointF(cx, cy)
        glow = QRadialGradient(center, radius * 1.35)
        glow.setColorAt(0.0, QColor(255, 255, 255, 130))
        glow.setColorAt(0.7, QColor(218, 238, 255, 55))
        glow.setColorAt(1.0, QColor(210, 232, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius * 1.35, radius * 1.35)

        # Organic bumpy snowball contour rotating slightly in flight.
        spin = u * 2.4
        path = QPainterPath()
        bumps = 12
        pts = []
        for i in range(bumps):
            ang = spin + (2.0 * math.pi * i) / bumps
            wobble = 1.0 + 0.075 * math.sin(i * 2.7 + self._seed)
            pts.append(QPointF(cx + math.cos(ang) * radius * wobble,
                               cy + math.sin(ang) * radius * wobble))
        mid0 = (pts[-1] + pts[0]) * 0.5
        path.moveTo(mid0)
        for i in range(bumps):
            nxt = pts[(i + 1) % bumps]
            mid = (pts[i] + nxt) * 0.5
            path.quadTo(pts[i], mid)
        path.closeSubpath()

        body_grad = QRadialGradient(QPointF(cx - radius * 0.28, cy - radius * 0.28), radius * 1.25)
        body_grad.setColorAt(0.0, QColor(255, 255, 255, 252))
        body_grad.setColorAt(0.55, QColor(240, 248, 255, 248))
        body_grad.setColorAt(0.88, QColor(206, 226, 246, 242))
        body_grad.setColorAt(1.0, QColor(178, 206, 236, 228))
        painter.setBrush(body_grad)
        painter.setPen(QPen(QColor(186, 212, 238, 130), max(1.0, radius * 0.03)))
        painter.drawPath(path)

        # Crisp snow highlight puff on upper-left.
        hi = QRadialGradient(QPointF(cx - radius * 0.30, cy - radius * 0.30), radius * 0.45)
        hi.setColorAt(0.0, QColor(255, 255, 255, 235))
        hi.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(hi)
        painter.drawEllipse(QPointF(cx - radius * 0.30, cy - radius * 0.30),
                            radius * 0.44, radius * 0.36)
        painter.restore()

    def _draw_splat(self, painter, dt):
        # dt = seconds since glass impact (0.0 .. TOTAL_DURATION - FLY_DURATION)
        impact_t = dt / max(0.01, IMPACT_END - FLY_DURATION)
        if impact_t < 1.0:
            # Fast elastic squash against glass with slight overshoot.
            s = _clamp(impact_t)
            scale = 0.64 + 0.45 * (1.0 - (1.0 - s) ** 3) - 0.09 * _smoothstep(0.55, 1.0, s)
        else:
            scale = 1.0

        melt_u = _smoothstep(MELT_START - FLY_DURATION, TOTAL_DURATION - FLY_DURATION, dt)
        opacity = 1.0 - (melt_u ** 1.35)
        if opacity <= 0.004:
            return

        # Slow viscous gravity slide down the screen after clinging briefly.
        slide_u = _smoothstep(CLING_END - FLY_DURATION, TOTAL_DURATION - FLY_DURATION, dt)
        slide_y = SLIDE_DISTANCE * (slide_u ** 1.45)
        melt_shrink = 1.0 - 0.10 * melt_u

        cx = self._impact_pt.x()
        cy0 = self._impact_pt.y()
        cy = cy0 + slide_y
        R = self._base_radius * scale * melt_shrink

        painter.save()

        # 1) Brief radial frost shockwave ring right on impact (first 0.28s).
        if dt < 0.28:
            su = dt / 0.28
            ring_r = self._base_radius * (0.72 + 1.35 * (1.0 - (1.0 - su) ** 2.4))
            ring_a = int(145 * (1.0 - su) ** 1.6)
            ring_pen = QPen(QColor(235, 247, 255, ring_a), max(1.5, 9.0 * (1.0 - su)))
            painter.setPen(ring_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy0), ring_r, ring_r * 0.96)

        # 2) Subtle frosted smear trail left behind as the snow patty slides down the glass.
        if slide_y > 2.5:
            trail_a = int(78 * opacity * _smoothstep(0.0, 0.35, slide_u))
            trail_grad = QLinearGradient(QPointF(cx, cy0 - R * 0.35), QPointF(cx, cy + R * 0.2))
            trail_grad.setColorAt(0.0, QColor(225, 242, 255, 0))
            trail_grad.setColorAt(0.45, QColor(236, 247, 255, int(trail_a * 0.65)))
            trail_grad.setColorAt(1.0, QColor(246, 251, 255, trail_a))
            painter.setPen(Qt.NoPen)
            painter.setBrush(trail_grad)
            painter.drawRoundedRect(
                QRectF(cx - R * 0.68, cy0 - R * 0.28, R * 1.36, slide_y + R * 0.62),
                R * 0.45, R * 0.45
            )

        # 3) Translucent frosted condensation halo + delicate ice-crystal frost rays on glass.
        halo_r = R * 1.72
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        halo.setColorAt(0.0, QColor(240, 249, 255, int(124 * opacity)))
        halo.setColorAt(0.55, QColor(212, 235, 252, int(72 * opacity)))
        halo.setColorAt(0.84, QColor(196, 224, 248, int(28 * opacity)))
        halo.setColorAt(1.0, QColor(196, 224, 248, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r * 0.96)

        ray_expand = _smoothstep(0.0, 0.16, dt)
        ray_a = int(88 * opacity * ray_expand)
        if ray_a > 4:
            painter.save()
            painter.translate(cx, cy)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(238, 249, 255, ray_a), 1.35, Qt.SolidLine, Qt.RoundCap))
            for angle, r0, r1, bend in self._geom['frost_rays']:
                rr1 = r0 + (r1 - r0) * ray_expand
                rm = (r0 + rr1) * 0.52
                path = QPainterPath()
                path.moveTo(math.cos(angle) * R * r0, math.sin(angle) * R * r0)
                path.quadTo(math.cos(angle + bend) * R * rm, math.sin(angle + bend) * R * rm,
                            math.cos(angle + bend * 0.5) * R * rr1, math.sin(angle + bend * 0.5) * R * rr1)
                painter.drawPath(path)
            painter.restore()

        # 4) Soft glass-contact drop shadow beneath the smashed snow patty so it pops even on bright wallpapers!
        painter.save()
        painter.translate(cx + 3.0, cy + 5.0)
        shadow_color = QColor(102, 138, 174, int(72 * opacity))
        painter.setBrush(shadow_color)
        painter.setPen(Qt.NoPen)
        self._draw_splat_silhouette(painter, R * 1.03)
        painter.restore()

        # 5) Main multi-lobe smashed snow patty on the glass (two-pass seamless silhouette, zero internal seams).
        painter.save()
        painter.translate(cx, cy)
        painter.setPen(Qt.NoPen)
        # Outer cool-blue frosted edge pass
        rim_grad = QRadialGradient(QPointF(R * 0.16, R * 0.18), R * 1.55)
        rim_grad.setColorAt(0.0, QColor(214, 234, 250, int(220 * opacity)))
        rim_grad.setColorAt(0.75, QColor(186, 214, 240, int(215 * opacity)))
        rim_grad.setColorAt(1.0, QColor(166, 200, 232, int(190 * opacity)))
        painter.setBrush(rim_grad)
        self._draw_splat_silhouette(painter, R * 1.032)

        # Inner bright fluffy snow patty pass
        patty_grad = QRadialGradient(QPointF(-R * 0.24, -R * 0.26), R * 1.45)
        patty_grad.setColorAt(0.0, QColor(255, 255, 255, int(252 * opacity)))
        patty_grad.setColorAt(0.55, QColor(248, 252, 255, int(246 * opacity)))
        patty_grad.setColorAt(0.86, QColor(224, 240, 253, int(234 * opacity)))
        patty_grad.setColorAt(1.0, QColor(204, 228, 248, int(212 * opacity)))
        painter.setBrush(patty_grad)
        self._draw_splat_silhouette(painter, R)

        # Inner packed-snow texture clumps & soft specular ridges.
        painter.setPen(Qt.NoPen)
        for angle, dist, rad, shade in self._geom['clumps']:
            px = math.cos(angle) * R * dist
            py = math.sin(angle) * R * dist
            cr = R * rad
            if shade > 0.38:
                cg = QRadialGradient(QPointF(px - cr * 0.2, py - cr * 0.2), cr)
                cg.setColorAt(0.0, QColor(255, 255, 255, int(215 * opacity)))
                cg.setColorAt(1.0, QColor(244, 250, 255, 0))
            else:
                cg = QRadialGradient(QPointF(px, py), cr)
                cg.setColorAt(0.0, QColor(206, 228, 248, int(58 * opacity)))
                cg.setColorAt(1.0, QColor(216, 235, 252, 0))
            painter.setBrush(cg)
            painter.drawEllipse(QPointF(px, py), cr, cr * 0.88)

        # Center smashed snow crater highlight.
        core_hi = QRadialGradient(QPointF(-R * 0.16, -R * 0.18), R * 0.56)
        core_hi.setColorAt(0.0, QColor(255, 255, 255, int(235 * opacity)))
        core_hi.setColorAt(0.65, QColor(248, 252, 255, int(120 * opacity)))
        core_hi.setColorAt(1.0, QColor(248, 252, 255, 0))
        painter.setBrush(core_hi)
        painter.drawEllipse(QPointF(-R * 0.12, -R * 0.14), R * 0.55, R * 0.46)
        painter.restore()

        # 6) Static stuck peripheral snow crumbs around the splat.
        crumb_expand = _smoothstep(0.0, 0.14, dt)
        painter.setPen(Qt.NoPen)
        for angle, dist, rad, aspect in self._geom['crumbs']:
            px = cx + math.cos(angle) * R * dist * (0.45 + 0.55 * crumb_expand)
            py = cy + math.sin(angle) * R * dist * (0.45 + 0.55 * crumb_expand)
            cr = rad * (0.85 + 0.15 * scale) * melt_shrink
            painter.setBrush(QColor(112, 148, 182, int(48 * opacity)))
            painter.drawEllipse(QPointF(px + 1.2, py + 1.8), cr, cr * aspect)
            painter.setBrush(QColor(248, 252, 255, int(232 * opacity)))
            painter.drawEllipse(QPointF(px, py), cr, cr * aspect)

        # 7) Detaching snow bits slowly dripping down from the bottom of the splat.
        for ox, oy, delay, speed, rad in self._geom['drips']:
            if dt < delay:
                continue
            ddt = dt - delay
            drip_fade = opacity * max(0.0, 1.0 - ddt / 1.55)
            if drip_fade <= 0.02:
                continue
            px = cx + ox * R
            py = cy + oy * R + speed * (ddt ** 1.35)
            dr = rad * (0.7 + 0.3 * drip_fade)
            painter.setBrush(QColor(115, 152, 188, int(52 * drip_fade)))
            painter.drawEllipse(QPointF(px + 1.0, py + 1.6), dr * 0.9, dr * 1.15)
            painter.setBrush(QColor(246, 251, 255, int(228 * drip_fade)))
            painter.drawEllipse(QPointF(px, py), dr * 0.9, dr * 1.15)

        # 8) High-velocity radial snow chunks & icy star sparkles bursting outward on impact!
        if dt < 1.15:
            for angle, speed, rad, drag, gravity, sparkle in self._geom['burst']:
                b_fade = max(0.0, 1.0 - (dt / 1.08) ** 1.45)
                if b_fade <= 0.02:
                    continue
                # Closed-form exponential-drag displacement + gravity.
                travel = (speed / drag) * (1.0 - math.exp(-drag * dt))
                bx = cx + math.cos(angle) * (self._base_radius * 0.35 + travel)
                by = cy0 + math.sin(angle) * (self._base_radius * 0.35 + travel) + 0.5 * gravity * dt * dt
                br = rad * (0.45 + 0.55 * b_fade)
                if sparkle and dt < 0.55:
                    sp_a = int(245 * (1.0 - dt / 0.55))
                    self._draw_sparkle(painter, bx, by, br * 1.65, sp_a)
                else:
                    painter.setBrush(QColor(115, 150, 186, int(56 * b_fade)))
                    painter.drawEllipse(QPointF(bx + 1.2, by + 1.8), br, br * 0.85)
                    painter.setBrush(QColor(250, 253, 255, int(238 * b_fade)))
                    painter.drawEllipse(QPointF(bx, by), br, br * 0.85)

        painter.restore()

    def _draw_splat_silhouette(self, painter, R):
        # Combine core disk + 15 organic lobes + 13 plump teardrop snow splashes (no stiff rods).
        painter.drawEllipse(QPointF(0.0, 0.0), R * 0.88, R * 0.84)
        for angle, dist, rx, ry in self._geom['lobes']:
            painter.save()
            painter.rotate(math.degrees(angle))
            painter.drawEllipse(QPointF(R * dist, 0.0), R * rx, R * ry)
            painter.restore()
        for angle, start_r, length, width, tip_blob in self._geom['streaks']:
            painter.save()
            painter.rotate(math.degrees(angle))
            x0 = R * start_r
            x1 = R * (start_r + length)
            w0 = R * width
            w_mid = R * width * 0.34
            tr = R * tip_blob
            # Soft pinched teardrop splash with plump snow tip
            splash = QPainterPath()
            splash.moveTo(x0, -w0)
            splash.quadTo((x0 + x1) * 0.56, -w_mid, x1, -tr * 0.72)
            splash.quadTo(x1 + tr * 1.15, 0.0, x1, tr * 0.72)
            splash.quadTo((x0 + x1) * 0.56, w_mid, x0, w0)
            splash.closeSubpath()
            painter.drawPath(splash)
            painter.drawEllipse(QPointF(x1, 0.0), tr * 0.92, tr * 0.86)
            painter.restore()

    def _draw_sparkle(self, painter, x, y, size, alpha):
        painter.save()
        painter.translate(x, y)
        path = QPainterPath()
        inner = size * 0.24
        path.moveTo(0, -size)
        path.lineTo(inner, -inner)
        path.lineTo(size, 0)
        path.lineTo(inner, inner)
        path.lineTo(0, size)
        path.lineTo(-inner, inner)
        path.lineTo(-size, 0)
        path.lineTo(-inner, -inner)
        path.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(235, 248, 255, alpha))
        painter.drawPath(path)
        painter.setBrush(QColor(255, 255, 255, alpha))
        painter.drawEllipse(QPointF(0, 0), size * 0.25, size * 0.25)
        painter.restore()
