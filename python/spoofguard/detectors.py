"""GPS 위조 탐지기: 규칙 기반, CUSUM, 결합(규칙 OR CUSUM).

모두 같은 상보 필터를 쓴다. 추측항법(속력계·자이로 적분) 예측과 GPS의 차이(잔차)를 보고,
GPS 쪽으로 추정치를 조금씩 끌어온다. 경보가 나면 GPS를 버리고 추측항법만 쓴다.

- 규칙: 잔차에서 기준 조류 몫을 뺀 크기가 임계값을 hold_steps 동안 연속으로 넘으면 경보(크고 빠른 위조).
  일정한 조류 c는 잔차를 c × dt / gain만큼 키우므로, 느리게 따라오는 기준 조류로 그만큼을 뺀다.
- CUSUM: 겉보기 조류(= 잔차 × gain)가 느리게 따라오는 기준 조류에서 벗어난 만큼을 누적해,
  누적값이 h를 넘으면 경보(작지만 오래 이어지는 위조). δ는 위조 없는 실행의 잡음 바닥보다 조금 크다.
- 결합: 둘 중 먼저 울린 경보.
- 잔차별 CUSUM 결합: 위치(위의 CUSUM), 속도, 선회율 잔차를 따로 누적해 하나라도 자기 h를 넘으면 경보. 어느 잔차가
  울렸는지 alarm_by에 남긴다. 속도와 선회율은 정상 구간의 평균과 표준편차(residual_baseline.json)로 정규화해 쓴다.
- ML: 최근 60 s 창 특징의 로지스틱 회귀 로짓이 z*를 hold_steps 동안 연속으로 넘으면 경보(ml.py, ml_model.json).

GPS가 끊기면(재밍, 측정이 nan) 그동안은 추측항법에 기준 조류를 더해 가고 통계를 멈춘다. 다시 잡힌 첫 측정은
재획득 검사를 한다: 기준 조류 몫을 빼고도 끊긴 시간 동안 조류 변화로 벌어질 수 있는 거리
(reacq_tol + reacq_drift × 끊긴 시간)보다 추측항법 예측에서 멀면 어느 탐지기든 곧바로 경보한다
(재밍 후 위치를 옮겨 놓는 공격). 넘지 않으면 그 측정으로 위치를 다시 맞춘다.

임계값은 오경보 예산으로 보정해 detector_params.json에 둔다(calibrate.py). 실행 R개를 한꺼번에 계산한다.
설계: docs/detector-design.md
"""
from __future__ import annotations

import contextlib
import json
import os

import numpy as np

from . import ml as _ml
from . import plugins as _plugins    
from .residuals import SpeedResidual, TurnRateResidual

TYPES = {
    "rule": "규칙 기반",
    "cusum": "CUSUM",
    "fused": "결합 (규칙 OR CUSUM)",
    "ml": "ML (로지스틱 회귀)",
    "multi_cusum": "잔차별 CUSUM 결합 (위치 OR 속도 OR 선회율)",
    "position_cusum": "위치 CUSUM",
    "position_turn_cusum": "위치와 선회율 CUSUM",
}
# 구성별로 보정할 임계값. 여기에 없는 잔차는 판정과 점수에서 뺀다.
RESIDUAL_CUSUMS = {
    "position_cusum": ("h",),
    "position_turn_cusum": ("h", "h_turn"),
    "multi_cusum": ("h", "h_turn", "h_speed"),
}
_CODES = {name: k for k, name in enumerate(TYPES)}
PLUGIN = len(_CODES)   # 플러그인 탐지기(plugins.py)의 종류 번호


def known_kind(kind) -> bool:
    """내장 탐지기이거나 등록된 플러그인인지."""
    return str(kind) in TYPES or _plugins.is_plugin(kind)


def plugins_is(kind) -> bool:
    """등록된 플러그인 이름인지(비교와 보고서가 임계값을 다르게 다룬다)."""
    return _plugins.is_plugin(kind)


def all_types() -> dict:
    """내장 탐지기와 등록된 플러그인의 이름 → 보고서 이름."""
    return {**TYPES, **_plugins.types()}

# 보정하지 않는 구조 값
BASE = {
    "gain": 0.02,       # 정상일 때 GPS 쪽으로 추정치를 끌어오는 비율(1스텝당)
    "hold_steps": 5,    # 규칙: 연속 초과 스텝 수
    "warmup": 60,       # CUSUM: 처음 이만큼(스텝)은 기준 조류만 잡는다
    "tau_slow": 300.0,  # CUSUM: 기준 조류가 따라오는 시간상수(s)
    # CUSUM: 무시할 만한 조류 변화(m/s). 위조 없는 실행에서 벗어난 정도 d의 평균(0.13, 실행 90%가 0.17 아래)보다
    # 조금 커서 g가 0으로 돌아온다. 튜닝 시드(200001~)에서 0.05~0.25 가운데 골랐다(docs/detector-design.md §11)
    "delta": 0.15,
    # 속도·선회율 잔차 CUSUM: 무시할 만한 벗어남(정상 구간 표준편차의 배수). 튜닝 시드(200001~)에서 골랐다
    "resid_delta": 0.1,
    "reacq_gap": 10,    # 재획득 검사: 이만큼(스텝) 이상 끊겼다가 돌아온 측정만 검사한다
    "reacq_tol": 30.0,  # 재획득 검사: 기본 허용 거리(m, GPS 잡음·튐)
    # 재획득 검사: 끊긴 1초마다 더 허용하는 거리(m/s). 끊긴 동안 추측항법에 기준 조류를 더할 때, 재밍 180 s 뒤
    # 추측항법 오차의 99% 지점(가상 해역 0.21, 뉴욕항 0.22, 금문교 0.19, 튜닝 시드 200001~)
    "reacq_drift": 0.25,
}
LEGACY_THRESHOLD = 35.0  # v2까지 쓰던 규칙 임계값(오경보 보정 전)

# 경보 뒤 항법. 탐지 통계(보정 대상)와 따로 둔다.
NAV = {
    "current": True,   # False면 예전처럼 경보 뒤와 GPS가 끊긴 동안의 추측항법에 조류를 더하지 않는다(비교용)
    "alpha": 0.1,      # 조류를 넣은 필터: GPS 쪽으로 위치를 끌어오는 비율(1스텝당)
    "beta": 0.1 ** 2 / (2 - 0.1),   # 같은 필터: 조류 추정을 고치는 비율(Benedict-Bordner, alpha^2 / (2 - alpha))
    # 기준점용 누적의 δ(m/s). 이 누적이 0인 스텝마다 기준점을 잡는다. 탐지 δ(BASE)와 따로 둔다. 탐지 δ(0.15)를 쓰면
    # 기준점이 위조 시작 가까이 오지만, g가 쌓이기 전까지 조류 필터가 위조를 일부 배워 기준점 조류가 오염된다.
    # 튜닝 시드(200001~)에서 0.05, 0.10, 0.15 가운데 사고가 가장 적었다(docs/detector-design.md §11.4)
    "anchor_delta": 0.05,
    # 경보 전 항법 위치에서 탐지 필터의 조류 지연을 뺀다. 탐지용 추정치(est)는 조류 c 아래에서 (1 − gain) / gain × c × dt
    # (gain 0.02면 49c) 뒤처지는데, GPS가 끊기면 배가 그 위치에서 추측항법을 시작한다. 기준 조류(c_slow)로 그만큼을 더해
    # 돌려준다. est와 탐지 통계는 그대로라 보정값은 바뀌지 않는다. False면 예전처럼 est를 돌려준다(비교용)
    "lag_comp": True,
}

# 보정 파일이 없을 때 쓰는 값
_FALLBACK = {
    "budget": None,
    "rule": {"threshold": LEGACY_THRESHOLD},
    "cusum": {"h": 32.0},
    "fused": {"threshold": 18.0, "h": 32.0},
    "ml": {"z": 3.0},
    # 구성별 보정값이 없는 이전 파일은 세 구성 모두 multi_cusum의 값을 쓴다.
    "position_cusum": {},
    "position_turn_cusum": {},
    "multi_cusum": {"h": 35.51, "h_speed": 144.2, "h_turn": 54.52},
}
_PARAM_KINDS = tuple(k for k in TYPES if k in _FALLBACK)
PARAMS_FILE = os.path.join(os.path.dirname(__file__), "detector_params.json")
RESIDUAL_BASELINE_FILE = os.path.join(os.path.dirname(__file__), "residual_baseline.json")
RESIDUAL_NAMES = ("position", "speed", "turn")   # 잔차별 CUSUM 결합이 보는 잔차. alarm_by에 이 이름을 남긴다


def load_residual_baseline(path=RESIDUAL_BASELINE_FILE):
    """속도·선회율 잔차의 정상 구간 (평균, 표준편차). 파일이 없거나 읽을 수 없으면 None.

    residual_baseline.py는 sim을 가져다 쓰고 sim은 이 모듈을 가져다 써서, 여기서는 파일만 직접 읽는다.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
        return {k: (float(saved[k]["mean"]), float(saved[k]["std"])) for k in ("speed", "turn")}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def merge_params(saved):
    """저장된 매개변수를 기본값 위에 덮는다. "regions"는 해역(시나리오)별로 다시 보정한 임계값이다.

    "profiles"는 교란 프로필(예: sim.PROFILES의 "channel")별로 따로 보정한 값이다. 안의 모양은 맨 위와 같다
    (rule, cusum, fused, ml, regions 등). params_for(profile=...)가 고른다.
    """
    params = json.loads(json.dumps(_FALLBACK))
    for key in ("budget", "seeds", "profile", "validation", "residualCalibration"):
        if key in saved:
            params[key] = saved[key]
    for kind in _PARAM_KINDS:
        params[kind].update(saved.get(kind, {}) or {})
    regions = saved.get("regions") or {}
    if regions:
        params["regions"] = json.loads(json.dumps(regions))
    profiles = saved.get("profiles") or {}
    if profiles:
        params["profiles"] = json.loads(json.dumps(profiles))
    return params


def load_params(path=PARAMS_FILE):
    try:
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        saved = {}
    return merge_params(saved)


PARAMS = load_params()


@contextlib.contextmanager
def use_params(params):
    """보정값(PARAMS)을 잠시 바꾼다. 민감도 분석이 바뀐 교란에서 다시 보정한 값으로 비교할 때 쓴다(tools/sensitivity.py)."""
    global PARAMS
    old, PARAMS = PARAMS, params
    try:
        yield params
    finally:
        PARAMS = old


def params_for(scenario=None, params=None, profile=None):
    """시나리오에 쓸 매개변수. 그 해역을 따로 보정했으면 탐지기 종류별 값을 해역 값으로 바꾼다.

    profile을 따로 보정했으면("profiles") 먼저 그 프로필의 값(해역 값 포함)으로 바꾼다. 결과의 "profile"에 이름을 둔다.
    """
    p = root = params or PARAMS
    prof, region = _calibration_layers(scenario, profile, p)
    if not prof and not region:
        return p
    if prof:
        base = {k: v for k, v in p.items() if k not in ("profiles", "regions")}
        for key in ("budget", "seeds", "validation"):
            if key in prof:
                base[key] = prof[key]
        for kind in _PARAM_KINDS:
            base[kind] = {**p.get(kind, {}), **(prof.get(kind) or {})}
        if prof.get("regions"):
            base["regions"] = prof["regions"]
        base["profile"] = profile
        p = base
    out = dict(p)
    for kind in _PARAM_KINDS:
        if kind in region:
            out[kind] = {**p.get(kind, {}), **region[kind]}
    if region:
        out["region"] = scenario
    if not any(k in prof or k in region for k in RESIDUAL_CUSUMS):
        return out
    # 임계값을 덮어쓴 구성의 기록은 물려받지 않는다. 원본과 다른 시나리오는 건드리지 않는다.
    out.pop("residualCalibration", None)
    for layer in (region, prof, root):
        meta = layer.get("residualCalibration")
        if not meta:
            continue
        valid = {k for k in RESIDUAL_CUSUMS if _has_residual_record(layer, k, residual_limits(k, out))}
        if valid:
            out["residualCalibration"] = dict(meta)
            for group in ("calibration", "validation"):
                if group in meta:
                    out["residualCalibration"][group] = {k: v for k, v in meta[group].items() if k in valid}
            break
    return out


def _residual_sources(kind, params):
    """프로필과 해역을 합친 뒤 켠 잔차마다 구성 전용값을 먼저 찾고, 없으면 공통값을 쓴다."""
    own = params.get(kind) or {}
    return {key: kind if key in own else "multi_cusum" for key in RESIDUAL_CUSUMS[kind]}


def _calibration_layers(scenario, profile, p):
    prof = (p.get("profiles") or {}).get(profile) or {}
    region = ((prof or p).get("regions") or {}).get(scenario) or {}
    return prof, region


def _has_residual_record(layer, kind, limits):
    meta = layer.get("residualCalibration") or {}
    if not (meta.get("validation") or {}).get(kind):
        return False
    saved = layer.get(kind) or {}
    return all(k in saved and saved[k] == limits.get(k) for k in RESIDUAL_CUSUMS[kind])


def residual_calibration(kind, limits, scenario=None, profile=None, params=None):
    """켠 잔차의 기준이 모두 일치하는 검증 기록만 해역, 프로필, 기본 설정 순으로 찾는다."""
    p = params or PARAMS
    prof, region = _calibration_layers(scenario, profile, p)
    for layer in (region, prof, p):
        if _has_residual_record(layer, kind, limits):
            return layer["residualCalibration"]
    return {}


def calibration_label(scenario=None, profile=None, params=None, kind=None):
    """리플레이 메타에 적을 보정값 이름: core, 해역 이름, 또는 따로 보정한 프로필("channel", "channel/nyc")."""
    p = params or PARAMS
    prof, region = _calibration_layers(scenario, profile, p)
    if kind in RESIDUAL_CUSUMS:
        sources = _residual_sources(kind, params_for(scenario, p, profile))

        def used(layer):
            return layer and any(key in (layer.get(name) or {}) for key, name in sources.items())

        region = used(region)
        prof = prof and (region or used(prof))
    return "/".join(([profile] if prof else []) + ([scenario] if region else [])) or "core"


def thresholds_for(kind, rule_threshold=None, cusum_h=None, params=None):
    """탐지기 종류별 (규칙 임계값, CUSUM h). 직접 준 값이 있으면 그것을 쓴다.

    플러그인은 (플러그인 임계값, nan)이다. 해역 값은 params의 "region"(params_for가 넣는다)으로 고른다.
    """
    if _plugins.is_plugin(kind):
        thr = _plugins.threshold_for(str(kind), (params or {}).get("region"))
        return (thr if rule_threshold is None else rule_threshold), float("nan")
    params = params or PARAMS
    if kind in RESIDUAL_CUSUMS:
        p = residual_limits(kind, params)
    else:
        p = params[kind if kind in ("rule", "cusum", "fused") else "fused"]
    thr = p.get("threshold", params["rule"]["threshold"])
    h = p.get("h", params["cusum"]["h"])
    return (thr if rule_threshold is None else rule_threshold), (h if cusum_h is None else cusum_h)


def residual_thresholds(params=None, kind="multi_cusum"):
    """잔차별 CUSUM 결합의 (속도 h, 선회율 h). 위치 h는 thresholds_for가 돌려준다."""
    p = residual_limits(kind, params)
    return p.get("h_speed", np.inf), p.get("h_turn", np.inf)


def residual_limits(kind, params=None):
    """해당 구성에서 경보에 쓰는 CUSUM 임계값만 돌려준다."""
    p = params or PARAMS
    return {key: (p.get(name) or {}).get(key, _FALLBACK["multi_cusum"][key])
            for key, name in _residual_sources(kind, p).items()}


def residual_label(kind, limits):
    names = {"h": "위치", "h_turn": "선회율", "h_speed": "속도"}
    return "h (" + ", ".join(f"{names[k]} {limits[k]:g}" for k in RESIDUAL_CUSUMS[kind]) + ")"


class Detector:
    """실행 R개의 탐지기. kind, detector_on, rule_threshold, cusum_h는 실행마다 값 하나(또는 스칼라).

    rule_threshold·cusum_h가 nan이면 그 실행의 종류에 맞는 보정값을 쓴다.
    kind가 등록된 플러그인(plugins.py)이면 rule_threshold는 그 플러그인의 임계값이다(nan이면 보정값, 해역은 scenario로 고름).
    features=True면 모든 실행의 ML 특징을 매 스텝 계산해 x에 둔다(아니면 ML 실행의 행만 계산한다).
    """

    def __init__(self, n_runs, kind="fused", detector_on=True, rule_threshold=None, cusum_h=None,
                 params=None, dt=1.0, features=False, scenario=None):
        r = n_runs
        kinds = np.broadcast_to(np.asarray(kind), (r,))
        for k in set(map(str, kinds)):
            if not known_kind(k):
                raise ValueError(f"알 수 없는 탐지기: {k} (내장: {', '.join(TYPES)}; 플러그인: "
                                 f"{', '.join(_plugins.types()) or '없음'})")
        self.kind = np.array([_CODES.get(str(k), PLUGIN) for k in kinds])
        self.on = np.broadcast_to(np.asarray(detector_on, dtype=bool), (r,))
        p = params or PARAMS
        builtin = [str(k) if str(k) in TYPES else "fused" for k in kinds]
        defaults = {k: thresholds_for(k, params=p) for k in set(builtin)}
        thr_default = np.array([defaults[k][0] for k in builtin], dtype=float)
        h_default = np.array([defaults[k][1] for k in builtin], dtype=float)
        thr = np.broadcast_to(np.asarray(np.nan if rule_threshold is None else rule_threshold, dtype=float), (r,))
        h = np.broadcast_to(np.asarray(np.nan if cusum_h is None else cusum_h, dtype=float), (r,))
        is_plugin = self.kind == PLUGIN
        # 플러그인 실행: 주어진 임계값은 플러그인 임계값이고, 규칙과 CUSUM 값은 결합 탐지기 기본값으로 둔다(쓰지 않음)
        self.rule_threshold = np.where(np.isnan(thr) | is_plugin, thr_default, thr)
        self.cusum_h = np.where(np.isnan(h), h_default, h)
        self.plugin_threshold = np.full(r, np.nan)
        self.plugin_reacq = np.ones(r, dtype=bool)   # 내장 재획득 검사를 쓰는지(플러그인 클래스의 reacq_check)
        self.runners = []
        for name in dict.fromkeys(str(k) for k, c in zip(kinds, self.kind) if c == PLUGIN):
            rows = np.nonzero(np.array([str(k) == name for k in kinds]))[0]
            self.plugin_threshold[rows] = np.where(np.isnan(thr[rows]), _plugins.threshold_for(name, scenario),
                                                   thr[rows])
            self.plugin_reacq[rows] = bool(_plugins.get(name).reacq_check)
            self.runners.append(_plugins.Runner(name, rows, dt, scenario))
        self.scenario = scenario
        self.plugin_stat_max = np.full(r, -np.inf)   # max_t (최근 hold_steps개 플러그인 점수의 최솟값)
        self.plugin_score = np.zeros(r)
        self.dt = dt
        self.est = None
        self.step = 0
        self.over = np.zeros(r, dtype=int)
        self.recent = np.full((r, BASE["hold_steps"]), np.inf)   # 최근 잔차(규칙 통계용)
        self.c_slow = np.zeros((r, 2))
        self.g = np.zeros(r)
        self.g_ml = np.zeros(r)   # ML 특징용 누적(학습 때의 δ, ml.CUSUM_DELTA)
        self.g_nav = np.zeros(r)  # 경보 뒤 항법의 기준점용 누적(NAV["anchor_delta"])
        self.alarm_t = np.full(r, np.nan)
        self.exceed_t = np.full(r, np.nan)
        self.stopped = np.zeros(r, dtype=bool)   # 평가가 끝난(항로 끝에 닿은) 실행은 경보하지 않는다
        # 보정용 통계: 경보가 안 나려면 임계값이 이보다 커야 한다
        self.rule_stat_max = np.zeros(r)     # max_t (최근 hold_steps개 잔차의 최솟값)
        self.cusum_stat_max = np.zeros(r)    # max_t g_t
        self.split_t = None                  # set_split을 부르면 통계 최댓값을 그 시각 앞과 뒤로 나눠 모은다
        self.residual = np.zeros(r)
        self.rule_score = np.zeros(r)
        self.cusum_score = np.zeros(r)
        self.score = np.zeros(r)
        # ML
        self.model = None
        if (self.kind == _CODES["ml"]).any():
            self.model = _ml.load_model()
            if self.model is None:
                raise ValueError("ML 모델(ml_model.json)이 없습니다: python -m spoofguard ml dataset → ml train → calibrate")
        self.feat_rows = np.arange(r) if features else np.nonzero(self.kind == _CODES["ml"])[0]
        self.feat = _ml.Features(self.feat_rows.size) if self.feat_rows.size else None
        self.x = np.zeros((r, len(_ml.NAMES)))
        self.ml_z = float(p["ml"]["z"])
        self.recent_z = np.full((r, _ml.HOLD), -np.inf)
        self.ml_stat_max = np.full(r, -np.inf)   # max_t (최근 hold개 로짓의 최솟값)
        self.ml_score = np.zeros(r)
        # GPS 끊김(재밍)
        self.gap = np.zeros(r, dtype=int)        # 연속으로 끊긴 스텝 수
        self.since_gap = np.full(r, 10 ** 6)     # 마지막으로 다시 잡힌 뒤 지난 스텝 수(ML 창이 새 자료로 찰 때까지)
        self.gps_ok = np.ones(r, dtype=bool)
        self.reacq_alarm = np.zeros(r, dtype=bool)   # 경보가 재획득 검사로 났는지
        self.reacq_jump = np.full(r, np.nan)         # 마지막 재획득 때 예측과 측정의 차이(m)
        # 속도 잔차(m/s). 정규화는 _residual_cusum에서 한다.
        self.speed_res = SpeedResidual(r, dt)                                                                                
        self.speed_resid = np.full(r, np.nan)                                                                                  
        self.speed_ok = np.zeros(r, dtype=bool)      # 속도 잔차를 쓸 수 있는지(GPS가 끊긴 구간, 창이 덜 찬 구간, 워밍업은 거짓)   
        
        # 선회율 잔차(도/s)
        self.turn_res = TurnRateResidual(r, dt)
        self.turn_resid = np.full(r, np.nan)
        self.turn_ok = np.zeros(r, dtype=bool)       # 선회율 잔차를 쓸 수 있는지(속도 잔차와 같은 조건, 창이 더 길어 더 늦게 켜진다)
        
        # 정상 구간의 평균·표준편차를 구하려고 실행마다 쓸 수 있는 스텝의 합, 제곱합, 개수를 센다(residual_baseline.py가 쓴다)
        self.speed_sum = np.zeros(r)
        self.speed_sumsq = np.zeros(r)
        self.speed_n = np.zeros(r, dtype=int)
        self.turn_sum = np.zeros(r)
        self.turn_sumsq = np.zeros(r)
        self.turn_n = np.zeros(r, dtype=int)

        # 속도·선회율 잔차 CUSUM. 잔차가 커지는 쪽(_up)과 작아지는 쪽(_dn)을 따로 누적하고 큰 쪽을 쓴다.
        # 통계는 보정용으로 모두 모은다. 끈 잔차는 기준을 무한대로 두어 경보하지 않고 점수가 0이 되게 한다.
        self.resid_base = load_residual_baseline()
        active = {k: residual_thresholds(p, k) for k in defaults if k in RESIDUAL_CUSUMS}
        self.is_residual = np.array([k in active for k in builtin], dtype=bool)
        self.h_speed = self.h_turn = np.inf
        if any("h_speed" in RESIDUAL_CUSUMS[k] or "h_turn" in RESIDUAL_CUSUMS[k] for k in active):
            if self.resid_base is None:
                raise ValueError("잔차 기준값(residual_baseline.json)이 없습니다: python -m spoofguard.residual_baseline")
            self.h_speed, self.h_turn = np.array([active.get(k, (np.inf, np.inf)) for k in builtin]).T
        self.speed_up, self.speed_dn = np.zeros(r), np.zeros(r)
        self.turn_up, self.turn_dn = np.zeros(r), np.zeros(r)
        self.speed_cusum_max = np.zeros(r)       # max_t 속도 잔차 누적값
        self.turn_cusum_max = np.zeros(r)        # max_t 선회율 잔차 누적값
        self.speed_cusum_score = np.zeros(r)
        self.turn_cusum_score = np.zeros(r)
        # 잔차별 CUSUM의 첫 경보 원인. 재획득 검사면 "reacq", 다른 탐지기나 경보가 없을 때는 빈 문자열
        self.alarm_by = np.full(r, "", dtype="<U8")
               
        # 경보 뒤 항법: 조류를 넣은 필터(nav_pos, nav_cur)와, 변화가 시작되기 전 상태에서 굴린 추측항법(anchor)
        self.nav_pos = None
        self.nav_cur = np.zeros((r, 2))
        self.anchor = None
        self.anchor_cur = np.zeros((r, 2))
        self.anchor_t = np.zeros(r)               # anchor를 마지막으로 맞춘 시각(경보 뒤에는 추측항법을 시작한 상태의 시각)

    @property
    def alarmed(self):
        return self.on & ~np.isnan(self.alarm_t)

    def set_split(self, t_split):
        """통계 최댓값을 실행마다의 시각 t_split 앞(t < t_split)과 뒤(t ≥ t_split)로 나눠 모은다.

        stat_pre[k]와 stat_post[k]는 k = "rule", "cusum", "ml", "plugin"의 max_t 통계다. t_split이 nan인 실행은 모으지 않는다.
        탐지기를 끄고 GPS 끊김이 없는 실행에서, 임계값 h의 첫 경보가 t_split 이후라는 것은 stat_pre ≤ h < stat_post와 같다.
        보정 시드 재표집(tools/resample.py cal)이 임계값을 바꿔 가며 탐지 여부를 다시 셀 때 쓴다.
        """
        r = self.kind.size
        self.split_t = np.broadcast_to(np.asarray(t_split, dtype=float), (r,)).copy()
        init = {"rule": 0.0, "cusum": 0.0, "ml": -np.inf, "plugin": -np.inf}
        self.stat_pre = {k: np.full(r, v) for k, v in init.items()}
        self.stat_post = {k: np.full(r, v) for k, v in init.items()}

    def _split_max(self, key, t, live, value, rows=slice(None)):
        if self.split_t is None:
            return
        split = self.split_t[rows]
        pre, post = self.stat_pre[key], self.stat_post[key]
        pre[rows] = np.where(live & (t < split), np.maximum(pre[rows], value), pre[rows])
        post[rows] = np.where(live & (t >= split), np.maximum(post[rows], value), post[rows])

    def update(self, t, gps, vel_meas):
        """한 스텝 진행. 갱신된 추측항법 추정 위치(est)를 돌려준다."""
        ok = np.isfinite(gps).all(axis=1)
        self.gps_ok = ok
        if self.est is None:
            self.est = np.where(ok[:, None], gps, 0.0)
            self.nav_pos = self.est.copy()
            self.anchor = self.est.copy()
            zero = np.zeros_like(self.est)
            self._plugin_step(t, gps, ok, vel_meas, self.est, zero, zero, np.zeros(ok.shape, dtype=int))
            self.step += 1
            return self.est
        gps_in = gps
        gap_prev = self.gap.copy()
        if self.step == BASE["warmup"]:
            # 워밍업 끝. 추정치는 조류 지연 없이 출발해, 정상 상태(조류 방향으로 (1 − gain) / gain × c × dt 뒤처짐)에
            # 닿는 데 1 / gain(50 s)의 몇 배가 걸린다. 그동안 겉보기 조류가 계속 올라 탐지 통계에 시작 과도가 남는다.
            # 조류를 함께 추정해 빨리 수렴하는 항법 필터의 값으로 기준 조류와 뒤처짐을 정상 상태로 맞춘다.
            okw = ok[:, None]
            self.c_slow = np.where(okw, self.nav_cur, self.c_slow)
            self.est = np.where(okw, self.nav_pos - (1.0 - BASE["gain"]) / BASE["gain"] * self.nav_cur * self.dt, self.est)
        # GPS가 끊긴 스텝은 추측항법에 기준 조류를 더한다(끊기기 전 겉보기 조류로 계속 간다)
        gap_cur = np.where(ok[:, None] | (not NAV["current"]), 0.0, self.c_slow)
        pred = self.est + (vel_meas + gap_cur) * self.dt
        gps = np.where(ok[:, None], gps, pred)   # 끊긴 실행은 예측을 측정 삼아 잔차 0으로 둔다
        # 기준 조류가 만드는 잔차(직전 스텝 값). 추정치가 조류 방향으로 뒤처진 정상 상태에서 잔차는 c × dt / gain이다
        cur_res = self.c_slow * self.dt / BASE["gain"]
        c_prev = self.c_slow

        # 재획득 검사: 오래 끊겼다가 돌아온 첫 측정이 추측항법 예측에서 너무 멀면 경보, 아니면 위치를 다시 맞춘다.
        # 다시 맞출 때는 정상 상태의 뒤처짐을 남겨, 다음 스텝부터 규칙 잔차가 기준 조류 몫만큼 튀지 않게 한다
        reacq = ok & (self.gap >= BASE["reacq_gap"])
        reacq_trig = np.zeros(ok.shape, dtype=bool)
        resync = np.zeros(ok.shape, dtype=bool)
        if reacq.any():
            jump = np.hypot(*(gps - pred - cur_res).T)
            tol = BASE["reacq_tol"] + BASE["reacq_drift"] * self.gap * self.dt
            reacq_trig = reacq & (jump > tol) & self.plugin_reacq
            self.reacq_jump = np.where(reacq, jump, self.reacq_jump)
            resync = reacq & ~(reacq_trig & self.on)
            pred = np.where(resync[:, None], gps - cur_res, pred)
            self.over[reacq] = 0
            self.recent[reacq] = np.inf
            self.g[reacq] = 0.0
            self.g_ml[reacq] = 0.0
            self.g_nav[reacq] = 0.0
            for acc in (self.speed_up, self.speed_dn, self.turn_up, self.turn_dn):
                acc[reacq] = 0.0
            self.recent_z[reacq] = -np.inf
        self.gap = np.where(ok, 0, self.gap + 1)
        self.since_gap = np.where(ok, np.where(reacq | (self.gap > 0), 0, self.since_gap + 1), 0)

        rvec = gps - pred
        # 규칙이 보는 잔차: 기준 조류 몫을 뺀다(끊긴 실행은 0)
        rule_vec = np.where(ok[:, None], rvec - cur_res, 0.0)
        self.residual = np.hypot(rule_vec[:, 0], rule_vec[:, 1])
        # 속도 잔차: GPS 속도에서 기준 조류를 뺀 속력과 vel_meas 속력의 차이.                                           
        # 워밍업(처음 BASE["warmup"] 스텝)에는 기준 조류가 아직 수렴하지 않아 잔차가 크게 나오므로 쓸 수 없음으로 둔다  
        speed_resid, speed_ok = self.speed_res.update(gps_in, vel_meas, self.c_slow, ok)                                 
        self.speed_ok = speed_ok & (self.step >= BASE["warmup"])                                                        
        self.speed_resid = np.where(self.speed_ok, speed_resid, np.nan)   
        
        # 선회율 잔차: 같은 조건(워밍업 제외)으로 쓴다
        turn_resid, turn_ok = self.turn_res.update(gps_in, vel_meas, self.c_slow, ok)
        self.turn_ok = turn_ok & (self.step >= BASE["warmup"])
        self.turn_resid = np.where(self.turn_ok, turn_resid, np.nan)
       
       # 정상 구간 통계: 평가가 끝난 실행(항로 끝)은 뺀다. 쓸 수 없는 스텝은 이미 빠져 있다
        keep = ~self.stopped
        s_use = self.speed_ok & keep
        s_val = np.where(s_use, self.speed_resid, 0.0)     # 쓸 수 없는 칸은 nan이라 0으로 바꿔 더한다
        self.speed_sum += s_val
        self.speed_sumsq += s_val * s_val
        self.speed_n += s_use
        t_use = self.turn_ok & keep
        t_val = np.where(t_use, self.turn_resid, 0.0)
        self.turn_sum += t_val
        self.turn_sumsq += t_val * t_val
        self.turn_n += t_use                                               

        # 규칙
        self.over = np.where(~ok, self.over, np.where(self.residual > self.rule_threshold, self.over + 1, 0))
        rule_trig = self.over >= BASE["hold_steps"]
        self.recent = np.roll(self.recent, 1, axis=1)
        self.recent[:, 0] = self.residual
        live = ~self.stopped   # 항로 끝에 닿은 실행(배가 멈춰 겉보기 조류가 바뀐다)은 보정 통계에서 뺀다
        rule_now = np.where(np.isinf(self.recent).any(axis=1), 0.0, self.recent.min(axis=1))
        self.rule_stat_max = np.where(live, np.maximum(self.rule_stat_max, rule_now), self.rule_stat_max)
        self._split_max("rule", t, live, rule_now)

        # CUSUM: 겉보기 조류의 변화 누적
        c_fast = BASE["gain"] * rvec / self.dt
        okc = ok[:, None]
        if self.step < BASE["warmup"]:
            c_slow = c_fast if self.step == 1 else self.c_slow + (c_fast - self.c_slow) / 10.0
            self.c_slow = np.where(okc, c_slow, self.c_slow)
        else:
            # 끊긴 동안에는 기준 조류와 누적을 멈춘다
            self.c_slow = np.where(okc, self.c_slow + (c_fast - self.c_slow) * self.dt / BASE["tau_slow"], self.c_slow)
            d = np.hypot(*(c_fast - self.c_slow).T)
            self.g = np.where(ok, np.maximum(0.0, self.g + d - BASE["delta"]), self.g)
            self.g_ml = np.where(ok, np.maximum(0.0, self.g_ml + d - _ml.CUSUM_DELTA), self.g_ml)
            self.g_nav = np.where(ok, np.maximum(0.0, self.g_nav + d - NAV["anchor_delta"]), self.g_nav)
            self.cusum_stat_max = np.where(live, np.maximum(self.cusum_stat_max, self.g), self.cusum_stat_max)
            self._split_max("cusum", t, live, self.g)
        cusum_trig = self.g > self.cusum_h
        speed_g, turn_g = self._residual_cusum(live)
        speed_trig, turn_trig = speed_g > self.h_speed, turn_g > self.h_turn

        plugin_trig = self._plugin_step(t, gps_in, ok, vel_meas, pred, np.where(ok[:, None], rvec, 0.0), c_prev,
                                        gap_prev, live)

        ml_trig = np.zeros_like(cusum_trig)
        rows = self.feat_rows
        if self.feat is not None:
            self.x[rows] = self.feat.update(rvec[rows], (c_fast - self.c_slow)[rows], self.g_ml[rows], vel_meas[rows], self.dt)
        if self.model is not None:
            z = np.full(self.residual.shape, -np.inf)
            if self.step >= _ml.WARMUP:
                z[rows] = _ml.logit(self.model, self.x[rows])
            self.recent_z = np.roll(self.recent_z, 1, axis=1)
            self.recent_z[:, 0] = z
            zmin = self.recent_z.min(axis=1)
            # 끊긴 동안의 빈 특징이 창에 남아 있으면(다시 잡힌 뒤 WINDOW 스텝 안) ML은 경보하지 않는다
            ml_trig = (zmin > self.ml_z) & ok & (self.since_gap >= _ml.WINDOW)
            self.ml_stat_max = np.where(live, np.maximum(self.ml_stat_max, zmin), self.ml_stat_max)
            self._split_max("ml", t, live, zmin)
            self.ml_score = _ml.sigmoid(z) / _ml.sigmoid(self.ml_z)

        is_rule, is_cusum, is_ml = self.kind == 0, self.kind == 1, self.kind == 3
        is_plugin = self.kind == PLUGIN
        trig = np.select([is_rule, is_cusum, is_ml, self.is_residual, is_plugin],
                         [rule_trig, cusum_trig, ml_trig, cusum_trig | speed_trig | turn_trig, plugin_trig],
                         rule_trig | cusum_trig)
        self.reacq_alarm |= np.isnan(self.alarm_t) & reacq_trig & self.on
        trig = (trig | reacq_trig) & ~self.stopped
        first = np.isnan(self.alarm_t) & trig & self.on     # 이번 스텝에 처음 경보가 나는 실행
        self.exceed_t = np.where(np.isnan(self.exceed_t) & trig, t, self.exceed_t)
        self.alarm_t = np.where(np.isnan(self.alarm_t) & trig & self.on, t, self.alarm_t)

        self.rule_score = self.residual / self.rule_threshold
        self.cusum_score = self.g / self.cusum_h
        self.speed_cusum_score = speed_g / self.h_speed
        self.turn_cusum_score = turn_g / self.h_turn
        by_residual = np.stack([self.cusum_score, self.speed_cusum_score, self.turn_cusum_score])
        if (first & self.is_residual).any():
            # 한 스텝에 둘 이상 넘으면 자기 기준을 가장 크게 넘은 잔차를 적는다
            name = np.where(reacq_trig, "reacq", np.array(RESIDUAL_NAMES)[by_residual.argmax(axis=0)])
            self.alarm_by = np.where(first & self.is_residual, name, self.alarm_by)
        self.score = np.select([is_rule, is_cusum, is_ml, self.is_residual, is_plugin],
                               [self.rule_score, self.cusum_score, self.ml_score, by_residual.max(axis=0), self.plugin_score],
                               np.maximum(self.rule_score, self.cusum_score))

        trust_gps = ~self.alarmed
        self.est = np.where(trust_gps[:, None], pred + BASE["gain"] * rvec, pred)
        nav = self._nav_update(t, gps, vel_meas, ok & trust_gps, resync)
        self.step += 1
        if not NAV["current"]:
            return self.est
        return np.where(self.alarmed[:, None], nav, self.believed())

    def _residual_cusum(self, live):
        """속도·선회율 잔차를 정규화해 양쪽 방향으로 누적하고 (속도 누적값, 선회율 누적값)을 돌려준다.

        쓸 수 없는 스텝(워밍업, GPS 끊김, 창이 덜 참)은 누적을 멈추고 직전 값을 그대로 둔다.
        """
        out = []
        for key, resid, ok in (("speed", self.speed_resid, self.speed_ok), ("turn", self.turn_resid, self.turn_ok)):
            up, dn = getattr(self, key + "_up"), getattr(self, key + "_dn")
            if self.resid_base is not None:
                mean, std = self.resid_base[key]
                z = np.where(ok, (resid - mean) / std, 0.0)
                up = np.where(ok, np.maximum(0.0, up + z - BASE["resid_delta"]), up)
                dn = np.where(ok, np.maximum(0.0, dn - z - BASE["resid_delta"]), dn)
                setattr(self, key + "_up", up)
                setattr(self, key + "_dn", dn)
            g = np.maximum(up, dn)
            stat = getattr(self, key + "_cusum_max")
            setattr(self, key + "_cusum_max", np.where(live, np.maximum(stat, g), stat))
            out.append(g)
        return out

    def _plugin_step(self, t, gps, ok, vel_meas, pred, innovation, current, gap_prev, live=None):
        """플러그인 실행들의 점수를 계산하고 경보 조건(최근 hold_steps개 점수가 모두 임계값 초과)을 돌려준다."""
        trig = np.zeros(ok.shape, dtype=bool)
        for run in self.runners:
            rows = run.rows
            obs = _plugins.Observation(
                t=float(t), dt=float(self.dt), gps=gps[rows], gps_ok=ok[rows], vel_meas=vel_meas[rows],
                pred=pred[rows], innovation=innovation[rows], current=current[rows],
                current_share=current[rows] * self.dt / BASE["gain"], gap_steps=gap_prev[rows],
                step_index=int(self.step), scenario=self.scenario)
            score, held = run.step(obs)
            thr = self.plugin_threshold[rows]
            if live is not None:
                trig[rows] = np.isfinite(thr) & (held > thr)
                self.plugin_stat_max[rows] = np.where(live[rows], np.maximum(self.plugin_stat_max[rows], held),
                                                      self.plugin_stat_max[rows])
                self._split_max("plugin", t, live[rows], held, rows)
            norm = np.where(np.isfinite(thr) & (thr > 0), score / np.where(thr > 0, thr, 1.0), score)
            self.plugin_score[rows] = np.where(np.isfinite(norm), norm, 0.0)   # 기록과 화면용(-inf는 0으로)
        return trig

    def believed(self):
        """경보 전 항법 위치: 탐지용 추정치에 조류 지연((1 − gain) / gain × c_slow × dt)을 더한 값.

        GPS를 믿는 동안 이 값은 GPS 측정을 평활한 위치가 되고, GPS가 끊기면 같은 지연 보정을 유지한 채
        속력계, 자이로와 기준 조류로 굴러간다. 끊기는 순간 위치가 조류 반대쪽으로 49c 튀지 않는다.
        """
        if not NAV["lag_comp"]:
            return self.est
        return self.est + (1.0 - BASE["gain"]) / BASE["gain"] * self.c_slow * self.dt

    def _nav_update(self, t, gps, vel_meas, use_gps, resync):
        """경보 뒤 항법 위치.

        GPS를 믿는 동안 조류를 넣은 필터(alpha-beta)로 위치와 겉보기 조류(조류 + 바람에 밀림 + 속력계·자이로 오차)를
        추정한다. 기준점용 CUSUM 누적이 0인 스텝(변화의 증거가 없는 마지막 때, CUSUM의 변화 시점 추정)마다 그 위치와 조류를
        anchor로 잡고, 그 뒤로는 속력계·자이로 + 그 조류로 굴린다. 경보가 나면 이 값으로 항해한다.
        위조가 시작된 뒤 경보까지 GPS에 끌려간 위치와 조류 추정을 쓰지 않으려는 것이다.
        이 누적(g_nav)은 탐지용 g와 따로 쌓고, δ(NAV["anchor_delta"])가 잡음 바닥보다 작아 처음 60 s가 지나면
        거의 0으로 돌아오지 않는다. 그래서 기준점은 대개 워밍업 끝 근처에 머문다(docs/detector-design.md §10.1, §11.4).
        """
        dt = self.dt
        npred = self.nav_pos + (vel_meas + self.nav_cur) * dt
        npred = np.where(resync[:, None], gps, npred)
        r = gps - npred
        upd = use_gps[:, None]
        self.nav_pos = np.where(upd, npred + NAV["alpha"] * r, npred)
        self.nav_cur = np.where(upd, self.nav_cur + NAV["beta"] * r / dt, self.nav_cur)
        fresh = use_gps & (self.g_nav <= 0.0)
        self.anchor_cur = np.where(fresh[:, None], self.nav_cur, self.anchor_cur)
        self.anchor = np.where(fresh[:, None], self.nav_pos, self.anchor + (vel_meas + self.anchor_cur) * dt)
        self.anchor_t = np.where(fresh, t, self.anchor_t)
        return self.anchor
