"""실행 길이별 실제 해역의 탐지기 OFF/ON 사고율을 잰다(docs/real-data.md §6).

평가용 무작위 교란에 위조 방향만 시나리오의 조준으로 고정한다. 위조 시작은 시드마다 60~240 s에서 뽑는다.
기본 길이는 시나리오의 평가 길이이고, 항로 끝에 닿은 실행은 그때 끝난다. 길이를 지정하면 그 시각에서 자른 값을 함께 본다.
길이를 바꾸면 잡음 배열도 다시 뽑으므로, 같은 시드라도 길이가 다른 줄은 짝이 아니다. 위조 속도 0은 위조 없는 기준선이다.
경보 임계값은 해역별로 다시 보정한 값(detector_params.json의 regions, 없으면 540 s 가상 시나리오 값)이다.
보정 길이와 다른 길이로 돌리면 위조 없는 경보율(둘째 표)이 예산에서 벗어난다.
--core-params는 해역별 값을 쓰지 않고, --plain-nav는 경보 뒤 추측항법에 조류를 더하지 않는다(고치기 전과 비교용).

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
from spoofguard import detectors, sim  # noqa: E402
from spoofguard.scenarios import SCENARIOS  # noqa: E402

VARIANTS = (("OFF", False, "fused"), ("CUSUM", True, "cusum"), ("결합", True, "fused"), ("규칙", True, "rule"),
            ("ML", True, "ml"))
LABELS = {"nyc": "뉴욕항", "sf": "금문교", "oresund": "외레순"}


def _job(args):
    scenario, duration, rate, seed0, seeds, plain_nav, core_params, profile = args
    if plain_nav:
        detectors.NAV["current"] = False
    if core_params:
        detectors.PARAMS.pop("regions", None)
        for prof in (detectors.PARAMS.get("profiles") or {}).values():
            prof.pop("regions", None)
    steps = int(round(duration / sim.DT)) if duration else sim.run_steps(scenario)
    noise = dict(sim.make_noise(range(seed0, seed0 + seeds), steps, profile))
    noise.pop("spoof_ang")
    spoof = "drift" if rate > 0 else "none"
    bad, alarm, arrived = [], [], []
    for _, on, det in VARIANTS:
        res = sim.run_batch(scenario, spoof, rate, np.arange(seeds), on, noise, avoidance=True, detector=det)
        bad.append(float((np.isfinite(res["collision_t"]) | np.isfinite(res["ground_t"])).mean() * 100.0))
        alarm.append(float(np.isfinite(res["alarm_t"]).mean() * 100.0))
        arrived.append(float(np.isfinite(res["arrive_t"]).mean() * 100.0))
    return (scenario, steps * sim.DT, rate), bad, alarm, arrived


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenarios", nargs="+", choices=list(SCENARIOS), default=["nyc", "sf"])
    ap.add_argument("--durations", nargs="+", type=int, default=[0], help="실행 길이(s). 0이면 시나리오의 평가 길이")
    ap.add_argument("--rates", nargs="+", type=float, default=[0.0, 0.5, 1.0, 1.5])
    ap.add_argument("--seeds", type=int, default=2000)
    ap.add_argument("--seed0", type=int, default=300001, help="첫 시드(200001~202000은 경보 뒤 항법을 고를 때 썼다)")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--plain-nav", action="store_true", help="경보 뒤 추측항법에 조류를 더하지 않는다(고치기 전)")
    ap.add_argument("--core-params", action="store_true", help="해역별 임계값 대신 540 s 가상 시나리오 보정값을 쓴다")
    ap.add_argument("--profile", choices=("random", "channel"), default="random",
                    help="교란 프로필. channel은 수로 조류 바뀜을 넣고 그 프로필의 보정값을 쓴다")
    a = ap.parse_args()
    jobs = [(s, d, r, a.seed0, a.seeds, a.plain_nav, a.core_params, a.profile)
            for s in a.scenarios for d in a.durations for r in a.rates]
    with mp.get_context("spawn").Pool(a.procs, maxtasksperchild=1) as pool:
        rows = pool.map(_job, jobs, chunksize=1)
    print("| 해역 | 길이 | 위조 속도 | " + " | ".join(v[0] for v in VARIANTS) + " |")
    print("|---|---|---|" + "---|" * len(VARIANTS))
    for (scenario, duration, rate), bad, _, _ in rows:
        print(f"| {LABELS.get(scenario, scenario)} | {duration:g} s | {rate:g} m/s | " + " | ".join(f"{b:.1f}%" for b in bad) + " |")
    print("\n위조 없는 경보율")
    print("| 해역 | 길이 | " + " | ".join(v[0] for v in VARIANTS[1:]) + " |")
    print("|---|---|" + "---|" * (len(VARIANTS) - 1))
    for (scenario, duration, rate), _, alarm, _ in rows:
        if rate == 0:
            print(f"| {LABELS.get(scenario, scenario)} | {duration:g} s | " + " | ".join(f"{b:.1f}%" for b in alarm[1:]) + " |")
    print("\n항로 끝에 닿은 실행")
    print("| 해역 | 길이 | 위조 속도 | " + " | ".join(v[0] for v in VARIANTS) + " |")
    print("|---|---|---|" + "---|" * len(VARIANTS))
    for (scenario, duration, rate), _, _, arrived in rows:
        print(f"| {LABELS.get(scenario, scenario)} | {duration:g} s | {rate:g} m/s | " + " | ".join(f"{b:.1f}%" for b in arrived) + " |")


if __name__ == "__main__":
    main()
