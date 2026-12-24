"""같은 오경보율에서 탐지기를 견준다(docs/real-data.md §21).

지금까지의 실측 비교는 시뮬레이터에서 정한 임계값을 그대로 써서 탐지기마다 오경보율이 달랐다. 오경보가 많은
탐지기는 탐지율도 높게 나온다. 이 도구는 임계값을 바꿔 가며 오경보율을 맞춘 뒤에 탐지율을 견준다.

재는 것은 넷이다.

1. 곡선: 해역 종류와 탐지기마다, 오경보율 격자(GRID)의 값마다 임계값을 잡고 속도별 탐지율을 센다.
   임계값은 그 묶음의 위조 없는 창에서 잡는다(같은 창에서 잡은 값이라 배에서는 쓸 수 없다).
2. 맞춘 운용점: 오경보율 TARGETS에서의 탐지율, 90% 탐지에 닿는 속도, 6시간 블록 재표집 구간.
   탐지기 둘의 차도 같은 재표집으로 구간을 낸다(임계값을 뽑힌 창에서 다시 잡는다).
3. 다른 항해로 잡은 임계값: 항해 하나를 빼고 같은 해역 종류의 나머지 항해에서 임계값을 잡아 뺀 항해를 잰다.
   배에서 쓸 수 있는 값이다. 실제 오경보율은 목표에서 벗어날 수 있다.
4. ML의 독립 검증: ML 모형은 random으로 학습한 것과 channel로 학습한 것을 오스카 다이슨호(0302616)의 창에서
   견줘 골랐다. 그 항해를 뺀 묶음과 그 뒤에 받은 일곱 항해에서 두 모형과 다른 탐지기를 같은 오경보율로 다시 견준다.

탐지기를 끄고 통계의 최댓값을 위조 시작 앞과 뒤로 나눠 모은다(Detector.set_split). 임계값 h의 첫 경보가 위조 시작
이후라는 것은 "앞 최댓값 ≤ h < 뒤 최댓값"과 같아서, 임계값을 바꿔도 탐지기를 다시 돌리지 않는다.
결합 탐지기는 임계값이 둘이다. 두 통계에 같은 분위수를 쓰고, 합친 오경보율이 목표 이하인 가장 낮은 쌍을 고른다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/roc_curves.py -o ../results/roc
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
from spoofguard import detectors, ml, numfmt  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402

import onboard_cal as oc  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.roc/1"
RATES = (0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5)
TARGETS = (0.01, 0.05, 0.10)             # 맞추는 오경보율
MAIN = 0.05                              # 재표집 구간을 내는 오경보율(시뮬레이터의 예산과 같다)
GRID = (0.002, 0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50)
SINGLE = ("rule", "cusum", "ml", "kalman", "kalmanCh", "mlChannel")   # 통계 하나로 경보하는 탐지기
DETS = ("rule", "cusum", "fused", "ml", "kalman", "kalmanCh")         # 곡선에 넣는 탐지기
ML_DETS = ("ml", "mlChannel", "cusum", "fused", "kalman", "kalmanCh")  # ML 검증 표에 넣는 탐지기
KLAB = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "kalman": "칼만", "kalmanCh": "칼만(수로)",
        "mlChannel": "ML(channel로 학습)"}
PAIRS = (("cusum", "ml"), ("cusum", "fused"), ("cusum", "kalman"), ("cusum", "kalmanCh"), ("ml", "mlChannel"))
ZONES = ("open", "harbor", "channel")
SELECTION = "0302616"                    # ML 모형을 고를 때 본 항해
SETS = {"all": tuple(rp.VOYAGES), "selection": (SELECTION,),
        "others": tuple(v for v in rp.VOYAGES if v != SELECTION), "new": tuple(rp.EXTRA)}
SLAB = {"all": "열두 항해", "selection": "모형을 고를 때 본 항해(0302616)", "others": "그 항해를 뺀 열한 항해",
        "new": "뒤에 받은 일곱 항해"}
MIN_N = 40                               # 표에 넣는 묶음의 최소 창 수
BLOCK_HOURS = 6.0
B = 1000
SEED = rs.SEED
SIM_SEEDS = 400
CHANNEL_MODEL_SEEDS = 200                # channel 모형의 학습 자료(ml dataset --seeds 200 --profile channel)


# --- 임계값과 운용점 -------------------------------------------------------------------------------------------

def level_threshold(x, alpha, w=None, order=None):
    """가중 오경보율(x > h인 창의 가중치 몫)이 alpha 이하가 되는 가장 낮은 h. 가장 큰 값들부터 alpha만큼을 넘긴다.

    order는 x를 큰 값부터 늘어놓은 순서다(재표집에서 다시 쓰려고 받는다). 모든 창을 넘겨도 되면 -inf다.
    """
    x = np.asarray(x, dtype=float)
    if order is None:
        order = np.argsort(-x, kind="stable")
    w = np.ones(x.size) if w is None else np.asarray(w, dtype=float)
    cw = np.cumsum(w[order]) / w.sum()
    k = int(np.searchsorted(cw, alpha + 1e-12, side="right"))
    return float(x[order[k]]) if k < x.size else float("-inf")


def _mean(flag, w):
    if w is None:
        return flag.mean(axis=0)
    return (w[(...,) + (None,) * (flag.ndim - 1)] * flag).sum(axis=0) / w.sum()


def single_point(st, alpha, w=None, order=None, thr=None):
    """통계 하나짜리 탐지기의 운용점. st는 {"clean" (N,), "pre" (N, M), "post" (N, M)}다.

    thr를 주면 그 임계값을 쓴다(다른 창에서 잡은 값). 반환: 임계값, 오경보 (N,) bool, 탐지 (N, M) bool.
    """
    h = level_threshold(st["clean"], alpha, w, order) if thr is None else thr
    return h, st["clean"] > h, (st["pre"] <= h) & (st["post"] > h)


def fused_thresholds(rule, cusum, alpha, w=None, orders=None, steps=14):
    """결합 탐지기의 임계값 쌍. 두 통계에 같은 분위수 a를 쓰고, 합친 오경보율이 alpha 이하인 가장 큰 a를 찾는다."""
    orders = orders or (None, None)

    def pair(a):
        t = level_threshold(rule["clean"], a, w, orders[0])
        h = level_threshold(cusum["clean"], a, w, orders[1])
        return t, h, float(_mean((rule["clean"] > t) | (cusum["clean"] > h), w))

    lo, hi = alpha / 2.0, alpha
    best = pair(lo)
    top = pair(hi)
    if top[2] <= alpha + 1e-12:
        return top[0], top[1]
    for _ in range(steps):
        mid = (lo + hi) / 2.0
        cur = pair(mid)
        if cur[2] <= alpha + 1e-12:
            lo, best = mid, cur
        else:
            hi = mid
    return best[0], best[1]


def fused_point(rule, cusum, alpha, w=None, orders=None, thr=None):
    """결합 탐지기의 운용점. 반환: (규칙 임계값, h), 오경보 (N,), 탐지 (N, M)."""
    t, h = fused_thresholds(rule, cusum, alpha, w, orders) if thr is None else thr
    fa = (rule["clean"] > t) | (cusum["clean"] > h)
    det = ((rule["pre"] <= t) & (cusum["pre"] <= h)) & ((rule["post"] > t) | (cusum["post"] > h))
    return (t, h), fa, det


def point(stats, det, alpha, w=None, orders=None, thr=None):
    """탐지기 det의 운용점. stats는 통계 이름 → {"clean", "pre", "post"}다."""
    if det == "fused":
        o = None if orders is None else (orders["rule"], orders["cusum"])
        return fused_point(stats["rule"], stats["cusum"], alpha, w, o, thr)
    return single_point(stats[det], alpha, w, None if orders is None else orders[det], thr)


def subset(stats, mask):
    return {k: {a: v[mask] for a, v in d.items()} for k, d in stats.items()}


def sort_orders(stats):
    return {k: np.argsort(-d["clean"], kind="stable") for k, d in stats.items()}


def _cross(detect, rates):
    c = rs.crossing(np.asarray(detect, dtype=float), rates)
    return None if not np.isfinite(c) else float(c)


def matched(stats, dets, alpha, rates):
    """같은 창에서 임계값을 잡은 운용점. 탐지기마다 임계값, 오경보율, 속도별 탐지율, 90% 탐지에 닿는 속도."""
    out = {}
    for d in dets:
        if d != "fused" and d not in stats:
            continue
        thr, fa, det = point(stats, d, alpha)
        rate = det.mean(axis=0)
        out[d] = {"threshold": list(thr) if d == "fused" else thr, "fa": float(fa.mean()), "faK": int(fa.sum()),
                  "n": int(fa.size), "detect": [float(x) for x in rate], "crossing": _cross(rate, rates)}
        if d != "fused":
            out[d]["capped"] = capped_share(stats[d]["clean"])
            out[d]["atCap"] = bool(thr >= np.max(stats[d]["clean"]))
    return out


def capped_share(clean):
    """위조 없는 창 가운데 통계가 가장 큰 값과 같은 창의 몫. 창이 둘 이상 같을 때만 센다(아니면 0).

    칼만 필터 점수는 필터가 잠기면 상한(창 × gate)에 붙는다. 이 몫보다 낮은 오경보율은 임계값으로 맞출 수 없다.
    그때 임계값은 상한이 되고 탐지기는 아무것도 잡지 못한다.
    """
    clean = np.asarray(clean, dtype=float)
    k = int((clean >= clean.max()).sum())
    return float(k / clean.size) if k > 1 else 0.0


def curve(stats, dets, rates, grid=GRID):
    """오경보율 격자마다의 운용점. 탐지기마다 {"fa": [...], "detect": [[속도별] ...]}."""
    out = {}
    for d in dets:
        if d != "fused" and d not in stats:
            continue
        fa, det = [], []
        for a in grid:
            _, f, dd = point(stats, d, a)
            fa.append(float(f.mean()))
            det.append([float(x) for x in dd.mean(axis=0)])
        out[d] = {"fa": fa, "detect": det}
    return out


def leave_one_out(stats, groups, dets, alpha, rates):
    """묶음(항해) 하나를 빼고 나머지에서 임계값을 잡아 뺀 묶음을 잰다. 모은 값과 묶음별 값을 준다."""
    groups = np.asarray(groups)
    names = sorted(set(groups.tolist()))
    if len(names) < 2:
        return None
    out = {}
    for d in dets:
        if d != "fused" and d not in stats:
            continue
        fa = np.zeros(groups.size, dtype=bool)
        det = np.zeros((groups.size, len(rates)), dtype=bool)
        per = {}
        for g in names:
            te = groups == g
            thr, _, _ = point(subset(stats, ~te), d, alpha)
            _, f, dd = point(subset(stats, te), d, alpha, thr=thr)
            fa[te], det[te] = f, dd
            per[g] = {"n": int(te.sum()), "faK": int(f.sum()), "threshold": list(thr) if d == "fused" else thr,
                      "detect": [float(x) for x in dd.mean(axis=0)]}
        rate = det.mean(axis=0)
        out[d] = {"fa": float(fa.mean()), "faK": int(fa.sum()), "n": int(fa.size), "detect": [float(x) for x in rate],
                  "crossing": _cross(rate, rates), "groups": per,
                  "faRange": [float(min(p["faK"] / p["n"] for p in per.values())),
                              float(max(p["faK"] / p["n"] for p in per.values()))]}
    return out


# --- 재표집 ----------------------------------------------------------------------------------------------------

def block_window_weights(blocks, strata, b, rng):
    """창마다의 재표집 가중치 (b, N). 층(strata, 항해) 안에서 블록을 같은 수만큼 복원 추출한다."""
    uniq, inv = np.unique(np.asarray(blocks), return_inverse=True)
    first = np.zeros(uniq.size, dtype=int)
    first[inv] = np.arange(inv.size)
    bv = np.asarray(strata)[first]
    return rs.block_weights(bv, b, rng)[:, inv]


def boot(stats, dets, alpha, rates, weights, pairs=PAIRS):
    """재표집마다 임계값을 다시 잡아 탐지율과 탐지기 둘의 차의 95% 구간을 낸다."""
    dets = [d for d in dets if d == "fused" or d in stats]
    orders = sort_orders(stats)
    b = weights.shape[0]
    rate = {d: np.empty((b, len(rates))) for d in dets}
    fa = {d: np.empty(b) for d in dets}
    for i in range(b):
        w = weights[i]
        if w.sum() <= 0:
            for d in dets:
                rate[d][i], fa[d][i] = np.nan, np.nan
            continue
        for d in dets:
            _, f, dd = point(stats, d, alpha, w, orders)
            fa[d][i] = _mean(f, w)
            rate[d][i] = _mean(dd, w)
    out = {"detect": {d: [rs.interval(rate[d][:, m]) for m in range(len(rates))] for d in dets},
           "fa": {d: rs.interval(fa[d]) for d in dets}, "diff": {}}
    for a, c in pairs:
        if a in rate and c in rate:
            diff = rate[a] - rate[c]
            out["diff"][f"{a}-{c}"] = {"ci": [rs.interval(diff[:, m]) for m in range(len(rates))],
                                       "positive": [float(np.nanmean(diff[:, m] > 0)) for m in range(len(rates))]}
    return out


# --- 통계 모으기 ------------------------------------------------------------------------------------------------

def window_stats(gps, vel, passes, params, rates=RATES, seed=1, chunk=300):
    """창 N개의 통계. passes는 (탐지기 종류, {탐지기 통계 이름: 내는 이름}, ML 모형 또는 None)의 목록이다.

    반환: 내는 이름 → {"clean" (N,), "pre" (N, M), "post" (N, M)}. 위조 계획은 real_validate.spoof_plan(seed)다.
    """
    n, length = gps.shape[:2]
    m = len(rates)
    start, ang = rv.spoof_plan(n, rates, seed)
    names = [o for _, keys, _ in passes for o in keys.values()]
    out = {o: {"clean": np.zeros(n), "pre": np.zeros((n, m)), "post": np.zeros((n, m))} for o in names}
    for a in range(0, n, chunk):
        sl = slice(a, min(n, a + chunk))
        g, v = gps[sl], vel[sl]
        c = g.shape[0]
        tau = np.arange(length)[None, None, :] - start[sl][:, :, None]
        mag = np.where(tau >= 0, np.minimum(rv.CAP, np.asarray(rates)[None, :, None] * np.maximum(tau, 0)), 0.0)
        sdir = np.stack([np.sin(ang[sl]), np.cos(ang[sl])], axis=-1)
        bg = np.concatenate([g, (g[:, None] + mag[..., None] * sdir[:, :, None, :]).reshape(-1, length, 2)])
        bv = np.concatenate([v, np.repeat(v, m, axis=0)])
        split = np.concatenate([np.full(c, np.nan), start[sl].ravel()])
        for kind, keys, model in passes:
            det = detectors.Detector(bg.shape[0], np.full(bg.shape[0], kind, dtype=object), False, params=params, dt=1.0)
            if model is not None:
                det.model = model
            det.set_split(split)
            for i in range(length):
                det.update(float(i), bg[:, i], bv[:, i])
            for k, o in keys.items():
                out[o]["clean"][sl] = getattr(det, f"{k}_stat_max")[:c]
                out[o]["pre"][sl] = det.stat_pre[k][c:].reshape(c, m)
                out[o]["post"][sl] = det.stat_post[k][c:].reshape(c, m)
    return out


def stats_by_group(gps, vel, groups, passes, params, rates=RATES):
    """묶음(항해)마다 따로 통계를 모은다. 위조 계획이 항해별 평가(real_validate)와 같은 시드 1을 쓴다."""
    groups = np.asarray(groups)
    n, m = groups.size, len(rates)
    names = [o for _, keys, _ in passes for o in keys.values()]
    out = {o: {"clean": np.empty(n), "pre": np.empty((n, m)), "post": np.empty((n, m))} for o in names}
    for g in np.unique(groups):
        sel = np.flatnonzero(groups == g)
        st = window_stats(gps[sel], vel[sel], passes, params, rates)
        for o in names:
            for a in ("clean", "pre", "post"):
                out[o][a][sel] = st[o][a]
    return out


def channel_model(seeds=CHANNEL_MODEL_SEEDS):
    """channel 프로필의 실행으로 학습한 ML 모형(파일로 쓰지 않는다). 지금 모형과 같은 절차다(ml dataset, ml train)."""
    model = ml.train(ml.build_dataset(seeds, profile="channel"))
    aucs = [f["auc"] for f in model["cv"]["folds"]]
    return ml._prepare(model), {"seeds": seeds, "runs": model["training"]["runs"], "rows": model["training"]["rows"],
                                "cvAuc": [float(min(aucs)), float(max(aucs))]}


def make_passes(data_root, alt_model=None):
    """통계를 모으는 탐지기 실행의 목록과 쓰는 보정값."""
    params = detectors.params_for(None, profile="random")
    kf = tb._use_plugin("random", data_root)
    kf_ch = tb._use_plugin("channel", data_root)
    passes = [("ml", {"rule": "rule", "cusum": "cusum", "ml": "ml"}, None), (kf, {"plugin": "kalman"}, None),
              (kf_ch, {"plugin": "kalmanCh"}, None)]
    if alt_model is not None:
        passes.append(("ml", {"ml": "mlChannel"}, alt_model))
    return params, passes, {"kalman": kf, "kalmanCh": kf_ch}


def fixed_thresholds(names):
    """시뮬레이터에서 보정한 지금의 임계값. random과 channel 프로필."""
    out = {}
    for prof in ("random", "channel"):
        p = detectors.params_for(None, profile=prof)
        ft, fh = detectors.thresholds_for("fused", params=p)
        out[prof] = {"rule": float(detectors.thresholds_for("rule", params=p)[0]),
                     "cusum": float(detectors.thresholds_for("cusum", params=p)[1]), "fused": [float(ft), float(fh)],
                     "ml": float(p["ml"]["z"])}
    from spoofguard import plugins
    out["random"]["kalman"] = float(plugins.threshold_for(names["kalman"]))
    out["channel"]["kalmanCh"] = float(plugins.threshold_for(names["kalmanCh"]))
    return out


def at_fixed(stats, fixed, rates):
    """지금의 고정 임계값에서의 오경보율과 탐지율(같은 통계로 다시 센 값)."""
    out = {}
    for prof, thr in fixed.items():
        row = {}
        for d, h in thr.items():
            if d != "fused" and d not in stats:
                continue
            _, fa, det = point(stats, d, None, thr=tuple(h) if d == "fused" else h)
            rate = det.mean(axis=0)
            row[d] = {"threshold": h, "fa": float(fa.mean()), "faK": int(fa.sum()), "n": int(fa.size),
                      "detect": [float(x) for x in rate], "crossing": _cross(rate, rates)}
        out[prof] = row
    return out


def check_detector(gps, vel, stats, fixed, params, rates=RATES):
    """고정 임계값에서 통계로 센 결과가 탐지기를 켜고 경보 시각으로 센 결과(real_validate.evaluate)와 같은지 본다."""
    out = {}
    for d in ("rule", "cusum", "fused", "ml"):
        pw = rv.evaluate(gps, vel, [d], list(rates), params, seed=1, per_window=True)["kinds"][d]["_perWindow"]
        h = fixed["random"][d]
        _, fa, det = point(stats, d, None, thr=tuple(h) if d == "fused" else h)
        out[d] = bool(np.array_equal(fa, pw["falseAlarm"]) and np.array_equal(det, pw["detect"]))
    return out


# --- 실행 ------------------------------------------------------------------------------------------------------

def analyse(stats, groups, blocks, dets, rates, b, rng, targets=TARGETS, grid=GRID, pairs=PAIRS, fixed=None):
    """창 묶음 하나의 곡선, 맞춘 운용점, 다른 묶음으로 잡은 운용점, 재표집 구간."""
    groups = np.asarray(groups)
    out = {"n": int(groups.size), "groups": {g: int((groups == g).sum()) for g in sorted(set(groups.tolist()))},
           "curve": curve(stats, dets, rates, grid),
           "matched": {f"{a:g}": matched(stats, dets, a, rates) for a in targets},
           "leaveOneOut": {f"{a:g}": leave_one_out(stats, groups, dets, a, rates) for a in targets}}
    if fixed is not None:
        out["fixed"] = at_fixed(stats, fixed, rates)
    if b:
        out["boot"] = boot(stats, dets, MAIN, rates, block_window_weights(blocks, groups, b, rng), pairs)
    return out


def run(data_root, b=B, sim_seeds=SIM_SEEDS, rates=RATES, voyages=None, with_channel_model=True, check=True):
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)
    alt, alt_info = channel_model() if with_channel_model else (None, None)
    params, passes, names = make_passes(data_root, alt)
    fixed = fixed_thresholds(names)
    gps, vel, voy, t0w, zone = oc.collect(data_root, voyages)
    stats = stats_by_group(gps, vel, voy, passes, params, rates)
    blocks = np.array([f"{v}:{int(t // (BLOCK_HOURS * 3600.0))}" for v, t in zip(voy, t0w)])
    print(f"실측 창 {voy.size}개 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    res = {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "rates": list(rates),
           "targets": list(TARGETS), "main": MAIN, "grid": list(GRID), "detectors": list(DETS), "plugins": names,
           "blockHours": BLOCK_HOURS, "b": b, "fixedThresholds": fixed, "channelModel": alt_info,
           "voyages": [{"voyage": v, "n": int((voy == v).sum())} for v in sorted(set(voy.tolist()))]}
    if check:
        small = min(sorted(set(voy.tolist())), key=lambda v: int((voy == v).sum()))
        sel = voy == small
        res["check"] = {"voyage": small, "n": int(sel.sum()),
                        **check_detector(gps[sel], vel[sel], subset(stats, sel), fixed, params, rates)}
    res["zones"] = {}
    for z in ZONES:
        m = zone == z
        if m.any():
            res["zones"][z] = analyse(subset(stats, m), voy[m], blocks[m], DETS, rates, b, rng, fixed=fixed)
    # 항해마다 그 항해의 창에서 임계값을 잡은 운용점. 모은 값은 오경보가 많은 항해가 임계값을 정한다
    res["perVoyage"] = {}
    for z in ZONES:
        rows = {}
        for v in sorted(set(voy[zone == z].tolist())):
            m = (zone == z) & (voy == v)
            if m.sum() >= MIN_N:
                rows[v] = matched(subset(stats, m), DETS, MAIN, rates)
        res["perVoyage"][z] = rows
    print(f"해역별 곡선 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)

    # ML의 독립 검증: 모형을 고를 때 본 항해와 그 밖의 항해를 갈라 같은 오경보율에서 견준다
    res["ml"] = {}
    for name, members in SETS.items():
        inset = np.isin(voy, members)
        rows = {}
        for z in ZONES:
            m = inset & (zone == z)
            if m.sum() < MIN_N:
                continue
            rows[z] = analyse(subset(stats, m), voy[m], blocks[m], ML_DETS, rates, b, rng, targets=(MAIN,), grid=(),
                              fixed=fixed)
        res["ml"][name] = rows
    print(f"ML 검증 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)

    # 시뮬레이터 창(견줄 기준). 묶음은 시나리오, 재표집 블록은 시드다
    res["sim"] = {}
    for prof in ("random", "channel"):
        sg, sv, meta = rv.sim_windows(list(CORE), sim_seeds, profile=prof)
        grp = np.array([m["scenario"] for m in meta])
        st = stats_by_group(sg, sv, np.zeros(grp.size, dtype=int), passes, params, rates)
        seeds = np.array([str(m["seed"]) for m in meta])
        res["sim"][prof] = analyse(st, grp, seeds, DETS, rates, 0, rng, fixed=fixed)
        res["sim"][prof]["seeds"] = sim_seeds
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


# --- 보고서 ----------------------------------------------------------------------------------------------------

ZLAB = {**rp.ZONE_NAMES}


def _pc(x, nd=1):
    return "-" if x is None else numfmt.pct(x, nd)


def _ci(c, nd=1):
    return f"{numfmt.pct(c[0], nd)}~{numfmt.pct(c[1], nd)}"


def _pp(x, nd=1):
    """비율의 차를 %p로. 부호를 붙인다."""
    s = numfmt.fixed(abs(x) * 100.0, nd)
    return ("-" if x < 0 and float(s) != 0 else "+") + s


def _cr(c):
    return "-" if c is None else numfmt.fixed(c, 2)


def _fa(d):
    return f"{numfmt.ratio(d['faK'], d['n'])} ({d['faK']}/{d['n']})"


def _matched_table(block, dets, rates, show, alpha):
    key = f"{alpha:g}"
    L = ["| 탐지기 | 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " | 90% 탐지 속도 |",
         "|---|---:|" + "---:|" * len(show) + "---:|"]
    for d in dets:
        row = block["matched"][key].get(d)
        if row is None:
            continue
        cells = []
        for r in show:
            i = rates.index(r)
            s = _pc(row["detect"][i])
            if "boot" in block and alpha == block.get("bootAlpha", MAIN) and d in block["boot"]["detect"]:
                s += f" ({_ci(block['boot']['detect'][d][i])})"
            cells.append(s)
        note = f" 잠김 {_pc(row['capped'])}%" if row.get("atCap") and row.get("capped") else ""
        L.append(f"| {KLAB[d]}{note} | {_fa(row)} | " + " | ".join(cells) + f" | {_cr(row['crossing'])} |")
    return L


def _loo_table(block, dets, rates, show, alpha):
    loo = block["leaveOneOut"][f"{alpha:g}"]
    if not loo:
        return []
    L = ["| 탐지기 | 오경보 % | 항해별 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " | 90% 탐지 속도 |",
         "|---|---:|---|" + "---:|" * len(show) + "---:|"]
    for d in dets:
        row = loo.get(d)
        if row is None:
            continue
        L.append(f"| {KLAB[d]} | {_fa(row)} | {_ci(row['faRange'])} | "
                 + " | ".join(_pc(row["detect"][rates.index(r)]) for r in show) + f" | {_cr(row['crossing'])} |")
    return L


def _fixed_table(block, rates, show):
    L = ["| 임계값 | 탐지기 | 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " |", "|---|---|---:|" + "---:|" * len(show)]
    for prof, rows in block["fixed"].items():
        for d, row in rows.items():
            L.append(f"| `{prof}` | {KLAB[d]} | {_fa(row)} | "
                     + " | ".join(_pc(row["detect"][rates.index(r)]) for r in show) + " |")
    return L


def _voyage_table(rows, rates, dets=("cusum", "fused", "ml", "kalman", "kalmanCh")):
    if not rows:
        return []
    i5, i8 = rates.index(0.5), rates.index(0.8)
    L = ["| 항해 | 창 | " + " | ".join(KLAB[d] for d in dets) + " |", "|---|---:|" + "---|" * len(dets)]
    for v, row in rows.items():
        cells = []
        for d in dets:
            r = row[d]
            if r.get("atCap") and r.get("capped"):
                cells.append(f"잠김 {_pc(r['capped'])}%")
            else:
                cells.append(f"{_pc(r['detect'][i5])} / {_pc(r['detect'][i8])}, {_cr(r['crossing'])}")
        L.append(f"| {v} | {row['cusum']['n']} | " + " | ".join(cells) + " |")
    return L


def _diff_table(block, rates, show, pairs):
    if "boot" not in block:
        return []
    key = f"{MAIN:g}"
    L = ["| 견줌 | " + " | ".join(f"{r:g}" for r in show) + " |", "|---|" + "---|" * len(show)]
    for a, c in pairs:
        d = block["boot"]["diff"].get(f"{a}-{c}")
        ma, mc = block["matched"][key].get(a), block["matched"][key].get(c)
        if d is None or ma is None or mc is None:
            continue
        cells = []
        for r in show:
            i = rates.index(r)
            lo, hi = d["ci"][i]
            cells.append(f"{_pp(ma['detect'][i] - mc['detect'][i])} ({_pp(lo)}~{_pp(hi)})")
        L.append(f"| {KLAB[a]} − {KLAB[c]} | " + " | ".join(cells) + " |")
    return L


def report_md(res):
    rates = res["rates"]
    show = [r for r in (0.3, 0.5, 0.8, 1.0) if r in rates]
    L = ["# 같은 오경보율에서 견준 탐지기", "",
         f"- 생성: {res['createdAt']}, 실측 창 {sum(v['n'] for v in res['voyages'])}개(항해 {len(res['voyages'])}개), "
         f"재표집 {res['b']}번({res['blockHours']:g}시간 블록)",
         "- 칸은 탐지율 %(속도 m/s)다. 괄호는 재표집 95% 구간이다. 재표집마다 임계값을 뽑힌 창에서 다시 잡는다.",
         "- 90% 탐지 속도는 그 속도와 그보다 빠른 모든 격자 속도에서 탐지율이 90% 이상인 가장 느린 격자 속도다.",
         "- 잠김은 위조 없는 창의 통계가 상한에 붙은 몫이다. 이 몫보다 낮은 오경보율은 임계값으로 맞출 수 없다.", ""]
    if res.get("check"):
        c = res["check"]
        ok = all(v for k, v in c.items() if k not in ("voyage", "n"))
        L += [f"통계로 다시 센 값이 탐지기를 켜고 센 값과 같은지(항해 {c['voyage']}, 창 {c['n']}개): {'같다' if ok else '다르다'}", ""]
    for z in ZONES:
        blk = res["zones"].get(z)
        if blk is None:
            continue
        L += [f"## {ZLAB[z]} (창 {blk['n']}개, 항해 {len(blk['groups'])}개)", "", "지금의 고정 임계값:", ""]
        L += _fixed_table(blk, rates, show)
        for a in res["targets"]:
            L += ["", f"오경보율 {a * 100:g}%에 맞춘 임계값(같은 창에서 잡음):", ""]
            L += _matched_table(blk, DETS, rates, show, a)
        L += ["", f"다른 항해로 잡은 임계값(목표 {res['main'] * 100:g}%):", ""]
        L += _loo_table(blk, DETS, rates, show, res["main"])
        L += ["", f"탐지율의 차(%p, 오경보율 {res['main'] * 100:g}%, 괄호는 95% 구간):", ""]
        L += _diff_table(blk, rates, show, PAIRS)
        L += ["", f"항해마다 그 항해의 창에서 임계값을 잡았을 때(오경보율 {res['main'] * 100:g}%, 창 {MIN_N}개 이상인 항해). "
              "칸은 0.5 / 0.8 m/s 탐지 %와 90% 탐지 속도다:", ""]
        L += _voyage_table(res["perVoyage"].get(z, {}), rates)
        L.append("")
    L += ["## ML의 독립 검증", ""]
    cm = res.get("channelModel")
    if cm:
        L += [f"channel로 학습한 모형: 실행 {cm['runs']}개, 스텝 {cm['rows']}개, 시나리오 하나 빼기 교차 검증 AUC "
              f"{numfmt.fixed(cm['cvAuc'][0], 2)}~{numfmt.fixed(cm['cvAuc'][1], 2)}.", ""]
    seen = set()
    for name, rows in res["ml"].items():
        for z, blk in rows.items():
            sig = (z, tuple(sorted(blk["groups"].items())))
            if sig in seen:            # 같은 창 묶음은 한 번만 적는다(예: 0302616에는 넓은 바다 창이 없다)
                continue
            seen.add(sig)
            L += [f"### {SLAB[name]}, {ZLAB[z]} (창 {blk['n']}개, 항해 {len(blk['groups'])}개)", "",
                  f"오경보율 {res['main'] * 100:g}%에 맞춘 임계값(같은 창에서 잡음):", ""]
            L += _matched_table(blk, ML_DETS, rates, show, res["main"])
            loo = _loo_table(blk, ML_DETS, rates, show, res["main"])
            if loo:
                L += ["", "다른 항해로 잡은 임계값:", ""] + loo
            L += ["", "탐지율의 차(%p):", ""] + _diff_table(blk, rates, show, PAIRS) + [""]
    L += ["## 시뮬레이터 창", ""]
    for prof, blk in res["sim"].items():
        L += [f"### `{prof}` 교란 (창 {blk['n']}개)", "", f"오경보율 {res['main'] * 100:g}%에 맞춘 임계값:", ""]
        L += _matched_table(blk, DETS, rates, show, res["main"]) + [""]
    return "\n".join(L)


def main(argv=None):
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "results")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default=os.path.join(root, "roc"))
    ap.add_argument("--data", default=root, help="ncei-<번호>/track.csv와 bench-kf가 있는 폴더")
    ap.add_argument("-b", type=int, default=B, help="재표집 횟수")
    ap.add_argument("--sim-seeds", type=int, default=SIM_SEEDS)
    a = ap.parse_args(argv)
    res = run(a.data, a.b, a.sim_seeds)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "roc.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 roc.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)")


if __name__ == "__main__":
    main()
