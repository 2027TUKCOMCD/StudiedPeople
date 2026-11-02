"""실행 길이를 바꿔 실제 해역의 탐지기 OFF/ON 사고율을 잰다(docs/real-data.md §6).

평가용 무작위 교란에 위조 방향만 시나리오의 조준으로 고정한다. 위조 시작은 시드마다 60~240 s에서 뽑는다.
길이를 바꾸면 잡음 배열도 다시 뽑으므로, 같은 시드라도 길이가 다른 줄은 짝이 아니다.
AIS 샘플은 T+600 s까지만 있어서, 그 뒤로는 타선이 줄어들다 사라진다. 위조 속도 0은 위조 없는 기준선이다.
경보 임계값은 540 s로 보정한 값 그대로라, 실행이 길면 위조 없는 경보도 늘어난다(둘째 표).

    cd python && ../.venv/bin/python tools/long_runs.py --seeds 4000
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import sim  # noqa: E402
from spoofguard.scenarios import SCENARIOS  # noqa: E402

VARIANTS = (("OFF", False, "fused"), ("CUSUM", True, "cusum"), ("결합", True, "fused"), ("규칙", True, "rule"),
            ("ML", True, "ml"))
LABELS = {"nyc": "뉴욕항", "sf": "금문교"}


def _job(args):
    scenario, duration, rate, seed0, seeds = args
    sim.DURATION = duration
    noise = dict(sim.make_noise(range(seed0, seed0 + seeds), duration, "random"))
    noise.pop("spoof_ang")
    spoof = "drift" if rate > 0 else "none"
    bad, alarm = [], []
    for _, on, det in VARIANTS:
        res = sim.run_batch(scenario, spoof, rate, np.arange(seeds), on, noise, avoidance=True, detector=det)
        bad.append(float((np.isfinite(res["collision_t"]) | np.isfinite(res["ground_t"])).mean() * 100.0))
        alarm.append(float(np.isfinite(res["alarm_t"]).mean() * 100.0))
    return args, bad, alarm


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenarios", nargs="+", choices=list(SCENARIOS), default=["nyc", "sf"])
    ap.add_argument("--durations", nargs="+", type=int, default=[540, 630, 800])
    ap.add_argument("--rates", nargs="+", type=float, default=[0.0, 0.5, 1.0, 1.5])
    ap.add_argument("--seeds", type=int, default=2000)
    ap.add_argument("--seed0", type=int, default=200001)
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    jobs = [(s, d, r, a.seed0, a.seeds) for s in a.scenarios for d in a.durations for r in a.rates]
    with mp.get_context("spawn").Pool(a.procs, maxtasksperchild=1) as pool:
        rows = pool.map(_job, jobs, chunksize=1)
    print("| 해역 | 길이 | 위조 속도 | " + " | ".join(v[0] for v in VARIANTS) + " |")
    print("|---|---|---|" + "---|" * len(VARIANTS))
    for (scenario, duration, rate, _, _), bad, _ in rows:
        print(f"| {LABELS.get(scenario, scenario)} | {duration} s | {rate:g} m/s | " + " | ".join(f"{b:.1f}%" for b in bad) + " |")
    print("\n위조 없는 경보율")
    print("| 해역 | 길이 | " + " | ".join(v[0] for v in VARIANTS[1:]) + " |")
    print("|---|---|" + "---|" * (len(VARIANTS) - 1))
    for (scenario, duration, rate, _, _), _, alarm in rows:
        if rate == 0:
            print(f"| {LABELS.get(scenario, scenario)} | {duration} s | " + " | ".join(f"{b:.1f}%" for b in alarm[1:]) + " |")


if __name__ == "__main__":
    main()
