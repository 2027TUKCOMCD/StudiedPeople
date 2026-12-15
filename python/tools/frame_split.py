#!/usr/bin/env python3
"""겉보기 조류를 땅의 좌표 몫과 배의 좌표 몫으로 나눠, 변침과 변속 때의 오경보를 줄일 수 있는지 잰다(docs/real-data.md §14).

§13에서 오경보의 73%가 변침이나 변속 직후였다. 탐지기는 겉보기 조류(GNSS 속도 - 속력계와 자이로의 속도)가 땅의
좌표에서 천천히 바뀐다고 본다. 그런데 속력계 눈금 오차와 선수 방위의 치우침은 배를 따라 돈다. 수로를 따라 흐르는
조류도 수로를 따라가는 배가 보면 배의 좌표에서 덜 바뀐다. 묻는 것은 다섯이다.

1. 변침과 변속 앞뒤에서 겉보기 조류는 땅의 좌표에서 유지되는가, 배의 좌표에서 유지되는가.
2. 배의 좌표에 붙은 오차를 지난 자료로 맞춰 빼면 오경보가 주는가.
3. 배의 좌표로 본 탐지기와, 두 좌표의 누적이 함께 넘을 때만 경보하는 규칙은 오경보를 줄이는가.
4. 그 대가로 탐지율이 얼마나 주는가. 오경보 수를 맞추고 견주면 어떤가.
5. 두 좌표 규칙이 여는 사각지대는 얼마나 큰가.

값은 결과를 보기 전에 정했다.

- 창: 540 s, 270 s마다 자른다(§12와 같은 창). 탐지기는 CUSUM이다.
- 견주는 것:
  - earth: 지금의 탐지기(땅의 좌표).
  - body: 같은 탐지기에 배의 좌표로 바꾼 입력을 준다(GNSS 변위와 속도를 스텝마다 선수 방향과 우현 방향으로 나눈다).
  - both: earth와 body의 누적이 같은 스텝에 함께 임계값을 넘을 때만 경보한다(누적의 작은 쪽).
  - cal6, cal1: 지난 6시간, 1시간 자료로 맞춘 배의 좌표 오차(눈금 a, 옆 방향 b)를 속도 입력에서 뺀 earth.
  - cal6both: cal6 입력에 both 규칙.
- 맞추는 법: 60 s 블록 평균의 겉보기 조류 c와 속도 w(선수 방향), n(우현 방향)을 300 s 떨어진 블록끼리 뺀다.
  Δc = a Δw + b Δn + (땅의 조류 변화)로 보고 최소제곱으로 푼다. 능형 벌점은 16이다(잡음 0.2 m/s, 사전 폭 0.05).
  변침이 없으면 Δw와 Δn이 0이라 a와 b가 0에 머문다. 창은 첫 초보다 앞선 쌍만 쓴다.
- 임계값: 해역 종류로 고른 값(넓은 바다는 random, 그 밖은 channel 프로필)과, 모든 해역에 random 값을 쓴 경우.
- 위조: 일정 속도 0.3, 0.5, 0.8, 1.0 m/s. 시작은 60~240 s, 방향은 고르게 뽑는다. 300 m에서 멈춘다.
- 변침과 변속: 침로가 20도 넘게 바뀌었거나 속력이 1 m/s 넘게 바뀐 경우다(§13과 같은 값). 창에서는 창 전체의 폭,
  위조한 창에서는 위조 시작 뒤의 폭, 블록 쌍에서는 두 블록 평균의 차로 잰다.
- 오경보를 맞춘 비교: 해역마다, earth가 낸 오경보 수와 같은 수가 나오도록 임계값을 다시 고른다(같은 창에서 고른다).
- 구간: 항해 안에서 6시간 블록을 다시 뽑은 95% 구간(1,000번). 오경보를 맞춘 비교의 구간은 재표집마다 임계값을
  다시 고른다.

첫 실행 뒤에 더한 것은 진단 하나다. 변침이나 변속이 낀 쌍에서 두 좌표의 오차가 비슷했기 때문에, 두 블록이 모두
곧은(블록 안의 침로 폭 5도 이하, 속력 폭 0.3 m/s 이하) 쌍을 따로 센다(값은 그때 한 번 정했다). 선회하는 동안의
일시적인 오차와, 선회가 끝난 뒤에도 남는 변화를 가르려는 것이다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/frame_split.py -o ../results/frame-split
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

import post_alarm as pa  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.frame-split/1"
LENGTH = 540
STRIDE = 270
RATES = (0.3, 0.5, 0.8, 1.0)   # m/s, 일정 속도 위조
BLOCK = 60                     # s, 블록 평균의 길이
LAG = 300                      # s, 견주는 두 블록의 간격
CAL_HOURS = (6.0, 1.0)         # 배의 좌표 오차를 맞추는 구간(시간)
RIDGE = 16.0                   # (m/s)^2, (잡음 0.2 m/s / 사전 폭 0.05)^2
VARIANTS = ("earth", "body", "both", "cal6", "cal1", "cal6both")
SETS = ("zone", "random")      # 임계값 묶음
ZONES = pa.ZONES
TURN_DEG = pa.TURN_DEG
SPEED_MS = pa.SPEED_MS
CAP = rv.CAP
B = 1000
BLOCK_HOURS = 6.0
SEED = rs.SEED
CHUNK = 1024
MIN_VOYAGE = 80                # 항해별 폭에 넣는 최소 창 수
STEADY_DEG = 5.0               # 도, 블록 안의 침로 폭이 이보다 작으면 곧은 블록으로 본다(첫 실행 뒤에 정한 값)
STEADY_MS = 0.3                # m/s, 블록 안의 속력 폭


# --- 블록과 쌍 ---------------------------------------------------------------------------------------------

def perp(v):
    """우현 방향으로 돌린 벡터. 선수 방향이 (sin h, cos h)이면 우현은 (cos h, -sin h)다."""
    return np.stack([v[..., 1], -v[..., 0]], axis=-1)


def block_terms(track, block=BLOCK, min_speed=2.0):
    """값이 빠짐없고 항해 중인 블록마다의 평균. 눈금 배율과 안테나 위치는 그 블록 첫 초의 값(앞선 자료로 잰 값)이다.

    t: 블록 첫 시각. c: 겉보기 조류. w, n: 선수 방향, 우현 방향의 대수 속도. h: 평균 선수 방향(단위 벡터). u: 평균 속력.
    hr, sr: 블록 안의 침로 폭(도)과 속력 폭(m/s).
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    scale = rv.trailing_scale(track, 6.0)
    ahead = rv.past_antenna_offset(track)
    out = {k: [] for k in ("t", "c", "w", "n", "h", "u", "lat", "lon", "hr", "sr")}
    for i in range(0, t.size - block, block):
        sl = slice(i, i + block + 1)
        k, a = scale[i], ahead[i]
        if not (np.isfinite(k) and np.isfinite(a) and ok[sl].all() and np.isclose(t[i + block] - t[i], block)
                and stw[sl].min() >= min_speed):
            continue
        hu = rv._unit(hdg[sl])
        east, north = rv._local_step(lat, lon, i, i + block)
        ground = (np.array([east, north]) - a * (hu[-1] - hu[0])) / block
        speed = k * stw[i + 1:i + block + 1]
        h1 = hu[1:]
        w = (speed[:, None] * h1).mean(axis=0)
        hm = h1.mean(axis=0)
        out["t"].append(t[i])
        out["c"].append(ground - w)
        out["w"].append(w)
        out["n"].append((speed[:, None] * perp(h1)).mean(axis=0))
        out["h"].append(hm / max(float(np.hypot(*hm)), 1e-9))
        out["u"].append(speed.mean())
        out["lat"].append(lat[i])
        out["lon"].append(lon[i])
        ang = np.unwrap(hdg[sl], period=360.0)
        out["hr"].append(ang.max() - ang.min())
        out["sr"].append(speed.max() - speed.min())
    return {k: np.asarray(v, dtype=float).reshape((-1, 2) if k in ("c", "w", "n", "h") else (-1,))
            for k, v in out.items()}


def pair_terms(bt, lag=LAG, block=BLOCK):
    """lag만큼 떨어진 블록 쌍. y: 겉보기 조류의 차. X: (Δw, Δn)을 열로 둔 2x2. end: 뒤 블록이 끝나는 시각."""
    t = bt["t"]
    if t.size == 0:
        return {"i": np.zeros(0, dtype=int), "j": np.zeros(0, dtype=int), "y": np.zeros((0, 2)),
                "X": np.zeros((0, 2, 2)), "end": np.zeros(0)}
    j = np.searchsorted(t, t + lag)
    jj = np.minimum(j, t.size - 1)
    good = (j < t.size) & np.isclose(t[jj], t + lag)
    i, j = np.flatnonzero(good), jj[good]
    x = np.stack([bt["w"][j] - bt["w"][i], bt["n"][j] - bt["n"][i]], axis=-1)
    return {"i": i, "j": j, "y": bt["c"][j] - bt["c"][i], "X": x, "end": t[j] + block}


def trailing_theta(pr, tq, hours, ridge=RIDGE, lag=LAG, block=BLOCK):
    """시각 tq마다, 그보다 앞서 끝난 hours시간 안의 쌍으로 맞춘 (a, b)와 쓴 쌍의 수. 쌍이 없으면 0이다."""
    tq = np.asarray(tq, dtype=float)
    xtx = np.einsum("pki,pkj->pij", pr["X"], pr["X"])
    xty = np.einsum("pki,pk->pi", pr["X"], pr["y"])
    ca = np.concatenate([np.zeros((1, 2, 2)), np.cumsum(xtx, axis=0)])
    cb = np.concatenate([np.zeros((1, 2)), np.cumsum(xty, axis=0)])
    hi = np.searchsorted(pr["end"], tq, side="right")
    lo = np.minimum(np.searchsorted(pr["end"], tq - hours * 3600.0 + lag + block, side="left"), hi)
    a = ca[hi] - ca[lo] + ridge * np.eye(2)
    theta = np.linalg.solve(a, (cb[hi] - cb[lo])[..., None])[..., 0]
    return theta, hi - lo


def apply_cal(vel, theta):
    """맞춘 오차를 뺀 속도 입력: (1 + a) vel + b perp(vel). vel: (N, L, 2), theta: (N, 2)."""
    return (1.0 + theta[:, None, :1]) * vel + theta[:, None, 1:] * perp(vel)


def body_inputs(gps, vel):
    """배의 좌표로 바꾼 입력. 스텝마다 GNSS 변위와 속도를 그 스텝의 선수 방향과 우현 방향으로 나눠 다시 쌓는다."""
    u = np.hypot(vel[..., 0], vel[..., 1])
    h = vel / np.maximum(u, 1e-9)[..., None]
    n = perp(h)
    dg = np.diff(gps, axis=1, prepend=gps[:, :1])
    gb = np.cumsum(np.stack([(dg * h).sum(-1), (dg * n).sum(-1)], axis=-1), axis=1)
    return gb, np.stack([u, np.zeros_like(u)], axis=-1)


# --- 탐지기 기록 -------------------------------------------------------------------------------------------

def trace_g(gps, vel, chunk=CHUNK):
    """탐지기를 임계값 없이 돌려 스텝마다의 누적 g를 모은다. gps, vel: (R, L, 2)."""
    r, length = gps.shape[0], gps.shape[1]
    out = np.zeros((r, length), dtype=np.float32)
    for s in range(0, r, chunk):
        g, v = gps[s:s + chunk], vel[s:s + chunk]
        det = detectors.Detector(g.shape[0], "cusum", True, cusum_h=np.inf, dt=1.0)
        for i in range(length):
            det.update(float(i), g[:, i], v[:, i])
            out[s:s + chunk, i] = det.g
    return out


def spoofed(gps, start, ang, rate, cap=CAP):
    """한 속도로 위조한 GNSS (N, L, 2). start, ang: (N,)."""
    tau = np.arange(gps.shape[1])[None, :] - start[:, None]
    mag = np.minimum(cap, rate * np.maximum(tau, 0))
    return gps + mag[..., None] * np.stack([np.sin(ang), np.cos(ang)], axis=-1)[:, None, :]


def traces(gps, vel, theta, start, ang, rates=RATES, chunk=CHUNK, cap=CAP):
    """견주는 것마다의 누적. 반환: 이름 → (1 + M, N, L). 첫 줄은 위조 없는 실행이다."""
    inputs = {"earth": vel, "cal6": apply_cal(vel, theta[CAL_HOURS[0]]), "cal1": apply_cal(vel, theta[CAL_HOURS[1]])}
    raw = {name: [] for name in ("earth", "body", "cal6", "cal6body", "cal1")}
    for m in range(len(rates) + 1):
        g = gps if m == 0 else spoofed(gps, start[:, m - 1], ang[:, m - 1], rates[m - 1], cap)
        for name, v in inputs.items():
            raw[name].append(trace_g(g, v, chunk))
        for name, v in (("body", inputs["earth"]), ("cal6body", inputs["cal6"])):
            raw[name].append(trace_g(*body_inputs(g, v), chunk))
    raw = {k: np.stack(v) for k, v in raw.items()}
    return {"earth": raw["earth"], "body": raw["body"], "both": np.minimum(raw["earth"], raw["body"]),
            "cal6": raw["cal6"], "cal1": raw["cal1"], "cal6both": np.minimum(raw["cal6"], raw["cal6body"])}


def detected(g, h, start):
    """탐지: 첫 경보가 위조 시작과 같거나 뒤다. 앞선 경보가 있으면 탐지가 아니다. 반환: (탐지 여부, 지연)."""
    idx = pa.first_alarm(g, h)
    hit = (idx >= 0) & (idx >= start)
    return hit, np.where(hit, idx - start, np.nan)


def swing(vel, lo=None):
    """창마다 lo 스텝부터 끝까지의 침로 변화 폭(도)과 속력 변화 폭(m/s). lo가 없으면 창 전체다."""
    hdg = np.arctan2(vel[..., 0], vel[..., 1])
    spd = np.hypot(vel[..., 0], vel[..., 1])
    lo = np.zeros(vel.shape[0], dtype=int) if lo is None else np.asarray(lo, dtype=int)
    turn, speed = np.zeros(vel.shape[0]), np.zeros(vel.shape[0])
    for r, i in enumerate(lo):
        a = np.unwrap(hdg[r, i:])
        turn[r] = np.degrees(a.max() - a.min())
        speed[r] = spd[r, i:].max() - spd[r, i:].min()
    return turn, speed


def split_max(g, start):
    """위조 시작 앞과 뒤(시작 스텝 포함)의 누적 최댓값. g: (N, L), start: (N,).

    임계값 h에서 탐지인지는 (앞 <= h) & (뒤 > h)로 알 수 있다(detected와 같은 정의).
    """
    t = np.arange(g.shape[1])[None, :]
    before = np.where(t < start[:, None], g, -np.inf).max(axis=1)
    after = np.where(t >= start[:, None], g, -np.inf).max(axis=1)
    return before, after


def matched_boot(stat, pre, post, fa0, zone, w):
    """오경보 수를 earth에 맞추는 일까지 재표집마다 다시 한 탐지율과, earth와의 차의 95% 구간.

    stat: 이름 → 위조 없는 창의 누적 최댓값 (N,). pre, post: 이름 → (M, N). fa0: earth의 오경보 (N,). w: (B, N).
    반환: 해역 → 이름 → 속도마다 {"ci", "diffCi"}.
    """
    b = w.shape[0]
    m = next(iter(pre.values())).shape[0]
    num = {v: {z: np.zeros((m, b)) for z in ZONES} for v in stat}
    den = {z: np.zeros(b) for z in ZONES}
    for z in ZONES:
        idx = np.flatnonzero(zone == z)
        if idx.size == 0:
            continue
        wz = w[:, idx]
        den[z] = wz.sum(axis=1)
        k0 = wz @ fa0[idx].astype(float)
        for v in stat:
            sv = np.asarray(stat[v], dtype=float)[idx]
            order = np.argsort(-sv)
            over = np.cumsum(wz[:, order], axis=1) > k0[:, None]
            h = np.where(over.any(axis=1), sv[order][over.argmax(axis=1)], -np.inf)
            for r in range(m):
                hit = (pre[v][r][idx][None, :] <= h[:, None]) & (post[v][r][idx][None, :] > h[:, None])
                num[v][z][r] = (wz * hit).sum(axis=1)
    out = {}
    for zname, zs in (("all", ZONES),) + tuple((z, (z,)) for z in ZONES):
        d = sum(den[z] for z in zs)
        ok = d > 0
        if not ok.any():
            continue
        base = sum(num["earth"][z] for z in zs)[:, ok] / d[ok]
        out[zname] = {}
        for v in stat:
            rate = sum(num[v][z] for z in zs)[:, ok] / d[ok]
            out[zname][v] = [{"ci": rs.interval(rate[r]), "diffCi": rs.interval(rate[r] - base[r])} for r in range(m)]
    return out


def matched_threshold(stat, k):
    """stat 가운데 정확히 k개가 넘는 임계값(k + 1번째로 큰 값). k가 표본 수 이상이면 -inf다."""
    s = np.sort(np.asarray(stat, dtype=float))[::-1]
    return float(s[k]) if k < s.size else float("-inf")


# --- 요약 ----------------------------------------------------------------------------------------------------

class RateBoot:
    """항해 안에서 시간 블록을 재표집한 비율과 비율 차의 95% 구간."""

    def __init__(self, voy, t0, b=B, hours=BLOCK_HOURS, seed=SEED):
        inv, bv = rs.block_ids(voy, t0, hours)
        self.w = rs.block_weights(bv, b, np.random.default_rng(seed))[:, inv]

    def mean_ci(self, x, mask):
        """x: 창마다의 값 (N,). mask 안의 가중 평균의 구간."""
        if mask.sum() < 2:
            return None
        w = self.w[:, mask]
        den = w.sum(axis=1)
        ok = den > 0
        return rs.interval((w[ok] @ np.asarray(x, dtype=float)[mask]) / den[ok])


def share(x, mask, boot=None, base=None):
    """mask 안에서 x가 참인 비율. boot가 있으면 구간을, base가 있으면 base와의 차의 구간도 낸다."""
    x = np.asarray(x, dtype=bool)
    n = int(mask.sum())
    out = {"n": n, "k": int(x[mask].sum()), "rate": None if n == 0 else float(x[mask].mean())}
    if boot is not None and n:
        out["ci"] = boot.mean_ci(x, mask)
        if base is not None:
            out["diffCi"] = boot.mean_ci(x.astype(float) - np.asarray(base, dtype=float), mask)
    return out


def dist(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return {"n": 0, "median": None, "p10": None, "p90": None}
    return {"n": int(x.size), "median": float(np.median(x)), "p10": float(np.quantile(x, 0.1)),
            "p90": float(np.quantile(x, 0.9))}


def voyage_range(x, voy, mask, min_n=MIN_VOYAGE):
    """항해마다의 비율 가운데 가장 작은 값과 큰 값(mask 안의 창이 min_n개 이상인 항해만)."""
    rates = [float(x[mask & (voy == v)].mean()) for v in np.unique(voy[mask]) if (mask & (voy == v)).sum() >= min_n]
    if not rates:
        return None
    return {"min": float(min(rates)), "max": float(max(rates)), "voyages": len(rates)}


# --- 블록 쌍으로 본 겉보기 조류 ------------------------------------------------------------------------

def pair_errors(bt, pr, theta):
    """쌍마다, 앞 블록의 겉보기 조류로 뒤 블록을 내다본 오차(m/s). theta: 쌍마다의 (a, b)(앞 블록 첫 초의 값).

    earth: 땅의 좌표에서 그대로 둔다. body: 침로가 바뀐 만큼 돌린다. cal: 맞춘 오차의 변화를 더한다.
    best: earth와 body 가운데 작은 쪽. gap: 두 내다봄의 차(두 좌표 규칙이 보지 못하는 속도의 크기).
    """
    i, j = pr["i"], pr["j"]
    ci, cj, hi, hj = bt["c"][i], bt["c"][j], bt["h"][i], bt["h"][j]
    ni, nj = perp(hi), perp(hj)
    rot = (ci * hi).sum(-1)[:, None] * hj + (ci * ni).sum(-1)[:, None] * nj
    earth = np.hypot(*(cj - ci).T)
    body = np.hypot(*(cj - rot).T)
    cal = np.hypot(*(pr["y"] - np.einsum("pki,pi->pk", pr["X"], theta)).T)
    turn = np.degrees(np.arccos(np.clip((hi * hj).sum(-1), -1.0, 1.0)))
    speed = np.abs(bt["u"][j] - bt["u"][i])
    calm = (bt["hr"] <= STEADY_DEG) & (bt["sr"] <= STEADY_MS)
    return {"earth": earth, "body": body, "cal": cal, "best": np.minimum(earth, body), "gap": np.hypot(*(rot - ci).T),
            "turn": turn, "speed": speed, "manoeuvre": (turn > TURN_DEG) | (speed > SPEED_MS),
            "steady": calm[i] & calm[j], "size": np.hypot(*ci.T)}


def mechanism(pe, zone, voy):
    """해역마다, 변침이나 변속이 낀 쌍과 나머지 쌍의 내다봄 오차."""
    out = {}
    for zname, m in pa.by_zone(zone).items():
        row = {"pairs": int(m.sum())}
        for key, mm in (("manoeuvre", m & pe["manoeuvre"]), ("steady", m & pe["manoeuvre"] & pe["steady"]),
                        ("other", m & ~pe["manoeuvre"]), ("otherSteady", m & ~pe["manoeuvre"] & pe["steady"])):
            row[key] = {"n": int(mm.sum()), **{k: dist(pe[k][mm]) for k in ("earth", "body", "cal", "best", "gap", "size")},
                        "bodyBetter": None if not mm.any() else float((pe["body"][mm] < pe["earth"][mm]).mean()),
                        "calBetter": None if not mm.any() else float((pe["cal"][mm] < pe["earth"][mm]).mean())}
        out[zname] = row
    by_voy = {}
    for v in np.unique(voy):
        mm = (voy == v) & pe["manoeuvre"]
        if mm.sum() >= 30:
            by_voy[str(v)] = {"n": int(mm.sum()), "earth": float(np.median(pe["earth"][mm])),
                              "body": float(np.median(pe["body"][mm])),
                              "cal": float(np.median(pe["cal"][mm]))}
    out["byVoyage"] = by_voy
    return out


# --- 실행 ----------------------------------------------------------------------------------------------------

def collect(data_root, voyages=None):
    """항해마다 창, 해역 종류, 창 첫 초의 (a, b), 블록 쌍의 내다봄 오차를 모은다."""
    gs, vs, voy, t0, zone = [], [], [], [], []
    theta = {h: [] for h in CAL_HOURS}
    used = {h: [] for h in CAL_HOURS}
    pes, pzone, pvoy = [], [], []
    for voyage in (rp.VOYAGES if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, LENGTH, STRIDE)
        if not meta:
            continue
        track = rv.load_track(os.path.join(data_root, f"ncei-{voyage}", "track.csv"))
        bt = block_terms(track)
        pr = pair_terms(bt)
        w_t0 = np.array([m["t0"] for m in meta], dtype=float)
        for h in CAL_HOURS:
            th, cnt = trailing_theta(pr, w_t0, h)
            theta[h].append(th)
            used[h].append(cnt)
        gs.append(gps)
        vs.append(vel)
        voy += [voyage] * len(meta)
        t0 += list(w_t0)
        zone += [rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta]
        if pr["i"].size:
            th, _ = trailing_theta(pr, bt["t"][pr["i"]], CAL_HOURS[0])
            pes.append(pair_errors(bt, pr, th))
            pzone += [rp.zone_of(voyage, la, lo) for la, lo in zip(bt["lat"][pr["i"]], bt["lon"][pr["i"]])]
            pvoy += [voyage] * pr["i"].size
    pairs = None
    if pes:
        pairs = ({k: np.concatenate([p[k] for p in pes]) for k in pes[0]}, np.array(pzone), np.array(pvoy))
    return (np.concatenate(gs), np.concatenate(vs), np.array(voy), np.array(t0, dtype=float), np.array(zone),
            {h: np.concatenate(v) for h, v in theta.items()}, {h: np.concatenate(v) for h, v in used.items()}, pairs)


def summarise(g, zone, voy, start, h, man, man_after, boot, rates, variants=VARIANTS):
    """임계값 묶음 하나의 요약. g: 이름 → (1 + M, N, L). h: 창마다의 임계값 (N,). variants의 첫 이름이 기준(earth)이다."""
    masks = pa.by_zone(zone)
    fa = {v: g[v][0].max(axis=1) > h for v in variants}
    det, delay = {}, {}
    for v in variants:
        pairs = [detected(g[v][m + 1], h, start[:, m]) for m in range(len(rates))]
        det[v] = [p[0] for p in pairs]
        delay[v] = [p[1] for p in pairs]
    # 오경보 수를 earth에 맞춘 임계값(해역마다)
    h_match = {v: np.array(h, dtype=float) for v in variants}
    match_h = {v: {} for v in variants}
    for z in ZONES:
        mz = masks[z]
        if not mz.any():
            continue
        k0 = int(fa["earth"][mz].sum())
        for v in variants:
            hv = matched_threshold(g[v][0][mz].max(axis=1), k0)
            h_match[v][mz] = hv
            match_h[v][z] = None if not np.isfinite(hv) else round(hv, 2)
    mdet = {v: [detected(g[v][m + 1], h_match[v], start[:, m])[0] for m in range(len(rates))] for v in variants}
    stat = {v: g[v][0].max(axis=1) for v in variants}
    parts = {v: [split_max(g[v][m + 1], start[:, m]) for m in range(len(rates))] for v in variants}
    mboot = matched_boot(stat, {v: np.stack([p[0] for p in parts[v]]) for v in variants},
                         {v: np.stack([p[1] for p in parts[v]]) for v in variants}, fa["earth"], zone, boot.w)
    out = {}
    for zname, mz in masks.items():
        if not mz.any():
            continue
        row = {"windows": int(mz.sum()), "manoeuvreWindows": int((mz & man).sum()), "variants": {}}
        for v in variants:
            base = None if v == "earth" else fa["earth"]
            item = {"fa": share(fa[v], mz, boot, base), "faManoeuvre": share(fa[v], mz & man),
                    "faOther": share(fa[v], mz & ~man), "detect": [], "detectManoeuvre": [], "detectOther": [],
                    "delay": [], "matched": {"h": match_h[v].get(zname), "fa": None, "detect": []}}
            if zname in ("all", "channel"):
                item["voyageRange"] = voyage_range(fa[v], voy, mz)
            item["matched"]["fa"] = share(g[v][0].max(axis=1) > h_match[v], mz)
            for m in range(len(rates)):
                dbase = None if v == "earth" else det["earth"][m]
                item["detect"].append(share(det[v][m], mz, boot, dbase))
                item["detectManoeuvre"].append(share(det[v][m], mz & man_after[:, m]))
                item["detectOther"].append(share(det[v][m], mz & ~man_after[:, m]))
                d = delay[v][m][mz]
                item["delay"].append(None if not np.isfinite(d).any() else round(float(np.nanmedian(d)), 1))
                md = share(mdet[v][m], mz)
                md["ci"] = mboot[zname][v][m]["ci"]
                if v != "earth":
                    md["diffCi"] = mboot[zname][v][m]["diffCi"]
                item["matched"]["detect"].append(md)
            row["variants"][v] = item
        out[zname] = row
    return out


def run(data_root, b=B, data=None, rates=RATES, chunk=CHUNK, h_zone=None, h_random=None):
    t_start = time.perf_counter()
    gps, vel, voy, t0, zone, theta, used, pairs = data if data is not None else collect(data_root)
    n = gps.shape[0]
    h_zone = h_zone or pa.zone_thresholds()
    if h_random is None:
        h_random = float(detectors.thresholds_for("cusum", params=detectors.params_for(None, profile="random"))[1])
    start, ang = rv.spoof_plan(n, list(rates), seed=1)
    start = start.astype(int)
    g = traces(gps, vel, theta, start, ang, rates, chunk)
    turn, speed = swing(vel)
    man = (turn > TURN_DEG) | (speed > SPEED_MS)
    man_after = np.zeros((n, len(rates)), dtype=bool)
    for m in range(len(rates)):
        tt, ss = swing(vel, start[:, m])
        man_after[:, m] = (tt > TURN_DEG) | (ss > SPEED_MS)
    boot = RateBoot(voy, t0, b)
    hs = {"zone": np.array([h_zone[z] for z in zone]), "random": np.full(n, h_random)}
    masks = pa.by_zone(zone)
    res = {"schema": SCHEMA, "created": _now(), "length": LENGTH, "stride": STRIDE, "rates": list(rates),
           "block": BLOCK, "lag": LAG, "calHours": list(CAL_HOURS), "ridge": RIDGE, "variants": list(VARIANTS),
           "manoeuvreRule": {"turnDeg": TURN_DEG, "speedMs": SPEED_MS}, "cap": CAP, "bootstrap": b,
           "blockHours": BLOCK_HOURS, "thresholds": {"zone": {z: round(v, 2) for z, v in h_zone.items()},
                                                     "random": round(h_random, 2)},
           "windows": {z: int(m.sum()) for z, m in masks.items()},
           "voyages": {str(v): int((voy == v).sum()) for v in np.unique(voy)},
           "manoeuvreWindows": {z: share(man, m) for z, m in masks.items()},
           "sets": {name: summarise(g, zone, voy, start, h, man, man_after, boot, rates) for name, h in hs.items()},
           "theta": {}, "mechanism": None}
    for hours in CAL_HOURS:
        th = theta[hours]
        res["theta"][f"{hours:g}"] = {
            z: {"a": dist(th[m, 0]), "b": dist(th[m, 1]), "bDeg": dist(np.degrees(th[m, 1])),
                "pairs": dist(used[hours][m]), "none": share(used[hours] == 0, m)}
            for z, m in masks.items() if m.any()}
    if pairs is not None:
        res["mechanism"] = mechanism(*pairs)
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

ZN = {"all": "전체", "open": "넓은 바다", "harbor": "항만 접근", "channel": "좁은 수로"}
VN = {"earth": "지금의 탐지기(땅의 좌표)", "body": "배의 좌표", "both": "두 좌표가 함께", "cal6": "6시간 보정",
      "cal1": "1시간 보정", "cal6both": "6시간 보정 + 두 좌표"}


def _pc(s, digits=1):
    return "" if s is None or s.get("rate") is None else numfmt.prop(s, digits) + "%"   # 횟수(k, n)에서 셈한다


def _pcn(s):
    return "" if s is None or s.get("rate") is None else f"{numfmt.prop(s)}% ({s['k']}/{s['n']})"


def _ci(c, scale=100.0, digits=1):
    f = numfmt.pct if scale == 100.0 else numfmt.fixed
    return "" if not c or c[0] is None else f"{f(c[0], digits)}~{f(c[1], digits)}"


def _mp(d, digits=2):
    return "" if d is None or d.get("median") is None else f"{numfmt.fixed(d['median'], digits)} ({numfmt.fixed(d['p90'], digits)})"


def report_md(res):
    rates = res["rates"]
    L = ["# 겉보기 조류를 땅의 좌표 몫과 배의 좌표 몫으로 나누기\n",
         f"- 만든 때: {res['created']} ({res['seconds']:.0f} s)",
         f"- 창: {res['length']} s, {res['stride']} s마다. " + ", ".join(f"{ZN[z]} {n}개" for z, n in res["windows"].items()),
         f"- 임계값: 해역 종류로 고른 값 {res['thresholds']['zone']}, random 값 {res['thresholds']['random']}",
         f"- 변침과 변속: 침로 {res['manoeuvreRule']['turnDeg']:g}도, 속력 {res['manoeuvreRule']['speedMs']:g} m/s. "
         + ", ".join(f"{ZN[z]} {_pcn(s)}" for z, s in res["manoeuvreWindows"].items()),
         f"- 맞추는 법: {res['block']} s 블록, {res['lag']} s 간격, 능형 벌점 {res['ridge']:g}, 구간 {res['calHours']}시간\n"]

    mech = res.get("mechanism")
    if mech:
        L.append("## 1. 블록 쌍으로 본 겉보기 조류\n")
        L.append("앞 블록의 겉보기 조류로 300 s 뒤의 블록을 내다본 오차다. 칸은 중앙값(90% 지점), m/s다.\n")
        L.append("| 해역 | 쌍 | 수 | 땅의 좌표 | 배의 좌표 | 6시간 보정 | 둘 가운데 작은 쪽 | 배의 좌표가 나은 비율 | 보정이 나은 비율 "
                 "| 두 내다봄의 차 | 앞 블록의 크기 |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for z in ("all",) + ZONES:
            if z not in mech:
                continue
            for key, name in (("manoeuvre", "변침이나 변속"), ("steady", "변침이나 변속, 두 블록이 곧음"),
                              ("other", "나머지"), ("otherSteady", "나머지, 두 블록이 곧음")):
                r = mech[z][key]
                bb = "" if r["bodyBetter"] is None else f"{numfmt.pct(r['bodyBetter'], 1)}%"
                cb = "" if r["calBetter"] is None else f"{numfmt.pct(r['calBetter'], 1)}%"
                L.append(f"| {ZN[z]} | {name} | {r['n']} | {_mp(r['earth'])} | {_mp(r['body'])} | {_mp(r['cal'])} "
                         f"| {_mp(r['best'])} | {bb} | {cb} | {_mp(r['gap'])} | {_mp(r['size'])} |")
        L.append("")
        if mech.get("byVoyage"):
            L.append("항해마다(변침이나 변속이 낀 쌍의 중앙값, m/s):\n")
            L.append("| 항해 | 쌍 | 땅의 좌표 | 배의 좌표 | 6시간 보정 |")
            L.append("|---|---:|---:|---:|---:|")
            for v, r in mech["byVoyage"].items():
                L.append(f"| {v} | {r['n']} | {numfmt.fixed(r['earth'], 2)} | {numfmt.fixed(r['body'], 2)} | {numfmt.fixed(r['cal'], 2)} |")
            L.append("")

    L.append("## 2. 맞춘 값\n")
    L.append("창 첫 초의 값이다. a는 눈금(%), b는 옆 방향(도)이다. 칸은 중앙값(10% 지점~90% 지점)이다.\n")
    L.append("| 구간 | 해역 | a (%) | b (도) | 쓴 쌍 | 쌍이 없는 창 |")
    L.append("|---|---|---:|---:|---:|---:|")
    for hours, rows in res["theta"].items():
        for z, r in rows.items():
            a, bd, p = r["a"], r["bDeg"], r["pairs"]
            L.append(f"| {hours}시간 | {ZN[z]} | {numfmt.pct(a['median'], 2)} ({numfmt.pct(a['p10'], 2)}~{numfmt.pct(a['p90'], 2)}) "
                     f"| {numfmt.fixed(bd['median'], 2)} ({numfmt.fixed(bd['p10'], 2)}~{numfmt.fixed(bd['p90'], 2)}) | {numfmt.fixed(p['median'], 0)} | {_pc(r['none'])} |")
    L.append("")

    k = 3
    for name, title in (("zone", "해역 종류로 고른 임계값"), ("random", "모든 해역에 random 임계값")):
        zs = res["sets"][name]
        L.append(f"## {k}. 오경보: {title}\n")
        L.append("| 해역 | 견주는 것 | 오경보 | 95% 구간 | 지금과의 차(점) | 변침이나 변속이 있는 창 | 나머지 창 | 항해별 폭 |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|")
        for z, row in zs.items():
            for v in VARIANTS:
                it = row["variants"][v]
                vr = it.get("voyageRange")
                span = "" if not vr else f"{numfmt.pct(vr['min'], 1)}~{numfmt.pct(vr['max'], 1)}%"
                L.append(f"| {ZN[z]} | {VN[v]} | {_pcn(it['fa'])} | {_ci(it['fa'].get('ci'))} "
                         f"| {_ci(it['fa'].get('diffCi'))} | {_pcn(it['faManoeuvre'])} | {_pcn(it['faOther'])} "
                         f"| {span} |")
        L.append("")
        k += 1
        L.append(f"## {k}. 탐지율: {title}\n")
        L.append("| 해역 | 견주는 것 | " + " | ".join(f"{r:g} m/s" for r in rates) + " | 0.5 m/s 차(점) | 0.5 m/s 지연(s) |")
        L.append("|---|---|" + "---:|" * (len(rates) + 2))
        i5 = rates.index(0.5) if 0.5 in rates else 0
        for z, row in zs.items():
            for v in VARIANTS:
                it = row["variants"][v]
                L.append(f"| {ZN[z]} | {VN[v]} | " + " | ".join(_pc(s) for s in it["detect"])
                         + f" | {_ci(it['detect'][i5].get('diffCi'))} | {'' if it['delay'][i5] is None else it['delay'][i5]} |")
        L.append("")
        k += 1
        L.append(f"## {k}. 오경보 수를 맞춘 탐지율: {title}\n")
        L.append("해역마다, 지금의 탐지기가 낸 오경보 수와 같아지도록 임계값을 다시 골랐다(같은 창에서 고른 값이다). "
                 "차의 구간은 재표집마다 임계값을 다시 골라 잰다.\n")
        L.append("| 해역 | 견주는 것 | 임계값 | 오경보 | " + " | ".join(f"{r:g} m/s" for r in rates)
                 + " | 0.3 m/s 차(점) | 0.5 m/s 차(점) |")
        L.append("|---|---|---:|---:|" + "---:|" * (len(rates) + 2))
        i3 = rates.index(0.3) if 0.3 in rates else 0
        for z, row in zs.items():
            for v in VARIANTS:
                mt = row["variants"][v]["matched"]
                L.append(f"| {ZN[z]} | {VN[v]} | {'' if mt['h'] is None else mt['h']} | {_pc(mt['fa'])} | "
                         + " | ".join(_pc(s) for s in mt["detect"])
                         + f" | {_ci(mt['detect'][i3].get('diffCi'))} | {_ci(mt['detect'][i5].get('diffCi'))} |")
        L.append("")
        k += 1
        L.append(f"## {k}. 위조 시작 뒤에 변침이나 변속이 있는 창의 탐지율: {title}\n")
        L.append("칸은 변침이나 변속이 있는 창 / 나머지 창이다.\n")
        L.append("| 해역 | 견주는 것 | " + " | ".join(f"{r:g} m/s" for r in rates) + " |")
        L.append("|---|---|" + "---:|" * len(rates))
        for z, row in zs.items():
            for v in VARIANTS:
                it = row["variants"][v]
                L.append(f"| {ZN[z]} | {VN[v]} | " + " | ".join(
                    f"{_pc(a)} / {_pc(o)}" for a, o in zip(it["detectManoeuvre"], it["detectOther"])) + " |")
        L.append("")
        k += 1
    return "\n".join(L) + "\n"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="frame_split", description="겉보기 조류를 땅과 배의 좌표로 나눠 오경보를 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "frame_split.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 frame_split.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
