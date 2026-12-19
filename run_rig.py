"""04 • gait, in the character's frame. A full turn of phase is TWO steps."""
import math as m
from functools import lru_cache
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QLinearGradient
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

def place(p, layer):
    p.drawImage(*layer)


def joint(p, x, y, angle, layer):
    p.save()
    turn(p, x, y, angle)
    place(p, layer)
    p.restore()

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

    def spin_leg(self, p, phase, u, hip, near, drive, near_behind):
        # Construct a broad, swept shin in the turning boot's frame. Its
        # root stays under the skirt, the ankle follows the shoe, and the
        # bend trails the contact point. No independent rings or streaks.
        dx, rise, roll = wheel_foot(phase, u)
        x = 730+mix(94 if near == near_behind else -94, dx, drive)
        lift = mix(drive, ease(drive/.58), ease(-cos(phase*2*pi)))
        y = FLOOR-12.4-(rise+3)*lift
        # Tuck the upside-down boot under the hem during takeoff/braking.
        turn = ease((drive-.16)/.57)
        angle = m.degrees(m.atan2(turn*sin(m.radians(roll)), 1-turn+turn*cos(m.radians(roll))))
        size = 1+(.14+.10*u)*drive
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        p.scale(size*(1+.11*drive), size)
        root = (mix(hip, F(730, 1132), drive)-F(x,y))/size
        root = along(-angle, root.x())+vec(-angle, root.y())
        # Retract the thigh into the cloth at the top of the orbit.
        curl = ease((-cos(phase*2*pi)+.12)/.85)*drive
        root.setX(root.x()/(1+.11*drive))
        root.setY(min(root.y(), -144+44*curl))
        k = mix(-20, -47, drive)*(1-curl)
        knee = F(k+root.x()*.46, -145+45*curl)
        L, R = F(-59, -76), F(59, -76)
        leg = QPainterPath(L)
        leg.cubicTo(F(-59,-111), knee-F(60,-35), knee-F(58,0))
        leg.quadTo(knee-F(52,42), root-F(56,0))
        leg.lineTo(root+F(56,0))
        leg.quadTo(knee+F(53,-33), knee+F(57,0))
        leg.cubicTo(knee+F(61,32), F(59,-117), R)
        leg.closeSubpath()
        skin = grad(-96,-185,27,-85,(0,'#dc9992'),(.65,'#ffdbcd'),(1,'#ffece4'))
        brush(p, skin if near else '#efbfb5', 7)
        p.drawPath(leg)
        p.save()
        p.setClipPath(leg)
        brush(p, grad(-106,-143,48,-84,(0,'#eccdc7'),(.5,'#fff9f1'),(1,'#e1c0bb')))
        p.drawPath(path((-156,-113),(-81,-152,19,-139,92,-116),(92,-63),(-156,-63)))
        p.restore()
        self.shoe(p, 0, 0, 0)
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
        brush(p, grad(0, 1160, 0, 1344, (0, '#e8b0a9'), (.48, '#ffd7cb'), (.73, '#ffe0d9'), (1, '#ffebe4')), 7)
        p.drawPath(outline)
        p.save()
        p.setClipPath(outline)
        p.translate(anchor)
        p.rotate(a)
        brush(p, grad(-77, -150, 78, -100, (0, '#e4c3bd'), (.52, '#fff4ed'), (1, '#ebcac6')))
        p.drawPath(path((-74, -126), (-27, -125, 26, -117, 67, -126), (65, -64), (-69, -64)))
        p.restore()
        self.shoe(p, x, y, a)
        if not near:
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillPath(outline, C(64, 26, 35, 23))
            p.restore()

    def front_arm(self, p, swing, u, drive):
        # Upper arm, bent elbow, fabric and wrist. Positive swing is backward.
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
        brush(p, grad(-62, 1, 63, 1, (0, '#d2aaa6'), (.4, '#f7dfdb'), (.8, '#fff2e9'), (1, '#e6c1b8')), 6, '#491f22')
        p.drawRoundedRect(QRectF(-57, -49, 118, 262), 57, 55)
        # Continuous cap without an articulated doll's ring around the shoulder.
        brush(p, grad(-52, 0, 34, -14, (0, '#ecd1cd'), (.5, '#fff2eb'), (1, '#f7e6df')))
        p.drawPath(path((-53, 39), (-69, 13, -76, -15, -58, -41), (-34, -64, 9, -48, 18, -45),
                        (42, -37, 55, -20, 57, 5), (43, 0, 9, 9, -23, 25)))
        brush(p, '#e3bebb')
        p.drawPath(path((-56, 18), (-44, 26, -21, 36, -8, 36), (-31, 38, -49, 33, -56, 26)))
        # Two piping bands at the top, then a red sleeve or a white sleeve
        # with crossed ribbon, according to this side's original drawing.
        for y, w in [(57, 6), (84, 10)]:
            brush(p, '#982e46')
            p.drawPath(path((-56, y), (-18, y-4, 25, y-4, 59, y+4), (59, y+w+4),
                             (23, y+w-2, -25, y+w-3, -56, y+w)))
        brush(p, grad(-60, 92, 57, 92, (0, '#9c1d29'), (.5, '#e24651'), (1, '#ba222f')), 4, '#752337')
        p.drawPath(path((-56, 93), (-10, 88, 23, 91, 59, 97), (58, 162), (35, 228, -25, 223, -54, 173)))
        if not self.right:
            brush(p, '#ffebe3', 4, '#8e2735')
            p.drawPath(path((-12, 104), (57, 109), (52, 148)))
        p.restore()
        # Draw the elbow cap under the cuff and forearm.
        p.save()
        p.translate(elbow)
        p.rotate(fore+46)
        p.translate(-953, -881)
        joint(p, 1025, 947, (-5+4*swing)*(1-swing)*.5, self.palm)
        place(p, self.sleeve)
        p.restore()

    def draw(self, p, phase, u, rect, drive, dip, trail, near_behind, reach, whirlwind):
        p.save()
        p.translate(rect.center().x(), rect.top())
        s = rect.height()/1512
        p.scale(-s if self.right else s, s)
        p.translate(-730-34*drive, -8)  # Same contact line as A01.
        t = phase%1
        w = 2*pi*t
        # Let the legs speed up without making the head vibrate at sprint pace.
        damping = .55 if whirlwind else 1-.54*ease((reach-1)/.70)
        amp = (11+20*u)*drive*damping
        # One centre-of-mass trough on each weight acceptance.
        vertical = amp*cos(2*w-1.63)-u*7*drive+dip*34
        lift = (26+12*u)*drive if whirlwind else 0.
        vertical -= lift
        pelvis = F(733+sin(w-.7)*(11+8*u)*drive, 1063+vertical)
        chest = F(726+(6+6*u)*sin(w+.8)*drive, 862+vertical)
        pitch = mix(-7, -4.8+8.4*u+1.1*sin(2*w+.12), drive)+trail*3.2
        if whirlwind:
            pitch += 3.4*drive
        twist = cos(w+.50)*drive
        lean = F(-2.4*pitch, 0)
        root = F(0, vertical)
        headShift = F(chest.x()-726+lean.x()*1.5+sin(2*w-.35)*4*drive,
                  amp*.78*cos(2*w-2.2)-u*7*drive+dip*30-lift*.68)
        headAngle = pitch*.61+(.65+.78*u)*sin(2*w-1.25)*drive*damping
        # Back locks share a fixed root with the crown and follow a few frames later.
        p.save()
        p.translate(headShift)
        turn(p, 713, 745, headAngle)
        hairAngle = 3.2-8*u+(1.35+2.3*u)*sin(2*w-2.65)+1.5*sin(w-.45)
        turn(p, 1078, 615, mix(6, hairAngle, drive)-trail*6)
        place(p, self.back)
        p.restore()
        if whirlwind and drive > 0:
            # Short stepped exposures of the very same legs, scaled by
            # stride. At a stop both the trails and the spin disappear.
            p.save()
            for lag, alpha in ((.214,.13), (.151,.25), (.093,.44), (.043,.65), (0.,1.)):
                p.setOpacity(alpha*drive if lag else 1.)
                offset = t-lag*drive*(.79+.21*u)
                self.spin_leg(p, offset+.5, u, pelvis+F(-47,0), False, drive, near_behind)
                self.spin_leg(p, offset, u, pelvis+F(47,0), True, drive, near_behind)
            p.restore()
        else:
            self.leg(p, (t+.5)%1, u, pelvis+F(-47, 0), False, drive, near_behind, reach)
            self.leg(p, t, u, pelvis+F(47, 0), True, drive, near_behind, reach)
        # Swing behind body before restoring the shoulder and the skirt.
        swing = cos(w+.34)
        p.save()
        p.translate(lean+root+F(-11*twist, 0))
        turn(p, 724, 857, pitch)
        far = mix(-71-39*u, -33+36*u, .5+.5*swing)
        joint(p, 610, 828, mix(-62, far, drive), self.far)
        # Round off the far shoulder at its socket as the elbow recedes.
        brush(p, grad(550, 775, 633, 866, (0, '#f6dfda'), (.58, '#fff3ea'), (1, '#c49491')), 5, '#512327')
        p.drawPath(path((583, 894), (563, 857, 569, 813, 590, 790), (613, 764, 656, 786, 667, 841), (636, 918)))
        brush(p, '#9e2d44')
        p.drawPath(path((576, 813), (571, 819), (603, 841), (604, 832)))
        p.restore()
        p.save()
        p.translate(root)
        # Underpainting at waist keeps body continuous during opposing rotations.
        brush(p, '#a82b35', 5)
        p.drawEllipse(QRectF(602, 932, 282, 153))
        brush(p, '#f5ded6', 5)
        p.drawPath(path((642, 887), (830, 863), (883, 930, 903, 954, 890, 995),
                  (813, 1029, 646, 1061, 605, 1049), (592, 1008)))
        p.save()
        p.translate(pelvis.x()-733, 0)
        hem = (1.4+1.6*u)*sin(w-1.0)+(1.2+1.2*u)*sin(2*w-2.54)+5.5*(1-u)
        turn(p, 730, 1019, mix(9, hem, drive)-trail*3)
        place(p, self.skirt)
        p.restore()
        p.translate(lean+F(8*twist, 0))
        turn(p, 730, 932, pitch*.62)
        brush(p, grad(585, 785, 830, 968, (0, '#ebd0ca'), (.5, '#fff1e9'), (1, '#efd9d2')), 6)
        p.drawPath(path((608, 764), (744, 718), (830, 765), (879, 896), (905, 946), (899, 963),
                       (819, 1014, 665, 1043, 594, 1029), (538, 978, 560, 925, 586, 873)))
        place(p, self.shirt)
        joint(p, 637, 964, (1.6*sin(2*w-2.37)+1.4*sin(w-.25))*drive+trail*4, self.bow)
        self.front_arm(p, swing, u, drive)
        p.restore()
        p.save()
        p.translate(headShift)
        turn(p, 713, 745, headAngle)
        place(p, self.head)
        p.restore()
        p.restore()

    def frame(self, phase, u, h=400, drive=1., dip=0., trail=0., near_behind=True,
              reach=1., whirlwind=False):
        w = round(h*.92)
        result = img(w, h)
        p = painter(result)
        self.draw(p, phase, u, QRectF(0, 0, w, h), drive, dip, trail, near_behind,
                  reach, whirlwind)
        p.end()
        return result
