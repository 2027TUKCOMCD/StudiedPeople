#!/usr/bin/env python3
"""변침 구간에서 탐지기가 쉬는 동안의 위치 검사를 실측 항해로 잰다(docs/real-data.md §16).

§15에서 변침 구간에 누적을 멈추면 오경보가 줄고 느린 위조를 더 잡았다. 대가는 그 구간의 사각지대였다. 변침에 맞춰
시작한 1 m/s 위조의 탐지율이 99.6%에서 65.6%로 내렸다. 쉬는 동안에도 GNSS 위치는 들어온다. 그래서 그동안의 GNSS
이동을 추측항법과 견주는 검사를 더한다. 탐지기의 재획득 검사가 GNSS가 끊긴 뒤에 하는 일과 같다. 묻는 것은 셋이다.

1. 위조가 없을 때 이 검사는 얼마나 자주 경보하는가.
2. 이 검사를 더하면 변침에 맞춘 위조를 얼마나 잡는가.
3. 오경보율을 지금의 탐지기와 맞추면, §15에서 얻은 느린 위조의 이득이 남는가.

값은 결과를 보기 전에 정했다.

- 창, 탐지기, 임계값, 위조, 변침 표시, 변침에 맞춘 위조는 §15와 같다(540 s 창, CUSUM, 해역 종류로 고른 값, 일정
  속도 0.3, 0.5, 0.8, 1.0 m/s, 300 m에서 멈춤, 표시의 기준 20도와 1 m/s, 돌아보는 길이 300 s와 120 s).
- 규칙은 hold(표시가 켜진 스텝에 누적을 더하지 않음)만 쓴다. reset은 §15에서 변침에 맞춘 위조에 더 약했다.
- 위치 검사: 워밍업 뒤에 표시가 켜지는 스텝(이미 켜져 있으면 워밍업이 끝나는 스텝)에 GNSS 위치와 탐지기의 기준
  조류를 적어 둔다. 그 뒤 표시가 켜진 스텝마다 속력계, 자이로와 적어 둔 기준 조류로 위치를 굴린다. GNSS가 그 위치에서
  (기본 거리 + 허용 속도 × 지난 시간)보다 멀면 경보한다. 표시가 꺼지면 검사를 끝내고, 다시 켜지면 새로 시작한다.
- 허용값은 탐지기의 재획득 검사 값(detectors.BASE의 reacq_tol 30 m, reacq_drift 0.25 m/s)을 그대로 쓴다. 이 값은
  시뮬레이션에서 정한 값이고 이 항해들을 보고 고르지 않았다. 허용 속도 0.15와 0.35 m/s는 민감도로 함께 본다.
- 견주는 것: earth(지금의 탐지기), hold300, hold300p(위치 검사를 더함), hold120, hold120p, 그리고 민감도인
  hold300p15와 hold300p35다. 먼저 볼 것은 hold300p다.
- 경보는 누적이 임계값을 넘거나 위치 검사가 넘는 첫 스텝이다. 탐지의 정의는 §14, §15와 같다.
- 임계값은 둘로 본다. 지금의 값(넓은 바다 16.51, 그 밖 70.98)과 다른 항해로 고른 값이다. 다른 항해로 고른 값은
  항해를 하나씩 빼고, 같은 해역의 나머지 항해에서 오경보율이 지금의 탐지기와 같아지는 누적 임계값이다. 위치 검사의
  허용값은 그대로 둔다. 나머지 항해에서 위치 검사만으로 그 오경보율을 넘으면 누적 검사를 끈다(임계값 inf).
- 구간은 항해 안의 6시간 블록 재표집 1,000번이고, 임계값을 고정한 채 잰다.

첫 실행 뒤에 더한 것은 둘이다. 첫째는 위치 검사의 오경보를 창이 시작할 때 이미 표시가 켜져 있던 창과 뒤에 켜진
창으로 나눠 센 것이다. 창마다 탐지기를 다시 시작하는 탓인지 보려는 것이다. 둘째는 아래다. 항만 접근과 좁은 수로에서는 위치 검사만으로 오경보율이 목표를 넘어, 위의 규칙이 누적
검사를 껐다. 그러면 같은 오경보율에서 견줄 수 없다. 그래서 허용 속도도 다른 항해로 고르는 것(hold300q, hold120q)을
더했다. 항해를 하나씩 빼고, 같은 해역의 나머지 항해에서 위치 검사의 경보가 목표 오경보 수의 절반이 되는 허용 속도를
고른다. 기본 거리는 30 m 그대로다. 누적 임계값은 그 허용 속도에서 전체 오경보율이 목표와 같아지는 값이다. 절반으로
나누는 것은 돌리기 전에 정했다. 이 둘은 다른 항해로 고른 임계값의 표에만 나온다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/gate_check.py -o ../results/gate-check
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors, numfmt  # noqa: E402

import frame_split as fs  # noqa: E402
import manoeuvre_gate as mg  # noqa: E402
import post_alarm as pa  # noqa: E402
import real_validate as rv  # noqa: E402

SCHEMA = "spoofguard.gate-check/1"
LENGTH = mg.LENGTH
RATES = mg.RATES
ZONES = mg.ZONES
WARMUP = mg.WARMUP
FLAGS = ("300", "120")                       # 변침 표시(20도, 1 m/s)의 돌아보는 길이
TOL = float(detectors.BASE["reacq_tol"])     # m, 위치 검사의 기본 허용 거리
DRIFTS = {"p": float(detectors.BASE["reacq_drift"]), "p15": 0.15, "p35": 0.35}   # m/s, 허용 속도
# 이름 → (변침 표시, 위치 검사 이름). 표시가 없으면 지금의 탐지기다.
VARIANTS = {"earth": (None, None), "hold300": ("300", None), "hold300p": ("300", "p"), "hold120": ("120", None),
            "hold120p": ("120", "p"), "hold300p15": ("300", "p15"), "hold300p35": ("300", "p35")}
PRIMARY = "hold300p"
SPLIT = {"hold300q": ("300", "q300"), "hold120q": ("120", "q120")}   # 허용 속도도 다른 항해로 고른다(첫 실행 뒤에 더함)
SPLIT_PART = 0.5                             # 위치 검사에 주는 오경보 수의 몫
SPECS = {**VARIANTS, **SPLIT}
TIMED_KEYS = {"300": ("earth", "hold", "holdp", "holdp15", "holdp35"), "120": ("earth", "hold", "holdp")}


# --- 탐지기와 위치 검사의 기록 ---------------------------------------------------------------------------

def trace_checked(gps, vel, flag, chunk=fs.CHUNK):
    """hold 규칙의 누적과 위치 검사의 거리를 스텝마다 모은다. flag: (R, L) bool.

    반환: (g, dist, span). dist는 GNSS와 굴린 위치 사이의 거리(m)이고 span은 검사가 시작한 뒤 지난 시간(s)이다.
    표시가 꺼진 스텝과 워밍업 안에서는 둘 다 0이다.
    """
    r, length = gps.shape[0], gps.shape[1]
    g_out = np.zeros((r, length), dtype=np.float32)
    d_out = np.zeros((r, length), dtype=np.float32)
    t_out = np.zeros((r, length), dtype=np.float32)
    for s in range(0, r, chunk):
        g, v, f = gps[s:s + chunk], vel[s:s + chunk], flag[s:s + chunk]
        n = g.shape[0]
        det = detectors.Detector(n, "cusum", True, cusum_h=np.inf, dt=1.0)
        on = np.zeros(n, dtype=bool)
        p0, cref, dr = np.zeros((n, 2)), np.zeros((n, 2)), np.zeros((n, 2))
        span = np.zeros(n)
        for i in range(length):
            prev = det.g.copy()
            det.update(float(i), g[:, i], v[:, i])
            if i >= WARMUP:
                fl = f[:, i]
                det.g[fl] = prev[fl]
                cont, rise = fl & on, fl & ~on
                dr[cont] += (v[cont, i] + cref[cont]) * det.dt
                span[cont] += det.dt
                p0[rise], cref[rise] = g[rise, i], det.c_slow[rise]
                dr[rise], span[rise] = 0.0, 0.0
                on = fl
                gap = g[:, i] - p0 - dr
                d_out[s:s + chunk, i] = np.where(on, np.hypot(gap[:, 0], gap[:, 1]), 0.0)
                t_out[s:s + chunk, i] = np.where(on, span, 0.0)
            g_out[s:s + chunk, i] = det.g
    return g_out, d_out, t_out


def over_allowance(dist, span, drift, tol=TOL):
    """위치 검사가 넘는 스텝. 거리가 (tol + drift × 지난 시간)보다 크면 참이다. drift: 스칼라 또는 창마다 (N,)."""
    drift = np.asarray(drift, dtype=float)
    return dist > tol + (drift[:, None] if drift.ndim else drift) * span


def check_stat(dist, span, tol=TOL):
    """창마다, 위치 검사가 넘지 않는 가장 작은 허용 속도(m/s). 검사가 돌지 않은 창은 -inf다. dist, span: (N, L)."""
    return np.where(span > 0, (dist - tol) / np.maximum(span, 1.0), -np.inf).max(axis=1)


def first_alarm(g, h, pos=None):
    """실행마다 첫 경보 스텝과 그 경보가 위치 검사에서만 났는지. 경보가 없으면 스텝은 -1이다.

    누적 g가 임계값 h를 넘거나 pos(위치 검사가 넘는 스텝)가 참이면 경보다. h: 스칼라 또는 (R,).
    """
    over = g > np.broadcast_to(np.asarray(h, dtype=float), (g.shape[0],))[:, None]
    both = over if pos is None else over | pos
    idx = both.argmax(axis=1)
    has = both.any(axis=1)
    rows = np.arange(g.shape[0])
    by_check = np.zeros(g.shape[0], dtype=bool) if pos is None else has & pos[rows, idx] & ~over[rows, idx]
    return np.where(has, idx, -1), by_check


def loo_thresholds(stat, pos, zone, voy, rate):
    """창마다, 같은 해역의 다른 항해들에서 오경보율 rate[해역]이 나오는 누적 임계값.

    stat: 위조 없는 누적의 최댓값 (N,). pos: 위조 없이 위치 검사가 넘은 창 (N,). 위치 검사의 경보는 임계값과 상관없이
    오경보로 센다. 다른 항해에서 위치 검사만으로 목표를 넘으면 inf다(누적 검사를 끈다). 다른 항해가 없어도 inf다.
    """
    h = np.full(stat.size, np.inf)
    for z in ZONES:
        mz = zone == z
        for v in np.unique(voy[mz]):
            other = mz & (voy != v)
            if not other.any():
                continue
            k = int(round(rate[z] * other.sum())) - int(pos[other].sum())
            if k >= 0:
                h[mz & (voy == v)] = fs.matched_threshold(stat[other & ~pos], k)
    return h


def loo_split(stat, check, zone, voy, rate, part=SPLIT_PART):
    """창마다, 같은 해역의 다른 항해들로 고른 허용 속도와 누적 임계값. 반환: (허용 속도 (N,), 누적 임계값 (N,)).

    stat: 위조 없는 누적의 최댓값. check: check_stat의 값. 허용 속도는 다른 항해에서 위치 검사의 경보가 목표 오경보 수의
    part가 되는 값이고 0보다 작지 않다. 누적 임계값은 그 허용 속도에서 전체 오경보 수가 목표와 같아지는 값이다.
    다른 항해가 없으면 둘 다 inf다.
    """
    d, h = np.full(stat.size, np.inf), np.full(stat.size, np.inf)
    for z in ZONES:
        mz = zone == z
        for v in np.unique(voy[mz]):
            other, mine = mz & (voy != v), mz & (voy == v)
            if not other.any():
                continue
            k = int(round(rate[z] * other.sum()))
            dv = max(fs.matched_threshold(check[other], int(part * k)), 0.0)
            pos = check > dv
            left = k - int(pos[other].sum())
            d[mine] = dv
            if left >= 0:
                h[mine] = fs.matched_threshold(stat[other & ~pos], left)
    return d, h


# --- 요약 ----------------------------------------------------------------------------------------------------

def base_traces(gps, vel, flags, start, ang, rates=RATES, chunk=fs.CHUNK, cap=fs.CAP):
    """위조 없는 실행과 아무 때나 시작하는 위조의 기록. 반환: earth 누적 (1 + M, N, L), 표시 → (g, dist, span)."""
    earth = []
    held = {f: ([], [], []) for f in FLAGS}
    for m in range(len(rates) + 1):
        x = gps if m == 0 else fs.spoofed(gps, start[:, m - 1], ang[:, m - 1], rates[m - 1], cap)
        earth.append(fs.trace_g(x, vel, chunk))
        for f in FLAGS:
            for part, arr in zip(held[f], trace_checked(x, vel, flags[f], chunk)):
                part.append(arr)
    return np.stack(earth), {f: tuple(np.stack(p) for p in parts) for f, parts in held.items()}


def pick(v, earth, held, drifts=DRIFTS):
    """견주는 것 하나의 누적 (…, N, L)과 위치 검사가 넘는 스텝(없으면 None). drifts: 검사 이름 → 허용 속도."""
    f, a = SPECS[v]
    if f is None:
        return earth, None
    g, dist, span = held[f]
    return g, None if a is None else over_allowance(dist, span, drifts[a])


def check_alone(flags, held, zone, boot):
    """위조 없는 실행에서 위치 검사만 본 값. 표시 → 해역 → {gated, alarm, ofGated, rate}.

    alarm은 위치 검사가 넘은 창의 비율이고 ofGated는 표시가 켜진 스텝이 있는 창 가운데의 비율이다. rate는 검사가
    끝날 때의 거리를 지난 시간으로 나눈 값(m/s)의 분포다(60 s 넘게 이어진 검사만). ofEarly와 ofLate는 기본 허용
    속도에서, 워밍업이 끝날 때 이미 표시가 켜져 있던 창과 뒤에 켜진 창으로 나눈 비율이다(첫 실행 뒤에 더함).
    """
    masks = pa.by_zone(zone)
    out = {}
    for f in FLAGS:
        _, dist, span = held[f]
        gated = flags[f][:, WARMUP:].any(axis=1)
        early = flags[f][:, WARMUP]
        first = over_allowance(dist[0], span[0], DRIFTS["p"]).any(axis=1)
        last = span[0].argmax(axis=1)                        # 창마다 가장 길게 이어진 검사의 마지막 스텝
        rows = np.arange(last.size)
        dur = span[0][rows, last]
        speed = np.where(dur > 60.0, dist[0][rows, last] / np.maximum(dur, 1.0), np.nan)
        out[f] = {}
        for z, mz in masks.items():
            if not mz.any():
                continue
            row = {"gated": fs.share(gated, mz), "alarm": {}, "ofGated": {}, "rate": fs.dist(speed[mz]),
                   "ofEarly": fs.share(first, mz & gated & early), "ofLate": fs.share(first, mz & gated & ~early)}
            for a, drift in DRIFTS.items():
                hit = over_allowance(dist[0], span[0], drift).any(axis=1)
                row["alarm"][a] = fs.share(hit, mz, boot)
                row["ofGated"][a] = fs.share(hit, mz & gated)
            out[f][z] = row
    return out


def summarise(earth, held, zone, voy, start, hs, boot, rates, drifts=DRIFTS):
    """임계값 묶음 하나의 요약. hs: 이름 → 창마다의 누적 임계값 (N,). 반환: 해역 → 이름 → {fa, detect, ...}."""
    masks = pa.by_zone(zone)
    fa, by0, det, by, delay = {}, {}, {}, {}, {}
    for v in hs:
        g, pos = pick(v, earth, held, drifts)
        idx, chk = first_alarm(g[0], hs[v], None if pos is None else pos[0])
        fa[v], by0[v] = idx >= 0, chk
        det[v], by[v], delay[v] = [], [], []
        for m in range(len(rates)):
            idx, chk = first_alarm(g[m + 1], hs[v], None if pos is None else pos[m + 1])
            hit = (idx >= 0) & (idx >= start[:, m])
            det[v].append(hit)
            by[v].append(hit & chk)
            delay[v].append(np.where(hit, idx - start[:, m], np.nan))
    out = {}
    for zname, mz in masks.items():
        if not mz.any():
            continue
        out[zname] = {}
        for v in hs:
            base = None if v == "earth" else fa["earth"]
            item = {"fa": fs.share(fa[v], mz, boot, base), "faCheck": fs.share(by0[v], mz),
                    "voyageRange": fs.voyage_range(fa[v], voy, mz), "cusumOff": fs.share(~np.isfinite(hs[v]), mz),
                    "detect": [], "byCheck": [], "delay": []}
            for m in range(len(rates)):
                item["detect"].append(fs.share(det[v][m], mz, boot, None if v == "earth" else det["earth"][m]))
                item["byCheck"].append(fs.share(by[v][m], mz & det[v][m]))
                d = delay[v][m][mz]
                item["delay"].append(None if not np.isfinite(d).any() else float(np.nanmedian(d)))
            out[zname][v] = item
    return out


def timed_attack(gps, vel, flags, ang, earth0, held0, zone, sets, boot, rates=RATES, chunk=fs.CHUNK, cap=fs.CAP,
                 drifts=DRIFTS):
    """표시가 켜진 스텝에 시작하는 위조. sets: 묶음 이름 → (견주는 이름 → 창마다의 임계값).

    반환: 묶음 → 해역 → 표시 → {windows, variants: {earth, hold, holdp, ...}}. offset은 경보 때의 위조 거리(m)다.
    """
    masks = pa.by_zone(zone)
    out = {name: {z: {} for z, m in masks.items() if m.any()} for name in sets}
    for f in FLAGS:
        onset, elig = mg.timed_onset(flags[f])
        idx = np.flatnonzero(elig)
        if not idx.size:
            continue
        ge = [earth0[idx]]
        parts = ([held0[f][0][0][idx]], [held0[f][1][0][idx]], [held0[f][2][0][idx]])
        for m, rate in enumerate(rates):
            x = fs.spoofed(gps[idx], onset[idx], ang[idx, m], rate, cap)
            ge.append(fs.trace_g(x, vel[idx], chunk))
            for part, arr in zip(parts, trace_checked(x, vel[idx], flags[f][idx], chunk)):
                part.append(arr)
        ge = np.stack(ge)
        gh, dist, span = (np.stack(p) for p in parts)
        for name, hs in sets.items():
            for z, mz in masks.items():
                if not mz.any():
                    continue
                sub = mz[idx]
                row = {"windows": int(sub.sum()), "variants": {}}
                hit0 = None
                for key in TIMED_KEYS[f] + ("holdq",):
                    v = "earth" if key == "earth" else "hold" + f + key[4:]
                    if v not in hs:
                        continue
                    a = SPECS[v][1]
                    g = ge if key == "earth" else gh
                    drift = None if a is None else np.asarray(drifts[a], dtype=float)
                    pos = None if a is None else over_allowance(dist, span, drift[idx] if drift.ndim else drift)
                    hits, chks, delays = [], [], []
                    for m in range(len(rates) + 1):
                        fi, chk = first_alarm(g[m], hs[v][idx], None if pos is None else pos[m])
                        hit = (fi >= 0) & (fi >= onset[idx])
                        hits.append(hit)
                        chks.append(hit & chk)
                        delays.append(np.where(hit, fi - onset[idx], np.nan))
                    if key == "earth":
                        hit0 = hits
                    item = {"benign": _sub_share(hits[0], sub, boot, idx, None if key == "earth" else hit0[0]),
                            "detect": [], "byCheck": [], "delay": [], "offset": []}
                    for m, rate in enumerate(rates):
                        item["detect"].append(_sub_share(hits[m + 1], sub, boot, idx,
                                                         None if key == "earth" else hit0[m + 1]))
                        item["byCheck"].append(fs.share(chks[m + 1], sub & hits[m + 1]))
                        d = delays[m + 1][sub]
                        ok = np.isfinite(d).any()
                        item["delay"].append(float(np.nanmedian(d)) if ok else None)
                        item["offset"].append(float(np.nanmedian(np.minimum(cap, rate * d))) if ok else None)
                    row["variants"][key] = item
                out[name][z][f] = row
    return out


def _sub_share(x, sub, boot, idx, base=None):
    """일부 창(idx)에서 잰 값의 비율과 구간. 재표집 가중치는 전체 창의 것을 쓴다."""
    full = np.zeros(boot.w.shape[1], dtype=bool)
    mask = np.zeros(boot.w.shape[1], dtype=bool)
    full[idx] = x
    mask[idx] = sub
    fb = None
    if base is not None:
        fb = np.zeros(boot.w.shape[1], dtype=bool)
        fb[idx] = base
    return fs.share(full, mask, boot, fb)


def run(data_root, b=fs.B, data=None, rates=RATES, chunk=fs.CHUNK, h_zone=None):
    t_start = time.perf_counter()
    gps, vel, voy, t0, zone, flags = data if data is not None else mg.collect(data_root)
    n = gps.shape[0]
    h_zone = h_zone or pa.zone_thresholds()
    start, ang = rv.spoof_plan(n, list(rates), seed=1)
    start = start.astype(int)
    earth, held = base_traces(gps, vel, flags, start, ang, rates, chunk)
    boot = fs.RateBoot(voy, t0, b)
    masks = pa.by_zone(zone)
    hz = np.array([h_zone[z] for z in zone])
    fixed = {v: hz for v in VARIANTS}
    target = {z: float((earth[0][masks[z]].max(axis=1) > hz[masks[z]]).mean()) if masks[z].any() else 0.0
              for z in ZONES}
    loo = {}
    for v in VARIANTS:
        g, pos = pick(v, earth, held)
        pos0 = np.zeros(n, dtype=bool) if pos is None else pos[0].any(axis=1)
        loo[v] = loo_thresholds(g[0].max(axis=1), pos0, zone, voy, target)
    drifts = dict(DRIFTS)
    for v, (f, a) in SPLIT.items():
        g, dist, span = held[f]
        drifts[a], loo[v] = loo_split(g[0].max(axis=1), check_stat(dist[0], span[0]), zone, voy, target)
    sets = {"zone": fixed, "loo": loo}
    res = {"schema": SCHEMA, "created": fs._now(), "length": LENGTH, "stride": mg.STRIDE, "rates": list(rates),
           "criterion": {"turnDeg": fs.TURN_DEG, "speedMs": fs.SPEED_MS}, "flags": list(FLAGS),
           "allowance": {"tol": TOL, "drift": dict(DRIFTS)}, "variants": list(VARIANTS), "primary": PRIMARY,
           "split": {"part": SPLIT_PART, "variants": list(SPLIT),
                     "drift": {v: {z: fs.dist(np.where(np.isfinite(drifts[a]), drifts[a], np.nan)[m])
                                   for z, m in masks.items() if m.any()} for v, (f, a) in SPLIT.items()}},
           "timedRange": list(mg.TIMED), "cap": fs.CAP, "bootstrap": b, "blockHours": fs.BLOCK_HOURS,
           "thresholds": {z: round(v, 2) for z, v in h_zone.items()},
           "target": {z: round(v, 4) for z, v in target.items()},
           "windows": {z: int(m.sum()) for z, m in masks.items()},
           "voyages": {str(v): int((voy == v).sum()) for v in np.unique(voy)},
           "check": check_alone(flags, held, zone, boot),
           "sets": {name: summarise(earth, held, zone, voy, start, hs, boot, rates, drifts)
                    for name, hs in sets.items()},
           "timed": timed_attack(gps, vel, flags, ang, earth[0], held, zone, sets, boot, rates, chunk, drifts=drifts)}
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

ZN = fs.ZN
SN = {"zone": "지금의 임계값", "loo": "다른 항해로 고른 임계값"}


def variant_name(v, res):
    if v == "earth":
        return "지금의 탐지기"
    f, a = SPECS[v]
    name = f"누적을 멈춤 ({f} s)"
    if a is None:
        return name
    if v in SPLIT:
        return f"{name} + 위치 검사(허용 속도를 고름)"
    return f"{name} + 위치 검사 {res['allowance']['drift'][a]:g} m/s"


def timed_name(key, f, res):
    return variant_name("earth" if key == "earth" else "hold" + f + key[4:], res)


def report_md(res):
    rates = res["rates"]
    pc, pcn, ci = fs._pc, fs._pcn, fs._ci
    al = res["allowance"]
    L = ["# 변침 구간에서 쉬는 동안의 위치 검사\n",
         f"- 만든 때: {res['created']} ({res['seconds']:.0f} s)",
         f"- 창: {res['length']} s, {res['stride']} s마다. " + ", ".join(f"{ZN[z]} {n}개" for z, n in res["windows"].items()),
         f"- 임계값: {res['thresholds']}",
         f"- 변침 표시의 기준: {res['criterion']}, 돌아보는 길이 {res['flags']} s",
         f"- 위치 검사의 허용값: 기본 {al['tol']:g} m, 허용 속도 {al['drift']} m/s",
         f"- 변침에 맞춘 위조가 시작하는 범위: {res['timedRange'][0]}~{res['timedRange'][1]} s\n",
         "## 1. 위조가 없을 때 위치 검사만의 경보\n",
         "검사가 끝날 때의 속도는 거리를 지난 시간으로 나눈 값이다(60 s 넘게 이어진 검사, 중앙값과 괄호 안 90% 값).\n",
         "| 해역 | 돌아보는 길이 | 표시가 켜진 창 | " + " | ".join(f"{d:g} m/s 경보" for d in al["drift"].values())
         + " | 표시가 켜진 창 가운데(" + f"{al['drift']['p']:g}" + " m/s) | 이미 켜져 있던 창 | 뒤에 켜진 창 | 검사가 끝날 때의 속도(m/s) |",
         "|---|---:|---:|" + "---:|" * (len(al["drift"]) + 4)]
    for z in ZN:
        for f in res["flags"]:
            row = res["check"].get(f, {}).get(z)
            if not row:
                continue
            L.append(f"| {ZN[z]} | {f} s | {pcn(row['gated'])} | " + " | ".join(pcn(row["alarm"][a]) for a in al["drift"])
                     + f" | {pc(row['ofGated']['p'])} | {pcn(row['ofEarly'])} | {pcn(row['ofLate'])} | {fs._mp(row['rate'])} |")
    L.append("")
    k = 2
    for name in ("zone", "loo"):
        st = res["sets"][name]
        L += [f"## {k}. 오경보: {SN[name]}\n",
              "| 해역 | 견주는 것 | 오경보 | 95% 구간 | 지금과의 차(점) | 위치 검사가 낸 것 | 항해별 | 누적 검사를 끈 창 |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
        for z in ZN:
            if z not in st:
                continue
            for v in st[z]:
                it = st[z][v]
                vr = it["voyageRange"]
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | {pcn(it['fa'])} | {ci(it['fa'].get('ci'))} | "
                         f"{ci(it['fa'].get('diffCi'))} | {it['faCheck']['k']} | "
                         + ("" if not vr else f"{numfmt.pct(vr['min'], 1)}~{numfmt.pct(vr['max'], 1)}%")
                         + f" | {pc(it['cusumOff'])} |")
        L += ["", f"## {k + 1}. 아무 때나 시작하는 위조: {SN[name]}\n",
              "괄호는 그 탐지 가운데 첫 경보가 위치 검사에서 난 비율이다.\n",
              "| 해역 | 견주는 것 | " + " | ".join(f"{r:g} m/s" for r in rates) + " | 0.5 m/s 차(점) | 1 m/s 차(점) |",
              "|---|---|" + "---:|" * (len(rates) + 2)]
        i5 = rates.index(0.5) if 0.5 in rates else 0
        for z in ZN:
            if z not in st:
                continue
            for v in st[z]:
                it = st[z][v]
                cells = [pc(s) + ("" if SPECS[v][1] is None else f" ({pc(c, 0)})")
                         for s, c in zip(it["detect"], it["byCheck"])]
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | " + " | ".join(cells)
                         + f" | {ci(it['detect'][i5].get('diffCi'))} | {ci(it['detect'][-1].get('diffCi'))} |")
        L += ["", f"## {k + 2}. 변침에 맞춘 위조: {SN[name]}\n",
              "위조 없음은 같은 창에서 위조 없이 그 스텝 뒤에 난 경보다. 지연과 거리는 1 m/s 위조의 중앙값이다.\n",
              "| 해역 | 돌아보는 길이 | 창 | 견주는 것 | 위조 없음 | " + " | ".join(f"{r:g} m/s" for r in rates)
              + " | 0.5 m/s 차(점) | 1 m/s 차(점) | 지연(s) | 거리(m) |",
              "|---|---:|---:|---|---:|" + "---:|" * (len(rates) + 4)]
        for z in ZN:
            for f in res["flags"]:
                row = res["timed"][name].get(z, {}).get(f)
                if not row or not row["windows"]:
                    continue
                for key, it in row["variants"].items():
                    dl, off = it["delay"][-1], it["offset"][-1]
                    L.append(f"| {ZN[z]} | {f} s | {row['windows']} | {timed_name(key, f, res)} | {pc(it['benign'])} | "
                             + " | ".join(pc(s) for s in it["detect"])
                             + f" | {ci(it['detect'][i5].get('diffCi'))} | {ci(it['detect'][-1].get('diffCi'))} | "
                             + ("" if dl is None else f"{numfmt.fixed(dl, 0)}") + " | " + ("" if off is None else f"{numfmt.fixed(off, 0)}") + " |")
        L.append("")
        k += 3
    sp = res["split"]
    L += [f"## {k}. 다른 항해로 고른 허용 속도(첫 실행 뒤에 더함)\n",
          f"위치 검사의 경보가 목표 오경보 수의 {sp['part']:g}이 되는 허용 속도다. 창마다의 값의 중앙값과 10%, 90% 값이다.\n",
          "| 해역 | 견주는 것 | 허용 속도(m/s) | 10%~90% |", "|---|---|---:|---:|"]
    for z in ZN:
        for v in sp["variants"]:
            d = sp["drift"][v].get(z)
            if d and d["median"] is not None:
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | {numfmt.fixed(d['median'], 2)} | {numfmt.fixed(d['p10'], 2)}~{numfmt.fixed(d['p90'], 2)} |")
    L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gate_check", description="변침 구간에서 쉬는 동안의 위치 검사를 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=fs.B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "gate_check.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 gate_check.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
