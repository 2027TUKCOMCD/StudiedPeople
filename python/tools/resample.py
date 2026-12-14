"""시드 단위 재표집(시뮬레이션)과 시간 블록 재표집(실측 창)으로 비율, 차이, 90% 하한의 불확실성을 잰다.

시뮬레이션 비교는 같은 시드가 모든 시나리오와 속도를 거친다. 그래서 실행을 독립으로 보는 Wilson 구간과 McNemar 검정은
정밀도를 부풀린다. 여기서는 시드를 단위로 재표집한다. 시드 하나를 뽑으면 그 시드의 모든 시나리오, 속도, 탐지기 결과가
함께 따라오고, 90% 하한은 재표집마다 다시 구한다. 짝 비교는 시드마다 두 탐지기의 비율 차를 구하고, 부호를 무작위로
바꾸는 검정(시드 단위 짝 무작위화 검정)으로 p를 구한 뒤 Holm으로 보정한다.

실측 창은 절반씩 겹치고, 이웃 창이 같은 조류와 직전 6시간 속력계 눈금을 나눈다. 그래서 항해 안에서 시간 블록(기본 1 h, 6 h)을
단위로 재표집한다(항해마다 블록 수를 지킨다). 겹치지 않는 창만 고른 분석도 함께 낸다.

    cd python
    ../.venv/bin/python tools/resample.py sim ../results/bench-kf-runs/random ../results/bench-kf-runs/channel -o ../results/resample
    ../.venv/bin/python -I tools/resample.py real -o ../results/resample
    ../.venv/bin/python tools/resample.py cal --name random --profile random --plugin spoofguard.baselines:KalmanNis \
        --runs ../results/bench-kf/random -o ../results/resample
    ../.venv/bin/python tools/resample.py report ../results/resample

cal은 보정 시드까지 재표집한다. 탐지기를 끈 실행에서 탐지 통계의 최댓값을 위조 시작 앞과 뒤로 나눠 모으고(Detector.set_split),
재표집한 보정 시드로 임계값을 다시 잡아 비교 실행의 경보를 다시 센다. 시뮬레이터를 재표집마다 다시 돌리지 않는다.

sim의 입력은 `bench --save-runs`(또는 `compare --save-runs`)가 쓴 runs.npz와 compare.json이 있는 폴더다.
real은 내려받은 실측 자료를 읽으므로 -I로 돌린다. 설계와 결과는 docs/resampling.md에 있다.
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
from spoofguard import compare, detectors, numfmt  # noqa: E402
from spoofguard.calibrate import wilson  # noqa: E402

SCHEMA = "spoofguard.resample/1"
B = 2000                    # 재표집 횟수
PERMS = 50000               # 부호 바꾸기 검정의 무작위 배치 수(가장 작은 p × 짝 21개가 0.001보다 작다)
SEED = 20261214             # 재표집 난수 씨앗
BLOCK_HOURS = (1.0, 6.0)    # 실측 창의 시간 블록 길이(h)
TARGET = compare.TARGET_DETECT


# --- 공통 -------------------------------------------------------------------------------------------------

def boot_weights(n, b, rng):
    """단위 n개를 복원 추출로 n번 뽑은 횟수. (b, n)."""
    return rng.multinomial(n, np.full(n, 1.0 / n), size=b).astype(float)


def interval(samples, level=0.95):
    """백분위 구간(보간하지 않고 재표집 값 가운데서 고른다). 무한대(90%에 닿지 못함)는 None으로 적는다."""
    s = np.asarray(samples, dtype=float)
    lo, hi = np.quantile(s, [(1 - level) / 2, (1 + level) / 2], method="inverted_cdf")
    return [None if not np.isfinite(x) else float(x) for x in (lo, hi)]   # 반올림은 보고서가 한 번만 한다


def crossing(detect, rates, target=TARGET):
    """마지막 축이 속도인 탐지율 배열에서 90% 하한(그 속도와 그보다 빠른 모든 속도에서 target 이상). 없으면 inf.

    compare._min_rate와 같은 정의다.
    """
    ok = np.asarray(detect) >= target
    suffix = np.flip(np.cumprod(np.flip(ok, -1), -1), -1).astype(bool)   # i부터 끝까지 모두 target 이상
    first = np.argmax(suffix, axis=-1)
    has = suffix.any(axis=-1)
    return np.where(has, np.asarray(rates, dtype=float)[first], np.inf)


def crossing_summary(samples):
    """재표집한 90% 하한의 분포: 값마다 비율과 95% 구간."""
    s = np.asarray(samples, dtype=float)
    vals, cnt = np.unique(s, return_counts=True)
    share = {("none" if not np.isfinite(v) else f"{v:g}"): float(c) / s.size for v, c in zip(vals, cnt)}
    return {"share": share, "ci95": interval(s)}


def sign_flip_p(d, perms, rng):
    """단위별 차 d의 평균이 0인지 보는 양측 부호 바꾸기 검정(무작위 배치)."""
    d = np.asarray(d, dtype=float)
    if not np.any(d):
        return 1.0
    t = abs(d.mean())
    eps = rng.choice(np.array([-1.0, 1.0]), size=(perms, d.size))
    tstar = np.abs(eps @ d) / d.size
    return float((1 + np.count_nonzero(tstar >= t - 1e-12)) / (perms + 1))


def _ratio(w, sums, counts):
    """재표집 가중치 w (b, n)로 구한 비율. sums (n, ...), counts (n,)."""
    num = np.tensordot(w, sums, axes=(1, 0))
    den = w @ counts
    return num / den.reshape((-1,) + (1,) * (num.ndim - 1))


# --- 시뮬레이션: 시드 단위 ----------------------------------------------------------------------------------

def load_runs(path):
    z = np.load(os.path.join(path, "runs.npz"))
    with open(os.path.join(path, "compare.json"), encoding="utf-8") as f:
        res = json.load(f)
    return {k: z[k] for k in z.files}, res


def sim_analysis(runs, res, b=B, perms=PERMS, seed=SEED):
    """runs: compare.run_compare(keep_runs=True)의 배열. res: 같은 실행의 compare.json."""
    rng = np.random.default_rng(seed)
    rates = np.asarray(runs["rates"], dtype=float)
    lo, hi = res["meta"]["blind"]
    blind = (rates >= lo) & (rates <= hi)
    det, fa, near = runs["det"], runs["fa"], runs["near"]            # [V, S, R, N], [V, S, N], [V, S, R, N]
    nv, ns, nr, n = det.shape
    nb = int(blind.sum())
    ids = [str(x) for x in runs["variants"]]
    # 시드마다 센 값과 그 분모
    per = {"fa": (fa.sum(1).astype(float), ns),
           "blind": (det[:, :, blind].sum((1, 2)).astype(float), ns * nb),
           "near": (near.sum((1, 2)).astype(float), ns * nr),
           "jump": (runs["jumpDet"].sum(1).astype(float), ns)}
    by_rate = det.sum(1).astype(float)                                # [V, R, N]
    w = boot_weights(n, b, rng)
    boot = {k: (w @ x.T) / (n * c) for k, (x, c) in per.items()}    # [b, V]
    boot_rate = np.einsum("bn,vrn->bvr", w, by_rate) / (n * ns)       # [b, V, R]
    cross = crossing(boot_rate, rates)                                # [b, V]
    point_cross = crossing(by_rate.sum(-1) / (n * ns), rates)
    variants, checks = [], []
    jv = {v["id"]: v for v in res["variants"]}
    for j, vid in enumerate(ids):
        src = jv[vid]
        row = {"id": vid, "label": src["label"]}
        for k, (x, c) in per.items():
            row[k] = {"rate": float(x[j].sum() / (n * c)), "k": int(x[j].sum()), "n": int(n * c), "ci95": interval(boot[k][:, j])}
        row["fa"]["wilson"] = src["falseAlarm"]["ci95"]
        row["blind"]["wilson"] = src["blindDetect"]["ci95"]
        row["detect"] = [{"rate": float(by_rate[j, i].sum() / (n * ns)), "k": int(by_rate[j, i].sum()), "n": int(n * ns),
                          "ci95": interval(boot_rate[:, j, i])} for i in range(nr)]
        pc = point_cross[j]
        row["crossing"] = {"point": None if not np.isfinite(pc) else float(pc), **crossing_summary(cross[:, j])}
        variants.append(row)
        same = lambda a, o: (a["k"], a["n"]) == (o["k"], o["n"])      # 횟수로 맞춰 본다(저장된 비율의 자릿수와 무관하다)
        checks.append(same(row["fa"], src["falseAlarm"]) and same(row["blind"], src["blindDetect"])
                      and row["crossing"]["point"] == src["minRate"])
    off = runs["nearOff"]                                             # [S, R, N]
    off_s = off.sum((0, 1)).astype(float)
    off_row = {"rate": float(off_s.sum() / (n * ns * nr)), "k": int(off_s.sum()), "n": int(n * ns * nr),
               "ci95": interval((w @ off_s) / (n * ns * nr))}

    pairs = []
    old = {(p["a"], p["b"]): p for p in res["pairs"]}
    for i in range(nv):
        for j in range(i + 1, nv):
            pr = {"a": ids[i], "b": ids[j]}
            for k, (x, c) in per.items():
                if k == "jump":
                    continue
                d = (x[i] - x[j]) / c                                 # 시드마다 비율 차
                pr[k] = {"diff": float(d.mean()), "k": int(x[i].sum() - x[j].sum()), "n": int(n * c),
                         "ci95": interval((w @ d) / n), "p": sign_flip_p(d, perms, rng)}
            o = old.get((ids[i], ids[j]))
            if o:
                pr["blind"]["mcnemar"] = {"onlyA": o["blind"]["onlyA"], "onlyB": o["blind"]["onlyB"], "pHolm": o["blind"]["pHolm"]}
                pr["fa"]["mcnemar"] = {"onlyA": o["falseAlarm"]["onlyA"], "onlyB": o["falseAlarm"]["onlyB"],
                                       "pHolm": o["falseAlarm"]["pHolm"]}
            pairs.append(pr)
    for k in ("fa", "blind", "near"):
        for pr, ph in zip(pairs, compare.holm([pr[k]["p"] for pr in pairs])):
            pr[k]["pHolm"] = float(ph)
    meta = res["meta"]
    return {"scenarios": meta["scenarios"], "profile": meta["profile"], "seeds": int(n), "seed0": meta["seed0"],
            "rates": rates.tolist(), "blind": [lo, hi], "bootstrap": b, "perms": perms, "rngSeed": seed,
            "pointsMatchCompare": bool(all(checks)), "variants": variants, "offNear": off_row, "pairs": pairs}


def cmd_sim(paths, out_dir, b, perms):
    t0 = time.perf_counter()
    out = []
    for p in paths:
        runs, res = load_runs(p)
        r = sim_analysis(runs, res, b, perms)
        r["source"] = os.path.relpath(os.path.abspath(p), os.path.dirname(os.path.abspath(out_dir)))
        out.append(r)
        print(f"{p}: 시드 {r['seeds']}개, 점추정 일치 {r['pointsMatchCompare']} ({time.perf_counter() - t0:.0f} s)",
              file=sys.stderr, flush=True)
    _write(out_dir, "sim.json", {"schema": SCHEMA, "kind": "sim", "createdAt": _now(), "runs": out})


# --- 시뮬레이션: 보정 시드까지 --------------------------------------------------------------------------------

STATS = ("rule", "cusum", "ml", "plugin")          # 탐지기가 모으는 통계
CAL_KINDS = ("rule", "cusum", "fused", "ml", "plugin")


def cal_groups(scenarios):
    """보정 묶음. 가상 시나리오는 다섯을 한데 모아 한 번(시드 1~), 해역은 해역마다 한 번(시드 400001~) 보정한다."""
    from spoofguard import calibrate as cal
    from spoofguard.scenarios import CORE

    out = []
    core = [sc for sc in scenarios if sc in CORE]
    if core:
        out.append({"label": "core", "cal": list(CORE), "eval": core, "seed0": cal.CAL_SEED0, "seeds": cal.CAL_SEEDS})
    for sc in scenarios:
        if sc not in CORE:
            out.append({"label": sc, "cal": [sc], "eval": [sc], "seed0": cal.REGION_SEED0, "seeds": cal.REGION_SEEDS})
    return out


def cal_collect(profile, scenarios, plugin, eval_seeds=200, rates=None, quiet=False):
    """보정 시드와 비교 시드에서 탐지 통계를 모은다. 탐지기는 끄고 회피는 켠다(보정, 비교와 같은 조건).

    묶음마다 cal[k] (보정 시나리오, 보정 시드), clean[k] (시나리오, 시드), pre[k]와 post[k] (시나리오, 속도, 시드)를 더한다.
    k는 STATS다. plugin은 등록된 플러그인 이름이다.
    """
    from spoofguard.sim import make_noise, run_batch, run_steps
    from spoofguard.sweep import CURVE_SEED0, RATES

    rates = [float(r) for r in (rates or RATES)]
    e, nr = int(eval_seeds), len(rates)
    groups = cal_groups(scenarios)
    t0 = time.perf_counter()

    def stats(sc, spoof, rate, idx, noise, split):
        out = {}
        for det in ("ml", plugin):
            res = run_batch(sc, spoof, rate, idx, False, noise, avoidance=True, detector=det, stat_split=split)
            keys = ("rule", "cusum", "ml") if det == "ml" else ("plugin",)
            for k in keys:
                out[k] = (res["stat_pre"][k], res["stat_post"][k]) if split else np.asarray(res[f"{k}_stat_max"], dtype=float)
        return out

    for g in groups:
        cal = {k: [] for k in STATS}
        for sc in g["cal"]:
            noise = make_noise(range(g["seed0"], g["seed0"] + g["seeds"]), run_steps(sc), profile)
            st = stats(sc, "none", 0.0, np.arange(g["seeds"]), noise, False)
            for k in STATS:
                cal[k].append(st[k])
        g["calStat"] = {k: np.stack(v) for k, v in cal.items()}
        clean, pre, post = ({k: [] for k in STATS} for _ in range(3))
        for sc in g["eval"]:
            noise = make_noise(range(CURVE_SEED0, CURVE_SEED0 + e), run_steps(sc), profile)
            st = stats(sc, "none", 0.0, np.arange(e), noise, False)
            dr = stats(sc, "drift", np.repeat(rates, e), np.tile(np.arange(e), nr), noise, True)
            for k in STATS:
                clean[k].append(st[k])
                pre[k].append(dr[k][0].reshape(nr, e))
                post[k].append(dr[k][1].reshape(nr, e))
        g["clean"], g["pre"], g["post"] = ({k: np.stack(v) for k, v in d.items()} for d in (clean, pre, post))
        if not quiet:
            print(f"  {g['label']}: 보정 시드 {g['seeds']}개, 비교 시드 {e}개 ({time.perf_counter() - t0:.0f} s)",
                  file=sys.stderr, flush=True)
    return {"profile": profile, "scenarios": list(scenarios), "plugin": plugin, "evalSeeds": e, "rates": rates,
            "groups": groups}


def cal_thresholds(stat, budget=0.05):
    """보정 통계(이름 → 배열)에서 임계값을 고른다. calibrate._pick과 plugins.calibrate의 규칙과 같다."""
    from spoofguard.calibrate import _quantile

    q, qh = 1.0 - budget, 1.0 - budget / 2.0
    return {"rule": round(_quantile(stat["rule"], q) + 0.01, 2), "cusum": round(_quantile(stat["cusum"], q) + 0.01, 2),
            "fused_thr": round(_quantile(stat["rule"], qh) + 0.01, 2), "fused_h": round(_quantile(stat["cusum"], qh) + 0.01, 2),
            "ml": round(_quantile(stat["ml"], q) + 1e-4, 4),
            "plugin": float(np.nextafter(_quantile(stat["plugin"], q), np.inf))}


def cal_outcomes(g, thr):
    """임계값 thr에서 묶음 g의 비교 실행을 다시 센다. 종류마다 (오경보 (시나리오, 시드), 탐지 (시나리오, 속도, 시드)).

    탐지는 "첫 경보가 위조 시작 이후"다. 시작 앞 최댓값이 임계값 이하이고 시작 뒤 최댓값이 임계값을 넘는 것과 같다.
    """
    c, pre, post = g["clean"], g["pre"], g["post"]
    out = {k: (c[k] > thr[k], (pre[k] <= thr[k]) & (post[k] > thr[k])) for k in STATS}
    t, h = thr["fused_thr"], thr["fused_h"]
    out["fused"] = ((c["rule"] > t) | (c["cusum"] > h),
                    (pre["rule"] <= t) & (pre["cusum"] <= h) & ((post["rule"] > t) | (post["cusum"] > h)))
    return out


def _seed_sums(groups, thrs):
    """묶음마다의 임계값으로 시드별 합을 낸다. fa (종류, 시드), det (종류, 속도, 시드)."""
    fa = det = 0
    for g, thr in zip(groups, thrs):
        o = cal_outcomes(g, thr)
        fa = fa + np.stack([o[k][0].sum(0) for k in CAL_KINDS]).astype(float)
        det = det + np.stack([o[k][1].sum(0) for k in CAL_KINDS]).astype(float)
    return fa, det


def cal_analysis(data, budget=0.05, b=B, seed=SEED, runs=None, res=None, blind=compare.BLIND):
    """보정 시드, 비교 시드, 둘 다를 재표집한 구간을 낸다.

    eval은 임계값을 그대로 두고 비교 시드만(기존 sim과 같은 방식), cal은 비교 시드를 그대로 두고 보정 시드만,
    joint는 둘을 서로 독립으로 함께 재표집한다. 보정 시드 하나를 뽑으면 그 시드의 보정 시나리오가 모두 따라온다.
    runs와 res(compare의 runs.npz와 compare.json)를 주면 임계값과 실행별 결과가 그 비교와 같은지 확인한다.
    """
    rng = np.random.default_rng(seed)
    groups, rates = data["groups"], np.asarray(data["rates"], dtype=float)
    n = data["evalSeeds"]
    ns = sum(len(g["eval"]) for g in groups)
    bl = (rates >= blind[0]) & (rates <= blind[1])
    point_thr = [cal_thresholds({k: v.ravel() for k, v in g["calStat"].items()}, budget) for g in groups]
    fa0, det0 = _seed_sums(groups, point_thr)
    w = boot_weights(n, b, rng)
    ones = np.ones(n)
    thr_s = [[] for _ in groups]
    acc = {m: {"fa": [], "rate": []} for m in ("cal", "joint")}
    for i in range(b):
        thrs = []
        for j, g in enumerate(groups):
            idx = rng.integers(0, g["seeds"], g["seeds"])
            thrs.append(cal_thresholds({k: v[:, idx].ravel() for k, v in g["calStat"].items()}, budget))
            thr_s[j].append(thrs[-1])
        fa, det = _seed_sums(groups, thrs)
        for m, wi in (("cal", ones), ("joint", w[i])):
            acc[m]["fa"].append(fa @ wi / (n * ns))
            acc[m]["rate"].append(det @ wi / (n * ns))
    boot = {m: {"fa": np.array(v["fa"]), "rate": np.array(v["rate"])} for m, v in acc.items()}      # [b, K], [b, K, R]
    boot["eval"] = {"fa": w @ fa0.T / (n * ns), "rate": np.einsum("bn,krn->bkr", w, det0) / (n * ns)}
    point = {"fa": fa0.sum(1) / (n * ns), "rate": det0.sum(2) / (n * ns)}
    pc = crossing(point["rate"], rates)
    # 점추정은 횟수도 함께 둔다. 속도별 비율의 평균은 실수 오차 때문에 가운데 값(39.35%)이 어느 쪽으로도 갈 수 있다.
    k_fa, k_det, nb = fa0.sum(1), det0.sum(2), int(bl.sum())
    k_blind = k_det[:, bl].sum(1)

    ids = {"rule": "rule", "cusum": "cusum", "fused": "fused", "ml": "ml", "plugin": data["plugin"]}
    dets = []
    for j, k in enumerate(CAL_KINDS):
        row = {"id": ids[k], "fa": {"rate": float(point["fa"][j]), "k": int(k_fa[j]), "n": int(n * ns)},
               "blind": {"rate": float(point["rate"][j, bl].mean()), "k": int(k_blind[j]), "n": int(n * ns * nb)},
               "crossing": {"point": None if not np.isfinite(pc[j]) else float(pc[j])}, "detect": []}
        for m in ("eval", "cal", "joint"):
            row["fa"][m] = interval(boot[m]["fa"][:, j])
            row["blind"][m] = interval(boot[m]["rate"][:, j][:, bl].mean(1))
            row["crossing"][m] = crossing_summary(crossing(boot[m]["rate"][:, j], rates))
        for i, r in enumerate(rates):
            row["detect"].append({"rate": float(r), "detect": float(point["rate"][j, i]), "k": int(k_det[j, i]), "n": int(n * ns),
                                  **{m: interval(boot[m]["rate"][:, j, i]) for m in ("eval", "cal", "joint")}})
        dets.append(row)

    # 짝 비교: 같은 재표집 안에서 두 탐지기의 차(a − b)를 본다
    pairs = []
    for a in range(len(CAL_KINDS)):
        for c in range(a + 1, len(CAL_KINDS)):
            row = {"a": ids[CAL_KINDS[a]], "b": ids[CAL_KINDS[c]],
                   "blind": {"diff": float((point["rate"][a, bl] - point["rate"][c, bl]).mean()),
                             "k": int(k_blind[a] - k_blind[c]), "n": int(n * ns * nb)},
                   "fa": {"diff": float(point["fa"][a] - point["fa"][c]), "k": int(k_fa[a] - k_fa[c]), "n": int(n * ns)}}
            for m in ("eval", "cal", "joint"):
                row["blind"][m] = interval((boot[m]["rate"][:, a][:, bl] - boot[m]["rate"][:, c][:, bl]).mean(1))
                row["fa"][m] = interval(boot[m]["fa"][:, a] - boot[m]["fa"][:, c])
            pairs.append(row)

    out_groups = []
    for g, thr, samples in zip(groups, point_thr, thr_s):
        out_groups.append({"label": g["label"], "calScenarios": g["cal"], "evalScenarios": g["eval"], "seed0": g["seed0"],
                           "seeds": g["seeds"],
                           "thresholds": {k: {"point": v, "ci95": interval([s_[k] for s_ in samples])} for k, v in thr.items()}})
    out = {"profile": data["profile"], "scenarios": data["scenarios"], "plugin": data["plugin"], "evalSeeds": n,
           "rates": rates.tolist(), "blind": list(blind), "budget": budget, "bootstrap": b, "rngSeed": seed,
           "groups": out_groups, "detectors": dets, "pairs": pairs}
    if runs is not None and res is not None:
        out.update(_cal_check(data, groups, point_thr, runs, res, ids))
    return out


def _cal_check(data, groups, point_thr, runs, res, ids):
    """다시 고른 임계값과 다시 센 실행별 결과가 compare의 것과 같은지."""
    vid = [str(x) for x in runs["variants"]]
    scn = list(res["meta"]["scenarios"])
    jv = {v["id"]: v for v in res["variants"]}
    same_thr, same_runs = True, True
    for g, thr in zip(groups, point_thr):
        o = cal_outcomes(g, thr)
        for si, sc in enumerate(g["eval"]):
            s_run = scn.index(sc)
            used = {k: jv[ids[k]]["thresholdsByScenario"][s_run] for k in CAL_KINDS if ids[k] in jv}
            # compare.json은 ML 기준을 소수 셋째 자리까지만 적는다
            want = {"rule": ("threshold", thr["rule"], 1e-9), "cusum": ("h", thr["cusum"], 1e-9), "ml": ("z", thr["ml"], 5.1e-4),
                    "plugin": ("threshold", thr["plugin"], 1e-9)}
            for k, (field, v, tol) in want.items():
                if k in used:
                    same_thr &= bool(np.isclose(used[k][field], v, rtol=0, atol=tol))
            if "fused" in used:
                same_thr &= used["fused"]["threshold"] == thr["fused_thr"] and used["fused"]["h"] == thr["fused_h"]
            for k in CAL_KINDS:
                if ids[k] not in vid:
                    continue
                v = vid.index(ids[k])
                same_runs &= bool(np.array_equal(runs["fa"][v, s_run], o[k][0][si])
                                  and np.array_equal(runs["det"][v, s_run], o[k][1][si]))
    return {"thresholdsMatchCompare": bool(same_thr), "runsMatchCompare": bool(same_runs)}


def cmd_cal(name, profile, scenarios, plugin_spec, out_dir, b, runs_dir=None, eval_seeds=200, rates=None):
    from spoofguard import plugins
    from spoofguard.scenarios import CORE

    t0 = time.perf_counter()
    scenarios = list(CORE) if scenarios in (None, ["core"]) else list(scenarios)
    cls = plugins.load(plugin_spec)
    data = cal_collect(profile, scenarios, cls.name, eval_seeds, rates)
    runs, res = load_runs(runs_dir) if runs_dir else (None, None)
    out = cal_analysis(data, b=b, runs=runs, res=res)
    out.update(name=name, schema=SCHEMA, kind="cal", createdAt=_now(), seconds=round(time.perf_counter() - t0, 1))
    if runs_dir:
        out["source"] = os.path.relpath(os.path.abspath(runs_dir), os.path.dirname(os.path.abspath(out_dir)))
    print(f"{name}: 임계값 일치 {out.get('thresholdsMatchCompare')}, 실행별 결과 일치 {out.get('runsMatchCompare')} "
          f"({out['seconds']:.0f} s)", file=sys.stderr, flush=True)
    _write(out_dir, f"cal-{name}.json", out)
    return out


# --- 실측: 시간 블록 ------------------------------------------------------------------------------------------

def block_ids(voyages, t0, hours):
    """항해와 시간 블록(시작 시각을 hours로 나눈 몫)을 합친 블록 번호와, 블록마다의 항해."""
    key = np.array([f"{v}:{int(t // (hours * 3600.0))}" for v, t in zip(voyages, t0)])
    uniq, inv = np.unique(key, return_inverse=True)
    return inv, np.array([u.split(":")[0] for u in uniq])


def block_weights(block_voyage, b, rng):
    """항해마다 그 항해의 블록을 같은 수만큼 복원 추출한 횟수. (b, 블록 수)."""
    w = np.zeros((b, block_voyage.size))
    for v in np.unique(block_voyage):
        idx = np.flatnonzero(block_voyage == v)
        w[:, idx] = rng.multinomial(idx.size, np.full(idx.size, 1.0 / idx.size), size=b)
    return w


def non_overlapping(voyages, t0, length):
    """항해마다 시작 순서대로, 앞에서 고른 창과 겹치지 않는 창만 고른다."""
    keep = np.zeros(len(t0), dtype=bool)
    last = {}
    for i in np.lexsort((t0, voyages)):
        v = voyages[i]
        if v not in last or t0[i] >= last[v] + length:
            keep[i] = True
            last[v] = t0[i]
    return keep


def _wilson(hits):
    k, n = int(np.sum(hits)), int(np.size(hits))
    lo, hi = wilson(k, n)
    return {"rate": None if n == 0 else k / n, "k": k, "n": n, "ci95": [float(lo), float(hi)]}


def window_stats(fa, det, rates, weights, inv, keep):
    """창별 오경보 fa (N), 탐지 det (N, M)의 점추정, 블록 재표집 구간, 겹치지 않는 창 결과."""
    x = np.concatenate([fa[:, None], det], axis=1).astype(float)     # (N, 1 + M)
    out = {"fa": _wilson(fa), "detect": [_wilson(det[:, m]) for m in range(det.shape[1])], "blocks": {}}
    pc = crossing(det.mean(0), rates)
    out["crossing"] = None if not np.isfinite(pc) else float(pc)
    for h, w in weights.items():
        nb = w.shape[1]
        sums = np.zeros((nb, x.shape[1]))
        np.add.at(sums, inv[h], x)
        cnt = np.bincount(inv[h], minlength=nb).astype(float)
        est = _ratio(w, sums, cnt)                                     # (b, 1 + M)
        out["blocks"][h] = {"n": int(nb), "fa": interval(est[:, 0]),
                            "detect": [interval(est[:, 1 + m]) for m in range(det.shape[1])],
                            "crossing": crossing_summary(crossing(est[:, 1:], rates))}
    out["nonOverlap"] = {"fa": _wilson(fa[keep]), "detect": [_wilson(det[keep, m]) for m in range(det.shape[1])]}
    return out


def profile_diff(fa_a, fa_b, weights, inv):
    """같은 창의 두 오경보(예: random과 channel 보정)의 차 a − b와, 같은 블록 재표집으로 구한 구간."""
    d = fa_a.astype(float) - fa_b.astype(float)
    out = {"diff": float(d.mean()), "k": int(d.sum()), "n": int(d.size), "blocks": {}}
    for h, w in weights.items():
        nb = w.shape[1]
        sums = np.bincount(inv[h], weights=d, minlength=nb)
        cnt = np.bincount(inv[h], minlength=nb).astype(float)
        out["blocks"][h] = interval((w @ sums) / (w @ cnt))
    return out


def real_zone_windows(data_root):
    """threat_bounds._real_zones와 같은 순서로 해역 종류마다 창을 모으고, 항해와 시작 시각도 붙인다."""
    import real_pool as rp
    import threat_bounds as tb
    zones = {}
    for voyage in rp.DEFAULT:
        gps, vel, meta = tb._real_windows(data_root, voyage, 540, 270)
        z = np.array([rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta])
        t0 = np.array([m["t0"] for m in meta], dtype=float)
        for zone in rp.ZONE_NAMES:
            sel = z == zone
            if sel.any():
                zones.setdefault(zone, []).append((gps[sel], vel[sel], np.array([voyage] * int(sel.sum())), t0[sel]))
    return {z: tuple(np.concatenate([part[i] for part in v]) for i in range(4)) for z, v in zones.items()}


def cmd_real(out_dir, data_root, b, length=540, antenna="past"):
    import real_validate as rv
    import threat_bounds as tb
    tb.ANTENNA = antenna
    t0c = time.perf_counter()
    rng = np.random.default_rng(SEED)
    rates = list(tb.REAL_RATES)
    bound = None
    bpath = os.path.join(data_root, "threat", "bound.json")
    if os.path.exists(bpath):
        with open(bpath, encoding="utf-8") as f:
            bj = json.load(f)
        if bj.get("antenna", "whole") == antenna:     # 다른 안테나 방식으로 만든 bound.json과는 맞춰 보지 않는다
            bound = {(r["zone"], r["profile"]): r for r in bj["real"]}
    rows = []
    for zone, (gps, vel, voy, t0) in real_zone_windows(data_root).items():
        inv, weights = {}, {}
        for h in BLOCK_HOURS:
            key = f"{h:g}h"
            inv[key], bv = block_ids(voy, t0, h)
            weights[key] = block_weights(bv, b, rng)    # 같은 해역의 모든 탐지기와 프로필이 같은 재표집을 쓴다
        keep = non_overlapping(voy, t0, length)
        fa_by = {}
        for profile in ("random", "channel"):
            name = tb._use_plugin(profile, data_root)
            params = detectors.params_for(None, profile=profile)
            dets = {}
            for k in list(rv.KINDS) + [name]:
                e = rv.evaluate(gps, vel, [k], rates, params, seed=1, per_window=True)["kinds"][k]
                pw = e["_perWindow"]
                fa_by[(profile, k)] = pw["falseAlarm"]
                st = window_stats(pw["falseAlarm"], pw["detect"], rates, weights, inv, keep)
                if bound is not None:
                    ref = bound[(zone, profile)]["detectors"][k]
                    st["matchesBound"] = bool(st["fa"]["rate"] == ref["fa"]
                                              and [d["rate"] for d in st["detect"]] == ref["detect"]
                                              and st["crossing"] == ref["minRate"])
                dets[k] = st
            rows.append({"zone": zone, "profile": profile, "n": int(len(t0)), "voyages": sorted(set(voy.tolist())),
                         "nonOverlapN": int(keep.sum()), "detectors": dets})
        rows[-1]["profileDiff"] = {k: profile_diff(fa_by[("random", k)], fa_by[("channel", k)], weights, inv)
                                   for k in rv.KINDS}
        print(f"실측 {zone} 창 {len(t0)}개 ({time.perf_counter() - t0c:.0f} s)", file=sys.stderr, flush=True)
    _write(out_dir, "real.json", {"schema": SCHEMA, "kind": "real", "createdAt": _now(), "antenna": antenna, "rates": rates,
                                  "blockHours": list(BLOCK_HOURS), "bootstrap": b, "rngSeed": SEED, "length": length,
                                  "seconds": round(time.perf_counter() - t0c, 1), "zones": rows})


# --- 보고서 ---------------------------------------------------------------------------------------------------

ZONES = {"open": "넓은 바다", "harbor": "항만 접근", "channel": "좁은 수로"}
KLAB = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "kfnis": "칼만", "kfnis_ch": "칼만(수로)"}


def _pc(x, nd=1):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율 숫자로 쓴다."""
    if x is None or (isinstance(x, dict) and x.get("rate") is None):
        return "–"
    return numfmt.prop(x, nd)


def _sg(x, nd=1):
    """비율 차를 부호를 붙인 %p 숫자로 쓴다. 횟수 차(k, n)가 있으면 횟수에서 셈한다."""
    c = numfmt.counts(x)
    t = numfmt.ratio(c[0], c[1], nd) if c is not None else numfmt.pct(x["diff"] if isinstance(x, dict) else x, nd)
    return t if t.startswith("-") else "+" + t


def _pd(x, nd=1):
    """속도 하나의 탐지율. 횟수가 있으면 횟수에서 셈한다."""
    c = numfmt.counts(x)
    return numfmt.ratio(c[0], c[1], nd) if c is not None else numfmt.pct(x["detect"], nd)


def _ci(c, nd=1):
    return "–" if c is None else f"{_pc(c[0], nd)}~{_pc(c[1], nd)}"


def _cross(c):
    if c is None:
        return "–"
    parts = [f"{k} {numfmt.pct(v, 0)}%" for k, v in sorted(c["share"].items(), key=lambda kv: (kv[0] == "none", kv[0]))]
    return ", ".join(parts)


def _p(p):
    return numfmt.pvalue(p)


def report_md(root):
    L = ["# 시드 단위 재표집과 시간 블록 재표집", ""]
    sp = os.path.join(root, "sim.json")
    if os.path.exists(sp):
        with open(sp, encoding="utf-8") as f:
            sim = json.load(f)
        for r in sim["runs"]:
            L += [f"## 시뮬레이션: {r['profile']}, {', '.join(r['scenarios'])}", "",
                  f"시드 {r['seeds']}개를 단위로 {r['bootstrap']}번 재표집했다. 구간은 백분위 95% 구간이다. "
                  f"점추정이 compare.json과 같은지: {r['pointsMatchCompare']}.", "",
                  "| 탐지기 | 오경보 %(Wilson, 시드 재표집) | 사각지대 탐지 %(Wilson, 시드 재표집) | 근접 위험 % (시드 재표집) | 90% 하한(재표집에서 나온 비율) |",
                  "|---|---|---|---|---|"]
            for v in r["variants"]:
                L.append(f"| {v['label']} | {_pc(v['fa'])} ({_ci(v['fa']['wilson'])}, {_ci(v['fa']['ci95'])}) | "
                         f"{_pc(v['blind'])} ({_ci(v['blind']['wilson'])}, {_ci(v['blind']['ci95'])}) | "
                         f"{_pc(v['near'])} ({_ci(v['near']['ci95'])}) | "
                         f"{'–' if v['crossing']['point'] is None else v['crossing']['point']} ({_cross(v['crossing'])}) |")
            L += ["", f"탐지기 없음의 근접 위험: {_pc(r['offNear'])}% ({_ci(r['offNear']['ci95'])}).", "",
                  "짝 비교: 시드마다 비율 차를 구하고, 차의 평균과 시드 재표집 구간, 부호 바꾸기 검정의 Holm p를 적는다. "
                  "옛 McNemar Holm p는 실행을 독립으로 본 값이다.", "",
                  "| A − B | 사각지대 탐지 차 %p (구간), Holm p | 옛 McNemar Holm p | 오경보 차 %p (구간), Holm p | 근접 위험 차 %p (구간), Holm p |",
                  "|---|---|---|---|---|"]
            for pr in r["pairs"]:
                mc = pr["blind"].get("mcnemar")
                L.append(f"| {pr['a']} − {pr['b']} | {_sg(pr['blind'])} ({_ci(pr['blind']['ci95'])}), {_p(pr['blind']['pHolm'])} | "
                         f"{'–' if not mc else _p(mc['pHolm'])} | "
                         f"{_sg(pr['fa'])} ({_ci(pr['fa']['ci95'])}), {_p(pr['fa']['pHolm'])} | "
                         f"{_sg(pr['near'])} ({_ci(pr['near']['ci95'])}), {_p(pr['near']['pHolm'])} |")
            L.append("")
    for name in sorted(f for f in os.listdir(root) if f.startswith("cal-") and f.endswith(".json")):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            c = json.load(f)
        L += _cal_md(c)
    rp_ = os.path.join(root, "real.json")
    if os.path.exists(rp_):
        with open(rp_, encoding="utf-8") as f:
            real = json.load(f)
        rates = real["rates"]
        hs = [f"{h:g}h" for h in real["blockHours"]]
        L += ["## 실측 창: 시간 블록 재표집", "",
              f"항해마다 시간 블록({', '.join(hs)})을 그 항해의 블록 수만큼 복원 추출했다({real['bootstrap']}번). "
              "겹치지 않는 창은 항해마다 앞에서부터 앞 창과 겹치지 않는 창만 고른 것이다.", ""]
        for z in real["zones"]:
            L += [f"### {ZONES[z['zone']]}, {z['profile']} (창 {z['n']}개, 겹치지 않는 창 {z['nonOverlapN']}개)", "",
                  "| 탐지기 | 오경보 % | Wilson | " + " | ".join(f"블록 {h}" for h in hs) + " | 겹치지 않는 창 | 90% 하한 | "
                  + " | ".join(f"하한 분포 {h}" for h in hs) + " |",
                  "|---|---:|---|" + "---|" * len(hs) + "---|---:|" + "---|" * len(hs)]
            for k, d in z["detectors"].items():
                no = d["nonOverlap"]["fa"]
                L.append(f"| {KLAB.get(k, k)} | {_pc(d['fa'])} | {_ci(d['fa']['ci95'])} | "
                         + " | ".join(f"{_ci(d['blocks'][h]['fa'])} ({d['blocks'][h]['n']}개)" for h in hs)
                         + f" | {_pc(no)} ({_ci(no['ci95'])}) | {'–' if d['crossing'] is None else d['crossing']} | "
                         + " | ".join(_cross(d["blocks"][h]["crossing"]) for h in hs) + " |")
            L += ["", "탐지율(%, 점추정과 블록 구간 " + ", ".join(hs) + "):", "",
                  "| 탐지기 | " + " | ".join(f"{r:g} m/s" for r in rates) + " |", "|---|" + "---|" * len(rates)]
            for k, d in z["detectors"].items():
                L.append(f"| {KLAB.get(k, k)} | " + " | ".join(
                    f"{_pc(d['detect'][m])} (" + " / ".join(_ci(d['blocks'][h]['detect'][m]) for h in hs) + ")"
                    for m in range(len(rates))) + " |")
            miss = [k for k, d in z["detectors"].items() if d.get("matchesBound") is False]
            L += ["", f"bound.json과 점추정이 다른 탐지기: {', '.join(miss) if miss else '없음'}.", ""]
            if "profileDiff" in z:
                L += ["오경보 차(random − channel, %p, 같은 블록 재표집 구간 " + ", ".join(hs) + "): " + ", ".join(
                    f"{KLAB.get(k, k)} {_sg(v)} (" + " / ".join(_ci(v['blocks'][h]) for h in hs) + ")"
                    for k, v in z["profileDiff"].items()), ""]
    return "\n".join(L)


def _cal_md(c):
    """cal-<이름>.json 하나를 표로. 구간은 "비교 시드만 / 보정 시드만 / 둘 다"의 순서다."""
    tl = {"rule": "규칙 임계값(m)", "cusum": "CUSUM h", "fused_thr": "결합의 규칙 임계값(m)", "fused_h": "결합의 CUSUM h",
          "ml": "ML z", "plugin": "칼만 임계값"}
    check = ""
    if "runsMatchCompare" in c:
        check = (f" 다시 고른 임계값이 compare.json과 같은지: {c['thresholdsMatchCompare']}. "
                 f"다시 센 실행별 결과가 runs.npz와 같은지: {c['runsMatchCompare']}.")
    L = [f"## 보정 시드까지 재표집: {c['name']} ({c['profile']}, {', '.join(c['scenarios'])})", "",
         f"비교 시드 {c['evalSeeds']}개와 보정 시드를 {c['bootstrap']}번 재표집했다. 구간은 백분위 95% 구간이다.{check}", "",
         "임계값(점추정과 보정 시드 재표집 구간):", "",
         "| 보정 묶음 | 보정 시드 | " + " | ".join(tl.values()) + " |", "|---|---:|" + "---|" * len(tl)]

    def num(v):
        return "–" if v is None else f"{v:.4g}"

    for g in c["groups"]:
        L.append(f"| {g['label']} | {g['seeds']} | " + " | ".join(
            f"{num(g['thresholds'][k]['point'])} ({num(g['thresholds'][k]['ci95'][0])}~{num(g['thresholds'][k]['ci95'][1])})"
            for k in tl) + " |")
    L += ["", "| 탐지기 | 오경보 %(비교 시드만 / 보정 시드만 / 둘 다) | 사각지대 탐지 %(같은 순서) | 90% 하한 | 하한 분포(둘 다) |",
          "|---|---|---|---:|---|"]
    for d in c["detectors"]:
        L.append(f"| {KLAB.get(d['id'], d['id'])} | {_pc(d['fa'])} ({_ci(d['fa']['eval'])} / {_ci(d['fa']['cal'])} / {_ci(d['fa']['joint'])}) | "
                 f"{_pc(d['blind'])} ({_ci(d['blind']['eval'])} / {_ci(d['blind']['cal'])} / {_ci(d['blind']['joint'])}) | "
                 f"{'–' if d['crossing']['point'] is None else d['crossing']['point']} | {_cross(d['crossing']['joint'])} |")
    rates = c["rates"]
    L += ["", "속도별 탐지율(%, 점추정과 둘 다 재표집한 구간):", "",
          "| 탐지기 | " + " | ".join(f"{r:g}" for r in rates) + " |", "|---|" + "---|" * len(rates)]
    for d in c["detectors"]:
        L.append(f"| {KLAB.get(d['id'], d['id'])} | " + " | ".join(
            f"{_pd(x)} ({_ci(x['joint'])})" for x in d["detect"]) + " |")
    if c.get("pairs"):
        L += ["", "짝 비교(A − B, %p, 구간은 비교 시드만 / 보정 시드만 / 둘 다):", "",
              "| A − B | 사각지대 탐지 차 | 오경보 차 |", "|---|---|---|"]
        for pr in c["pairs"]:
            L.append(f"| {KLAB.get(pr['a'], pr['a'])} − {KLAB.get(pr['b'], pr['b'])} | "
                     f"{_sg(pr['blind'])} ({_ci(pr['blind']['eval'])} / {_ci(pr['blind']['cal'])} / {_ci(pr['blind']['joint'])}) | "
                     f"{_sg(pr['fa'])} ({_ci(pr['fa']['eval'])} / {_ci(pr['fa']['cal'])} / {_ci(pr['fa']['joint'])}) |")
    L.append("")
    return L


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _write(out_dir, name, obj):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{path}를 썼습니다", file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="resample", description="시드 단위와 시간 블록 재표집으로 불확실성을 잰다")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sim")
    p.add_argument("runs", nargs="+", help="runs.npz와 compare.json이 있는 폴더")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bootstrap", type=int, default=B)
    p.add_argument("--perms", type=int, default=PERMS)
    p = sub.add_parser("real")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--data-root", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>와 bench-kf가 있는 폴더")
    p.add_argument("--bootstrap", type=int, default=B)
    p.add_argument("--antenna", choices=("past", "whole"), default="past",
                   help="실측 창의 안테나 위치(threat_bounds.ANTENNA와 같은 뜻)")
    p = sub.add_parser("cal", help="보정 시드까지 재표집한다(가상 시나리오 또는 해역)")
    p.add_argument("--name", required=True, help="결과 파일 이름(cal-<name>.json)")
    p.add_argument("--profile", choices=("random", "channel"), default="random")
    p.add_argument("--scenarios", nargs="+", help="기본은 가상 시나리오 다섯. 해역은 nyc sf처럼 준다")
    p.add_argument("--plugin", required=True, help="함께 볼 플러그인(모듈:클래스)")
    p.add_argument("--runs", help="같은 비교의 runs.npz와 compare.json이 있는 폴더(점추정 확인용)")
    p.add_argument("--rates", type=float, nargs="+", help="위조 속도 격자(m/s). 기본은 비교와 같은 격자. 촘촘한 격자에는 --runs를 주지 않는다")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--bootstrap", type=int, default=B)
    p = sub.add_parser("report")
    p.add_argument("root")
    a = ap.parse_args(argv)
    if a.cmd == "cal":
        cmd_cal(a.name, a.profile, a.scenarios, a.plugin, a.out, a.bootstrap, a.runs, rates=a.rates)
    elif a.cmd == "sim":
        cmd_sim(a.runs, a.out, a.bootstrap, a.perms)
    elif a.cmd == "real":
        cmd_real(a.out, a.data_root, a.bootstrap, antenna=a.antenna)
    else:
        path = os.path.join(a.root, "report.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(report_md(a.root))
        print(f"{path}를 썼습니다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
