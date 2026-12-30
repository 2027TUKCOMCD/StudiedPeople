"""탐지 한계 곡선: 같은 오경보 예산에서 탐지기들을 비교한다.

위조 속도(서서히 틀기)와 잡음 시드를 바꿔 가며 실행을 한꺼번에 돌리고, 탐지기(변형)마다
탐지율·오경보율·탐지 지연·회피를 켠 상태의 근접 위험과 충돌률을 낸다.
기본은 평가용 무작위 교란(위조 시작·방향도 시드마다 다름)이고, 시드는 보정 시드와 겹치지 않는다.
"""
from __future__ import annotations

import math

import numpy as np

from . import detectors
from .calibrate import wilson
from .sim import DANGER_M, SCENARIOS, make_noise, run_batch, run_steps

RATES = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0)  # m/s
VARIANTS = (
    {"id": "legacy", "label": f"규칙 {detectors.LEGACY_THRESHOLD:.0f} m (보정 전)", "detector": "rule",
     "threshold": detectors.LEGACY_THRESHOLD},
    {"id": "rule", "label": "규칙 (보정)", "detector": "rule"},
    {"id": "cusum", "label": "CUSUM (보정)", "detector": "cusum"},
    {"id": "fused", "label": "결합 (보정)", "detector": "fused"},
    {"id": "ml", "label": "ML (보정)", "detector": "ml"},
)
# 비교, 공격 평가, 한계 곡선의 기본 5종과 별도로 선택하는 잔차별 CUSUM 구성
RESIDUAL_VARIANTS = (
    {"id": "position_cusum", "label": "위치만", "detector": "position_cusum"},
    {"id": "position_turn_cusum", "label": "위치 + 선회율", "detector": "position_turn_cusum"},
    {"id": "multi_cusum", "label": "위치 + 선회율 + 속도", "detector": "multi_cusum"},
)
BASE_VARIANT = "fused"
TARGET_DETECT = 0.9   # "탐지된다"고 볼 탐지율
CURVE_SEED0 = 1001    # 보정(1~)·검증(50001~) 시드와 겹치지 않게


def _round(v, nd=3):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), nd)


def variant_runs(scenario, seeds, rates, variants, avoidance=True, profile="random", seed0=CURVE_SEED0):
    """변형(탐지기)마다 같은 시드로 실행을 돌려 실행 단위 결과를 돌려준다.

    off: 서서히 틀기, 탐지기 OFF [속도, 시드] · on: 서서히 틀기 [속도, 변형, 시드] · clean: 위조 없음 [변형, 시드].
    rule_threshold·cusum_h도 변형마다 실제로 쓴 값을 담는다. 같은 (시드, 속도)는 모든 변형에서 같은 교란을 쓰므로
    짝 비교(McNemar)에 쓸 수 있다.
    """
    s, nr, nv = int(seeds), len(rates), len(variants)
    for v in variants:
        if not detectors.known_kind(v["detector"]):
            raise ValueError(f"알 수 없는 탐지기: {v['detector']}")
    noise = make_noise(range(seed0, seed0 + s), run_steps(scenario), profile)
    seed_ids = np.arange(s)
    v_det = np.array([v["detector"] for v in variants])
    v_thr = np.array([v.get("threshold", np.nan) for v in variants], dtype=float)

    # 위조 실행: 속도×시드마다 OFF 1개, 속도×변형×시드마다 ON 1개
    off_rate, off_seed = np.repeat(rates, s), np.tile(seed_ids, nr)
    on_rate = np.repeat(rates, nv * s)
    on_var = np.tile(np.repeat(np.arange(nv), s), nr)
    on_seed = np.tile(seed_ids, nr * nv)
    n_off = off_rate.size
    res = run_batch(
        scenario, "drift",
        rates=np.concatenate([off_rate, on_rate]),
        seed_idx=np.concatenate([off_seed, on_seed]),
        detector_on=np.concatenate([np.zeros(n_off, bool), np.ones(on_rate.size, bool)]),
        threshold=np.concatenate([np.full(n_off, np.nan), v_thr[on_var]]),
        detector=np.concatenate([np.full(n_off, "fused"), v_det[on_var]]),
        noise=noise, avoidance=avoidance,
    )
    off = {k: v[:n_off].reshape(nr, s) for k, v in res.items()}
    on = {k: v[n_off:].reshape(nr, nv, s) for k, v in res.items()}

    # 위조 없는 실행: 변형마다 오경보율
    clean_var = np.repeat(np.arange(nv), s)
    clean = run_batch(scenario, "none", 0.0, np.tile(seed_ids, nv), True, noise,
                      threshold=v_thr[clean_var], detector=v_det[clean_var], avoidance=avoidance)
    clean = {k: v.reshape(nv, s) for k, v in clean.items()}
    return {"off": off, "on": on, "clean": clean, "noise": noise,
            "rule_threshold": clean["rule_threshold"][:, 0], "cusum_h": clean["cusum_h"][:, 0]}


def limit_curve(scenario="headon", seeds=40, rates=RATES, avoidance=True, profile="random", variants=VARIANTS):
    sc = SCENARIOS[scenario]
    seeds = int(seeds)
    rates = [float(v) for v in rates]
    variants = [dict(v) for v in variants]
    s, nr, nv = seeds, len(rates), len(variants)
    vr = variant_runs(scenario, s, rates, variants, avoidance, profile)
    off, on, clean = vr["off"], vr["on"], vr["clean"]
    fa_hits = ~np.isnan(clean["alarm_t"])
    false_alarm = fa_hits.mean(axis=1)
    for j, v in enumerate(variants):
        if detectors.plugins_is(v["detector"]):   # 플러그인: 임계값만(단위는 플러그인 점수)
            v["threshold"] = float(vr["rule_threshold"][j])
            v.pop("h", None)
            continue
        v["threshold"] = round(float(vr["rule_threshold"][j]), 2)
        v["h"] = round(float(vr["cusum_h"][j]), 2)
        if v["detector"] == "ml":
            v["z"] = round(float(detectors.params_for(scenario, profile=profile)["ml"]["z"]), 3)

    detected = on["alarm_t"] >= on["spoof_start"]         # 위조 시작 뒤의 경보만 탐지로 센다
    detect = detected.mean(axis=2)                        # [속도, 변형]
    delay = np.where(detected, on["alarm_t"] - on["spoof_start"], np.nan)
    delay_median = np.full((nr, nv), np.nan)
    for i in range(nr):
        for j in range(nv):
            d = delay[i, j][~np.isnan(delay[i, j])]
            if d.size:
                delay_median[i, j] = float(np.median(d))

    coll_off = (~np.isnan(off["collision_t"])).mean(axis=1)
    coll_on = (~np.isnan(on["collision_t"])).mean(axis=2)
    ground_off = (~np.isnan(off["ground_t"])).mean(axis=1)
    ground_on = (~np.isnan(on["ground_t"])).mean(axis=2)
    # 위험: 타선 근접(200 m 이내, 충돌 포함) 또는 좌초
    near_off = ((off["min_range"] < DANGER_M) | ~np.isnan(off["ground_t"])).mean(axis=1)
    near_on = ((on["min_range"] < DANGER_M) | ~np.isnan(on["ground_t"])).mean(axis=2)

    # 변형마다: 이 속도 이상이면 항상 TARGET_DETECT 이상 탐지되는 가장 느린 위조 속도
    min_rate = []
    for j in range(nv):
        found = None
        for i in range(nr - 1, -1, -1):
            if detect[i, j] >= TARGET_DETECT:
                found = rates[i]
            else:
                break
        min_rate.append(found)

    col = lambda a, j: [_round(v) for v in a[:, j]]
    return {
        "meta": {
            "scenario": scenario,
            "scenarioLabel": sc["label"],
            "spoofType": "drift",
            "profile": profile,
            "spoofStart": None if profile in ("random", "channel") else sc["spoof_start"],
            "seeds": s,
            "seed0": CURVE_SEED0,
            "rates": rates,
            "variants": variants,
            "baseVariant": BASE_VARIANT if any(v["id"] == BASE_VARIANT for v in variants) else variants[-1]["id"],
            "budget": detectors.PARAMS.get("budget"),
            "targetDetect": TARGET_DETECT,
            "holdSteps": detectors.BASE["hold_steps"],
            "danger": DANGER_M,
            "avoidance": bool(avoidance),
            "runs": int(off["alarm_t"].size + on["alarm_t"].size + clean["alarm_t"].size),
        },
        "falseAlarm": [_round(v) for v in false_alarm],
        "falseAlarmCi": [[_round(x) for x in wilson(int(fa_hits[j].sum()), s)] for j in range(nv)],
        "detect": [col(detect, j) for j in range(nv)],
        "delayMedian": [col(delay_median, j) for j in range(nv)],
        "collisionOn": [col(coll_on, j) for j in range(nv)],
        "nearOn": [col(near_on, j) for j in range(nv)],
        "collisionOff": [_round(v) for v in coll_off],
        "groundingOn": [col(ground_on, j) for j in range(nv)],
        "groundingOff": [_round(v) for v in ground_off],
        "nearOff": [_round(v) for v in near_off],
        "minRate": min_rate,
    }
