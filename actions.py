"""Short native red-outfit clips. Only decode frames actually displayed."""
from collections import OrderedDict
import logging
import random
from itertools import cycle
from concurrent.futures import ThreadPoolExecutor
from accessories import BATON, SUNGLASSES, TRANSITION_COUNT, TRANSITION_KEYS, TRANSITION_OFF, TRANSITION_ON
from gaze import Gaze, clear_cache as clear_gaze_cache
from landing import lift, loop, BASE, Recovery
from run_motion import DragRun, RUN_MODES
from wander import Wander

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QPixmap

from snapshots import atomic_json, read_json
from wardrobe import BUILTIN, decode, file_bytes

POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix='landing')
ACTION_CACHE_LIMIT = 72
DRAG = ('A03a','A03b','A04')
COUNTS = {'A03a': 12, 'A03b': 48, 'A04': 24, 'A02': 96, 'A05': 240,
          'A06': 120, 'A07': 120, 'A08': 96, 'A09': 120, 'A10': 120, 'A11': 240,
          'E01': 150, 'E02': 150, 'E03': 120, 'E04': 135, 'E05': 169,
          'I01': 96, 'I02': 96, 'I04': 96, 'I05': 120}
ACTION_FPS = {
    'A05': 60, 'A11': 60,
    'A06': 30, 'A07': 30, 'A09': 30, 'A10': 30, 'I05': 30,
    'E01': 30, 'E02': 30, 'E04': 30,
}
SNOWBALL_LAUNCH_FRAME = 103
# Category, title, representative frame. Shared by the menu and the library.
CATEGORIES = ('待机', '点击回应', '互动动作')
CATALOG = {
    'E03': ('待机', '吃薯片', 78),
    'E01': ('待机', '偷吃大福', 64),
    'I05': ('待机', '掩嘴偷笑', 41),
    'I02': ('待机', '左右寻声', 63),
    'I01': ('待机', '好奇歪头', 45),
    'I04': ('待机', '困到点头', 51),
    'A02': ('点击回应', '挥手', 46),
    'A06': ('点击回应', '俏皮眨眼歪头', 31),
    'A07': ('点击回应', '双手开心轻晃', 74),
    'A08': ('点击回应', '小害羞低头脸红', 54),
    'A09': ('点击回应', '惊喜小跳眨眼', 75),
    'A05': ('点击回应', '气鼓鼓抗议', 130),
    'A11': ('点击回应', '超生气抗议', 130),
    'A10': ('互动动作', '摸头眯眼享受', 39),
    'E04': ('互动动作', '扔雪球', 98),
    'E05': ('互动动作', '挥舞彼岸花法杖', 108),
    'E02': ('互动动作', '大吃特吃', 58),
}
PANG_THUMB_FRAMES = {
    'E03': 26,
    'E01': 64,
    'I05': 42,
    'I02': 21,
    'I01': 61,
    'I04': 53,
    'A02': 39,
    'A06': 52,
    'A07': 59,
    'A08': 54,
    'A09': 69,
    'A05': 110,
    'A11': 130,
    'A10': 54,
    'E04': 98,
    'E05': 108,
    'E02': 55,
}
DREAMINA_ACTIONS = frozenset(CATALOG)
MENU_INTERACTIVE = ('A10', 'E04', 'E05', 'E03', 'E01', 'E02')
IDLE_ROTATION = ('I05', 'I02', 'I01', 'I04', 'E01', 'E03')
IDLE_AUTO = 'auto'
IDLE_REST = 'rest'
IDLE_MODES = (
    (IDLE_AUTO, '自动轮播'),
    (IDLE_REST, '自然呼吸'),
    ('E03', '吃薯片'),
    ('E01', '偷吃大福'),
    ('I05', '掩嘴偷笑'),
    ('I02', '左右寻声'),
    ('I01', '好奇歪头'),
    ('I04', '困到点头'),
)
IDLE_MODE_KEYS = {k for k, _ in IDLE_MODES}
IDLE_MODE_LABELS = dict(IDLE_MODES)
IDLE_INTERVAL_MIN = 5
IDLE_INTERVAL_MAX = 120
IDLE_INTERVAL_DEFAULT = 15
CLICK_NORMAL = ('A02', 'A06', 'A07', 'A08', 'A09')
CLICK_PROTEST = 'A05'
CLICK_FURIOUS = 'A11'
HEAD_PET = 'A10'
# Alternate only six affected frames per blink. All choices use the same
# body pose as the cached loop. Preserve the cadence across interruptions.
BLINKS = ((75,), (37,94), (75,), (37,), (75,), (94,), (37,), (75,))
BLINK_FRAMES = {i:centre for centre in (37,75,94) for i in range(centre-2,centre+4)}
LABELS = {k: row[1] for k, row in CATALOG.items()}
LABELS.update(A01='自然待机', A03a='提起', A03b='悬空轻晃', A04='轻轻落地',
              R01='正常小跑', R02='旋风腿', ACC_ON='戴上墨镜', ACC_OFF='摘下墨镜')
# The last lift frame is the first pose of the swing.
LIFT_END = COUNTS['A03a'] - 1
DRAG_LENGTH = LIFT_END + COUNTS['A03b'] + COUNTS['A04']


def matches_category(key, category):
    if category == '互动动作':
        return key in MENU_INTERACTIVE
    return CATALOG.get(key, (None,))[0] == category


def clamp_idle_interval(value):
    if isinstance(value, bool):
        return IDLE_INTERVAL_DEFAULT
    try:
        num = int(value)
    except (TypeError, ValueError):
        return IDLE_INTERVAL_DEFAULT
    return max(IDLE_INTERVAL_MIN, min(IDLE_INTERVAL_MAX, num))


def load_idle_mode(root):
    if not root:
        return IDLE_AUTO
    prefs = read_json(root / 'idle_mode.json')
    if isinstance(prefs, dict):
        value = prefs.get(BUILTIN)
        if isinstance(value, str) and value in IDLE_MODE_KEYS:
            return value
    return IDLE_AUTO


def load_idle_interval(root):
    if not root:
        return IDLE_INTERVAL_DEFAULT
    prefs = read_json(root / 'idle_mode.json')
    if isinstance(prefs, dict) and 'interval' in prefs:
        return clamp_idle_interval(prefs.get('interval'))
    return IDLE_INTERVAL_DEFAULT


def save_idle_prefs(root, mode, interval):
    if root and mode in IDLE_MODE_KEYS:
        atomic_json(root / 'idle_mode.json', {BUILTIN: mode, 'interval': clamp_idle_interval(interval)})


def save_idle_mode(root, mode):
    save_idle_prefs(root, mode, load_idle_interval(root))


class Actions:
    def __init__(self, idle, folder):
        self.idle = idle
        self.folder = folder
        self.hashes = read_json(folder/'actions.json', {})
        self.recovery = None
        self.auto = True
        root = getattr(getattr(idle, 'library', None), 'root', None)
        self.idle_mode = load_idle_mode(root)
        self.idle_interval = load_idle_interval(root)
        self.rotation = cycle(IDLE_ROTATION)
        self.blinks = cycle(BLINKS)
        self.eyes = read_json(folder/'eyes.json', {})
        self.run = DragRun(idle)
        self.wander = Wander()
        self.last_click = None
        self._pang_chips = 4
        self._pang_land_from = (1.0, 0.0)
        self._snow_fired = False
        self._acc_transition = None
        self._cache = OrderedDict()
        self._eye_cache = {}
        self._cache_trim = QTimer(idle if isinstance(idle, QObject) else None)
        self._cache_trim.setSingleShot(True)
        self._cache_trim.timeout.connect(self.trim_actions)
        self.reset()

    def trim_actions(self):
        self._cache_trim.stop()
        self._cache.clear()

    def trim(self):
        self.trim_actions()
        self._eye_cache.clear()
        clear_gaze_cache()
        self.run.trim()

    def frame_pixmap(self, key, i):
        digest = self.hashes[key][i]
        cache_key = (key, i, digest)
        pix = self._cache.get(cache_key)
        if pix is not None:
            self._cache.move_to_end(cache_key)
            return pix
        data = file_bytes(self.folder/f'{key}-{i:03}.webp')
        pix = QPixmap.fromImage(decode(data, digest, i))
        self._cache[cache_key] = pix
        while len(self._cache) > ACTION_CACHE_LIMIT:
            self._cache.popitem(last=False)
        return pix

    def release_work(self):
        if self.recovery:
            self.recovery.stop()
            self.recovery = None

    def reset(self):
        self.gaze = Gaze()
        self.run.cancel()
        self.release_work()
        self.active = None
        self.beat = None
        self.manual = False
        self._snow_fired = False
        self._acc_transition = None
        self.index = -1
        self.start = self.origin = 0
        self.defer(0)

    def set_idle_mode(self, mode):
        if mode not in IDLE_MODE_KEYS:
            return False
        self.idle_mode = mode
        self.wander.defer()
        root = getattr(getattr(self.idle, 'library', None), 'root', None)
        try:
            save_idle_prefs(root, mode, self.idle_interval)
        except OSError:
            self.idle.message = '待机模式保存失败，仅本次有效'
        if mode == IDLE_REST:
            if self.active and self.active not in DRAG:
                self.cancel()
            else:
                self.idle.changed.emit()
            return True
        if mode == IDLE_AUTO:
            self.defer(max(0, self.idle.slot) - self.origin)
            self.idle.changed.emit()
            return True
        # Specific idle action selected: play it immediately when possible, then repeat at idle_interval.
        if self.playable() and self.idle.timer.isActive():
            dock = getattr(self.idle.pet, 'dock', None)
            if dock and dock.docked:
                self.idle.pet.undock_from_edge(animate=False)
            self.begin(mode, manual=False)
            return True
        self.defer(max(0, self.idle.slot) - self.origin)
        self.idle.changed.emit()
        return True

    def set_idle_interval(self, seconds):
        clamped = clamp_idle_interval(seconds)
        self.idle_interval = clamped
        root = getattr(getattr(self.idle, 'library', None), 'root', None)
        try:
            save_idle_prefs(root, self.idle_mode, clamped)
        except OSError:
            self.idle.message = '待机间隔保存失败，仅本次有效'
        self.defer(max(0, self.idle.slot) - self.origin)
        self.idle.changed.emit()
        return clamped

    def defer(self, slot):
        # Schedule the next idle gesture after the user-configured interval (5-120s).
        # Multiples of 5s remain aligned to the 120-frame A01 breathing loop boundary.
        self.due = slot + self.idle_interval * 24

    def _uses_rig(self):
        return bool(getattr(self.idle, 'uses_rig', False))

    def _action_length(self, key):
        if key in TRANSITION_KEYS:
            acc = getattr(self.idle, 'accessories', None)
            if acc is not None and self._acc_transition:
                return acc.clip_length(self._acc_transition[2])
            return TRANSITION_COUNT
        return COUNTS[key]

    def _rest_picture(self):
        a = self.idle
        acc = getattr(a, 'accessories', None)
        if self._uses_rig():
            plush = getattr(a, 'plush', None)
            if plush and not getattr(a, 'plush_failed', False):
                now = plush.continuous_time()
                pix = plush.render_action(now, plush.next_blink(now), 'A01',
                                          large=a.pet.width() > 220)
                return acc.apply_rest(pix) if acc is not None else pix
            return acc.apply_rest(a.still) if acc is not None else a.still
        pix = a.frames[0] if a.frames else getattr(a, 'still', None)
        return acc.apply_rest(pix) if (acc is not None and pix is not None) else pix

    def available(self):
        a = self.idle
        if self._uses_rig():
            return bool(a.plush and not a.plush_failed and a.pet.isVisible() and not a.ready.isActive())
        return (a.uses_outfit and a.key == BUILTIN and a.enabled and not a.failed and
                bool(a.frames) and a.pet.isVisible() and not a.ready.isActive())

    def playable(self):
        pet = self.idle.pet
        # Release clears capture before the feedback state changes to land.
        return self.available() and not self.idle.job and not (pet.offset is not None and pet.dragged)

    def manual_play(self, key):
        a = self.idle
        if (key not in CATALOG and key not in RUN_MODES and key != 'A03a') or not self.playable() or not a.timer.isActive():
            return False
        dock = getattr(a.pet, 'dock', None)
        if dock and dock.docked:
            a.pet.undock_from_edge(animate=False)
        if key in RUN_MODES:
            if self.run.begin(1, manual_key=key):
                return True
            a.message = '跑姿资源异常，请检查初始红衣资源'
            a.changed.emit()
            return False
        return self.begin(key, manual=True)

    def play(self, key):
        a = self.idle
        if (key not in COUNTS or key in DRAG or not self.available() or not a.timer.isActive()
                or a.pet.feedback.state in ('lift','held')):
            return False
        if key == self.active:
            return True
        return self.begin(key)

    def click_response(self, tier=0):
        if tier >= 3:
            return self.play(CLICK_FURIOUS)
        if tier >= 1:
            return self.play(CLICK_PROTEST)
        if self.active in CLICK_NORMAL:
            return self.play(self.active)
        choices = [k for k in CLICK_NORMAL if k != self.last_click] or list(CLICK_NORMAL)
        key = random.choice(choices)
        if self.play(key):
            self.last_click = key
            return True
        return False

    def pet_head(self):
        return self.play(HEAD_PET)

    def begin_accessory_transition(self, equip, acc_key=SUNGLASSES):
        """Play the seamless put-on (forward) or take-off (reverse) transition clip."""
        a = self.idle
        acc = getattr(a, 'accessories', None)
        if acc is None or not self.playable() or not a.timer.isActive():
            return False
        if not acc.clip_available(acc_key):
            return False
        clip_key = acc.clip_key_for(acc_key)
        total = acc.clip_length(clip_key)
        if total <= 0:
            return False
        dock = getattr(a.pet, 'dock', None)
        if dock and dock.docked:
            a.pet.undock_from_edge(animate=False)
        target_key = TRANSITION_ON if equip else TRANSITION_OFF
        # If reversing mid-transition, smoothly continue from the exact matching frame!
        start_offset = 0
        if self.active in TRANSITION_KEYS and self._acc_transition and self._acc_transition[2] == clip_key:
            cur_i = max(0, min(total - 1, self.index))
            if self.active != target_key:
                start_offset = max(0, min(total - 1, (total - 1) - cur_i))
        self._cache_trim.stop()
        self.run.cancel()
        self.wander.defer()
        self.release_work()
        self.manual = True
        self.active = target_key
        self._acc_transition = (acc_key, bool(equip), clip_key)
        self._snow_fired = False
        self.start = -start_offset
        self.origin = 0
        self.index = start_offset - 1
        if hasattr(a, 'reset_clock'):
            a.reset_clock(-1)
        else:
            a.clock.start()
            a.slot = -1
        a.tick()
        a.changed.emit()
        return self.active == target_key

    def begin(self, key, manual=False):
        self._cache_trim.stop()
        self.run.cancel()
        self.wander.defer()
        self.manual = manual
        a = self.idle
        self.release_work()
        self._acc_transition = None
        if self._uses_rig():
            if key == 'E03':
                import pang_motion
                self._pang_chips = random.choice(pang_motion.CHIP_CHOICES)
            if key == 'A03a':
                self._pang_land_from = (1.0, 0.0)
        self.active = key
        self._snow_fired = False
        self.start = self.origin = 0
        self.index = -1
        if hasattr(a, 'reset_clock'):
            a.reset_clock(-1)
        else:
            a.clock.start()
            a.slot = -1
        a.tick()
        a.changed.emit()
        return self.active == key

    def lift(self):
        if self.available() and self.idle.timer.isActive():
            self.begin('A03a')

    def land(self):
        a = self.idle
        if self.active not in ('A03a','A03b'):
            return
        if self._uses_rig():
            import math
            if self.active == 'A03a':
                lift_amt = max(0.0, min(1.0, max(0, self.index) / max(1, LIFT_END)))
                swing_amt = 0.0
            else:
                phase = (max(0, self.index) % COUNTS['A03b']) / COUNTS['A03b']
                lift_amt = 1.0
                swing_amt = 0.105 * math.sin(2.0 * math.pi * phase)
            self._pang_land_from = (lift_amt, swing_amt)
            self.active = 'A04'
            self.start = self.origin = self.index = 0
            if hasattr(a, 'reset_clock'):
                a.reset_clock(0)
            else:
                a.slot = 0
                a.clock.start()
            a.timer.start(max(1, 42 - a.clock.elapsed()))
            a.changed.emit()
            return
        pose = (lift if self.active == 'A03a' else loop)(self.index)
        if not any(pose):
            self.cancel()
            return
        self.active = 'A04'
        self.start = self.origin = self.index = 0
        if hasattr(a, 'reset_clock'):
            a.reset_clock(0)
        else:
            a.slot = 0
            a.clock.start()
        if pose != BASE:
            self.recovery = Recovery(self.folder.parent, a.original, pose, POOL)
        # Frame zero is the image the user released. Do not replace it.
        a.timer.start(max(1, 42 - a.clock.elapsed()))
        a.changed.emit()

    def cancel(self, defer_wander=True):
        self.manual = False
        self.release_work()
        if self.run.gait:
            # Run frames have their own cadence. Restart the A01 time base.
            self.run.cancel()
            if hasattr(self.idle, 'reset_clock'):
                self.idle.reset_clock(-1)
            else:
                self.idle.clock.start()
                self.idle.slot = -1
        elif not self.active:
            self.defer(max(0, self.idle.slot)-self.origin)
            return
        self.beat = None
        self.origin = max(0, self.idle.slot)
        self.active = None
        self._snow_fired = False
        self._acc_transition = None
        self.index = -1
        if self._uses_rig():
            self.idle.plush_eating = False
            if self.idle.plush is not None:
                self.idle.plush.timeline.eating = False
        self.idle.pet.picture = self._rest_picture()
        self.idle.pet.update()
        self.idle.changed.emit()
        self.defer(max(0,self.idle.slot)-self.origin)
        if defer_wander:
            self.wander.defer()
        else:
            self.wander.breathe()
        if self._cache:
            self._cache_trim.start(15000)

    def finish_wander(self):
        follow_up = self.wander.finish()
        if follow_up is not None and self.auto and self.idle_mode != IDLE_REST:
            local = max(0, self.idle.slot) - self.origin
            self.due = min(self.due, local + round(follow_up * 24))

    def resting(self, local):
        lap, i = divmod(local, len(self.idle.frames))
        if lap != self.beat:
            self.beat = lap
            self.pattern = next(self.blinks)
        centre = BLINK_FRAMES.get(i)
        if centre is not None and ((centre in self.pattern) != (centre == 75)):
            try:
                digest = self.eyes[str(i)]
                cache_key = (i, digest)
                pix = self._eye_cache.get(cache_key)
                if pix is None:
                    data = file_bytes(self.folder/f'eye-{i:03}.webp')
                    pix = QPixmap.fromImage(decode(data, digest, i))
                    self._eye_cache[cache_key] = pix
                return pix
            except (OSError, ValueError, KeyError, TypeError):
                # Retain the complete base loop if a variant is unavailable.
                pass
        return self.idle.frames[i]

    def _gaze_weight(self, local):
        if not self.auto:
            return 1.
        # Ease back to the front pose before the next choreographed clip or stroll.
        if self.idle_mode == IDLE_REST:
            w = 1.
        else:
            t = min(1., max(0., (self.due-local)/9.))
            w = t*t*(3-2*t)
        w *= self.wander.gaze_weight(self.idle.pet, self)
        return w

    def _maybe_launch_snow(self, key, i):
        if key == 'E04' and not self._snow_fired and i >= SNOWBALL_LAUNCH_FRAME:
            self._snow_fired = True
            snow = getattr(self.idle.pet, 'snow', None)
            if snow is not None:
                snow.launch(self.idle.pet, origin_frac=(0.24, 0.36))

    def _rig_picture(self, slot):
        import pang_motion
        a = self.idle
        plush = a.plush
        if not plush or a.plush_failed:
            return a.still
        local = slot - self.origin
        if not self.active and self.wander.ready(a.pet, self):
            session = self.wander.plan(a.pet)
            if session is not None and self.run.begin_wander(session):
                return a.pet.picture
            self.wander.defer()
        if self.auto and self.idle_mode != IDLE_REST and not self.active and local >= self.due:
            p = a.pet
            dock = getattr(p, 'dock', None)
            if (p.offset is not None or p.feedback.state != 'idle' or p.menu.isVisible()
                    or (dock and dock.active) or local - self.due > 3):
                self.defer(local)
            else:
                next_key = next(self.rotation) if self.idle_mode == IDLE_AUTO else self.idle_mode
                if next_key == 'E03':
                    self._pang_chips = random.choice(pang_motion.CHIP_CHOICES)
                self.active, self.start = next_key, slot
                a.changed.emit()
        key = self.active
        now = plush.continuous_time()
        large = a.pet.width() > 220
        if not key:
            a.plush_eating = False
            plush.timeline.eating = False
            blink = plush.next_blink(now)
            w = self._gaze_weight(local)
            if hasattr(plush, 'render_action_image'):
                img = plush.render_action_image(now, blink, 'A01', large=large)
                pix = self.gaze.follow_image(a.pet, img, slot, True, (1-blink)**2, w)
            else:
                pix = plush.render_action(now, blink, 'A01', large=large)
                pix = self.gaze.follow(a.pet, pix, slot, True, (1-blink)**2, w)
            acc = getattr(a, 'accessories', None)
            return acc.apply_gaze_idle(pix, None, 0, self.gaze.yaw * w, self.gaze.pitch * w) if acc is not None else pix
        i = slot - self.start
        if key in TRANSITION_KEYS:
            acc = getattr(a, 'accessories', None)
            if acc is not None and self._acc_transition:
                clip_key = self._acc_transition[2]
                total = acc.clip_length(clip_key)
                if 0 <= i < total:
                    self.index = i
                    fi = i if key == TRANSITION_ON else (total - 1 - i)
                    try:
                        pix = acc.clip_pixmap(clip_key, fi)
                        return acc.apply_transition_extras(pix, suppress_acc=self._acc_transition[0], frame_idx=fi, total=total)
                    except (OSError, ValueError, KeyError, IndexError, TypeError):
                        logging.getLogger('pet').warning('配饰过渡 %s 第 %d 帧不可用', clip_key, fi)
            self.cancel(defer_wander=True)
            return self._rest_picture()
        if key == 'A03a' and i > LIFT_END:
            self.active = key = 'A03b'
            self.start += LIFT_END
            i -= LIFT_END
            a.changed.emit()
        if self.manual and key == 'A03b' and i >= COUNTS[key]:
            self.start += COUNTS[key]
            i = slot - self.start
            self._pang_land_from = (1.0, 0.0)
            self.active = key = 'A04'
            a.changed.emit()
        if key == 'A03b':
            i %= COUNTS[key]
        total = self._action_length(key)
        acc = getattr(a, 'accessories', None)
        if i < total:
            self.index = i
            eating = (key == 'E03')
            if eating != a.plush_eating:
                a.plush_eating = eating
                plush.timeline.eating = eating
                a.changed.emit()
            if key in DREAMINA_ACTIONS:
                try:
                    pix = self.frame_pixmap(f'P_{key}', i)
                    self._maybe_launch_snow(key, i)
                    return acc.apply_tracked(pix, None, f'P_{key}', i) if acc is not None else pix
                except (OSError, AttributeError, ValueError, KeyError, IndexError, TypeError):
                    logging.getLogger('pet').warning('动作 P_%s 第 %d 帧不可用', key, i)
                    if key not in pang_motion.ACTION_IDS:
                        a.message = LABELS.get(key, key) + '资源异常，已恢复自然待机'
                        self.cancel(defer_wander=True)
                        return self._rest_picture()
            blink = plush.next_blink(now, suppress=key in pang_motion.BLINK_SUPPRESSED)
            if key == 'E03':
                pix = plush.render_action(now, blink, 'E03', progress=i / 24.0,
                                          large=large, chips=self._pang_chips)
                return acc.apply_rest(pix) if acc is not None else pix
            if key == 'A04':
                lift_amt, swing_amt = self._pang_land_from
                prog = i / max(1, total - 1)
                pix = plush.render_action(now, blink, 'A04',
                                          progress=prog, yaw=swing_amt, drive=lift_amt, large=large)
                return acc.apply_pang_drag(pix, 'A04', prog, lift_amt, swing_amt) if acc is not None else pix
            if key == 'A03b':
                prog = i / COUNTS[key]
                pix = plush.render_action(now, blink, 'A03b', progress=prog, large=large)
                return acc.apply_pang_drag(pix, 'A03b', prog) if acc is not None else pix
            prog = i / max(1, total - 1)
            pix = plush.render_action(now, blink, key, progress=prog, large=large)
            if acc is not None:
                if key == 'A03a':
                    return acc.apply_pang_drag(pix, 'A03a', prog)
                return acc.apply_rest(pix)
            return pix
        auto_finished = (not self.manual and self.active not in DRAG)
        self.cancel(defer_wander=not auto_finished)
        return self._rest_picture()

    def picture(self, slot):
        a = self.idle
        if self._uses_rig():
            return self._rig_picture(slot)
        acc = getattr(a, 'accessories', None)
        if a.key != BUILTIN:
            if self.wander.ready(a.pet, self):
                session = self.wander.plan(a.pet)
                if session is not None and self.run.begin_wander(session):
                    return a.pet.picture
                self.wander.defer()
            pix = a.frames[slot % len(a.frames)]
            return acc.apply_rest(pix) if acc is not None else pix
        local = slot-self.origin
        if not self.active and self.wander.ready(a.pet, self):
            session = self.wander.plan(a.pet)
            if session is not None and self.run.begin_wander(session):
                return a.pet.picture
            self.wander.defer()
        if self.auto and self.idle_mode != IDLE_REST and not self.active and local >= self.due:
            p = a.pet
            dock = getattr(p, 'dock', None)
            if p.offset is not None or p.feedback.state != 'idle' or p.menu.isVisible() or (dock and dock.active) or local-self.due>3:
                self.defer(local)
            else:
                next_key = next(self.rotation) if self.idle_mode == IDLE_AUTO else self.idle_mode
                self.active, self.start = next_key, slot
                a.changed.emit()
        key = self.active
        if not key:
            pix = self.resting(local)
            i = local % len(a.frames)
            centre = BLINK_FRAMES.get(i)
            openness = 1.
            if centre is not None and centre in self.pattern:
                openness = (0.8, 0.35, 0., 0., 0.35, 0.8)[i-centre+2]
            w = self._gaze_weight(local)
            pix = self.gaze.follow(a.pet, pix, slot, False, openness, w)
            return acc.apply_gaze_idle(pix, None, i, self.gaze.yaw * w, self.gaze.pitch * w) if acc is not None else pix
        i = slot-self.start
        if key in TRANSITION_KEYS:
            if acc is not None and self._acc_transition:
                clip_key = self._acc_transition[2]
                total = acc.clip_length(clip_key)
                if 0 <= i < total:
                    self.index = i
                    fi = i if key == TRANSITION_ON else (total - 1 - i)
                    try:
                        pix = acc.clip_pixmap(clip_key, fi)
                        return acc.apply_transition_extras(pix, suppress_acc=self._acc_transition[0], frame_idx=fi, total=total)
                    except (OSError, ValueError, KeyError, IndexError, TypeError):
                        logging.getLogger('pet').warning('配饰过渡 %s 第 %d 帧不可用', clip_key, fi)
            self.cancel(defer_wander=True)
            return self._rest_picture()
        if key == 'A03a' and i > LIFT_END:
            self.active = key = 'A03b'
            self.start += LIFT_END
            i -= LIFT_END
            a.changed.emit()
        # A menu or library gesture swings once. A real drag waits for release.
        if self.manual and key == 'A03b' and i >= COUNTS[key]:
            self.start += COUNTS[key]
            i = slot-self.start
            self.active = key = 'A04'
            a.changed.emit()
        if key == 'A03b':
            i %= COUNTS[key]
        if i < COUNTS[key]:
            try:
                if key == 'A04' and self.recovery and i < self.recovery.until:
                    if i == 0:
                        return a.pet.picture
                    image = self.recovery.frame(i)
                    if image is None:
                        return a.pet.picture
                    self.index = i
                    pix = QPixmap.fromImage(image)
                    return acc.apply_tracked(pix, None, 'A04', i) if acc is not None else pix
                pix = self.frame_pixmap(key, i)
                self.index = i
                self._maybe_launch_snow(key, i)
                return acc.apply_tracked(pix, None, key, i) if acc is not None else pix
            except (OSError, AttributeError, ValueError, KeyError, IndexError, TypeError):
                logging.getLogger('pet').warning('动作 %s 第 %d 帧不可用', key, i)
                a.message = LABELS.get(key, '拖动')+'资源异常，已恢复自然待机'
        auto_finished = (not self.manual and self.active not in DRAG)
        self.cancel(defer_wander=not auto_finished)
        return self._rest_picture()
