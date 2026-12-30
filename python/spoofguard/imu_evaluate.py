"""#44 평활화 창 비교 실험 (탐지기 연결 없음).

python -m spoofguard.imu_evaluate --seeds 3 --scenario headon --profile fixed
보정 시드 1~N, 평가 시드 1001~1000+N. 같은 원시 기록을 전 창에서 재사용.
"""
from __future__ import annotations

import argparse
import csv
import sys
import time

import numpy as np

from .acceleration import (WINDOW_CANDIDATES, acceleration_series,
                           fit_acceleration_baseline, normalize_acceleration)
from .sim import DT, SCENARIOS, make_noise, run_batch, run_steps

ATTACKS = ("none", "jump", "accel", "sine", "drift")


def _series(result, window):
    f = result["frames"]
    t = np.arange(len(f["gps"]))[:, None] * DT
    s = acceleration_series(f["gps"], f["imu_acc"], f["imu_heading"],
                            f["gps_ok"], window_s=window, dt=DT)
    # 충돌·좌초·도착 이후는 정상 보정 및 평가에 넣지 않는다.
    end = np.fmin(np.fmin(result["collision_t"], result["ground_t"]), result["arrive_t"])
    s["acc_usable"] &= (t < end) | np.isnan(end)
    return s, t


def evaluate(scenario, seeds, profile, rate):
    if not 1 <= seeds <= 1000:
        raise ValueError("시드 수는 1~1000이어야 합니다")
    n = run_steps(scenario)
    def run(ids, attack):
        noise = make_noise(ids, n, profile, imu={"enabled": True})
        return run_batch(scenario, attack, rate, np.arange(seeds), False, noise,
                         record=True, avoidance=False)
    normal = run(range(1, seeds + 1), "none")
    refs = {}
    for w in WINDOW_CANDIDATES:
        refs[w] = fit_acceleration_baseline(_series(normal, w)[0], window_s=w, dt=DT)
    del normal
    for attack in ATTACKS:
        result = run(range(1001, 1001 + seeds), attack)
        for w in WINDOW_CANDIDATES:
            tick = time.perf_counter()
            s, t = _series(result, w)
            z = normalize_acceleration(s, refs[w], window_s=w, dt=DT)
            ms = (time.perf_counter() - tick) * 1000
            raw = np.hypot(s["acc_delta"][..., 0], s["acc_delta"][..., 1])
            use = z["acc_usable"] & ((t >= result["spoof_start"]) if attack != "none" else True)
            if not use.any():
                yield (w, attack, 0, "", "", "", "", "", round(ms, 3))
                continue
            # 반응 시점은 경보 지연이 아니라 위조 후 최대 잔차에 이르는 시간이다.
            lag = []
            if attack != "none":
                for k in range(seeds):
                    ix = np.flatnonzero(use[:, k])
                    if len(ix):
                        peak = ix[np.argmax(z["acc_residual"][ix, k])]
                        lag.append(peak * DT - result["spoof_start"][k])
            yield (w, attack, int(use.sum()), float(raw[use].mean()),
                   float(raw[use].max()), float(z["acc_residual"][use].mean()),
                   float(z["acc_residual"][use].max()),
                   float(np.median(lag)) if lag else "", round(ms, 3))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenario", choices=tuple(SCENARIOS), required=True)
    ap.add_argument("--seeds", type=int, required=True)
    ap.add_argument("--profile", choices=("fixed", "random", "channel"), required=True)
    ap.add_argument("--rate", type=float, default=1.5)
    args = ap.parse_args(argv)
    if not 1 <= args.seeds <= 1000 or not np.isfinite(args.rate) or args.rate < 0:
        ap.error("seeds는 1~1000, rate는 유한한 음이 아닌 수여야 합니다")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("window_s", "attack", "samples", "mean_raw_m_s2", "peak_raw_m_s2",
                     "mean_z_norm", "peak_z_norm", "median_time_to_peak_s", "calculation_ms"))
    for row in evaluate(args.scenario, args.seeds, args.profile, args.rate):
        writer.writerow(row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
