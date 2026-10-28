"""오경보 예산으로 탐지기 임계값을 고른다.

위조 없는 실행(평가용 무작위 교란)을 시나리오마다 돌려, 실행마다 "경보가 나지 않으려면 임계값이
이보다 커야 하는 값"(규칙: 최근 5스텝 잔차의 최솟값의 최댓값, CUSUM: 누적값의 최댓값,
ML: 최근 5스텝 로짓의 최솟값의 최댓값)을 모은다. ML은 학습한 모델(ml_model.json)이 있을 때만 보정한다.
예산이 5%면 그 값들의 95% 분위수를 임계값으로 잡는다. 결합 탐지기는 예산을 반씩 나눠 쓴다.
보정 시드와 따로 둔 검증 시드에서 오경보율과 Wilson 95% 구간을 함께 적는다.

    python -m spoofguard calibrate --budget 0.05 --seeds 400
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time

import numpy as np

from . import detectors, ml
from .scenarios import CORE
from .sim import DT, DURATION, make_noise, run_batch

CAL_SEED0 = 1         # 보정 시드: 1부터
VAL_SEED0 = 50001     # 검증 시드: 보정·곡선·시연 시드와 겹치지 않게


def _clean_stats(seed0, seeds, profile, avoidance):
    """시나리오마다 위조 없는 실행을 돌려 실행별 통계 최댓값을 모은다(탐지기는 꺼서 항법에 영향 없음).

    ML 모델이 있으면 ML 통계도 모은다(없으면 None).
    """
    n = int(round(DURATION / DT))
    noise = make_noise(range(seed0, seed0 + seeds), n, profile)
    use_ml = ml.load_model() is not None
    rule, cusum, mls = [], [], []
    for sc in CORE:
        res = run_batch(sc, "none", 0.0, np.arange(seeds), False, noise, avoidance=avoidance,
                        detector="ml" if use_ml else "fused")
        rule.append(res["rule_stat_max"])
        cusum.append(res["cusum_stat_max"])
        mls.append(res["ml_stat_max"])
    return np.concatenate(rule), np.concatenate(cusum), (np.concatenate(mls) if use_ml else None)


def _quantile(x, q):
    try:
        return float(np.quantile(x, q, method="higher"))
    except TypeError:  # numpy < 1.22
        return float(np.quantile(x, q, interpolation="higher"))


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def _fa(rule, cusum, thr=None, h=None, ml_stat=None, z=None):
    hit = np.zeros(rule.size, dtype=bool)
    if thr is not None:
        hit |= rule > thr
    if h is not None:
        hit |= cusum > h
    if z is not None:
        hit |= ml_stat > z
    k, n = int(hit.sum()), int(hit.size)
    lo, hi = wilson(k, n)
    return {"rate": round(k / n, 4), "count": k, "runs": n, "ci95": [round(lo, 4), round(hi, 4)]}


def calibrate(budget=0.05, seeds=400, profile="random", avoidance=True, validation_seeds=200):
    rule, cusum, ml_stat = _clean_stats(CAL_SEED0, seeds, profile, avoidance)
    q, q_half = 1.0 - budget, 1.0 - budget / 2.0
    # 임계값 = 분위수 + 아주 작은 여유(같은 값이면 경보가 나지 않게)
    params = {
        "rule": {"threshold": round(_quantile(rule, q) + 0.01, 2)},
        "cusum": {"h": round(_quantile(cusum, q) + 0.01, 2)},
        "fused": {"threshold": round(_quantile(rule, q_half) + 0.01, 2), "h": round(_quantile(cusum, q_half) + 0.01, 2)},
    }
    if ml_stat is not None:
        model = ml.load_model()
        params["ml"] = {"z": round(_quantile(ml_stat, q) + 1e-4, 4), "model": model["type"],
                        "trainedAt": model.get("trainedAt")}
    v_rule, v_cusum, v_ml = _clean_stats(VAL_SEED0, validation_seeds, profile, avoidance)
    validation = {
        "rule": _fa(v_rule, v_cusum, thr=params["rule"]["threshold"]),
        "cusum": _fa(v_rule, v_cusum, h=params["cusum"]["h"]),
        "fused": _fa(v_rule, v_cusum, thr=params["fused"]["threshold"], h=params["fused"]["h"]),
        "legacy": _fa(v_rule, v_cusum, thr=detectors.LEGACY_THRESHOLD),
    }
    if v_ml is not None:
        validation["ml"] = _fa(v_rule, v_cusum, ml_stat=v_ml, z=params["ml"]["z"])
    return {
        "budget": budget,
        "profile": profile,
        "avoidance": bool(avoidance),
        "seeds": seeds,
        "scenarios": list(CORE),
        "base": detectors.BASE,
        **params,
        "validation": validation,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard calibrate", description="오경보 예산으로 탐지기 임계값을 고른다")
    ap.add_argument("--budget", type=float, default=0.05, help="위조 없는 실행(540 s)에서 허용할 오경보 비율")
    ap.add_argument("--seeds", type=int, default=400, help="시나리오마다 쓸 보정 시드 수")
    ap.add_argument("--profile", choices=["random", "fixed"], default="random")
    ap.add_argument("-o", "--out", default=detectors.PARAMS_FILE, help="저장할 파일(기본: 패키지의 detector_params.json)")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    result = calibrate(a.budget, a.seeds, a.profile)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    v = result["validation"]
    ml_text = f" · ML 로짓 {result['ml']['z']}" if "ml" in result else " · ML 모델 없음(건너뜀)"
    print(f"규칙 {result['rule']['threshold']} m · CUSUM h {result['cusum']['h']} · "
          f"결합 {result['fused']['threshold']} m / h {result['fused']['h']}{ml_text} "
          f"({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
    for k in v:
        print(f"  검증 오경보 {k}: {v[k]['rate']:.1%} (95% {v[k]['ci95'][0]:.1%}~{v[k]['ci95'][1]:.1%}, {v[k]['count']}/{v[k]['runs']})",
              file=sys.stderr)
    print(f"{a.out}에 썼습니다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
