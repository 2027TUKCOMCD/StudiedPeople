#!/usr/bin/env python3
"""multi_cusum의 오경보 예산 5%를 잔차별로 나누는 방식을 비교한다(#85).

multi_cusum은 위치, 속도, 선회율 잔차의 CUSUM을 따로 누적하고 하나라도 자기 기준(h)을 넘으면 경보한다.
위조 없는 실행에서 오경보를 5% 안으로 두려면 세 기준을 어떻게 정해야 하는지가 문제다.

기준값을 정하는 방법. 위조 없는 실행(보정 시드 1부터 1000까지, 가상 시나리오 5개, random 교란, 회피 켬, 탐지기 끔)을 한 번 돌려
실행마다 잔차별 CUSUM의 최댓값을 모은다. 최댓값은 기준값과 상관없이 정해지므로, 기준값은 이 값들에서 계산만 하면 된다.
어떤 잔차의 최댓값이 h를 넘은 실행은 그 잔차로 오경보가 난 실행이다.

비교하는 방식:

- current: detector_params.json에 지금 들어 있는 값(#89에서 보정한 값) 그대로
- equal: 예산 5%를 셋이 똑같이 나눈다(잔차마다 5/3 %)
- weighted: 위치 4%, 속도 0.5%, 선회율 0.5%
- joint: 세 잔차의 오경보율을 같게 두고, 셋 중 하나라도 울린 실행의 비율이 5%가 되는 가장 큰 값으로 맞춘다
- joint_no_turn: joint와 같지만 선회율 잔차를 빼고(선회율 h는 무한대) 위치와 속도만으로 5%를 맞춘다. 선회율을 남길지 판단하려고 둔다

GPS 위조만 보면 속도와 선회율 기준이 얼마나 필요한지 알 수 없어서, 센서 위조(spoof_c_sensors, spoof_e_gyro_jump,
spoof_f_gyro_drift)도 방식마다 돌려 위조 시작 뒤 탐지율과 시작 전 경보 비율, 경보까지 걸린 시간을 센다.

평가는 보정에 쓰지 않은 시드(1001부터)에서 한다. 위조 없음의 오경보율과, GPS를 서서히 미는 위조(0.3, 0.5, 0.8 m/s)의
탐지율을 5개 시나리오를 합쳐 센다. 탐지는 위조 시작 뒤의 첫 경보이고, 시작 전의 경보는 오경보다.

    cd python
    python tools/cusum_budget_compare.py
    python tools/cusum_budget_compare.py --eval-seeds 50 --cal-seeds 200 -o 결과.csv
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors, sim  # noqa: E402
from spoofguard.calibrate import CAL_SEED0, CAL_SEEDS  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402

import cusum_alarm_by as ab  # noqa: E402

BUDGET = 0.05
EVAL_SEED0 = CAL_SEEDS + 1                       # 평가 시드는 보정 시드(1~1000) 위에서 시작한다
RESIDUALS = ("position", "speed", "turn")
H_KEY = {"position": "h", "speed": "h_speed", "turn": "h_turn"}                       # detectors.PARAMS의 키
STAT_KEY = {"position": "cusum_stat_max", "speed": "speed_cusum_max", "turn": "turn_cusum_max"}   # run_batch 결과의 키
SPLITS = {                                       # 잔차별 예산(합이 BUDGET)
    "equal": {r: BUDGET / 3 for r in RESIDUALS},
    "weighted": {"position": 0.04, "speed": 0.005, "turn": 0.005},
}
METHODS = ("current", "equal", "weighted", "joint", "joint_no_turn")
RATES = (0.3, 0.5, 0.8)                          # 평가할 GPS 위조 속도(m/s)
SENSOR_CONFIGS = ("spoof_c_sensors.json", "spoof_e_gyro_jump.json", "spoof_f_gyro_drift.json")   # python/experiments/


def collect_normal(seeds=CAL_SEEDS, progress=None):
    """위조 없는 실행을 돌려 잔차별 CUSUM의 실행별 최댓값을 모은다. 시나리오 5개를 이어 붙인다."""
    if not 1 <= seeds <= CAL_SEEDS:
        raise ValueError(f"보정 시드는 1~{CAL_SEEDS}개만 쓸 수 있다")
    out = {r: [] for r in RESIDUALS}
    for i, sc in enumerate(CORE):
        n = sim.run_steps(sc)
        noise = sim.make_noise(range(CAL_SEED0, CAL_SEED0 + seeds), n, "random")
        res = sim.run_batch(sc, "none", 0.0, np.arange(seeds), False, noise,
                            avoidance=True, detector="multi_cusum")
        for r in RESIDUALS:
            out[r].append(np.asarray(res[STAT_KEY[r]], dtype=float))
        if progress is not None:
            progress(i + 1, len(CORE), f"보정 {sc}")
    return {r: np.concatenate(v) for r, v in out.items()}


def threshold_at_rate(values, rate):
    """값이 h를 넘는 실행이 rate(비율)를 넘지 않는 가장 작은 h."""
    x = np.sort(np.asarray(values, dtype=float))[::-1]          # 큰 것부터
    allowed = int(math.floor(rate * len(x) + 1e-9))             # 넘어도 되는 실행 수
    return float(x[allowed]) if allowed < len(x) else float("-inf")


def union_rate(maxima, h):
    """셋 중 하나라도 자기 h를 넘은 실행의 비율. h는 {"position": .., "speed": .., "turn": ..}."""
    over = np.zeros(len(maxima[RESIDUALS[0]]), dtype=bool)
    for r in RESIDUALS:
        over |= maxima[r] > h[r]
    return float(over.mean())


def thresholds_split(maxima, shares):
    """잔차마다 자기 예산(shares[r])에 맞춘 h."""
    return {r: threshold_at_rate(maxima[r], shares[r]) for r in RESIDUALS}


def thresholds_joint(maxima, budget=BUDGET, residuals=RESIDUALS):
    """residuals에 든 잔차들이 같은 수만큼 넘도록 하면서 하나라도 넘은 실행이 budget 이하인 가장 작은 h(= 가장 민감한 쪽).

    residuals에 없는 잔차의 h는 무한대로 둔다(그 잔차로는 경보하지 않는다).
    """
    n = len(maxima[RESIDUALS[0]])
    sorted_desc = {r: np.sort(maxima[r])[::-1] for r in residuals}
    best = None
    for k in range(n):                                          # 잔차마다 k개씩 넘게 둔다(k가 클수록 h가 낮다)
        h = {r: (float(sorted_desc[r][k]) if r in sorted_desc else math.inf) for r in RESIDUALS}
        if union_rate(maxima, h) > budget + 1e-12:              # 예산을 넘으면 그만(k가 커질수록 하나라도 넘은 실행이 늘어난다)
            break
        best = h
    if best is None:
        raise ValueError("예산 안에 드는 기준값이 없다")
    return best


def make_methods(maxima, current=None):
    """방식 이름 → {"position": h, "speed": h, "turn": h}."""
    cur = current if current is not None else detectors.PARAMS["multi_cusum"]
    out = {"current": {r: float(cur[H_KEY[r]]) for r in RESIDUALS}}
    for name, shares in SPLITS.items():
        out[name] = thresholds_split(maxima, shares)
    out["joint"] = thresholds_joint(maxima)
    out["joint_no_turn"] = thresholds_joint(maxima, residuals=("position", "speed"))
    return out


@contextlib.contextmanager
def use_thresholds(h):
    """run_batch가 읽는 detectors.PARAMS의 multi_cusum 기준값을 잠시 바꾼다. 나올 때 원래대로 돌려 둔다."""
    saved = detectors.PARAMS["multi_cusum"]
    detectors.PARAMS["multi_cusum"] = {H_KEY[r]: float(h[r]) for r in RESIDUALS}
    try:
        yield
    finally:
        detectors.PARAMS["multi_cusum"] = saved


def evaluate(h, seeds=200, progress=None, tag=""):
    """h로 위조 없음과 GPS 서서히 밀기(0.3, 0.5, 0.8 m/s)를 5개 시나리오에서 돌려 조건마다 센다.

    돌려주는 값: {조건 이름: {"n", "detected", "before", "none"}}. 조건 이름은 "none", "drift 0.3" 같은 문자열.
    """
    conds = [("none", 0.0)] + [("drift", r) for r in RATES]
    total = {}
    done = 0
    with use_thresholds(h):
        for sc in CORE:
            n = sim.run_steps(sc)
            noise = sim.make_noise(range(EVAL_SEED0, EVAL_SEED0 + seeds), n, "random")
            for sp, rate in conds:
                res = sim.run_batch(sc, sp, np.full(seeds, rate), np.arange(seeds), np.ones(seeds, dtype=bool),
                                    noise, avoidance=True, detector="multi_cusum")
                start = np.fmin(res["spoof_start"], res["sensor_spoof_start"])
                counts = ab.count_labels(ab.classify(res["alarm_t"], res["alarm_by"], start))
                key = sp if sp == "none" else f"{sp} {rate}"
                c = total.setdefault(key, {"n": 0, "detected": 0, "before": 0, "none": 0})
                c["n"] += seeds
                c["none"] += counts["none"]
                c["before"] += counts["before"]
                c["detected"] += seeds - counts["none"] - counts["before"]
                done += 1
                if progress is not None:
                    progress(done, len(CORE) * len(conds), f"{tag} {sc} {key}")
    return total


def evaluate_sensor(h, config_paths, seeds=None, progress=None, tag=""):
    """h로 센서 위조 설정(C, E, F)을 돌려 설정마다 센다. 탐지는 위조 시작 뒤의 첫 경보, 시작 전 경보는 오경보다.

    seeds를 주면 설정의 시드 개수 대신 쓴다(시작 번호는 설정 그대로).
    돌려주는 값: {설정 이름: {"n", "detected", "before", "none", "delay_median", "delay_p90"}}.
    지연은 위조 시작 뒤 경보가 난 실행의 (경보 시각 - 위조 시작)(s)의 중앙값과 90번째 백분위수다. 경보가 없으면 nan.
    """
    out = {}
    with use_thresholds(h):
        for path in config_paths:
            raw = ab.ex.load_config(path)
            if seeds is not None:
                raw = {**raw, "seeds": {**raw["seeds"], "count": seeds}}
            cfg = ab.ex.validate_config(raw)
            delays = []
            rows = ab.run_config(cfg, "multi_cusum", True, delays=delays)
            t = ab.total_row(rows)
            out[cfg["name"]] = {"n": t["n"], "before": t["before"], "none": t["none"],
                                "detected": t["n"] - t["before"] - t["none"],
                                "delay_median": float(np.median(delays)) if delays else math.nan,
                                "delay_p90": float(np.percentile(delays, 90)) if delays else math.nan}
            if progress is not None:
                progress(len(out), len(config_paths), f"{tag} {cfg['name']}")
    return out


SENSOR_COLUMNS = ("method", "config", "n", "detected_%", "before_%", "none_%", "delay_median_s", "delay_p90_s")


def sensor_rows(sensor_results):
    rows = []
    for name, res in sensor_results.items():
        for cfg, c in res.items():
            rows.append({"method": name, "config": cfg, "n": c["n"],
                         "detected_%": round(100 * c["detected"] / c["n"], 1),
                         "before_%": round(100 * c["before"] / c["n"], 1),
                         "none_%": round(100 * c["none"] / c["n"], 1),
                         "delay_median_s": round(c["delay_median"], 1), "delay_p90_s": round(c["delay_p90"], 1)})
    return rows


def format_sensor_table(rows):
    lines = ["| " + " | ".join(SENSOR_COLUMNS) + " |", "|" + "---|" * len(SENSOR_COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in SENSOR_COLUMNS) + " |")
    return "\n".join(lines)


COLUMNS = ("method", "h_position", "h_speed", "h_turn", "cal_union_%", "false_alarm_%",
           "detect_0.3_%", "detect_0.5_%", "detect_0.8_%")


def result_rows(methods, maxima, results):
    rows = []
    for name, h in methods.items():
        res = results[name]
        rows.append({
            "method": name, "h_position": round(h["position"], 2), "h_speed": round(h["speed"], 2),
            "h_turn": round(h["turn"], 2), "cal_union_%": round(100 * union_rate(maxima, h), 2),
            "false_alarm_%": round(100 * res["none"]["before"] / res["none"]["n"], 2),
            **{f"detect_{r}_%": round(100 * res[f"drift {r}"]["detected"] / res[f"drift {r}"]["n"], 1) for r in RATES},
        })
    return rows


def format_table(rows):
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in COLUMNS) + " |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="multi_cusum의 잔차별 오경보 예산 나누는 방식을 비교한다")
    ap.add_argument("--cal-seeds", type=int, default=CAL_SEEDS, help=f"보정에 쓸 시드 수(1부터, 최대 {CAL_SEEDS})")
    ap.add_argument("--eval-seeds", type=int, default=200, help=f"평가에 쓸 시드 수({EVAL_SEED0}부터)")
    ap.add_argument("-o", "--out", help="결과 표를 CSV로도 저장한다")
    ap.add_argument("--sensor-seeds", type=int, default=200,
                    help="센서 위조(C, E, F) 평가에 쓸 시드 수(설정의 시작 번호부터). 0이면 센서 위조 평가를 건너뛴다")
    ap.add_argument("--sensor-out", help="센서 위조 결과 표를 CSV로 저장한다")
    a = ap.parse_args(argv)

    t0 = time.perf_counter()

    def bar(done, total, label):
        print(f"[{done}/{total}] {label}  {time.perf_counter() - t0:.1f}s", file=sys.stderr, flush=True)

    maxima = collect_normal(a.cal_seeds, bar)
    methods = make_methods(maxima)
    results = {name: evaluate(h, a.eval_seeds, bar, name) for name, h in methods.items()}
    rows = result_rows(methods, maxima, results)
    print(format_table(rows))
    sensor_table = None
    if a.sensor_seeds > 0:
        paths = [os.path.join(os.path.dirname(HERE), "experiments", f) for f in SENSOR_CONFIGS]
        sensor = {name: evaluate_sensor(h, paths, a.sensor_seeds, bar, name) for name, h in methods.items()}
        sensor_table = sensor_rows(sensor)
        print("\n센서 위조(위조 시작 뒤 탐지율, 시작 전 경보 비율, 경보까지 걸린 시간)")
        print(format_sensor_table(sensor_table))
    print(f"\n보정: 위조 없는 실행 {len(maxima['position'])}개(시드 1~{a.cal_seeds} × 시나리오 {len(CORE)}개). "
          f"평가: 시나리오마다 시드 {EVAL_SEED0}~{EVAL_SEED0 + a.eval_seeds - 1}.")
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        print(f"{a.out}에 썼습니다", file=sys.stderr)
    if a.sensor_out and sensor_table is not None:
        with open(a.sensor_out, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=SENSOR_COLUMNS)
            w.writeheader()
            w.writerows(sensor_table)
        print(f"{a.sensor_out}에 썼습니다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())