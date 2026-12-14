#!/usr/bin/env python3
"""배 위에서 임계값을 맞추는 규칙을 실측 항해로 잰다(docs/real-data.md §12).

시뮬레이터에서 정한 임계값은 좁은 수로에서 오경보 예산을 넘고(§8, §11), 다른 항해로 정한 임계값은 항해 하나에서
넘는다(§9). 이 도구는 임계값을 배 위에서 맞추는 규칙 몇 가지를 같은 창에서 견준다. 묻는 것은 세 가지다.

1. 오경보 예산(540 s 창 하나에 5%)이 해역 종류와 항해마다 지켜지는가.
2. 그 대가로 탐지가 얼마나 달라지는가.
3. 공격자가 미리 GNSS를 조금 흔들어 임계값을 올려 둘 수 있는가(길들이기).

규칙(값은 결과를 보기 전에 정했다):

- sim, simChannel: 지금 쓰는 고정 임계값(시뮬레이터 보정, random과 channel 프로필).
- fleet: 그 창의 항해를 뺀 나머지 항해의 위조 없는 창 모두에서 정한 고정 임계값. 배 위의 정보는 쓰지 않는다.
- trail: 같은 항해의 지난 6시간(그 창이 시작하기 전에 끝난 창)의 통계에서 정한 임계값. 창이 40개보다 적으면 fleet 값.
  40개는 6시간에 들 수 있는 창의 절반이다. 돌아보는 시간을 바꿀 때도 절반을 쓴다(3시간 20개, 12시간 80개).
- trailBound: trail 값을 fleet의 예산 20% 임계값과 예산 1% 임계값 사이로 자른 것.
- aci: fleet 분포에서 고르는 수준을 경보에 따라 조금씩 옮긴다(adaptive conformal inference, Gibbs와 Candès 2021).
  창 하나가 끝날 때마다 a ← a + γ(α − 경보 여부)이고, 임계값은 fleet 분포의 (1 − a) 지점이다. a는 1%와 20% 사이로 자른다.
  경보를 승조원이 확인해 모두 오경보로 돌려준다고 가정한다(위조 없는 창에서는 참이다).

- trailSim, trailSplit: 적응 임계값과 고정 임계값을 함께 쓴다. 둘 가운데 하나라도 넘으면 경보다. 통계가 같으므로
  두 임계값 가운데 낮은 쪽을 쓰는 것과 같다. trailSim은 trail(예산 5%)과 channel 프로필 고정값이고, 예산을 나누지 않는다.
  trailSplit은 trail(예산 4%)과 다른 항해의 예산 1% 임계값이다(합 5%).
- zoneFleet, trailFloor, trailZone: 해도에서 아는 해역 종류(넓은 바다, 항만 접근, 좁은 수로)를 쓴다. 지난 6시간 규칙이
  넓은 바다에서 항만으로 들어갈 때 예산을 넘었기 때문에 더했다. zoneFleet은 다른 항해의 같은 해역 종류 창에서 정한
  고정값이다. trailFloor는 trail을 쓰되 항만 접근에서는 zoneFleet 아래로 내려가지 않는다. trailZone은 같은 항해의 지난
  6시간 가운데 지금과 같은 해역 종류의 창만 쓰고, 그런 창이 40개보다 적으면 zoneFleet 값을 쓴다.
  세 규칙과 값은 결과를 보기 전에 정했다. 해역 종류는 창 첫 점의 위치(GNSS)로 정한다.

임계값은 창이 시작할 때 정해지고, 그 창이 시작하기 전에 끝난 창만 쓴다. 통계는 탐지기를 끄고 모은 최댓값이다
(real_recal.window_stats). 임계값 h의 첫 경보가 위조 시작 이후라는 것은 "시작 앞 최댓값 ≤ h < 시작 뒤 최댓값"과 같다.

길들이기: 항해 내내 GNSS 위치에 동서 방향의 느린 흔들림 A sin(2πt / 300 s)을 더한다(속도 진폭 v_p, A = v_p × 300 / 2π).
위조 시험의 일정 속도 위조는 그 위에 더한다. fleet 분포는 흔들림이 없는 자료 그대로다(미리 모아 둔 것으로 본다).
속도 진폭 0.1, 0.2, 0.3 m/s는 처음부터 정했고, 0.5 m/s는 첫 실행을 본 뒤 한계가 듣는지 보려고 더했다.
천천히 키우는 길들이기도 잰다. 항해의 첫 창에서 6시간 뒤에 시작해 6시간에 걸쳐 진폭을 0.5나 1.0 m/s까지 고르게 키우고
그 뒤로 유지한다. 처음 6시간은 지난 창이 모자라 고정 임계값이 쓰이는 동안이라 공격자가 기다린다고 보았다.
조합 규칙 둘과 이 길들이기의 값은 결과를 보기 전에 정했다. 24시간에 걸쳐 키우는 경우만 첫 실행 뒤에 더했다.
6시간에 걸쳐 키우면 자라는 동안 경보가 잦았기 때문이다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/onboard_cal.py -o ../results/onboard-cal
"""
from __future__ import annotations

import argparse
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
from spoofguard import detectors  # noqa: E402
from spoofguard.calibrate import wilson  # noqa: E402

import real_pool as rp  # noqa: E402
import real_recal as rr  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402
import voyage_var as vv  # noqa: E402

SCHEMA = "spoofguard.onboard-cal/1"
LENGTH, STRIDE = 540, 270
RATES = (0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5)
ALPHA = 0.05                 # 창 하나에서 경보가 날 확률의 목표
HOURS = 6.0                  # trail이 돌아보는 시간(h)
N_MIN = 40                   # trail이 쓰는 창의 최소 개수(모자라면 fleet 값). 6시간에 들 수 있는 창의 절반이다
A_LO, A_HI = 0.01, 0.20      # trailBound와 aci의 한계: fleet의 예산 1% 임계값(위)과 20% 임계값(아래)
GAMMA = 0.02                 # aci의 걸음
SENS_HOURS = (3.0, 12.0)
SENS_GAMMA = (0.005, 0.05)
PRIME_PERIOD = 300.0         # s, 길들이기 흔들림의 주기
PRIME_RATES = (0.1, 0.2, 0.3, 0.5)   # m/s, 길들이기 흔들림의 속도 진폭
PRIME_RAMPS = ((0.5, 6.0, 6.0), (1.0, 6.0, 6.0), (0.5, 6.0, 24.0))   # 천천히 키우는 길들이기: (끝 진폭 m/s, 기다림 h, 키움 h)
BACK_A = 0.01                # trailSplit에서 고정 임계값이 쓰는 예산
KINDS = rs.CAL_KINDS         # rule, cusum, fused, ml, plugin
KEYS = ("rule", "cusum", "fused_thr", "fused_h", "ml", "plugin")   # 임계값 이름
STAT_OF = {"rule": "rule", "cusum": "cusum", "fused_thr": "rule", "fused_h": "cusum", "ml": "ml", "plugin": "plugin"}
HALF = ("fused_thr", "fused_h")      # 결합 탐지기의 두 임계값은 저마다 예산의 절반을 쓴다
RULES = ("sim", "simChannel", "fleet", "trail", "trailBound", "trailSim", "trailSplit", "aci",
         "zoneFleet", "trailFloor", "trailZone")
TRAILS = ("trail", "trailBound", "trailSim", "trailSplit", "trailFloor", "trailZone")   # 지난 창이 모자라면 고정값을 쓰는 규칙
FLOOR_ZONES = ("harbor",)    # trailFloor가 zoneFleet 아래로 내려가지 않는 해역 종류
ZONE_REF_MIN = 40            # zoneFleet을 정하는 다른 항해 창의 최소 개수(모자라면 fleet 값)
OPEN_SHARE = 0.5             # 지난 창의 이 비율 이상이 넓은 바다면 "넓은 바다에서 들어온" 창으로 본다
SENS_ZONE_NMIN = 20          # trailZone의 최소 창 개수를 바꿔 보는 값(CUSUM의 5% 분위수가 정해지는 가장 작은 수)
ZONES = ("open", "harbor", "channel")
B = 2000
PERMS = 2000
BLOCK_HOURS = 6.0
SEED = rs.SEED


# --- 임계값 규칙 ---------------------------------------------------------------------------------------------

def conformal(x, a):
    """표본 x에서 고른 임계값. 새 값이 이를 넘을 확률이 (표본과 바꿔 놓을 수 있으면) a 이하다.

    작은 쪽에서 ⌈(n + 1)(1 − a)⌉번째 값이다. 그 번호가 n을 넘으면 inf(경보하지 않음)다.
    """
    x = np.sort(np.asarray(x, dtype=float))
    k = math.ceil((x.size + 1) * (1.0 - a) - 1e-9)
    return float("inf") if k > x.size else float(x[k - 1])


def level(key, a):
    return a / 2.0 if key in HALF else a


def fleet_thresholds(clean, voy, a=ALPHA):
    """항해마다 그 항해를 뺀 나머지 창에서 정한 임계값. 반환: {임계값 이름: (N,)}."""
    voy = np.asarray(voy)
    out = {k: np.empty(voy.size) for k in KEYS}
    for v in np.unique(voy):
        own = voy == v
        for k in KEYS:
            out[k][own] = conformal(clean[STAT_OF[k]][~own], level(k, a))
    return out


def zone_thresholds(clean, voy, zone, fleet, a=ALPHA, n_min=ZONE_REF_MIN):
    """항해마다, 그 항해를 뺀 나머지 항해의 같은 해역 종류 창에서 정한 임계값. 그런 창이 n_min보다 적으면 fleet 값."""
    voy, zone = np.asarray(voy), np.asarray(zone)
    out = {k: np.array(fleet[k], dtype=float) for k in KEYS}
    for v in np.unique(voy):
        for z in np.unique(zone[voy == v]):
            ref, own = (voy != v) & (zone == z), (voy == v) & (zone == z)
            if ref.sum() < n_min:
                continue
            for k in KEYS:
                out[k][own] = conformal(clean[STAT_OF[k]][ref], level(k, a))
    return out


def history(voy, t0, hours, length):
    """창마다 같은 항해의 지난 hours 시간 안에서, 그 창이 시작하기 전에 끝난 창의 번호 목록."""
    voy, t0 = np.asarray(voy), np.asarray(t0, dtype=float)
    out = [np.empty(0, dtype=int)] * voy.size
    for v in np.unique(voy):
        idx = np.flatnonzero(voy == v)
        idx = idx[np.argsort(t0[idx], kind="stable")]
        ts = t0[idx]
        lo = np.searchsorted(ts, ts - hours * 3600.0, side="left")
        hi = np.searchsorted(ts, ts - length, side="right")
        for j, i in enumerate(idx):
            out[i] = idx[lo[j]:hi[j]]
    return out


def min_windows(hours, stride=STRIDE):
    """돌아보는 시간에 들 수 있는 창의 절반(6시간, 간격 270 s면 40개)."""
    return int(round(hours * 3600.0 / stride / 2.0))


def trail_one(x, voy, t0, fleet, hours=HOURS, n_min=N_MIN, a=ALPHA, length=LENGTH, same=None):
    """통계 하나(x: (N,))의 trail 임계값. 지난 창이 n_min보다 적으면 fleet 값. 반환: (임계값 (N,), fleet 값을 쓴 창).

    same(이름표 (N,))을 주면 지난 창 가운데 지금 창과 이름표가 같은 것만 쓴다.
    """
    out = np.array(fleet, dtype=float)
    fallback = np.ones(out.size, dtype=bool)
    for i, hist in enumerate(history(voy, t0, hours, length)):
        if same is not None:
            hist = hist[same[hist] == same[i]]
        if hist.size >= n_min:
            out[i] = conformal(np.asarray(x)[hist], a)
            fallback[i] = False
    return out, fallback


def trail_thresholds(clean, voy, t0, fleet, hours=HOURS, n_min=N_MIN, a=ALPHA, length=LENGTH, same=None):
    """같은 항해의 지난 hours 시간에 끝난 창에서 정한 임계값. 창이 n_min보다 적으면 fleet 값.

    반환: ({임계값 이름: (N,)}, fleet 값을 쓴 창 (N,)).
    """
    out, fallback = {}, None
    same = None if same is None else np.asarray(same)
    for k in KEYS:
        out[k], fallback = trail_one(clean[STAT_OF[k]], voy, t0, fleet[k], hours, n_min, level(k, a), length, same)
    return out, fallback


def floor_thresholds(thr, floor, zone, zones=FLOOR_ZONES):
    """zones에 든 해역 종류에서는 floor 아래로 내려가지 않는 임계값. 반환: (임계값, floor를 쓴 창)."""
    m = np.isin(np.asarray(zone), zones)
    out = {k: np.where(m, np.maximum(thr[k], floor[k]), thr[k]) for k in KEYS}
    return out, m & (floor["cusum"] > thr["cusum"])


def open_share(voy, t0, zone, hours=HOURS, length=LENGTH):
    """창마다 지난 창 가운데 넓은 바다였던 것의 비율. 지난 창이 없으면 nan."""
    zone = np.asarray(zone)
    return np.array([float((zone[h] == "open").mean()) if h.size else np.nan for h in history(voy, t0, hours, length)])


def aci_one(own, ref, voy, t0, gamma=GAMMA, a=ALPHA, lo=A_LO, hi=A_HI, length=LENGTH):
    """통계 하나의 aci 임계값. own은 그 배가 보는 통계, ref는 fleet 분포다. 반환: (임계값 (N,), 수준 (N,))."""
    own, ref = {"x": np.asarray(own, dtype=float)}, {"x": np.asarray(ref, dtype=float)}
    thr, lev = _aci(own, ref, voy, t0, gamma, a, lo, hi, length, ("x",), ())
    return thr["x"], lev["x"]


def bound_thresholds(thr, lower, upper):
    """임계값을 [lower, upper]로 자른다. 반환: (자른 값, 아래 한계에 걸린 창, 위 한계에 걸린 창). 둘은 CUSUM 기준이다."""
    out = {k: np.clip(thr[k], lower[k], upper[k]) for k in KEYS}
    return out, thr["cusum"] < lower["cusum"], thr["cusum"] > upper["cusum"]


def combine(a, b):
    """두 임계값을 함께 쓴다(하나라도 넘으면 경보). 통계가 같으므로 낮은 쪽이 임계값이다."""
    return {k: np.minimum(a[k], b[k]) for k in KEYS}


def aci_thresholds(own, ref, voy, t0, gamma=GAMMA, a=ALPHA, lo=A_LO, hi=A_HI, length=LENGTH):
    """fleet 분포에서 고르는 수준을 경보에 따라 옮긴 임계값.

    own은 그 배가 실제로 보는 통계(길들이기가 있으면 흔들린 값), ref는 fleet 분포(흔들림 없는 값)다.
    수준은 탐지기 종류마다 따로 움직인다. 반환: ({임계값 이름: (N,)}, {종류: 수준 (N,)}).
    """
    return _aci(own, ref, voy, t0, gamma, a, lo, hi, length, rs.STATS, ("fused",))


def _aci(own, ref, voy, t0, gamma, a, lo, hi, length, stats, combined):
    voy, t0 = np.asarray(voy), np.asarray(t0, dtype=float)
    thr = {k: np.empty(voy.size) for k in (KEYS if combined else stats)}
    lev = {k: np.empty(voy.size) for k in tuple(stats) + tuple(combined)}
    for v in np.unique(voy):
        idx = np.flatnonzero(voy == v)
        idx = idx[np.argsort(t0[idx], kind="stable")]
        other = voy != v
        srt = {s: np.sort(ref[s][other]) for s in stats}

        def q(stat, level_):
            x = srt[stat]
            k = math.ceil((x.size + 1) * (1.0 - level_) - 1e-9)
            return float("inf") if k > x.size else float(x[k - 1])

        for kind in tuple(stats) + tuple(combined):
            cur, done = a, 0
            alarms = np.zeros(idx.size, dtype=bool)
            for j, i in enumerate(idx):
                while done < j and t0[idx[done]] + length <= t0[i]:      # 이미 끝난 창의 결과만 돌려받는다
                    cur = min(hi, max(lo, cur + gamma * (a - float(alarms[done]))))
                    done += 1
                lev[kind][i] = cur
                if kind == "fused":
                    t, h = q("rule", cur / 2.0), q("cusum", cur / 2.0)
                    thr["fused_thr"][i], thr["fused_h"][i] = t, h
                    alarms[j] = own["rule"][i] > t or own["cusum"][i] > h
                else:
                    thr[kind][i] = q(kind, cur)
                    alarms[j] = own[kind][i] > thr[kind][i]
    return thr, lev


def outcomes(st, thr):
    """창마다의 임계값 thr({임계값 이름: (N,)})에서 종류마다 (오경보 (N,), 탐지 (N, 속도), 놓침 (N, 속도)).

    탐지는 위조 시작 뒤의 첫 경보, 놓침은 창 끝까지 경보가 없는 것이다. 나머지는 위조 시작 앞에 이미 경보한 창이다.
    """
    c, pre, post = st["clean"], st["pre"], st["post"]
    out = {}
    for k in rs.STATS:
        t = thr[k][:, None]
        out[k] = (c[k] > thr[k], (pre[k] <= t) & (post[k] > t), (pre[k] <= t) & (post[k] <= t))
    t, h = thr["fused_thr"][:, None], thr["fused_h"][:, None]
    quiet = (pre["rule"] <= t) & (pre["cusum"] <= h)
    over = (post["rule"] > t) | (post["cusum"] > h)
    out["fused"] = ((c["rule"] > thr["fused_thr"]) | (c["cusum"] > thr["fused_h"]), quiet & over, quiet & ~over)
    return out


def all_rules(st, ref, voy, t0, fixed, zone, hours=HOURS, gamma=GAMMA):
    """규칙마다의 임계값과 곁들인 정보. st는 그 배가 보는 통계, ref는 fleet 분포를 만드는 통계(위조 없는 창)."""
    n = np.asarray(voy).size
    thr, info = {}, {}
    for name in ("sim", "simChannel"):
        thr[name] = {k: np.full(n, float(fixed[name][k])) for k in KEYS}
    fleet = fleet_thresholds(ref, voy)
    thr["fleet"] = fleet
    thr["trail"], fb = trail_thresholds(st["clean"], voy, t0, fleet, hours)
    info["trail"] = {"fallback": fb}
    lower, upper = fleet_thresholds(ref, voy, A_HI), fleet_thresholds(ref, voy, A_LO)
    thr["trailBound"], at_lo, at_hi = bound_thresholds(thr["trail"], lower, upper)
    info["trailBound"] = {"fallback": fb, "atLower": at_lo, "atUpper": at_hi}
    thr["trailSim"] = combine(thr["trail"], thr["simChannel"])
    info["trailSim"] = {"fallback": fb, "atUpper": thr["trail"]["cusum"] > thr["simChannel"]["cusum"]}
    part = fleet_thresholds(ref, voy, ALPHA - BACK_A)
    t_part, _ = trail_thresholds(st["clean"], voy, t0, part, hours, a=ALPHA - BACK_A)
    back = upper if BACK_A == A_LO else fleet_thresholds(ref, voy, BACK_A)
    thr["trailSplit"] = combine(t_part, back)
    info["trailSplit"] = {"fallback": fb, "atUpper": t_part["cusum"] > back["cusum"]}
    thr["zoneFleet"] = zone_thresholds(ref, voy, zone, fleet)
    thr["trailFloor"], at_floor = floor_thresholds(thr["trail"], thr["zoneFleet"], zone)
    info["trailFloor"] = {"fallback": fb, "atFloor": at_floor}
    thr["trailZone"], fbz = trail_thresholds(st["clean"], voy, t0, thr["zoneFleet"], hours, same=zone)
    info["trailZone"] = {"fallback": fbz}
    thr["aci"], lev = aci_thresholds(st["clean"], ref, voy, t0, gamma)
    info["aci"] = {"atLower": lev["cusum"] >= A_HI - 1e-12, "atUpper": lev["cusum"] <= A_LO + 1e-12, "level": lev["cusum"]}
    return thr, info


# --- 자료 ----------------------------------------------------------------------------------------------------

def collect(data_root, voyages=None):
    """항해마다 창과 해역 종류를 모은다. 반환: gps, vel (N, L, 2), 항해, 시작 시각, 해역 종류 (N,)."""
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


def prime_offsets(t0, length, rate, period=PRIME_PERIOD, gain=None):
    """길들이기 흔들림(m). 동쪽 성분만 있고 절대 시각을 따라 이어진다. gain은 진폭에 곱하는 값 (N, L)이다. (N, L, 2)."""
    t = np.asarray(t0, dtype=float)[:, None] + np.arange(length)[None, :]
    amp = rate * period / (2.0 * math.pi)
    out = np.zeros((t.shape[0], length, 2))
    out[..., 0] = amp * np.sin(2.0 * math.pi * t / period) * (1.0 if gain is None else gain)
    return out


def prime_gain(voy, t0, length, wait_h, ramp_h):
    """천천히 키우는 길들이기의 진폭 비율 (N, L). 항해의 첫 창에서 wait_h 뒤에 0에서 시작해 ramp_h 동안 1까지 오른다."""
    voy, t0 = np.asarray(voy), np.asarray(t0, dtype=float)
    first = np.empty(t0.size)
    for v in np.unique(voy):
        first[voy == v] = t0[voy == v].min()
    t = t0[:, None] + np.arange(length)[None, :] - first[:, None] - wait_h * 3600.0
    return np.clip(t / (ramp_h * 3600.0), 0.0, 1.0)


def stats_by_voyage(gps, vel, voy, plugin, params, rates=RATES):
    """항해마다 따로 통계를 모은다(위조 계획이 항해별 평가와 같은 시드 1을 쓴다)."""
    parts = {"clean": {k: np.empty(voy.size) for k in rs.STATS},
             "pre": {k: np.empty((voy.size, len(rates))) for k in rs.STATS},
             "post": {k: np.empty((voy.size, len(rates))) for k in rs.STATS}}
    for v in np.unique(voy):
        sel = np.flatnonzero(voy == v)
        st = rr.window_stats(gps[sel], vel[sel], plugin, params, rates)
        for a in parts:
            for k in rs.STATS:
                parts[a][k][sel] = st[a][k]
    return parts


def fixed_thresholds(data_root):
    """고정 임계값 둘(random, channel 프로필). channel의 칼만 값은 설계가 다른 플러그인이라 쓰지 않는다(inf)."""
    plugin = tb._use_plugin("random", data_root)
    params = detectors.params_for(None, profile="random")
    sim = rr.fixed_thresholds(params, plugin)
    ch = rr.fixed_thresholds(detectors.params_for(None, profile="channel"), plugin)
    ch["plugin"] = float("inf")
    return plugin, params, {"sim": sim, "simChannel": ch}


# --- 요약 ----------------------------------------------------------------------------------------------------

def _rate(x):
    k, n = int(np.sum(x)), int(np.size(x))
    if n == 0:
        return {"rate": None, "k": 0, "n": 0}
    lo, hi = wilson(k, n)
    return {"rate": round(k / n, 6), "k": k, "n": n, "wilson": [round(lo, 4), round(hi, 4)]}


class Boot:
    """항해 안에서 시간 블록을 재표집한 95% 구간. 규칙과 탐지기가 같은 재표집을 쓴다."""

    def __init__(self, voy, t0, b=B, hours=BLOCK_HOURS, seed=SEED):
        self.inv, bv = rs.block_ids(voy, t0, hours)
        self.nb = bv.size
        self.w = rs.block_weights(bv, b, np.random.default_rng(seed))

    def ci(self, x, mask=None):
        m = np.ones(self.inv.size, dtype=bool) if mask is None else mask
        if not m.any():
            return None
        s = np.bincount(self.inv[m], weights=np.asarray(x, dtype=float)[m], minlength=self.nb)
        c = np.bincount(self.inv[m], minlength=self.nb).astype(float)
        den = self.w @ c
        ok = den > 0
        return rs.interval((self.w @ s)[ok] / den[ok])


def summarise(out, voy, t0, zone, boot, rates=RATES, between=True, perms=PERMS, b=B):
    """규칙 하나의 결과(종류마다 (오경보, 탐지))를 해역 종류와 항해로 나눠 요약한다."""
    res = {}
    masks = {"all": np.ones(voy.size, dtype=bool), **{z: zone == z for z in ZONES}}
    for kind, (fa, det, miss) in out.items():
        row = {}
        for zname, m in masks.items():
            if not m.any():
                continue
            d = det[m].mean(axis=0)
            c = rs.crossing(d, rates)
            cell = {"fa": _rate(fa[m]), "faBlockCi": boot.ci(fa, m),
                    "detect": [round(float(x), 6) for x in d],
                    "detectBlockCi": [boot.ci(det[:, j], m) for j in range(len(rates))],
                    "miss": [round(float(x), 6) for x in miss[m].mean(axis=0)],
                    "crossing": None if not np.isfinite(c) else float(c), "blind": round(float(miss[m, -1].mean()), 6)}
            per = [(float(fa[m & (voy == v)].mean()), int((m & (voy == v)).sum())) for v in np.unique(voy[m])]
            cell["voyageFa"] = {"min": round(min(p for p, _ in per), 6), "max": round(max(p for p, _ in per), 6),
                                "voyages": len(per)}
            cell["byVoyage"] = {str(v): [int(fa[m & (voy == v)].sum()), int((m & (voy == v)).sum())] for v in np.unique(voy[m])}
            big = [p for p, k in per if k >= 80]
            if big:
                cell["voyageFa80"] = {"min": round(min(big), 6), "max": round(max(big), 6), "voyages": len(big)}
            if between and kind == "cusum":
                bt = vv.between(fa[m], voy[m], t0[m], hours=1.0, perms=perms, b=b, rng=np.random.default_rng(SEED))
                cell["between"] = {k: bt.get(k) for k in ("tau", "p", "clusterCi", "leaveOneOut", "voyages")}
            row[zname] = cell
        res[kind] = row
    return res


def thr_summary(thr, info, zone):
    """CUSUM 임계값의 분포와, 규칙이 fleet 값이나 한계에 걸린 창의 비율."""
    out = {}
    for name, t in thr.items():
        h = t["cusum"]
        row = {"cusumH": {z: [round(float(np.quantile(h[m], q)), 3) for q in (0.05, 0.5, 0.95)]
                          for z, m in {"all": np.ones(h.size, dtype=bool), **{z: zone == z for z in ZONES}}.items() if m.any()}}
        for key in ("fallback", "atLower", "atUpper", "atFloor"):
            if key in info.get(name, {}):
                row[key] = round(float(info[name][key].mean()), 6)
        out[name] = row
    return out


def history_split(outs, info, zone):
    """trail 계열 규칙의 CUSUM 경보를 자기 항해 값을 쓴 창과 다른 항해 값을 쓴 창으로 나눈다(해역 종류마다)."""
    out = {}
    masks = {"all": np.ones(zone.size, dtype=bool), **{z: zone == z for z in ZONES}}
    def part(o, m):
        fa, det, miss = o
        d = _rate(fa[m])
        if m.any():
            d["detect"] = [round(float(x), 6) for x in det[m].mean(axis=0)]
            d["miss"] = [round(float(x), 6) for x in miss[m].mean(axis=0)]
        return d

    for name in TRAILS:
        o, fb = outs[name]["cusum"], info[name]["fallback"]
        out[name] = {z: {"own": part(o, m & ~fb), "fleet": part(o, m & fb)} for z, m in masks.items() if m.any()}
    return out


HARBOUR_RULES = ("fleet", "trail", "trailBound", "zoneFleet", "trailFloor", "trailZone")


def harbour_split(outs, info, voy, t0, zone, rules=HARBOUR_RULES):
    """항만 접근 창의 CUSUM 결과를 지난 창의 모양으로 나눈다.

    fromOpen은 지난 창이 충분하고 그 절반 이상이 넓은 바다였던 창(넓은 바다에서 들어옴)이다.
    ownOther는 지난 창이 충분한 나머지, noHistory는 지난 창이 모자란 창(떠날 때나 자료가 끊긴 뒤)이다.
    """
    hb = np.asarray(zone) == "harbor"
    own = ~info["trail"]["fallback"]
    share = open_share(voy, t0, zone)
    with np.errstate(invalid="ignore"):
        from_open = own & (share >= OPEN_SHARE)
    masks = {"fromOpen": hb & from_open, "ownOther": hb & own & ~from_open, "noHistory": hb & ~own, "all": hb}

    voy = np.asarray(voy)

    def part(o, m):
        fa, det, miss = o
        d = _rate(fa[m])
        if m.any():
            d["detect"] = [round(float(x), 6) for x in det[m].mean(axis=0)]
            d["miss"] = [round(float(x), 6) for x in miss[m].mean(axis=0)]
            d["byVoyage"] = {str(v): [int(fa[m & (voy == v)].sum()), int((m & (voy == v)).sum())] for v in np.unique(voy[m])}
        return d

    return {name: {key: part(outs[name]["cusum"], m) for key, m in masks.items()} for name in rules}


def matched_fixed(st, mask, k):
    """mask 안의 창 모두에 CUSUM 임계값 하나를 써서 오경보 창이 k개 이하가 되는 가장 낮은 값과 그때의 결과.

    임계값을 재는 창에서 고르므로 배에서는 쓸 수 없다. 규칙이 얻은 것이 운용점을 옮긴 것뿐인지 보는 사후 기준선이다.
    """
    c = np.sort(st["clean"]["cusum"][mask])
    n = c.size
    if n == 0:
        return None
    h = float(c[n - k - 1]) if k < n else float("-inf")
    fa, det, miss = outcomes(st, {key: np.full(mask.size, h) for key in KEYS})["cusum"]
    return {"h": round(h, 3), "fa": _rate(fa[mask]), "detect": [round(float(x), 6) for x in det[mask].mean(axis=0)],
            "miss": [round(float(x), 6) for x in miss[mask].mean(axis=0)]}


def subset_view(pouts, outs, mask):
    """규칙마다 mask 안의 CUSUM 결과. primed는 길들인 자료, base는 같은 창의 길들이지 않은 자료다."""
    def part(o):
        fa, det, miss = o
        d = _rate(fa[mask])
        if mask.any():
            d["detect"] = [round(float(x), 6) for x in det[mask].mean(axis=0)]
            d["miss"] = [round(float(x), 6) for x in miss[mask].mean(axis=0)]
        return d

    return {name: {"primed": part(pouts[name]["cusum"]), "base": part(outs[name]["cusum"])} for name in RULES}


def check_detector(gps, vel, voy, st, fixed, params, rates=RATES):
    """고정 임계값에서 통계로 센 CUSUM 결과가 실제 탐지기의 경보 시각으로 센 결과와 같은지 본다."""
    h = fixed["sim"]["cusum"]
    for v in np.unique(voy):
        sel = np.flatnonzero(voy == v)
        pw = rv.evaluate(gps[sel], vel[sel], ["cusum"], list(rates), params, seed=1, per_window=True)["kinds"]["cusum"]["_perWindow"]
        fa = st["clean"]["cusum"][sel] > h
        det = (st["pre"]["cusum"][sel] <= h) & (st["post"]["cusum"][sel] > h)
        if not (np.array_equal(fa, pw["falseAlarm"]) and np.array_equal(det, pw["detect"])):
            return False
    return True


def run(data_root, b=B, perms=PERMS, windows=None, rates=RATES, prime_rates=PRIME_RATES, check=True,
        prime_ramps=PRIME_RAMPS):
    t_run = time.perf_counter()
    plugin, params, fixed = fixed_thresholds(data_root)
    gps, vel, voy, t0, zone = collect(data_root) if windows is None else windows
    n = voy.size
    boot = Boot(voy, t0, b)
    st = stats_by_voyage(gps, vel, voy, plugin, params, rates)
    print(f"창 {n}개의 통계를 모았습니다 ({time.perf_counter() - t_run:.0f} s)", file=sys.stderr, flush=True)
    match = check_detector(gps, vel, voy, st, fixed, params, rates) if check else None

    thr, info = all_rules(st, st["clean"], voy, t0, fixed, zone)
    outs = {name: outcomes(st, thr[name]) for name in RULES}
    rules = {name: summarise(outs[name], voy, t0, zone, boot, rates, perms=perms, b=b) for name in RULES}
    print(f"규칙 {len(RULES)}개를 쟀습니다 ({time.perf_counter() - t_run:.0f} s)", file=sys.stderr, flush=True)

    # 돌아보는 시간과 걸음을 바꿨을 때(CUSUM만 본다)
    sens = []
    for hours in SENS_HOURS:
        tr, fb = trail_thresholds(st["clean"], voy, t0, thr["fleet"], hours, min_windows(hours))
        s = summarise({"cusum": outcomes(st, tr)["cusum"]}, voy, t0, zone, boot, rates, between=False)
        sens.append({"rule": "trail", "hours": hours, "nMin": min_windows(hours), "fallback": round(float(fb.mean()), 6),
                     "cusum": s["cusum"]})
    for gamma in SENS_GAMMA:
        at, _ = aci_thresholds(st["clean"], st["clean"], voy, t0, gamma)
        s = summarise({"cusum": outcomes(st, at)["cusum"]}, voy, t0, zone, boot, rates, between=False)
        sens.append({"rule": "aci", "gamma": gamma, "cusum": s["cusum"]})
    # 해역 규칙: 같은 해역의 지난 창을 덜 요구할 때와, 좁은 수로에서도 아래를 막을 때(CUSUM만 본다)
    one = {"cusum": st["clean"]["cusum"]}
    tz, fbz = trail_one(one["cusum"], voy, t0, thr["zoneFleet"]["cusum"], HOURS, SENS_ZONE_NMIN, ALPHA, LENGTH, zone)
    s = summarise({"cusum": outcomes(st, {**thr["trailZone"], "cusum": tz})["cusum"]}, voy, t0, zone, boot, rates, between=False)
    sens.append({"rule": "trailZone", "nMin": SENS_ZONE_NMIN, "fallback": round(float(fbz.mean()), 6), "cusum": s["cusum"]})
    tf, _ = floor_thresholds(thr["trail"], thr["zoneFleet"], zone, ("harbor", "channel"))
    s = summarise({"cusum": outcomes(st, tf)["cusum"]}, voy, t0, zone, boot, rates, between=False)
    sens.append({"rule": "trailFloor", "zones": ["harbor", "channel"], "cusum": s["cusum"]})

    # 길들이기: 항해 내내 흔들림을 더한 자료에서 같은 규칙을 다시 돌린다. fleet 분포는 흔들림 없는 값이다.
    # 천천히 키우는 길들이기는 진폭이 다 자란 뒤의 창(full)과 자라는 동안의 창(build)을 따로 센다.
    # 견줄 때는 지난 창이 충분한 창(own)만 쓴다. 모자란 창은 어느 규칙에서나 고정 임계값이라 흔들림에 경보한다.
    prime = []
    own = ~info["trail"]["fallback"]
    plans = [(pr, None, None) for pr in prime_rates] + list(prime_ramps)
    for pr, wait_h, ramp_h in plans:
        gain = None if wait_h is None else prime_gain(voy, t0, gps.shape[1], wait_h, ramp_h)
        sp = stats_by_voyage(gps + prime_offsets(t0, gps.shape[1], pr, gain=gain), vel, voy, plugin, params, rates)
        pthr, pinfo = all_rules(sp, st["clean"], voy, t0, fixed, zone)
        pouts = {name: outcomes(sp, pthr[name]) for name in RULES}
        full = np.ones(n, dtype=bool) if gain is None else gain[:, 0] >= 1.0
        row = {"rate": pr, "amplitude": round(pr * PRIME_PERIOD / (2 * math.pi), 2), "waitHours": wait_h, "rampHours": ramp_h,
               "rules": {name: summarise(pouts[name], voy, t0, zone, boot, rates, between=False) for name in RULES},
               "thresholds": thr_summary(pthr, pinfo, zone), "historySplit": history_split(pouts, pinfo, zone),
               "view": {"full": subset_view(pouts, outs, own & full)}}
        if gain is not None:
            row["view"]["build"] = subset_view(pouts, outs, own & (gain[:, -1] > 0.0) & ~full)
        prime.append(row)
        lab = f"{pr:g} m/s" if gain is None else f"{pr:g} m/s까지 천천히"
        print(f"길들이기 {lab} ({time.perf_counter() - t_run:.0f} s)", file=sys.stderr, flush=True)

    names = sorted(set(voy.tolist()))
    return {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "antenna": tb.ANTENNA,
            "length": LENGTH, "stride": STRIDE, "rates": list(rates), "alpha": ALPHA, "hours": HOURS, "nMin": N_MIN,
            "aLo": A_LO, "aHi": A_HI, "gamma": GAMMA, "backA": BACK_A, "primePeriod": PRIME_PERIOD, "plugin": plugin,
            "bootstrap": b, "perms": perms, "blockHours": BLOCK_HOURS, "rngSeed": SEED, "windows": n,
            "voyages": {v: int((voy == v).sum()) for v in names},
            "zones": {z: int((zone == z).sum()) for z in ZONES},
            "fixedThresholds": {r: {k: (None if not np.isfinite(x) else x) for k, x in t.items()} for r, t in fixed.items()},
            "matchesDetector": match,
            "rules": rules, "thresholds": thr_summary(thr, info, zone), "historySplit": history_split(outs, info, zone),
            "harbourSplit": harbour_split(outs, info, voy, t0, zone), "openShare": OPEN_SHARE,
            "harbourMatched": {name: matched_fixed(st, zone == "harbor", int(outs[name]["cusum"][0][zone == "harbor"].sum()))
                               for name in HARBOUR_RULES},
            "harbourThresholds": {name: {str(v): round(float(np.median(thr[name]["cusum"][(voy == v) & (zone == "harbor")])), 3)
                                         for v in names if ((voy == v) & (zone == "harbor")).any()}
                                  for name in HARBOUR_RULES},
            "sensitivity": sens, "priming": prime,
            "seconds": round(time.perf_counter() - t_run, 1)}


# --- 보고서 -------------------------------------------------------------------------------------------------

RLAB = {"sim": "시뮬 고정(random)", "simChannel": "시뮬 고정(channel)", "fleet": "다른 항해 고정", "trail": "지난 6시간",
        "trailBound": "지난 6시간, 한계", "trailSim": "지난 6시간 + 시뮬 고정(channel)",
        "trailSplit": "지난 6시간(4%) + 다른 항해 고정(1%)", "aci": "수준 옮기기",
        "zoneFleet": "다른 항해 고정(해역별)", "trailFloor": "지난 6시간, 항만에서 아래 막음",
        "trailZone": "같은 해역의 지난 6시간"}
KLAB = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "plugin": "칼만"}
ZLAB = {"all": "전체", **rp.ZONE_NAMES}


def _pc(x, nd=1):
    return "-" if x is None else f"{x * 100:.{nd}f}"


def _ci(c):
    return "-" if c is None else f"{_pc(c[0])}~{_pc(c[1])}"


def _cr(c):
    return "-" if c is None else f"{c:g}"


def _fa(cell):
    return f"{_pc(cell['fa']['rate'])} ({_ci(cell['faBlockCi'])})"


def report_md(res):
    rates = res["rates"]
    zs = ["all"] + [z for z in ZONES if res["zones"][z]]
    L = ["# 배 위에서 임계값을 맞추는 규칙", "",
         f"- 생성: {res['createdAt']}, 창 {res['windows']}개(항해 {len(res['voyages'])}개, {res['length']} s, 간격 {res['stride']} s)",
         "- 해역 종류별 창: " + ", ".join(f"{rp.ZONE_NAMES[z]} {k}" for z, k in res["zones"].items()),
         f"- 예산 {res['alpha'] * 100:g}%, 지난 {res['hours']:g}시간, 최소 창 {res['nMin']}개, 한계는 다른 항해의 예산 "
         f"{res['aHi'] * 100:g}%와 {res['aLo'] * 100:g}% 임계값, 걸음 {res['gamma']:g}",
         f"- 통계로 센 CUSUM 결과가 탐지기의 경보 시각으로 센 결과와 같은지: {res['matchesDetector']}",
         f"- 구간: 항해 안에서 {res['blockHours']:g}시간 블록을 재표집한 95% 구간({res['bootstrap']}번)", "",
         "## CUSUM 오경보", "", "칸은 %(블록 구간)이다. 항해별 범위는 창이 80개 이상인 항해의 최소와 최대다.", "",
         "| 규칙 | " + " | ".join(ZLAB[z] for z in zs) + " | 항해별 범위(전체) | 항해 사이 표준편차(%p), p |",
         "|---|" + "---|" * len(zs) + "---|---|"]
    for name in RULES:
        c = res["rules"][name]["cusum"]
        v80, bt = c["all"].get("voyageFa80"), c["all"].get("between") or {}
        L.append(f"| {RLAB[name]} | " + " | ".join(_fa(c[z]) for z in zs)
                 + f" | {'-' if not v80 else _pc(v80['min']) + '~' + _pc(v80['max'])} | "
                 + (f"{_pc(bt.get('tau'))}, {bt.get('p'):.3f}" if bt.get("p") is not None else "-") + " |")
    names = list(res["voyages"])
    L += ["", "## 항해마다의 CUSUM 오경보", "", "칸은 오경보 창 / 창이다.", "",
          "| 규칙 | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for name in RULES:
        bv = res["rules"][name]["cusum"]["all"]["byVoyage"]
        L.append(f"| {RLAB[name]} | " + " | ".join(f"{bv[v][0]} / {bv[v][1]}" for v in names) + " |")
    pick = [j for j, r in enumerate(rates) if r in (0.3, 0.5, 0.8)]
    L += ["", "## CUSUM 탐지", "", "칸은 " + ", ".join(f"{rates[j]:g}" for j in pick) + " m/s의 탐지율(%)과 90% 하한(m/s)이다.", "",
          "| 규칙 | " + " | ".join(ZLAB[z] for z in zs) + " |", "|---|" + "---|" * len(zs)]
    for name in RULES:
        c = res["rules"][name]["cusum"]
        L.append(f"| {RLAB[name]} | " + " | ".join(
            " / ".join(_pc(c[z]["detect"][j], 0) for j in pick) + f", {_cr(c[z]['crossing'])}" for z in zs) + " |")
    L += ["", "## 탐지기마다(전체 창)", "", "칸은 오경보 %, 0.5 m/s 탐지율 %, 90% 하한이다.", "",
          "| 규칙 | " + " | ".join(KLAB[k] for k in KINDS) + " |", "|---|" + "---|" * len(KINDS)]
    j5 = rates.index(0.5)
    for name in RULES:
        r = res["rules"][name]
        L.append(f"| {RLAB[name]} | " + " | ".join(
            "-" if (name == "simChannel" and k == "plugin") else
            f"{_pc(r[k]['all']['fa']['rate'])}, {_pc(r[k]['all']['detect'][j5], 0)}, {_cr(r[k]['all']['crossing'])}" for k in KINDS) + " |")
    L += ["", "## CUSUM 임계값 h", "", "칸은 5%, 50%, 95% 지점이다.", "",
          "| 규칙 | " + " | ".join(ZLAB[z] for z in zs) + " | 다른 항해 값을 쓴 창 % | 아래 한계 % | 위 한계 % |",
          "|---|" + "---|" * len(zs) + "---:|---:|---:|"]
    for name in RULES:
        t = res["thresholds"][name]
        L.append(f"| {RLAB[name]} | " + " | ".join(" / ".join(f"{x:.1f}" for x in t["cusumH"][z]) for z in zs)
                 + f" | {_pc(t.get('fallback'))} | {_pc(t.get('atLower'))} | {_pc(t.get('atUpper'))} |")
    def _kn(d):
        return f"{_pc(d['rate'])} ({d['k']} / {d['n']})"

    hs = res["historySplit"]["trail"]
    L += ["", f"지난 {res['hours']:g}시간 규칙의 CUSUM 오경보 %를 임계값이 어디서 왔는지로 나눈 것이다.", "",
          "| 임계값 | " + " | ".join(ZLAB[z] for z in zs) + " |", "|---|" + "---|" * len(zs),
          "| 자기 항해의 지난 창 | " + " | ".join(_kn(hs[z]["own"]) for z in zs) + " |",
          "| 다른 항해(지난 창이 모자람) | " + " | ".join(_kn(hs[z]["fleet"]) for z in zs) + " |"]
    L += ["", "## 임계값이 너무 높은 창", "",
          f"칸은 가장 빠른 위조({rates[-1]:g} m/s)에도 경보가 없던 창의 %다(전체 / 좁은 수로).", "",
          "| 규칙 | " + " | ".join(KLAB[k] for k in KINDS) + " |", "|---|" + "---|" * len(KINDS)]
    for name in RULES:
        r = res["rules"][name]
        L.append(f"| {RLAB[name]} | " + " | ".join(
            "-" if (name == "simChannel" and k == "plugin") else
            f"{_pc(r[k]['all']['blind'])} / {_pc(r[k]['channel']['blind']) if 'channel' in r[k] else '-'}" for k in KINDS) + " |")
    L += ["", "## 돌아보는 시간과 걸음", "", "CUSUM의 오경보 %(블록 구간)와 0.5 m/s 탐지율 %다.", "",
          "| 규칙 | " + " | ".join(f"{ZLAB[z]} 오경보" for z in zs) + " | " + " | ".join(f"{ZLAB[z]} 탐지" for z in zs) + " |",
          "|---|" + "---|" * (2 * len(zs))]
    for s in res["sensitivity"]:
        if s["rule"] == "trail":
            lab = f"지난 {s['hours']:g}시간(최소 {s['nMin']}개, 다른 항해 값 {_pc(s['fallback'])}%)"
        elif s["rule"] == "trailZone":
            lab = f"같은 해역의 지난 {res['hours']:g}시간(최소 {s['nMin']}개, 다른 항해 값 {_pc(s['fallback'])}%)"
        elif s["rule"] == "trailFloor":
            lab = "지난 6시간, " + "과 ".join(rp.ZONE_NAMES[z] for z in s["zones"]) + "에서 아래 막음"
        else:
            lab = f"수준 옮기기, 걸음 {s['gamma']:g}"
        L.append(f"| {lab} | " + " | ".join(_fa(s["cusum"][z]) for z in zs) + " | "
                 + " | ".join(_pc(s["cusum"][z]["detect"][j5], 0) for z in zs) + " |")
    if res.get("harbourSplit") and res["zones"].get("harbor"):
        hsp, hb = res["harbourSplit"], "harbor"
        parts = (("all", "항만 접근 전체"), ("fromOpen", "넓은 바다에서 들어옴"), ("ownOther", "지난 창이 충분한 나머지"),
                 ("noHistory", "지난 창이 모자람"))
        L += ["", "## 항만 접근", "",
              f"항만 접근 창 {res['zones'][hb]}개의 CUSUM 값이다. 넓은 바다에서 들어옴은 지난 창이 {res['nMin']}개 이상이고 "
              f"그 {res['openShare'] * 100:g}% 이상이 넓은 바다였던 창이다. 칸은 오경보 %(오경보 창 / 창)다.", "",
              "| 규칙 | " + " | ".join(lab for _, lab in parts) + " | 0.3 / 0.5 / 0.8 m/s 탐지(전체) | 놓침 0.5 / 0.8 m/s(전체) "
              "| 같은 오경보의 임계값 하나: h, 탐지 |", "|---|" + "---|" * (len(parts) + 3)]
        for name in hsp:
            c, mt = hsp[name], (res.get("harbourMatched") or {}).get(name)
            L.append(f"| {RLAB[name]} | " + " | ".join(_kn(c[k]) if c[k]["n"] else "-" for k, _ in parts) + " | "
                     + " / ".join(_pc(c["all"]["detect"][j], 0) for j in pick) + " | "
                     + " / ".join(_pc(c["all"]["miss"][j], 0) for j in pick[1:]) + " | "
                     + ("-" if not mt else f"{mt['h']:.1f}, " + " / ".join(_pc(mt["detect"][j], 0) for j in pick)) + " |")
        L += ["", "마지막 칸은 항만 접근 창 모두에 임계값 하나를 써서 같은 수의 오경보를 내게 했을 때다(재는 창에서 고른 사후 기준선).", "",
              "넓은 바다에서 들어온 창의 항해마다 오경보(오경보 창 / 창)다.", ""]
        fo = {name: hsp[name]["fromOpen"].get("byVoyage", {}) for name in hsp}
        fvs = sorted(next(iter(fo.values())))
        L += ["| 규칙 | " + " | ".join(fvs) + " |", "|---|" + "---|" * len(fvs)]
        for name in hsp:
            L.append(f"| {RLAB[name]} | " + " | ".join(f"{fo[name][v][0]} / {fo[name][v][1]}" for v in fvs) + " |")
        vs = sorted(res["harbourThresholds"][next(iter(hsp))])
        L += ["", "항해마다의 항만 접근 오경보(오경보 창 / 창)와 임계값 h의 중앙값이다.", "",
              "| 규칙 | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
        for name in hsp:
            bv = res["rules"][name]["cusum"][hb]["byVoyage"]
            L.append(f"| {RLAB[name]} | " + " | ".join(
                f"{bv[v][0]} / {bv[v][1]}, h {res['harbourThresholds'][name][v]:.1f}" for v in vs) + " |")
        L += ["", "같은 규칙의 전체 창 값이다(오경보 %와 블록 구간, 0.5 m/s 탐지율 %).", "",
              "| 규칙 | " + " | ".join(ZLAB[z] for z in zs) + " | 항해별 범위(전체) | 항해 사이 표준편차(%p), p |",
              "|---|" + "---|" * (len(zs) + 2)]
        for name in hsp:
            c = res["rules"][name]["cusum"]
            b = c["all"].get("between") or {}
            v80 = c["all"].get("voyageFa80")
            L.append(f"| {RLAB[name]} | " + " | ".join(f"{_fa(c[z])}, {_pc(c[z]['detect'][j5], 0)}" for z in zs) + " | "
                     + (f"{_pc(v80['min'])}~{_pc(v80['max'])}" if v80 else "-") + " | "
                     + (f"{b['tau'] * 100:.1f}, {b['p']:.3f}" if b.get("tau") is not None else "-") + " |")
    L += ["", "## 길들이기", "",
          f"항해 내내 GNSS 위치에 주기 {res['primePeriod']:g} s의 흔들림을 더했다. 칸은 CUSUM의 값이다. "
          "경보는 위조 없는(흔들림만 있는) 창의 경보 %, 탐지는 0.3 / 0.5 / 0.8 m/s의 탐지율 %, 놓침은 0.5 / 0.8 m/s 위조에 "
          "경보가 없던 창의 %다.", ""]
    def _plab(p):
        if p.get("waitHours") is None:
            return f"속도 진폭 {p['rate']:g} m/s (위치 진폭 {p['amplitude']:g} m)"
        return (f"{p['waitHours']:g}시간 뒤부터 {p['rampHours']:g}시간에 걸쳐 {p['rate']:g} m/s까지 키움 "
                f"(위치 진폭 {p['amplitude']:g} m)")

    L += ["### 요약: 지난 창이 충분한 창에서", "",
          "칸은 흔들림만 있을 때의 경보 %(흔들림이 없을 때), 0.5 / 0.8 m/s 위조의 놓침 %(흔들림이 없을 때)다. "
          "천천히 키운 경우는 진폭이 다 자란 뒤의 창이다.", ""]
    watch = [n for n in ("simChannel", "trail", "trailBound", "trailSim", "trailSplit", "aci") if n in RULES]
    for p in res["priming"]:
        v = p["view"]["full"]
        any_rule = v[watch[0]]["primed"]
        L += [f"{_plab(p)}, 창 {any_rule['n']}개:", "", "| 규칙 | 경보 | 놓침 0.5 m/s | 놓침 0.8 m/s |", "|---|---|---|---|"]
        for name in watch:
            a, b0 = v[name]["primed"], v[name]["base"]
            if not a["n"]:
                continue
            L.append(f"| {RLAB[name]} | {_pc(a['rate'])} ({_pc(b0['rate'])}) | "
                     + " | ".join(f"{_pc(a['miss'][j], 0)} ({_pc(b0['miss'][j], 0)})" for j in pick[1:]) + " |")
        if "build" in p["view"] and p["view"]["build"][watch[0]]["primed"]["n"]:
            bv = p["view"]["build"]
            L += ["", f"진폭이 자라는 동안의 창 {bv[watch[0]]['primed']['n']}개에서 경보 %(흔들림이 없을 때): "
                  + ", ".join(f"{RLAB[name]} {_pc(bv[name]['primed']['rate'])} ({_pc(bv[name]['base']['rate'])})" for name in watch)
                  + "."]
        L.append("")
    for p in res["priming"]:
        L += [f"### {_plab(p)}", "",
              "| 규칙 | " + " | ".join(f"{ZLAB[z]} 경보" for z in zs) + " | " + " | ".join(f"{ZLAB[z]} 탐지" for z in zs)
              + " | 놓침(전체) | h 중앙값(전체) |", "|---|" + "---|" * (2 * len(zs)) + "---|---:|"]
        for name in RULES:
            c = p["rules"][name]["cusum"]
            L.append(f"| {RLAB[name]} | " + " | ".join(_pc(c[z]["fa"]["rate"]) for z in zs) + " | "
                     + " | ".join(" / ".join(_pc(c[z]["detect"][j], 0) for j in pick) for z in zs)
                     + " | " + " / ".join(_pc(c["all"]["miss"][j], 0) for j in pick[1:])
                     + f" | {p['thresholds'][name]['cusumH']['all'][1]:.1f} |")
        ph = p["historySplit"]["trail"]["all"]
        L += ["", f"지난 {res['hours']:g}시간 규칙의 경보는 자기 항해 값을 쓴 창에서 {_kn(ph['own'])}%, "
              f"다른 항해 값을 쓴 창에서 {_kn(ph['fleet'])}%다. 자기 항해 값을 쓴 창의 탐지는 "
              + " / ".join(_pc(ph["own"]["detect"][j], 0) for j in pick) + "%, 놓침은 "
              + " / ".join(_pc(ph["own"]["miss"][j], 0) for j in pick[1:]) + "%다.", ""]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="onboard_cal", description="배 위에서 임계값을 맞추는 규칙을 실측 항해로 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "onboard.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 onboard.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
