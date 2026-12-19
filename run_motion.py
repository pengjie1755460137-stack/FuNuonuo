"""Side-running gesture. Time drives turns, window travel drives the feet."""
from math import exp, sin, pi, sqrt
import logging
import time

from PySide6.QtGui import QPixmap

from run_rig import Rig, cadence, ease, foot, mix, sat, stance, stride
from wardrobe import decode, file_bytes


PAUSE = .120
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


def advance(phase, distance, old, new, dt):
    """Compensate for the change in the support arc as the stride lengthens."""
    u = (old + new) / 2
    delta = distance / stride(u)
    k = (phase + delta/2) % .5
    if k < stance(u):
        shift = stride(new)*(k-stance(new)/2) - stride(old)*(k-stance(old)/2)
        delta -= shift / stride(u) * ease(min(k, stance(u)-k)/.022)
    return (phase + max(0., min(delta, dt * cadence(1)))) % 1


class Gait:
    """A planted pivot can reverse or be interrupted at any point."""
    def __init__(self, direction, now):
        self.direction = direction
        self.held = True
        self.last = self.moved = now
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
        self.reverse = max(0, self.reverse - forward)
        if self.reverse >= max(5., .042 * height):
            self.direction *= -1
            self.distance = self.reverse = 0.
            self.moved = now
        elif forward > 0 and not self.reverse:
            self.distance += forward * 1512 / height
            self.moved = now

    def release(self):
        self.held = False
        self.distance = 0.

    def step(self, now):
        dt = max(0., now-self.last)
        if self.state == 'hold':
            dt = min(dt, .021)
        self.last = now
        moving = self.held and now-self.moved < PAUSE
        # A stopped hand keeps the last side pose. Release returns to front.
        target = self.direction if self.held else 0
        pivot = self.yaw != target
        old = self.speed
        if moving:
            # Ignore the displacement that crossed the system drag threshold.
            raw = min(self.distance/max(.001, dt), stride(1)*cadence(1))
            self.velocity = mix(self.velocity, raw, 1-exp(-dt/.060))
        else:
            self.velocity = 0.
        if self.drive > 0 and (pivot or not moving):
            # Plant the feet before turning. Do not slide the window after release.
            if self.drive == 1.:
                near = foot(self.phase, self.speed)[0] + 29
                far = foot(self.phase+.5, self.speed)[0] - 29
                self.near_behind = near >= far
            self.state = 'brake'
            self.drive = approach(self.drive, 0., dt/(.064 if moving else .105))
            self.dip = sin(pi * self.drive)
            self.trail = approach(self.trail, -self.dip, dt*23)
            if not self.drive:
                self.trail = 0.
        elif pivot:
            self.state = 'turn' if self.held else 'settle'
            # Show a real front pose even at the 12 fps energy-saving rate.
            goal = 0 if self.yaw * target < 0 else target
            self.yaw = approach(self.yaw, goal, dt/(.084 if self.held else .146))
            self.dip = self.trail = 0.
            if self.yaw == 0:
                self.near_behind = True
            self.phase = .5 if self.near_behind else 0.
        elif moving:
            self.drive = approach(self.drive, 1., dt/.104)
            self.state = 'start' if self.drive < 1 else 'run'
            self.speed = speed_for(self.velocity)
            self.phase = advance(self.phase, self.distance, old, self.speed, dt)
            self.dip = sin(pi*self.drive)
            self.trail = self.dip*.85
        else:
            self.state = 'hold' if self.held else 'idle'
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
        self.rigs = {}
        self.pivots = {}
        self.failed = False

    def prepare(self, actions):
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

    def begin(self, dx):
        a = self.idle
        actions = a.actions
        if not (actions.available() and a.timer.isActive() and self.prepare(actions)):
            return False
        actions.cancel()
        self.gait = Gait(1 if dx > 0 else -1, time.monotonic())
        a.pet.feedback.enter('idle')
        a.pet.picture = self.frame(a.frames[0], a.pet.height())
        a.timer.start(round(1000/a.pet.performance.target(48)))
        a.changed.emit()
        return True

    def cancel(self):
        if self.gait:
            self.gait = None
            self.idle.release.start(15000)

    def trim(self):
        if not self.gait:
            self.rigs.clear()
            self.pivots.clear()

    def frame(self, front, height):
        g = self.gait
        if abs(g.yaw) < .86:
            index = round(abs(g.yaw)*5.1)
            if not index:
                return front
            ids = PIVOT[1 if g.yaw > 0 else -1]
            return self.pivots[ids[index-1]]
        rig = self.rigs[1 if g.yaw > 0 else -1]
        image = rig.frame(g.phase, g.speed, min(800, max(400, height*2)),
                          ease(g.drive), g.dip, g.trail, g.near_behind)
        image.setDevicePixelRatio(2)
        return QPixmap.fromImage(image)

    def tick(self):
        idle = self.idle
        g = self.gait
        previous = g.state
        g.step(time.monotonic())
        if g.state == 'idle':
            idle.begin()
            return
        if g.state != 'hold' or previous != 'hold':
            idle.pet.picture = self.frame(idle.frames[0], idle.pet.height())
            idle.slot += 1
            idle.pet.update()
        fps = idle.pet.performance.target(48)
        idle.timer.start(100 if g.state == 'hold' else round(1000/fps))
