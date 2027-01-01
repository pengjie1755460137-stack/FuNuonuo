"""Side-running gesture. Time drives turns, window travel drives the feet."""
from math import exp, sin, pi, sqrt
import json
import logging
import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPixmap

from edge_dock import snap_edge
from preferences import available, screen_for
from run_rig import Rig, cadence, clear_wheel_cache, ease, foot, img, mix, painter, sat, stance, stride, wheel_foot
from wardrobe import BUILTIN, decode, file_bytes


PAUSE = .120
FAST = stride(1)*cadence(1)
MAX_HZ = 5.25
RUN_MODES = {'R01': False, 'R02': True}
DEMO_TURN = 1.7
DEMO_STOP = 3.65
# Authored head/neck/shoulder poses from I02. Both sequences start at A01.
PIVOT = {-1: (18, 21, 24, 29), 1: (58, 60, 63, 68)}


def approach(value, target, step):
    return max(value-step, min(value+step, target))


def speed_for(travel):
    """Invert distance/sec = stride(u) * cadence(u), in 1512-high rig units."""
    a = (stride(1)-stride(0)) * (cadence(1)-cadence(0))
    b = stride(1)*cadence(1) - stride(0)*cadence(0) - a
    c = max(0., travel - stride(0)*cadence(0))
    return sat((sqrt(b*b + 4*a*c) - b) / (2*a))


def advance(phase, distance, old, new, dt, previous=1., reach=1.):
    """Solve the planted sole's position against actual window displacement."""
    if distance <= 0:
        return phase
    a, b = stride(old)*previous, stride(new)*reach
    support, contact = stance(old)/previous, stance(new)/reach
    k = phase % .5
    delta = 2*distance/(a+b)
    if k <= support:
        # The heel-to-toe roll is already accounted for in foot().
        end = (a*(k-support/2)+distance)/b + contact/2
        delta = mix(end-k, delta, ease((end-contact)/.08))
    # Never skip a half-step on a coalesced mouse event or a display change.
    return (phase + max(0., min(delta, dt*MAX_HZ, .22))) % 1


class Gait:
    """A planted pivot can reverse or be interrupted at any point."""
    def __init__(self, direction, now, whirlwind=False):
        self.direction = direction
        self.whirlwind = whirlwind
        self.reach = 1.
        self.turn_to = 0
        self.held = True
        self.last = self.moved = now
        self.sampled = now
        self.distance = self.reverse = 0.
        self.phase = .5
        self.near_behind = True
        self.speed = self.velocity = 0.
        self.yaw = .2 * direction
        self.drive = 0.
        self.state = 'start'
        self.dip = self.trail = 0.

    def move(self, dx, height, now):
        if not dx or not self.held:
            return
        # Measure an excursion from the last extremum, not a sum of jitter.
        forward = dx * self.direction
        backtrack = self.reverse
        self.reverse = max(0, self.reverse - forward)
        if self.reverse >= max(5., .042 * height):
            self.direction *= -1
            if not self.turn_to:
                self.turn_to = self.direction
            self.distance = self.reverse = 0.
            self.moved = now
        elif forward > backtrack:
            self.distance += (forward - backtrack) * 1512 / height
            self.moved = now

    def release(self):
        self.held = False
        self.distance = 0.

    def turn_around(self, now):
        """Request a planted in-place reversal without sliding the window backwards."""
        if not self.held:
            return
        self.direction *= -1
        if not self.turn_to:
            self.turn_to = self.direction
        self.distance = self.reverse = 0.
        self.moved = now

    def step(self, now):
        dt = max(0., now-self.last)
        if self.state == 'hold':
            dt = min(dt, .021)
        self.last = now
        moving = self.held and (self.whirlwind or now-self.moved < PAUSE)
        # A stopped hand keeps the last side pose. Release returns to front.
        target = self.direction if self.held else 0
        pivot = self.yaw != target
        old = self.speed
        # Mouse samples and timer ticks can fall on different sides of a
        # refresh. Use the actual input interval for velocity and cadence.
        span = max(.001, min(PAUSE, self.moved-self.sampled))
        if moving and self.distance:
            self.sampled = self.moved
            raw = min(self.distance/span, stride(1)*1.7*MAX_HZ)
            self.velocity = mix(self.velocity, raw, 1-exp(-span/.036))
        elif self.whirlwind and moving:
            # Keep whirlwind spinning briskly while held anywhere on screen.
            self.velocity = mix(self.velocity, 4200., 1-exp(-dt/.08))
        elif not moving:
            self.velocity = 0.
        if self.drive > 0 and (pivot or not moving):
            # Plant the feet before turning. Do not slide the window after release.
            if self.drive == 1.:
                if self.whirlwind:
                    self.near_behind = wheel_foot(self.phase, self.speed)[0] >= 0
                else:
                    near = foot(self.phase, self.speed, self.reach)[0] + 29
                    far = foot(self.phase+.5, self.speed, self.reach)[0] - 29
                    self.near_behind = near >= far
            self.state = 'brake'
            if self.whirlwind and not self.held:
                # Turn smoothly toward front while decelerating so release never stalls.
                self.drive = approach(self.drive, 0., dt/.072)
                self.phase = (self.phase + min(.16, dt*(1.2 + 2.4*self.drive))) % 1
                self.yaw = approach(self.yaw, 0, dt/.175)
                self.dip = .25 * sin(pi * self.drive)
                self.trail = approach(self.trail, -self.dip, dt*23)
            else:
                self.drive = approach(self.drive, 0., dt/(.045 if moving else .105))
                self.dip = sin(pi * self.drive)
                self.trail = approach(self.trail, -self.dip, dt*23)
            if not self.drive:
                self.trail = 0.
        elif pivot:
            self.state = 'turn' if self.held else 'settle'
            # Show a real front pose even at the 12 fps energy-saving rate.
            goal = 0 if self.yaw * target < 0 else target
            sweep = .097 if self.turn_to else .084
            turn_time = .175 if (self.whirlwind and not self.held) else (sweep if self.held else .146)
            self.yaw = approach(self.yaw, goal, dt/turn_time)
            self.dip = self.trail = 0.
            if self.yaw == 0:
                self.near_behind = True
            self.phase = .5 if self.near_behind else 0.
        elif moving:
            self.drive = approach(self.drive, 1., dt/(.075 if self.turn_to else .104))
            if self.drive == 1.:
                self.turn_to = 0
            self.state = 'start' if self.drive < 1 else 'run'
            self.speed = speed_for(self.velocity)
            previous = self.reach
            self.reach = 1 + .7*ease((self.velocity-FAST)/4500.)
            if self.whirlwind:
                # Spin continuously while moving so 60 fps playback blurs the legs
                # smoothly without freezing between mouse samples.
                hz = 2.85 + 1.05 * sat(self.velocity / 5200.)
                self.phase = (self.phase + min(.19, dt * hz)) % 1
            else:
                self.phase = advance(self.phase, self.distance, old, self.speed, span,
                                     previous, self.reach)
            self.dip = sin(pi*self.drive)
            self.trail = self.dip*.85
        else:
            self.state = 'hold' if self.held else 'idle'
            self.turn_to = 0
            self.speed = self.dip = self.trail = 0.
            self.phase = .5 if self.near_behind else 0.
        self.distance = 0.
        if not self.held and not self.yaw and not self.drive:
            self.state = 'idle'


class DragRun:
    """Share the idle player's single clock and its alpha-tested picture."""
    def __init__(self, idle):
        self.idle = idle
        self.gait = None
        self.demo_start = None
        self.wander_session = None
        self.rigs = {}
        self.pivots = {}
        self.turns = {}
        self.turn_hashes = None
        self._scratch = None
        self._next_tick = 0.0
        self.failed = False

    def move(self, dx, height):
        if not dx:
            return
        now = time.monotonic()
        g = self.gait
        g.move(dx, height, now)
        # Keep the painted shoe in sync with window movement. Mouse input
        # can arrive faster than the display, so coalesce sub-frame updates.
        if g.state == 'hold' or now - g.last >= .94/self.rate():
            self.tick()

    def rate(self):
        sprint = self.gait.velocity > FAST or self.gait.turn_to or self.gait.whirlwind or self.wandering
        return self.idle.pet.performance.target(60 if sprint else 48)

    def prepare(self, actions):
        if getattr(self.idle, 'uses_rig', False):
            return bool(self.idle.plush and not self.idle.plush_failed)
        if self.failed or self.rigs:
            return bool(self.rigs)
        try:
            rigs, pivots = {}, {}
            for d, indices in PIVOT.items():
                rigs[d] = Rig(actions.folder.parent / 'run', d > 0)
                for i in indices:
                    data = file_bytes(actions.folder / f'I02-{i:03}.webp')
                    image = decode(data, actions.hashes['I02'][i], i)
                    pivots[i] = QPixmap.fromImage(image)
            self.rigs, self.pivots = rigs, pivots
        except (OSError, KeyError, IndexError, ValueError, TypeError, AttributeError):
            self.failed = True
            logging.getLogger('pet').warning('侧跑资源不可用，沿用提起与落地')
        return bool(self.rigs)

    @property
    def wandering(self):
        return bool(self.gait and self.wander_session is not None)

    def begin(self, dx, manual_key=None):
        a = self.idle
        actions = a.actions
        if a.job or not (actions.available() and a.timer.isActive() and self.prepare(actions)):
            return False
        actions.cancel()
        now = time.monotonic()
        if manual_key is not None:
            actions.active = manual_key
            actions.manual = True
            self.demo_start = now
        style = RUN_MODES.get(manual_key, a.pet.settings.whirlwind)
        self.gait = Gait(1 if dx > 0 else -1, now, style)
        self.wander_session = None
        self._next_tick = 0.0
        a.pet.feedback.enter('idle')
        a.pet.picture = self.frame(actions._rest_picture(), a.pet.height())
        a.pet.update()
        a.timer.start(round(1000/a.pet.performance.target(48)))
        a.changed.emit()
        return True

    def begin_wander(self, session):
        a = self.idle
        actions = a.actions
        # Called from inside Idle.tick() while the single-shot timer is firing
        # (so a.timer.isActive() is False during tick). Sync across all FuNuonuo looks!
        if session is None or a.job:
            return False
        if getattr(a, 'uses_rig', False):
            ready = bool(a.plush and not a.plush_failed and a.pet.isVisible() and not a.ready.isActive())
        elif getattr(a, 'uses_outfit', False) and getattr(a, 'key', None) == BUILTIN:
            ready = actions.available() and self.prepare(actions)
        else:
            ready = bool(getattr(a, 'uses_outfit', False) and a.enabled and not a.failed
                         and a.frames and a.pet.isVisible() and not a.ready.isActive())
        if not ready:
            return False
        actions.cancel()
        now = time.monotonic()
        session.last_now = now
        session.pos_x = float(a.pet.x())
        self.gait = Gait(session.first_direction, now, whirlwind=False)
        self.demo_start = None
        self.wander_session = session
        a.pet.feedback.enter('idle')
        a.pet.picture = self.frame(actions._rest_picture(), a.pet.height())
        a.pet.update()
        fps = max(1, a.pet.performance.target(60))
        self._next_tick = now + 1.0 / fps
        a.timer.start(max(1, round(1000 / fps)))
        a.changed.emit()
        return True

    def cancel(self):
        self.demo_start = None
        self.wander_session = None
        self._next_tick = 0.0
        if self.gait:
            self.gait = None
            self.idle.release.start(15000)

    def trim(self):
        if not self.gait:
            self.rigs.clear()
            self.pivots.clear()
            self.turns.clear()
            self.turn_hashes = None
            self._scratch = None
            clear_wheel_cache()

    def turning_frame(self, g):
        """Use a directional weight transfer, loading only visible poses."""
        index = round(5*(1+g.turn_to*g.yaw)) + (11 if g.turn_to > 0 else 0)
        if index not in self.turns:
            folder = self.idle.actions.folder.parent / 'run'
            try:
                if self.turn_hashes is None:
                    self.turn_hashes = json.loads((folder/'turn.json').read_text())
                data = file_bytes(folder/f'turn-{index:02}.webp')
                self.turns[index] = QPixmap.fromImage(decode(data, self.turn_hashes[index], index))
            except (OSError, KeyError, IndexError, ValueError, TypeError):
                self.turns[index] = None
        return self.turns[index]

    def frame(self, front, height):
        g = self.gait
        a = self.idle
        acc = getattr(a, 'accessories', None)
        if getattr(a, 'uses_rig', False):
            plush = getattr(a, 'plush', None)
            if plush and not getattr(a, 'plush_failed', False):
                large = height > 220
                h_buf = 800 if large else 400
                offset_x = 0.0
                if self.wander_session is not None and g.drive > 0.:
                    offset_x = self.wander_session.sub_x * ease(g.drive) * (h_buf / max(1, height))
                pix = plush.render_run(g, large=large, offset_x=offset_x)
                if acc is not None:
                    off_368 = offset_x * (368.0 / max(1, pix.width())) if abs(offset_x) > 1e-4 else 0.0
                    pix = acc.apply_pang_run(pix, g, off_368)
                return pix
            return front
        if getattr(a, 'uses_outfit', False) and getattr(a, 'key', None) != BUILTIN:
            frames = getattr(a, 'frames', None)
            base = frames[max(0, a.slot) % len(frames)] if frames else front
            if acc is not None:
                base = acc.apply_rest(base)
            h = min(800, max(400, height * 2))
            w = round(h * .92)
            if self._scratch is None or self._scratch.width() != w or self._scratch.height() != h:
                self._scratch = img(w, h)
            self._scratch.setDevicePixelRatio(1.0)
            self._scratch.fill(0)
            dr = ease(g.drive)
            bob = abs(sin(2 * pi * g.phase)) * 6.0 * dr * (h / 400.0)
            waddle = sin(2 * pi * g.phase) * 2.5 * dr
            offset_x = 0.0
            if self.wander_session is not None and g.drive > 0.:
                offset_x = self.wander_session.sub_x * dr * (h / max(1, height))
            p = painter(self._scratch)
            p.translate(w * 0.5 + offset_x, h * 0.5 - bob)
            if g.yaw < 0:
                p.scale(-1.0, 1.0)
            p.rotate(waddle)
            p.drawPixmap(QRectF(-w * 0.5, -h * 0.5, w, h), base, QRectF(base.rect()))
            p.end()
            pixmap = QPixmap.fromImage(self._scratch)
            pixmap.setDevicePixelRatio(2)
            return pixmap
        if g.turn_to and g.state in ('turn', 'settle'):
            index = round(5*(1+g.turn_to*g.yaw)) + (11 if g.turn_to > 0 else 0)
            pose = self.turning_frame(g)
            if pose is not None:
                return acc.apply_tracked(pose, None, 'turn', index) if acc is not None else pose
        if abs(g.yaw) < .86:
            index = round(abs(g.yaw)*5.1)
            if not index:
                return front
            ids = PIVOT[1 if g.yaw > 0 else -1]
            frame_i = ids[index-1]
            pose = self.pivots[frame_i]
            return acc.apply_tracked(pose, None, 'I02', frame_i) if acc is not None else pose
        rig = self.rigs[1 if g.yaw > 0 else -1]
        h = min(800, max(400, height*2))
        w = round(h * .92)
        if self._scratch is None or self._scratch.width() != w or self._scratch.height() != h:
            self._scratch = img(w, h)
        offset_x = 0.
        if self.wander_session is not None and g.drive > 0.:
            offset_x = self.wander_session.sub_x * ease(g.drive) * (h / max(1, height))
        glasses_side = acc.red_side_rig_image() if acc is not None else None
        baton_rig = acc.red_side_rig_baton_image() if acc is not None else None
        image = rig.render_into(self._scratch, g.phase, g.speed, ease(g.drive),
                                g.dip, g.trail, g.near_behind, g.reach, g.whirlwind, offset_x,
                                glasses_side=glasses_side, baton=baton_rig)
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(2)
        return pixmap

    def at_wall(self):
        """Keep running against a screen edge while the user holds the drag."""
        g = self.gait
        p = self.idle.pet
        if (not g or not g.held or self.demo_start is not None
                or g.reverse or p.offset is None or not p.dragged):
            return False
        areas = available()
        area = screen_for(p.pos(), p.size(), areas) or (areas[0] if areas else None)
        if not area:
            return False
        edge = snap_edge(p.pos(), p.size(), area)
        return (edge == 'left' and g.direction < 0) or (edge == 'right' and g.direction > 0)

    def tick(self):
        idle = self.idle
        g = self.gait
        previous = g.state
        now = time.monotonic()
        pending_x = None
        if self.demo_start is not None and g.held:
            # Feed virtual travel into the same turn, brake and gait logic.
            # A demo never captures the mouse or changes the saved window.
            elapsed = now-self.demo_start
            if elapsed >= DEMO_STOP:
                g.release()
            else:
                rate = 4800 if g.whirlwind else stride(.52)*cadence(.52)
                sign = 1 if elapsed < DEMO_TURN else -1
                dt = min(PAUSE, max(0., now-g.last))
                g.move(sign*rate*dt, 1512, now)
        elif self.wander_session is not None:
            pending_x = self.wander_session.step(now, idle.pet, g, defer_move=True)
        elif self.at_wall():
            dt = min(PAUSE, max(0., now - g.last))
            floor_rate = 4800. if g.whirlwind else stride(.52) * cadence(.52)
            g.move(g.direction * max(g.velocity, floor_rate) * dt, 1512, now)
        g.step(now)
        if g.state == 'idle':
            finished_wander = bool(self.wander_session and self.wander_session.completed)
            if pending_x is not None and pending_x != idle.pet.x():
                idle.pet.move(pending_x, idle.pet.y())
            idle.begin()
            if finished_wander:
                idle.actions.finish_wander()
            return
        if g.state != 'hold' or previous != 'hold':
            idle.pet.picture = self.frame(idle.actions._rest_picture(), idle.pet.height())
            idle.slot += 1
            if pending_x is not None and pending_x != idle.pet.x():
                idle.pet.move(pending_x, idle.pet.y())
            idle.pet.update()
        elif pending_x is not None and pending_x != idle.pet.x():
            idle.pet.move(pending_x, idle.pet.y())
        fps = self.rate()
        if g.state == 'hold':
            self._next_tick = 0.0
            idle.timer.start(100)
        else:
            interval = 1.0 / max(1, fps)
            now_after = time.monotonic()
            if self._next_tick <= 0.0 or abs(now_after - self._next_tick) > interval * 2.0:
                self._next_tick = now_after + interval
            else:
                self._next_tick += interval
            idle.timer.start(max(1, round((self._next_tick - now_after) * 1000.0)))
