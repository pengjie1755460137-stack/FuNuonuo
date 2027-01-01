"""Organic, unpredictable autonomous walking for built-in original FuNuonuo."""
from dataclasses import dataclass
from math import pi, sin
import random
import time

from PySide6.QtGui import QCursor

from edge_dock import SNAP_MARGIN
from preferences import available, screen_for
from run_rig import cadence, stride
from wardrobe import BUILTIN

# Walking speed band in run_rig normalized speed u (0.0 = slow stroll, 1.0 = fast sprint).
WALK_U_MIN = 0.02
WALK_U_MAX = 0.22
MIN_RUNWAY = 90
MIN_STEP_ROOM = 65
MIN_WALK_PX_S = 36.0
INITIAL_DELAY = (8.0, 14.0)
DEFER_DELAY = (14.0, 28.0)
BREATHE_DELAY = 1.2
GAZE_EASE_WINDOW = 0.40

WALK_FREQ_DEFAULT = 'normal'
WALK_FREQS = (('low', '偶尔'), ('normal', '适中'), ('high', '频繁'))
WALK_FREQ_KEYS = {k for k, _ in WALK_FREQS}
WALK_FREQ_PRESETS = {
    'low': {
        'initial': (20.0, 35.0),
        'defer': (30.0, 55.0),
        'bands': ((0.18, 25.0, 42.0), (0.75, 45.0, 85.0), (1.00, 90.0, 150.0)),
    },
    'normal': {
        'initial': INITIAL_DELAY,
        'defer': DEFER_DELAY,
        'bands': ((0.18, 9.0, 16.0), (0.75, 18.0, 42.0), (1.00, 45.0, 80.0)),
    },
    'high': {
        'initial': (4.0, 7.0),
        'defer': (6.0, 12.0),
        'bands': ((0.25, 4.0, 8.0), (0.80, 8.0, 16.0), (1.00, 16.0, 28.0)),
    },
}

WALK_DIST_DEFAULT = 'medium'
WALK_DISTS = (('short', '短途'), ('medium', '适中'), ('long', '长途'))
WALK_DIST_KEYS = {k for k, _ in WALK_DISTS}
WALK_DIST_PRESETS = {
    'short': {'scale': 0.60, 'weights': (0.50, 0.62, 0.84)},
    'medium': {'scale': 1.00, 'weights': (0.38, 0.62, 0.84)},
    'long': {'scale': 1.65, 'weights': (0.18, 0.64, 0.82)},
}


def safe_bounds(area, size):
    """Keep autonomous strolls well inside the screen and outside edge-dock snap margins."""
    margin = max(SNAP_MARGIN * 2, round(size.width() * 0.25))
    min_x = area.x() + margin
    max_x = area.x() + area.width() - size.width() - margin
    return min_x, max_x


@dataclass
class WalkLeg:
    direction: int       # +1 right, -1 left
    distance: float      # target horizontal distance in logical pixels
    speed_u: float       # normalized walking speed in [WALK_U_MIN, WALK_U_MAX]
    pause_after: float = 0.0   # optional side-facing hold pause after this leg (seconds)
    turn_after: bool = False   # whether the next leg reverses direction in place


class WalkSession:
    """Drives window horizontal travel locked to Gait's foot-contact solver."""

    def __init__(self, legs, start_x, min_x, max_x, now, style='short', rng=None):
        self.legs = list(legs)
        self.style = style
        self.min_x = float(min_x)
        self.max_x = float(max_x)
        self.pos_x = float(start_x)
        self.sub_x = 0.0
        self.last_now = float(now)
        self._bounds_at = float(now)
        self.leg_index = 0
        self.phase = 'walk'      # 'walk' | 'pause' | 'turn_wait' | 'finishing'
        self.leg_elapsed = 0.0
        self.leg_traveled = 0.0
        self.pause_until = 0.0
        self.completed = False
        self._wave_offset = (rng or random).uniform(0.0, 2.0 * pi)
        self._turn_requested = False

    @property
    def first_direction(self):
        return self.legs[0].direction if self.legs else 1

    @property
    def current_leg(self):
        return self.legs[self.leg_index] if self.leg_index < len(self.legs) else None

    def _base_px_s(self, leg, height):
        rig_travel = stride(leg.speed_u) * cadence(leg.speed_u)
        return max(MIN_WALK_PX_S, rig_travel * (height / 1512.0))

    def step(self, now, pet, gait, defer_move=False):
        """Advance window position and feed exact continuous dx into Gait before gait.step(now)."""
        dt = max(0.0, min(0.08, now - self.last_now))
        self.last_now = now
        if self.phase == 'finishing':
            return None

        leg = self.current_leg
        if leg is None:
            self.phase = 'finishing'
            self.completed = True
            if gait.held:
                gait.release()
            return None

        # Re-clamp bounds periodically (not every 60fps tick) if display geometry changed mid-walk.
        if now - self._bounds_at >= 0.5:
            self._bounds_at = now
            areas = available()
            if areas:
                area = screen_for(pet.pos(), pet.size(), areas) or areas[0]
                mn, mx = safe_bounds(area, pet.size())
                if mx > mn:
                    self.min_x, self.max_x = float(mn), float(mx)

        if self.phase == 'pause':
            if now < self.pause_until:
                return None
            self._advance_after_leg(now, gait)
            return None

        if self.phase == 'turn_wait':
            if not self._turn_requested:
                gait.turn_around(now)
                self._turn_requested = True
                return None
            # Keep moving alive through the ~0.2s planted pivot so Gait enters start/run cleanly.
            gait.moved = now
            if gait.yaw * leg.direction < 0.86 or gait.state in ('brake', 'turn', 'settle'):
                return None
            self.phase = 'walk'
            self.leg_elapsed = 0.0
            self.leg_traveled = 0.0
            self.pos_x = float(pet.x())
            self.sub_x = 0.0

        # Do not slide window horizontally while still pivoting from front to side pose.
        if gait.yaw * leg.direction < 0.86:
            # Keep held alive so Gait finishes its front -> side turn and enters start/run.
            gait.moved = now
            return None

        remaining = leg.distance - self.leg_traveled
        if remaining <= 0.5:
            self._finish_current_leg(now, gait)
            return None

        # Stop cleanly if already at the safe screen boundary in the walking direction.
        if (leg.direction > 0 and self.pos_x >= self.max_x - 0.5) or (
                leg.direction < 0 and self.pos_x <= self.min_x + 0.5):
            self._finish_current_leg(now, gait)
            return None

        self.leg_elapsed += dt
        base = self._base_px_s(leg, pet.height())
        # Crisp ease-in + gentle breathing wave; let Gait's brake/settle handle the end stop cleanly.
        t_in = min(1.0, self.leg_elapsed / 0.14)
        ease_in = 0.78 + 0.22 * (t_in * t_in * (3.0 - 2.0 * t_in))
        wave = 1.0 + 0.025 * sin(self.leg_elapsed * 2.0 + self._wave_offset)
        vx = max(MIN_WALK_PX_S, base * ease_in * wave)

        move_amt = min(remaining, vx * dt)
        target_x = self.pos_x + leg.direction * move_amt
        clamped_x = max(self.min_x, min(self.max_x, target_x))
        actual_delta = abs(clamped_x - self.pos_x)
        self.pos_x = clamped_x
        self.leg_traveled += actual_delta

        new_x = round(self.pos_x)
        self.sub_x = self.pos_x - new_x
        if actual_delta > 0.0:
            if dt > 0.0:
                gait.sampled = now - dt
            gait.move(leg.direction * actual_delta, pet.height(), now)
        else:
            gait.moved = now

        moved_x = new_x if new_x != pet.x() else None
        if not defer_move and moved_x is not None:
            pet.move(moved_x, pet.y())

        if self.leg_traveled >= leg.distance - 0.5 or (
                (leg.direction > 0 and self.pos_x >= self.max_x - 0.5) or
                (leg.direction < 0 and self.pos_x <= self.min_x + 0.5)):
            self._finish_current_leg(now, gait)

        return moved_x

    def _finish_current_leg(self, now, gait):
        leg = self.current_leg
        if leg is not None and leg.pause_after > 0.0:
            self.phase = 'pause'
            self.pause_until = now + leg.pause_after
            # Stop feeding dx; Gait automatically brakes into a calm side-facing hold.
            return
        self._advance_after_leg(now, gait)

    def _advance_after_leg(self, now, gait):
        prev_leg = self.current_leg
        self.leg_index += 1
        next_leg = self.current_leg
        if next_leg is None:
            self.phase = 'finishing'
            self.completed = True
            if gait.held:
                gait.release()
            return
        self.leg_elapsed = 0.0
        self.leg_traveled = 0.0
        if prev_leg is not None and (prev_leg.turn_after or next_leg.direction != prev_leg.direction):
            self.phase = 'turn_wait'
            self._turn_requested = False
        else:
            self.phase = 'walk'
            gait.moved = now


class Wander:
    """Schedules unpredictable, natural autonomous strolls for original FuNuonuo."""

    def __init__(self, rng=None, clock=time.monotonic, freq=WALK_FREQ_DEFAULT, dist=WALK_DIST_DEFAULT):
        self.rng = rng or random.Random()
        self.clock = clock
        self.freq = freq if freq in WALK_FREQ_KEYS else WALK_FREQ_DEFAULT
        self.dist = dist if dist in WALK_DIST_KEYS else WALK_DIST_DEFAULT
        self.last_dirs = []
        self.next_at = self.clock() + self.rng.uniform(*WALK_FREQ_PRESETS[self.freq]['initial'])

    def configure(self, freq=None, dist=None, reschedule=False, now=None):
        if freq in WALK_FREQ_KEYS:
            self.freq = freq
        if dist in WALK_DIST_KEYS:
            self.dist = dist
        if reschedule:
            t = self.clock() if now is None else now
            self.next_at = t + self.rng.uniform(*WALK_FREQ_PRESETS[self.freq]['initial'])

    def _next_delay(self):
        # 3-mode organic mixture governed by the user-selected frequency preset.
        roll = self.rng.random()
        bands = WALK_FREQ_PRESETS[self.freq]['bands']
        for cutoff, lo, hi in bands:
            if roll < cutoff:
                return self.rng.uniform(lo, hi)
        _, lo, hi = bands[-1]
        return self.rng.uniform(lo, hi)

    def defer(self, now=None, min_delay=None):
        t = self.clock() if now is None else now
        delay = self.rng.uniform(*WALK_FREQ_PRESETS[self.freq]['defer']) if min_delay is None else min_delay
        self.next_at = max(self.next_at, t + delay)

    def breathe(self, now=None, delay=BREATHE_DELAY):
        """Brief transition gap after an automatic idle clip without starving the stroll timer."""
        t = self.clock() if now is None else now
        self.next_at = max(self.next_at, t + delay)

    def reset(self, now=None):
        t = self.clock() if now is None else now
        self.next_at = t + self.rng.uniform(*WALK_FREQ_PRESETS[self.freq]['initial'])

    def _pointer_close(self, pet):
        if not hasattr(pet, 'mapFromGlobal') or not hasattr(pet, 'rect'):
            return False
        try:
            pt = pet.mapFromGlobal(QCursor.pos())
            pad = round(pet.width() * 0.25)
            return pet.rect().adjusted(-pad, -pad, pad, pad).contains(pt)
        except Exception:
            return False

    def can_start(self, pet, actions):
        idle = getattr(actions, 'idle', None)
        if not idle or getattr(idle, 'job', None) is not None:
            return False
        if getattr(idle, 'uses_rig', False):
            if not (getattr(idle, 'plush', None) and not getattr(idle, 'plush_failed', False)):
                return False
        else:
            if not (getattr(idle, 'uses_outfit', False) and getattr(idle, 'enabled', False)
                    and not getattr(idle, 'failed', False) and bool(getattr(idle, 'frames', None))):
                return False
        settings = getattr(pet, 'settings', None)
        if settings is None or not getattr(settings, 'auto_walk', False) or getattr(settings, 'locked', False):
            return False
        if not actions.auto:
            return False
        if actions.active is not None or actions.run.gait is not None:
            return False
        dock = getattr(pet, 'dock', None)
        if (not pet.isVisible() or pet.offset is not None or pet.feedback.state != 'idle'
                or pet.menu.isVisible() or (dock and dock.active)):
            return False
        areas = available()
        if not areas:
            return False
        area = screen_for(pet.pos(), pet.size(), areas) or areas[0]
        min_x, max_x = safe_bounds(area, pet.size())
        return (max_x - min_x) >= MIN_RUNWAY

    def gaze_weight(self, pet, actions, now=None):
        t = self.clock() if now is None else now
        rem = self.next_at - t
        if rem >= GAZE_EASE_WINDOW:
            return 1.0
        if not self.can_start(pet, actions):
            return 1.0
        u = max(0.0, min(1.0, rem / GAZE_EASE_WINDOW))
        return u * u * (3.0 - 2.0 * u)

    def ready(self, pet, actions, now=None):
        t = self.clock() if now is None else now
        if t < self.next_at:
            return False
        if not self.can_start(pet, actions):
            return False
        if self._pointer_close(pet):
            # Do not walk away while cursor is hovering directly over her.
            self.next_at = t + self.rng.uniform(4.0, 9.0)
            return False
        return True

    def _choose_direction(self, left_room, right_room):
        lw = float(left_room) if left_room >= MIN_STEP_ROOM else 0.0
        rw = float(right_room) if right_room >= MIN_STEP_ROOM else 0.0
        if lw <= 0.0 and rw <= 0.0:
            return 1 if right_room >= left_room else -1
        if len(self.last_dirs) >= 2 and self.last_dirs[-1] == self.last_dirs[-2]:
            if self.last_dirs[-1] < 0 and rw > 0.0:
                lw *= 0.55
            elif self.last_dirs[-1] > 0 and lw > 0.0:
                rw *= 0.55
        total = lw + rw
        return -1 if self.rng.random() * total < lw else 1

    def plan(self, pet, now=None, style=None):
        t = self.clock() if now is None else now
        areas = available()
        if not areas:
            return None
        area = screen_for(pet.pos(), pet.size(), areas) or areas[0]
        min_x, max_x = safe_bounds(area, pet.size())
        if max_x - min_x < MIN_RUNWAY:
            return None

        start_x = float(pet.x())
        width = float(pet.width())
        left_room = max(0.0, start_x - min_x)
        right_room = max(0.0, max_x - start_x)
        direction = self._choose_direction(left_room, right_room)
        room = right_room if direction > 0 else left_room
        if room < MIN_STEP_ROOM:
            direction = -direction
            room = right_room if direction > 0 else left_room
            if room < MIN_STEP_ROOM:
                return None

        dist_key = getattr(getattr(pet, 'settings', None), 'walk_dist', self.dist)
        if dist_key not in WALK_DIST_KEYS:
            dist_key = self.dist
        preset = WALK_DIST_PRESETS[dist_key]
        scale = preset['scale']
        w_short, w_long, w_hes = preset['weights']

        if style is None:
            roll = self.rng.random()
            if roll < w_short:
                style = 'short'
            elif roll < w_long:
                style = 'long'
            elif roll < w_hes:
                style = 'hesitate'
            else:
                style = 'turn_back'

        legs = []
        if style == 'short':
            dist = min(room, max(float(MIN_STEP_ROOM), self.rng.uniform(0.55, 1.35) * scale * width))
            u = self.rng.uniform(WALK_U_MIN, 0.11)
            legs.append(WalkLeg(direction, dist, u))
        elif style == 'long':
            dist = min(room, max(float(MIN_STEP_ROOM), self.rng.uniform(1.50, 2.80) * scale * width))
            u = self.rng.uniform(0.10, WALK_U_MAX)
            legs.append(WalkLeg(direction, dist, u))
        elif style == 'hesitate':
            if room >= MIN_STEP_ROOM * 2.2:
                d1 = min(room * 0.52, max(float(MIN_STEP_ROOM), self.rng.uniform(0.50, 1.10) * scale * width))
                rem_room = room - d1
                d2 = min(rem_room, max(float(MIN_STEP_ROOM), self.rng.uniform(0.45, 1.05) * scale * width))
                u1 = self.rng.uniform(WALK_U_MIN, 0.13)
                u2 = self.rng.uniform(WALK_U_MIN, 0.16)
                pause = self.rng.uniform(0.65, 1.75)
                legs.append(WalkLeg(direction, d1, u1, pause_after=pause))
                legs.append(WalkLeg(direction, d2, u2))
            else:
                dist = min(room, max(float(MIN_STEP_ROOM), self.rng.uniform(0.55, 1.25) * scale * width))
                legs.append(WalkLeg(direction, dist, self.rng.uniform(WALK_U_MIN, 0.12),
                                    pause_after=self.rng.uniform(0.55, 1.25)))
        elif style == 'turn_back':
            d1 = min(room, max(float(MIN_STEP_ROOM), self.rng.uniform(0.55, 1.25) * scale * width))
            mid_x = start_x + direction * d1
            opp_room = (mid_x - min_x) if direction > 0 else (max_x - mid_x)
            u1 = self.rng.uniform(0.04, 0.16)
            if opp_room >= MIN_STEP_ROOM:
                d2 = min(opp_room, max(float(MIN_STEP_ROOM), self.rng.uniform(0.45, 1.15) * scale * width))
                u2 = self.rng.uniform(WALK_U_MIN, 0.15)
                legs.append(WalkLeg(direction, d1, u1, pause_after=self.rng.uniform(0.15, 0.55), turn_after=True))
                legs.append(WalkLeg(-direction, d2, u2))
            else:
                legs.append(WalkLeg(direction, d1, u1))

        self.last_dirs = (self.last_dirs + [direction])[-4:]
        return WalkSession(legs, start_x, min_x, max_x, t, style=style, rng=self.rng)

    def finish(self, now=None):
        """Schedule next walk cooldown and optionally return a short follow-up idle delay."""
        t = self.clock() if now is None else now
        self.next_at = t + self._next_delay()
        if self.rng.random() < 0.35:
            return self.rng.uniform(2.0, 4.2)
        return None
