"""정상 구간 기준값: 위조 없는 실행에서 속도·선회율 잔차의 평균과 표준편차를 구해 파일에 저장한다.

탐지기가 위조 없는 실행을 돌리며 잔차의 합, 제곱합, 개수를 세고(detectors.Detector), 여기서 평균과 표준편차를 계산한다.
가상 시나리오 5개(CORE)를 합쳐 잔차마다 평균과 표준편차 하나씩을 구한다. 실제 해역(nyc, sf)은 넣지 않는다.
보정 시드는 1~1000만 쓴다. 곡선·비교 시드(1001~)와 겹치면 평가에 쓰는 시드로 기준값을 정한 셈이 되기 때문이다.
잔차는 정규화하지 않은 값(속도 m/s, 선회율 도/s)으로 센다. 워밍업, GPS가 끊긴 구간, 창이 덜 찬 구간, 항로 끝에 닿은 실행은 센 값에서 빠진다.

    python -m spoofguard.residual_baseline                       # python/spoofguard/residual_baseline.json에 쓴다
    python -m spoofguard.residual_baseline --seeds 200 -o 다른경로.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

from .calibrate import CAL_SEED0, CAL_SEEDS
from .residuals import SpeedResidual
from .scenarios import CORE
from .sim import DT, make_noise, run_batch, run_steps

BASELINE_FILE = os.path.join(os.path.dirname(__file__), "residual_baseline.json")
SCHEMA = "spoofguard.residual-baseline/1"
RESIDUALS = ("speed", "turn")                       # 속도 잔차, 선회율 잔차
UNITS = {"speed": "m/s", "turn": "deg/s"}


def collect(seeds=CAL_SEEDS, profile="random", avoidance=True, progress=None):
    """CORE 시나리오마다 위조 없는 실행을 돌려 잔차별 합, 제곱합, 개수를 시나리오 전체에 걸쳐 더한다.

    progress(done, total, label)를 주면 시나리오 하나가 끝날 때마다 부른다.
    돌려주는 값: {"speed": {"sum", "sumsq", "n"}, "turn": {...}}.
    """
    if not 1 <= seeds <= CAL_SEEDS:
        raise ValueError(f"보정 시드는 1~{CAL_SEEDS}개만 쓸 수 있다(그 위는 비교·평가에 쓰는 시드다)")
    total = {k: {"sum": 0.0, "sumsq": 0.0, "n": 0} for k in RESIDUALS}
    noises = {}
    for i, sc in enumerate(CORE):
        n = run_steps(sc)
        if n not in noises:      # 평가 길이가 같은 시나리오끼리 같은 교란을 쓴다(calibrate.py와 같다)
            noises[n] = make_noise(range(CAL_SEED0, CAL_SEED0 + seeds), n, profile)
        res = run_batch(sc, "none", 0.0, np.arange(seeds), False, noises[n], avoidance=avoidance, detector="fused")
        for k in RESIDUALS:
            total[k]["sum"] += float(res[k + "_sum"].sum())
            total[k]["sumsq"] += float(res[k + "_sumsq"].sum())
            total[k]["n"] += int(res[k + "_n"].sum())
        if progress is not None:
            progress(i + 1, len(CORE), sc)
    return total


def mean_std(stat):
    """합, 제곱합, 개수에서 평균과 표준편차(모집단)를 구한다. 개수가 0이면 구할 수 없다."""
    if stat["n"] == 0:
        raise ValueError("쓸 수 있는 스텝이 하나도 없다")
    mean = stat["sum"] / stat["n"]
    var = max(stat["sumsq"] / stat["n"] - mean * mean, 0.0)   # 부동소수점 오차로 음수가 되는 것을 막는다
    return mean, var ** 0.5


def make_baseline(total, seeds=CAL_SEEDS, profile="random"):
    """collect의 결과를 저장할 딕셔너리로 만든다."""
    out = {
        "schema": SCHEMA,
        "window_s": SpeedResidual(1, DT).window_s,    # 잔차를 계산한 창 길이(s). 창이 다르면 기준값도 다르다
        "dt": DT,
        "profile": profile,
        "seeds": {"first": CAL_SEED0, "count": seeds},
        "scenarios": list(CORE),
    }
    for k in RESIDUALS:
        mean, std = mean_std(total[k])
        out[k] = {"mean": mean, "std": std, "n": total[k]["n"], "unit": UNITS[k]}
    return out


def save_baseline(baseline, path=BASELINE_FILE):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(baseline, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_baseline(path=BASELINE_FILE):
    """저장한 기준값을 읽는다. 형식이 다르면 ValueError."""
    with open(path, encoding="utf-8") as fh:
        baseline = json.load(fh)
    if baseline.get("schema") != SCHEMA:
        raise ValueError(f"기준값 파일 형식이 다르다: {baseline.get('schema')!r}")
    return baseline


def _bar(done, total, label):
    """시나리오 하나가 끝날 때마다 진행 막대를 한 줄 그린다(Windows 콘솔에서도 깨지지 않게 ASCII만 쓴다)."""
    width = 20
    fill = width * done // total
    print(f"[{'#' * fill}{'.' * (width - fill)}] {done}/{total}  {label} 끝", file=sys.stderr, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard.residual_baseline",
                                 description="위조 없는 실행으로 속도·선회율 잔차의 정상 구간 평균과 표준편차를 구한다")
    ap.add_argument("--seeds", type=int, default=CAL_SEEDS, help=f"시나리오마다 쓸 보정 시드 수(1부터, 최대 {CAL_SEEDS})")
    ap.add_argument("--profile", default="random", help="교란 프로필(기본 random, calibrate.py와 같다)")
    ap.add_argument("-o", "--out", default=BASELINE_FILE, help="저장할 파일(기본: 패키지의 residual_baseline.json)")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    try:
        total = collect(a.seeds, a.profile, progress=_bar)
    except ValueError as e:
        ap.error(str(e))
    baseline = make_baseline(total, a.seeds, a.profile)
    save_baseline(baseline, a.out)
    for k in RESIDUALS:
        b = baseline[k]
        print(f"{k}: 평균 {b['mean']:.5f} {b['unit']}, 표준편차 {b['std']:.5f} {b['unit']} (스텝 {b['n']:,}개)", file=sys.stderr)
    print(f"{a.out}에 썼습니다({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
