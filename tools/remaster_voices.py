"""Offline only: render the approved click cuts from the isolated vocal stems.

Requires NumPy, SciPy and local recording assets. The Mac build uses the
rendered WAVs directly and needs no audio processing dependencies.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from click_voice import NORMAL, PROTEST, SOURCE

FS = 24000
LIBRARY = ROOT / 'local/互动音效'
ORIGINAL = LIBRARY / '人声版'
STEMS = ROOT / 'work/voice2'
# Signed dB at the anchors. Keep the already bright shouts gentle around 5 kHz.
HZ = [0, 300, 500, 820, 1100, 1650, 2600, 3800, 5300, 7400, 9800, 12000]
SOFT = [0, -1, -1, -3, -1, 2, 5, 6, 6, 5, 1, -30]
CURVES = {
    'V01-07': [0, -3, -2, -1, 2, 5, 8, 8, 7, 5, 0, -30],
    'V02-01': [0, -2, -2, -2, 1, 4, 7, 8, 7, 5, 0, -30],
    'V06-19': [0, -1, -1, -4, -1, 2, 6, 7, 7, 5, 1, -30],
    'V06-04': [0, -1, -1, -2, -1, 1, 3, 3, 1, 2, 0, -30],
    'V06-01': [0, -1, -1, -1, 0, 1, 1, 1, -1, 1, 0, -30],
    'V06-15': [0, -1, -1, -2, 0, 1, 3, 3, 2, 2, 0, -30],
    'V02-03': [0, -1, -1, -2, -1, 1, 2, 1, -1, 1, 0, -30],
    'V02-04': [0, -1, -1, -1, -1, 1, 2, 1, -2, 0, 0, -30],
    'V06-10': [0, -1, -1, -1, 0, 0, 1, 1, 0, 1, 0, -30],
}


def weighted_rms(x):
    """Full-cut K-weighted RMS for level matching, including sub-400 ms sounds."""
    k = np.tan(np.pi * 1681.97445 / FS)
    a, hi = k / .70717524, 10**(3.99984385/20)
    mid = hi**.49966677
    y = signal.lfilter([hi+mid*a+k*k, 2*(k*k-hi), hi-mid*a+k*k],
                       [1+a+k*k, 2*(k*k-1), 1-a+k*k], x)
    k = np.tan(np.pi * 38.13547 / FS)
    a = k / .500327
    y = signal.lfilter([1, -2, 1], [1, 2*(k*k-1)/(1+a+k*k), (1-a+k*k)/(1+a+k*k)], y)
    return np.sqrt(np.mean(y*y))


def peak(x):
    return np.max(abs(signal.resample_poly(x, 4, 1)))


def master(key, stem, reference):
    # Follow the approved voice envelope without gating individual harmonics.
    env = np.sqrt(ndimage.uniform_filter1d(reference**2, 360).clip(0))
    envelope = ndimage.maximum_filter1d(env, 480)
    gate = ndimage.gaussian_filter1d(np.clip(envelope/(env.max()*.08), 0, 1), 105)
    hp = signal.butter(5, 195 if key == 'V01-07' else 235, 'highpass', fs=FS, output='sos')
    x = signal.sosfiltfilt(hp, stem)
    curve = np.power(10., np.asarray(CURVES.get(key, SOFT))/20)
    fir = signal.firwin2(513, HZ, curve, fs=FS)
    x = signal.fftconvolve(x, fir, mode='same') * gate
    x[:240] *= np.sin(np.linspace(0, np.pi/2, 240))**2
    x[-480:] *= np.cos(np.linspace(0, np.pi/2, 480))**2
    x *= min(weighted_rms(reference)/weighted_rms(x), .80/peak(x))
    if not np.isfinite(x).all() or abs(x).max() >= 1:
        raise ValueError(f'{key}: invalid samples')
    return np.rint(x*32768).astype('<i2')


def audition_b(key, pcm):
    """Reproduce B from the exact 16-bit v0.0.19 master used for auditioning."""
    x = pcm.astype(float) / 32768

    def amp(db):
        return np.power(10., db / 20)

    def db(value):
        return 20 * np.log10(np.maximum(value, 1e-9))

    def rms(y, ms=34):
        return np.sqrt(ndimage.uniform_filter1d(y*y, round(ms*FS/1000)).clip(1e-14))

    def blur(y, ms):
        return ndimage.gaussian_filter1d(y, ms*FS/1000)

    def band(low, high):
        sos = signal.butter(3, [low, high], fs=FS, btype='bandpass', output='sos')
        return signal.sosfiltfilt(sos, x)

    # Reduce low-mid buildup in dense vowels, preserve brighter syllables.
    body = band(360, 920) if key == 'V01-07' else band(500, 1050)
    low, treble = band(210, 550), band(1850, 4200)
    ref = np.maximum(rms(x), .04*x.std())
    dense = blur(np.clip((rms(body)/ref-.33)/.44, 0, 1), 13)
    dark = blur(np.clip((rms(low)/ref-.25)/.45, 0, 1), 15)
    soft = blur(np.clip((.29-rms(treble)/ref)/.24, 0, 1), 12)
    y = x + (amp(-4.25*dense)-1)*body + (amp(-2.6*dark)-1)*low + (amp(2.4*soft)-1)*treble

    # Gentle onset and release shaping without a gate between syllables.
    e = blur(rms(x, 12), 3)
    local = np.maximum(ndimage.maximum_filter1d(e, round(FS*.24)), .18*e.max())
    a = np.exp(-1000/(42*FS))
    lag = signal.lfilter([1-a], [1, -a], e)
    lead = db(e/np.maximum(lag, .06*e.max()))
    tail = np.clip((db(e/local)+3)*.32, -4., 0)
    y *= amp(.25*blur(1.8*np.tanh(lead/4) + tail, 6))
    ramp = np.sin(np.linspace(0, np.pi/2, 72))**2
    y[:len(ramp)] *= ramp
    y[-len(ramp):] *= ramp[::-1]
    y *= weighted_rms(x)/weighted_rms(y)
    if not np.isfinite(y).all() or peak(y) >= .92:
        raise ValueError(f'{key}: unsafe B master level')
    return np.rint(y*32768).astype('<i2')


def render(dest):
    with (ORIGINAL/'分类索引.csv').open(encoding='utf-8-sig') as index:
        cuts = {row['id']: row for row in csv.DictReader(index)}
    tracks = {}
    for key in NORMAL + PROTEST:
        row = cuts[key]
        name = Path(row['file'])
        if name.is_absolute() or '..' in name.parts or not name.name.startswith(key+'_'):
            raise ValueError(key)
        sr, old = wavfile.read(ORIGINAL/name)
        if sr != FS or old.dtype != np.int16 or old.ndim != 1:
            raise ValueError(key)
        reference = old.astype(float)/32768
        track = int(key[1:3])
        if track not in tracks:
            sr, y = wavfile.read(STEMS/f's{track}.wav')
            if sr != 44100 or y.ndim != 1 or y.dtype != np.float32:
                raise ValueError(f'Unexpected stem format: {track}')
            tracks[track] = signal.resample_poly(y.astype(float), 80, 147)
        start = round(float(row['start'])*FS)
        # The cut index stores four decimal places. Recover sample alignment.
        options = [tracks[track][i:i+len(old)] for i in range(start-2, start+3) if i >= 0]
        stem = max((x for x in options if len(x) == len(old)),
                   key=lambda x: np.dot(x, reference), default=None)
        if stem is None or not np.corrcoef(stem, reference)[0, 1] > .95:
            raise ValueError(f'{key}: wrong source or cut')
        result = audition_b(key, master(key, stem, reference))
        ratio = weighted_rms(result/32768.) / weighted_rms(reference)
        if abs(20*np.log10(ratio)) > .1 or result[0] or result[-1]:
            raise ValueError(f'{key}: level or edge check failed')
        path = dest/name
        path.parent.mkdir(parents=True, exist_ok=True)
        wavfile.write(path, FS, result)


if __name__ == '__main__':
    render(SOURCE)
