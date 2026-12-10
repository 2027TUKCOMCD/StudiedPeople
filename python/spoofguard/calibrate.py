"""오경보 예산으로 탐지기 임계값을 고른다.

위조 없는 실행(평가용 무작위 교란)을 시나리오마다 돌려, 실행마다 "경보가 나지 않으려면 임계값이
이보다 커야 하는 값"(규칙: 최근 5스텝 잔차의 최솟값의 최댓값, CUSUM: 누적값의 최댓값,
ML: 최근 5스텝 로짓의 최솟값의 최댓값)을 모은다. ML은 학습한 모델(ml_model.json)이 있을 때만 보정한다.
예산이 5%면 그 값들의 95% 분위수를 임계값으로 잡는다. 결합 탐지기는 예산을 반씩 나눠 쓴다.
보정 시드와 따로 둔 검증 시드에서 오경보율과 Wilson 95% 구간을 함께 적는다.

실제 해역(REGIONS)은 조류가 세고 실행이 길어(항로 끝까지) 가상 시나리오 값으로는 오경보가 예산을 크게 넘는다.
그래서 해역마다 그 시나리오의 평가 길이로 같은 방식의 보정을 따로 해 "regions"에 둔다(detectors.params_for).
해역은 시나리오가 하나뿐이라 실행 2,000개(시드 400001~)로 분위수를 잡는다. 실행 400개로는 분위수 오차가 커서,
금문교에서 보정 시드 1~1,000으로 고른 값이 다른 시드에서는 오경보 6~8%를 냈다.
항로 끝에 닿은 뒤의 스텝은 경보도 통계도 세지 않는다.

    python -m spoofguard calibrate --budget 0.05 --seeds 1000 --regions nyc sf --region-seeds 2000
    python -m spoofguard calibrate --regions-only      # 가상 시나리오 값은 두고 해역별 값만 다시 쓴다
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time

import numpy as np

from . import detectors, ml
from .scenarios import CORE, SCENARIOS
from .sim import DT, make_noise, run_batch, run_steps

CAL_SEED0 = 1         # 보정 시드: 1부터
# 가상 시나리오 보정 시드 수. 곡선·비교 시드(1001~)와 겹치지 않는 최대치다. 400개로 고른 값은 새 시드 5,000개에서
# 오경보 7.7~8.2%를 냈다(조류를 뺀 통계는 꼬리가 길어 분위수가 더 흔들린다, docs/detector-design.md §11)
CAL_SEEDS = 1000
VAL_SEED0 = 50001     # 검증 시드: 보정·곡선·시연 시드와 겹치지 않게
# 해역 보정 시드: 가상 시나리오 보정(1~)·곡선과 비교(1001~)·ML 학습(20001~)·검증(50001~)·
# 경보 뒤 항법 튜닝(200001~202000)·사고율 측정(300001~)과 겹치지 않게
REGION_SEED0 = 400001
REGION_SEEDS = 2000
# 해역별로 다시 보정하는 실제 해역. 외레순은 조류가 없어 가상 시나리오 값으로도 예산 안이고(docs/real-data.md §6),
# 원자료를 다시 배포하지 못하는 로컬 시나리오라 패키지 매개변수가 그 표본에 기대지 않게 뺀다.
REGIONS = ("nyc", "sf")
# 따로 보정해 detector_params.json의 "profiles"에 두는 교란 프로필(sim.PROFILES). 맨 위 값(random)은 건드리지 않는다.
SEPARATE_PROFILES = ("channel",)


def _clean_stats(seed0, seeds, profile, avoidance, scenarios=CORE):
    """시나리오마다 위조 없는 실행을 돌려 실행별 통계 최댓값을 모은다(탐지기는 꺼서 항법에 영향 없음).

    실행 길이는 시나리오의 평가 길이(run_steps)다. ML 모델이 있으면 ML 통계도 모은다(없으면 None).
    """
    use_ml = ml.load_model() is not None
    noises = {}
    rule, cusum, mls = [], [], []
    for sc in scenarios:
        n = run_steps(sc)
        if n not in noises:
            noises[n] = make_noise(range(seed0, seed0 + seeds), n, profile)
        res = run_batch(sc, "none", 0.0, np.arange(seeds), False, noises[n], avoidance=avoidance,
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


def _pick(rule, cusum, ml_stat, budget):
    """통계 최댓값들의 분위수로 임계값을 고른다. 결합 탐지기는 예산을 반씩 나눠 쓴다."""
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
    return params


def _validate(params, v_rule, v_cusum, v_ml, legacy=False):
    validation = {
        "rule": _fa(v_rule, v_cusum, thr=params["rule"]["threshold"]),
        "cusum": _fa(v_rule, v_cusum, h=params["cusum"]["h"]),
        "fused": _fa(v_rule, v_cusum, thr=params["fused"]["threshold"], h=params["fused"]["h"]),
    }
    if legacy:
        validation["legacy"] = _fa(v_rule, v_cusum, thr=detectors.LEGACY_THRESHOLD)
    if v_ml is not None and "ml" in params:
        validation["ml"] = _fa(v_rule, v_cusum, ml_stat=v_ml, z=params["ml"]["z"])
    return validation


def calibrate_region(scenario, budget=0.05, seeds=REGION_SEEDS, profile="random", avoidance=True, validation_seeds=200):
    """실제 해역 하나를 그 시나리오의 평가 길이로 따로 보정한다. 보정 시드는 400001부터, 검증 시드는 50001부터다."""
    if scenario not in SCENARIOS:
        raise ValueError(f"알 수 없는 시나리오: {scenario}")
    rule, cusum, ml_stat = _clean_stats(REGION_SEED0, seeds, profile, avoidance, (scenario,))
    params = _pick(rule, cusum, ml_stat, budget)
    v_rule, v_cusum, v_ml = _clean_stats(VAL_SEED0, validation_seeds, profile, avoidance, (scenario,))
    return {"label": SCENARIOS[scenario]["label"], "duration": run_steps(scenario) * DT, "seeds": seeds,
            "validationSeeds": validation_seeds, **params, "validation": _validate(params, v_rule, v_cusum, v_ml)}


def calibrate(budget=0.05, seeds=CAL_SEEDS, profile="random", avoidance=True, validation_seeds=200, regions=(),
              region_seeds=REGION_SEEDS):
    rule, cusum, ml_stat = _clean_stats(CAL_SEED0, seeds, profile, avoidance)
    params = _pick(rule, cusum, ml_stat, budget)
    v_rule, v_cusum, v_ml = _clean_stats(VAL_SEED0, validation_seeds, profile, avoidance)
    out = {
        "budget": budget,
        "profile": profile,
        "avoidance": bool(avoidance),
        "seeds": seeds,
        "scenarios": list(CORE),
        "base": detectors.BASE,
        **params,
        "validation": _validate(params, v_rule, v_cusum, v_ml, legacy=True),
    }
    if regions:
        out["regions"] = {sc: calibrate_region(sc, budget, region_seeds, profile, avoidance, validation_seeds)
                          for sc in regions}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard calibrate", description="오경보 예산으로 탐지기 임계값을 고른다")
    ap.add_argument("--budget", type=float, default=0.05, help="위조 없는 실행 하나(평가 길이)에서 허용할 오경보 비율")
    ap.add_argument("--seeds", type=int, default=CAL_SEEDS, help="시나리오마다 쓸 보정 시드 수(1부터)")
    ap.add_argument("--profile", choices=["random", "fixed", *SEPARATE_PROFILES], default="random",
                    help=f"교란 프로필. {', '.join(SEPARATE_PROFILES)}는 -o 파일의 profiles 아래에 따로 쓴다")
    ap.add_argument("--regions", nargs="*", choices=[k for k in SCENARIOS if k not in CORE], default=list(REGIONS),
                    help="따로 보정할 실제 해역(기본: nyc sf). 빈 목록이면 가상 시나리오만 보정한다")
    ap.add_argument("--region-seeds", type=int, default=REGION_SEEDS, help="해역마다 쓸 보정 시드 수(400001부터)")
    ap.add_argument("--regions-only", action="store_true",
                    help="-o 파일의 가상 시나리오 값은 그대로 두고 regions만 다시 보정해 쓴다")
    ap.add_argument("-o", "--out", default=detectors.PARAMS_FILE, help="저장할 파일(기본: 패키지의 detector_params.json)")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    try:
        with open(a.out, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        saved = {}
    separate = a.profile in SEPARATE_PROFILES
    if a.regions_only:
        target = saved.setdefault("profiles", {}).setdefault(a.profile, {}) if separate else saved
        target["regions"] = {sc: calibrate_region(sc, a.budget, a.region_seeds, a.profile) for sc in a.regions}
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(saved, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        for reg in target["regions"].values():
            print(f"{reg['label']}({reg['duration']:g} s): 규칙 {reg['rule']['threshold']} m · CUSUM h {reg['cusum']['h']} · "
                  f"결합 {reg['fused']['threshold']} m / h {reg['fused']['h']}"
                  + (f" · ML 로짓 {reg['ml']['z']}" if "ml" in reg else ""), file=sys.stderr)
        print(f"{a.out}의 regions를 바꿨습니다({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
        return 0
    result = calibrate(a.budget, a.seeds, a.profile, regions=a.regions, region_seeds=a.region_seeds)
    if separate:
        saved.setdefault("profiles", {})[a.profile] = result
        out = saved
    else:   # 따로 둔 프로필 값은 그대로 둔다
        out = {**result, **({"profiles": saved["profiles"]} if saved.get("profiles") else {})}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    v = result["validation"]
    ml_text = f" · ML 로짓 {result['ml']['z']}" if "ml" in result else " · ML 모델 없음(건너뜀)"
    print(f"규칙 {result['rule']['threshold']} m · CUSUM h {result['cusum']['h']} · "
          f"결합 {result['fused']['threshold']} m / h {result['fused']['h']}{ml_text} "
          f"({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
    for k in v:
        print(f"  검증 오경보 {k}: {v[k]['rate']:.1%} (95% {v[k]['ci95'][0]:.1%}~{v[k]['ci95'][1]:.1%}, {v[k]['count']}/{v[k]['runs']})",
              file=sys.stderr)
    for name, reg in result.get("regions", {}).items():
        ml_r = f" · ML 로짓 {reg['ml']['z']}" if "ml" in reg else ""
        print(f"{reg['label']}({reg['duration']:g} s): 규칙 {reg['rule']['threshold']} m · CUSUM h {reg['cusum']['h']} · "
              f"결합 {reg['fused']['threshold']} m / h {reg['fused']['h']}{ml_r}", file=sys.stderr)
        for k, x in reg["validation"].items():
            print(f"  검증 오경보 {k}: {x['rate']:.1%} (95% {x['ci95'][0]:.1%}~{x['ci95'][1]:.1%}, {x['count']}/{x['runs']})",
                  file=sys.stderr)
    print(f"{a.out}에 썼습니다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
