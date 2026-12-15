#!/usr/bin/env python3
"""실제로 송신된 느린 위조를 받은 수신기의 위치 기록을 실측 항해에 얹어, 직선 드리프트 모형과 견준다(docs/real-data.md §17).

지금까지의 실측 검증은 위조 없는 항해 기록에 직선 드리프트(일정 속도, 일정 방향)를 더했다. 실제 수신기가 느린
위조를 받으면 정말 그렇게 움직이는지는 재지 못했다. Jammertest 2025에서 느린 위조 시험(2.3.17, 2025-09-17
17:00:01~20:00:00 UTC, Test Area 1)이 실제로 송신됐고, 그 자리에 서 있던 측정 노드의 수신기 두 개가 위치를
기록했다(SimulaMet gnss-nmea-jammertest25, CC BY 4.0). 노드는 서 있었으므로 기록된 위치의 움직임이 곧 위조가 만든
움직임이다. 묻는 것은 넷이다.

1. 기록된 움직임은 어떤 모양인가(속도, 굽은 정도, 잡음, 위조가 시작될 때의 거동).
2. 그 움직임을 실측 항해의 GNSS 위치에 얹으면, 같은 속도의 직선 드리프트만큼 잡히는가.
3. 차이가 있다면 궤적이 굽어서인가, 수신기의 거동 때문인가.
4. 서 있는 수신기의 기록에 탐지기를 그대로 돌리면 송신이 시작된 뒤 언제 경보하는가.

값은 탐지기를 돌리기 전에 정했다. 기록을 자르는 구간은 위치 기록을 본 뒤에 정했고, 탐지 결과는 보지 않았다.

- 기록: 9월 17일 16:00~20:00의 1초 열이다. 그 초의 마지막 행을 쓴다. 행이 없는 초는 빈 값이다. 좌표는 노드의 아침
  위치를 원점으로 한 동, 북(m)이다. 파일의 시각은 노드의 시계이고, 공식 로그의 UTC와 맞는다(17:00에 거동이 바뀐다).
- 조용한 구간: 16:30~17:00. 앞선 시험은 15:57에 끝났다. 수신기 1은 16:05까지 크게 흔들렸다. 수신기 2가 16:30~16:35에
  27 m 폭으로 흔들린 것은 구간을 정한 뒤에 알았고, 구간은 그대로 뒀다.
- 고른 구간(수신기가 위조 궤적 위에 머문 구간): 수신기 1은 18:17:30~20:00, 수신기 2는 18:01:00~20:00이다. 원을 맞춘
  뒤 원에서 3 m 넘게 벗어난 초가 없는 구간이다. 5초 이하의 빈 값은 앞뒤를 이어 메운다.
- 시작 구간: 수신기 2의 17:00:00부터다. 송신이 시작된 때부터 수신기가 끌려가는 과정이 끊기지 않고 적힌 유일한
  기록이다. 수신기 1은 17:00:34부터 한 시간 동안 위치를 거의 내지 못했다.
- 창, 탐지기, 임계값, 위조의 시작과 방향은 §14와 같다(540 s 창, 270 s마다, CUSUM, 해역 종류로 고른 임계값, 시작은
  60~240 s, 방향은 고르게, 씨앗 1). 그래서 직선 0.3 m/s의 결과는 §14의 값과 같아야 한다.
- 견주는 모양(창마다 같은 시작과 같은 처음 방향을 쓴다):
  - ramp: 직선 드리프트 0.3 m/s(지금의 모형).
  - arc: 기록에 맞춘 원(반지름과 도는 빠르기)을 잡음 없이 따라가는 드리프트. 굽은 정도만의 효과를 본다.
  - rec1, rec2: 수신기 1, 2의 고른 구간에서 창마다 시작 초를 고르게 뽑아, 그 뒤의 변위를 얹는다. 처음 방향이
    ramp와 같도록 돌린다(그 초의 원의 접선 방향을 기준으로 돌린다).
  - onset: 수신기 2의 17:00:00부터의 변위를 얹는다. 창의 위조 시작이 17:00:00이다. 방향만 창마다 돌린다. 한
    번뿐인 기록이라 창마다 같은 변위다. 5초보다 긴 빈 값은 메우지 않고 GNSS가 끊긴 것으로 탐지기에 준다.
- 탐지의 정의는 §14와 같다(첫 경보가 위조 시작과 같거나 뒤). 구간은 항해 안의 6시간 블록 재표집 1,000번이다.
- 탐지기 넷(규칙, CUSUM, 결합, ML)도 같은 모양으로 돌린다. 보정값은 해역 종류로 고른 프로필의 값이다(넓은 바다는
  random, 그 밖은 channel). 이 표는 첫 실행 뒤에 더했다. 시작 구간의 뜀을 규칙이 잡는지 보려는 것이다.
- 서 있는 수신기에 그대로 돌리기: 탐지기 넷(규칙, CUSUM, 결합, ML)에 기록된 위치와 속도 0을 준다. 16:30에 시작해
  20:00까지 돌린다. 빈 값은 GNSS가 끊긴 것으로 준다. 임계값은 random과 channel 프로필 둘 다 본다. 속력계와 자이로의
  오차도 조류도 없는 조건이라, 배 위의 탐지율로 읽을 수 없다.

기록은 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/spoof_replay.py --record ../results/jammertest25/raw/gps.csv -o ../results/spoof-replay
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors, numfmt  # noqa: E402

import frame_split as fs  # noqa: E402
import post_alarm as pa  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.spoof-replay/1"
LENGTH = fs.LENGTH
STRIDE = fs.STRIDE
RATE = 0.3                       # m/s, 견주는 직선 드리프트(§14의 첫 속도)
PLAN_RATES = fs.RATES            # 위조의 시작과 방향을 §14와 같게 뽑으려고 같은 속도 목록을 쓴다
DAY = "2025-09-17"
T0 = 16 * 3600                   # s, 기록을 읽기 시작하는 때(그날 0시부터)
T1 = 20 * 3600
ORIGIN = (69.275361, 15.967828)  # 노드의 아침 위치(도)
QUIET = (1800, 3600)             # T0부터의 초. 16:30~17:00
ONSET = 3600                     # 17:00:00
STEADY = {1: (8250, 14400), 2: (7260, 14400)}   # 18:17:30~20:00, 18:01:00~20:00
MAX_FILL = 5                     # s, 이보다 긴 빈 값은 메우지 않는다
OFFSET_SEED = 20261215           # 기록에서 시작 초를 뽑는 씨앗
STEP_FLOOR = 20.0                # m, 이 값 이상인 1초 변위를 뜀으로 센다
SHAPES = ("ramp", "arc", "rec1", "rec2", "onset")
KINDS = ("rule", "cusum", "fused", "ml")
PROFILES = ("random", "channel")
A_WGS, E2_WGS = 6378137.0, 0.00669437999014


# --- 기록 읽기 ---------------------------------------------------------------------------------------------

def metres_per_degree(lat):
    """위도 lat에서 경도 1도와 위도 1도의 길이(m)."""
    s = math.sin(math.radians(lat))
    w = 1.0 - E2_WGS * s * s
    return (A_WGS / math.sqrt(w) * math.cos(math.radians(lat)) * math.pi / 180.0,
            A_WGS * (1.0 - E2_WGS) / w ** 1.5 * math.pi / 180.0)


def load_record(path, day=DAY, t0=T0, t1=T1, origin=ORIGIN):
    """gps.csv에서 그날 t0~t1의 1초 열을 만든다. 반환: 수신기 번호 → {"e", "n", "spd"}(길이 t1 - t0, 빈 초는 nan)."""
    kx, ky = metres_per_degree(origin[0])
    out = {}
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        rd = csv.reader(f)
        ix = {k: i for i, k in enumerate(next(rd))}
        c_ts, c_mod, c_lat, c_lon, c_spd = (ix[k] for k in ("ts", "module_id", "latitude", "longitude", "speed_knots"))
        for row in rd:
            ts = row[c_ts]
            if not ts.startswith(day):
                continue
            sec = int(ts[11:13]) * 3600 + int(ts[14:16]) * 60 + int(ts[17:19]) - t0
            if not 0 <= sec < t1 - t0:
                continue
            try:
                lat, lon = float(row[c_lat]), float(row[c_lon])
            except ValueError:
                continue
            if not (math.isfinite(lat) and math.isfinite(lon)):
                continue
            m = out.setdefault(int(row[c_mod]), {k: np.full(t1 - t0, np.nan) for k in ("e", "n", "spd")})
            m["e"][sec] = (lon - origin[1]) * kx
            m["n"][sec] = (lat - origin[0]) * ky
            try:
                m["spd"][sec] = float(row[c_spd]) * 0.514444
            except ValueError:
                m["spd"][sec] = np.nan
    return out


def fill_gaps(v, max_fill=MAX_FILL):
    """max_fill초 이하의 빈 값을 앞뒤 값으로 곧게 잇는다. 반환: (메운 열, 메운 초 수)."""
    v = np.asarray(v, dtype=float).copy()
    bad = np.isnan(v)
    if not bad.any() or bad.all():
        return v, 0
    idx = np.flatnonzero(bad)
    filled = 0
    for run in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1):
        a, b = run[0] - 1, run[-1] + 1
        if a < 0 or b >= v.size or run.size > max_fill:
            continue
        v[run] = np.interp(run, [a, b], [v[a], v[b]])
        filled += run.size
    return v, filled


# --- 원 맞추기 ---------------------------------------------------------------------------------------------

def fit_circle(x, y):
    """점들에 원을 맞춘다(최소제곱). 반환: (중심 x, 중심 y, 반지름)."""
    a = np.c_[2.0 * x, 2.0 * y, np.ones_like(x)]
    c, *_ = np.linalg.lstsq(a, x * x + y * y, rcond=None)
    return float(c[0]), float(c[1]), float(math.sqrt(c[2] + c[0] ** 2 + c[1] ** 2))


def _high(v, w=61):
    """w초 이동 평균을 뺀 값."""
    k = np.ones(w) / w
    return v - np.convolve(np.pad(v, w // 2, mode="edge"), k, mode="valid")


def describe_steady(e, n):
    """고른 구간의 원, 도는 빠르기, 잡음. e, n: 빈 값 없는 1초 열."""
    cx, cy, r = fit_circle(e, n)
    res = np.hypot(e - cx, n - cy) - r
    ang = np.unwrap(np.arctan2(n - cy, e - cx))
    t = np.arange(e.size, dtype=float)
    w, a0 = np.polyfit(t, ang, 1)
    along = (ang - (w * t + a0)) * r
    v60 = np.hypot(e[60:] - e[:-60], n[60:] - n[:-60]) / 60.0
    return {"seconds": int(e.size), "center": [cx, cy], "radius": r, "omega": float(w),
            "period": float(2.0 * math.pi / abs(w)), "speed": float(abs(w) * r),
            "radialStd": float(res.std()), "radialMax": float(np.abs(res).max()),
            "alongStd": float(along.std()), "alongP05": float(np.quantile(along, 0.05)),
            "alongP95": float(np.quantile(along, 0.95)),
            "noiseRadial": float(_high(res).std()), "noiseAlong": float(_high(along).std()),
            "speed60": {"median": float(np.median(v60)), "p05": float(np.quantile(v60, 0.05)),
                        "p95": float(np.quantile(v60, 0.95))}}


def describe_quiet(e, n):
    """조용한 구간의 퍼짐. 빈 값은 뺀다."""
    ok = np.isfinite(e) & np.isfinite(n)
    e, n = e[ok], n[ok]
    return {"seconds": int(ok.sum()), "median": [float(np.median(e)), float(np.median(n))],
            "std": [float(e.std()), float(n.std())], "noise": [float(_high(e).std()), float(_high(n).std())]}


def tangent_bearing(e, n, cx, cy, omega):
    """원 위의 점에서 진행 방향(북에서 시계 방향, 라디안). omega가 양수면 반시계로 돈다."""
    dx, dy = e - cx, n - cy
    s = 1.0 if omega > 0 else -1.0
    return np.arctan2(-s * dy, s * dx)


# --- 위조 모양 ---------------------------------------------------------------------------------------------

def rotate(d, delta):
    """변위 d(..., 2)(동, 북)를 방위가 delta만큼 커지도록 돌린다."""
    c, s = np.cos(delta), np.sin(delta)
    return np.stack([d[..., 0] * c + d[..., 1] * s, -d[..., 0] * s + d[..., 1] * c], axis=-1)


def arc_shape(length, start, ang, radius, omega, cap=rv.CAP):
    """원을 따라가는 변위 (N, L, 2). 처음 방향은 ang이고, omega가 양수면 왼쪽으로 돈다(방위가 준다)."""
    tau = np.maximum(np.arange(length)[None, :] - start[:, None], 0).astype(float)
    b = ang[:, None] - omega * tau
    s = 1.0 if omega > 0 else -1.0
    d = np.stack([s * radius * (np.cos(b) - np.cos(ang)[:, None]),
                  s * radius * (np.sin(ang)[:, None] - np.sin(b))], axis=-1)
    return _capped(d, cap)


def _capped(d, cap):
    """변위의 크기가 cap을 넘지 않게 줄인다(직선 드리프트의 멈춤과 같은 규칙)."""
    m = np.hypot(d[..., 0], d[..., 1])
    return d * np.where(m > cap, cap / np.maximum(m, 1e-9), 1.0)[..., None]


def replay_shape(length, start, e, n, offset, delta, cap=rv.CAP):
    """기록의 변위 (N, L, 2). 창마다 기록의 offset초를 위조 시작에 맞추고 delta만큼 돌린다."""
    out = np.zeros((start.size, length, 2))
    for i in range(start.size):
        k = length - int(start[i])
        seg = np.stack([e[offset[i]:offset[i] + k] - e[offset[i]], n[offset[i]:offset[i] + k] - n[offset[i]]], axis=-1)
        out[i, int(start[i]):] = rotate(seg, delta[i])
    return _capped(out, cap)


def shapes(n_windows, length, start, ang, rec, steady, seed=OFFSET_SEED):
    """모양마다의 변위 (N, L, 2)와 쓴 시작 초. rec: load_record의 결과. steady: 수신기 → describe_steady의 결과."""
    rng = np.random.default_rng(seed)
    ref = steady[1]
    tau = np.maximum(np.arange(length)[None, :] - start[:, None], 0)
    ramp = np.minimum(rv.CAP, RATE * tau)[..., None] * np.stack([np.sin(ang), np.cos(ang)], axis=-1)[:, None, :]
    out = {"ramp": ramp, "arc": arc_shape(length, start, ang, ref["radius"], ref["omega"])}
    used = {}
    for m in (1, 2):
        a, b = STEADY[m]
        e, _ = fill_gaps(rec[m]["e"][a:b])
        n, _ = fill_gaps(rec[m]["n"][a:b])
        off = rng.integers(0, e.size - length, size=n_windows)
        brg = tangent_bearing(e[off], n[off], *steady[m]["center"], steady[m]["omega"])
        out[f"rec{m}"] = replay_shape(length, start, e, n, off, ang - brg)
        used[f"rec{m}"] = off
    e, _ = fill_gaps(rec[2]["e"][ONSET:ONSET + length])
    n, _ = fill_gaps(rec[2]["n"][ONSET:ONSET + length])
    out["onset"] = replay_shape(length, start, e, n, np.zeros(n_windows, dtype=int), ang)
    return out, used


# --- 실측 항해에 얹기 --------------------------------------------------------------------------------------

def collect(data_root, voyages=None):
    """항해마다 창과 해역 종류를 모은다(§14와 같은 창)."""
    gs, vs, voy, t0, zone = [], [], [], [], []
    for voyage in (rp.VOYAGES if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, LENGTH, STRIDE)
        if not meta:
            continue
        gs.append(gps)
        vs.append(vel)
        voy += [voyage] * len(meta)
        t0 += [m["t0"] for m in meta]
        zone += [rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta]
    return np.concatenate(gs), np.concatenate(vs), np.array(voy), np.array(t0, dtype=float), np.array(zone)


def compare(gps, vel, voy, t0, zone, disp, start, h_zone, b=fs.B, chunk=fs.CHUNK):
    """모양마다 탐지율과 ramp와의 차. disp: 모양 → (N, L, 2)."""
    h = np.array([h_zone[z] for z in zone])
    boot = fs.RateBoot(voy, t0, b)
    masks = pa.by_zone(zone)
    clean = pa.first_alarm(fs.trace_g(gps, vel, chunk), h) >= 0
    hit, delay = {}, {}
    for name, d in disp.items():
        hit[name], delay[name] = fs.detected(fs.trace_g(gps + d, vel, chunk), h, start)
    out = {"falseAlarm": {z: fs.share(clean, m, boot) for z, m in masks.items()}, "shapes": {}}
    for name in disp:
        rows = {}
        for z, m in masks.items():
            s = fs.share(hit[name], m, boot, base=None if name == "ramp" else hit["ramp"])
            s["delay"] = fs.dist(delay[name][m])
            s["onlyRamp"] = int((hit["ramp"] & ~hit[name] & m).sum())
            s["onlyThis"] = int((hit[name] & ~hit["ramp"] & m).sum())
            rows[z] = s
        out["shapes"][name] = rows
    return out


def compare_kinds(gps, vel, voy, t0, zone, disp, start, b=fs.B, kinds=KINDS):
    """탐지기마다 모양별 탐지율. 보정값은 해역 종류로 고른 프로필의 값이다."""
    n = gps.shape[0]
    names = ("clean",) + tuple(disp)
    alarm = {k: {name: np.full(n, np.nan) for name in names} for k in kinds}
    for profile in sorted(set(tb.ZONE_PROFILE.values())):
        idx = np.flatnonzero(np.isin(zone, [z for z, p in tb.ZONE_PROFILE.items() if p == profile]))
        if idx.size == 0:
            continue
        params = detectors.params_for(None, profile=profile)
        for name in names:
            g = gps[idx] if name == "clean" else gps[idx] + disp[name][idx]
            for kind in kinds:
                r = rv.run_detectors(g, vel[idx], np.repeat(np.array([kind], dtype=object), idx.size), params)
                alarm[kind][name][idx] = r["alarm_t"]
    boot = fs.RateBoot(voy, t0, b)
    masks = pa.by_zone(zone)
    out = {}
    for kind in kinds:
        hit = {name: np.nan_to_num(alarm[kind][name], nan=-1.0) >= start for name in disp}
        out[kind] = {"falseAlarm": {z: fs.share(~np.isnan(alarm[kind]["clean"]), m, boot) for z, m in masks.items()},
                     "shapes": {name: {z: fs.share(hit[name], m, boot, base=None if name == "ramp" else hit["ramp"])
                                       for z, m in masks.items()} for name in disp}}
        if "onset" in disp:
            out[kind]["onsetStep"] = step_lag(alarm[kind]["onset"], disp["onset"], start)
    return out


def step_lag(alarm, disp, start, floor=STEP_FLOOR):
    """뜀(가장 큰 1초 변위)이 든 창의 수와, 탐지 가운데 뜀이 든 창의 수, 뜀이 끝난 때부터 첫 경보까지의 초."""
    step = np.linalg.norm(np.diff(disp, axis=1), axis=2)
    step = np.where(np.isfinite(step), step, 0.0)
    k = step.argmax(axis=1) + 1
    has = step.max(axis=1) >= floor
    hit = np.nan_to_num(alarm, nan=-1.0) >= start
    lag = (alarm - k)[hit & has]
    after = lag[lag >= 0]
    return {"floor": floor, "windows": int(has.sum()), "detected": int(hit.sum()), "withStep": int((hit & has).sum()),
            "afterStep": int(after.size), "within10": int((after <= 10).sum()),
            "lagMedian": float(np.median(after)) if after.size else None}


def shape_stats(disp, start):
    """모양마다 위조가 시작된 뒤 창 끝까지의 알짜 변위와 평균 속도(창들의 중앙값)."""
    out = {}
    length = next(iter(disp.values())).shape[1]
    span = (length - 1 - start).astype(float)
    for name, d in disp.items():
        net = np.hypot(d[:, -1, 0], d[:, -1, 1])
        step = np.nanmax(np.hypot(*np.moveaxis(np.diff(d, axis=1), -1, 0)), axis=1)   # 빈 초는 건너뛴다
        out[name] = {"net": fs.dist(net), "meanSpeed": fs.dist(net / span), "maxStep": fs.dist(step)}
    return out


# --- 서 있는 수신기에 그대로 돌리기 ------------------------------------------------------------------------

def static_timeline(e, n, profile, begin=QUIET[0], onset=ONSET):
    """기록된 위치와 속도 0을 탐지기 넷에 준다. 반환: 탐지기 → 첫 경보(송신 시작부터의 초, 없으면 None)와 까닭."""
    params = detectors.params_for(None, profile=profile)
    det = detectors.Detector(len(KINDS), np.array(KINDS, dtype=object), True, params=params, dt=1.0)
    gps = np.stack([e[begin:], n[begin:]], axis=-1)
    vel = np.zeros((len(KINDS), 2))
    for i in range(gps.shape[0]):
        det.update(float(i), np.repeat(gps[i][None, :], len(KINDS), axis=0), vel)
    out = {}
    for j, kind in enumerate(KINDS):
        at = det.alarm_t[j]
        out[kind] = {"alarm": None if np.isnan(at) else int(at) - (onset - begin), "reacq": bool(det.reacq_alarm[j])}
    return out


def onset_notes(e, n, onset=ONSET, span=600):
    """송신이 시작된 뒤 span초 동안의 거동: 가장 큰 1초 변위와 그때, 1분마다의 변위."""
    seg_e, seg_n = e[onset:onset + span], n[onset:onset + span]
    step = np.hypot(np.diff(seg_e), np.diff(seg_n))
    k = int(np.nanargmax(step)) if np.isfinite(step).any() else None
    base_e, base_n = np.nanmedian(e[onset - 60:onset]), np.nanmedian(n[onset - 60:onset])
    per_min = [None if not np.isfinite(seg_e[i:i + 60]).any()
               else float(np.hypot(np.nanmedian(seg_e[i:i + 60]) - base_e, np.nanmedian(seg_n[i:i + 60]) - base_n))
               for i in range(0, span, 60)]
    return {"present": int(np.isfinite(seg_e).sum()), "maxStep": None if k is None else float(step[k]),
            "maxStepAt": None if k is None else k + 1, "perMinute": per_min}


# --- 실행 --------------------------------------------------------------------------------------------------

def describe_record(rec):
    out = {"quiet": {}, "steady": {}, "filled": {}, "missing": {}, "onset": {}, "between": None}
    for m in (1, 2):
        out["quiet"][str(m)] = describe_quiet(rec[m]["e"][slice(*QUIET)], rec[m]["n"][slice(*QUIET)])
        a, b = STEADY[m]
        e, fe = fill_gaps(rec[m]["e"][a:b])
        n, _ = fill_gaps(rec[m]["n"][a:b])
        if np.isnan(e).any() or np.isnan(n).any():
            raise SystemExit(f"수신기 {m}의 고른 구간에 {MAX_FILL}초보다 긴 빈 값이 있습니다")
        out["steady"][str(m)] = describe_steady(e, n)
        out["filled"][str(m)] = fe
        out["missing"][str(m)] = int(np.isnan(rec[m]["e"][ONSET:ONSET + 3600]).sum())
        out["onset"][str(m)] = onset_notes(rec[m]["e"], rec[m]["n"])
    a = max(STEADY[1][0], STEADY[2][0])
    d = np.hypot(rec[1]["e"][a:] - rec[2]["e"][a:], rec[1]["n"][a:] - rec[2]["n"][a:])
    q = np.hypot(rec[1]["e"][slice(*QUIET)] - rec[2]["e"][slice(*QUIET)],
                 rec[1]["n"][slice(*QUIET)] - rec[2]["n"][slice(*QUIET)])
    out["between"] = {"steadyMedian": float(np.nanmedian(d)), "quietMedian": float(np.nanmedian(q))}
    return out


def run(record_path, data_root, b=fs.B, data=None, rec=None):
    t_start = time.perf_counter()
    rec = rec if rec is not None else load_record(record_path)
    if 1 not in rec or 2 not in rec:
        raise SystemExit("기록에 수신기 1과 2가 모두 있어야 합니다")
    desc = describe_record(rec)
    steady = {m: desc["steady"][str(m)] for m in (1, 2)}
    gps, vel, voy, t0, zone = data if data is not None else collect(data_root)
    n = gps.shape[0]
    start, ang = rv.spoof_plan(n, list(PLAN_RATES), seed=1)
    start, ang = start[:, 0].astype(int), ang[:, 0]
    disp, _ = shapes(n, gps.shape[1], start, ang, rec, steady)
    h_zone = pa.zone_thresholds()
    res = {"schema": SCHEMA, "created": _now(), "length": LENGTH, "stride": STRIDE, "rate": RATE,
           "day": DAY, "quiet": list(QUIET), "onset": ONSET, "steadySpan": {str(m): list(v) for m, v in STEADY.items()},
           "t0": T0, "origin": list(ORIGIN), "bootstrap": b, "offsetSeed": OFFSET_SEED,
           "thresholds": {z: round(v, 2) for z, v in h_zone.items()},
           "windows": {z: int(m.sum()) for z, m in pa.by_zone(zone).items()},
           "record": desc, "shapeStats": shape_stats(disp, start),
           "replay": compare(gps, vel, voy, t0, zone, disp, start, h_zone, b),
           "kinds": compare_kinds(gps, vel, voy, t0, zone, disp, start, b),
           "static": {p: {str(m): static_timeline(rec[m]["e"], rec[m]["n"], p) for m in (1, 2)} for p in PROFILES}}
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

ZN = fs.ZN
SN = {"ramp": "직선 0.3 m/s(지금의 모형)", "arc": "원을 따라감(잡음 없음)", "rec1": "수신기 1의 기록",
      "rec2": "수신기 2의 기록", "onset": "수신기 2의 시작 구간"}
KN = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML"}


def _clock(sec, t0=T0):
    s = int(sec) + t0
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _f(x, nd=2):
    return "" if x is None else numfmt.fixed(x, nd)


def report_md(res):
    rec = res["record"]
    L = ["# 실제 위조 기록을 실측 항해에 얹기\n",
         f"- 만든 때: {res['created']} ({res['seconds']:.0f} s)",
         f"- 기록: {res['day']}, 조용한 구간 {_clock(res['quiet'][0])}~{_clock(res['quiet'][1])}, "
         f"송신 시작 {_clock(res['onset'])}",
         f"- 창: {res['length']} s, {res['stride']} s마다. " + ", ".join(f"{ZN[z]} {n}개" for z, n in res["windows"].items()),
         f"- CUSUM 임계값: " + ", ".join(f"{ZN[z]} {v}" for z, v in res["thresholds"].items()),
         f"- 재표집: {res['bootstrap']}번\n",
         "## 1. 기록된 움직임\n",
         "| 수신기 | 조용한 구간의 잡음(동, 북, m) | 고른 구간 | 길이(s) | 반지름(m) | 주기(s) | 속도(m/s) | 원에서 벗어난 정도(m) | 진행 방향의 늦고 빠름(m) | 잡음(m) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for m in ("1", "2"):
        q, s = rec["quiet"][m], rec["steady"][m]
        a, b = res["steadySpan"][m]
        L.append(f"| {m} | {_f(q['noise'][0])}, {_f(q['noise'][1])} | {_clock(a)}~{_clock(b)} | {s['seconds']} | "
                 f"{_f(s['radius'], 1)} | {_f(s['period'], 0)} | {_f(s['speed'], 3)} | {_f(s['radialStd'])} (최대 {_f(s['radialMax'], 1)}) | "
                 f"{_f(s['alongP05'], 1)}~{_f(s['alongP95'], 1)} | {_f(s['noiseRadial'])}, {_f(s['noiseAlong'])} |")
    L += ["",
          "잡음은 1분 이동 평균을 뺀 값의 표준편차다. 조용한 구간은 동과 북, 고른 구간은 반지름 방향과 진행 방향이다.",
          f"두 수신기 사이의 거리(중앙값)는 조용한 구간에서 {_f(rec['between']['quietMedian'], 1)} m, "
          f"고른 구간에서 {_f(rec['between']['steadyMedian'], 1)} m다.",
          f"메운 빈 값은 수신기 1이 {rec['filled']['1']}초, 수신기 2가 {rec['filled']['2']}초다.\n",
          "송신이 시작된 뒤 10분:\n",
          "| 수신기 | 위치가 나온 초(600초 가운데) | 가장 큰 1초 변위(m) | 그때(시작 뒤 s) | 1분마다의 변위(m) |",
          "|---|---|---|---|---|"]
    for m in ("1", "2"):
        o = rec["onset"][m]
        L.append(f"| {m} | {o['present']} | {_f(o['maxStep'], 1)} | {'' if o['maxStepAt'] is None else o['maxStepAt']} | "
                 + ", ".join("없음" if v is None else _f(v, 0) for v in o["perMinute"]) + " |")
    L += ["", f"송신 시작 뒤 한 시간 동안 위치가 없는 초: 수신기 1이 {rec['missing']['1']}초, 수신기 2가 {rec['missing']['2']}초.\n",
          "## 2. 얹은 모양\n",
          "| 모양 | 창 끝의 알짜 변위(m, 중앙값) | 평균 속도(m/s, 중앙값) | 가장 큰 1초 변위(m, 중앙값) |", "|---|---|---|---|"]
    for name in SHAPES:
        s = res["shapeStats"][name]
        L.append(f"| {SN[name]} | {_f(s['net']['median'], 1)} | {_f(s['meanSpeed']['median'], 3)} | {_f(s['maxStep']['median'])} |")
    rp_ = res["replay"]
    L += ["", "## 3. 탐지율\n",
          "오경보율(위조 없음): " + ", ".join(f"{ZN[z]} {fs._pcn(s)}" for z, s in rp_["falseAlarm"].items()) + "\n"]
    for z in ("all", "open", "harbor", "channel"):
        L += [f"### {ZN[z]}\n",
              "| 모양 | 탐지율 | 95% 구간 | 직선과의 차(%p) | 차의 95% 구간 | 직선만 잡음 | 이 모양만 잡음 | 지연 중앙값(s) |",
              "|---|---|---|---|---|---|---|---|"]
        base = rp_["shapes"]["ramp"][z]
        for name in SHAPES:
            s = rp_["shapes"][name][z]
            diff = "" if name == "ramp" else numfmt.ratio(s["k"] - base["k"], s["n"])
            L.append(f"| {SN[name]} | {fs._pcn(s)} | {fs._ci(s.get('ci'))} | {diff} | "
                     f"{'' if name == 'ramp' else fs._ci(s.get('diffCi'))} | {'' if name == 'ramp' else s['onlyRamp']} | "
                     f"{'' if name == 'ramp' else s['onlyThis']} | {_f(s['delay']['median'], 0)} |")
        L.append("")
    L += ["## 4. 탐지기 넷\n",
          "보정값은 해역 종류로 고른 프로필의 값이다. 괄호는 직선과의 차(%p)의 95% 구간이다.\n"]
    for z in ("all", "open", "harbor", "channel"):
        L += [f"### {ZN[z]}\n", "| 모양 | " + " | ".join(KN[k] for k in KINDS) + " |", "|---|" + "---|" * len(KINDS),
              "| 오경보(위조 없음) | " + " | ".join(fs._pcn(res["kinds"][k]["falseAlarm"][z]) for k in KINDS) + " |"]
        for name in SHAPES:
            cells = []
            for k in KINDS:
                c = res["kinds"][k]["shapes"][name][z]
                cells.append(fs._pcn(c) + ("" if name == "ramp" or not c.get("diffCi") else f" ({fs._ci(c['diffCi'])})"))
            L.append(f"| {SN[name]} | " + " | ".join(cells) + " |")
        L.append("")
    if all("onsetStep" in res["kinds"][k] for k in KINDS):
        floor = res["kinds"][KINDS[0]]["onsetStep"]["floor"]
        L += [f"### 시작 구간의 뜀과 경보\n",
              f"뜀은 {_f(floor, 0)} m 이상인 1초 변위다. 뒤의 세 칸은 뜀이 끝난 초와 그 뒤의 경보를 센다.\n",
              "| 탐지기 | 뜀이 든 창 | 탐지 | 그 가운데 뜀이 든 창 | 뜀 뒤의 경보 | 뜀 뒤 10초 안 | 뜀부터 경보까지(s, 중앙값) |",
              "|---|---|---|---|---|---|---|"]
        for k in KINDS:
            o = res["kinds"][k]["onsetStep"]
            L.append(f"| {KN[k]} | {o['windows']} | {o['detected']} | {o['withStep']} | {o['afterStep']} | {o['within10']} | "
                     f"{_f(o['lagMedian'], 0)} |")
        L.append("")
    L += ["## 5. 서 있는 수신기에 그대로 돌리기\n",
          "첫 경보는 송신 시작부터의 초다. 음수는 송신보다 앞선 경보다.\n",
          "| 프로필 | 수신기 | " + " | ".join(KN[k] for k in KINDS) + " |", "|---|---|" + "---|" * len(KINDS)]
    for p in PROFILES:
        for m in ("1", "2"):
            cells = []
            for k in KINDS:
                s = res["static"][p][m][k]
                cells.append("경보 없음" if s["alarm"] is None else f"{s['alarm']}" + (" (재획득 검사)" if s["reacq"] else ""))
            L.append(f"| {p} | {m} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoof_replay", description="실제 위조 기록을 실측 항해에 얹어 직선 드리프트와 견준다")
    ap.add_argument("--record", required=True, help="SimulaMet gnss-nmea-jammertest25의 gps.csv")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=fs.B)
    a = ap.parse_args(argv)
    res = run(a.record, a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "spoof_replay.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 spoof_replay.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
