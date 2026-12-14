"""실측 넓은 바다 창에서 임계값을 그 자료에 맞추면 탐지가 어떻게 바뀌는지 잰다(docs/real-data.md §9).

시뮬레이터에서 정한 임계값은 시뮬레이터의 GNSS 잡음 위에서 정한 값이다. 실측 GNSS가 더 조용하면 위조 없는 통계가
임계값보다 한참 아래에 놓인다. 그러면 같은 임계값으로는 오경보도 적고 탐지도 적다. 이 도구는 네 가지를 잰다.

- 위조 없는 창의 통계 분포: 실측 넓은 바다 창과 시뮬레이터 창.
- 잡음이 없는 직선 항적에 위조만 넣었을 때의 통계(위조가 혼자 만드는 크기).
- 항해 하나를 빼고 나머지 항해의 위조 없는 창으로 임계값을 정해(예산 5%) 뺀 항해를 잰 오경보와 탐지율.
- 실측 GNSS에 흰 잡음을 더했을 때 시뮬레이터 임계값의 오경보와 탐지율.

탐지기를 끄고 통계의 최댓값을 위조 시작 앞과 뒤로 나눠 모은다(Detector.set_split). 임계값 h의 첫 경보가 위조 시작
이후라는 것은 "앞 최댓값 ≤ h < 뒤 최댓값"과 같아서, 임계값을 바꿔도 탐지기를 다시 돌리지 않는다.
실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/real_recal.py -o ../results/real-recal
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
from spoofguard import detectors, numfmt, plugins  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402

import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.real-recal/1"
RATES = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0)
SIGMAS = (0.0, 1.0, 2.0, 3.0)      # 더하는 흰 잡음의 표준편차(m, 축마다)
KLAB = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "plugin": "칼만"}
SLAB = {"rule": "규칙 잔차(m)", "cusum": "CUSUM g", "ml": "ML z", "plugin": "칼만 점수"}


def window_stats(gps, vel, plugin, params, rates=RATES, seed=1, chunk=300):
    """창 N개의 통계를 모은다. clean[k] (N,), pre[k]와 post[k] (N, 속도). k는 resample.STATS다."""
    n, length = gps.shape[:2]
    m = len(rates)
    start, ang = rv.spoof_plan(n, rates, seed)
    clean = {k: np.zeros(n) for k in rs.STATS}
    pre = {k: np.zeros((n, m)) for k in rs.STATS}
    post = {k: np.zeros((n, m)) for k in rs.STATS}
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
        for kind, keys in (("ml", ("rule", "cusum", "ml")), (plugin, ("plugin",))):
            det = detectors.Detector(bg.shape[0], np.full(bg.shape[0], kind, dtype=object), False, params=params, dt=1.0)
            det.set_split(split)
            for i in range(length):
                det.update(float(i), bg[:, i], bv[:, i])
            for k in keys:
                clean[k][sl] = getattr(det, f"{k}_stat_max")[:c]
                pre[k][sl] = det.stat_pre[k][c:].reshape(c, m)
                post[k][sl] = det.stat_post[k][c:].reshape(c, m)
    return {"clean": clean, "pre": pre, "post": post}


def fixed_thresholds(params, plugin):
    """지금 쓰는 임계값(시뮬레이터 보정값)을 resample.cal_thresholds와 같은 모양으로."""
    ft, fh = detectors.thresholds_for("fused", params=params)
    return {"rule": float(detectors.thresholds_for("rule", params=params)[0]),
            "cusum": float(detectors.thresholds_for("cusum", params=params)[1]),
            "fused_thr": float(ft), "fused_h": float(fh), "ml": float(params["ml"]["z"]),
            "plugin": float(plugins.threshold_for(plugin))}


def recount(st, thr, rows=slice(None)):
    """임계값 thr에서 다시 센다. 종류마다 (오경보 (N,), 탐지 (N, 속도))."""
    g = {"clean": {k: v[rows][None] for k, v in st["clean"].items()},
         "pre": {k: v[rows].T[None] for k, v in st["pre"].items()},
         "post": {k: v[rows].T[None] for k, v in st["post"].items()}}
    return {k: (fa[0], det[0].T) for k, (fa, det) in rs.cal_outcomes(g, thr).items()}


def _rates_of(o, rates):
    out = {}
    for k, (fa, det) in o.items():
        d = det.mean(axis=0)
        c = rs.crossing(d, rates)
        out[k] = {"fa": float(fa.mean()), "faK": int(fa.sum()), "n": int(fa.size),
                  "detect": [float(x) for x in d], "crossing": None if not np.isfinite(c) else float(c)}
    return out


def leave_one_out(st, groups, budget=0.05, rates=RATES):
    """묶음(항해) 하나를 빼고 나머지의 위조 없는 창으로 임계값을 정해, 뺀 묶음을 잰다."""
    g = np.asarray(groups)
    per, fa, det = {}, {k: [] for k in rs.CAL_KINDS}, {k: [] for k in rs.CAL_KINDS}
    for v in sorted(set(groups)):
        te = g == v
        thr = rs.cal_thresholds({k: x[~te] for k, x in st["clean"].items()}, budget)
        o = recount(st, thr, te)
        per[v] = {"thresholds": thr, "detectors": _rates_of(o, rates)}
        for k in rs.CAL_KINDS:
            fa[k].append(o[k][0])
            det[k].append(o[k][1])
    pooled = _rates_of({k: (np.concatenate(fa[k]), np.concatenate(det[k])) for k in rs.CAL_KINDS}, rates)
    return {"pooled": pooled, "groups": per}


def _quant(x):
    return {f"p{int(p * 100):02d}": float(np.quantile(x, p)) for p in (0.05, 0.5, 0.95, 0.99)}


def step_mismatch(gps, vel):
    """창마다 한 스텝 GNSS 이동과 속력계와 자이로 속도의 차의 표준편차(m, 축마다). GNSS 잡음의 크기를 본다."""
    d = np.diff(gps, axis=1) - vel[:, 1:]
    d = d - d.mean(axis=1, keepdims=True)
    return np.sqrt((d ** 2).mean(axis=(1, 2)))


def describe(gps, vel, plugin, params, thr, rates=RATES):
    st = window_stats(gps, vel, plugin, params, rates)
    return st, {"n": int(gps.shape[0]), "stepMismatch": _quant(step_mismatch(gps, vel)),
                "clean": {k: _quant(v) for k, v in st["clean"].items()},
                "fixed": _rates_of(recount(st, thr), rates)}


def run(data_root, sim_seeds=200, noise_windows=600, budget=0.05, rates=RATES):
    t0 = time.perf_counter()
    params = detectors.params_for(None, profile="random")
    plugin = tb._use_plugin("random", data_root)
    thr = fixed_thresholds(params, plugin)
    gps, vel, voyages = tb._real_zones(data_root)["open"]
    st, real = describe(gps, vel, plugin, params, thr, rates)
    real["voyages"] = sorted(set(voyages))
    real["leaveOneOut"] = leave_one_out(st, voyages, budget, rates)
    # bound.json과 같은 속도 격자로 한 번 더 세어, 경보 시각으로 센 값과 같은지 본다
    chk = _rates_of(recount(window_stats(gps, vel, plugin, params, tb.REAL_RATES), thr), tb.REAL_RATES)
    bp = os.path.join(data_root, "threat", "bound.json")
    match = None
    if os.path.exists(bp):
        with open(bp, encoding="utf-8") as f:
            row = next(r for r in json.load(f)["real"] if r["zone"] == "open" and r["profile"] == "random")
        match = all(abs(row["detectors"][plugin if k == "plugin" else k]["fa"] - chk[k]["fa"]) < 1e-4
                    and np.allclose(row["detectors"][plugin if k == "plugin" else k]["detect"], chk[k]["detect"], atol=1e-4)
                    for k in rs.CAL_KINDS)
    print(f"실측 창 {gps.shape[0]}개 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)

    sg, sv, _ = rv.sim_windows(list(CORE), sim_seeds, profile="random")
    _, simw = describe(sg, sv, plugin, params, thr, rates)

    # 잡음 없는 직선 항적: GNSS가 속력계와 자이로 속도의 적분과 같아, 위조가 없으면 통계가 0이다
    v0 = np.tile(np.array([[0.0, 5.0]]), (200, gps.shape[1], 1))
    s0 = window_stats(np.cumsum(v0, axis=1) - v0[:, :1], v0, plugin, params, rates)
    free = {k: [_quant(s0["post"][k][:, m]) for m in range(len(rates))] for k in rs.STATS}

    rng = np.random.default_rng(7)
    sel = np.sort(rng.choice(gps.shape[0], size=min(noise_windows, gps.shape[0]), replace=False))
    noise = []
    for sigma in SIGMAS:
        g2 = gps[sel] + rng.normal(0.0, sigma, size=gps[sel].shape)
        _, d = describe(g2, vel[sel], plugin, params, thr, rates)
        noise.append({"sigma": sigma, **d})
    return {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "profile": "random",
            "plugin": plugin, "rates": list(rates), "budget": budget, "fixedThresholds": thr, "matchesBound": match,
            "real": real, "sim": {"seeds": sim_seeds, "scenarios": list(CORE), **simw}, "noiseFree": free,
            "addedNoise": noise, "seconds": round(time.perf_counter() - t0, 1)}


def _pct(x):
    return f"{numfmt.pct(x, 1)}"


def report_md(res):
    rates, plugin = res["rates"], res["plugin"]
    real, simw = res["real"], res["sim"]
    L = ["# 실측 넓은 바다 창에서 임계값을 다시 맞춘 결과", "",
         f"- 생성: {res['createdAt']}, 프로필 {res['profile']}, 플러그인 {plugin}, 예산 {res['budget'] * 100:g}%",
         f"- 실측 넓은 바다 창 {real['n']}개(항해 {', '.join(real['voyages'])}), 시뮬레이터 창 {simw['n']}개",
         f"- 시뮬레이터 임계값으로 다시 센 값이 bound.json과 같은지: {res['matchesBound']}", "",
         "## 1. 위조 없는 창의 통계", "",
         "| 통계 | 시뮬레이터 임계값 | 실측 5% / 50% / 95% / 99% | 시뮬레이터 창 5% / 50% / 95% / 99% |", "|---|---:|---|---|"]
    tk = {"rule": "rule", "cusum": "cusum", "ml": "ml", "plugin": "plugin"}
    for k in rs.STATS:
        q = lambda d: " / ".join(f"{d['clean'][k][p]:.4g}" for p in ("p05", "p50", "p95", "p99"))
        L.append(f"| {SLAB[k]} | {res['fixedThresholds'][tk[k]]:.4g} | {q(real)} | {q(simw)} |")
    sm = lambda d: f"{numfmt.fixed(d['stepMismatch']['p50'], 2)} m(5~95% {numfmt.fixed(d['stepMismatch']['p05'], 2)}~{numfmt.fixed(d['stepMismatch']['p95'], 2)})"
    L += ["", f"한 스텝 GNSS 이동과 속력계와 자이로 속도의 차(축마다 표준편차, 창의 중앙값): 실측 {sm(real)}, 시뮬레이터 {sm(simw)}.", "",
          "## 2. 위조가 혼자 만드는 통계(잡음 없는 직선 항적, 중앙값)", "",
          "| 통계 | " + " | ".join(f"{r:g}" for r in rates) + " |", "|---|" + "---:|" * len(rates)]
    for k in rs.STATS:
        L.append(f"| {SLAB[k]} | " + " | ".join(f"{x['p50']:.4g}" for x in res["noiseFree"][k]) + " |")

    def table(title, rows):
        out = ["", title, "", "| 탐지기 | 오경보 % | " + " | ".join(f"{r:g}" for r in rates) + " | 90% 하한 |",
               "|---|---:|" + "---:|" * len(rates) + "---:|"]
        for k in rs.CAL_KINDS:
            d = rows[k]
            out.append(f"| {KLAB[k]} | {_pct(d['fa'])} ({d['faK']}/{d['n']}) | " + " | ".join(_pct(x) for x in d["detect"])
                       + f" | {'–' if d['crossing'] is None else d['crossing']} |")
        return out

    L += ["", "## 3. 오경보와 탐지율(%, 속도 m/s)"]
    L += table("시뮬레이터 창, 시뮬레이터 임계값:", simw["fixed"])
    L += table("실측 창, 시뮬레이터 임계값:", real["fixed"])
    loo = real["leaveOneOut"]
    L += table("실측 창, 다른 항해로 정한 임계값(항해 하나씩 빼기):", loo["pooled"])
    L += ["", "항해마다(다른 항해로 정한 임계값, 오경보 %, 0.3 / 0.5 m/s 탐지 %):", "",
          "| 항해 | 창 | " + " | ".join(KLAB[k] for k in rs.CAL_KINDS) + " | 칼만 임계값 | CUSUM h |",
          "|---|---:|" + "---|" * len(rs.CAL_KINDS) + "---:|---:|"]
    i3, i5 = rates.index(0.3), rates.index(0.5)
    for v, g in loo["groups"].items():
        d = g["detectors"]
        L.append(f"| {v} | {d['cusum']['n']} | " + " | ".join(
            f"{_pct(d[k]['fa'])}, {_pct(d[k]['detect'][i3])} / {_pct(d[k]['detect'][i5])}" for k in rs.CAL_KINDS)
            + f" | {numfmt.fixed(g['thresholds']['plugin'], 1)} | {numfmt.fixed(g['thresholds']['cusum'], 2)} |")
    L += ["", "## 4. 실측 GNSS에 흰 잡음을 더하면(시뮬레이터 임계값)", "",
          f"창 {res['addedNoise'][0]['n']}개를 뽑아 GNSS 위치에 축마다 흰 잡음을 더했다. 칸은 오경보 %, 0.3 / 0.5 m/s 탐지 %다.", "",
          "| 더한 잡음(m) | 칼만 점수 중앙값 | " + " | ".join(KLAB[k] for k in rs.CAL_KINDS) + " |",
          "|---:|---:|" + "---|" * len(rs.CAL_KINDS)]
    for d in res["addedNoise"]:
        L.append(f"| {d['sigma']:g} | {numfmt.fixed(d['clean']['plugin']['p50'], 0)} | " + " | ".join(
            f"{_pct(d['fixed'][k]['fa'])}, {_pct(d['fixed'][k]['detect'][i3])} / {_pct(d['fixed'][k]['detect'][i5])}"
            for k in rs.CAL_KINDS) + " |")
    L.append("")
    return "\n".join(L)


def main(argv=None):
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "results")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default=os.path.join(root, "real-recal"))
    ap.add_argument("--data", default=root, help="ncei-<번호>/track.csv와 bench-kf가 있는 폴더")
    ap.add_argument("--sim-seeds", type=int, default=200)
    a = ap.parse_args(argv)
    res = run(a.data, a.sim_seeds)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "recal.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 recal.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)")


if __name__ == "__main__":
    main()
