#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Synthesize preview/sfx.json into a stereo sfx_bus.wav using only the Python stdlib (3.1.0).

    python sfx_synth.py --project <proj> [--out final/audio/sfx_bus.wav] [--report final/audio/sfx_bus_report.json] [--force]

Why a separate script: build_sfx_plan.py owns WHAT plays and WHEN; make_audio.py owns MIXING with voice
and (optional) BGM. This script owns TIMBRE — 17 deterministic voices, no samples, no licenses.
Per-episode style (preview/style.json -> plan["sfx_style"]) shifts tick/chord pitch and gain scale, so
the same kind of event sounds different from one episode to the next.

Reports `sfx_bus_report.json`: schema bishengyun-sfx-bus-v1 + per-cue expected vs measured RMS for the
first 0.35s (must be >= expected - 2 dB and above -55 dB; kit engine -62 dB), ok must equal events.

3.7.0 engines (`--engine auto|kit|synth`, default auto):
  * kit   — plays sfx-kit CC0 samples from assets/sfxkit using the fields build_sfx_plan wrote on each
            event: sid, t_play (already shifted by sync.at), trim_s, rate, duck_db (under speech).
            Calibrated KIT_GAIN keeps the old effective loudness per kind.
  * synth — the 3.1.0 stdlib voices (fallback when assets/sfxkit is missing, or forced with --engine synth).
"""
from __future__ import annotations

import argparse
import array
import json
import math
import random
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import read, save, sha, require, timeline_hash  # noqa: E402

SR = 44100
SCHEMA = "bishengyun-sfx-bus-v1"
BASE_GAIN = {
    "tick": 0.150, "soft_tick": 0.085, "pop": 0.150, "whoosh": 0.110, "whoosh_big": 0.220,
    "impact": 0.260, "vs": 0.300, "riser": 0.130, "stomp": 0.340, "chime": 0.140,
    "marker": 0.075, "shutter": 0.120, "qpop": 0.220, "wobble": 0.080, "ding": 0.120,
    "slam": 0.300, "success": 0.160, "countup": 0.105, "number-land": 0.120,
}
PENTA = [0, 3, 5, 7, 10, 12, 15, 17]


# ----------------------------------------------------------------------------- dsp helpers
def _norm(buf, peak=1.0):
    m = max((abs(v) for v in buf), default=0.0)
    if m <= 1e-12:
        return buf
    k = peak / m
    return [v * k for v in buf]


def _mix(*parts):
    end = 0
    for b, off, _ in parts:
        end = max(end, int(off * SR) + len(b))
    out = [0.0] * end
    for b, off, g in parts:
        o = int(off * SR)
        for i, v in enumerate(b):
            out[o + i] += v * g
    return out


def pop(f0, f1, dur, tau, noise=0.2, harm=0.35, seed=7, attack=0.002):
    n = int(dur * SR)
    out = [0.0] * n
    ph = 0.0
    rnd = random.Random(seed)
    for i in range(n):
        t = i / SR
        f = f1 + (f0 - f1) * math.exp(-t / (tau * 0.9))
        ph += 2 * math.pi * f / SR
        env = math.exp(-t / tau) * (1.0 if t > attack else t / attack)
        s = math.sin(ph) + harm * math.sin(2 * ph) + 0.15 * harm * math.sin(3 * ph)
        if noise:
            s += noise * (rnd.random() * 2 - 1) * math.exp(-t / (tau * 0.30))
        out[i] = s * env
    return _norm(out)


def band_noise(dur, f_start, f_end, q=1.2, env="bell", seed=3, curve=1.0):
    n = int(dur * SR)
    out = [0.0] * n
    low = 0.0
    band = 0.0
    rnd = random.Random(seed)
    for i in range(n):
        p = i / max(1, n - 1)
        f = f_start * ((f_end / f_start) ** (p ** curve))
        f = min(f, SR * 0.45)
        F = 2.0 * math.sin(math.pi * f / SR)
        x = rnd.random() * 2 - 1
        high = x - low - (1.0 / q) * band
        band += F * high
        low += F * band
        if env == "bell":
            e = math.sin(math.pi * p) ** 1.6
        elif env == "rise":
            e = p ** 1.6
        elif env == "fall":
            e = (1 - p) ** 1.8
        else:
            e = 1.0
        out[i] = band * e
    return _norm(out)


def sine_gliss(dur, f0, f1, env="rise", vib_hz=5.5, vib_depth=0.004, seed=0):
    n = int(dur * SR)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SR
        p = t / dur
        f = f0 * ((f1 / f0) ** p) * (1.0 + vib_depth * math.sin(2 * math.pi * vib_hz * t))
        ph += 2 * math.pi * f / SR
        if env == "rise":
            e = p ** 1.4
        elif env == "fall":
            e = (1 - p) ** 1.5 * min(1.0, t / 0.004)
        else:
            e = 1.0
        out[i] = math.sin(ph) * e
    return _norm(out)


def thump(f0, f1, tau, dur, noise=0.5, harm=0.25, seed=5, lp_a=0.10):
    n = int(dur * SR)
    out = [0.0] * n
    ph = 0.0
    lp = 0.0
    rnd = random.Random(seed)
    for i in range(n):
        t = i / SR
        f = f1 + (f0 - f1) * math.exp(-t / (tau * 1.7))
        ph += 2 * math.pi * f / SR
        env = math.exp(-t / tau) * min(1.0, t / 0.0015)
        s = math.sin(ph) + harm * math.sin(2 * ph)
        if noise:
            w = rnd.random() * 2 - 1
            lp += lp_a * (w - lp)
            s += noise * lp * math.exp(-t / (tau * 0.22))
        out[i] = s * env
    return _norm(out)


def bell(freq, dur=1.0, tau=0.38, seed=0, partials=((1, 1.0), (2.01, 0.42), (3.02, 0.20), (4.15, 0.10))):
    n = int(dur * SR)
    out = [0.0] * n
    rnd = random.Random(seed + int(freq))
    det = 1.0 + (rnd.random() - 0.5) * 0.006
    for i in range(n):
        t = i / SR
        s = 0.0
        for ratio, amp in partials:
            s += amp * math.sin(2 * math.pi * freq * det * ratio * t) * math.exp(-t / (tau / max(0.5, ratio ** 0.6)))
        out[i] = s * min(1.0, t / 0.003)
    return _norm(out)


# ----------------------------------------------------------------------------- sfx voices
def sfx_tick(idx=0, soft=False, pitch=1.0):
    st = PENTA[idx % len(PENTA)]
    f0 = (900.0 if soft else 620.0) * (2 ** (st / 12.0)) * float(pitch)
    return pop(f0, f0 * (0.70 if soft else 0.62), 0.15 if soft else 0.17,
               (0.022 if soft else 0.034), noise=(0.10 if soft else 0.20),
               harm=(0.20 if soft else 0.42), seed=11 + idx)


def sfx_pop():
    return pop(560, 300, 0.18, 0.055, noise=0.22, harm=0.22, seed=21)


def sfx_whoosh():
    up = band_noise(0.40, 650, 2900, q=1.25, env="bell", seed=31)
    air = band_noise(0.40, 180, 520, q=0.8, env="bell", seed=32)
    return _norm(_mix((up, 0, 1.0), (air, 0, 0.45)))


def sfx_whoosh_big():
    up = band_noise(0.62, 260, 3600, q=1.0, env="bell", seed=41, curve=0.8)
    low = band_noise(0.62, 90, 300, q=0.8, env="bell", seed=42)
    sub = thump(150, 48, 0.22, 0.55, noise=0.35, harm=0.2, seed=43)
    return _norm(_mix((up, 0, 1.0), (low, 0, 0.55), (sub, 0.04, 0.5)))


def sfx_impact():
    th = thump(130, 46, 0.16, 0.55, noise=0.6, harm=0.3, seed=51)
    click = pop(2100, 520, 0.06, 0.012, noise=0.35, harm=0.1, seed=52)
    return _norm(_mix((th, 0, 1.0), (click, 0, 0.35)))


def sfx_vs():
    th = thump(122, 52, 0.19, 0.62, noise=0.5, harm=0.35, seed=61)
    metal = _mix((bell(466, 0.42, 0.16, seed=62, partials=((1, 1.0), (2.76, 0.5), (5.4, 0.25))), 0, 1.0),
                 (bell(622, 0.42, 0.14, seed=63, partials=((1, 1.0), (2.76, 0.45), (5.4, 0.2))), 0.012, 0.8))
    slash = band_noise(0.13, 3400, 800, q=0.9, env="fall", seed=64)
    return _norm(_mix((th, 0, 1.0), (metal, 0.01, 0.62), (slash, 0, 0.55)))


def sfx_riser():
    d = 0.64
    n = band_noise(d, 320, 5200, q=1.0, env="rise", seed=71)
    g = sine_gliss(d, 190, 780, env="rise", seed=72)
    return _norm(_mix((n, 0, 1.0), (g, 0, 0.32)))


def sfx_stomp():
    th = thump(82, 38, 0.24, 0.75, noise=0.45, harm=0.22, seed=81)
    slap = band_noise(0.15, 1500, 650, q=1.6, env="fall", seed=82)
    ring = bell(188, 0.55, 0.22, seed=83, partials=((1, 1.0), (2.0, 0.30), (3.0, 0.12)))
    return _norm(_mix((th, 0, 1.0), (slap, 0.002, 0.5), (ring, 0.01, 0.35)))


def sfx_chime(pitch=1.0):
    notes = [(784.0 * pitch, 0.0), (1046.5 * pitch, 0.09), (1318.5 * pitch, 0.18)]
    parts = [(bell(f, 0.95, 0.34, seed=90 + i), off, 0.85 - i * 0.12) for i, (f, off) in enumerate(notes)]
    return _norm(_mix(*parts))


def sfx_ding(pitch=1.0):
    return _norm(_mix((bell(1244.5 * pitch, 0.7, 0.24, seed=101), 0, 1.0), (bell(1864.7 * pitch, 0.6, 0.18, seed=102), 0.004, 0.35)))


def sfx_success(pitch=1.0):
    notes = [(523.25 * pitch, 0.0), (659.25 * pitch, 0.085), (783.99 * pitch, 0.17), (1046.5 * pitch, 0.255)]
    parts = [(bell(f, 1.05, 0.36, seed=110 + i), off, 0.9 - i * 0.08) for i, (f, off) in enumerate(notes)]
    air = band_noise(0.6, 3800, 8500, q=0.8, env="bell", seed=119)
    return _norm(_mix(*parts, (air, 0.05, 0.10)))


def sfx_qpop(pitch=1.0):
    p = pop(720, 430, 0.15, 0.042, noise=0.22, harm=0.3, seed=121)
    n1 = bell(830.6 * pitch, 0.20, 0.07, seed=122, partials=((1, 1.0), (2.0, 0.3)))
    n2 = bell(1244.5 * pitch, 0.34, 0.13, seed=123, partials=((1, 1.0), (2.0, 0.25)))
    return _norm(_mix((p, 0, 0.9), (n1, 0.035, 0.55), (n2, 0.13, 0.8)))


def sfx_wobble():
    d = 0.42
    n = int(d * SR)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SR
        f = 415.0 * (1.0 + 0.05 * math.sin(2 * math.pi * 7.5 * t))
        ph += 2 * math.pi * f / SR
        env = math.sin(math.pi * t / d) ** 1.4 * math.exp(-t / 0.30)
        out[i] = math.sin(ph) * env
    return _norm(out)


def sfx_marker():
    strokes = []
    for k, off in enumerate((0.0, 0.05, 0.105)):
        s = band_noise(0.05, 2200 - k * 180, 1300, q=2.2, env="bell", seed=130 + k)
        strokes.append((s, off, 0.8 - k * 0.12))
    rustle = band_noise(0.17, 380, 900, q=1.0, env="bell", seed=139)
    return _norm(_mix(*strokes, (rustle, 0.0, 0.25)))


def sfx_shutter():
    c1 = band_noise(0.035, 3200, 2200, q=2.0, env="bell", seed=141)
    c2 = band_noise(0.04, 2500, 1500, q=2.0, env="bell", seed=142)
    whirr = band_noise(0.14, 240, 430, q=3.0, env="rise", seed=143)
    clk = pop(1500, 700, 0.03, 0.008, noise=0.3, harm=0.1, seed=144)
    return _norm(_mix((c1, 0, 0.9), (clk, 0, 0.5), (c2, 0.055, 1.0), (whirr, 0.01, 0.30)))


def sfx_slam():
    wh = band_noise(0.27, 3200, 300, q=1.0, env="fall", seed=151, curve=0.85)
    th = thump(136, 44, 0.20, 0.66, noise=0.6, harm=0.32, seed=152)
    click = pop(2400, 600, 0.05, 0.010, noise=0.4, harm=0.1, seed=153)
    return _norm(_mix((wh, 0, 0.72), (th, 0.02, 1.0), (click, 0.02, 0.4)))


def sfx_countup(dur=0.9, pitch=1.0):
    """3.7.0 synth fallback for kind=countup: soft ticks that speed up and settle (no sample needed)."""
    parts = []
    n = 14
    for k in range(n):
        u = k / max(1, n - 1)
        tk = dur * (u ** 0.72)
        parts.append((pop(1500 * pitch, 950 * pitch, 0.035, 0.009, noise=0.15, harm=0.1, seed=200 + k),
                      tk, 0.55 + 0.35 * u))
    land = pop(1300 * pitch, 800 * pitch, 0.06, 0.014, noise=0.2, harm=0.15, seed=219)
    parts.append((land, dur, 0.9))
    return _norm(_mix(*parts))


def synth_event(kind, idx=0, tick_pitch=1.0, chord_pitch=1.0, dur=None):
    if kind == "tick":
        return sfx_tick(idx, soft=False, pitch=tick_pitch)
    if kind == "soft_tick":
        return sfx_tick(idx, soft=True, pitch=tick_pitch)
    if kind == "chime":
        return sfx_chime(chord_pitch)
    if kind == "ding" or kind == "number-land":
        return sfx_ding(chord_pitch)
    if kind == "success":
        return sfx_success(chord_pitch)
    if kind == "countup":
        return sfx_countup(float(dur or 0.9), chord_pitch)
    if kind == "qpop":
        return sfx_qpop(chord_pitch)
    fn = {
        "pop": sfx_pop, "whoosh": sfx_whoosh, "whoosh_big": sfx_whoosh_big, "impact": sfx_impact,
        "vs": sfx_vs, "riser": sfx_riser, "stomp": sfx_stomp, "wobble": sfx_wobble,
        "marker": sfx_marker, "shutter": sfx_shutter, "slam": sfx_slam,
    }.get(kind)
    return fn() if fn else None


def build_bus(events, duration, tick_pitch=1.0, chord_pitch=1.0, gscale=1.0):
    n = int(round(float(duration) * SR))
    L = array.array("f", [0.0]) * n
    R = array.array("f", [0.0]) * n
    cache = {}
    placed = []
    for e in events:
        kind = e["kind"]
        idx = int(e.get("idx", 0) or 0)
        key = (kind, idx if kind in ("tick", "soft_tick") else -1, round(float(e.get("dur") or 0), 2) if kind == "countup" else 0)
        if key not in cache:
            cache[key] = synth_event(kind, idx, tick_pitch=tick_pitch, chord_pitch=chord_pitch, dur=e.get("dur"))
        buf = cache[key]
        if buf is None:
            continue
        g = BASE_GAIN.get(kind, 0.1) * float(e.get("gain", 1.0)) * gscale
        pan = float(e.get("pan", 0.0))
        gl = math.sqrt((1.0 - pan) / 2.0) * math.sqrt(2.0)
        gr = math.sqrt((1.0 + pan) / 2.0) * math.sqrt(2.0)
        o = int(round(float(e["t"]) * SR))
        if o < 0 or o >= n:
            continue
        end = min(n, o + len(buf))
        for i in range(o, end):
            v = buf[i - o]
            L[i] += v * g * gl
            R[i] += v * g * gr
        m = min(len(buf), int(0.35 * SR))
        se = sum((buf[i] * g) ** 2 for i in range(m))
        placed.append({"t": round(float(e["t"]), 3), "kind": kind, "label": e.get("label", ""),
                       "exp_db": round(10 * math.log10(se / max(1, int(0.35 * SR)) + 1e-12), 1)})
    peak = max(max((abs(v) for v in L), default=0.0), max((abs(v) for v in R), default=0.0))
    k = 1.0
    if peak > 0.86:
        k = 0.86 / peak
        for i in range(n):
            L[i] *= k
            R[i] *= k
    return L, R, n, {"raw_peak": round(peak, 4), "bus_scale": round(k, 4)}, placed


def write_wav(path, L, R, n, sr=SR):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        chunk = 1 << 16
        for s in range(0, n, chunk):
            e = min(n, s + chunk)
            buf = array.array("h", [0]) * ((e - s) * 2)
            j = 0
            for i in range(s, e):
                vl = L[i]
                vr = R[i]
                vl = 1.0 if vl > 1.0 else (-1.0 if vl < -1.0 else vl)
                vr = 1.0 if vr > 1.0 else (-1.0 if vr < -1.0 else vr)
                buf[j] = int(vl * 32767)
                buf[j + 1] = int(vr * 32767)
                j += 2
            w.writeframes(buf.tobytes())


def verify_bus(L, R, placed, floor_db=-55.0):
    """Local RMS over the first 0.35 s vs the level expected from the generated buffer (>= exp - 2 dB)."""
    n = len(L)

    def rms_db(a, b):
        a = max(0, min(n, int(a * SR)))
        b = max(0, min(n, int(b * SR)))
        if b <= a:
            return -120.0
        s = 0.0
        for i in range(a, b):
            v = 0.5 * (L[i] + R[i])
            s += v * v
        return 10 * math.log10(s / (b - a) + 1e-12)

    rows = []
    for p in placed:
        t = float(p.get("start", p["t"]))
        loc = rms_db(t, t + 0.35)
        row = {"t": round(float(p["t"]), 3), "kind": p["kind"], "label": p["label"],
               "local_db": round(loc, 1), "expected_db": p["exp_db"], "diff_db": round(loc - p["exp_db"], 1)}
        for k in ("sid", "start", "rate", "duck_db"):
            if k in p:
                row[k] = p[k]
        rows.append(row)
    diffs = sorted(r["diff_db"] for r in rows)
    ok = sum(1 for r in rows if r["diff_db"] >= -2.0 and r["local_db"] > floor_db)
    return {"events": len(rows), "ok": ok,
            "min_diff_db": diffs[0] if diffs else None,
            "median_diff_db": diffs[len(diffs) // 2] if diffs else None,
            "rows": rows}


# ----------------------------------------------------------------------------- 3.7.0: sfx-kit sample engine
_KIT_CACHE = {}


def _read_kit_wav(path):
    """Read a 16/24/32-bit PCM wav -> (left, right, sr) float lists, cached."""
    key = str(path)
    if key in _KIT_CACHE:
        return _KIT_CACHE[key]
    with wave.open(key, "rb") as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        a = array.array("h")
        a.frombytes(raw)
        vals = [x / 32768.0 for x in a]
    elif sw == 3:
        vals = []
        for i in range(0, len(raw) - 2, 3):
            x = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if x & 0x800000:
                x -= 0x1000000
            vals.append(x / 8388608.0)
    elif sw == 4:
        a = array.array("i")
        a.frombytes(raw)
        vals = [x / 2147483648.0 for x in a]
    else:
        raise ValueError("unsupported wav sample width %d: %s" % (sw, path))
    if ch == 2:
        left = vals[0::2]
        right = vals[1::2]
    else:
        left, right = vals, list(vals)
    _KIT_CACHE[key] = (left, right, sr)
    return _KIT_CACHE[key]


def _kit_resample(buf, sr, rate, skip_s):
    """Linear resample buf (file sr) to SR with speed factor rate; skip skip_s seconds of timeline."""
    step = (float(sr) / SR) * float(rate or 1.0)
    start = float(skip_s or 0.0) * SR * step
    total = len(buf)
    if start >= total - 1:
        return []
    n = int((total - 1 - start) / step) + 1
    out = [0.0] * n
    for i in range(n):
        pos = start + i * step
        j = int(pos)
        f = pos - j
        a = buf[j]
        b = buf[j + 1] if j + 1 < total else a
        out[i] = a + (b - a) * f
    return out


def build_bus_kit(events, duration, gscale=1.0):
    """Play sfx-kit samples for events carrying sid/t_play; same contract as build_bus()."""
    import sfxkit
    n = int(round(float(duration) * SR))
    L = array.array("f", [0.0]) * n
    R = array.array("f", [0.0]) * n
    placed = []
    for e in events:
        sid = e.get("sid")
        if not sid:
            continue
        path = sfxkit.wav_path(sid)
        if not path.is_file():
            continue
        left, right, sr = _read_kit_wav(path)
        rate = float(e.get("rate") or 1.0)
        skip = float(e.get("trim_s") or 0.0)
        bl = _kit_resample(left, sr, rate, skip)
        br = _kit_resample(right, sr, rate, skip)
        if not bl:
            continue
        kg = e.get("kit_gain")
        if kg is None:
            kg = sfxkit.gain_for(e["kind"], sid, str((e.get("tier") or "medium")))
        g = float(kg) * float(e.get("gain", 1.0)) * gscale
        duck = float(e.get("duck_db") or 0.0)
        if duck:
            g *= 10.0 ** (duck / 20.0)
        pan = float(e.get("pan", 0.0))
        gl = math.sqrt((1.0 - pan) / 2.0) * math.sqrt(2.0)
        gr = math.sqrt((1.0 + pan) / 2.0) * math.sqrt(2.0)
        start = float(e.get("t_play", e["t"]))
        o = int(round(start * SR))
        if o < 0 or o >= n:
            continue
        end = min(n, o + len(bl))
        for i in range(o, end):
            v = i - o
            L[i] += bl[v] * g * gl
            R[i] += br[v] * g * gr
        m = min(len(bl), int(0.35 * SR))
        se = 0.0
        for i in range(m):
            mono = 0.5 * (bl[i] + br[i]) * g
            se += mono * mono
        placed.append({"t": round(float(e["t"]), 3), "start": round(start, 3), "kind": e["kind"],
                       "sid": sid, "label": e.get("label", ""), "rate": round(rate, 3),
                       "duck_db": round(duck, 1), "exp_db": round(10 * math.log10(se / max(1, int(0.35 * SR)) + 1e-12), 1)})
    peak = max(max((abs(v) for v in L), default=0.0), max((abs(v) for v in R), default=0.0))
    k = 1.0
    if peak > 0.86:
        k = 0.86 / peak
        for i in range(n):
            L[i] *= k
            R[i] *= k
    return L, R, n, {"raw_peak": round(peak, 4), "bus_scale": round(k, 4)}, placed


def _pick_engine(plan, force="auto"):
    if force == "synth":
        return "synth"
    try:
        import sfxkit
        ok = sfxkit.available()
    except Exception:
        ok = False
    if force == "kit":
        return "kit" if ok else "synth"
    evs = plan.get("events") or []
    if ok and evs and sum(1 for e in evs if e.get("sid")) >= max(1, len(evs) // 2):
        return "kit"
    return "synth"




def synthesize(proj: Path, out: Path, report: Path, engine="auto") -> dict:
    plan = read(proj / "preview/sfx.json")
    require(plan.get("events") is not None, "preview/sfx.json 缺少 events，请先跑 build_sfx_plan.py")
    if plan.get("events"):
        require(plan.get("timeline") == timeline_hash(proj), "音效计划已过期（时间表变了），请重跑 build_sfx_plan.py")
    duration = float(plan.get("duration") or read(proj / "MOTION_PLAN.json")["timeline_duration"])
    st = plan.get("sfx_style") or {}
    eng = _pick_engine(plan, engine)
    if eng == "kit":
        L, R, n, info, placed = build_bus_kit(plan["events"], duration, gscale=float(st.get("gain_scale", 1.0)))
        v = verify_bus(L, R, placed, floor_db=-75.0)
    else:
        L, R, n, info, placed = build_bus(plan["events"], duration,
                                          tick_pitch=float(st.get("tick_pitch", 1.0)),
                                          chord_pitch=float(st.get("chord_pitch", 1.0)),
                                          gscale=float(st.get("gain_scale", 1.0)))
        v = verify_bus(L, R, placed)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp.wav")
    write_wav(tmp, L, R, n)
    tmp.replace(out)
    rep = {"schema": SCHEMA, "engine": eng, "style_id": plan.get("style_id", ""), "sfx_style": st,
           "out": str(out.name), "sha256": sha(out), "duration_s": round(n / SR, 3),
           "bytes": out.stat().st_size, "events": v["events"], "ok": v["ok"],
           "min_diff_db": v["min_diff_db"], "median_diff_db": v["median_diff_db"],
           "bus": info, "rows": v["rows"]}
    save(report, rep)
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True)
    ap.add_argument("--plan", default="preview/sfx.json")
    ap.add_argument("--out", default="final/audio/sfx_bus.wav")
    ap.add_argument("--report", default="final/audio/sfx_bus_report.json")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--engine", choices=["auto", "kit", "synth"], default="auto",
                    help="auto=有 assets/sfxkit 且计划带 sid 就用采样库，否则回落合成音色")
    a = ap.parse_args()
    p = Path(a.project).resolve()
    out = (p / a.out).resolve()
    report = (p / a.report).resolve()
    require(out.is_relative_to(p) and report.is_relative_to(p), "输出路径必须在工程内")
    require(a.force or not out.exists(), "sfx_bus.wav 已存在，请另存或加 --force")
    require(a.force or not report.exists(), "sfx_bus_report.json 已存在，请另存或加 --force")
    rep = synthesize(p, out, report, engine=a.engine)
    print(f"sfx bus: {out.name} {rep['bytes']} bytes engine={rep['engine']} events={rep['events']} ok={rep['ok']} "
          f"min_diff={rep['min_diff_db']} dB peak={rep['bus']['raw_peak']} style={rep['style_id']}")
    if rep["ok"] != rep["events"]:
        print("SFX_SYNTH_FAIL", file=sys.stderr)
        return 1
    print("SFX_SYNTH_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
