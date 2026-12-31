#!/usr/bin/env python3
"""multi_cusum이 센서 위조에서 어느 잔차로 첫 경보를 울리는지 센다(#85).

multi_cusum은 위치, 속도, 선회율 잔차를 따로 누적하다가 하나라도 기준을 넘으면 경보한다.
그 첫 경보를 어느 잔차가 울렸는지는 run_batch가 alarm_by로 돌려준다(experiments의 runs.csv에는 이 열이 없다).
이 도구는 실험 설정(JSON)을 읽어 같은 조건으로 run_batch를 돌리고, 시나리오와 위조 종류마다 alarm_by를 센다.

첫 경보가 난 실행을 다음 여섯 가지로 나눈다.

- none: 경보가 없었다
- before: 위조가 시작되기 전에 경보가 났다(오경보). 이 실행은 위조를 잡았다고 세지 않는다
- position, speed, turn: 위조 시작 뒤 첫 경보를 그 잔차가 울렸다
- reacq: GPS를 다시 잡을 때의 검사가 울렸다
- other: 위에 없는 이름이다(multi_cusum이 아닌 탐지기를 고르면 alarm_by가 비어 이렇게 센다)

위조 시작은 GPS 위조와 센서 위조 가운데 먼저 시작한 때다(experiments와 같다). 위조가 아예 없으면 모든 경보가 before다.

    cd python
    python tools/cusum_alarm_by.py experiments/spoof_c_sensors.json experiments/spoof_e_gyro_jump.json experiments/spoof_f_gyro_drift.json
    python tools/cusum_alarm_by.py experiments/spoof_e_gyro_jump.json --seeds 50 -o 결과.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import experiments as ex  # noqa: E402
from spoofguard import sim  # noqa: E402
from spoofguard.detectors import RESIDUAL_NAMES  # noqa: E402

# 세는 항목의 순서가 곧 표의 열 순서다
LABELS = ("none", "before") + tuple(RESIDUAL_NAMES) + ("reacq", "other")


def classify(alarm_t, alarm_by, start):
    """실행마다 첫 경보를 LABELS 중 하나로 나눈다.

    alarm_t: 경보 시각(s), 없으면 nan.  alarm_by: 첫 경보를 울린 잔차 이름, 없으면 "".
    start: 위조 시작(s). nan이면 위조가 없는 것이라 경보는 모두 before다.
    """
    alarm_t = np.asarray(alarm_t, dtype=float)
    by = np.asarray(alarm_by).astype(str)
    start = np.where(np.isnan(np.asarray(start, dtype=float)), np.inf, np.asarray(start, dtype=float))
    out = np.full(alarm_t.shape, "none", dtype=object)
    has = ~np.isnan(alarm_t)
    out[has] = by[has]                              # 잔차 이름(position, speed, turn, reacq)
    out[has & (by == "")] = "other"                 # 이름이 없는 경보
    out[has & ~np.isin(by, LABELS)] = "other"       # 모르는 이름
    out[has & (alarm_t < start)] = "before"         # 위조 시작 전의 경보는 이름과 상관없이 오경보다
    return out


def count_labels(labels):
    return {k: int((np.asarray(labels) == k).sum()) for k in LABELS}


def run_config(cfg, detector="multi_cusum", avoidance=True, progress=None, delays=None):
    """검증을 마친 설정(experiments.validate_config의 결과)을 돌려 조건마다 세어 행 목록으로 돌려준다.
    
    delays에 리스트를 주면 위조 시작 뒤 경보가 난 실행의 지연(경보 시각 - 위조 시작, s)을 덧붙여 담는다.
    """
    seeds = cfg["seeds"]
    s = len(seeds)
    sensor = ex._sensor_kw(cfg)
    conds = [(scn, sp, rate) for scn in cfg["scenarios"] for sp in cfg["spoof_types"]
             for rate in (cfg["rates"] if ex.uses_rate(sp) else [None])]
    noise_cache = {}
    rows = []
    for i, (scn, sp, rate) in enumerate(conds):
        n_steps = sim.run_steps(scn)
        if n_steps not in noise_cache:              # 잡음은 시드와 길이에만 달려 있다
            noise_cache[n_steps] = sim.make_noise(seeds, n_steps, cfg["profile"])
        thr = ex._base_threshold(detector, scenario=scn, profile=cfg.get("profile"))
        res = sim.run_batch(scn, sp, np.full(s, 0.0 if rate is None else rate), np.arange(s), np.ones(s, dtype=bool),
                            noise_cache[n_steps], threshold=np.full(s, thr), avoidance=avoidance,
                            detector=detector, **sensor)
        start = np.fmin(res["spoof_start"], res["sensor_spoof_start"])   # 둘 다 없으면 nan
        counts = count_labels(classify(res["alarm_t"], res["alarm_by"], start))
        if delays is not None:
            late = res["alarm_t"] - start                       # nan이면(경보 없음, 위조 없음) 아래 비교가 거짓이다
            delays.extend(late[late >= 0].tolist())
        rows.append({"config": cfg["name"], "scenario": scn, "spoof_type": sp,
                     "rate": "" if rate is None else rate, "n": s, **counts})
        if progress is not None:
            progress(i + 1, len(conds), f"{cfg['name']} {scn}/{sp}")
    return rows


def total_row(rows):
    """한 설정의 모든 조건을 합친 줄."""
    return {"config": rows[0]["config"], "scenario": "합계", "spoof_type": "", "rate": "",
            "n": sum(r["n"] for r in rows), **{k: sum(r[k] for r in rows) for k in LABELS}}


COLUMNS = ("config", "scenario", "spoof_type", "rate", "n") + LABELS


def format_table(rows):
    """마크다운 표 문자열."""
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in COLUMNS) + " |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="multi_cusum의 첫 경보를 어느 잔차가 울렸는지 센다")
    ap.add_argument("configs", nargs="+", help="실험 설정 JSON(python/experiments/)")
    ap.add_argument("--detector", default="multi_cusum", help="탐지기 종류(기본 multi_cusum)")
    ap.add_argument("--avoidance", choices=("on", "off"), default="on", help="회피(기본 켬)")
    ap.add_argument("--seeds", type=int, help="설정의 시드 개수 대신 쓸 개수(시작 번호는 설정 그대로)")
    ap.add_argument("-o", "--out", help="결과를 CSV로도 저장한다")
    a = ap.parse_args(argv)

    def bar(done, total, label):
        print(f"[{done}/{total}] {label} 끝  {time.perf_counter() - t0:.1f}s", file=sys.stderr, flush=True)

    t0 = time.perf_counter()
    rows = []
    for path in a.configs:
        raw = ex.load_config(path)
        if a.seeds is not None:
            raw = {**raw, "seeds": {**raw["seeds"], "count": a.seeds}}
        cfg = ex.validate_config(raw)
        part = run_config(cfg, a.detector, a.avoidance == "on", progress=bar)
        rows += part + [total_row(part)]
    print(format_table(rows))
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        print(f"{a.out}에 썼습니다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())