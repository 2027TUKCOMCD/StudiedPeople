"""기준 탐지기(칼만 필터 혁신 검정)의 설계값을 튜닝 시드로 고른다(docs/detector-design.md §13.2).

설계값은 조류 무작위 걸음 q_cur와 NIS 창 window다. 후보마다 세 묶음(가상 시나리오 5개, 뉴욕항, 금문교)에서 위조 없는
실행으로 5% 임계값을 잡고, 그 임계값으로 0.3, 0.5, 0.8 m/s 위조의 탐지율을 잰다. 세 묶음의 평균이 가장 높은 후보를 고른다.
어느 묶음이든 임계값이 상한(window × gate)의 95%를 넘으면 뺀다. 위조 없는 실행 다수가 잠긴(측정을 계속 버리는) 설계다.

튜닝 시드(200001~)만 쓴다. 보정 시드(1~1,000, 400001~)와 비교 시드(1001~)는 쓰지 않는다.

    cd python
    ../.venv/bin/python tools/tune_baseline.py --profile random --seeds 150
    ../.venv/bin/python tools/tune_baseline.py --profile channel --seeds 150
    ../.venv/bin/python tools/tune_baseline.py --profile random --avoidance -o ../results/tune-kf/random-avoid.json

--avoidance는 회피를 켜고 고른다. 보정과 비교(bench)는 회피를 켜고 돌리므로, 고르는 조건을 거기에 맞춘 것이다(§13.7).
"""
import argparse
import itertools
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from spoofguard import baselines, plugins, sim  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402

TUNE_SEED0 = 200001
SETS = {"core": tuple(CORE), "nyc": ("nyc",), "sf": ("sf",)}
BLIND = (0.3, 0.5, 0.8)
CAP_SHARE = 0.95


def evaluate(name, scenarios, noise, n, budget, avoidance=False):
    """위조 없는 실행의 (1 − 예산) 분위수를 임계값으로 잡고, BLIND 속도마다 탐지율을 잰다."""
    clean = np.concatenate([np.asarray(sim.run_batch(sc, "none", 0.0, np.arange(n), False, noise[sc], avoidance=avoidance,
                                                     detector=name)["plugin_stat_max"]) for sc in scenarios])
    finite = clean[np.isfinite(clean)]
    if finite.size == 0:
        return float("inf"), [0.0] * len(BLIND)
    thr = float(np.nextafter(np.quantile(finite, 1.0 - budget, method="higher"), np.inf))
    plugins.set_params(name, {"threshold": thr})
    det = []
    for rate in BLIND:
        hit = []
        for sc in scenarios:
            res = sim.run_batch(sc, "drift", rate, np.arange(n), True, noise[sc], avoidance=avoidance, detector=name)
            hit.append(res["alarm_t"] >= res["spoof_start"])
        det.append(float(np.concatenate(hit).mean()))
    return thr, det


def tune(profile, n, q_grid, w_grid, budget=0.05, quiet=False, avoidance=False):
    noise = {sc: sim.make_noise(range(TUNE_SEED0, TUNE_SEED0 + n), sim.run_steps(sc), profile)
             for scs in SETS.values() for sc in scs}
    rows = []
    for q, w in itertools.product(q_grid, w_grid):
        cls = type(f"Tune_{q:g}_{w}", (baselines.KalmanNis,), {"name": f"tune_{q:g}_{w}", "q_cur": q, "window": w})
        plugins.register(cls)
        try:
            per = {k: evaluate(cls.name, scs, noise, n, budget, avoidance) for k, scs in SETS.items()}
        finally:
            plugins.unregister(cls.name)
        cap = w * baselines.GATE_CHI2_2
        locked = [k for k, (thr, _) in per.items() if thr >= CAP_SHARE * cap]
        score = float(np.mean([np.mean(det) for _, det in per.values()]))
        rows.append({"q_cur": q, "window": w, "score": score, "locked": locked,
                     "sets": {k: {"threshold": thr, "detect": det} for k, (thr, det) in per.items()}})
        if not quiet:
            cells = " | ".join(f"{k} {thr:7.1f} " + " ".join(f"{d:4.0%}" for d in det) for k, (thr, det) in per.items())
            mark = f" 잠김({', '.join(locked)})" if locked else ""
            print(f"q_cur {q:g} 창 {w:3d}: 평균 {score:5.1%}{mark} | {cells}", flush=True)
    ok = [r for r in rows if not r["locked"]]
    best = max(ok, key=lambda r: r["score"]) if ok else None
    return rows, best


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", choices=("random", "channel"), default="random")
    ap.add_argument("--seeds", type=int, default=150, help="묶음의 시나리오마다 튜닝 시드 수(200001부터)")
    ap.add_argument("--q", type=float, nargs="+", default=[1e-8, 1e-7, 1e-6, 3e-6, 1e-5, 3e-5, 1e-4])
    ap.add_argument("--windows", type=int, nargs="+", default=[30, 60, 120])
    ap.add_argument("--budget", type=float, default=0.05)
    ap.add_argument("--avoidance", action="store_true", help="회피를 켜고 고른다(보정, 비교와 같은 조건)")
    ap.add_argument("-o", "--out", help="후보마다의 값을 쓸 JSON")
    a = ap.parse_args(argv)
    t0 = time.time()
    rows, best = tune(a.profile, a.seeds, a.q, a.windows, a.budget, avoidance=a.avoidance)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump({"schema": "spoofguard.tune-kf/1", "profile": a.profile, "avoidance": a.avoidance, "seeds": a.seeds,
                       "seed0": TUNE_SEED0, "budget": a.budget, "blind": list(BLIND), "rows": rows, "best": best},
                      fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    if best is None:
        print("모든 후보가 잠겼습니다")
        return 1
    print(f"고른 값: q_cur {best['q_cur']:g}, 창 {best['window']} s, 평균 탐지율 {best['score']:.1%} "
          f"({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
