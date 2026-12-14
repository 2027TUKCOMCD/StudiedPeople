#!/usr/bin/env python3
"""변침과 변속 구간을 따로 다루는 규칙을 실측 항해로 잰다(docs/real-data.md §15).

§14에서 오경보 116건 가운데 100건이 변침이나 변속이 있는 창에서 났고, 좌표를 바꿔도 그 오경보는 남았다. 변침과 변속은
자이로와 속력계만으로 알 수 있고 그 둘은 GNSS와 독립이다. 그래서 그 구간에서 탐지기를 쉬게 하면 오경보가 준다.
대가는 그 구간의 사각지대다. 공격자는 배가 도는 것을 밖에서 볼 수 있다. 묻는 것은 넷이다.

1. 변침 구간은 시간의 얼마를 차지하는가(탐지기가 쉬는 몫).
2. 그 구간에서 누적을 멈추거나, 구간이 끝날 때 탐지기를 다시 시작하면 오경보가 얼마나 주는가.
3. 아무 때나 시작하는 위조의 탐지율은 얼마나 주는가. 오경보 수를 맞추고 견주면 어떤가.
4. 변침 구간에 맞춰 시작하는 위조는 얼마나 잡히는가.

값은 결과를 보기 전에 정했다.

- 창, 탐지기, 임계값, 아무 때나 시작하는 위조는 §14와 같다(540 s 창, CUSUM, 해역 종류로 고른 값과 random 값,
  일정 속도 0.3, 0.5, 0.8, 1.0 m/s, 시작 60~240 s, 300 m에서 멈춤).
- 변침 표시: 지난 W초 동안 자이로 침로의 폭이 기준을 넘거나 속력계 속력의 폭이 기준을 넘으면 켠다. GNSS는 보지 않는다.
  창보다 앞선 기록도 본다. 기준은 §13, §14와 같은 값(20도, 1 m/s)과 그 절반(10도, 0.5 m/s)이고, W는 300 s와 120 s다.
- 규칙:
  - hold: 표시가 켜진 스텝에는 누적을 더하지 않는다. 기준 조류는 계속 따라간다.
  - reset: hold와 같고, 표시가 꺼지는 스텝에 탐지기를 다시 시작한다. 60 s 워밍업 끝에 하는 것과 같은 일이다
    (기준 조류와 위치 추정을 항법 필터의 값으로 맞추고 누적을 0으로 둔다).
- 견주는 것은 지금의 탐지기(earth)와 규칙 둘 × W 둘 × 기준 둘이다. 이름은 hold300, reset300, hold120, reset120이고
  절반 기준은 끝에 s를 붙인다. 먼저 볼 것은 §13의 기준을 그대로 옮긴 hold300과 reset300이다.
- 변침에 맞춘 위조: 창의 60~240 s에서 표시가 처음 켜져 있는 스텝에 시작한다(표시마다 따로). 그런 스텝이 없는 창은
  뺀다. 방향과 속도는 아무 때나 시작하는 위조와 같다. 같은 창에서 위조 없이 그 스텝 뒤에 난 경보도 함께 센다.
- 오경보를 맞춘 비교와 구간은 §14와 같다(해역마다 earth의 오경보 수에 맞춘 임계값, 항해 안의 6시간 블록 재표집
  1,000번, 맞춘 비교는 재표집마다 임계값을 다시 고른다). 변침에 맞춘 위조의 맞춘 비교는 그 임계값을 그대로 쓴 점
  추정만 낸다.

첫 실행 뒤에 더한 것은 하나다. 오경보를 맞춘 비교는 같은 창에서 임계값을 고른다. 그래서 다른 항해로 고른
임계값으로도 센다. 항해를 하나씩 빼고, 같은 해역의 나머지 항해에서 지금의 탐지기와 같은 오경보율이 나오는 값을 그
항해에 쓴다(견주는 것마다 따로 고른다). 이 구간은 임계값을 고정한 채 잰다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/manoeuvre_gate.py -o ../results/manoeuvre-gate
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
import post_alarm as pa  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.manoeuvre-gate/1"
LENGTH = fs.LENGTH
STRIDE = fs.STRIDE
RATES = fs.RATES
CRITERIA = {"": (fs.TURN_DEG, fs.SPEED_MS), "s": (fs.TURN_DEG / 2.0, fs.SPEED_MS / 2.0)}   # 침로 폭(도), 속력 폭(m/s)
SPANS = (300, 120)             # s, 표시가 돌아보는 길이 W
ACTIONS = ("hold", "reset")
FLAGS = tuple(f"{w}{c}" for c in CRITERIA for w in SPANS)          # "300", "120", "300s", "120s"
VARIANTS = ("earth",) + tuple(a + f for f in FLAGS for a in ACTIONS)
PRIMARY = ("hold300", "reset300")
TIMED = tuple(int(x) for x in rv.SPOOF_T0)                         # 변침에 맞춘 위조가 시작할 수 있는 스텝 범위
SETS = fs.SETS
ZONES = fs.ZONES
WARMUP = detectors.BASE["warmup"]


# --- 변침 표시 ----------------------------------------------------------------------------------------------

def rolling_max(x, w):
    """자기를 포함해 뒤로 w개의 최댓값. 앞쪽은 있는 만큼만 본다. nan은 건너뛰고, 볼 값이 없으면 -inf다."""
    x = np.asarray(x, dtype=float)
    n = x.size
    if n == 0:
        return x.copy()
    y = np.where(np.isfinite(x), x, -np.inf)
    z = np.concatenate([y, np.full((-n) % w, -np.inf)]).reshape(-1, w)
    pre = np.maximum.accumulate(z, axis=1).ravel()[:n]                 # 블록 첫 칸부터 자기까지
    suf = np.maximum.accumulate(z[:, ::-1], axis=1)[:, ::-1].ravel()   # 자기부터 블록 끝 칸까지
    lo = np.arange(n) - w + 1
    out = pre.copy()
    ok = lo >= 0
    out[ok] = np.maximum(suf[lo[ok]], pre[ok])
    return out


def trailing_range(x, w):
    """자기를 포함해 뒤로 w개의 폭(최댓값 - 최솟값). 볼 값이 없으면 0이다."""
    hi, lo = rolling_max(x, w), -rolling_max(-np.asarray(x, dtype=float), w)
    return np.where(np.isfinite(hi) & np.isfinite(lo), hi - lo, 0.0)


def track_flags(track, criteria=None, spans=SPANS):
    """항해 전체를 1 s 격자에 놓고 변침 표시를 만든다. 반환: (격자 첫 시각, 이름 → bool 배열).

    기록이 빈 초는 건너뛴다. 침로는 값이 있는 표본끼리 이어서(unwrap) 폭을 잰다.
    """
    criteria = CRITERIA if criteria is None else criteria
    t, hdg, stw = track["t"], track["hdg"], track["stw"]
    k = np.rint(t - t[0]).astype(int)
    n = int(k[-1]) + 1
    h, s = np.full(n, np.nan), np.full(n, np.nan)
    okh = np.isfinite(hdg)
    h[k[okh]] = np.unwrap(hdg[okh], period=360.0)
    s[k] = stw
    out = {}
    for w in spans:
        turn, speed = trailing_range(h, w + 1), trailing_range(s, w + 1)
        for c, (deg, ms) in criteria.items():
            out[f"{w}{c}"] = (turn > deg) | (speed > ms)
    return float(t[0]), out


def timed_onset(flag, lo=TIMED[0], hi=TIMED[1]):
    """창마다 lo~hi 스텝에서 표시가 처음 켜져 있는 스텝. 반환: (스텝, 그런 스텝이 있는지)."""
    part = flag[:, lo:hi + 1]
    return lo + part.argmax(axis=1), part.any(axis=1)


# --- 탐지기 기록 -------------------------------------------------------------------------------------------

def trace_gated(gps, vel, flag=None, action=None, chunk=fs.CHUNK):
    """탐지기를 임계값 없이 돌려 스텝마다의 누적 g를 모은다. flag: (R, L) bool, action: hold 또는 reset.

    hold는 워밍업이 끝난 뒤 표시가 켜진 스텝의 누적을 직전 값으로 되돌린다. reset은 거기에 더해, 표시가 꺼지는 스텝에
    워밍업 끝의 초기화(detectors.Detector.update의 step == warmup 가지)를 다시 한다.
    """
    r, length = gps.shape[0], gps.shape[1]
    out = np.zeros((r, length), dtype=np.float32)
    gain = detectors.BASE["gain"]
    for s in range(0, r, chunk):
        g, v = gps[s:s + chunk], vel[s:s + chunk]
        f = None if flag is None or action is None else flag[s:s + chunk]
        det = detectors.Detector(g.shape[0], "cusum", True, cusum_h=np.inf, dt=1.0)
        for i in range(length):
            if f is not None and action == "reset" and i > WARMUP:
                fall = f[:, i - 1] & ~f[:, i]
                if fall.any():
                    det.c_slow[fall] = det.nav_cur[fall]
                    det.est[fall] = det.nav_pos[fall] - (1.0 - gain) / gain * det.nav_cur[fall] * det.dt
                    det.g[fall] = 0.0
            prev = det.g.copy()
            det.update(float(i), g[:, i], v[:, i])
            if f is not None and i >= WARMUP:
                held = f[:, i]
                det.g[held] = prev[held]
            out[s:s + chunk, i] = det.g
    return out


def traces(gps, vel, flags, start, ang, rates=RATES, chunk=fs.CHUNK, cap=fs.CAP):
    """견주는 것마다의 누적. 반환: 이름 → (1 + M, N, L). 첫 줄은 위조 없는 실행이다."""
    out = {v: [] for v in VARIANTS}
    for m in range(len(rates) + 1):
        x = gps if m == 0 else fs.spoofed(gps, start[:, m - 1], ang[:, m - 1], rates[m - 1], cap)
        out["earth"].append(trace_gated(x, vel, chunk=chunk))
        for f in FLAGS:
            for a in ACTIONS:
                out[a + f].append(trace_gated(x, vel, flags[f], a, chunk))
    return {v: np.stack(x) for v, x in out.items()}


# --- 요약 ----------------------------------------------------------------------------------------------------

def gate_share(flags, zone):
    """표시마다 해역마다, 워밍업 뒤 표시가 켜진 시간의 몫과 그런 스텝이 있는 창의 비율."""
    masks = pa.by_zone(zone)
    out = {}
    for f in FLAGS:
        on = flags[f][:, WARMUP:]
        elig = timed_onset(flags[f])[1]
        out[f] = {z: {"time": None if not m.any() else float(on[m].mean()),
                      "any": fs.share(on.any(axis=1), m), "timed": fs.share(elig, m)}
                  for z, m in masks.items() if m.any()}
    return out


def matched_thresholds(g, zone, h):
    """해역마다 earth의 오경보 수에 맞춘 임계값. g: 이름 → 위조 없는 누적 (N, L). 반환: 이름 → (N,)."""
    masks = pa.by_zone(zone)
    stat = {v: x.max(axis=1) for v, x in g.items()}
    out = {v: np.array(h, dtype=float) for v in g}
    for z in ZONES:
        mz = masks[z]
        if not mz.any():
            continue
        k0 = int((stat["earth"][mz] > h[mz]).sum())
        for v in g:
            out[v][mz] = fs.matched_threshold(stat[v][mz], k0)
    return out


def loo_thresholds(stat, zone, voy, rate):
    """창마다, 같은 해역의 다른 항해들에서 오경보율 rate[해역]이 나오는 임계값. 다른 항해가 없으면 inf다."""
    h = np.full(stat.size, np.inf)
    for z in ZONES:
        mz = zone == z
        for v in np.unique(voy[mz]):
            other = mz & (voy != v)
            if other.any():
                h[mz & (voy == v)] = fs.matched_threshold(stat[other], int(round(rate[z] * other.sum())))
    return h


def loo_summary(g, zone, voy, start, h, boot, rates):
    """다른 항해로 고른 임계값의 오경보와 탐지율. 목표 오경보율은 해역마다 earth가 임계값 h에서 낸 값이다.

    반환: (해역 → 이름 → {fa, voyageRange, detect}, 이름 → 창마다의 임계값).
    """
    masks = pa.by_zone(zone)
    stat = {v: x[0].max(axis=1) for v, x in g.items()}
    rate = {z: float((stat["earth"][masks[z]] > h[masks[z]]).mean()) if masks[z].any() else 0.0 for z in ZONES}
    hl = {v: loo_thresholds(stat[v], zone, voy, rate) for v in g}
    fa = {v: stat[v] > hl[v] for v in g}
    det = {v: [fs.detected(g[v][m + 1], hl[v], start[:, m])[0] for m in range(len(rates))] for v in g}
    out = {}
    for zname, mz in masks.items():
        if not mz.any():
            continue
        out[zname] = {v: {"fa": fs.share(fa[v], mz, boot, None if v == "earth" else fa["earth"]),
                          "voyageRange": fs.voyage_range(fa[v], voy, mz),
                          "detect": [fs.share(det[v][m], mz, boot, None if v == "earth" else det["earth"][m])
                                     for m in range(len(rates))]}
                      for v in g}
    return out, hl


def timed_attack(gps, vel, flags, ang, g0, zone, hs, boot, rates=RATES, chunk=fs.CHUNK, cap=fs.CAP, hl=None):
    """표시가 켜진 스텝에 시작하는 위조. g0: 이름 → 위조 없는 누적 (N, L). hs: 묶음 이름 → 창마다의 임계값.

    hl(이름 → 창마다의 임계값)이 있으면 zone 묶음에 다른 항해로 고른 임계값의 결과(loo)를 더한다.
    반환: 묶음 → 해역 → 표시 → {windows, variants: {earth, hold, reset}}.
    """
    n = gps.shape[0]
    masks = pa.by_zone(zone)
    hm = {name: matched_thresholds(g0, zone, h) for name, h in hs.items()}
    out = {name: {z: {} for z, m in masks.items() if m.any()} for name in hs}
    for f in FLAGS:
        onset, elig = timed_onset(flags[f])
        idx = np.flatnonzero(elig)
        names = {"earth": "earth", "hold": "hold" + f, "reset": "reset" + f}
        pre = {k: np.full((len(rates) + 1, n), np.inf) for k in names}
        post = {k: np.full((len(rates) + 1, n), -np.inf) for k in names}
        if idx.size:
            for k, v in names.items():
                pre[k][0, idx], post[k][0, idx] = fs.split_max(g0[v][idx], onset[idx])
            for m, rate in enumerate(rates):
                x = fs.spoofed(gps[idx], onset[idx], ang[idx, m], rate, cap)
                for k in names:
                    gg = trace_gated(x, vel[idx], None if k == "earth" else flags[f][idx], None if k == "earth" else k, chunk)
                    pre[k][m + 1, idx], post[k][m + 1, idx] = fs.split_max(gg, onset[idx])
        for name, h in hs.items():
            for z, mz in masks.items():
                mm = mz & elig
                if not mz.any():
                    continue
                row = {"windows": int(mm.sum()), "variants": {}}
                hit0 = None
                for k, v in names.items():
                    hit = (pre[k] <= h) & (post[k] > h)
                    hv = hm[name][v]
                    mhit = (pre[k] <= hv) & (post[k] > hv)
                    if k == "earth":
                        hit0 = hit
                    row["variants"][k] = {
                        "benign": fs.share(hit[0], mm, boot, None if k == "earth" else hit0[0]),
                        "detect": [fs.share(hit[m + 1], mm, boot, None if k == "earth" else hit0[m + 1])
                                   for m in range(len(rates))],
                        "matchedBenign": fs.share(mhit[0], mm),
                        "matched": [fs.share(mhit[m + 1], mm) for m in range(len(rates))]}
                    if hl is not None and name == "zone":
                        lhit = (pre[k] <= hl[v]) & (post[k] > hl[v])
                        row["variants"][k]["looBenign"] = fs.share(lhit[0], mm)
                        row["variants"][k]["loo"] = [fs.share(lhit[m + 1], mm) for m in range(len(rates))]
                out[name][z][f] = row
    return out


def collect(data_root, voyages=None):
    """항해마다 창, 해역 종류, 창의 스텝마다의 변침 표시를 모은다."""
    gs, vs, voy, t0, zone = [], [], [], [], []
    flags = {f: [] for f in FLAGS}
    for voyage in (rp.VOYAGES if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, LENGTH, STRIDE)
        if not meta:
            continue
        track = rv.load_track(os.path.join(data_root, f"ncei-{voyage}", "track.csv"))
        first, fl = track_flags(track)
        w_t0 = np.array([m["t0"] for m in meta], dtype=float)
        idx = np.rint(w_t0 - first).astype(int)[:, None] + np.arange(LENGTH)[None, :]
        for f in FLAGS:
            flags[f].append(fl[f][idx])
        gs.append(gps)
        vs.append(vel)
        voy += [voyage] * len(meta)
        t0 += list(w_t0)
        zone += [rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta]
    return (np.concatenate(gs), np.concatenate(vs), np.array(voy), np.array(t0, dtype=float), np.array(zone),
            {f: np.concatenate(v) for f, v in flags.items()})


def run(data_root, b=fs.B, data=None, rates=RATES, chunk=fs.CHUNK, h_zone=None, h_random=None):
    t_start = time.perf_counter()
    gps, vel, voy, t0, zone, flags = data if data is not None else collect(data_root)
    n = gps.shape[0]
    h_zone = h_zone or pa.zone_thresholds()
    if h_random is None:
        h_random = float(detectors.thresholds_for("cusum", params=detectors.params_for(None, profile="random"))[1])
    start, ang = rv.spoof_plan(n, list(rates), seed=1)
    start = start.astype(int)
    g = traces(gps, vel, flags, start, ang, rates, chunk)
    turn, speed = fs.swing(vel)
    man = (turn > fs.TURN_DEG) | (speed > fs.SPEED_MS)
    man_after = np.zeros((n, len(rates)), dtype=bool)
    for m in range(len(rates)):
        tt, ss = fs.swing(vel, start[:, m])
        man_after[:, m] = (tt > fs.TURN_DEG) | (ss > fs.SPEED_MS)
    boot = fs.RateBoot(voy, t0, b)
    hs = {"zone": np.array([h_zone[z] for z in zone]), "random": np.full(n, h_random)}
    masks = pa.by_zone(zone)
    loo, hl = loo_summary(g, zone, voy, start, hs["zone"], boot, rates)
    res = {"schema": SCHEMA, "created": fs._now(), "length": LENGTH, "stride": STRIDE, "rates": list(rates),
           "criteria": {k or "base": list(v) for k, v in CRITERIA.items()}, "spans": list(SPANS),
           "variants": list(VARIANTS), "primary": list(PRIMARY), "flags": list(FLAGS), "timedRange": list(TIMED),
           "manoeuvreRule": {"turnDeg": fs.TURN_DEG, "speedMs": fs.SPEED_MS}, "cap": fs.CAP, "bootstrap": b,
           "blockHours": fs.BLOCK_HOURS, "thresholds": {"zone": {z: round(v, 2) for z, v in h_zone.items()},
                                                        "random": round(h_random, 2)},
           "windows": {z: int(m.sum()) for z, m in masks.items()},
           "voyages": {str(v): int((voy == v).sum()) for v in np.unique(voy)},
           "manoeuvreWindows": {z: fs.share(man, m) for z, m in masks.items()},
           "gate": gate_share(flags, zone),
           "sets": {name: fs.summarise(g, zone, voy, start, h, man, man_after, boot, rates, variants=VARIANTS)
                    for name, h in hs.items()},
           "loo": loo,
           "timed": timed_attack(gps, vel, flags, ang, {v: x[0] for v, x in g.items()}, zone, hs, boot, rates, chunk,
                                 hl=hl)}
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

ZN = fs.ZN
SN = {"zone": "해역 종류로 고른 임계값", "random": "모든 해역에 random 임계값"}
AN = {"earth": "지금의 탐지기", "hold": "누적을 멈춤", "reset": "멈추고 다시 시작"}


def flag_name(f, res):
    base, half = res["criteria"]["base"], res["criteria"]["s"]
    deg, ms = half if f.endswith("s") else base
    return f"{deg:g}도, {ms:g} m/s, {f.rstrip('s')} s"


def variant_name(v, res):
    if v == "earth":
        return AN["earth"]
    a = "hold" if v.startswith("hold") else "reset"
    return f"{AN[a]} ({flag_name(v[len(a):], res)})"


def report_md(res):
    rates = res["rates"]
    i3 = rates.index(0.3) if 0.3 in rates else 0
    i5 = rates.index(0.5) if 0.5 in rates else 0
    pc, pcn, ci = fs._pc, fs._pcn, fs._ci
    L = ["# 변침과 변속 구간을 따로 다루는 규칙\n",
         f"- 만든 때: {res['created']} ({res['seconds']:.0f} s)",
         f"- 창: {res['length']} s, {res['stride']} s마다. " + ", ".join(f"{ZN[z]} {n}개" for z, n in res["windows"].items()),
         f"- 임계값: 해역 종류로 고른 값 {res['thresholds']['zone']}, random 값 {res['thresholds']['random']}",
         f"- 변침 표시의 기준: {res['criteria']}, 돌아보는 길이 {res['spans']} s",
         f"- 변침에 맞춘 위조가 시작하는 범위: {res['timedRange'][0]}~{res['timedRange'][1]} s\n",
         "## 1. 변침 표시가 켜진 몫\n",
         "워밍업(60 s) 뒤의 스텝에서 잰다. 마지막 칸은 60~240 s에 표시가 켜진 창이고, 변침에 맞춘 위조는 그 창에서 잰다.\n",
         "| 해역 | 표시 | 시간의 몫 | 표시가 켜진 적이 있는 창 | 60~240 s에 켜진 창 |", "|---|---|---:|---:|---:|"]
    for z in ("all",) + ZONES:
        for f in res["flags"]:
            x = res["gate"][f].get(z)
            if x:
                L.append(f"| {ZN[z]} | {flag_name(f, res)} | {numfmt.pct(x['time'], 1)}% | {pcn(x['any'])} | {pcn(x['timed'])} |")
    L.append("")
    num = 2
    for name in SETS:
        rows = res["sets"][name]
        zs = [z for z in ("all",) + ZONES if z in rows]
        L.append(f"## {num}. 오경보: {SN[name]}\n")
        L.append("| 해역 | 견주는 것 | 오경보 | 95% 구간 | 지금과의 차(점) | 변침이나 변속이 있는 창 | 나머지 창 | 항해별 폭 |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|")
        for z in zs:
            for v in res["variants"]:
                it = rows[z]["variants"][v]
                vr = it.get("voyageRange")
                span = "" if not vr else f"{numfmt.pct(vr['min'], 1)}~{numfmt.pct(vr['max'], 1)}%"
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | {pcn(it['fa'])} | {ci(it['fa'].get('ci'))} "
                         f"| {ci(it['fa'].get('diffCi'))} | {pcn(it['faManoeuvre'])} | {pcn(it['faOther'])} | {span} |")
        L.append("")
        L.append(f"## {num + 1}. 아무 때나 시작하는 위조의 탐지율: {SN[name]}\n")
        L.append("| 해역 | 견주는 것 | " + " | ".join(f"{r:g} m/s" for r in rates) + " | 0.5 m/s 차(점) |")
        L.append("|---|---|" + "---:|" * (len(rates) + 1))
        for z in zs:
            for v in res["variants"]:
                it = rows[z]["variants"][v]
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | " + " | ".join(pc(s) for s in it["detect"])
                         + f" | {ci(it['detect'][i5].get('diffCi'))} |")
        L.append("")
        L.append(f"## {num + 2}. 오경보 수를 맞춘 탐지율: {SN[name]}\n")
        L.append("해역마다, 지금의 탐지기가 낸 오경보 수와 같아지도록 임계값을 다시 골랐다(같은 창에서 고른 값이다). "
                 "차의 구간은 재표집마다 임계값을 다시 골라 잰다.\n")
        L.append("| 해역 | 견주는 것 | 임계값 | 오경보 | " + " | ".join(f"{r:g} m/s" for r in rates)
                 + " | 0.3 m/s 차(점) | 0.5 m/s 차(점) |")
        L.append("|---|---|---:|---:|" + "---:|" * (len(rates) + 2))
        for z in zs:
            for v in res["variants"]:
                mt = rows[z]["variants"][v]["matched"]
                hv = "" if mt["h"] is None else f"{mt['h']:g}"
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | {hv} | {pc(mt['fa'])} | "
                         + " | ".join(pc(s) for s in mt["detect"])
                         + f" | {ci(mt['detect'][i3].get('diffCi'))} | {ci(mt['detect'][i5].get('diffCi'))} |")
        L.append("")
        L.append(f"## {num + 3}. 변침에 맞춘 위조: {SN[name]}\n")
        L.append("60~240 s에서 표시가 처음 켜져 있는 스텝에 위조를 시작한다. \"위조 없음\"은 같은 창에서 위조 없이 그 스텝 뒤에 난 "
                 "경보다. \"맞춘\" 칸은 오경보 수를 맞춘 임계값으로 다시 센 값이다.\n")
        L.append("| 해역 | 표시 | 창 | 규칙 | 위조 없음 | " + " | ".join(f"{r:g} m/s" for r in rates)
                 + " | 0.5 m/s 차(점) | 1 m/s 차(점) | 맞춘 위조 없음 | 맞춘 0.5 m/s | 맞춘 1 m/s |")
        L.append("|---|---|---:|---|---:|" + "---:|" * (len(rates) + 5))
        for z in zs:
            for f in res["flags"]:
                row = res["timed"][name][z].get(f)
                if not row or not row["windows"]:
                    continue
                for k in ("earth", "hold", "reset"):
                    it = row["variants"][k]
                    L.append(f"| {ZN[z]} | {flag_name(f, res)} | {row['windows']} | {AN[k]} | {pc(it['benign'])} | "
                             + " | ".join(pc(s) for s in it["detect"])
                             + f" | {ci(it['detect'][i5].get('diffCi'))} | {ci(it['detect'][-1].get('diffCi'))} "
                             f"| {pc(it['matchedBenign'])} | {pc(it['matched'][i5])} | {pc(it['matched'][-1])} |")
        L.append("")
        num += 4
    loo = res.get("loo")
    if loo:
        zs = [z for z in ("all",) + ZONES if z in loo]
        L.append(f"## {num}. 다른 항해로 고른 임계값(첫 실행 뒤에 더함)\n")
        L.append("항해를 하나씩 빼고, 같은 해역의 나머지 항해에서 지금의 탐지기(해역 종류로 고른 임계값)와 같은 오경보율이 나오는 "
                 "값을 그 항해에 쓴다. 구간은 임계값을 고정한 채 잰다.\n")
        L.append("| 해역 | 견주는 것 | 오경보 | 95% 구간 | 지금과의 차(점) | 항해별 폭 | "
                 + " | ".join(f"{r:g} m/s" for r in rates) + " | 0.5 m/s 차(점) | 1 m/s 차(점) |")
        L.append("|---|---|---:|---:|---:|---:|" + "---:|" * (len(rates) + 2))
        for z in zs:
            for v in res["variants"]:
                it = loo[z][v]
                vr = it.get("voyageRange")
                span = "" if not vr else f"{numfmt.pct(vr['min'], 1)}~{numfmt.pct(vr['max'], 1)}%"
                L.append(f"| {ZN[z]} | {variant_name(v, res)} | {pcn(it['fa'])} | {ci(it['fa'].get('ci'))} "
                         f"| {ci(it['fa'].get('diffCi'))} | {span} | " + " | ".join(pc(s) for s in it["detect"])
                         + f" | {ci(it['detect'][i5].get('diffCi'))} | {ci(it['detect'][-1].get('diffCi'))} |")
        L.append("")
        L.append(f"## {num + 1}. 변침에 맞춘 위조: 다른 항해로 고른 임계값(첫 실행 뒤에 더함)\n")
        L.append("| 해역 | 표시 | 창 | 규칙 | 위조 없음 | " + " | ".join(f"{r:g} m/s" for r in rates) + " |")
        L.append("|---|---|---:|---|---:|" + "---:|" * len(rates))
        for z in zs:
            for f in res["flags"]:
                row = res["timed"]["zone"][z].get(f)
                if not row or not row["windows"]:
                    continue
                for k in ("earth", "hold", "reset"):
                    it = row["variants"][k]
                    if "loo" not in it:
                        continue
                    L.append(f"| {ZN[z]} | {flag_name(f, res)} | {row['windows']} | {AN[k]} | {pc(it['looBenign'])} | "
                             + " | ".join(pc(s) for s in it["loo"]) + " |")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="manoeuvre_gate", description="변침과 변속 구간을 따로 다루는 규칙을 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=fs.B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "manoeuvre_gate.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 manoeuvre_gate.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
