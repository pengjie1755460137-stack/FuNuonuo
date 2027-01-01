"""04 • gait, in the character's frame. A full turn of phase is TWO steps."""
import math as m
from functools import lru_cache
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QPainter, QPainterPath, QPen,
                           QLinearGradient, QRadialGradient)
import hashlib
import json

LAYERS = ("head", "back", "skirt", "shirt", "bow", "far", "palm", "boot", "sleeve")

pi = m.pi
sin, cos = m.sin, m.cos
F = QPointF
C = QColor


def mix(a, b, u):
    return a+(b-a)*u


def sat(u):
    return min(1, max(0, u))


def ease(u):
    u = sat(u)
    return u*u*(3-2*u)


def vec(deg, length):
    t = m.radians(deg)
    return F(-sin(t)*length, cos(t)*length)


def along(deg, length):
    t = m.radians(deg)
    return F(cos(t)*length, sin(t)*length)


def herm(p, a, b, v, w):
    return mix(a, b, ease(p))+p*(1-p)*((1-p)*v-p*w)


def curve(t, keys):
    for (a, y0, v0), (b, y1, v1) in zip(keys, keys[1:
        ]):
        if t<=b:
            return herm(sat((t-a)/(b-a)), y0, y1, v0*(b-a), v1*(b-a))
    return keys[-1][1]


FLOOR = 1410


def stride(u):
    return 286+854*u


def cadence(u):
    return 1.30+1.25*u


def stance(u):
    return .54-.22*u

# Support on the heel, sole, then toe. Integrate the rolling offset of the
# shoe to keep the current contact stationary against the moving surface.
@lru_cache(None)
def contact_table():
    outline = [(-70, -24), (-69, -14), (-66, -6), (-61, 0), (-55, 4), (-47, 7),
             (-37, 10), (-22, 11.8), (-4, 12.4), (16, 12.0), (34, 10), (47, 6),
             (54, 2), (60, -5), (63, -13)]
    arr = []
    for i in range(-850, 351):
        r = m.radians(i/10)
        arr.append(max(x*sin(r)+y*cos(r) for x, y in outline))
    off = [0.]*len(arr)
    for i in range(1, len(arr)):
        off[i]=off[i-1]+.5*(arr[i]+arr[i-1])*pi/1800
    return arr, [a-off[850] for a in off]


def ground(d):
    v = min(1199.999, max(0, d*10+850))
    k = int(v)
    return tuple(mix(a[k], a[k+1], v-k) for a in contact_table())


def foot(p, u, reach=1.):
    p%=1
    # A faster push shortens contact without stretching either leg.
    support = stance(u)/reach
    step = stride(u)*reach
    toeup = 6+15*u
    tip = -19-18*u
    if p<=support:
        t = p/support
        ang = toeup*(1-ease(t/.29))+tip*ease((t-.64)/.36)
        dy, dx = ground(ang)
        return (step*(p-.5*support)+dx, 0., ang)
    t = (p-support)/(1-support)
    k = (1-support)*step
    end = step*support*.5
    d0 = end+ground(tip)[1]
    d1 = -end+ground(toeup)[1]
    swing = min(785., k)
    x = curve(t, [(0, d0, k), (.246, d0+.152*swing, 0), (.56, .19*end, -4.47*end),
               (.87, d1-.049*swing, 0), (1, d1, k)])
    rise = 38+51*u
    y = curve(t, [(0, 0, 0), (.28, rise, 0), (.6, .80*rise, -.88*rise),
                (.83, .51*rise, -2.21*rise), (1, 0, 0)])
    angle = curve(t, [(0, tip, 0), (.30, -33-38*u, 0), (.60, -9-8*u, 183*u+89),
                   (.87, toeup+3, 0), (1, toeup, 0)])
    return (x, y, angle)

def wheel_foot(phase, u):
    # Roll both shoes through the full revolution. Fold the uphill half of
    # the orbit under the hem, stretching outwards on the downstroke.
    a = 2*pi*phase
    s, c = sin(a), cos(a)
    radius = 201+9*u
    x = (243+35*u)*s*(1+.13*c)
    rise = radius*(1-c)-65*min(0., c)**2
    return x, rise, -m.degrees(m.atan2(s, c))


def arc_ribbon(p, cx, cy, rx, ry, start, sweep, width, color, steps=28):
    """Smooth tapered curved motion-blur ribbon following a circular spin."""
    band = QPainterPath()
    for side in (1, -1):
        indices = range(steps + 1) if side == 1 else reversed(range(steps + 1))
        for i in indices:
            s = i / steps
            a = start + sweep * s
            r = side * width * .5 * sin(pi * s) * (.28 + .72 * s)
            pt = F(cx + (rx + r) * sin(a), cy + (ry + r) * cos(a))
            if not i and side == 1:
                band.moveTo(pt)
            else:
                band.lineTo(pt)
    band.closeSubpath()
    p.fillPath(band, C(color))


def path(*pts):
    a = QPainterPath()
    for i, p in enumerate(pts):
        if i==0:
            a.moveTo(*p)
        elif len(p)==6:
            a.cubicTo(*p)
        elif len(p)==4:
            a.quadTo(*p)
        else:
            a.lineTo(*p)
    a.closeSubpath()
    return a


def grad(x, y, X, Y, *stops):
    g = QLinearGradient(x, y, X, Y)
    for t, c in stops:
        g.setColorAt(t, C(c))
    return g


def brush(p, col, width=0, stroke='#291619'):
    if width:
        pp = QPen(C(stroke), width)
        pp.setJoinStyle(Qt.RoundJoin)
        pp.setCapStyle(Qt.RoundCap)
        p.setPen(pp)
    else:
        p.setPen(Qt.NoPen)
    p.setBrush(C(col) if isinstance(col, str) else col)


def img(w, h):
    a = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    a.fill(0)
    return a


def painter(a):
    p = QPainter(a)
    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    return p


def turn(p, x, y, a):
    p.translate(x, y)
    p.rotate(a)
    p.translate(-x, -y)


@lru_cache(1)
def _static_assets():
    def mk_pen(color, width):
        pp = QPen(C(color), width)
        pp.setJoinStyle(Qt.RoundJoin)
        pp.setCapStyle(Qt.RoundCap)
        return pp
    return {
        'leg_grad': grad(0, 1160, 0, 1344, (0, '#e8b0a9'), (.48, '#ffd7cb'), (.73, '#ffe0d9'), (1, '#ffebe4')),
        'leg_pen': mk_pen('#291619', 7),
        'sock_grad': grad(-77, -150, 78, -100, (0, '#e4c3bd'), (.52, '#fff4ed'), (1, '#ebcac6')),
        'sock_path': path((-74, -126), (-27, -125, 26, -117, 67, -126), (65, -64), (-69, -64)),
        'far_leg_tint': C(64, 26, 35, 23),
        'arm_grad': grad(-62, 1, 63, 1, (0, '#d2aaa6'), (.4, '#f7dfdb'), (.8, '#fff2e9'), (1, '#e6c1b8')),
        'arm_pen': mk_pen('#491f22', 6),
        'cap_grad': grad(-52, 0, 34, -14, (0, '#ecd1cd'), (.5, '#fff2eb'), (1, '#f7e6df')),
        'cap_path': path((-53, 39), (-69, 13, -76, -15, -58, -41), (-34, -64, 9, -48, 18, -45),
                         (42, -37, 55, -20, 57, 5), (43, 0, 9, 9, -23, 25)),
        'cap_shade_col': C('#e3bebb'),
        'cap_shade_path': path((-56, 18), (-44, 26, -21, 36, -8, 36), (-31, 38, -49, 33, -56, 26)),
        'piping_col': C('#982e46'),
        'piping_paths': tuple(
            path((-56, y), (-18, y-4, 25, y-4, 59, y+4), (59, y+w+4),
                 (23, y+w-2, -25, y+w-3, -56, y+w))
            for y, w in [(57, 6), (84, 10)]
        ),
        'sleeve_grad': grad(-60, 92, 57, 92, (0, '#9c1d29'), (.5, '#e24651'), (1, '#ba222f')),
        'sleeve_pen': mk_pen('#752337', 4),
        'sleeve_path': path((-56, 93), (-10, 88, 23, 91, 59, 97), (58, 162), (35, 228, -25, 223, -54, 173)),
        'ribbon_col': C('#ffebe3'),
        'ribbon_pen': mk_pen('#8e2735', 4),
        'ribbon_path': path((-12, 104), (57, 109), (52, 148)),
        'far_sh_grad': grad(550, 775, 633, 866, (0, '#f6dfda'), (.58, '#fff3ea'), (1, '#c49491')),
        'far_sh_pen': mk_pen('#512327', 5),
        'far_sh_path': path((583, 894), (563, 857, 569, 813, 590, 790), (613, 764, 656, 786, 667, 841), (636, 918)),
        'far_pipe_col': C('#9e2d44'),
        'far_pipe_path': path((576, 813), (571, 819), (603, 841), (604, 832)),
        'waist_col': C('#a82b35'),
        'waist_pen': mk_pen('#291619', 5),
        'waist_cream': C('#f5ded6'),
        'waist_path': path((642, 887), (830, 863), (883, 930, 903, 954, 890, 995),
                           (813, 1029, 646, 1061, 605, 1049), (592, 1008)),
        'torso_grad': grad(585, 785, 830, 968, (0, '#ebd0ca'), (.5, '#fff1e9'), (1, '#efd9d2')),
        'torso_pen': mk_pen('#291619', 6),
        'torso_path': path((608, 764), (744, 718), (830, 765), (879, 896), (905, 946), (899, 963),
                           (819, 1014, 665, 1043, 594, 1029), (538, 978, 560, 925, 586, 873)),
        'shadow_col': C('#3834151a'),
        'arm_rect': QRectF(-57, -49, 118, 262),
        'waist_oval': QRectF(602, 932, 282, 153),
    }


@lru_cache(2)
def _wheel_sprites(high_res=False):
    """Sweet-spot oversampled layers (~0.75x draw scale) so Qt bilinear stays silky-smooth & fast."""
    S = 460 if high_res else 240
    HALF = S * 0.5
    R = 180.0 if high_res else 90.0
    sw = R / 260.0

    wash = img(S, S)
    pw = painter(wash)
    pw.translate(HALF, HALF)
    pw.scale(R * 1.01, R * 1.01)
    rg = QRadialGradient(0, 0, 1)
    rg.setColorAt(0.00, C(230, 178, 166, 36))
    rg.setColorAt(0.42, C(240, 192, 180, 68))
    rg.setColorAt(0.66, C(248, 232, 224, 96))
    rg.setColorAt(0.82, C(78, 48, 42, 82))
    rg.setColorAt(0.94, C(48, 29, 26, 34))
    rg.setColorAt(1.00, C(48, 29, 26, 0))
    pw.setPen(Qt.NoPen)
    pw.setBrush(rg)
    pw.drawEllipse(QRectF(-1, -1, 2, 2))
    pw.end()

    ring_a0 = img(S, S)
    p0 = painter(ring_a0)
    # Inner thigh/skin sweep smears
    for shift, f, w, sweep, col in (
        (0.05, .42, 62, 2.25, '#8ee8b3a5'),
        (pi + .25, .49, 52, 2.05, '#9ef7d4c6'),
        (1.65, .55, 42, 1.45, '#80d89d90'),
    ):
        arc_ribbon(p0, HALF, HALF, R * f, R * f, shift, sweep, w * sw, col, steps=36)
    # Bright swirling white-sock crescents
    for shift, f, w, sweep, col in (
        (0.00, .64, 48, 2.35, '#d0fff6ee'),
        (pi + .18, .67, 42, 2.05, '#d8fffaf5'),
        (1.25, .71, 24, 1.30, '#a0e7ccc5'),
        (4.35, .73, 22, 1.20, '#c8fff8f2'),
    ):
        arc_ribbon(p0, HALF, HALF, R * f, R * f, shift, sweep, w * sw, col, steps=36)
    # Brown boot smears + ink arcs on a0
    for shift, f, w, sweep, col in (
        (0.00, .86, 58, 2.10, '#e23a2320'),
        (pi + .22, .88, 52, 1.90, '#d0543730'),
        (1.85, .80, 34, 1.20, '#a8472e29'),
        (4.95, .82, 28, 1.10, '#96472e29'),
        (-0.14, .88, 20, 1.25, '#bc826055'),
        (pi + .06, .89, 17, 1.05, '#bc826055'),
        (0.15, .96, 10, 1.80, '#e42a171a'),
        (pi + .45, .98, 9, 1.50, '#dc2a171a'),
    ):
        arc_ribbon(p0, HALF, HALF, R * f, R * f, shift, sweep, w * sw, col, steps=36)
    # Outer cyclone speed lines on a0
    for shift, fx, fy, w, sweep, col in (
        (0.45, 1.08, 1.03, 10, 1.35, '#e8fffdf8'),
        (4.45, 1.13, 1.04, 7, 0.95, '#ccfffdf8'),
        (1.25, 1.09, 1.05, 6, 1.15, '#c4341b20'),
    ):
        arc_ribbon(p0, HALF, HALF, R * fx, R * fy, shift, sweep, w * sw, col, steps=36)
    p0.end()

    ring_a2 = img(S, S)
    p2 = painter(ring_a2)
    arc_ribbon(p2, HALF, HALF, R * 1.01, R * 1.01, 2.25, 1.05, 7 * sw, '#ca2a171a', steps=36)
    arc_ribbon(p2, HALF, HALF, R * 1.11, R * 1.06, 2.75, 1.10, 8 * sw, '#d8fffdf8', steps=36)
    arc_ribbon(p2, HALF, HALF, R * 1.14, R * 1.06, 3.90, 0.95, 5 * sw, '#b2341b20', steps=36)
    p2.end()

    return wash, ring_a0, ring_a2, QRectF(-HALF, -HALF, S, S), R


def clear_wheel_cache():
    _wheel_sprites.cache_clear()

def place(p, layer):
    p.drawImage(*layer)


def joint(p, x, y, angle, layer):
    p.save()
    turn(p, x, y, angle)
    place(p, layer)
    p.restore()

def _body_kinematics(phase, u, drive, dip, trail, reach, whirlwind):
    """Unified torso-neck-head kinematics: upright & rigid during stroll/hold, athletic at sprint."""
    t = phase % 1
    w = 2 * pi * t
    # Let the legs speed up without making the head vibrate at sprint pace.
    damping = .38 if whirlwind else 1 - .54 * ease((reach - 1) / .70)
    amp = (11 + 20 * u) * drive * damping
    # One centre-of-mass trough on each weight acceptance.
    vertical = amp * cos(2 * w - 1.63) - u * 7 * drive + dip * 34
    lift = (32 + 12 * u) * drive if whirlwind else 0.
    vertical -= lift
    pelvis = F(733 + sin(w - .7) * (11 + 8 * u) * drive, 1063 + vertical)

    # Blend upright strolling posture (walk_w=1) smoothly into forward sprint/whirlwind (walk_w=0).
    walk_w = 0. if whirlwind else 1. - ease(u / .55)
    orig_pitch = mix(-7., -4.8 + 8.4 * u + 1.1 * sin(2 * w + .12), drive) + trail * 3.2
    walk_pitch = mix(3.8, 4.0 - 3.6 * u + .7 * sin(2 * w + .12), drive) + trail * 1.8
    pitch = mix(orig_pitch, walk_pitch, walk_w)
    if whirlwind:
        pitch += 5.5 * drive

    twist = cos(w + .50) * drive
    lean = F(mix(-2.4, -1.2, walk_w) * pitch, 0)
    root = F(0, vertical)
    torso_tx = lean.x() + mix(8., 4.5, walk_w) * twist
    torso_ang = pitch * .62

    # Rotate the torso's anatomical neck socket (713, 745) around the waist pivot (730, 932)
    # so the head shares the exact same translation and never drifts out-of-phase in slow motion.
    rad = m.radians(torso_ang)
    dx0, dy0 = 713. - 730., 745. - 932.
    nx_rot = 730. + dx0 * cos(rad) - dy0 * sin(rad)
    ny_rot = 932. + dx0 * sin(rad) + dy0 * cos(rad)

    head_dx = 32. * walk_w
    head_dy = -4. * walk_w
    head_shift = F(torso_tx + (nx_rot - 713.) + head_dx,
                   vertical + (ny_rot - 745.) + head_dy + lift * .12)
    nod_amp = mix(.65 + .78 * u, .35 + .35 * u, walk_w)
    head_angle = torso_ang + nod_amp * sin(2 * w - 1.25) * drive * damping
    return dict(
        t=t, w=w, damping=damping, vertical=vertical, pelvis=pelvis,
        walk_w=walk_w, pitch=pitch, twist=twist, lean=lean, root=root,
        torso_tx=torso_tx, torso_ang=torso_ang,
        neck_world=F(torso_tx + nx_rot, vertical + ny_rot),
        head_pivot=F(713. + head_shift.x(), 745. + head_shift.y()),
        head_shift=head_shift, head_angle=head_angle,
        arm_dx=-14. * walk_w,
    )


class Rig:
    def __init__(self, folder, right):
        self.right = right
        side = 'right' if right else 'left'
        layout = json.loads((folder / f'{side}.json').read_text())
        for key in LAYERS:
            x, y, digest = layout[key]
            data = (folder / f'{side}-{key}.png').read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(key)
            image = QImage.fromData(data, 'PNG')
            if image.isNull() or not image.hasAlphaChannel():
                raise ValueError(key)
            image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(0.5)
            setattr(self, key, (F(x, y), image))

    def shoe(self, p, x, y, a):
        p.save()
        p.translate(x, y)
        p.rotate(a-24)
        p.translate(-560, -1384)
        place(p, self.boot)
        p.restore()

    @staticmethod
    def spin_wheel(p, phase, u, pelvis, drive, high_res=False):
        # Fast matched-scale sprite composition of the exact same layered
        # circular motion-blur wheel. Modulo 2*pi preserves frame(0)==frame(1).
        a0 = (6 * pi * phase) % (2 * pi)
        a1 = (4 * pi * phase) % (2 * pi)
        a2 = (8 * pi * phase) % (2 * pi)
        cx = 724 + 9 * sin(a1)
        cy = 1216 + (pelvis.y() - 1063) * .28 + 5 * cos(a1)
        sc = .70 + .30 * ease(drive / .60)
        wobble = .042 * sin(a1 + .6)
        rx = (232 + 22 * u) * sc * (1 + wobble)
        ry = (188 + 10 * u) * sc * (1 - wobble)
        wash, ring_a0, ring_a2, target, ref_r = _wheel_sprites(high_res)
        p.save()
        p.setOpacity(ease(drive / .45))
        turn(p, cx, cy, -9.5 * drive)
        p.save()
        p.translate(cx, cy)
        p.scale(rx / ref_r, ry / ref_r)
        p.drawImage(target, wash)
        p.save()
        p.rotate(-m.degrees(a0))
        p.drawImage(target, ring_a0)
        p.restore()
        p.save()
        p.rotate(-m.degrees(a2))
        p.drawImage(target, ring_a2)
        p.restore()
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(_static_assets()['shadow_col'])
        p.drawEllipse(QRectF(cx - rx * .68, cy - ry * .76, rx * 1.36, ry * .34))
        p.restore()

    def leg(self, p, phase, u, hip, near, drive, near_behind, reach):
        fx, rise, a = foot(phase, u, reach)
        # The two track lines are at different depths in this oblique pose.
        x = 730+(29 if near else -29)+fx
        # Braking gathers the feet into a staggered, flat-footed stance.
        x = mix(730+(94 if near == near_behind else -94), x, drive)
        a*=drive
        rise*=drive
        y = FLOOR-ground(a)[0]-rise
        anchor = F(x, y)
        ankle = anchor+vec(a, -78)
        # Two-bone inverse kinematics: the flexion pole stays toward the toes.
        # Softened reach under the skirt permits the chibi proportions to compress.
        chord = ankle-hip
        length = m.hypot(chord.x(), chord.y())
        unit = chord/max(.001, length)
        normal = F(-unit.y(), unit.x())
        airborne = sat(rise/(44+110*u))
        h = 24+33*airborne+24*ease((310-length)/120)
        knee = hip+chord*.51+normal*h
        knee.setY(max(knee.y(), hip.y()+43))
        # Calf tangent matches the boot at the white sock. This makes the
        # joint continuous even through the highest heel kick.
        kl = ankle-knee
        heading = m.degrees(m.atan2(-kl.x(), kl.y()))
        ka = mix(heading, m.degrees(m.atan2(hip.x()-knee.x(), knee.y()-hip.y())), .54)
        A = along(ka, 67)
        B = along(a, 56)
        H = along(0, 71)
        d = max(10, min(40, m.hypot(kl.x(), kl.y())*.30))
        outline = QPainterPath(hip-H)
        outline.cubicTo(hip-H+F(0, 65), knee-A-vec(ka, 51), knee-A)
        outline.cubicTo(knee-A+vec(ka, d), ankle-B-vec(a, d), ankle-B)
        outline.lineTo(ankle+B)
        outline.cubicTo(ankle+B-vec(a, d), knee+A+vec(ka, d), knee+A)
        outline.cubicTo(knee+A-vec(ka, 51), hip+H+F(0, 57), hip+H)
        outline.closeSubpath()
        st = _static_assets()
        p.setPen(st['leg_pen'])
        p.setBrush(st['leg_grad'])
        p.drawPath(outline)
        p.save()
        p.setClipPath(outline)
        p.translate(anchor)
        p.rotate(a)
        p.setPen(Qt.NoPen)
        p.setBrush(st['sock_grad'])
        p.drawPath(st['sock_path'])
        p.restore()
        self.shoe(p, x, y, a)
        if not near:
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillPath(outline, st['far_leg_tint'])
            p.restore()

    def front_arm(self, p, swing, u, drive, baton=None):
        # Upper arm, bent elbow, fabric and wrist. Positive swing is backward.
        st = _static_assets()
        shoulder = F(810, 801)
        back = -33-32*u
        front = -2+38*u
        upper = mix(front, back, .5+.5*swing)
        fore = mix(50+63*u, 4-49*u, .5+.5*swing)
        upper = mix(-19, upper, drive)
        fore = mix(9, fore, drive)
        elbow = shoulder+vec(upper, 154)
        p.save()
        p.translate(shoulder)
        p.rotate(upper)
        p.setPen(st['arm_pen'])
        p.setBrush(st['arm_grad'])
        p.drawRoundedRect(st['arm_rect'], 57, 55)
        # Continuous cap without an articulated doll's ring around the shoulder.
        p.setPen(Qt.NoPen)
        p.setBrush(st['cap_grad'])
        p.drawPath(st['cap_path'])
        p.setBrush(st['cap_shade_col'])
        p.drawPath(st['cap_shade_path'])
        # Two piping bands at the top, then a red sleeve or a white sleeve
        # with crossed ribbon, according to this side's original drawing.
        p.setBrush(st['piping_col'])
        for band in st['piping_paths']:
            p.drawPath(band)
        p.setPen(st['sleeve_pen'])
        p.setBrush(st['sleeve_grad'])
        p.drawPath(st['sleeve_path'])
        if not self.right:
            p.setPen(st['ribbon_pen'])
            p.setBrush(st['ribbon_col'])
            p.drawPath(st['ribbon_path'])
        p.restore()
        # Draw the elbow cap under the cuff and forearm.
        p.save()
        p.translate(elbow)
        p.rotate(fore+46)
        p.translate(-953, -881)
        wrist_ang = (-5+4*swing)*(1-swing)*.5
        if baton is not None and not baton.isNull():
            # Rigidly parent Phrolova's conductor baton to the exact fist socket BEHIND palm & sleeve!
            bh = 545.0
            bw = bh * baton.width() / max(1, baton.height())
            total_arm_rot = fore + 46.0 + wrist_ang
            target_world = 42.0 + 0.16 * (total_arm_rot - 60.0)
            p.save()
            turn(p, 1025, 947, wrist_ang)
            p.translate(1044.0, 962.0)
            p.rotate(target_world - total_arm_rot)
            p.drawImage(QRectF(-bw * 0.415, -bh * 0.770, bw, bh), baton)
            p.restore()
        joint(p, 1025, 947, wrist_ang, self.palm)
        place(p, self.sleeve)
        p.restore()

    def draw(self, p, phase, u, rect, drive, dip, trail, near_behind, reach, whirlwind, offset_x=0.,
             glasses_side=None, baton=None):
        p.save()
        p.translate(rect.center().x() + offset_x, rect.top())
        s = rect.height()/1512
        p.scale(-s if self.right else s, s)
        p.translate(-730-34*drive, -8)  # Same contact line as A01.
        k = _body_kinematics(phase, u, drive, dip, trail, reach, whirlwind)
        t, w, pelvis = k['t'], k['w'], k['pelvis']
        walk_w, pitch, twist = k['walk_w'], k['pitch'], k['twist']
        lean, root = k['lean'], k['root']
        torso_tx, torso_ang = k['torso_tx'], k['torso_ang']
        headShift, headAngle = k['head_shift'], k['head_angle']
        # Back locks share a fixed root with the crown and follow a few frames later.
        p.save()
        p.translate(headShift)
        turn(p, 713, 745, headAngle)
        hairAngle = 3.2-8*u+(1.35+2.3*u)*sin(2*w-2.65)+1.5*sin(w-.45)
        if whirlwind:
            hairAngle -= 4.5*drive
        turn(p, 1078, 615, mix(mix(6., 4., walk_w), hairAngle, drive)-trail*6)
        place(p, self.back)
        p.restore()
        if whirlwind and drive > 0:
            blur = ease((drive - .06) / .44)
            if blur < .999:
                p.save()
                p.setOpacity(1 - blur)
                self.leg(p, (t + .5) % 1, u, pelvis + F(-47, 0), False, drive * .35, near_behind, reach)
                self.leg(p, t, u, pelvis + F(47, 0), True, drive * .35, near_behind, reach)
                p.restore()
            self.spin_wheel(p, t, u, pelvis, drive, high_res=rect.height() > 520)
        else:
            self.leg(p, (t+.5)%1, u, pelvis+F(-47, 0), False, drive, near_behind, reach)
            self.leg(p, t, u, pelvis+F(47, 0), True, drive, near_behind, reach)
        # Swing behind body before restoring the shoulder and the skirt.
        swing = cos(w+.34)
        p.save()
        p.translate(lean+root+F(-mix(11., 5., walk_w)*twist, 0))
        turn(p, 724, 857, mix(pitch, torso_ang, walk_w))
        far = mix(-71-39*u, -33+36*u, .5+.5*swing)
        joint(p, 610, 828, mix(-62, far, drive), self.far)
        # Round off the far shoulder at its socket as the elbow recedes.
        st = _static_assets()
        p.setPen(st['far_sh_pen'])
        p.setBrush(st['far_sh_grad'])
        p.drawPath(st['far_sh_path'])
        p.setPen(Qt.NoPen)
        p.setBrush(st['far_pipe_col'])
        p.drawPath(st['far_pipe_path'])
        p.restore()
        p.save()
        p.translate(root)
        # Underpainting at waist keeps body continuous during opposing rotations.
        p.setPen(st['waist_pen'])
        p.setBrush(st['waist_col'])
        p.drawEllipse(st['waist_oval'])
        p.setBrush(st['waist_cream'])
        p.drawPath(st['waist_path'])
        p.save()
        p.translate(pelvis.x()-733, 0)
        hem = (1.4+1.6*u)*sin(w-1.0)+(1.2+1.2*u)*sin(2*w-2.54)+5.5*(1-u)
        turn(p, 730, 1019, mix(9, hem, drive)-trail*3)
        place(p, self.skirt)
        p.restore()
        p.translate(torso_tx, 0)
        turn(p, 730, 932, torso_ang)
        p.setPen(st['torso_pen'])
        p.setBrush(st['torso_grad'])
        p.drawPath(st['torso_path'])
        place(p, self.shirt)
        joint(p, 637, 964, (1.6*sin(2*w-2.37)+1.4*sin(w-.25))*drive+trail*4, self.bow)
        p.save()
        p.translate(k['arm_dx'], 0)
        self.front_arm(p, swing, u, drive, baton=baton)
        p.restore()
        p.restore()
        p.save()
        p.translate(headShift)
        turn(p, 713, 745, headAngle)
        place(p, self.head)
        if glasses_side is not None and not glasses_side.isNull():
            gw = 422.0
            gh = gw * glasses_side.height() / max(1, glasses_side.width()) * 1.06
            p.save()
            p.translate(538.0, 584.0)
            p.rotate(-3.5)
            p.drawImage(QRectF(-gw * 0.5, -gh * 0.5, gw, gh), glasses_side)
            p.restore()
        p.restore()
        p.restore()

    def render_into(self, target, phase, u, drive=1., dip=0., trail=0., near_behind=True,
                    reach=1., whirlwind=False, offset_x=0., glasses_side=None, baton=None):
        target.setDevicePixelRatio(1.0)
        target.fill(0)
        p = painter(target)
        self.draw(p, phase, u, QRectF(0, 0, target.width(), target.height()),
                  drive, dip, trail, near_behind, reach, whirlwind, offset_x,
                  glasses_side=glasses_side, baton=baton)
        p.end()
        return target

    def frame(self, phase, u, h=400, drive=1., dip=0., trail=0., near_behind=True,
              reach=1., whirlwind=False, offset_x=0., glasses_side=None, baton=None):
        w = round(h*.92)
        return self.render_into(img(w, h), phase, u, drive, dip, trail, near_behind,
                                reach, whirlwind, offset_x, glasses_side=glasses_side, baton=baton)
