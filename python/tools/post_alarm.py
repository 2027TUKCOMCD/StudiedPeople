#!/usr/bin/env python3
"""경보 뒤 대응을 실측 항해로 잰다(docs/real-data.md §13).

경보가 나면 배는 GNSS를 버리고 자이로와 속력계의 추측항법으로 넘어간다(detectors.Detector._nav_update).
이 도구는 그 뒤의 위치 오차를 잰다. 참값은 기록된 GNSS 위치다. 묻는 것은 다섯이다.

1. 추측항법으로 넘어가면 위치 오차가 얼마나 빨리 자라는가(경보와 상관없이 정해 둔 때에 넘어갈 때).
2. 실제 오경보 뒤에는 그보다 나쁜가. 오경보는 겉보기 조류가 바뀔 때 나기 때문이다.
3. 위조를 잡은 뒤에는 어디에서 추측항법을 시작해야 오차가 작은가. GNSS를 계속 쓰는 것보다 나은가.
4. 지금 쓰는 기준점(시작점)은 얼마나 오래된 것인가.
5. GNSS로 돌아가는 판단에 지금의 재획득 검사를 쓸 수 있는가.

값은 결과를 보기 전에 정했다.

- 창: 탐지 구간 540 s와 그 뒤 1,200 s(모두 1,740 s). 270 s마다 자른다. 경보는 탐지 구간 안의 것만 센다.
- 탐지기: CUSUM. 임계값은 해역 종류로 고른다(넓은 바다는 random 프로필, 항만 접근과 좁은 수로는 channel 프로필, §8).
- 위조: 일정 속도 0.3, 0.5, 1.0 m/s. 시작은 60~240 s, 방향은 고르게 뽑는다. 300 m에서 멈춘다(real_validate와 같다).
- 추측항법의 시작점(위치와 조류는 항법 필터의 그 시각 값이다):
  - anchor: 지금 쓰는 기준점. δ 0.05 m/s 누적이 0이던 마지막 때(NAV["anchor_delta"]).
  - anchorDet: 탐지용 누적(δ 0.15 m/s)이 0이던 마지막 때.
  - back300, back120: 경보 300 s, 120 s 전. 워밍업(60 s)이 끝나기 전으로는 가지 않는다.
  - alarm: 경보 바로 앞 스텝.
  - alarmNoCur: 경보 바로 앞 스텝의 위치에서 조류 없이 굴린다.
- 견주는 값: GNSS를 계속 쓸 때의 오차(위조가 옮긴 거리. 위조가 없으면 0).
- 오차를 재는 때: 경보 뒤 0, 60, 300, 600, 1,200 s.
- 돌아가기 검사: 경보 뒤 T초에 GNSS와 추측항법의 차가 30 + 0.25 T m 안이면 GNSS를 다시 믿는다. 재획득 검사의 값
  그대로다(BASE["reacq_tol"], BASE["reacq_drift"]). T는 300, 600, 1,200 s다.

첫 실행 뒤에 더한 것은 진단 하나다. 오경보 뒤의 오차가 정해 둔 때의 오차보다 훨씬 컸기 때문에, 오경보 앞 300 s에
침로가 20도 넘게 바뀌었거나 속력이 1 m/s 넘게 바뀌었는지를 센다(값은 그때 한 번 정했다). 항해마다의 오경보 수와,
같은 항해에서 600 s 안에 난 경보를 하나로 센 사건 수도 적는다.

스텝마다의 누적과 항법 필터 값은 탐지기를 임계값 없이 한 번 돌려 모은다. 경보 전의 값은 임계값과 상관없이 같으므로,
경보 시각과 시작점은 그 기록에서 고른다. anchor로 계산한 위치가 실제 탐지기가 경보 뒤에 돌려주는 위치와 같은지
확인한다(matchesDetector).

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/post_alarm.py -o ../results/post-alarm
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors, numfmt  # noqa: E402

import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.post-alarm/1"
LENGTH = 540                 # s, 탐지 구간(보정과 실측 검증의 창 길이)
TAIL = 1200                  # s, 경보 뒤를 보는 시간
STRIDE = 270
RATES = (0.3, 0.5, 1.0)      # m/s, 일정 속도 위조
HORIZONS = (0, 60, 300, 600, 1200)       # s, 경보 뒤
POLICIES = ("anchor", "anchorDet", "back300", "back120", "alarm", "alarmNoCur")
BACK = {"back300": 300, "back120": 120}
RETRUST_T = (300, 600, 1200)             # s, 돌아가기 검사를 보는 때
WARMUP = detectors.BASE["warmup"]
CAP = rv.CAP
AGE_T = (LENGTH - 1, LENGTH - 1 + TAIL // 2, LENGTH - 1 + TAIL)   # 기준점의 나이를 재는 스텝
ZONES = ("open", "harbor", "channel")
B = 1000
BLOCK_HOURS = 6.0
SEED = rs.SEED
CHUNK = 256                  # 한 번에 돌리는 창 수
MAN_BACK = 300               # s, 변침과 변속을 보는 구간(경보 앞)
TURN_DEG = 20.0              # 도, 이보다 크게 침로가 바뀌면 변침으로 센다
SPEED_MS = 1.0               # m/s, 이보다 크게 속력이 바뀌면 변속으로 센다
EVENT_GAP = 600.0            # s, 같은 항해에서 이 안에 난 경보는 한 사건으로 센다


def zone_thresholds():
    """해역 종류마다의 CUSUM 임계값 h(§8의 프로필 고르는 규칙)."""
    return {z: float(detectors.thresholds_for("cusum", params=detectors.params_for(None, profile=p))[1])
            for z, p in tb.ZONE_PROFILE.items()}


# --- 탐지기 기록 -------------------------------------------------------------------------------------------

def trace(gps, vel):
    """탐지기를 임계값 없이 돌려 스텝마다의 값을 모은다. gps, vel: (R, L, 2).

    g: 탐지용 누적. fresh: 기준점을 새로 잡는 스텝(δ 0.05 누적이 0). pos, cur: 항법 필터의 위치와 조류.
    """
    r, length = gps.shape[0], gps.shape[1]
    det = detectors.Detector(r, "cusum", True, cusum_h=np.inf, dt=1.0)
    g = np.zeros((r, length))
    fresh = np.zeros((r, length), dtype=bool)
    pos = np.zeros((r, length, 2))
    cur = np.zeros((r, length, 2))
    for i in range(length):
        det.update(float(i), gps[:, i], vel[:, i])
        g[:, i] = det.g
        fresh[:, i] = det.g_nav <= 0.0
        pos[:, i] = det.nav_pos
        cur[:, i] = det.nav_cur
    return {"g": g, "fresh": fresh, "pos": pos, "cur": cur}


def first_alarm(g, h):
    """실행마다 g가 h를 처음 넘는 스텝. 없으면 -1. h: 스칼라 또는 (R,)."""
    over = g > np.broadcast_to(np.asarray(h, dtype=float), (g.shape[0],))[:, None]
    idx = over.argmax(axis=1)
    return np.where(over.any(axis=1), idx, -1)


def last_before(flag, idx):
    """실행마다 idx 앞(idx 미만)에서 flag가 참인 마지막 스텝. 없으면 -1."""
    last = np.maximum.accumulate(np.where(flag, np.arange(flag.shape[1])[None, :], -1), axis=1)
    return np.where(idx > 0, last[np.arange(flag.shape[0]), np.maximum(idx - 1, 0)], -1)


def start_indices(tr, i_a):
    """시작점마다 추측항법을 시작하는 상태의 스텝. i_a: 경보 스텝(1 이상)."""
    prev = i_a - 1
    out = {"anchor": last_before(tr["fresh"], i_a), "anchorDet": last_before(tr["g"] <= 0.0, i_a),
           "alarm": prev, "alarmNoCur": prev}
    for name, back in BACK.items():
        out[name] = np.minimum(np.maximum(i_a - back, WARMUP), prev)
    return out


def dr_position(tr, cumv, j, t, current=True):
    """스텝 j의 항법 필터 상태에서 속력계, 자이로와 그때의 조류로 스텝 t까지 굴린 위치. j, t: (R,)."""
    rows = np.arange(j.size)
    p = tr["pos"][rows, j] + cumv[rows, t] - cumv[rows, j]
    if current:
        p = p + tr["cur"][rows, j] * (t - j)[:, None]
    return p


def policy_positions(tr, cumv, i_a, horizons=HORIZONS):
    """시작점마다 경보 뒤 horizons초의 추측항법 위치 (R, H, 2)와 시작 스텝 (R,)."""
    js = start_indices(tr, i_a)
    pos = {}
    for name in POLICIES:
        pos[name] = np.stack([dr_position(tr, cumv, js[name], i_a + h, current=name != "alarmNoCur")
                              for h in horizons], axis=1)
    return pos, js


def detector_positions(gps, vel, h, steps):
    """실제 탐지기(임계값 h)가 돌려주는 위치를 실행마다의 스텝 steps (R, K)에서 모은다. 경보 시각도 돌려준다."""
    r, length = gps.shape[0], gps.shape[1]
    det = detectors.Detector(r, "cusum", True, cusum_h=np.asarray(h, dtype=float), dt=1.0)
    out = np.full(steps.shape + (2,), np.nan)
    for i in range(length):
        p = det.update(float(i), gps[:, i], vel[:, i])
        hit = steps == i
        if hit.any():
            rr, kk = np.nonzero(hit)
            out[rr, kk] = p[rr]
    return out, det.alarm_t.copy()


def manoeuvre(vel, idx, back=MAN_BACK):
    """스텝 idx 앞 back초(idx 포함)의 침로 변화 폭(도)과 속력 변화 폭(m/s). vel: (R, L, 2), idx: (R,)."""
    hdg = np.arctan2(vel[..., 0], vel[..., 1])
    spd = np.hypot(vel[..., 0], vel[..., 1])
    turn, speed = np.zeros(idx.size), np.zeros(idx.size)
    for r, i in enumerate(idx):
        sl = slice(max(int(i) - back, 0), int(i) + 1)
        a = np.unwrap(hdg[r, sl])
        turn[r] = np.degrees(a.max() - a.min())
        speed[r] = spd[r, sl].max() - spd[r, sl].min()
    return turn, speed


def events(t, gap=EVENT_GAP):
    """시각 묶음에서 gap 안에 이어진 것을 하나로 센 수."""
    t = np.sort(np.asarray(t, dtype=float))
    return 0 if t.size == 0 else int((np.diff(t) > gap).sum() + 1)


# --- 요약 ----------------------------------------------------------------------------------------------------

class Boot:
    """항해 안에서 시간 블록을 재표집한 중앙값의 95% 구간."""

    def __init__(self, voy, t0, b=B, hours=BLOCK_HOURS, seed=SEED):
        self.inv, bv = rs.block_ids(voy, t0, hours)
        self.w = rs.block_weights(bv, b, np.random.default_rng(seed))

    def median_ci(self, x, win):
        """x: 값 (n,). win: 값마다의 창 번호 (n,)."""
        x = np.asarray(x, dtype=float)
        if x.size < 2:
            return None
        order = np.argsort(x)
        cw = np.cumsum(self.w[:, self.inv[np.asarray(win)[order]]], axis=1)
        tot = cw[:, -1]
        ok = tot > 0
        idx = (cw[ok] >= 0.5 * tot[ok, None]).argmax(axis=1)
        return rs.interval(x[order][idx])


def dist(x, win=None, boot=None):
    """값 묶음의 개수, 중앙값, 90% 지점. boot가 있으면 중앙값의 블록 구간도 낸다."""
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return {"n": 0, "median": None, "p90": None}
    out = {"n": int(x.size), "median": float(np.median(x)), "p90": float(np.quantile(x, 0.9))}
    if boot is not None:
        out["medianCi"] = boot.median_ci(x, win)
    return out


def share(x):
    x = np.asarray(x)
    return {"n": int(x.size), "k": int(x.sum()), "rate": None if x.size == 0 else float(x.mean())}


def by_zone(zone, mask=None):
    m = np.ones(zone.size, dtype=bool) if mask is None else mask
    return {"all": m, **{z: m & (zone == z) for z in ZONES}}


def error_table(err, win, zone, mask, boot, ci_at=600, horizons=HORIZONS):
    """err: 시작점마다 (n, H). 해역마다 시작점마다 horizons의 분포. ci_at 때의 중앙값에만 블록 구간을 낸다."""
    out = {}
    for zname, m in by_zone(zone, mask).items():
        if not m.any():
            continue
        row = {}
        for name, e in err.items():
            row[name] = [dist(e[m, k], win[m], boot if h == ci_at else None) for k, h in enumerate(horizons)]
        out[zname] = {"windows": int(m.sum()), "policies": row}
    return out


def voyage_range(x, voy, mask, min_n=30):
    """항해마다의 중앙값 가운데 가장 작은 값과 큰 값(값이 min_n개 이상인 항해만)."""
    meds = [float(np.median(x[mask & (voy == v)])) for v in np.unique(voy[mask]) if (mask & (voy == v)).sum() >= min_n]
    if not meds:
        return None
    return {"min": float(min(meds)), "max": float(max(meds)), "voyages": len(meds)}


# --- 실행 ----------------------------------------------------------------------------------------------------

def collect(data_root, voyages=None, total=LENGTH + TAIL):
    """항해마다 창(탐지 구간 + 뒤)과 해역 종류를 모은다."""
    gs, vs, voy, t0, zone = [], [], [], [], []
    for voyage in (rp.VOYAGES if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, total, STRIDE)
        if not meta:
            continue
        gs.append(gps)
        vs.append(vel)
        voy += [voyage] * len(meta)
        t0 += [m["t0"] for m in meta]
        zone += [rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta]
    return np.concatenate(gs), np.concatenate(vs), np.array(voy), np.array(t0, dtype=float), np.array(zone)


def spoof(gps, start, ang, rates=RATES, cap=CAP):
    """창마다 속도마다 위조한 GNSS (N, M, L, 2)와 옮긴 거리 (N, M, L)."""
    tau = np.arange(gps.shape[1])[None, None, :] - start[:, :, None]
    mag = np.minimum(cap, np.asarray(rates)[None, :, None] * np.maximum(tau, 0))
    sdir = np.stack([np.sin(ang), np.cos(ang)], axis=-1)
    return gps[:, None] + mag[..., None] * sdir[:, :, None, :], mag


def _norm(d):
    return np.hypot(d[..., 0], d[..., 1])


def analyse(gps, vel, h, start, ang, rates=RATES, length=LENGTH, check=True):
    """창 묶음 하나를 돌린다. 반환값의 배열은 모두 창(과 속도) 순서다."""
    n, total = gps.shape[0], gps.shape[1]
    m = len(rates)
    hz = np.asarray(HORIZONS)
    spoofed, mag = spoof(gps, start, ang, rates)
    all_g = np.concatenate([gps, spoofed.reshape(-1, total, 2)])
    all_v = np.concatenate([vel, np.repeat(vel, m, axis=0)])
    truth = np.concatenate([gps, np.repeat(gps, m, axis=0)])
    all_h = np.concatenate([h, np.repeat(h, m)])
    tr = trace(all_g, all_v)
    cumv = np.cumsum(all_v, axis=1)
    rows = np.arange(all_g.shape[0])
    alarm = first_alarm(tr["g"][:, :length], all_h)
    out = {}

    # 1. 위조 없음, 정해 둔 때(탐지 구간의 마지막 스텝)에 넘어간다
    sub = {k: v[:n] for k, v in tr.items()}
    fixed = np.full(n, length - 1)
    pos, js = policy_positions(sub, cumv[:n], fixed)
    t_h = fixed[:, None] + hz[None, :]
    tru = gps[np.arange(n)[:, None], t_h]
    out["fixedErr"] = {k: _norm(p - tru) for k, p in pos.items()}
    # 4. 기준점의 나이와 새로 잡히는 시간 비율, 오경보가 쌓이는 모양
    last = np.maximum.accumulate(np.where(sub["fresh"], np.arange(total)[None, :], -1), axis=1)
    out["anchorAge"] = np.stack([t - last[:, t] for t in AGE_T], axis=1)
    out["freshShare"] = sub["fresh"][:, WARMUP + 1:].mean(axis=1)
    full = first_alarm(sub["g"], h)
    out["cleanAlarm"] = full
    # 오경보 앞의 변침과 변속(오경보가 없는 창은 정해 둔 때 앞)
    out["turn"], out["speed"] = manoeuvre(vel, np.where(alarm[:n] > 0, alarm[:n], fixed))

    # 2, 3. 실제 경보 뒤
    i_a = np.where(alarm > 0, alarm, 1)
    pos, js = policy_positions(tr, cumv, i_a)
    t_h = i_a[:, None] + hz[None, :]
    tru = truth[rows[:, None], t_h]
    obs = all_g[rows[:, None], t_h]
    out["alarm"] = alarm
    out["err"] = {k: _norm(p - tru) for k, p in pos.items()}
    out["gnssErr"] = _norm(obs - tru)
    out["start"] = {k: v for k, v in js.items()}
    k_re = [HORIZONS.index(t) for t in RETRUST_T]
    tol = detectors.BASE["reacq_tol"] + detectors.BASE["reacq_drift"] * np.asarray(RETRUST_T, dtype=float)
    out["retrust"] = {k: _norm(p[:, k_re] - obs[:, k_re]) <= tol[None, :] for k, p in pos.items()}
    out["match"] = True
    if check:
        sel = np.flatnonzero(alarm > 0)
        if sel.size:
            got, at = detector_positions(all_g[sel], all_v[sel], all_h[sel], t_h[sel])
            out["match"] = bool(np.array_equal(at, alarm[sel].astype(float))
                                and np.allclose(got, pos["anchor"][sel], atol=1e-6))
    return out


def _cat(parts, key, sub=None):
    if sub is None:
        return np.concatenate([p[key] for p in parts])
    return np.concatenate([p[key][sub] for p in parts])


def run(data_root, b=B, windows=None, rates=RATES, chunk=CHUNK, check=True, h_zone=None):
    t_start = time.perf_counter()
    gps, vel, voy, t0, zone = windows if windows is not None else collect(data_root)
    n, m = gps.shape[0], len(rates)
    h_zone = h_zone or zone_thresholds()
    h = np.array([h_zone[z] for z in zone])
    start, ang = rv.spoof_plan(n, list(rates), seed=1)
    parts = [analyse(gps[i:i + chunk], vel[i:i + chunk], h[i:i + chunk], start[i:i + chunk], ang[i:i + chunk],
                     rates, check=check) for i in range(0, n, chunk)]

    def rows_of(part_n, arr):
        """묶음 하나의 (위조 없음 n, 위조 n × m) 배열을 (n, 1 + m, ...)으로 바꾼다."""
        return np.concatenate([arr[:part_n, None], arr[part_n:].reshape((part_n, m) + arr.shape[1:])], axis=1)

    sizes = [p["fixedErr"]["anchor"].shape[0] for p in parts]
    alarm = np.concatenate([rows_of(k, p["alarm"]) for k, p in zip(sizes, parts)])              # (N, 1 + M)
    err = {name: np.concatenate([rows_of(k, p["err"][name]) for k, p in zip(sizes, parts)]) for name in POLICIES}
    gerr = np.concatenate([rows_of(k, p["gnssErr"]) for k, p in zip(sizes, parts)])
    st = {name: np.concatenate([rows_of(k, p["start"][name]) for k, p in zip(sizes, parts)]) for name in POLICIES}
    retrust = {name: np.concatenate([rows_of(k, p["retrust"][name]) for k, p in zip(sizes, parts)]) for name in POLICIES}
    fixed_err = {name: _cat(parts, "fixedErr", name) for name in POLICIES}
    age = _cat(parts, "anchorAge")
    fresh = _cat(parts, "freshShare")
    clean_alarm = _cat(parts, "cleanAlarm")
    man = (_cat(parts, "turn") > TURN_DEG) | (_cat(parts, "speed") > SPEED_MS)
    boot = Boot(voy, t0, b)
    win = np.arange(n)
    k600 = HORIZONS.index(600)

    res = {"schema": SCHEMA, "created": _now(), "length": LENGTH, "tail": TAIL, "stride": STRIDE, "rates": list(rates),
           "horizons": list(HORIZONS), "policies": list(POLICIES), "retrustT": list(RETRUST_T), "cap": CAP,
           "thresholds": h_zone, "bootstrap": b, "blockHours": BLOCK_HOURS,
           "manoeuvreRule": {"back": MAN_BACK, "turnDeg": TURN_DEG, "speedMs": SPEED_MS}, "eventGap": EVENT_GAP,
           "windows": {"all": int(n), **{z: int((zone == z).sum()) for z in ZONES}},
           "voyages": {str(v): int((voy == v).sum()) for v in np.unique(voy)},
           "matchesDetector": bool(all(p["match"] for p in parts))}

    # 1. 정해 둔 때
    res["fixed"] = error_table(fixed_err, win, zone, None, boot)
    for zname, zm in by_zone(zone).items():
        if zm.any():
            res["fixed"][zname]["voyageRange600"] = {name: voyage_range(fixed_err[name][:, k600], voy, zm)
                                                     for name in POLICIES}

    # 2. 오경보 뒤
    fa = alarm[:, 0] > 0
    res["falseAlarm"] = error_table({k: v[:, 0] for k, v in err.items()}, win, zone, fa, boot)
    for zname, zm in by_zone(zone).items():
        if zname in res["falseAlarm"]:
            cell = res["falseAlarm"][zname]
            cell["rate"] = share(fa[zm])
            cell["alarmTime"] = dist(alarm[zm & fa, 0])
            cell["fixedSameWindows"] = {name: [dist(fixed_err[name][zm & fa, k]) for k in range(len(HORIZONS))]
                                        for name in POLICIES}
            cell["age"] = {name: dist((alarm[:, 0] - st[name][:, 0])[zm & fa]) for name in POLICIES}
            cell["manoeuvre"] = {"falseAlarm": share(man[zm & fa]), "others": share(man[zm & ~fa]),
                                 "err600": {name: {"with": dist(err[name][zm & fa & man, 0, k600]),
                                                   "without": dist(err[name][zm & fa & ~man, 0, k600])}
                                            for name in POLICIES}}
            cell["events"] = sum(events((t0 + alarm[:, 0])[zm & fa & (voy == v)]) for v in np.unique(voy[zm & fa]))
            cell["byVoyage"] = {str(v): [int((zm & fa & (voy == v)).sum()), int((zm & (voy == v)).sum())]
                                for v in np.unique(voy[zm])}

    # 3. 위조를 잡은 뒤
    res["spoof"] = []
    for j, rate in enumerate(rates):
        a = alarm[:, 1 + j]
        hit = (a > 0) & (a >= start[:, j])
        early = (a > 0) & (a < start[:, j])
        entry = {"rate": rate, "zones": {}}
        for zname, zm in by_zone(zone).items():
            sel = zm & hit
            if not zm.any():
                continue
            cell = {"windows": int(zm.sum()), "detect": share(hit[zm]), "preOnset": share(early[zm]),
                    "delay": dist((a - start[:, j])[sel]), "gnss": [dist(gerr[sel, 1 + j, k]) for k in range(len(HORIZONS))],
                    "policies": {}}
            for name in POLICIES:
                e = err[name][sel, 1 + j]
                cell["policies"][name] = {
                    "err": [dist(e[:, k], win[sel], boot if HORIZONS[k] == 600 else None) for k in range(len(HORIZONS))],
                    "better": [share(e[:, k] < gerr[sel, 1 + j, k]) for k in range(len(HORIZONS))],
                    "cleanStart": share(st[name][sel, 1 + j] < start[sel, j]),
                    "age": dist((a - st[name][:, 1 + j])[sel]),
                    "retrust": [share(retrust[name][sel, 1 + j, k]) for k in range(len(RETRUST_T))]}
            entry["zones"][zname] = cell
        res["spoof"].append(entry)

    # 4. 기준점의 나이, 5. 오경보가 쌓이는 모양과 돌아가기 검사
    res["anchor"] = {}
    res["alarmByTime"] = {}
    res["retrustFalse"] = {}
    for zname, zm in by_zone(zone).items():
        if not zm.any():
            continue
        res["anchor"][zname] = {"ageAt": [int(t) for t in AGE_T], "age": [dist(age[zm, k]) for k in range(len(AGE_T))],
                                "old": [share(age[zm, k] >= 0.9 * (t - WARMUP)) for k, t in enumerate(AGE_T)],
                                "freshShare": dist(100.0 * fresh[zm])}
        ca = clean_alarm[zm]
        sh = [share((ca >= 0) & (ca <= t)) for t in AGE_T]
        # 워밍업 뒤의 시간으로 나눈 경보 사이의 평균 시간(h). 경보가 고르게 난다고 볼 때의 어림값이다
        gap = None if not sh[-1]["k"] or sh[-1]["rate"] >= 1 else float((AGE_T[-1] - WARMUP) / (-np.log1p(-sh[-1]["rate"])) / 3600.0)
        res["alarmByTime"][zname] = {"by": [int(t) + 1 for t in AGE_T], "share": sh, "hoursBetween": gap}
        sel = zm & fa
        res["retrustFalse"][zname] = {name: [share(retrust[name][sel, 0, k]) for k in range(len(RETRUST_T))]
                                      for name in POLICIES}
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

PLAB = {"anchor": "지금의 기준점", "anchorDet": "탐지 누적이 0이던 때", "back300": "경보 300 s 전",
        "back120": "경보 120 s 전", "alarm": "경보 바로 앞", "alarmNoCur": "경보 바로 앞, 조류 없이"}
ZLAB = {"all": "전체", **rp.ZONE_NAMES}


def _m(d):
    return "" if not d or d.get("median") is None else f"{numfmt.fixed(d['median'], 0)} ({numfmt.fixed(d['p90'], 0)})"


def _ci(d):
    c = (d or {}).get("medianCi")
    return "" if not c or c[0] is None else f"{numfmt.fixed(c[0], 0)}~{numfmt.fixed(c[1], 0)}"


def _pc(s):
    return "" if not s or s.get("rate") is None else numfmt.prop(s) + "%"   # 횟수(k, n)에서 셈한다


def _pcn(s):
    return "" if not s or s.get("rate") is None else f"{numfmt.prop(s)}% ({s['k']} / {s['n']})"


def _hl(h):
    return "경보 때" if h == 0 else f"{h // 60}분" if h % 60 == 0 else f"{h} s"


def report_md(res):
    hz = res["horizons"]
    k600 = hz.index(600)
    nz = [h for h in hz if h > 0]
    out = ["# 경보 뒤 대응(실측 항해)", "",
           f"창 {res['windows']['all']:,}개(탐지 구간 {res['length']} s, 그 뒤 {res['tail']} s, {res['stride']} s마다). "
           + ", ".join(f"{ZLAB[z]} {res['windows'][z]:,}" for z in ZONES) + "개다.",
           "CUSUM 임계값은 " + ", ".join(f"{ZLAB[z]} {numfmt.fixed(res['thresholds'][z], 2)}" for z in ZONES) + "이다.",
           f"계산한 기준점 위치가 실제 탐지기의 값과 {'같다' if res['matchesDetector'] else '다르다'}.",
           "칸은 위치 오차의 중앙값(90% 지점)이고 단위는 m다.", ""]

    out += ["## 1. 정해 둔 때에 추측항법으로 넘어갈 때", "",
            f"위조가 없는 창에서 탐지 구간이 끝날 때({res['length']} s) 넘어간다. 경보와 상관없다.", "",
            "| 해역 | 시작점 | 창 | " + " | ".join(_hl(h) + " 뒤" for h in nz) + " | 10분 중앙값의 블록 구간 | 항해마다의 10분 중앙값 |",
            "|---|---|---:|" + "---:|" * (len(nz) + 2)]
    for z, cell in res["fixed"].items():
        for name in res["policies"]:
            row = cell["policies"][name]
            vr = (cell.get("voyageRange600") or {}).get(name)
            out.append(f"| {ZLAB[z]} | {PLAB[name]} | {cell['windows']:,} | "
                       + " | ".join(_m(row[hz.index(h)]) for h in nz)
                       + f" | {_ci(row[k600])} | " + ("" if not vr else f"{numfmt.fixed(vr['min'], 0)}~{numfmt.fixed(vr['max'], 0)} ({vr['voyages']})") + " |")
    out.append("")

    out += ["## 2. 오경보 뒤", "",
            "위조가 없는 창에서 탐지 구간 안에 경보가 난 경우다. 마지막 칸은 같은 창에서 정해 둔 때에 넘어갔을 때의 값이다.", "",
            "| 해역 | 오경보 | 시작점 | 시작점의 나이(s) | " + " | ".join(_hl(h) + (" 뒤" if h else "") for h in hz)
            + " | 10분 중앙값의 블록 구간 | 정해 둔 때, 10분 뒤 |",
            "|---|---:|---|---:|" + "---:|" * (len(hz) + 2)]
    for z, cell in res["falseAlarm"].items():
        for name in res["policies"]:
            row = cell["policies"][name]
            out.append(f"| {ZLAB[z]} | {_pcn(cell['rate'])} | {PLAB[name]} | {_m(cell['age'][name])} | "
                       + " | ".join(_m(d) for d in row) + f" | {_ci(row[k600])} | {_m(cell['fixedSameWindows'][name][k600])} |")
    mr = res["manoeuvreRule"]
    out += ["", f"오경보 앞 {mr['back']} s에 침로가 {mr['turnDeg']:g}도 넘게 바뀌었거나 속력이 {mr['speedMs']:g} m/s 넘게 바뀐 창의 비율이다. "
            "뒤의 두 칸은 그런 오경보와 아닌 오경보의 10분 뒤 오차다(지금의 기준점 / 경보 바로 앞).", "",
            "| 해역 | 오경보 사건 | 오경보 가운데 | 나머지 창 가운데 | 변침이나 변속 뒤의 오경보 | 그 밖의 오경보 |", "|---|---:|---:|---:|---:|---:|"]
    for z, cell in res["falseAlarm"].items():
        mn = cell["manoeuvre"]
        e = mn["err600"]
        out.append(f"| {ZLAB[z]} | {cell['events']} | {_pcn(mn['falseAlarm'])} | {_pcn(mn['others'])} | "
                   f"{_m(e['anchor']['with'])} / {_m(e['alarm']['with'])} | {_m(e['anchor']['without'])} / {_m(e['alarm']['without'])} |")
    out += ["", "항해마다의 오경보(오경보 창 / 창)다.", "", "| 항해 | 오경보 |", "|---|---:|"]
    for v, (k, n_v) in res["falseAlarm"]["all"]["byVoyage"].items():
        out.append(f"| {v} | {k} / {n_v} |")
    out.append("")

    out += ["## 3. 위조를 잡은 뒤", "",
            f"위조는 {numfmt.fixed(res['cap'], 0)} m에서 멈춘다. \"GNSS를 계속 씀\"은 위조가 옮긴 거리다. "
            "\"GNSS보다 나음\"은 추측항법의 오차가 그보다 작은 경보의 비율이다.", ""]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            if not cell["detect"]["k"]:
                continue
            out += [f"### {entry['rate']:g} m/s, {ZLAB[z]}", "",
                    f"창 {cell['windows']:,}개 가운데 {_pcn(cell['detect'])}에서 위조 시작 뒤에 경보가 났다. "
                    f"시작 전에 난 경보는 {cell['preOnset']['k']}개다. 지연의 중앙값은 {numfmt.fixed(cell['delay']['median'], 0)} s"
                    f"(90% 지점 {numfmt.fixed(cell['delay']['p90'], 0)} s)다.", "",
                    "| 시작점 | 위조 전의 시작점 | 나이(s) | " + " | ".join(_hl(h) + (" 뒤" if h else "") for h in hz)
                    + " | 10분 중앙값의 블록 구간 | GNSS보다 나음(" + ", ".join(_hl(h) for h in hz) + ") |",
                    "|---|---:|---:|" + "---:|" * (len(hz) + 2),
                    "| GNSS를 계속 씀 | | | " + " | ".join(_m(d) for d in cell["gnss"]) + " | | |"]
            for name in res["policies"]:
                p = cell["policies"][name]
                out.append(f"| {PLAB[name]} | {_pc(p['cleanStart'])} | {_m(p['age'])} | " + " | ".join(_m(d) for d in p["err"])
                           + f" | {_ci(p['err'][k600])} | " + ", ".join(_pc(s) for s in p["better"]) + " |")
            out.append("")

    out += ["## 4. 기준점의 나이", "",
            "위조가 없는 창에서 탐지기를 계속 돌렸을 때다. \"오래됨\"은 나이가 워밍업 뒤로 지난 시간의 90% 이상인 창의 비율이다.", "",
            "| 해역 | 창 | " + " | ".join(f"{t + 1} s에서 나이(s) | 오래됨" for t in res["anchor"]["all"]["ageAt"])
            + " | 기준점을 새로 잡는 시간의 비율(창 중앙값) |",
            "|---|---:|" + "---:|---:|" * len(res["anchor"]["all"]["ageAt"]) + "---:|"]
    for z, cell in res["anchor"].items():
        out.append(f"| {ZLAB[z]} | {res['windows'][z]:,} | "
                   + " | ".join(f"{_m(a)} | {_pc(o)}" for a, o in zip(cell["age"], cell["old"]))
                   + f" | {numfmt.fixed(cell['freshShare']['median'], 1)}% |")
    out.append("")

    out += ["## 5. 오경보가 쌓이는 모양", "",
            "위조가 없는 창에서 그때까지 경보가 한 번이라도 난 창의 비율이다. 탐지기는 다시 시작하지 않는다.", "",
            "| 해역 | " + " | ".join(f"{t} s까지" for t in res["alarmByTime"]["all"]["by"]) + " | 경보 사이의 시간(어림, h) |",
            "|---|" + "---:|" * (len(res["alarmByTime"]["all"]["by"]) + 1)]
    for z, cell in res["alarmByTime"].items():
        out.append(f"| {ZLAB[z]} | " + " | ".join(_pcn(s) for s in cell["share"])
                   + f" | {'' if cell['hoursBetween'] is None else numfmt.fixed(cell['hoursBetween'], 1)} |")
    out.append("")

    out += ["## 6. GNSS로 돌아가기", "",
            "경보 뒤 T초에 GNSS와 추측항법의 차가 30 + 0.25 T m 안이면 GNSS를 다시 믿는다고 할 때, 다시 믿게 되는 경보의 비율이다. "
            "오경보에서는 높을수록 좋고, 위조에서는 낮을수록 좋다.", "",
            "| 경우 | 해역 | 시작점 | " + " | ".join(_hl(t) + " 뒤" for t in res["retrustT"]) + " |",
            "|---|---|---|" + "---:|" * len(res["retrustT"])]
    for z, cell in res["retrustFalse"].items():
        for name in ("anchor", "back300", "alarm"):
            out.append(f"| 오경보 | {ZLAB[z]} | {PLAB[name]} | " + " | ".join(_pcn(s) for s in cell[name]) + " |")
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            if not cell["detect"]["k"]:
                continue
            for name in ("anchor", "back300", "alarm"):
                out.append(f"| 위조 {entry['rate']:g} m/s | {ZLAB[z]} | {PLAB[name]} | "
                           + " | ".join(_pcn(s) for s in cell["policies"][name]["retrust"]) + " |")
    out.append("")
    return "\n".join(out)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="post_alarm", description="경보 뒤 대응을 실측 항해로 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "post_alarm.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 post_alarm.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
