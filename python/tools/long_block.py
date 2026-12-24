#!/usr/bin/env python3
"""긴 구간 지표를 온라인 감시로 쓸 때의 값: 다른 항해로 정한 임계값과 경보 시각.

docs/threat-model.md §5.1은 긴 구간 지표(이웃한 두 600 s 구간의 평균 겉보기 조류 차)를 창 전체로 한 번 셈했고,
임계값을 같은 창의 95% 지점으로 정했다. 이 도구는 두 가지를 바꿔 다시 잰다(§5.2).

1. 인과적 평가: 지표를 초마다 그 초까지의 자료로만 셈한다. 처음 임계값을 넘은 초가 경보 시각이다.
   경보가 위조 시작 앞인지, 끄는 동안(끈 거리 300 m 전)인지, 그 뒤인지로 나눈다(threat_bounds.exclusive_outcomes).
   300 m 전의 경보는 위조가 300 m에서 멈추든 멈추지 않든 같다. 그 뒤의 경보만 다르다. 둘 다 적는다.
2. 독립 보정: 창마다 임계값을 그 창이 속한 항해를 뺀 나머지 항해의 위조 없는 창에서 정한다.
   나머지 항해의 창마다 감시 구간의 지표 최댓값을 구하고, 그 (1 − α) 분위수를 쓴다.

창은 넓은 바다의 90분(5,400 s) 창이다. 지표는 앞 구간 둘 + 30 s가 차야 값이 나온다. 구간 길이 300, 600, 900 s의 지표가
모두 값을 갖는 1,830 s부터 감시한 것으로 친다. 위조는 1,860~2,100 s에 시작한다. 위조 시작 앞에 깨끗한 기준 구간이
있는 경우다. 내장 CUSUM은 같은 창의 1,800 s에서 새로 시작해 같은 위조를 본다(시작 뒤 60~300 s에 위조가 시작한다).

CUSUM은 두 가지로 적는다. "CUSUM(시뮬 임계값)"은 지금 쓰는 임계값(시뮬레이터 보정값)이다. "CUSUM(다른 항해)"는
긴 구간 지표와 똑같이 다른 항해의 위조 없는 창에서 정한 임계값이다. 둘째가 같은 보정 방법끼리의 비교다.
"합"은 CUSUM(다른 항해)과 600 s 지표를 저마다 목표의 절반(2.5%)으로 보정해, 먼저 울린 쪽을 경보로 삼은 것이다.

배 위 규칙: 임계값을 배 위에서 맞추는 두 규칙(tools/onboard_cal.py의 trail과 aci)도 같은 창에 적용한다.
trail은 같은 항해의 지난 24시간에 끝난 창의 최댓값에서 임계값을 정하고(창이 24개보다 적으면 다른 항해의 값),
aci는 다른 항해의 분포에서 고르는 수준을 경보에 따라 옮긴다. 600 s 지표와 CUSUM에만 잰다.
trailSplit은 적응 임계값과 고정 임계값을 함께 쓴다. trail(예산 4%)과 다른 항해의 예산 1% 임계값 가운데 낮은 쪽이다.

사용:
  python -I tools/long_block.py -o ../results/long-block
"""
import argparse
import datetime
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from spoofguard import detectors, numfmt  # noqa: E402
from spoofguard.calibrate import wilson  # noqa: E402
import onboard_cal as oc  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.long-block/1"
LENGTH = 5400                                  # s, 창 길이
STRIDE = 1800                                  # s, 창 간격
BLOCKS = (300, 600, 900)                       # s, 견주는 구간 길이
MAIN = 600                                     # s, 기준 구간 길이(§5.1과 같다)
EVAL0 = 2 * max(BLOCKS) + 2 * tb.SMOOTH        # s, 감시를 시작한 것으로 치는 초(1,830)
DET0 = EVAL0 - 30                              # s, 내장 탐지기를 새로 시작하는 초(1,800)
ONSET = (EVAL0 + 30, EVAL0 + 270)              # s, 위조 시작 범위(1,860~2,100)
ALPHAS = (0.02, 0.025, 0.05, 0.10)             # 창 하나(감시 약 1시간)에서 경보가 날 확률의 목표
ALPHA = 0.05
HALF = ALPHA / 2                               # "합"의 두 검정에 나눠 주는 목표
SHAPES = (tuple(("step", v) for v in (0.15, 0.2, 0.25, 0.3, 0.4, 0.5))
          + tuple(("ramp", a) for a in (1e-4, 2e-4, 3e-4, 4e-4, 5e-4, 1e-3, 2e-3)))
CAP = tb.CAP                                   # m, 끄는 거리 상한
CHECK_EVERY = 300                              # s, 창이 넓은 바다에 있는지 보는 간격
BLOCK_HOURS = 6.0                              # 재표집 블록(시간)
B = 2000
SEED = rs.SEED
CHUNK = 32                                     # 중앙값을 한 번에 셈하는 창 수(메모리)
ONBOARD_HOURS = 24.0                           # 배 위 규칙 trail이 돌아보는 시간(h)
ONBOARD_RULES = ("lovo", "trail", "trailSplit", "aci")
HORIZONS = (570, 1200, 1800, 2400)             # s, 임계값이 감시 시간에 따라 얼마나 달라지는지 볼 감시 시간


def online_series(r, block, length, smooth=tb.SMOOTH):
    """다듬은 줄 r(tb.smoothed_residual)에서 초마다의 지표. (N, length).

    t초의 값은 t초까지의 자료만 쓴다. 구간 [t − 2 × block − smooth, t − block − smooth)과 그 다음 구간을 견준 값이다.
    앞 2 × block + 2 × smooth 초는 값이 없다(nan).
    """
    out = np.full((r.shape[0], length), np.nan)
    out[:, 2 * block + 2 * smooth:] = tb.block_change(r, block)
    return out


def first_alarm(series, thr, t0=0):
    """지표가 처음 thr를 넘은 초(없으면 nan). thr는 수 하나이거나 창마다의 값(N,)이다. t0 앞은 보지 않는다."""
    thr = np.broadcast_to(np.asarray(thr, dtype=float), (series.shape[0],))
    with np.errstate(invalid="ignore"):
        over = series[:, t0:] > thr[:, None]            # 값이 없는 초(nan)는 넘지 않은 것이다
    return np.where(over.any(axis=1), t0 + over.argmax(axis=1), np.nan)


def cusum_series(gps, vel, params):
    """CUSUM 통계 g를 초마다 적은 줄. (N, L). 탐지기를 끄고 돌려서, 임계값 h의 첫 경보는 g가 처음 h를 넘은 초다."""
    n, length = gps.shape[0], gps.shape[1]
    det = detectors.Detector(n, np.full(n, "cusum", dtype=object), False, params=params, dt=1.0)
    out = np.empty((n, length))
    for i in range(length):
        det.update(float(i), gps[:, i], vel[:, i])
        out[:, i] = det.g
    return out


def lovo_thresholds(peak, voyage, alpha):
    """항해마다, 그 항해를 뺀 나머지 창의 지표 최댓값에서 구한 (1 − alpha) 분위수. 반환: {항해: 임계값}."""
    peak, voyage = np.asarray(peak, dtype=float), np.asarray(voyage)
    return {str(v): float(np.quantile(peak[voyage != v], 1.0 - alpha)) for v in sorted(set(voyage.tolist()))}


def plan(n, m, seed=1, onset=ONSET):
    """창 × 위조 모양마다 위조 시작(s)과 방향(라디안)."""
    rng = np.random.default_rng(seed)
    start = rng.integers(onset[0], onset[1] + 1, size=(n, m)).astype(float)
    return start, rng.uniform(0.0, 2.0 * math.pi, size=(n, m))


def cap_index(shape, value, start, length, cap=CAP):
    """멈추지 않는 위조가 끈 거리가 cap에 닿는 첫 초. 창 안에서 못 닿으면 −1."""
    tau = np.arange(length)[None, :] - np.asarray(start, dtype=float)[:, None]
    reach = tb.offsets(shape, value, tau, None) >= cap - 1e-9
    return np.where(reach[:, -1], reach.argmax(axis=1), -1)


def outcome(alarm, start, cap_idx, mag):
    """결과 여섯 범주(서로 겹치지 않음)와, 끄는 동안 잡은 창(beforeCap)의 지연과 그때 끈 거리의 중앙값.

    mag는 멈추지 않는 위조가 끈 거리 (N, L)다. 반환: (요약, 끄는 동안 잡았는지 (N,)).
    """
    alarm = np.asarray(alarm, dtype=float)
    out = tb.exclusive_outcomes(alarm, start, cap_idx)
    hit = ~np.isnan(alarm)
    hit[hit] = (alarm[hit] >= start[hit]) & ((cap_idx[hit] < 0) | (alarm[hit] < cap_idx[hit]))
    out["delayMedian"] = None if not hit.any() else float(np.median(alarm[hit] - start[hit]))
    out["errorMedian"] = None if not hit.any() else float(np.median(mag[hit, alarm[hit].astype(int)]))
    return out, hit


def model_delay(shape, value, thr, block, length=LENGTH, start=ONSET[0], smooth=tb.SMOOTH):
    """잡음 없는 곧은 항적에 멈추지 않는 위조를 넣었을 때 지표가 thr를 넘는 지연(s). 못 넘으면 None."""
    gps, vel = tb.clean_inputs(length)
    mag = tb.offsets(shape, value, np.arange(length) - start, None)
    r = tb.smoothed_residual(gps + mag[None, :, None] * np.array([1.0, 0.0]), vel, smooth)
    at = first_alarm(online_series(r, block, length, smooth), thr)[0]
    return None if np.isnan(at) else float(at - start)


def collect(data_root, length=LENGTH, stride=STRIDE, voyages=None):
    """넓은 바다 창을 모은다. 창 안의 위치를 CHECK_EVERY s마다 보아 모두 넓은 바다인 창만 쓴다.

    반환: gps (N, L, 2), vel (N, L, 2), 항해 (N,), 시작 시각 (N,).
    """
    gs, vs, voy, t0 = [], [], [], []
    for voyage in (rp.VOYAGES if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, length, stride)
        for g, v, m in zip(gps, vel, meta):
            pts = list(g[::CHECK_EVERY]) + [g[-1]]
            if all(rp.zone_of(voyage, *tb._end_latlon(m, p)) == "open" for p in pts):
                gs.append(g)
                vs.append(v)
                voy.append(voyage)
                t0.append(m["t0"])
    if not gs:
        raise SystemExit("넓은 바다 창이 없습니다")
    return np.array(gs), np.array(vs), np.array(voy), np.array(t0, dtype=float)


def _rate(x):
    k, n = int(np.sum(x)), int(np.size(x))
    lo, hi = wilson(k, n)
    return {"rate": k / n, "k": k, "n": n, "wilson": [float(lo), float(hi)]}


def run(data_root, b=B, length=LENGTH, stride=STRIDE, shapes=SHAPES, windows=None):
    t_run = time.perf_counter()
    gps, vel, voy, t0 = collect(data_root, length, stride) if windows is None else windows
    n = gps.shape[0]
    names = sorted(set(voy.tolist()))
    rng = np.random.default_rng(SEED)
    inv, bv = rs.block_ids(voy, t0, BLOCK_HOURS)
    weights = rs.block_weights(bv, b, rng)
    cnt = np.bincount(inv, minlength=bv.size).astype(float)

    def boot(x):
        """항해 안에서 시간 블록을 재표집한 95% 구간."""
        sums = np.bincount(inv, weights=np.asarray(x, dtype=float), minlength=bv.size)
        return rs.interval((weights @ sums) / (weights @ cnt))

    # 위조 없는 창: 지표의 최댓값, 다른 항해로 정한 임계값, 그 임계값에서의 경보
    r0 = tb.smoothed_residual(gps, vel, chunk=CHUNK)
    series0 = {blk: online_series(r0, blk, length) for blk in BLOCKS}
    peak = {blk: np.nanmax(series0[blk][:, EVAL0:], axis=1) for blk in BLOCKS}
    thr = {blk: {a: lovo_thresholds(peak[blk], voy, a) for a in ALPHAS} for blk in BLOCKS}
    thr_w = {blk: {a: np.array([thr[blk][a][v] for v in voy]) for a in ALPHAS} for blk in BLOCKS}
    kinds = np.array(["cusum"] * n, dtype=object)
    params = detectors.params_for(None, profile="random")
    h_sim = float(detectors.thresholds_for("cusum", params=params)[1])
    g0 = cusum_series(gps[:, DET0:], vel[:, DET0:], params)
    peak_c = g0.max(axis=1)
    thr_c = {a: lovo_thresholds(peak_c, voy, a) for a in ALPHAS}
    thr_cw = {a: np.array([thr_c[a][v] for v in voy]) for a in ALPHAS}

    def monitors(series, g):
        """감시 방법마다의 첫 경보 시각. series: {구간: 지표 줄}, g: CUSUM 통계 줄(DET0부터)."""
        at = {f"long{blk}": first_alarm(series[blk], thr_w[blk][ALPHA], EVAL0) for blk in BLOCKS}
        at["cusumSim"] = DET0 + first_alarm(g, h_sim)
        at["cusum"] = DET0 + first_alarm(g, thr_cw[ALPHA])
        at["union"] = np.fmin(first_alarm(series[MAIN], thr_w[MAIN][HALF], EVAL0), DET0 + first_alarm(g, thr_cw[HALF]))
        return at

    # 배 위 규칙: 같은 항해의 지난 24시간(trail)과, 경보에 따라 수준을 옮기는 규칙(aci)
    n_min = oc.min_windows(ONBOARD_HOURS, stride)
    ob = {"long600": {"lovo": thr_w[MAIN][ALPHA]}, "cusum": {"lovo": thr_cw[ALPHA]}}
    fb = None
    for key, pk in (("long600", peak[MAIN]), ("cusum", peak_c)):
        ob[key]["trail"], fb = oc.trail_one(pk, voy, t0, ob[key]["lovo"], ONBOARD_HOURS, n_min, ALPHA, length)
        ob[key]["aci"], _ = oc.aci_one(pk, pk, voy, t0, length=length)
        part, back = lovo_thresholds(pk, voy, ALPHA - oc.BACK_A), lovo_thresholds(pk, voy, oc.BACK_A)
        t_part, _ = oc.trail_one(pk, voy, t0, np.array([part[v] for v in voy]), ONBOARD_HOURS, n_min, ALPHA - oc.BACK_A, length)
        ob[key]["trailSplit"] = np.minimum(t_part, np.array([back[v] for v in voy]))

    def onboard_alarms(series, g, rule):
        return {"long600": first_alarm(series[MAIN], ob["long600"][rule], EVAL0), "cusum": DET0 + first_alarm(g, ob["cusum"][rule])}

    benign = monitors(series0, g0)
    # 탐지기를 끄고 모은 줄로 센 첫 경보가 실제 탐지기의 경보 시각과 같은지 본다
    code = DET0 + rv.run_detectors(gps[:, DET0:], vel[:, DET0:], kinds, params)["alarm_t"]
    same = bool(np.array_equal(np.isnan(code), np.isnan(benign["cusumSim"]))
                and np.allclose(code[~np.isnan(code)], benign["cusumSim"][~np.isnan(code)]))
    cal = {"monitors": {}, "blocks": {}, "cusumSeriesMatchesDetector": same,
           "cusum": {"sim": round(h_sim, 3), "peak": tb._quantiles(peak_c), "alphas": {}},
           "onboard": {"hours": ONBOARD_HOURS, "nMin": n_min, "fallback": float(fb.mean()), "rules": {}}}
    for rule in ONBOARD_RULES:
        cal["onboard"]["rules"][rule] = {}
        for key, at in onboard_alarms(series0, g0, rule).items():
            fa = ~np.isnan(at)
            cal["onboard"]["rules"][rule][key] = {
                **_rate(fa), "blockCi": boot(fa), "voyages": {v: [int(fa[voy == v].sum()), int((voy == v).sum())] for v in names},
                "threshold": [float(np.quantile(ob[key][rule], q)) for q in (0.05, 0.5, 0.95)]}
    for a in ALPHAS:
        fa = ~np.isnan(DET0 + first_alarm(g0, thr_cw[a]))
        vals = np.array(list(thr_c[a].values()))
        cal["cusum"]["alphas"][f"{a:g}"] = {"inSample": float(np.quantile(peak_c, 1.0 - a)),
                                            "lovo": {v: float(x) for v, x in thr_c[a].items()},
                                            "lovoRange": [float(vals.min()), float(vals.max())],
                                            "fa": _rate(fa), "faBlockCi": boot(fa)}
    for key, at in benign.items():
        fa = ~np.isnan(at)
        cal["monitors"][key] = {**_rate(fa), "blockCi": boot(fa),
                                "voyages": {v: [int(fa[voy == v].sum()), int((voy == v).sum())] for v in names}}
    # 감시 시간이 길수록 위조 없는 창의 최댓값이 커진다. 같은 창에서 감시 시간만 줄여 본다(기준 구간)
    cal["horizon"] = [{"seconds": int(h), "q95": float(np.quantile(
        np.nanmax(series0[MAIN][:, EVAL0:EVAL0 + h], axis=1), 1.0 - ALPHA))} for h in HORIZONS + (length - EVAL0,)]
    for blk in BLOCKS:
        row = {"peak": tb._quantiles(peak[blk]), "alphas": {}}
        for a in ALPHAS:
            fa = ~np.isnan(first_alarm(series0[blk], thr_w[blk][a], EVAL0))
            vals = np.array(list(thr[blk][a].values()))
            row["alphas"][f"{a:g}"] = {"inSample": float(np.quantile(peak[blk], 1.0 - a)),
                                       "lovo": {v: float(x) for v, x in thr[blk][a].items()},
                                       "lovoRange": [float(vals.min()), float(vals.max())],
                                       "fa": _rate(fa), "faBlockCi": boot(fa)}
        cal["blocks"][str(blk)] = row
    print(f"창 {n}개, 위조 없는 창을 쟀습니다 ({time.perf_counter() - t_run:.0f} s)", file=sys.stderr, flush=True)

    start, ang = plan(n, len(shapes))
    rows = []
    for j, (shape, value) in enumerate(shapes):
        st = start[:, j]
        tau = np.arange(length)[None, :] - st[:, None]
        cidx = cap_index(shape, value, st, length)
        free = tb.offsets(shape, value, tau, None)
        sdir = np.stack([np.sin(ang[:, j]), np.cos(ang[:, j])], axis=-1)
        row = {"shape": shape, "value": value, "capInside": float((cidx >= 0).mean()),
               "capTime": float(CAP / value if shape == "step" else math.sqrt(2 * CAP / value)),
               "model": {str(blk): model_delay(shape, value, cal["blocks"][str(blk)]["alphas"][f"{ALPHA:g}"]["inSample"], blk,
                                               length) for blk in BLOCKS}}
        for variant, cap in (("stop", CAP), ("noStop", None)):
            sp = gps + tb.offsets(shape, value, tau, cap)[..., None] * sdir[:, None, :]
            r = tb.smoothed_residual(sp, vel, chunk=CHUNK)
            series = {blk: online_series(r, blk, length) for blk in BLOCKS}
            g = cusum_series(sp[:, DET0:], vel[:, DET0:], params)
            at = monitors(series, g)
            res = {}
            for key, a in at.items():
                o, hit = outcome(a, st, cidx, free)
                o["beforeCapCi"] = boot(hit)
                res[key] = o
            if variant == "stop":       # 300 m 전의 경보는 멈춤과 상관없으므로 한 번만 잰다
                row["alphas"] = {}
                for a in ALPHAS:            # 목표 확률을 바꿨을 때
                    o, _ = outcome(first_alarm(series[MAIN], thr_w[MAIN][a], EVAL0), st, cidx, free)
                    c, _ = outcome(DET0 + first_alarm(g, thr_cw[a]), st, cidx, free)
                    row["alphas"][f"{a:g}"] = {"beforeCap": o["beforeCap"], "preOnset": o["preOnset"],
                                               "cusumBeforeCap": c["beforeCap"], "cusumPreOnset": c["preOnset"]}
                # 같은 창으로 정한 임계값(앞 판의 방식)이면 얼마나 좋게 보이는지
                ins = cal["blocks"][str(MAIN)]["alphas"][f"{ALPHA:g}"]["inSample"]
                o, _ = outcome(first_alarm(series[MAIN], ins, EVAL0), st, cidx, free)
                row["inSample"] = {"beforeCap": o["beforeCap"], "preOnset": o["preOnset"]}
                row["onboard"] = {}
                for rule in ONBOARD_RULES:
                    row["onboard"][rule] = {}
                    for key, a_t in onboard_alarms(series, g, rule).items():
                        o, hit = outcome(a_t, st, cidx, free)
                        row["onboard"][rule][key] = {"beforeCap": o["beforeCap"], "preOnset": o["preOnset"],
                                                     "beforeCapCi": boot(hit), "delayMedian": o["delayMedian"],
                                                     "errorMedian": o["errorMedian"]}
            row[variant] = res
        rows.append(row)
        print(f"{shape} {value:g} ({time.perf_counter() - t_run:.0f} s)", file=sys.stderr, flush=True)
    return {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "antenna": tb.ANTENNA,
            "length": length, "stride": stride, "blocks": list(BLOCKS), "main": MAIN, "smooth": tb.SMOOTH,
            "eval0": EVAL0, "det0": DET0, "onset": list(ONSET), "alpha": ALPHA, "half": HALF, "alphas": list(ALPHAS),
            "cap": CAP,
            "bootstrap": b, "blockHours": BLOCK_HOURS, "rngSeed": SEED, "windows": n,
            "voyages": {v: int((voy == v).sum()) for v in names},
            "nonOverlap": int(rs.non_overlapping(voy, t0, length).sum()),
            "calibration": cal, "shapes": rows, "seconds": round(time.perf_counter() - t_run, 1)}


# --- 보고서 -------------------------------------------------------------------------------------------------

MLAB = {"long300": "지표 300 s", "long600": "지표 600 s", "long900": "지표 900 s", "cusumSim": "CUSUM(시뮬 임계값)",
        "cusum": "CUSUM(다른 항해)", "union": "합(CUSUM 또는 600 s, 저마다 2.5%)"}


def _pc(x, nd=1):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율 숫자로 쓴다."""
    if x is None or (isinstance(x, dict) and x.get("rate") is None):
        return "-"
    return numfmt.prop(x, nd)


def _ci(c):
    return "-" if c is None else f"{_pc(c[0])}~{_pc(c[1])}"


def _shape(s, v):
    return f"{v:g} m/s" if s == "step" else f"{v:.0e} m/s²".replace("e-0", "×10⁻").replace("⁻4", "⁻⁴").replace("⁻3", "⁻³")


def _num(x, nd=0):
    return "-" if x is None else numfmt.fixed(x, nd)


def report_md(res):
    n = res["windows"]
    cal = res["calibration"]
    L = ["# 긴 구간 지표: 다른 항해로 정한 임계값과 경보 시각", "",
         f"- 생성: {res['createdAt']}, 넓은 바다 창 {n}개(길이 {res['length']} s, 간격 {res['stride']} s), "
         f"겹치지 않는 창 {res['nonOverlap']}개",
         f"- 감시는 {res['eval0']} s부터, 위조 시작은 {res['onset'][0]}~{res['onset'][1]} s, "
         f"내장 탐지기는 {res['det0']} s에서 새로 시작",
         f"- 임계값: 창이 속한 항해를 뺀 나머지 항해의 위조 없는 창에서 정한 값. 목표는 창 하나에서 {res['alpha'] * 100:g}%",
         f"- 구간: 항해 안에서 {res['blockHours']:g}시간 블록을 재표집한 95% 구간({res['bootstrap']}번)", "",
         "## 창", "", "| 항해 | 창 |", "|---|---:|"]
    L += [f"| {v} | {k} |" for v, k in res["voyages"].items()]
    L += ["", "## 임계값과 위조 없는 창의 경보", "",
          "임계값은 m/s다. 범위는 빼는 항해에 따라 달라지는 값의 최소와 최대다.", "",
          "| 구간 길이 | 목표 % | 같은 창으로 정한 임계값 | 다른 항해로 정한 임계값(범위) | 경보 % | Wilson | 블록 |",
          "|---|---:|---:|---|---:|---|---|"]
    for blk in res["blocks"]:
        for a, d in cal["blocks"][str(blk)]["alphas"].items():
            L.append(f"| {blk} s | {float(a) * 100:g} | {numfmt.fixed(d['inSample'], 3)} | {numfmt.fixed(d['lovoRange'][0], 3)}~{numfmt.fixed(d['lovoRange'][1], 3)} | "
                     f"{_pc(d['fa'])} ({d['fa']['k']} / {d['fa']['n']}) | {_ci(d['fa']['wilson'])} | {_ci(d['faBlockCi'])} |")
    L += ["", f"감시 시간과 임계값(구간 {res['main']} s, 같은 창의 {100 - res['alpha'] * 100:g}% 지점, m/s): "
          + ", ".join(f"{h['seconds']} s {numfmt.fixed(h['q95'], 3)}" for h in cal["horizon"]) + "."]
    cc = cal["cusum"]
    L += ["", f"CUSUM의 h. 시뮬레이터 보정값은 {cc['sim']:g}다. 줄에서 센 첫 경보가 탐지기와 같은지: "
              f"{cal['cusumSeriesMatchesDetector']}.", "",
          "| 목표 % | 같은 창으로 정한 h | 다른 항해로 정한 h(범위) | 경보 % | Wilson | 블록 |", "|---:|---:|---|---:|---|---|"]
    for a, d in cc["alphas"].items():
        L.append(f"| {float(a) * 100:g} | {numfmt.fixed(d['inSample'], 2)} | {numfmt.fixed(d['lovoRange'][0], 2)}~{numfmt.fixed(d['lovoRange'][1], 2)} | "
                 f"{_pc(d['fa'])} ({d['fa']['k']} / {d['fa']['n']}) | {_ci(d['fa']['wilson'])} | {_ci(d['faBlockCi'])} |")
    L += ["", f"감시 방법마다의 경보(목표 {res['alpha'] * 100:g}%)와 항해별 경보 수:", "",
          "| 감시 | 경보 % | Wilson | 블록 | " + " | ".join(res["voyages"]) + " |", "|---|---:|---|---|" + "---|" * len(res["voyages"])]
    for key, d in cal["monitors"].items():
        L.append(f"| {MLAB[key]} | {_pc(d)} ({d['k']} / {d['n']}) | {_ci(d['wilson'])} | {_ci(d['blockCi'])} | "
                 + " | ".join(f"{k} / {m}" for k, m in d["voyages"].values()) + " |")
    L += ["", "## 위조를 넣은 창", "",
          "칸은 창의 %다. 시작 전은 위조와 상관없는 경보다. 끄는 동안은 끈 거리가 300 m에 닿기 전의 경보다. "
          "300 m 뒤와 경보 없음은 위조가 300 m에서 멈출 때 / 멈추지 않을 때의 값이다. "
          "지연과 끈 거리는 끄는 동안 잡은 창의 중앙값이다.", ""]
    for key in ("long600", "cusum", "cusumSim", "union"):
        L += [f"### {MLAB[key]}", "",
              "| 위조 | 300 m까지 걸리는 시간(s) | 시작 전 | 끄는 동안 | 블록 구간 | 300 m 뒤 | 경보 없음 | 지연(s) | 끈 거리(m) |"
              + (" 잡음 없는 지연(s) |" if key == "long600" else ""),
              "|---|---:|---:|---:|---|---|---|---:|---:|" + ("---:|" if key == "long600" else "")]
        for row in res["shapes"]:
            s, f = row["stop"][key], row["noStop"][key]
            late = lambda o: (o["atCap"] + o["afterCap"]) / o["n"]
            none = lambda o: (o["noAlarmCap"] + o["noAlarmOpen"]) / o["n"]
            L.append(f"| {_shape(row['shape'], row['value'])} | {numfmt.fixed(row['capTime'], 0)} | {_pc(s['preOnset'] / n)} | {_pc(s['beforeCap'] / n)} | "
                     f"{_ci(s['beforeCapCi'])} | {_pc(late(s))} / {_pc(late(f))} | {_pc(none(s))} / {_pc(none(f))} | "
                     f"{_num(s['delayMedian'])} | {_num(s['errorMedian'])} |"
                     + (f" {_num(row['model'][str(res['main'])])} |" if key == "long600" else ""))
        L.append("")
    L += ["## 구간 길이", "", "끄는 동안 잡은 창의 %(끄는 동안 잡은 창의 지연 중앙값, s)다.", "",
          "| 위조 | " + " | ".join(MLAB[f"long{b}"] for b in res["blocks"]) + " |", "|---|" + "---|" * len(res["blocks"])]
    for row in res["shapes"]:
        L.append(f"| {_shape(row['shape'], row['value'])} | " + " | ".join(
            f"{_pc(row['stop'][f'long{b}']['beforeCap'] / n)} ({_num(row['stop'][f'long{b}']['delayMedian'])})"
            for b in res["blocks"]) + " |")
    for title, bk, pk in ((f"구간 {res['main']} s 지표", "beforeCap", "preOnset"),
                          ("CUSUM(다른 항해)", "cusumBeforeCap", "cusumPreOnset")):
        L += ["", f"## 목표 확률: {title}", "", "끄는 동안 잡은 창의 %(시작 전 경보 %)다.", "",
              "| 위조 | " + " | ".join(f"목표 {a * 100:g}%" for a in res["alphas"]) + " |", "|---|" + "---|" * len(res["alphas"])]
        for row in res["shapes"]:
            L.append(f"| {_shape(row['shape'], row['value'])} | " + " | ".join(
                f"{_pc(row['alphas'][f'{a:g}'][bk] / n)} ({_pc(row['alphas'][f'{a:g}'][pk] / n)})"
                for a in res["alphas"]) + " |")
    L += ["", "## 같은 창으로 정한 임계값과 견줌", "",
          f"구간 {res['main']} s 지표가 끄는 동안 잡은 창의 %다. 같은 창으로 정한 임계값은 위조 없는 창의 경보가 정의상 "
          f"{res['alpha'] * 100:g}%다.", "", "| 위조 | 같은 창으로 정함 | 다른 항해로 정함 |", "|---|---:|---:|"]
    mk = f"long{res['main']}"
    for row in res["shapes"]:
        L.append(f"| {_shape(row['shape'], row['value'])} | {_pc(row['inSample']['beforeCap'] / n)} | "
                 f"{_pc(row['stop'][mk]['beforeCap'] / n)} |")
    ob = cal["onboard"]
    olab = {"lovo": "다른 항해 고정", "trail": f"지난 {ob['hours']:g}시간",
            "trailSplit": f"지난 {ob['hours']:g}시간(4%) + 다른 항해 고정(1%)", "aci": "수준 옮기기"}
    klab = {"long600": f"지표 {res['main']} s", "cusum": "CUSUM"}
    L += ["", "## 배 위 규칙으로 정한 임계값", "",
          f"지난 {ob['hours']:g}시간 규칙은 창이 {ob['nMin']}개보다 적으면 다른 항해의 값을 쓴다(그런 창 {_pc(ob['fallback'])}%). "
          "임계값은 5%, 50%, 95% 지점이다.", "",
          "| 감시 | 규칙 | 임계값 | 위조 없는 창의 경보 % | 블록 | " + " | ".join(res["voyages"]) + " |",
          "|---|---|---|---:|---|" + "---|" * len(res["voyages"])]
    for key in klab:
        for rule in olab:
            d = ob["rules"][rule][key]
            L.append(f"| {klab[key]} | {olab[rule]} | " + " / ".join(f"{x:.3g}" for x in d["threshold"])
                     + f" | {_pc(d)} ({d['k']} / {d['n']}) | {_ci(d['blockCi'])} | "
                     + " | ".join(f"{k} / {m}" for k, m in d["voyages"].values()) + " |")
    L += ["", "끄는 동안 잡은 창의 %(블록 구간)다.", "",
          "| 위조 | " + " | ".join(f"{klab[key]}, {olab[rule]}" for key in klab for rule in olab) + " |",
          "|---|" + "---|" * (len(klab) * len(olab))]
    for row in res["shapes"]:
        L.append(f"| {_shape(row['shape'], row['value'])} | " + " | ".join(
            f"{_pc(row['onboard'][rule][key]['beforeCap'] / n)} ({_ci(row['onboard'][rule][key]['beforeCapCi'])})"
            for key in klab for rule in olab) + " |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="long_block", description="긴 구간 지표를 온라인으로 쓸 때의 임계값과 경보 시각을 잰다")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "long.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 long.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
