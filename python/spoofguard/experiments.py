"""실험 자동화.

JSON 설정 하나로 시나리오 × 위조 유형 × 위조 속도 × 회피 × 탐지기(임계값) × 시드 조합을 펼쳐
벡터화된 run_batch로 한꺼번에 돌리고, 결과를 출력 디렉터리에 쓴다.

    runs.csv      실행 하나당 한 줄(조건 + 결과)
    summary.csv   조건(시드를 뺀 모든 변수)마다 한 줄: 비율과 Wilson 95% 신뢰구간 등
    summary.json  summary.csv와 같은 내용 + 데이터에서 계산한 주요 발견
    meta.json     설정, 설정 SHA-256, 버전, 시작 시각, 소요 시간
    report.md     한국어 보고서

    python -m spoofguard.experiments experiments/quick.json -o out/quick [--seeds 20] [--quiet]

위조 속도(rates)는 속도를 쓰는 위조 방식(sim.RATE_SPOOFS: 서서히·가속 틀기, 흔들기, 탐지 회피, 재밍 후 위조)마다 펼친다.
점프·재밍·AIS 유령 선박·위조 없음은 속도와 상관없으므로 한 번만 돌린다.
sensor_spoof(자이로와 속력계 위조, sensor_spoof.py)는 격자로 펼치지 않고 실험의 모든 실행에 똑같이 넣는다.
(2026-11-18 전에는 drift에만 펼쳐서, 다른 속도 기반 방식이 속도 0, 즉 위치를 옮기지 않는 공격으로 돌았다.)
탐지기 OFF 실행은 임계값과 상관없으므로 임계값마다 반복하지 않는다(threshold 열이 빈칸).
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import inspect
import io
import json
import math
import os
import platform
import sys
import time

import numpy as np

from . import sensor_spoof as _sensor
from .acceleration import AccelerationBaseline
from . import detectors, sim

IMU_DEFAULT_BASELINE_COUNT = 500  # #44: 40/100/200/500/1000 비교 결과
IMU_MAX_SAMPLES = 250_000     # 가속도 시계열의 시간×실행 수 메모리 상한
CHUNK = 5000                 # run_batch 한 번에 넣는 최대 실행 수(메모리 상한)
Z95 = 1.959963984540054      # 정규분포 97.5% 분위수
TARGET_DETECT = 0.9          # "탐지된다"고 볼 탐지율(sweep.py와 같은 기준)
SCHEMA = "spoofguard.experiment/1"

ALLOWED_KEYS = ("name", "description", "scenarios", "spoof_types", "rates", "seeds",
                "thresholds", "avoidance", "detector", "detector_type", "profile", "sensor_spoof", "imu")
REQUIRED_KEYS = ("scenarios", "spoof_types", "seeds")

# run_batch 결과 키와 없을 때의 기본값. 통합 전 sim.py에는 뒤쪽 키가 없을 수 있다.
RESULT_DEFAULTS = {
    "alarm_t": math.nan,
    "collision_t": math.nan,
    "collision_target": -1.0,
    "min_range": math.nan,
    "min_range_t": math.nan,
    "min_range_target": -1.0,
    "max_xte": math.nan,
    "colreg_violations": math.nan,
    "first_violation_t": math.nan,
    "avoid_active_s": math.nan,
    "spoof_start": math.nan,      # 실행별 위조 시작(무작위 프로필은 시드마다 다름)
}

RUN_COLUMNS = (
    "run_id", "scenario", "spoof_type", "rate", "avoidance", "detector", "threshold", "seed",
    "collided", "collision_t", "collision_target", "min_range", "min_range_t", "min_range_target",
    "near_miss", "alarm_t", "detected", "false_alarm", "detect_delay", "max_xte",
    "colreg_violations", "first_violation_t", "avoid_active_s",
)

SUMMARY_COLUMNS = (
    "scenario", "spoof_type", "rate", "avoidance", "detector", "threshold", "n",
    "collisions", "collision_rate", "collision_ci_low", "collision_ci_high",
    "near_misses", "near_miss_rate", "near_miss_ci_low", "near_miss_ci_high",
    "detections", "detection_rate", "detection_ci_low", "detection_ci_high",
    "false_alarms", "false_alarm_rate", "false_alarm_ci_low", "false_alarm_ci_high",
    "detect_delay_median", "detect_delay_p90",
    "colreg_violations_mean", "min_range_mean", "max_xte_mean", "avoid_active_s_mean",
)

# summary.json의 조건 행: CSV 열 + 한국어 이름
_SUMMARY_JSON_KEYS = ("scenario", "scenario_label", "spoof_type", "spoof_label") + \
    tuple(k for k in SUMMARY_COLUMNS if k not in ("scenario", "spoof_type"))

SPOOF_SHORT = {"drift": "서서히 틀기", "jump": "점프", "accel": "가속 틀기", "sine": "흔들기", "stealth": "탐지 회피 틀기",
               "jam": "재밍", "jam_spoof": "재밍 후 위조", "ais_ghost": "AIS 유령 선박", "none": "없음"}


def _spoof_txt(cfg, spoof_type):
    """보고서에 쓰는 위조 이름. 센서 위조를 켠 실험에서는 spoof_type이 none이어도 위조가 있다."""
    return "센서 위조만" if spoof_type == "none" and cfg.get("sensor_spoof") else SPOOF_SHORT.get(spoof_type, spoof_type)


def _is_spoofed(cfg, spoof_type) -> bool:
    return spoof_type != "none" or bool(cfg.get("sensor_spoof"))


def uses_rate(spoof_type: str) -> bool:
    """이 위조 방식이 위조 속도(rates, m/s)를 쓰는가(sim.RATE_SPOOFS). 아니면 속도 하나(None)로만 돌린다."""
    return spoof_type in getattr(sim, "RATE_SPOOFS", ("drift",))


class ConfigError(ValueError):
    """실험 설정이 잘못됐을 때(한국어 메시지)."""


class ExperimentError(RuntimeError):
    """시뮬레이터가 어떤 조건을 실행하지 못할 때(한국어 메시지)."""


# ---------------------------------------------------------------- 시뮬레이터 탐색

def available_scenarios() -> dict:
    """run_batch가 실제로 읽는 sim.SCENARIOS를 우선 쓴다. 없으면 scenarios.SCENARIOS."""
    scs = getattr(sim, "SCENARIOS", None)
    if not scs:
        try:
            from .scenarios import SCENARIOS as scs  # noqa: N811
        except Exception:  # 다른 작업자가 고치는 중일 수 있다
            scs = {}
    return scs


def available_spoof_types() -> dict:
    return getattr(sim, "SPOOF_TYPES", None) or {"drift": "서서히 틀기", "jump": "점프", "none": "없음"}


def _accepted_kwargs() -> set:
    """run_batch가 받는 선택 인자(threshold, avoidance, detector)."""
    wanted = {"threshold", "avoidance", "detector"}
    try:
        params = inspect.signature(sim.run_batch).parameters
    except (TypeError, ValueError):
        return wanted
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return wanted
    return {k for k in wanted if k in params}


def _detector_types() -> dict:
    try:
        from .detectors import all_types
    except Exception:  # 탐지기 모듈이 없는 예전 시뮬레이터
        return {"rule": "규칙 기반"}
    return all_types()   # 내장 탐지기와 등록된 플러그인(plugins.py)


def _base_threshold(detector_type=None, scenario=None, profile=None) -> float:
    """탐지기 종류의 보정된 규칙 임계값(detector_params.json). 해역이나 교란 프로필을 따로 보정했으면 그 값.
    모르면 예전 기본값."""
    try:
        from .detectors import params_for, thresholds_for
        return round(float(thresholds_for(detector_type or "fused", params=params_for(scenario, profile=profile))[0]), 2)
    except Exception:
        return float(getattr(sim, "DETECTOR", {}).get("threshold", 35.0))


def _scn_threshold(cfg, scn, thr):
    """조건 하나에 실제로 쓰는 규칙 임계값.

    설정에 thresholds가 없으면(보정값 모드) 시나리오마다 그 시나리오의 보정값을 쓴다. 실제 해역(nyc, sf)은
    따로 보정했으므로 가상 시나리오와 값이 다르다. CUSUM 기준은 어느 모드에서나 그 시나리오의 보정값이다.
    """
    if thr is None or not cfg.get("calibrated"):
        return thr
    return _base_threshold(cfg["detector_type"], scn, cfg.get("profile"))


def _thr_txt(cfg, thr):
    """보고서의 임계값 글. 보정값 모드에서는 시나리오마다 값이 달라 '보정값'이라고 쓴다."""
    if cfg["detector_type"] in detectors.RESIDUAL_CUSUMS:
        return "CUSUM 기준"
    return "보정값" if cfg.get("calibrated") else f"{thr:g} m"


def _thr_phrase(cfg, thr):
    if cfg["detector_type"] in detectors.RESIDUAL_CUSUMS:
        return _thr_txt(cfg, thr)
    return "보정 임계값" if cfg.get("calibrated") else f"임계값 {thr:g} m"


def _duration(sc: dict) -> float:
    return float(max(getattr(sim, "DURATION", 540), sc.get("duration", 0) or 0))


def _spoof_start(sc: dict):
    v = sc.get("spoof_start")
    if v is None and isinstance(sc.get("spoof"), dict):
        v = sc["spoof"].get("start")
    return None if v is None else float(v)


# ---------------------------------------------------------------- 설정

def load_config(path) -> dict:
    """JSON 설정 파일을 읽고 검증한다. name이 없으면 파일 이름을 쓴다."""
    try:
        with open(path, encoding="utf-8") as fh:
            config = json.load(fh)
    except FileNotFoundError:
        raise ConfigError(f"설정 파일을 찾을 수 없습니다: {path}") from None
    except json.JSONDecodeError as e:
        raise ConfigError(f"설정 파일이 올바른 JSON이 아닙니다: {path} ({e.lineno}행 {e.colno}열: {e.msg})") from None
    if isinstance(config, dict) and "name" not in config:
        config["name"] = os.path.splitext(os.path.basename(path))[0]
    validate_config(config)
    return config


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _as_list(v, key):
    if isinstance(v, list):
        return v
    if isinstance(v, (str, int, float, bool)):
        return [v]
    raise ConfigError(f"{key}는 목록이어야 합니다 (받은 값: {v!r})")


def _no_dup(items, key):
    seen = set()
    for v in items:
        if v in seen:
            raise ConfigError(f"{key}에 같은 값이 두 번 있습니다: {v!r}")
        seen.add(v)


def _names(v, key, available):
    if v == "all":
        return list(available)
    items = _as_list(v, key)
    if not items:
        raise ConfigError(f"{key}가 비어 있습니다 (가능: {', '.join(available)} 또는 \"all\")")
    for s in items:
        if not isinstance(s, str) or s not in available:
            raise ConfigError(f"{key}에 알 수 없는 값 {s!r}이(가) 있습니다 (가능: {', '.join(available)} 또는 \"all\")")
    _no_dup(items, key)
    return list(items)


def _scenario_names(v):
    """"all"은 저장소만으로 돌아가는 시나리오를 고른다. 로컬 시나리오는 이름을 적어야 한다."""
    scs = available_scenarios()
    if v == "all":
        return [k for k, sc in scs.items() if not sc.get("local")]
    return _names(v, "scenarios", scs)


def _numbers(v, key, unit):
    items = _as_list(v, key)
    for x in items:
        if not _is_num(x):
            raise ConfigError(f"{key}의 값은 숫자({unit})여야 합니다 (받은 값: {x!r})")
        if x <= 0:
            raise ConfigError(f"{key}의 값은 0보다 커야 합니다 (받은 값: {x!r})")
    items = [float(x) for x in items]
    _no_dup(items, key)
    return sorted(items)


def _bools(v, key, what):
    items = _as_list(v, key)
    if not items:
        raise ConfigError(f"{key}가 비어 있습니다 ({what}: [false, true] 중 하나 이상)")
    for x in items:
        if not isinstance(x, bool):
            raise ConfigError(f"{key}의 값은 true/false여야 합니다 (받은 값: {x!r})")
    _no_dup(items, key)
    return list(items)


def _seeds(v):
    if isinstance(v, dict):
        extra = set(v) - {"start", "count"}
        if extra:
            raise ConfigError(f"seeds에 알 수 없는 키가 있습니다: {', '.join(sorted(extra))} (가능: start, count)")
        start, count = v.get("start", 1), v.get("count")
        if not isinstance(start, int) or isinstance(start, bool) or start < 0:
            raise ConfigError(f"seeds.start는 0 이상의 정수여야 합니다 (받은 값: {start!r})")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            raise ConfigError(f"seeds.count는 1 이상의 정수여야 합니다 (받은 값: {count!r})")
        return list(range(start, start + count))
    if isinstance(v, list):
        if not v:
            raise ConfigError("seeds 목록이 비어 있습니다")
        for s in v:
            if not isinstance(s, int) or isinstance(s, bool) or s < 0:
                raise ConfigError(f"seeds 목록의 값은 0 이상의 정수여야 합니다 (받은 값: {s!r})")
        _no_dup(v, "seeds")
        return list(v)
    raise ConfigError('seeds는 {"start": 1, "count": 40} 형태의 객체나 정수 목록이어야 합니다')


def _imu_calibration_seeds(value):
    # 범위 객체를 펼치기 전에 크기를 검사하여 과도한 메모리 할당을 막는다.
    if isinstance(value, dict):
        start, count = value.get("start"), value.get("count")
        if (type(start) is not int or type(count) is not int or
                not 1 <= start <= 1000 or not 1 <= count <= 1001 - start):
            raise ConfigError("IMU 정상 보정 시드는 1~1000에서 지정해야 합니다")
    elif not isinstance(value, list) or not 1 <= len(value) <= 1000:
        raise ConfigError("IMU 정상 보정 시드는 1~1000에서 지정해야 합니다")
    seeds = _seeds(value)
    if not seeds or any(x < 1 or x > 1000 for x in seeds):
        raise ConfigError("IMU 정상 보정 시드는 1~1000에서 지정해야 합니다")
    return seeds


def validate_config(config) -> dict:
    """설정을 검증해 정규화된 사본을 돌려준다. 잘못되면 ConfigError(한국어)."""
    return _normalize(config)[0]


def _normalize(config):
    if not isinstance(config, dict):
        raise ConfigError("설정은 JSON 객체여야 합니다")
    unknown = [k for k in config if k not in ALLOWED_KEYS and not str(k).startswith("_")]
    if unknown:
        raise ConfigError(f"알 수 없는 설정 키: {', '.join(map(str, unknown))} "
                          f"(가능: {', '.join(ALLOWED_KEYS)}; 주석은 '_'로 시작하는 키에)")
    missing = [k for k in REQUIRED_KEYS if k not in config]
    if missing:
        raise ConfigError(f"필수 설정이 없습니다: {', '.join(missing)}")
    name = config.get("name", "experiment")
    if not isinstance(name, str) or not name.strip() or "/" in name or "\\" in name:
        raise ConfigError(f"name은 경로 구분자 없는 비어 있지 않은 문자열이어야 합니다 (받은 값: {name!r})")
    desc = config.get("description", "")
    if not isinstance(desc, str):
        raise ConfigError("description은 문자열이어야 합니다")

    det_type = config.get("detector_type", "fused")
    if not isinstance(det_type, str) or det_type not in _detector_types():
        raise ConfigError(f"detector_type은 {', '.join(_detector_types())} 중 하나여야 합니다 (받은 값: {det_type!r})")
    profiles = getattr(sim, "PROFILES", {"fixed": ""})
    profile = config.get("profile", "fixed")
    if profile not in profiles:
        raise ConfigError(f"profile은 {', '.join(profiles)} 중 하나여야 합니다 (받은 값: {profile!r})")
    cfg = {
        "name": name.strip(),
        "description": desc,
        "scenarios": _scenario_names(config["scenarios"]),
        "spoof_types": _names(config["spoof_types"], "spoof_types", available_spoof_types()),
        "rates": _numbers(config.get("rates", []), "rates", "m/s"),
        "seeds": _seeds(config["seeds"]),
        "thresholds": _numbers(config.get("thresholds", [_base_threshold(det_type)]), "thresholds", "m"),
        # thresholds를 주지 않으면 시나리오마다 보정값을 쓴다(_scn_threshold)
        "calibrated": "thresholds" not in config,
        "avoidance": _bools(config.get("avoidance", [False]), "avoidance", "회피"),
        "detector": _bools(config.get("detector", [False, True]), "detector", "탐지기 OFF/ON"),
        "detector_type": det_type,
        "profile": profile,
    }
    if config.get("sensor_spoof") is not None:   # 끈 실험의 정리된 설정(meta.json)은 예전과 같게 둔다
        scs = available_scenarios()
        try:
            cfg["sensor_spoof"] = _sensor.normalize(config["sensor_spoof"],
                                                    duration=min(_duration(scs[s]) for s in cfg["scenarios"]))
        except ValueError as e:
            raise ConfigError(str(e)) from None
    if "imu" in config:
        raw = config["imu"]
        if not isinstance(raw, dict):
            raise ConfigError("imu는 JSON 객체여야 합니다")
        sensor = {k: v for k, v in raw.items() if k != "baseline_seeds"}
        try:
            imu = sim._imu_settings(sensor)
        except ValueError as e:
            raise ConfigError(str(e)) from None
        if imu is not None:
            cfg["imu"] = imu
            cal = _imu_calibration_seeds(raw.get("baseline_seeds",
                                                    {"start": 1, "count": IMU_DEFAULT_BASELINE_COUNT}))
            if set(cal) & set(cfg["seeds"]):
                raise ConfigError("IMU 정상 보정 시드와 평가 시드는 겹칠 수 없습니다. "
                                  "평가 시드를 1001번 이후로 지정하거나 baseline_seeds를 명시하세요")
            cfg["imu_baseline_seeds"] = cal
        elif "baseline_seeds" in raw:
            # OFF에서는 보정 실행을 하지 않지만 잘못된 입력은 거부한다.
            _imu_calibration_seeds(raw["baseline_seeds"])
    if not cfg["thresholds"] and True in cfg["detector"]:
        raise ConfigError("detector에 true가 있으면 thresholds(m)를 하나 이상 지정해야 합니다")
    warnings = []
    rate_types = [sp for sp in cfg["spoof_types"] if uses_rate(sp)]
    if rate_types and not cfg["rates"]:
        raise ConfigError(f"spoof_types에 속도를 쓰는 방식({', '.join(rate_types)})이 있으면 rates(m/s)를 하나 이상 지정해야 합니다")
    if cfg["rates"] and not rate_types:
        warnings.append("rates는 속도를 쓰는 위조 방식(" + ", ".join(getattr(sim, "RATE_SPOOFS", ("drift",)))
                        + ")에만 쓰입니다. spoof_types에 그런 방식이 없어 무시합니다")
    return cfg, warnings


def config_sha256(config: dict) -> str:
    text = json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- 통계

def wilson_ci(k, n, z=Z95):
    """이항 비율 k/n의 Wilson 점수 신뢰구간. n=0이면 (None, None)."""
    if n <= 0:
        return None, None
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    lo = 0.0 if k <= 0 else max(0.0, center - half)
    hi = 1.0 if k >= n else min(1.0, center + half)
    return lo, hi


def _prop(hit, sel):
    """sel로 고른 실행 중 hit 비율과 신뢰구간."""
    n = int(sel.sum())
    k = int((hit & sel).sum())
    lo, hi = wilson_ci(k, n)
    return {"k": k, "n": n, "p": (k / n) if n else None, "lo": lo, "hi": hi}


def _mean(v):
    v = v[~np.isnan(v)]
    return float(v.mean()) if v.size else None


def _r(v, nd=4):
    if v is None:
        return None
    v = float(v)
    return None if math.isnan(v) else round(v, nd)


# ---------------------------------------------------------------- 실행

def expand_conditions(cfg: dict) -> list[dict]:
    """정규화된 설정을 조건 목록으로 펼친다(시드 제외). 순서가 곧 runs.csv의 순서다.

    threshold는 실제로 쓰는 값이고, nominal_threshold는 설정의 값(분석에서 조건을 묶는 열쇠)이다.
    보정값 모드에서는 실제 해역의 threshold가 nominal_threshold와 다르다.
    """
    out = []
    for scn in cfg["scenarios"]:
        for sp in cfg["spoof_types"]:
            for rate in (cfg["rates"] if uses_rate(sp) else [None]):
                for av in cfg["avoidance"]:
                    for det in cfg["detector"]:
                        for thr in (cfg["thresholds"] if det else [None]):
                            out.append({"scenario": scn, "spoof_type": sp, "rate": rate,
                                        "avoidance": av, "detector": det,
                                        "threshold": _scn_threshold(cfg, scn, thr), "nominal_threshold": thr})
    return out


class _Progress:
    """진행 상황. callback(done, total, label)이 있으면 묶음마다 부른다(api worker가 진행률을 DB에 쓴다).
    callback이 예외를 던지면 실험을 멈춘다(작업 취소)."""

    def __init__(self, quiet, total, callback=None):
        self.quiet, self.total, self.done, self.t0 = quiet, total, 0, time.perf_counter()
        self.callback = callback

    def say(self, msg):
        if not self.quiet:
            print(msg, file=sys.stderr, flush=True)

    def step(self, n, label):
        self.done += n
        pct = 100.0 * self.done / max(1, self.total)
        w = len(str(self.total))
        self.say(f"[{self.done:>{w}}/{self.total}] {pct:5.1f}%  {label}  {n}회  {time.perf_counter() - self.t0:.1f}s")
        if self.callback is not None:
            self.callback(self.done, self.total, label)


def _sensor_kw(cfg):
    return {"sensor_spoof": cfg["sensor_spoof"]} if cfg.get("sensor_spoof") else {}


def _imu_kw(cfg):
    return {"imu": cfg["imu"]} if cfg.get("imu") else {}


def _imu_chunk(n_steps):
    return max(1, min(CHUNK, IMU_MAX_SAMPLES // (n_steps + 1)))


def _imu_active(res, series):
    t = np.arange(len(series["acc_usable"]))[:, None] * sim.DT
    end = np.fmin(np.fmin(res["collision_t"], res["ground_t"]), res["arrive_t"])
    return series["acc_usable"] & ((t < end) | np.isnan(end)), t


def _imu_baselines(cfg, prog):
    """선택된 독립 정상 시드에서 조건별 기준값 계산. 큰 보정 기록을 합쳐 보관하지 않는다."""
    seeds = cfg.get("imu_baseline_seeds")
    if not seeds:
        return {}
    refs = {}
    for scenario in cfg["scenarios"]:
        n = sim.run_steps(scenario)
        for avoidance in cfg["avoidance"]:
            count = 0
            mean = np.zeros(2)
            m2 = np.zeros(2)
            for start in range(0, len(seeds), _imu_chunk(n)):
                ids = seeds[start:start + _imu_chunk(n)]
                cal = sim.make_noise(ids, n, cfg["profile"], **_imu_kw(cfg))
                res = sim.run_batch(scenario, "none", 0., np.arange(len(ids)), False, cal,
                                    avoidance=avoidance, detector=cfg["detector_type"])
                data = res["imu_series"]
                usable, _ = _imu_active(res, data)
                sample = data["acc_delta"][usable]
                k = len(sample)
                if not k:
                    continue
                block_mean = sample.mean(axis=0)
                block_m2 = ((sample - block_mean) ** 2).sum(axis=0)
                d = block_mean - mean
                m2 += block_m2 + d * d * count * k / (count + k)
                mean += d * k / (count + k)
                count += k
            if count < 2:
                raise ExperimentError(f"{scenario}: IMU 정상 보정 표본 부족")
            std = np.sqrt(m2 / count)
            if not np.isfinite(mean).all() or not np.isfinite(std).all() or np.any(std <= 0):
                raise ExperimentError(f"{scenario}: IMU 정상 보정 표준편차가 유한한 양수가 아닙니다")
            refs[(scenario, avoidance)] = AccelerationBaseline(cfg["imu"]["window_s"], sim.DT,
                                                                tuple(mean), tuple(std), count)
            prog.say(f"IMU 정상 보정: {scenario}, 회피 {avoidance}, {count}개 표본")
    return refs


IMU_STAT_KEYS = ("imu_samples", "imu_mean_raw", "imu_peak_raw", "imu_mean_z", "imu_peak_z")


def _imu_stats(res):
    """사고/도착 이전, 위조 실험은 위조 시작 이후의 유효 잔차만 집계한다."""
    f = res["imu_series"]
    valid, t = _imu_active(res, f)
    start = np.fmin(res["spoof_start"], res["sensor_spoof_start"])
    valid &= np.isnan(start) | (t >= start)
    count = valid.sum(axis=0)
    out = {"imu_samples": count}
    raw = np.hypot(f["acc_delta"][..., 0], f["acc_delta"][..., 1])
    for values, unit in ((raw, "raw"), (f.get("acc_residual"), "z")):
        if values is None:
            out["imu_mean_" + unit] = out["imu_peak_" + unit] = np.full(len(count), np.nan)
            continue
        ok = valid & np.isfinite(values)
        n = ok.sum(axis=0)
        out["imu_mean_" + unit] = np.where(n > 0, np.where(ok, values, 0).sum(axis=0) / np.maximum(n, 1), np.nan)
        out["imu_peak_" + unit] = np.where(n > 0, np.where(ok, values, -np.inf).max(axis=0), np.nan)
    return out


def _preflight(cfg, accepted):
    """시나리오 × 위조 유형 × 회피마다 실행 1개를 먼저 돌려 본다. 큰 격자를 다 돌린 뒤에 실패하지 않도록."""
    scs = available_scenarios()
    sensor = _sensor_kw(cfg)
    noise = sim.make_noise(cfg["seeds"][:1], int(round(max(_duration(scs[s]) for s in cfg["scenarios"])
                                                          / getattr(sim, "DT", 1.0))), **_imu_kw(cfg))
    for scn in cfg["scenarios"]:
        for sp in cfg["spoof_types"]:
            for flag in cfg["avoidance"]:
                kw = {"avoidance": bool(flag)} if "avoidance" in accepted else {}
                if "detector" in accepted:
                    kw["detector"] = cfg["detector_type"]
                kw.update(sensor)
                rate = cfg["rates"][0] if uses_rate(sp) else 0.0
                try:
                    sim.run_batch(scn, sp, [rate], [0], [True], noise, **kw)
                except Exception as e:
                    raise ExperimentError(
                        f"시나리오 '{scn}', 위조 '{sp}', 회피 {'켬' if flag else '끔'}을(를) 실행할 수 없습니다: "
                        f"{type(e).__name__}: {e}") from e


def _run_grid(cfg, conds, accepted, prog, missing, imu_refs=None):
    """조건 × 시드 실행을 (시나리오, 위조 유형) 묶음으로 나눠 돌린다."""
    seeds = cfg["seeds"]
    s = len(seeds)
    scs = available_scenarios()
    base_thr = _base_threshold(cfg["detector_type"], profile=cfg.get("profile"))
    sensor = _sensor_kw(cfg)
    defaults = {**RESULT_DEFAULTS, **({"sensor_spoof_start": math.nan} if sensor else {}),
                **({k: math.nan for k in IMU_STAT_KEYS} if cfg.get("imu") else {})}
    noise_cache = {}
    parts = []
    i = 0
    while i < len(conds):
        scn, sp = conds[i]["scenario"], conds[i]["spoof_type"]
        j = i
        while j < len(conds) and conds[j]["scenario"] == scn and conds[j]["spoof_type"] == sp:
            j += 1
        group = conds[i:j]
        sc = scs[scn]
        n_steps = int(round(_duration(sc) / getattr(sim, "DT", 1.0)))
        if n_steps not in noise_cache:  # 잡음은 시드와 길이에만 달려 있다
            noise_cache[n_steps] = (sim.make_noise(seeds, n_steps, cfg["profile"], **_imu_kw(cfg)) if cfg["profile"] != "fixed"
                                    else sim.make_noise(seeds, n_steps, **_imu_kw(cfg)))
        noise = noise_cache[n_steps]

        c = len(group)
        rate = np.repeat([np.nan if g["rate"] is None else g["rate"] for g in group], s)
        det = np.repeat([g["detector"] for g in group], s).astype(bool)
        thr = np.repeat([np.nan if g["threshold"] is None else g["threshold"] for g in group], s)
        nominal = [g.get("nominal_threshold", g["threshold"]) for g in group]
        thr_nominal = np.repeat([np.nan if v is None else v for v in nominal], s)
        av = np.repeat([g["avoidance"] for g in group], s).astype(bool)
        sidx = np.tile(np.arange(s), c)
        out = {k: np.full(c * s, d, dtype=float) for k, d in defaults.items()}

        # avoidance는 스칼라로만 넘긴다(배열 지원 여부를 가정하지 않는다)
        for flag in cfg["avoidance"]:
            idx = np.nonzero(av == flag)[0]
            chunk = _imu_chunk(n_steps) if cfg.get("imu") else CHUNK
            for a in range(0, idx.size, chunk):
                sel = idx[a:a + chunk]
                kw = dict(sensor)
                if "threshold" in accepted:
                    kw["threshold"] = np.where(np.isnan(thr[sel]), base_thr, thr[sel])
                if "avoidance" in accepted:
                    kw["avoidance"] = bool(flag)
                if "detector" in accepted:
                    kw["detector"] = cfg["detector_type"]
                if imu_refs and (scn, flag) in imu_refs:
                    kw["imu_baseline"] = imu_refs[(scn, flag)]
                res = sim.run_batch(scn, sp, np.nan_to_num(rate[sel]), sidx[sel], det[sel], noise, **kw)
                if cfg.get("imu"):
                    res.update(_imu_stats(res))
                for k in out:
                    v = res.get(k)
                    if v is None:
                        missing.add(k)
                        continue
                    out[k][sel] = np.asarray(v, dtype=float).reshape(-1)
                prog.step(sel.size, f"{scn}/{sp} 회피 {'켬' if flag else '끔'}")

        start = _spoof_start(sc)
        parts.append({
            "cond": np.repeat(np.arange(i, j), s),
            "scenario": np.full(c * s, scn, dtype=object),
            "spoof_type": np.full(c * s, sp, dtype=object),
            "rate": rate, "avoidance": av, "detector": det, "threshold": thr, "thr_nominal": thr_nominal,
            "seed": np.asarray(seeds, dtype=int)[sidx],
            **out,
            # 시뮬레이터가 실행별 위조 시작을 주면 그것을, 아니면 시나리오 값을 쓴다
            "spoof_start": out["spoof_start"] if "spoof_start" not in missing and sp != "none"
            else np.full(c * s, np.nan if (sp == "none" or start is None) else start),
        })
        i = j
    runs = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}

    # 파생 결과
    danger = float(getattr(sim, "DANGER_M", 200.0))
    alarm = ~np.isnan(runs["alarm_t"])
    spoofed = runs["spoof_type"] != "none"
    if sensor:   # GPS 위조와 센서 위조 가운데 먼저 시작한 때부터 위조로 본다
        spoofed = np.ones_like(spoofed)
        runs["spoof_start"] = np.fmin(runs["spoof_start"], runs["sensor_spoof_start"])
    runs["spoofed"] = spoofed
    start = np.where(np.isnan(runs["spoof_start"]), 0.0, runs["spoof_start"])
    with np.errstate(invalid="ignore"):
        detected = alarm & spoofed & (runs["alarm_t"] >= start)
        runs["false_alarm"] = alarm & ~detected
        runs["near_miss"] = runs["min_range"] < danger
    runs["detected"] = detected
    runs["collided"] = ~np.isnan(runs["collision_t"])
    runs["detect_delay"] = np.where(detected, runs["alarm_t"] - start, np.nan)
    runs["det_defined"] = runs["detector"] & spoofed     # 탐지율을 셀 수 있는 실행
    return runs


def run_experiment(config: dict, outdir: str | None = None, *, quiet: bool = False,
                   config_path: str | None = None, progress=None) -> dict:
    """설정대로 실험을 돌리고 요약(dict)을 돌려준다. outdir가 있으면 파일 다섯 개를 쓴다.

    progress(done, total, label)를 주면 실행 묶음이 끝날 때마다 부른다.
    """
    t0 = time.perf_counter()
    started = datetime.datetime.now().astimezone()
    cfg, warnings = _normalize(config)
    conds = expand_conditions(cfg)
    total = len(conds) * len(cfg["seeds"])
    prog = _Progress(quiet, total, progress)
    accepted = _accepted_kwargs()
    if True in cfg["avoidance"] and "avoidance" not in accepted:
        warnings.append("run_batch가 avoidance 인자를 받지 않습니다. 회피 켬/끔 결과가 같습니다")
    for w in warnings:
        prog.say(f"경고: {w}")
    prog.say(f"실험 '{cfg['name']}': 조건 {len(conds)}개 × 시드 {len(cfg['seeds'])}개 = {total}회")

    _preflight(cfg, accepted)
    missing = set()
    imu_refs = _imu_baselines(cfg, prog)
    if cfg.get("imu") and not imu_refs:
        warnings.append("IMU 정상 기준 시드를 지정하지 않아 원시 잔차만 집계합니다")
    runs = _run_grid(cfg, conds, accepted, prog, missing, imu_refs)
    if True in cfg["avoidance"] and "avoid_active_s" in missing:
        warnings.append("run_batch 결과에 avoid_active_s가 없어 회피가 실제로 반영됐는지 확인할 수 없습니다")
    if missing:
        warnings.append(f"run_batch 결과에 없는 키(빈칸으로 기록): {', '.join(sorted(missing))}")

    summary = _summarize(cfg, conds, runs, missing)
    if cfg.get("imu"):
        summary["imu"] = {"settings": cfg["imu"],
                          "baseline_seeds": cfg.get("imu_baseline_seeds"),
                          "baselines": [{"scenario": sc, "avoidance": av, "mean": list(ref.mean),
                                         "std": list(ref.std), "count": ref.count}
                                        for (sc, av), ref in imu_refs.items()],
                          "conditions": [{"condition": c, "scenario": cond["scenario"],
                                          "spoof_type": cond["spoof_type"], "rate": cond["rate"],
                                          "avoidance": cond["avoidance"], "detector": cond["detector"],
                                          "threshold": cond["threshold"],
                                          **{k: _r(_mean(runs[k][runs["cond"] == c]), 6) for k in IMU_STAT_KEYS}}
                                         for c, cond in enumerate(conds)]}
    summary["warnings"] = warnings
    elapsed = time.perf_counter() - t0
    if outdir:
        meta = _meta(config, cfg, started, elapsed, total, len(conds), accepted, missing, warnings, config_path)
        _write_outputs(outdir, cfg, conds, runs, summary, meta)
        meta["elapsed_s"] = round(time.perf_counter() - t0, 3)  # 파일 쓰기 포함
        _write_json(os.path.join(outdir, "meta.json"), meta)
    prog.say(f"완료: {total}회, {time.perf_counter() - t0:.1f}초" + (f" → {outdir}" if outdir else ""))
    return summary


# ---------------------------------------------------------------- 요약

def _summarize(cfg, conds, runs, missing):
    s = len(cfg["seeds"])
    scs = available_scenarios()
    spoof_labels = available_spoof_types()
    rows = []
    for c, cond in enumerate(conds):
        sel = np.zeros(runs["cond"].size, dtype=bool)
        sel[c * s:(c + 1) * s] = True
        row = dict(cond)
        row["scenario_label"] = scs[cond["scenario"]].get("label", cond["scenario"])
        row["spoof_label"] = spoof_labels.get(cond["spoof_type"], cond["spoof_type"])
        if cond["spoof_type"] == "none" and cfg.get("sensor_spoof"):
            row["spoof_label"] = _spoof_txt(cfg, "none")
        row["n"] = s
        for key, count, hit in (("collision", "collisions", runs["collided"]),
                                ("near_miss", "near_misses", runs["near_miss"])):
            st = _prop(hit, sel)
            row[count] = st["k"]
            row[key + "_rate"], row[key + "_ci_low"], row[key + "_ci_high"] = _r(st["p"]), _r(st["lo"]), _r(st["hi"])
        if cond["detector"] and _is_spoofed(cfg, cond["spoof_type"]):
            st = _prop(runs["detected"], sel)
            row["detections"] = st["k"]
            row["detection_rate"], row["detection_ci_low"], row["detection_ci_high"] = _r(st["p"]), _r(st["lo"]), _r(st["hi"])
            d = runs["detect_delay"][sel]
            d = d[~np.isnan(d)]
            row["detect_delay_median"] = _r(np.median(d), 2) if d.size else None
            row["detect_delay_p90"] = _r(np.percentile(d, 90), 2) if d.size else None
        else:
            row.update(detections=None, detection_rate=None, detection_ci_low=None, detection_ci_high=None,
                       detect_delay_median=None, detect_delay_p90=None)
        if cond["detector"]:
            st = _prop(runs["false_alarm"], sel)
            row["false_alarms"] = st["k"]
            row["false_alarm_rate"], row["false_alarm_ci_low"], row["false_alarm_ci_high"] = _r(st["p"]), _r(st["lo"]), _r(st["hi"])
        else:
            row.update(false_alarms=None, false_alarm_rate=None, false_alarm_ci_low=None, false_alarm_ci_high=None)
        row["colreg_violations_mean"] = _r(_mean(runs["colreg_violations"][sel]), 3)
        row["min_range_mean"] = _r(_mean(runs["min_range"][sel]), 2)
        row["max_xte_mean"] = _r(_mean(runs["max_xte"][sel]), 2)
        row["avoid_active_s_mean"] = _r(_mean(runs["avoid_active_s"][sel]), 2)
        rows.append({k: row[k] for k in _SUMMARY_JSON_KEYS})

    findings = _findings(cfg, runs, missing)
    kind = cfg["detector_type"]
    limits = {}
    if kind in detectors.RESIDUAL_CUSUMS:
        limits = {scn: detectors.residual_limits(kind, detectors.params_for(scn, profile=cfg["profile"]))
                  for scn in cfg["scenarios"]}
    return {
        "schema": SCHEMA,
        "name": cfg["name"],
        "description": cfg["description"],
        "runs": int(runs["cond"].size),
        "seeds": len(cfg["seeds"]),
        "definitions": {
            "collision_m": float(getattr(sim, "COLLISION_M", 50.0)),
            "danger_m": float(getattr(sim, "DANGER_M", 200.0)),
            "target_detect": TARGET_DETECT,
            "base_threshold": _base_threshold(cfg["detector_type"], profile=cfg.get("profile")),
            "detector_type": cfg["detector_type"],
            **({"residual_thresholds": limits} if limits else {}),
            "profile": cfg["profile"],
            "ci": "Wilson 95%",
            "spoof_start": {scn: _spoof_start(scs[scn]) for scn in cfg["scenarios"]},
            **({"sensor_spoof": cfg["sensor_spoof"]} if cfg.get("sensor_spoof") else {}),
        },
        "conditions": rows,
        "findings": findings,
        "highlights": _highlights(cfg, findings),
    }


class _Sel:
    """실행 배열에서 조건으로 고르기. rate/threshold에 None을 주면 빈칸(해당 없음)을 고른다.

    threshold는 설정의 값(nominal)으로 고른다. 보정값 모드에서는 시나리오마다 실제 값이 달라도 한 묶음이다.
    """
    ANY = object()

    def __init__(self, runs):
        self.runs = runs

    def __call__(self, scenario=ANY, spoof_type=ANY, rate=ANY, avoidance=ANY, detector=ANY, threshold=ANY,
                 spoofed=False):
        r = self.runs
        m = np.ones(r["cond"].size, dtype=bool)
        for key, v in (("scenario", scenario), ("spoof_type", spoof_type), ("avoidance", avoidance),
                       ("detector", detector)):
            if v is not _Sel.ANY:
                m &= r[key] == v
        for key, v in (("rate", rate), ("threshold", threshold)):
            if v is not _Sel.ANY:
                col = r.get("thr_nominal", r["threshold"]) if key == "threshold" else r[key]
                m &= np.isnan(col) if v is None else (col == v)
        if spoofed:
            m &= r["spoofed"]
        return m


def _pick_base(thresholds, detector_type=None):
    base = _base_threshold(detector_type)
    return base if base in thresholds else (thresholds[len(thresholds) // 2] if thresholds else None)


def _findings(cfg, runs, missing):
    sel = _Sel(runs)
    out = {"min_detect_rate": [], "false_alarm": [], "detector_effect": [], "avoidance_effect": [],
           "avoidance_worse": [], "residual_risk": [], "base_threshold": _pick_base(cfg["thresholds"], cfg["detector_type"])}
    det_both = False in cfg["detector"] and True in cfg["detector"]
    base = out["base_threshold"]

    if True in cfg["detector"]:
        # 임계값마다: 이 속도 이상이면 항상 90% 이상 탐지되는 가장 느린 drift 속도(회피 켬/끔 합산)
        if "drift" in cfg["spoof_types"]:
            for scn in cfg["scenarios"]:
                for thr in cfg["thresholds"]:
                    per_rate = []
                    for rate in cfg["rates"]:
                        st = _prop(runs["detected"], sel(scn, "drift", rate, detector=True, threshold=thr))
                        per_rate.append(st["p"])
                    found = None
                    for rate, p in reversed(list(zip(cfg["rates"], per_rate))):
                        if p is not None and p >= TARGET_DETECT:
                            found = rate
                        else:
                            break
                    out["min_detect_rate"].append({"scenario": scn, "threshold": _scn_threshold(cfg, scn, thr),
                                                   "min_rate": found,
                                                   "detect_by_rate": [_r(p) for p in per_rate]})
        # 오경보: 위조 없음 실행(전 구간)이 있으면 그것으로, 없으면 위조 시작 전 구간으로
        for scn in cfg["scenarios"]:
            basis = "none" if "none" in cfg["spoof_types"] and not cfg.get("sensor_spoof") else "pre_spoof"
            for thr in cfg["thresholds"]:
                m = sel(scn, "none", detector=True, threshold=thr) if basis == "none" else \
                    sel(scn, detector=True, threshold=thr)
                st = _prop(runs["false_alarm"], m)
                out["false_alarm"].append({"scenario": scn, "threshold": _scn_threshold(cfg, scn, thr),
                                           "basis": basis, "k": st["k"],
                                           "n": st["n"], "rate": _r(st["p"]), "ci_low": _r(st["lo"]),
                                           "ci_high": _r(st["hi"])})

    if det_both and any(_is_spoofed(cfg, sp) for sp in cfg["spoof_types"]):
        for av in cfg["avoidance"]:
            off = _prop(runs["collided"], sel(avoidance=av, detector=False, spoofed=True))
            for thr in cfg["thresholds"]:
                on = _prop(runs["collided"], sel(avoidance=av, detector=True, threshold=thr, spoofed=True))
                out["detector_effect"].append({"avoidance": av, "threshold": thr, "n": on["n"],
                                               "collision_off": _r(off["p"]), "collision_on": _r(on["p"])})

    if False in cfg["avoidance"] and True in cfg["avoidance"]:
        settings = ([(False, None)] if False in cfg["detector"] else []) + \
                   ([(True, base)] if True in cfg["detector"] else [])
        for det, thr in settings:
            a0, a1 = sel(avoidance=False, detector=det, threshold=thr), sel(avoidance=True, detector=det, threshold=thr)
            c0, c1 = _prop(runs["collided"], a0), _prop(runs["collided"], a1)
            out["avoidance_effect"].append({
                "detector": det, "threshold": thr, "n": c1["n"],
                "collision_off": _r(c0["p"]), "collision_on": _r(c1["p"]),
                "colreg_off": _r(_mean(runs["colreg_violations"][a0]), 3),
                "colreg_on": _r(_mean(runs["colreg_violations"][a1]), 3),
            })
            # 회피를 켰더니 충돌률이 유의하게(신뢰구간 비겹침) 높아진 조건
            for scn in cfg["scenarios"]:
                for sp in cfg["spoof_types"]:
                    for rate in (cfg["rates"] if uses_rate(sp) else [None]):
                        m = sel(scn, sp, rate, detector=det, threshold=thr)
                        p0 = _prop(runs["collided"], m & (runs["avoidance"] == False))  # noqa: E712
                        p1 = _prop(runs["collided"], m & runs["avoidance"])
                        if p0["n"] and p1["n"] and p1["lo"] > p0["hi"]:
                            out["avoidance_worse"].append({"scenario": scn, "spoof_type": sp, "rate": rate,
                                                           "detector": det, "threshold": _scn_threshold(cfg, scn, thr),
                                                           "collision_off": _r(p0["p"]), "collision_on": _r(p1["p"])})

    if True in cfg["detector"] and base is not None:
        for scn in cfg["scenarios"]:
            for sp in cfg["spoof_types"]:
                for rate in (cfg["rates"] if uses_rate(sp) else [None]):
                    for av in cfg["avoidance"]:
                        st = _prop(runs["collided"], sel(scn, sp, rate, av, True, base))
                        if st["k"]:
                            out["residual_risk"].append({"scenario": scn, "spoof_type": sp, "rate": rate,
                                                         "avoidance": av, "threshold": _scn_threshold(cfg, scn, base),
                                                         "collision_rate": _r(st["p"]), "n": st["n"]})
        out["residual_risk"].sort(key=lambda d: -d["collision_rate"])
    return out


def _pct(p, nd=1):
    return "–" if p is None else f"{100 * p:.{nd}f}%"


def _rate_txt(rate):
    return "" if rate is None else f"{rate:g} m/s"


def _cond_txt(cfg, scs, d):
    parts = [scs[d["scenario"]].get("label", d["scenario"]), _spoof_txt(cfg, d["spoof_type"])]
    if d.get("rate") is not None:
        parts.append(_rate_txt(d["rate"]))
    if "avoidance" in d:
        parts.append("회피 켬" if d["avoidance"] else "회피 끔")
    if "detector" in d:
        parts.append("탐지기 OFF" if not d["detector"] else f"탐지기 ON({d['threshold']:g} m)")
    return "·".join(parts)


def _highlights(cfg, f):
    """데이터에서 계산한 주요 발견(한국어 문장 목록)."""
    scs = available_scenarios()
    lab = lambda scn: scs[scn].get("label", scn)  # noqa: E731
    out = []
    for thr in cfg["thresholds"]:
        items = [d for d in f["min_detect_rate"] if d["threshold"] == _scn_threshold(cfg, d["scenario"], thr)]
        if items:
            txt = ", ".join(f"{lab(d['scenario'])} {_rate_txt(d['min_rate'])}" if d["min_rate"] is not None
                            else f"{lab(d['scenario'])} 없음(가장 빠른 {cfg['rates'][-1]:g} m/s에서도 90% 미만)"
                            for d in items)
            out.append(f"{_thr_phrase(cfg, thr)}에서 90% 이상 탐지되는 가장 느린 서서히 틀기 속도: {txt}.")
    for thr in cfg["thresholds"]:
        items = [d for d in f["false_alarm"]
                 if d["threshold"] == _scn_threshold(cfg, d["scenario"], thr) and d["n"]]
        if items:
            worst = max(items, key=lambda d: d["rate"])
            basis = "위조 없는 실행" if worst["basis"] == "none" else "위조 시작 전 구간"
            if worst["k"]:
                out.append(f"{_thr_phrase(cfg, thr)}의 오경보율({basis} 기준)은 최대 {_pct(worst['rate'])}"
                           f"({lab(worst['scenario'])}, {worst['k']}/{worst['n']}).")
            else:
                n = sum(d["n"] for d in items)
                out.append(f"{_thr_phrase(cfg, thr)}에서는 {basis} {n}회 중 오경보가 없었습니다"
                           f"(95% 상한 {_pct(wilson_ci(0, n)[1])}).")
    for d in f["detector_effect"]:
        if d["threshold"] == f["base_threshold"]:
            out.append(f"{'회피 켬' if d['avoidance'] else '회피 끔'}: 위조 실행의 충돌률(조건 평균)이 탐지기 OFF "
                       f"{_pct(d['collision_off'])} → ON({_thr_txt(cfg, d['threshold'])}) {_pct(d['collision_on'])}.")
    for d in f["avoidance_effect"]:
        who = "탐지기 OFF" if not d["detector"] else f"탐지기 ON({_thr_txt(cfg, d['threshold'])})"
        txt = f"{who}에서 회피를 켜면 충돌률(조건 평균) {_pct(d['collision_off'])} → {_pct(d['collision_on'])}"
        if d["colreg_off"] is not None and d["colreg_on"] is not None:
            txt += f", COLREG 위반 평균 {d['colreg_off']:.2f} → {d['colreg_on']:.2f}건"
        out.append(txt + ".")
    if f["avoidance_worse"]:
        ex = f["avoidance_worse"][0]
        out.append(f"회피를 켰을 때 충돌률이 유의하게(95% 신뢰구간 비겹침) 높아진 조건이 {len(f['avoidance_worse'])}개 있습니다. "
                   f"예: {_cond_txt(cfg, scs, ex)} {_pct(ex['collision_off'])} → {_pct(ex['collision_on'])}"
                   " (위조된 위치로 회피 판단을 하면 오히려 위험해질 수 있음).")
    elif f["avoidance_effect"]:
        out.append("회피를 켜서 충돌률이 유의하게 높아진 조건은 없습니다.")
    if True in cfg["detector"] and f["base_threshold"] is not None:
        rr = f["residual_risk"]
        if rr:
            out.append(f"탐지기 ON({_thr_txt(cfg, f['base_threshold'])})에서도 충돌이 남는 조건 {len(rr)}개. 가장 높은 곳: "
                       f"{_cond_txt(cfg, scs, rr[0])} {_pct(rr[0]['collision_rate'])}.")
        else:
            out.append(f"탐지기 ON({_thr_txt(cfg, f['base_threshold'])})에서는 모든 조건에서 충돌이 없었습니다.")
    return out


# ---------------------------------------------------------------- 파일 쓰기

def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "1" if v else "0"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        v = float(v)
        return "" if math.isnan(v) else str(round(v, 3))
    return str(v)


def _param(v):
    """조건 값(rate, threshold)은 반올림하지 않는다. 빈칸 = 해당 없음."""
    return "" if v is None or math.isnan(float(v)) else repr(float(v))


def _write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columns)
        for row in rows:
            w.writerow([_cell(v) for v in row])


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _run_rows(runs):
    r = runs
    n = r["cond"].size
    idx = lambda k: np.where(r[k] < 0, np.nan, r[k])  # noqa: E731  -1 = 없음
    ct, mt = idx("collision_target"), idx("min_range_target")
    for i in range(n):
        det_on = bool(r["detector"][i])
        yield (
            i, r["scenario"][i], r["spoof_type"][i], _param(r["rate"][i]), bool(r["avoidance"][i]), det_on,
            _param(r["threshold"][i]), int(r["seed"][i]),
            bool(r["collided"][i]), r["collision_t"][i], None if math.isnan(ct[i]) else int(ct[i]),
            r["min_range"][i], r["min_range_t"][i], None if math.isnan(mt[i]) else int(mt[i]),
            bool(r["near_miss"][i]), r["alarm_t"][i],
            bool(r["detected"][i]) if r["det_defined"][i] else None,
            bool(r["false_alarm"][i]) if det_on else None,
            r["detect_delay"][i], r["max_xte"][i],
            None if math.isnan(r["colreg_violations"][i]) else int(r["colreg_violations"][i]),
            r["first_violation_t"][i], r["avoid_active_s"][i],
        )


def _meta(config, cfg, started, elapsed, total, n_conds, accepted, missing, warnings, config_path):
    import spoofguard

    here = os.path.dirname(os.path.abspath(__file__))
    code = {}
    files = ("sim.py", "scenarios.py", "colreg.py", "avoidance.py", "ais.py", "experiments.py", "sensor_spoof.py")
    if cfg.get("imu"):
        files += ("acceleration.py",)
    for fn in files:
        p = os.path.join(here, fn)
        if os.path.exists(p):
            with open(p, "rb") as fh:
                code[fn] = hashlib.sha256(fh.read()).hexdigest()
    return {
        "schema": "spoofguard.experiment-meta/1",
        "name": cfg["name"],
        "config": config,
        "config_sha256": config_sha256(config),
        "config_path": os.path.abspath(config_path) if config_path else None,
        "resolved": {**cfg, "seeds": {"values": cfg["seeds"], "count": len(cfg["seeds"])}},
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "spoofguard": getattr(spoofguard, "__version__", None),
            "platform": platform.platform(),
        },
        "code_sha256": code,
        "run_batch": {"accepted_kwargs": sorted(accepted), "missing_result_keys": sorted(missing),
                      "chunk_size": CHUNK},
        "started_at": started.isoformat(timespec="seconds"),
        "elapsed_s": round(elapsed, 3),
        "total_runs": total,
        "conditions": n_conds,
        "warnings": warnings,
    }


def _write_outputs(outdir, cfg, conds, runs, summary, meta):
    os.makedirs(outdir, exist_ok=True)
    _write_csv(os.path.join(outdir, "runs.csv"), RUN_COLUMNS, _run_rows(runs))
    _write_csv(os.path.join(outdir, "summary.csv"), SUMMARY_COLUMNS,
               ([_param(row[k]) if k in ("rate", "threshold") else row.get(k) for k in SUMMARY_COLUMNS]
                for row in summary["conditions"]))
    _write_json(os.path.join(outdir, "summary.json"), summary)
    _write_json(os.path.join(outdir, "meta.json"), meta)
    if cfg.get("imu"):
        keys = ("condition", "scenario", "spoof_type", "rate", "avoidance", "detector", "threshold", *IMU_STAT_KEYS)
        with open(os.path.join(outdir, "imu_summary.csv"), "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=keys, lineterminator="\n")
            writer.writeheader()
            writer.writerows(summary["imu"]["conditions"])
    with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(_report(cfg, runs, summary, meta))


# ---------------------------------------------------------------- 보고서

def _ci_txt(st, nd=1):
    if not st["n"]:
        return "–"
    return f"{100 * st['p']:.{nd}f}% ({100 * st['lo']:.{nd}f}~{100 * st['hi']:.{nd}f})"


def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def _report(cfg, runs, summary, meta):
    scs = available_scenarios()
    sel = _Sel(runs)
    f = summary["findings"]
    base = f["base_threshold"]
    defs = summary["definitions"]
    lab = lambda scn: scs[scn].get("label", scn)  # noqa: E731
    rate_rows = lambda sp: cfg["rates"] if uses_rate(sp) else [None]  # noqa: E731
    yes_no = lambda v: "켬" if v else "끔"  # noqa: E731
    L = [f"# 실험 보고서: {cfg['name']}", ""]
    if cfg["description"]:
        L += [cfg["description"], ""]

    L += ["## 1. 개요", ""]
    seeds = cfg["seeds"]
    seed_txt = f"{len(seeds)}개 ({seeds[0]}~{seeds[-1]})" if seeds == list(range(seeds[0], seeds[0] + len(seeds))) \
        else f"{len(seeds)}개"
    kind = cfg["detector_type"]
    if "residual_thresholds" in defs:
        labels = {scn: detectors.residual_label(kind, limits) for scn, limits in defs["residual_thresholds"].items()}
        criteria = next(iter(labels.values())) if len(set(labels.values())) == 1 else ", ".join(
            f"{lab(scn)} {text}" for scn, text in labels.items())
        detector_rows = [
            ["탐지기", _detector_types()[kind]],
            ["CUSUM 기준", criteria],
            ["해석", "켠 잔차 중 하나라도 기준을 넘으면 경보한다. CSV의 규칙 임계값(threshold)은 판정에 쓰지 않는다."],
        ]
    else:
        detector_rows = [
            ["탐지기", _detector_types().get(kind, kind)
             + (" (규칙 임계값만 바뀜, CUSUM 기준은 시나리오의 보정값)" if kind != "rule" else "")],
            ["탐지 임계값(규칙)",
             ("보정값: " + ", ".join(f"{lab(s)} {_scn_threshold(cfg, s, cfg['thresholds'][0]):g}" for s in cfg["scenarios"])
              if cfg.get("calibrated") else ", ".join(f"{t:g}" for t in cfg["thresholds"])) + " m"],
        ]
    L += _table(["항목", "값"], [
        ["시나리오", ", ".join(f"{lab(s)}(`{s}`)" for s in cfg["scenarios"])],
        ["위조 유형", ", ".join(f"{_spoof_txt(cfg, s)}(`{s}`)" for s in cfg["spoof_types"])],
        *([["센서 위조(모든 실행)", _sensor.describe(cfg["sensor_spoof"])]] if cfg.get("sensor_spoof") else []),
        ["위조 속도", (", ".join(f"{r:g}" for r in cfg["rates"]) + " m/s ("
                     + ", ".join(SPOOF_SHORT.get(s, s) for s in cfg["spoof_types"] if uses_rate(s)) + ")")
                    if cfg["rates"] and any(uses_rate(s) for s in cfg["spoof_types"]) else "–"],
        ["시드", seed_txt],
        ["탐지기", ", ".join("ON" if d else "OFF" for d in cfg["detector"])],
        *detector_rows,
        ["교란 프로필", getattr(sim, "PROFILES", {}).get(cfg["profile"], cfg["profile"])],
        ["회피", ", ".join(yes_no(a) for a in cfg["avoidance"])],
        ["조건 수 / 총 실행 수", f"{len(summary['conditions'])} / {summary['runs']}"],
        ["시작 시각 / 소요 시간", f"{meta['started_at']} / {meta['elapsed_s']:.1f}초"],
        ["설정 SHA-256", f"`{meta['config_sha256'][:16]}…`"],
        ["Python / numpy", f"{meta['versions']['python']} / {meta['versions']['numpy']}"],
    ])
    starts = ", ".join(f"{lab(s)} {defs['spoof_start'][s]:g} s" for s in cfg["scenarios"]
                       if defs["spoof_start"][s] is not None)
    if cfg["profile"] in ("random", "channel"):
        starts = "시드마다 다름"
    L += ["", "정의:", "",
          f"- 충돌: 최소 거리 < {defs['collision_m']:g} m. 근접: 최소 거리 < {defs['danger_m']:g} m(충돌 포함).",
          f"- 탐지: 위조 시작({starts}) 이후의 첫 경보. 탐지 지연 = 경보 시각 − 위조 시작.",
          "- 오경보: 위조 없는 실행의 경보, 또는 위조 시작 전의 경보. 탐지기 OFF 실행에는 경보가 없다.",
          "- 비율 옆 괄호는 Wilson 95% 신뢰구간(%). `*`는 비교 대상과 신뢰구간이 겹치지 않는 차이.",
          "- 위조 속도는 방식마다 뜻이 다르다: 서서히 틀기·재밍 후 위조는 위치를 옮기는 속도, 가속 틀기는 가속 구간 뒤의 속도, "
          "흔들기는 가장 빠를 때의 속도(진폭 = 속도×주기/π), 탐지 회피 틀기는 경보 아래에서 미는 속도.",
          "- 점프, 재밍, AIS 유령 선박, 위조 없음은 속도와 관계없이 조건당 한 번씩 돌린다."]
    if False in cfg["detector"]:
        L.append("- 탐지기 OFF는 임계값과 상관없어 한 번만 돌렸다.")
    if cfg.get("sensor_spoof"):
        L += ["- 센서 위조: 모든 실행에서 자이로나 속력계의 측정값도 위조했다. 위조 시작은 GPS 위조와 센서 위조 가운데 먼저 시작한 때다. "
              "위조 없는 실행이 없으므로 오경보는 위조 시작 전의 경보만 센다."]
    if summary["warnings"]:
        L += ["", "주의:", ""] + [f"- {w}" for w in summary["warnings"]]

    L += ["", "## 2. 주요 발견", ""] + [f"- {h}" for h in summary["highlights"]]

    sec = 3
    if False in cfg["detector"] and True in cfg["detector"]:
        L += ["", f"## {sec}. 탐지기 OFF vs ON: 충돌률", ""]
        sec += 1
        for av in cfg["avoidance"]:
            if len(cfg["avoidance"]) > 1:
                L += [f"회피 {yes_no(av)}", ""]
            rows = []
            for scn in cfg["scenarios"]:
                for sp in cfg["spoof_types"]:
                    for rate in rate_rows(sp):
                        off = _prop(runs["collided"], sel(scn, sp, rate, av, False))
                        cells = [lab(scn), _spoof_txt(cfg, sp), "" if rate is None else f"{rate:g}", _ci_txt(off)]
                        for thr in cfg["thresholds"]:
                            on = _prop(runs["collided"], sel(scn, sp, rate, av, True, thr))
                            star = " *" if on["n"] and off["n"] and (on["hi"] < off["lo"] or on["lo"] > off["hi"]) else ""
                            cells.append(_ci_txt(on) + star)
                        rows.append(cells)
            L += _table(["시나리오", "위조", "속도(m/s)", "OFF"] + [f"ON {_thr_txt(cfg, t)}" for t in cfg["thresholds"]],
                        rows) + [""]

    if False in cfg["avoidance"] and True in cfg["avoidance"]:
        L += ["", f"## {sec}. 회피 끔 vs 켬", ""]
        sec += 1
        settings = ([(False, None)] if False in cfg["detector"] else []) + \
                   ([(True, base)] if True in cfg["detector"] else [])
        for det, thr in settings:
            L += ["탐지기 OFF" if not det else f"탐지기 ON ({_thr_txt(cfg, thr)})", ""]
            rows = []
            for scn in cfg["scenarios"]:
                for sp in cfg["spoof_types"]:
                    for rate in rate_rows(sp):
                        m0 = sel(scn, sp, rate, False, det, thr)
                        m1 = sel(scn, sp, rate, True, det, thr)
                        c0, c1 = _prop(runs["collided"], m0), _prop(runs["collided"], m1)
                        n0, n1 = _prop(runs["near_miss"], m0), _prop(runs["near_miss"], m1)
                        star = " *" if c0["n"] and c1["n"] and (c1["hi"] < c0["lo"] or c1["lo"] > c0["hi"]) else ""
                        v0, v1 = _mean(runs["colreg_violations"][m0]), _mean(runs["colreg_violations"][m1])
                        act = _mean(runs["avoid_active_s"][m1])
                        rows.append([lab(scn), _spoof_txt(cfg, sp), "" if rate is None else f"{rate:g}",
                                     _ci_txt(c0), _ci_txt(c1) + star, _pct(n0["p"], 0), _pct(n1["p"], 0),
                                     "–" if v0 is None else f"{v0:.2f}", "–" if v1 is None else f"{v1:.2f}",
                                     "–" if act is None else f"{act:.0f}"])
            L += _table(["시나리오", "위조", "속도(m/s)", "충돌 끔", "충돌 켬", "근접 끔", "근접 켬",
                         "COLREG 위반 끔", "COLREG 위반 켬", "회피 작동(s)"], rows) + [""]

    if True in cfg["detector"] and any(_is_spoofed(cfg, sp) for sp in cfg["spoof_types"]):
        pooled = " (회피 켬/끔 합산)" if len(cfg["avoidance"]) > 1 else ""
        L += ["", f"## {sec}. 탐지 성능{pooled}", "", "칸: 탐지율 (95% 신뢰구간), 탐지 지연 중앙값", ""]
        sec += 1
        digits = 1 if "residual_thresholds" in defs else 0
        rows = []
        for scn in cfg["scenarios"]:
            for sp in cfg["spoof_types"]:
                if not _is_spoofed(cfg, sp):
                    continue
                for rate in rate_rows(sp):
                    cells = [lab(scn), _spoof_txt(cfg, sp), "" if rate is None else f"{rate:g}"]
                    for thr in cfg["thresholds"]:
                        m = sel(scn, sp, rate, detector=True, threshold=thr)
                        st = _prop(runs["detected"], m)
                        d = runs["detect_delay"][m]
                        d = d[~np.isnan(d)]
                        cells.append(_ci_txt(st, digits) + (f", {np.median(d):g} s" if d.size else ""))
                    rows.append(cells)
        L += _table(["시나리오", "위조", "속도(m/s)"] + [_thr_txt(cfg, t) for t in cfg["thresholds"]], rows)

        if f["min_detect_rate"]:
            L += ["", f"## {sec}. 90% 이상 탐지되는 가장 느린 서서히 틀기 속도", "",
                  "그 속도 이상의 모든 설정 속도에서 탐지율이 90% 이상인 가장 느린 속도.", ""]
            sec += 1
            rows = []
            for scn in cfg["scenarios"]:
                cells = [lab(scn)]
                for thr in cfg["thresholds"]:
                    d = next(x for x in f["min_detect_rate"]
                             if x["scenario"] == scn and x["threshold"] == _scn_threshold(cfg, scn, thr))
                    cells.append(_rate_txt(d["min_rate"]) if d["min_rate"] is not None else "없음")
                rows.append(cells)
            L += _table(["시나리오"] + [_thr_txt(cfg, t) for t in cfg["thresholds"]], rows)

    if f["false_alarm"]:
        basis = f["false_alarm"][0]["basis"]
        L += ["", f"## {sec}. 오경보율", "",
              "위조 없는 실행 전 구간 기준." if basis == "none" else
              "위조 없는 실행이 없어 위조 시작 전 구간의 경보로 셌다.", ""]
        sec += 1
        rows = []
        for scn in cfg["scenarios"]:
            cells = [lab(scn)]
            for thr in cfg["thresholds"]:
                d = next(x for x in f["false_alarm"]
                         if x["scenario"] == scn and x["threshold"] == _scn_threshold(cfg, scn, thr))
                cells.append("–" if not d["n"] else
                             f"{_ci_txt({'n': d['n'], 'p': d['rate'], 'lo': d['ci_low'], 'hi': d['ci_high']})}"
                             f" {d['k']}/{d['n']}")
            rows.append(cells)
        L += _table(["시나리오"] + [_thr_txt(cfg, t) for t in cfg["thresholds"]], rows)

    L += ["", f"## {sec}. 파일", "",
          "- `runs.csv`: 실행 하나당 한 줄. 참/거짓은 1/0, 해당 없음은 빈칸(예: 탐지기 OFF의 threshold·detected).",
          "- `summary.csv`, `summary.json`: 조건(시드 제외)마다 비율·신뢰구간·지연·평균. JSON에는 주요 발견도 있다.",
          "- `meta.json`: 설정 원문과 SHA-256, Python·numpy 버전, 코드 해시, 시작 시각, 소요 시간.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- 명령줄

def configure_parser(ap: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """`python -m spoofguard experiment` 하위 명령에도 붙일 수 있도록 인자 정의를 따로 둔다."""
    ap.add_argument("config", help="실험 설정 JSON 파일")
    ap.add_argument("-o", "--out", help="출력 디렉터리 (기본: results/<name>)")
    ap.add_argument("--seeds", type=int, default=None, help="시드 수를 이 값으로 바꾼다(시작 시드는 유지)")
    ap.add_argument("--quiet", action="store_true", help="진행 상황을 출력하지 않는다")
    return ap


def run_from_args(a) -> int:
    try:
        config = load_config(a.config)
        if a.seeds is not None:
            if a.seeds < 1:
                raise ConfigError(f"--seeds는 1 이상이어야 합니다 (받은 값: {a.seeds})")
            s = config["seeds"]
            start = s.get("start", 1) if isinstance(s, dict) else 1
            config["seeds"] = {"start": start, "count": a.seeds}
            validate_config(config)
        outdir = a.out or os.path.join("results", config["name"])
        summary = run_experiment(config, outdir, quiet=a.quiet, config_path=a.config)
    except ConfigError as e:
        print(f"설정 오류: {e}", file=sys.stderr)
        return 2
    except ExperimentError as e:
        print(f"실행 오류: {e}", file=sys.stderr)
        return 1
    if not a.quiet:
        for h in summary["highlights"]:
            print(f"- {h}", file=sys.stderr)
    return 0


def main(argv=None) -> int:
    ap = configure_parser(argparse.ArgumentParser(
        prog="python -m spoofguard.experiments", description="설정 파일대로 실험을 한꺼번에 돌린다"))
    return run_from_args(ap.parse_args(argv))


__all__ = ["ConfigError", "ExperimentError", "load_config", "validate_config", "expand_conditions", "run_experiment",
           "wilson_ci", "config_sha256", "configure_parser", "run_from_args", "main",
           "RUN_COLUMNS", "SUMMARY_COLUMNS"]


if __name__ == "__main__":
    sys.exit(main())
