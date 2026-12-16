"""
Synthetic 24-hour sensor log for a made-up cable-stayed bridge.

Six channels, 31.2 million samples in all:

    acc_mid    deck acceleration, midspan, vertical      100 Hz   8.64M
    acc_qtr    deck acceleration, quarter span, vertical  100 Hz   8.64M
    acc_cable  stay cable C14 acceleration                100 Hz   8.64M
    strain     girder strain, midspan bottom flange        50 Hz   4.32M
    wind       wind speed at deck level                    10 Hz   0.86M
    temp       deck temperature                             1 Hz   0.09M

The signals come from a small physical model: deck and cable modes driven by traffic
and wind, natural frequencies that drop as the deck warms up, and five planted
events to zoom into (an earthquake, vortex-induced vibration, a squall, an
overweight convoy and a sensor fault). Everything is seeded, so every run produces
the same day.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

DAY = pd.Timestamp("2026-03-14")
T0_MS = DAY.value // 1_000_000  # epoch milliseconds; plotly reads numbers on a date axis as ms
SECONDS = 86_400
SPAN_M = 420.0  # main span


@dataclass(frozen=True)
class Channel:
    key: str
    label: str
    short: str
    unit: str
    fs: int  # samples per second

    @property
    def n(self):
        return SECONDS * self.fs

    @property
    def step_ms(self):
        return 1000 // self.fs


CHANNELS = [
    Channel("acc_mid", "Deck acceleration · midspan", "Midspan accel", "m/s²", 100),
    Channel("acc_qtr", "Deck acceleration · quarter span", "Quarter-span accel", "m/s²", 100),
    Channel("acc_cable", "Stay cable C14 acceleration", "Cable C14 accel", "m/s²", 100),
    Channel("strain", "Girder strain · midspan", "Girder strain", "µε", 50),
    Channel("wind", "Wind speed · deck level", "Wind speed", "m/s", 10),
    Channel("temp", "Deck temperature", "Deck temp", "°C", 1),
]
BY_KEY = {c.key: c for c in CHANNELS}
TOTAL_SAMPLES = sum(c.n for c in CHANNELS)

# Deck modes: design frequency at 10 °C, damping ratio, and mode-shape value at the
# midspan and quarter-span sensors.
MODES = [
    ("1st vertical", 0.382, 0.012, 1.00, 0.71),
    ("2nd vertical", 0.791, 0.010, 0.05, 1.00),
    ("3rd vertical", 1.046, 0.009, -1.00, 0.71),
    ("1st torsion", 1.418, 0.011, 0.55, 0.40),
    ("4th vertical", 1.982, 0.010, 0.10, -1.00),
    ("5th vertical", 2.604, 0.012, 1.00, -0.71),
]
CABLE_F1 = 1.118  # stay cable C14 fundamental at 10 °C (harmonics n·f1)
TEMP_COEF = -0.0032  # relative frequency change per °C (a warmer deck is softer)


def _t(h, m=0, s=0):
    return h * 3600 + m * 60 + s


# Planted events (seconds of day)
QUAKE_AT = _t(2, 41, 17)
VIV = (_t(10, 24), _t(11, 16))
SQUALL = (_t(15, 34), _t(16, 9))
CONVOY_AT = _t(17, 52, 10)
FAULT = (_t(20, 13, 5), _t(20, 19, 40))  # quarter-span accel stuck, then spikes


# ---------------------------------------------------------------- helpers

def _lowpass_noise(rng, n, fs, fc):
    """Unit-variance Gaussian noise low-passed at fc Hz (FFT brick-wall)."""
    spec = np.fft.rfft(rng.standard_normal(n))
    spec[np.fft.rfftfreq(n, 1 / fs) > fc] = 0
    out = np.fft.irfft(spec, n)
    return out / out.std()


def _interp(values, fs_from, fs_to, n_to):
    """Linear interpolation of a slow series onto a faster clock."""
    t_from = np.arange(len(values)) / fs_from
    return np.interp(np.arange(n_to) / fs_to, t_from, values)


def _resonators(freqs, f0s, zetas, weights):
    """Sum of single-degree-of-freedom acceleration FRFs (complex)."""
    h = np.zeros(len(freqs), dtype=complex)
    for f0, z, w in zip(f0s, zetas, weights):
        r = freqs / f0
        h += w * r**2 / (1 - r**2 + 2j * z * r)
    return h


# ---------------------------------------------------------------- synthesis

def _temperature(rng):
    s = np.arange(SECONDS)
    hour = s / 3600
    base = 10.5 - 6.2 * np.cos(2 * np.pi * (hour - 3.0) / 24)  # min ~04:00, max ~15:00
    base -= 2.6 * np.exp(-0.5 * ((hour - 15.9) / 0.45) ** 2)  # squall cools the deck
    return base + 0.25 * _lowpass_noise(rng, SECONDS, 1, 1 / 900) + 0.03 * rng.standard_normal(SECONDS)


def _wind(rng):
    fs = 10
    n = SECONDS * fs
    hour = np.arange(n) / fs / 3600
    mean = 3.8 + 2.4 * np.exp(-0.5 * ((hour - 14.0) / 3.5) ** 2)
    a, b = VIV[0] / 3600, VIV[1] / 3600
    steady = 1 / (1 + np.exp(-(hour - a) * 40)) * 1 / (1 + np.exp((hour - b) * 40))
    mean = mean * (1 - steady) + 9.1 * steady  # steady crosswind in the lock-in band
    s0, s1 = SQUALL[0] / 3600, SQUALL[1] / 3600
    squall = np.clip((hour - s0) / 0.05, 0, 1) * np.exp(-np.clip(hour - s0, 0, None) / 0.32) * (hour < s1 + 0.5)
    mean += 13.5 * squall
    turb_i = 0.16 * (1 - 0.75 * steady) + 0.1 * squall  # steady wind is smooth
    u = mean * (1 + turb_i * _lowpass_noise(rng, n, fs, 0.5))
    return np.clip(u, 0.2, None)


def _traffic(rng):
    """Vehicle arrivals on the span, returned as 50 Hz impulse weights (tonnes)."""
    fs = 50
    n = SECONDS * fs
    hour = np.arange(SECONDS) / 3600
    profile = (0.04 + 0.32 * np.exp(-0.5 * ((hour - 8.0) / 1.0) ** 2)
               + 0.18 * np.exp(-0.5 * ((hour - 12.5) / 2.5) ** 2)
               + 0.34 * np.exp(-0.5 * ((hour - 17.3) / 1.2) ** 2))
    imp = np.zeros(n)
    for rate, tmin, tmax in ((profile, 1.2, 2.2), (profile * 0.07, 12, 30)):  # cars, trucks
        counts = rng.poisson(rate)
        secs = np.repeat(np.arange(SECONDS), counts)
        idx = secs * fs + rng.integers(0, fs, len(secs))
        np.add.at(imp, idx, rng.uniform(tmin, tmax, len(secs)))
    for k, w in enumerate((64, 68, 61)):  # overweight convoy, trucks 5 s apart
        imp[(CONVOY_AT + 5 * k) * fs] += w
    return imp


def _fft_convolve(x, kernel, block=1 << 16):
    """Causal convolution, FFT overlap-add in blocks (keeps memory small)."""
    m = len(kernel)
    nfft = 1 << (block + m - 2).bit_length()
    k = np.fft.rfft(kernel, nfft)
    out = np.zeros(len(x) + m - 1)
    for s in range(0, len(x), block):
        seg = x[s:s + block]
        y = np.fft.irfft(np.fft.rfft(seg, nfft) * k, nfft)[: len(seg) + m - 1]
        out[s:s + len(y)] += y
    return out[: len(x)]


def _quake_ground(rng, fs):
    """Ground acceleration of the earthquake: (first sample index, samples)."""
    i0, i1 = int((QUAKE_AT - 5) * fs), int((QUAKE_AT + 180) * fs)
    t = np.arange(i0, i1) / fs - QUAKE_AT
    env = np.zeros(len(t))
    p = (t > 0) & (t < 120)
    env[p] = 0.25 * (1 - np.exp(-t[p] / 0.4)) * np.exp(-t[p] / 8)
    s = (t > 6.5) & (t < 180)
    ts = t[s] - 6.5
    env[s] += (1 - np.exp(-ts / 1.0)) * np.exp(-ts / 14)
    return i0, (env * _bandpass_noise(rng, i1 - i0, fs, 0.3, 8.0)).astype(np.float32)


def _bandpass_noise(rng, n, fs, lo, hi):
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / fs)
    spec[(f < lo) | (f > hi)] = 0
    out = np.fft.irfft(spec, n)
    return out / out.std()


def _modal_response(rng, forcing, temp_1hz, shape_col, extra=None):
    """Filter a 100 Hz forcing series through the deck modes, in 15-minute blocks so
    the natural frequencies follow the deck temperature. Blocks are cross-faded."""
    fs = 100
    n = len(forcing)
    block = 900 * fs
    fade = 20 * fs
    out = np.zeros(n, dtype=np.float32)
    for start in range(0, n, block):
        a = max(start - fade, 0)
        b = min(start + block + fade, n)
        seg = forcing[a:b]
        temp = temp_1hz[min((start + block // 2) // fs, SECONDS - 1)]
        scale = 1 + TEMP_COEF * (temp - 10)
        f = np.fft.rfftfreq(len(seg), 1 / fs)
        h = _resonators(f, [m[1] * scale for m in MODES], [m[2] for m in MODES],
                        [m[shape_col] for m in MODES])
        if extra is not None:
            h = h + extra(f, scale)
        h = h / np.sqrt(np.mean(np.abs(h) ** 2))  # unit white forcing -> unit RMS response
        y = np.fft.irfft(np.fft.rfft(seg) * h, len(seg))
        w = np.ones(len(seg))
        if a > 0:
            w[: 2 * fade] = np.sin(np.linspace(0, np.pi / 2, 2 * fade)) ** 2
        if b < n:
            w[-2 * fade:] = np.cos(np.linspace(0, np.pi / 2, 2 * fade)) ** 2
        out[a:b] += y * w  # neighbouring fades are sin² and cos², so weights sum to 1
    return out


def _viv(temp_1hz, shape):
    """Vortex-induced vibration, a lock-in of the 3rd vertical mode (1.05 Hz):
    (first sample index, samples)."""
    fs = 100
    i0, i1 = VIV[0] * fs, VIV[1] * fs
    t = np.arange(i1 - i0) / fs
    dur = t[-1]
    env = (1 - np.exp(-t / 240)) * (1 - np.exp(-(dur - t) / 90))
    env *= 1 + 0.18 * np.sin(2 * np.pi * t / 410)  # slow amplitude beating
    temp = np.interp(np.arange(i0, i1) / fs, np.arange(SECONDS), temp_1hz)
    f = MODES[2][1] * (1 + TEMP_COEF * (temp - 10))
    phase = 2 * np.pi * np.cumsum(f) / fs
    return i0, (0.30 * env * np.sin(phase) * shape).astype(np.float32)


def build(seed=7):
    """Return {channel key: float32 array} for the whole day."""
    rng = np.random.default_rng(seed)
    fs = 100
    n = SECONDS * fs

    temp = _temperature(rng)
    wind = _wind(rng)
    imp = _traffic(rng)

    # Girder strain at midspan: influence line of a vehicle crossing the span
    v = 22.0  # m/s
    cross = int(SPAN_M / v * 50)
    kernel = np.sin(np.pi * np.linspace(0, 1, cross)) ** 1.6
    load_strain = _fft_convolve(imp, kernel)  # tonne-weighted
    temp_50 = _interp(temp, 1, 50, SECONDS * 50)
    strain = (1.2 * load_strain - 2.0 * (temp_50 - 10) + 6
              + 0.9 * _lowpass_noise(rng, SECONDS * 50, 50, 2.0) + 0.35 * rng.standard_normal(SECONDS * 50))

    # Forcing for the deck: traffic on the span plus wind buffeting (∝ U²), plus the quake
    # (Full-length work arrays are float32 to keep start-up memory low.)
    load_50 = _fft_convolve(imp, np.ones(cross)).astype(np.float32)
    wind_100 = np.repeat(wind.astype(np.float32), 10)
    env = np.sqrt(0.010**2 + (0.0011 * np.repeat(load_50, 2)) ** 2 + (0.0004 * wind_100**2) ** 2)  # target RMS
    del load_50
    q0, quake = _quake_ground(rng, fs)
    qs = slice(q0, q0 + len(quake))
    forcing = env * rng.standard_normal(n, dtype=np.float32)
    forcing[qs] += 0.32 * quake

    acc_mid = _modal_response(rng, forcing, temp, 3)
    acc_qtr = _modal_response(rng, forcing + 0.35 * env * rng.standard_normal(n, dtype=np.float32), temp, 4)
    for acc, col, direct in ((acc_mid, 3, 0.06), (acc_qtr, 4, 0.05)):
        v0, viv = _viv(temp, MODES[2][col])
        acc[v0:v0 + len(viv)] += viv
        acc[qs] += direct * quake
        acc += 0.003 * rng.standard_normal(n, dtype=np.float32)

    # Stay cable: taut-string harmonics, very light damping, driven by the deck and
    # by wind; rain-wind vibration of the 2nd harmonic during the squall.
    def cable_h(f, scale):
        f1 = CABLE_F1 * (1 + 0.6 * TEMP_COEF * (scale - 1) / TEMP_COEF)
        return _resonators(f, [k * f1 for k in range(1, 9)], [0.004] * 8, [0.9 / k**0.5 for k in range(1, 9)])

    forcing *= 0.8
    forcing += 1.6 * env * rng.standard_normal(n, dtype=np.float32)
    del env
    acc_cable = _modal_response(rng, forcing, temp, 3, extra=cable_h)
    del forcing
    s0, s1 = SQUALL[0] * fs, SQUALL[1] * fs
    t = np.arange(s1 - s0) / fs
    rw = np.clip(wind_100[s0:s1] - 12, 0, None) / 8
    rw = np.convolve(rw, np.ones(1500) / 1500, mode="same")
    acc_cable[s0:s1] += 1.1 * rw * np.sin(2 * np.pi * 2 * CABLE_F1 * 0.995 * t)
    acc_cable += 0.006 * rng.standard_normal(n, dtype=np.float32)

    # Sensor fault on the quarter-span accelerometer: stuck output, then a spike burst
    f0, f1 = FAULT[0] * fs, FAULT[1] * fs
    acc_qtr[f0:f1] = 0.0213
    spikes = f1 + np.sort(rng.choice(20 * fs, 14, replace=False))
    acc_qtr[spikes] = rng.choice([-1, 1], 14) * rng.uniform(1.6, 3.2, 14)

    return {
        "acc_mid": acc_mid.astype(np.float32),
        "acc_qtr": acc_qtr.astype(np.float32),
        "acc_cable": acc_cable.astype(np.float32),
        "strain": strain.astype(np.float32),
        "wind": wind.astype(np.float32),
        "temp": temp.astype(np.float32),
    }


# ---------------------------------------------------------------- windows

def window_slice(ch, start_ms, end_ms):
    """Sample indices [i0, i1) of channel `ch` inside [start_ms, end_ms]."""
    i0 = int(np.clip((start_ms - T0_MS) // ch.step_ms, 0, ch.n))
    i1 = int(np.clip((end_ms - T0_MS) // ch.step_ms + 1, 0, ch.n))
    return i0, i1
