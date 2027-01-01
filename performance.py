"""Playback policy and opt-in process metrics. No system-wide monitoring."""
import ctypes as c
from functools import cache
import os
import sys
import time

from PySide6.QtCore import QObject, QTimer, Signal
from snapshots import atomic_json, read_json

MODES = {'auto': '自动', 'quality': '高质量', 'eco': '节能'}


@cache
def power_api():
    io = c.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    io.IOPSCopyPowerSourcesInfo.restype = c.c_void_p
    io.IOPSGetProvidingPowerSourceType.argtypes = [c.c_void_p]
    io.IOPSGetProvidingPowerSourceType.restype = c.c_void_p
    cf.CFStringGetCString.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_uint32]
    cf.CFStringGetCString.restype = c.c_bool
    cf.CFRelease.argtypes = [c.c_void_p]
    cf.CFRelease.restype = None
    return io, cf


def power():
    if sys.platform == 'darwin':
        try:
            io, cf = power_api()
            info = io.IOPSCopyPowerSourcesInfo()
            if info:
                try:
                    source = io.IOPSGetProvidingPowerSourceType(info)
                    buf = c.create_string_buffer(64)
                    if source and cf.CFStringGetCString(source, buf, len(buf), 0x08000100):
                        return {b'AC Power': 'ac', b'Battery Power': 'battery',
                                b'UPS Power': 'battery'}.get(buf.value, 'unknown')
                finally:
                    cf.CFRelease(info)
        except (AttributeError, OSError):
            pass
    return 'unknown'


@cache
def proc_api():
    return c.CDLL('/usr/lib/libproc.dylib')


def resident():
    if sys.platform == 'darwin':
        try:
            # PROC_PIDTASKINFO starts with virtual and resident byte counts.
            fields = (c.c_uint64 * 12)()
            size = c.sizeof(fields)
            if proc_api().proc_pidinfo(os.getpid(), 4, 0, fields, size) == size:
                return round(fields[1]/2**20, 2)
        except (OSError, AttributeError):
            pass
    return None


def rate(mode, source, fps, interacting=False):
    if mode == 'eco' or (mode == 'auto' and source == 'battery' and not interacting):
        return min(12, fps)
    return fps


class Performance(QObject):
    changed = Signal()

    def __init__(self, pet, path=None):
        super().__init__(pet)
        self.pet, self.path = pet, path
        self.started = time.monotonic()
        self.source = 'unknown'
        self.saved = True
        data = read_json(path) if path else None
        mode = data.get('mode') if isinstance(data, dict) else None
        self.mode = mode if isinstance(mode, str) and mode in MODES else 'auto'
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.refresh)

    def choose(self, mode):
        if mode not in MODES:
            return
        self.mode = mode
        if self.path:
            try:
                atomic_json(self.path, {'mode': mode})
                self.saved = True
            except OSError:
                self.saved = False
        self.refresh()
        self.changed.emit()

    def refresh(self):
        if self.mode == 'auto' and self.pet.isVisible():
            source = power()
            if not self.poll.isActive():
                self.poll.start(30000)
            if source != self.source:
                self.source = source
                self.changed.emit()
        else:
            self.poll.stop()

    def idle_rate(self, fps):
        return rate(self.mode, self.source, fps)

    def target(self, fps):
        idle = getattr(self.pet, 'idle', None)
        actions = getattr(idle, 'actions', None) if idle else None
        active_clip = bool(actions and (actions.active is not None or actions.run.gait is not None))
        plush_snack = bool(idle and getattr(idle, 'plush_eating', False))
        busy = (self.pet.feedback.state != 'idle' or self.pet.offset is not None
                or active_clip or plush_snack)
        return rate(self.mode, self.source, fps, busy)


def mark(pet):
    return time.monotonic(), time.process_time(), pet.painted


def metrics(pet, previous):
    now, cpu, frames = mark(pet)
    dt = max(now - previous[0], 0.001)
    idle = pet.idle
    if idle.uses_rig and idle.plush and not idle.plush_failed:
        gait = idle.actions.run.gait
        if gait:
            action = gait.state
            fps = 0 if gait.state == 'hold' else idle.actions.run.rate()
        else:
            action = idle.actions.active or ('PANG_SNACK' if idle.plush.timeline.eating else 'PANG_IDLE')
            fps = idle.playback_fps()
    else:
        gait = idle.actions.run.gait
        action = gait.state if gait else idle.actions.active or pet.feedback.state
        fps = (0 if gait.state == 'hold' else idle.actions.run.rate()) if gait else idle.playback_fps()
    return dict(mode=pet.performance.mode, uptime_s=int(now-pet.performance.started),
                cpu_pct=round(100*(cpu-previous[1])/dt, 2), rss_mib=resident(),
                painted_fps=round((frames-previous[2])/dt, 1),
                cache_mib=round(sum(f.width()*f.height()*f.depth() for f in idle.frames)/8/2**20, 1),
                visible=pet.isVisible(), action=action, fallback=idle.failed,
                target_fps=pet.performance.target(fps) if idle.timer.isActive() else 0)
