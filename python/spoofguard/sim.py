"""가상 해역 시뮬레이터.

여러 실행(run)을 numpy 배열로 한꺼번에 계산한다. 리플레이는 실행 2개(탐지기 OFF/ON),
탐지 한계 곡선과 실험은 수천 개를 같은 코드로 돌린다. 브라우저(Pyodide)와 일반 Python 양쪽에서
그대로 동작하도록 numpy 외의 의존성을 두지 않는다.

좌표: x = 동(m), y = 북(m). 침로는 북쪽 기준 시계 방향(도).
"""
from __future__ import annotations

import contextlib
import math

import numpy as np

from . import detectors as _det
from . import ml as _ml
from . import environment as _env
from . import sensor_spoof as _sensor
from .dynamics import ShipDynamics
from .acceleration import (DEFAULT_WINDOW_S, acceleration_series,
                           normalize_acceleration, window_steps)
from .scenarios import ROUTE, SCENARIOS, scenario_targets

try:  # COLREG 판정·회피 모듈은 병렬 작업 중일 수 있어 없으면 끈 채로 돈다.
    from . import avoidance as _avoidance
    from . import colreg as _colreg
except ImportError:  # pragma: no cover
    _avoidance = _colreg = None

SCHEMA = "spoofguard.log/2"
DT = 1.0              # s
# ADR-0003: MTi-30, 유효 잡음 대역폭 0.5 Hz 가정. 편향 사양을 축별 범위로 해석한다.
IMU_NOISE_STD = 0.0004161  # m/s²
IMU_BIAS_MAX = 0.04903     # m/s²
IMU_RNG_STREAM = 9        # 기존 시뮬레이터 난수열(2, 5, 6, 7, 8)과 분리
DURATION = 540        # s, 가상 시나리오의 실행 길이. 탐지기 보정과 ML 학습도 이 길이로 한다
COLLISION_M = 50.0    # 이 거리 안이면 충돌로 판정
DANGER_M = 200.0      # 근접 위험 경계
OWN_SPEED = 6.0       # m/s ≈ 11.7 kn
STOP_TAU = 15.0       # 충돌한 두 선박이 멈출 때까지의 감속 시간상수(s)
# 회피·COLREG 판정의 안전 거리. 시나리오의 계획 통과 거리(250~300 m)보다 작게 둬서, 조류로 실제 통과 거리가
# 이 안에 들어오거나 위조로 항로가 밀릴 때만 회피가 나선다.
D_SAFE = 220.0       # m
T_HORIZON = 300.0    # s, 이보다 먼 위험은 아직 회피하지 않는다(멀리 내다볼수록 침로 오차가 커진다)
COG_BASE = 30        # 스텝, 위치 변화로 대지침로·속력을 추정할 때의 기준 구간(GPS 잡음을 누른다)
MOTION_SIGMA = 0.2   # m/s, 믿는 대지속도 오차. 측정한 DCPA 오차 ÷ TCPA = 0.18~0.23. 회피 시작 게이트의 여유
CONFIRM_S = 10       # s, GPS 튐(최대 8 s)보다 길게 위협이 이어져야 회피를 시작한다
COG_CLIP = 10.0      # m, 한 스텝의 예측 대비 변화를 이 값으로 자른다(GPS 튐·항법 출처 전환이 COG를 30 s 밀지 못하게)

# 탐지기는 detectors.py에 있다. 이 값은 예전 코드(규칙 기반, 임계 35 m)와의 호환용이다.
DETECTOR = {"gain": _det.BASE["gain"], "threshold": _det.LEGACY_THRESHOLD, "hold_steps": _det.BASE["hold_steps"]}
DEFAULT_DETECTOR = "fused"

# 공격 방식. GPS 위치를 옮기는 위조, GPS를 끊는 재밍, AIS에 가짜 선박을 띄우는 AIS 위조(attacks.py에 설명).
SPOOF_TYPES = {
    "drift": "서서히 틀기",
    "jump": "점프",
    "accel": "가속 틀기",
    "sine": "흔들기",
    "stealth": "탐지 회피 틀기",
    "jam": "재밍 (GPS 끊김)",
    "jam_spoof": "재밍 후 위조",
    "ais_ghost": "유령 선박 (AIS 위조)",
    "none": "없음 (자연 교란만)",
}
BASIC_SPOOFS = ("drift", "jump", "none")                          # 모든 시나리오에 미리 계산해 두는 방식
RATE_SPOOFS = ("drift", "accel", "sine", "stealth", "jam_spoof")   # 위조 속도(rate, m/s)를 쓰는 방식
GPS_SPOOFS = ("drift", "jump", "accel", "sine", "stealth", "jam_spoof")   # GPS 위치를 옮기는 방식

# 공격 모양 상수(docs/attacks.md)
ATTACK = {
    "accel_ramp": 120.0,    # 가속 틀기: 이 시간(s)에 걸쳐 끄는 속도를 0에서 rate까지 올린다
    "sine_period": 180.0,   # 흔들기: 왕복 주기(s). 진폭은 rate·주기/π(가장 빠를 때 rate)
    "stealth_score": 0.6,   # 탐지 회피: 탐지 점수가 이보다 낮을 때만 민다(탐지기와 임계값을 아는 공격자)
    "jam_len": 180.0,       # 재밍: GPS가 끊기는 시간(s)
    "jam_gap": 60.0,        # 재밍 후 위조: 끊는 시간(s). 다시 잡힐 때는 그동안 끌었을 만큼 옮겨 놓고 계속 끈다
    "ghost_lead": 180.0,    # 유령 선박: 나타나서 자선과 마주칠 때까지(s)
    "ghost_speed": 6.0,     # 유령 선박 속력(m/s)
    "ghost_offset": 60.0,   # 유령 선박이 항로 좌현 쪽으로 비켜 지나는 거리(m). 정면 조우로 우현 변침을 부른다
}
GHOST_META = {"id": "GHOST", "name": "유령 선박 (AIS 위조)", "source": "spoofed", "mmsi": None, "length": 60.0,
              "fake": True}

# 자연 교란: 기본 조류 + 느린 변동 + 한 번의 조류 변화 구간(시연용 고정 프로필)
NATURAL_EVENT = {"t0": 10.0, "t1": 50.0, "extra": 0.22, "label": "조류 변화"}

# 평가용 무작위 프로필: 시드마다 교란·센서 오차·위조 시작과 방향을 새로 뽑는다(docs/detector-design.md §4.1).
RANDOM_PROFILE = {
    "current_max": 0.5,          # 기본 조류 세기 U(0, 이 값) m/s
    "ou_sigma": (0.008, 0.02),   # 조류 느린 변동
    "events_max": 3,             # 실행(540 s)당 조류 변화 구간 개수 0~이 값
    "event_len": (20.0, 120.0),  # s
    "event_extra": (0.05, 0.35), # m/s
    "gps_sigma": (1.5, 4.0),     # m
    "glitch_rate": 1.0,          # 실행(540 s)당 평균 GPS 튐(다중 경로) 횟수
    "glitch_len": (2, 8),        # s
    "glitch_mag": (10.0, 40.0),  # m
    "gyro_bias": 1.0,            # 도, U(-이 값, 이 값)
    "gyro_noise": 0.3,           # 도, 자이로 백색 잡음 표준편차
    "gyro_drift": 0.0,           # 도/s^0.5, 자이로 랜덤 워크 표준편차. 0이면 랜덤 워크 없음
    "log_scale": 0.03,           # 속력계 눈금 오차 U(-이 값, 이 값)
    "log_noise": 0.05,           # m/s, 속력계 백색 잡음 표준편차
    "spoof_t0": (60.0, 240.0),   # 위조 시작 s
    "wind_max": 14.0,            # 평균 풍속 U(0, 이 값) m/s, 방향은 아무 쪽
    "gust": (0.5, 2.5),          # 돌풍 세기(m/s)
    "field_scale": (0.3, 1.3),   # 해도 조류장(창조류·소용돌이) 세기 배율
    # 수로 조류 바뀜: 좁은 수로처럼 조류가 몇 분 사이 새 값으로 바뀌고 그대로 이어진다. 이 프로필에서는 끈다(shift_prob 0).
    # 켜진 시드는 540 s당 평균 U(shift_rate)번 바뀐다. 새 값은 기본 조류에 더하는 크기 U(0, shift_level) m/s,
    # 방향 무작위이고, 앞 값에서 shift_ramp s 동안 매끄럽게 옮겨 간다.
    "shift_prob": 0.0,
    "shift_rate": (0.5, 1.5),
    "shift_level": 0.8,
    "shift_ramp": (30.0, 150.0),
}
# 좁은 수로 프로필: 평가용 무작위 교란에 수로 조류 바뀜을 시드 절반에서 켠다. 값은 실측 항해 기록(오스카 다이슨호,
# 캐나다 내항로)의 3분 겉보기 조류 변화 분포에 맞췄다(docs/real-data.md §7, docs/detector-design.md §12).
# 보정값은 detector_params.json의 profiles.channel에 따로 둔다(calibrate --profile channel).
CHANNEL_PROFILE = {**RANDOM_PROFILE, "shift_prob": 0.5}
PROFILES = {"fixed": "시연용 고정 교란", "random": "평가용 무작위 교란", "channel": "좁은 수로 교란(무작위 + 수로 조류 바뀜)"}
PROFILE_VALUES = {"random": RANDOM_PROFILE, "channel": CHANNEL_PROFILE}


@contextlib.contextmanager
def profile_overrides(profile, **values):
    """무작위 교란 프로필(random, channel)의 값을 잠시 바꾼다. 민감도 분석(tools/sensitivity.py)이 쓴다.

    없는 키는 KeyError다. with 블록 안에서 만든 잡음(make_noise)만 바뀐 값을 쓰고, 블록을 나가면 원래 값으로 돌아간다.
    값의 범위만 바꾸면 시드마다 뽑는 난수 개수가 같아서, 같은 시드의 다른 교란은 그대로다.
    """
    rp = PROFILE_VALUES[profile]
    unknown = sorted(set(values) - set(rp))
    if unknown:
        raise KeyError(f"교란 프로필에 없는 값: {', '.join(unknown)}")
    old = {k: rp[k] for k in values}
    rp.update(values)
    try:
        yield rp
    finally:
        rp.update(old)


def run_steps(scenario):
    """시나리오의 평가 스텝 수. 실제 해역은 "duration"까지 돌리고, 항로 끝에 닿은 실행은 그때 끝난다."""
    return int(round(SCENARIOS[scenario].get("duration", DURATION) / DT))


def _wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


def _unit(hdg_deg):
    h = np.radians(hdg_deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def _route_frame(route=ROUTE):
    (ax, ay), (bx, by) = route
    length = math.hypot(bx - ax, by - ay)
    d = np.array([(bx - ax) / length, (by - ay) / length])
    return {
        "origin": np.array([ax, ay]),
        "forward": d,
        "length": length,
        "right": np.array([d[1], -d[0]]),  # 우현 쪽 법선
        "bearing": math.degrees(math.atan2(d[0], d[1])) % 360.0,
    }


def _hull_part(rel_bearing):
    """선수 기준 상대 방위(도)로 부딪힌 부위를 고른다."""
    b = rel_bearing % 360.0
    if b < 30 or b >= 330:
        return "선수"
    if b < 150:
        return "우현"
    if b < 210:
        return "선미"
    return "좌현"


HAZARD_LOOK = 250.0     # m, 지형 회피가 내다보는 거리
HAZARD_MARGIN = 180.0   # m, 내다본 곳이 위험물에서 이만큼 떨어져 있어야 한다
_HAZARD_TURNS = np.array([0.0, 15.0, -15.0, 30.0, -30.0, 45.0, -45.0, 60.0, -60.0])  # 우현 먼저


def _hazard_avoid(nav, hdg_cmd, enabled, chart):
    """믿는 위치(nav)에서 명령 침로로 HAZARD_LOOK m 앞이 위험물에 HAZARD_MARGIN m보다 가까우면
    그만큼 떨어지는 가장 작은 변침을 고른다. 돌려줌: 새 침로 명령, 비키는 위험물 번호(-1 = 없음)."""
    r = hdg_cmd.size
    out, which = hdg_cmd.copy(), np.full(r, -1)
    d_now, _ = chart.hazard_lookup(nav[:, 0], nav[:, 1])
    idx = np.nonzero(enabled & (d_now < HAZARD_LOOK + HAZARD_MARGIN))[0]   # 위험물 근처인 실행만 따진다
    if idx.size == 0:
        return out, which
    cand = hdg_cmd[idx, None] + _HAZARD_TURNS[None, :]
    rad = np.radians(cand)
    ax = nav[idx, 0, None] + HAZARD_LOOK * np.sin(rad)
    ay = nav[idx, 1, None] + HAZARD_LOOK * np.cos(rad)
    d, k = chart.hazard_lookup(ax, ay)
    ok = d >= HAZARD_MARGIN
    first = np.where(ok.any(axis=1), ok.argmax(axis=1), d.argmax(axis=1))
    out[idx] = cand[np.arange(idx.size), first]
    turned = first != 0
    which[idx[turned]] = k[np.arange(idx.size), 0][turned]
    return out, which


def _imu_settings(imu):
    """IMU 설정을 검사한다. None 또는 enabled=False면 기존 동작을 그대로 쓴다."""
    if imu is None:
        return None
    if not isinstance(imu, dict) or set(imu) - {"enabled", "noise_std", "bias_max", "window_s"}:
        raise ValueError("IMU 설정은 enabled, noise_std, bias_max, window_s만 허용합니다")
    enabled = imu.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("IMU enabled는 bool이어야 합니다")
    cfg = {"enabled": enabled}
    for key, default in (("noise_std", IMU_NOISE_STD), ("bias_max", IMU_BIAS_MAX)):
        value = imu.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"IMU {key}는 0 이상의 유한한 수여야 합니다")
        try:
            value = float(value)
        except OverflowError as exc:
            raise ValueError(f"IMU {key}가 너무 큽니다") from exc
        if not math.isfinite(value) or value < 0.0:
            raise ValueError(f"IMU {key}는 0 이상의 유한한 수여야 합니다")
        cfg[key] = value
    cfg["window_s"] = imu.get("window_s", DEFAULT_WINDOW_S)
    window_steps(cfg["window_s"], DT)
    cfg["window_s"] = float(cfg["window_s"])
    return cfg if enabled else None


def _imu_errors(seeds, n_steps, cfg):
    """시드별 두 축의 고정 편향과 매 스텝 독립 정규 잡음(m/s²)."""
    errors = np.empty((len(seeds), n_steps + 1, 2))
    for k, seed in enumerate(seeds):
        rng = np.random.default_rng([seed, IMU_RNG_STREAM])
        # 편향은 선수·우현 방향마다 한 번만 뽑고 같은 실행에서 고정한다.
        bias = rng.uniform(-1.0, 1.0, size=2) * cfg["bias_max"]
        errors[k] = rng.standard_normal((n_steps + 1, 2)) * cfg["noise_std"] + bias
    if not np.isfinite(errors).all():
        raise ValueError("IMU 잡음 또는 편향이 너무 커 유한한 오차를 만들 수 없습니다")
    return errors


def _body_acceleration(velocity, previous_velocity, heading, dt):
    """동·북 대지 속도 벡터의 변화율을 선수·우현 방향으로 변환한다."""
    if previous_velocity is None:
        return np.full_like(velocity, np.nan, dtype=float)
    acceleration = (velocity - previous_velocity) / dt
    forward = _unit(heading)
    right = np.stack([forward[:, 1], -forward[:, 0]], axis=1)
    return np.stack([(acceleration * forward).sum(axis=1),
                     (acceleration * right).sum(axis=1)], axis=1)


def make_noise(seeds, n_steps, profile="fixed", imu=None):
    """기존 센서 오차를 생성하고, 선택적으로 독립적인 가상 IMU 오차를 추가한다."""
    cfg = _imu_settings(imu)
    seeds = list(seeds)
    out = _make_noise_base(seeds, n_steps, profile)
    if cfg is not None:
        out["imu_config"] = cfg
        out["imu_error"] = _imu_errors(seeds, n_steps, cfg)
    return out


def _make_noise_base(seeds, n_steps, profile="fixed"):
    """시드별 잡음을 미리 만든다. 같은 시드의 실행은 OFF/ON, 위조 속도와 상관없이 같은 잡음을 쓴다.

    반환 배열의 모양은 [시드, 스텝, ...]. profile="random"이면 교란·센서 오차·위조 시작과 방향도 시드마다 뽑는다.
    profile="channel"은 같은 시드의 "random"에 수로 조류 바뀜만 더한다(다른 교란은 같다).
    """
    if profile in ("random", "channel"):
        return _make_noise_random(seeds, n_steps, profile)
    seeds = list(seeds)
    s, n = len(seeds), n_steps + 1
    theta = np.empty(s)
    g = np.empty((s, n, 8))
    for k, seed in enumerate(seeds):
        rng = np.random.default_rng(seed)
        theta[k] = rng.uniform(0.0, 2.0 * math.pi)
        g[k] = rng.standard_normal((n, 8))

    base = 0.2 * np.stack([np.sin(theta), np.cos(theta)], axis=1)
    event_dir = np.stack([np.sin(theta + math.pi / 2), np.cos(theta + math.pi / 2)], axis=1)
    t = np.arange(n) * DT
    ev = NATURAL_EVENT
    w = np.where((t >= ev["t0"]) & (t <= ev["t1"]),
                 np.sin(math.pi * (t - ev["t0"]) / (ev["t1"] - ev["t0"])) ** 2, 0.0)

    ou = np.zeros((s, 2))
    bias = np.zeros((s, 2))
    current = np.empty((s, n, 2))
    gps = np.empty((s, n, 2))
    for i in range(n):
        ou = ou - (ou / 60.0) * DT + 0.01 * math.sqrt(DT) * g[:, i, 0:2]
        current[:, i] = base + ou + w[i] * ev["extra"] * event_dir
        bias = 0.995 * bias + 0.15 * g[:, i, 2:4]
        gps[:, i] = bias + 2.5 * g[:, i, 4:6]
    natural = [{"t0": ev["t0"], "t1": ev["t1"], "label": ev["label"]}]
    wind = _env.WIND
    return {
        "profile": "fixed",
        "current": current,
        "gps": gps,
        "hdg": 0.3 * g[:, :, 6],
        "spd": 0.05 * g[:, :, 7],
        "natural": [natural for _ in seeds],
        "field_scale": np.ones(s),
        "wind": _env.wind_noise(seeds, n_steps, DT, wind["speed"], wind["from"], wind["gust"],
                                [np.random.default_rng([seed, 5]) for seed in seeds]),
        "wind_mean": [dict(wind) for _ in seeds],
    }


def _channel_shifts(seed, t, dur, density, out, rp):
    """수로 조류 바뀜(프로필의 shift_*)을 out([스텝, 2])에 더하고 표시용 구간 목록을 돌려준다.

    난수열을 따로 둬([seed, 7]) 다른 교란은 바뀌지 않는다. 처음 값은 0이고, 바뀔 때마다 새 값
    (크기 U(0, shift_level), 방향 무작위)으로 shift_ramp s 동안 sin² 모양으로 옮겨 가서 다음 바뀜까지 유지한다.
    """
    rng = np.random.default_rng([seed, 7])
    if rng.uniform() >= rp["shift_prob"]:
        return []
    count = rng.poisson(rng.uniform(*rp["shift_rate"]) * density)
    times = np.sort(rng.uniform(0.0, dur, size=count))
    level = np.zeros(2)
    marks = []
    for t0 in times:
        mag, ang = rng.uniform(0.0, rp["shift_level"]), rng.uniform(0.0, 2.0 * math.pi)
        new = mag * np.array([math.sin(ang), math.cos(ang)])
        ramp = rng.uniform(*rp["shift_ramp"])
        w = np.clip((t - t0) / ramp, 0.0, 1.0)
        out += (np.sin(0.5 * math.pi * w) ** 2)[:, None] * (new - level)
        level = new
        marks.append({"t0": round(float(t0), 1), "t1": round(float(min(dur, t0 + ramp)), 1), "label": "수로 조류 바뀜"})
    return marks


def _make_noise_random(seeds, n_steps, profile="random"):
    seeds = list(seeds)
    rp = CHANNEL_PROFILE if profile == "channel" else RANDOM_PROFILE
    s, n = len(seeds), n_steps + 1
    t = np.arange(n) * DT
    dur = n_steps * DT
    density = dur / DURATION                            # 교란 횟수는 540 s 기준이라 실행 길이에 맞춘다
    g = np.empty((s, n, 8))
    base = np.empty((s, 2))
    ou_sigma = np.empty(s)
    events_sum = np.zeros((s, n, 2))
    glitch = np.zeros((s, n, 2))
    gps_sigma = np.empty(s)
    gyro_bias = np.empty(s)
    gyro_walk = np.zeros((s, n))
    log_err = np.empty(s)
    spoof_t0 = np.empty(s)
    spoof_ang = np.empty(s)
    wind_speed, wind_from, gusts, field_scale = np.empty(s), np.empty(s), np.empty(s), np.empty(s)
    shift_sum = np.zeros((s, n, 2))
    natural = []
    for k, seed in enumerate(seeds):
        marks = _channel_shifts(seed, t, dur, density, shift_sum[k], rp)
        env_rng = np.random.default_rng([seed, 6])      # 바람·조류장(따로 둬 다른 교란 난수열을 건드리지 않는다)
        wind_speed[k] = env_rng.uniform(0.0, rp["wind_max"])
        wind_from[k] = env_rng.uniform(0.0, 360.0)
        gusts[k] = env_rng.uniform(*rp["gust"])
        field_scale[k] = env_rng.uniform(*rp["field_scale"])
        rng = np.random.default_rng([seed, 2])          # 고정 프로필과 다른 난수열
        g[k] = rng.standard_normal((n, 8))
        th = rng.uniform(0.0, 2.0 * math.pi)
        base[k] = rng.uniform(0.0, rp["current_max"]) * np.array([math.sin(th), math.cos(th)])
        ou_sigma[k] = rng.uniform(*rp["ou_sigma"])
        for _ in range(rng.integers(0, int(round(rp["events_max"] * density)) + 1)):
            t0 = rng.uniform(0.0, dur - 20.0)
            length = rng.uniform(*rp["event_len"])
            ang = rng.uniform(0.0, 2.0 * math.pi)
            w = np.where((t >= t0) & (t <= t0 + length), np.sin(math.pi * (t - t0) / length) ** 2, 0.0)
            events_sum[k] += (rng.uniform(*rp["event_extra"]) * w)[:, None] * np.array([math.sin(ang), math.cos(ang)])
            marks.append({"t0": round(t0, 1), "t1": round(min(dur, t0 + length), 1), "label": "조류 변화"})
        for _ in range(rng.poisson(rp["glitch_rate"] * density)):
            t0 = int(rng.uniform(0.0, dur - 10.0))
            length = int(rng.integers(rp["glitch_len"][0], rp["glitch_len"][1] + 1))
            ang = rng.uniform(0.0, 2.0 * math.pi)
            glitch[k, t0:t0 + length] += rng.uniform(*rp["glitch_mag"]) * np.array([math.sin(ang), math.cos(ang)])
            marks.append({"t0": float(t0), "t1": float(t0 + length), "label": "GPS 튐"})
        gps_sigma[k] = rng.uniform(*rp["gps_sigma"])
        gyro_bias[k] = rng.uniform(-rp["gyro_bias"], rp["gyro_bias"])
        if rp["gyro_drift"] > 0.0:
            drift_rng = np.random.default_rng([seed, 8])   # 새 난수열. 2, 5, 6, 7은 이미 쓰고 있어서 겹치지 않게 8
            gyro_walk[k] = np.cumsum(rp["gyro_drift"] * math.sqrt(DT) * drift_rng.standard_normal(n))
        log_err[k] = rng.uniform(-rp["log_scale"], rp["log_scale"])
        spoof_t0[k] = rng.uniform(*rp["spoof_t0"])
        spoof_ang[k] = rng.uniform(0.0, 2.0 * math.pi)
        natural.append(sorted(marks, key=lambda m: m["t0"]))

    ou = np.zeros((s, 2))
    bias = np.zeros((s, 2))
    current = np.empty((s, n, 2))
    gps = np.empty((s, n, 2))
    for i in range(n):
        ou = ou - (ou / 60.0) * DT + ou_sigma[:, None] * math.sqrt(DT) * g[:, i, 0:2]
        current[:, i] = base + ou + events_sum[:, i] + shift_sum[:, i]
        bias = 0.995 * bias + 0.15 * g[:, i, 2:4]
        gps[:, i] = bias + gps_sigma[:, None] * g[:, i, 4:6] + glitch[:, i]
    return {
        "profile": profile,
        "current": current,
        "gps": gps,
        "hdg": gyro_bias[:, None] + gyro_walk + rp["gyro_noise"] * g[:, :, 6],
        "spd": OWN_SPEED * log_err[:, None] + rp["log_noise"] * g[:, :, 7],
        "spoof_t0": np.round(spoof_t0),
        "spoof_ang": spoof_ang,
        "natural": natural,
        "field_scale": field_scale,
        # 돌풍 세기가 시드마다 달라 시드별로 만든다
        "wind": np.concatenate([_env.wind_noise([sd], n_steps, DT, wind_speed[k], wind_from[k], gusts[k],
                                                [np.random.default_rng([sd, 5])]) for k, sd in enumerate(seeds)]),
        "wind_mean": [{"speed": round(float(wind_speed[k]), 1), "from": round(float(wind_from[k]), 1),
                       "gust": round(float(gusts[k]), 2)} for k in range(s)],
    }


def _ghost_track(route, start, n):
    """유령 선박 항적(실행마다): 자선이 계획대로 갔을 때 start + ghost_lead에 마주치도록 정면에서 온다."""
    fr = _route_frame(route)
    u = _unit(fr["bearing"])
    t = np.arange(n + 1) * DT
    t_meet = start + ATTACK["ghost_lead"]
    meet = np.asarray(route[0], dtype=float) + (OWN_SPEED * t_meet)[:, None] * u - ATTACK["ghost_offset"] * fr["right"]
    dt = t[None, :] - t_meet[:, None]
    v = ATTACK["ghost_speed"]
    x = meet[:, 0, None] - u[0] * v * dt
    y = meet[:, 1, None] - u[1] * v * dt
    return x, y, (fr["bearing"] + 180.0) % 360.0, t[None, :] >= start[:, None]


def _spoof_t0(sc, noise, seed_idx):
    """실행마다의 위조 시작 시각(s). 고정 프로필은 시나리오 값, 무작위 프로필은 시드마다 뽑은 값."""
    return noise["spoof_t0"][seed_idx] if "spoof_t0" in noise else np.full(len(seed_idx), float(sc["spoof_start"]))


def run_batch(scenario, spoof_type, rates, seed_idx, detector_on, noise,
              threshold=None, avoidance=False, record=False, detector=DEFAULT_DETECTOR, cusum_h=None,
              features=False, stat_split=False, sensor_spoof=None, imu_baseline=None):
    """실행 여러 개를 한꺼번에 계산한다.

    rates, seed_idx, detector_on, threshold, avoidance, detector, cusum_h는 실행마다 값을 하나씩 갖는
    1차원 배열(또는 스칼라). detector는 내장 탐지기(detectors.TYPES) 또는 등록된 플러그인 이름(plugins.py),
    threshold는 규칙 임계값(m, 플러그인이면 그 플러그인의 임계값),
    cusum_h는 CUSUM 경보 기준이며 None·nan이면 보정값(detector_params.json)을 쓴다.
    seed_idx는 noise의 첫 번째 축 인덱스다. 실행 길이는 noise의 스텝 수로 정해진다(run_steps).
    record=True면 매 스텝의 상태와 실행별 사건 목록도 돌려준다.
    IMU가 켜지면 record=False에서도 선택 센서 시계열(imu_series)을 반환한다.
    imu_baseline은 별도 정상 실행에서 구한 기준값이다. IMU를 켠 경우에만 정규화한다.
    features=True면 ML 탐지기 특징(실행, 스텝, 특징)도 돌려준다(ml.py의 데이터셋용).
    stat_split=True면 탐지 통계의 최댓값을 위조 시작 앞과 뒤로 나눠 "stat_pre", "stat_post"로 돌려준다(Detector.set_split).
    sensor_spoof는 자이로와 속력계 위조 설정이다(형식은 sensor_spoof.py). None이면 위조하지 않는다. 모든 실행에 똑같이 넣는다.

    배가 항로 끝을 지나면(참 위치 기준) 그 실행의 평가가 끝난다. 배는 멈추고, 그 뒤의 거리·충돌·좌초·경보는 세지 않는다.
    """
    sc = SCENARIOS[scenario]
    route = sc.get("route", ROUTE)
    chart = _env.get_chart(sc.get("chart"))
    fr = _route_frame(route)
    origin, right, bearing = fr["origin"], fr["right"], fr["bearing"]
    forward, route_len = fr["forward"], fr["length"]
    seed_idx = np.atleast_1d(np.asarray(seed_idx, dtype=int))
    r = seed_idx.size
    rows = np.arange(r)
    rates = np.broadcast_to(np.asarray(rates, dtype=float), (r,))
    det_on = np.broadcast_to(np.asarray(detector_on, dtype=bool), (r,))
    avoid_on = np.broadcast_to(np.asarray(avoidance, dtype=bool), (r,))
    n = noise["current"].shape[1] - 1

    trk = scenario_targets(scenario, DT, n * DT)
    nt = len(trk["meta"])
    aim = trk["aim"]
    cap = aim["cap"]
    # 위조 시작과 방향: 고정 프로필은 시나리오 값(옆으로 끌거나 항로 앞뒤로 민다), 무작위 프로필은 시드마다 뽑은 값.
    start = _spoof_t0(sc, noise, seed_idx)
    sdir = (_unit(np.degrees(noise["spoof_ang"][seed_idx])) if "spoof_ang" in noise
            else np.tile(aim.get("along", 0.0) * _unit(bearing) - aim["side"] * right, (r, 1)))
    stealth_mag = np.zeros(r)
    # AIS 위조: 자선의 AIS 화면(회피가 보는 타선 목록)에만 있는 유령 선박을 하나 덧붙인다
    ghost = spoof_type == "ais_ghost"
    if ghost:
        g_x, g_y, g_hdg, g_valid = _ghost_track(route, start, n)
    nt_all = nt + 1 if ghost else nt
    # 자이로와 속력계 위조. spoof_start는 GPS나 AIS 위조의 시작이고, 센서 위조의 시작은 sensor_spoof_start로 따로 돌려준다
    sensor_spoof = _sensor.normalize(sensor_spoof, duration=n * DT)
    spoof_start = np.where(spoof_type == "none", np.nan, start)
    sensor_start = np.full(r, np.nan) if sensor_spoof is None else _sensor.first_start(sensor_spoof, start)

    p = np.tile(np.array(route[0], dtype=float), (r, 1))
    ship = ShipDynamics(r, bearing, {"u_cmd": OWN_SPEED})
    hdg, speed = ship.hdg, ship.u
    water_vel = speed[:, None] * _unit(hdg)
    vel_meas = np.zeros((r, 2))
    field_scale = np.asarray(noise.get("field_scale", np.ones(len(noise["current"]))))[seed_idx]
    ground_t = np.full(r, np.nan)
    ground_hazard = np.full(r, -1)
    min_hazard = np.full(r, np.inf)
    min_hazard_t = np.zeros(r)
    min_hazard_id = np.full(r, -1)
    hz_prev = np.full(r, -1)
    # 임계값: 해역별로 다시 보정한 실제 해역은 그 값, 아니면 가상 시나리오 보정값(detectors.params_for)
    det = _det.Detector(r, detector, det_on, threshold, cusum_h, params=_det.params_for(scenario, profile=noise.get("profile")), dt=DT,
                        features=features, scenario=scenario)
    if stat_split:
        det.set_split(np.fmin(spoof_start, sensor_start))   # 둘 다 켜면 먼저 시작한 쪽
    feat_rec = [] if features else None
    collision_t = np.full(r, np.nan)
    collision_target = np.full(r, -1)
    min_range = np.full(r, np.inf)
    min_range_t = np.zeros(r)
    min_range_target = np.full(r, -1)
    max_xte = np.zeros(r)
    avoid_active_s = np.zeros(r)
    arrive_t = np.full(r, np.nan)
    arrived = np.zeros(r, dtype=bool)
    spoof_offset = np.zeros(r)

    # 충돌한 타선은 그 실행에서만 항적을 벗어나 감속·표류한다.
    tgt_free = np.zeros((r, nt), dtype=bool)
    free_pos = np.zeros((r, nt, 2))
    free_vel = np.zeros((r, nt, 2))
    decay = math.exp(-DT / STOP_TAU)

    use_avoid = _avoidance is not None and bool(avoid_on.any())
    av = _avoidance.Avoidance(r, nt_all, {"d_safe": D_SAFE, "t_horizon": T_HORIZON, "motion_sigma": MOTION_SIGMA,
                                          "confirm_s": CONFIRM_S}) if use_avoid else None
    mon = _colreg.ColregMonitor(r, nt, {"d_safe": D_SAFE}, record_events=record) if _colreg is not None else None
    # 회피는 레이더처럼 자선이 믿는 위치의 변화로 대지침로·속력을 잡는다(위조되면 이것도 틀린다).
    nav_hist = []
    route_vel = np.tile(OWN_SPEED * _unit(bearing), (r, 1))
    vel_meas_or_route = lambda: vel_meas if np.any(vel_meas) else route_vel
    events = [[] for _ in range(r)] if record else None
    prev_active = np.zeros(r, dtype=bool)
    prev_target = np.full(r, -1)
    rec = {k: [] for k in ("own", "hdg", "sog", "gps", "est", "tgt_pos", "tgt_hdg", "tgt_sog", "tgt_valid",
                           "residual", "score", "rule_score", "cusum_score", "ml_score", "alarm", "nav_dr",
                           "avoid_active", "avoid_target", "cmd_hdg", "hz_avoid",
                           "encounter", "range", "near", "xte", "after",
                           "rudder", "rot", "cur", "wind", "hz_d", "hz_k", "gps_ok")} if record else None
    gps_lost_s = np.zeros(r)
    # IMU가 켜진 경우에만 필요한 4개 시계열을 따로 기록한다.
    # record=False인 대량 실험에서도 전체 리플레이 프레임을 만들지 않는다.
    imu_error = noise.get("imu_error")
    prev_imu_vel = None
    imu_vel = None
    if imu_error is not None:
        imu_trace = {
            "imu_acc": np.empty((n + 1, r, 2)),
            "imu_heading": np.empty((n + 1, r)),
            "gps": np.empty((n + 1, r, 2)),
            "gps_ok": np.empty((n + 1, r), dtype=bool),
        }
        imu_heading = ship.hdg + noise["hdg"][seed_idx, 0]

    for i in range(n + 1):
        t = i * DT
        hdg, speed = ship.hdg, ship.u
        # 조류 = 시드별 교란 + 해도 조류장(위치마다 다름), 바람 = 평균 + 돌풍
        cur = noise["current"][seed_idx, i] + chart.current_lookup(p[:, 0], p[:, 1], field_scale)
        wind = noise["wind"][seed_idx, i] if "wind" in noise else np.zeros((r, 2))

        # 타선: 항적 배열에서 읽고, 충돌한 타선만 실행별 상태로 바꾼다.
        base_pos = np.stack([trk["x"][:, i], trk["y"][:, i]], axis=1)
        base_hdg = trk["hdg"][:, i]
        base_cog = trk["cog"][:, i]
        base_vel = trk["sog"][:, i][:, None] * _unit(base_cog)
        tgt_pos = np.where(tgt_free[..., None], free_pos, base_pos[None])
        tgt_vel = np.where(tgt_free[..., None], free_vel, base_vel[None])
        tgt_hdg = np.broadcast_to(base_hdg, (r, nt))
        tgt_cog = np.broadcast_to(base_cog, (r, nt))
        tgt_valid = np.broadcast_to(trk["valid"][:, i], (r, nt)) | tgt_free
        # 회피가 보는 타선(AIS 화면) = 실제 타선 + 유령 선박. 충돌·근접·COLREG 판정은 실제 타선만 본다.
        if ghost:
            a_pos = np.concatenate([tgt_pos, np.stack([g_x[:, i], g_y[:, i]], axis=1)[:, None]], axis=1)
            a_vel = np.concatenate([tgt_vel, np.tile(ATTACK["ghost_speed"] * _unit(g_hdg), (r, 1))[:, None]], axis=1)
            a_hdg = np.concatenate([tgt_hdg, np.full((r, 1), g_hdg)], axis=1)
            a_valid = np.concatenate([tgt_valid, g_valid[:, i, None]], axis=1)
        else:
            a_pos, a_vel, a_hdg, a_valid = tgt_pos, tgt_vel, tgt_hdg, tgt_valid

        # 공격: GPS 위치를 정해진 방향으로 밀거나(위조) GPS를 끊는다(재밍).
        tau = t - start
        active_spoof = tau >= 0
        gps_ok = np.ones(r, dtype=bool)
        if spoof_type == "jump":
            mag = np.where(active_spoof, cap, 0.0)
        elif spoof_type in ("drift", "jam_spoof"):
            mag = np.where(active_spoof, np.minimum(cap, rates * tau), 0.0)
            if spoof_type == "jam_spoof":
                gps_ok = ~(active_spoof & (tau < ATTACK["jam_gap"]))
        elif spoof_type == "accel":
            ramp = ATTACK["accel_ramp"]
            m = np.where(tau < ramp, rates * tau ** 2 / (2.0 * ramp), rates * (tau - ramp / 2.0))
            mag = np.where(active_spoof, np.minimum(cap, m), 0.0)
        elif spoof_type == "sine":
            period = ATTACK["sine_period"]
            amp = np.minimum(cap, rates * period / math.pi)
            mag = np.where(active_spoof, amp * (1.0 - np.cos(2.0 * math.pi * tau / period)) / 2.0, 0.0)
        elif spoof_type == "stealth":
            # 탐지 점수(1이면 경보)가 낮을 때만 민다. 탐지기의 종류와 임계값을 아는 공격자.
            push = active_spoof & (det.score < ATTACK["stealth_score"])
            stealth_mag = np.minimum(cap, stealth_mag + np.where(push, rates * DT, 0.0))
            mag = stealth_mag
        else:   # none, jam, ais_ghost: GPS 위치는 옮기지 않는다
            mag = np.zeros(r)
            if spoof_type == "jam":
                gps_ok = ~(active_spoof & (tau < ATTACK["jam_len"]))
        spoof_offset = np.where(arrived, spoof_offset, mag)
        gps = p + noise["gps"][seed_idx, i] + mag[:, None] * sdir
        gps = np.where(gps_ok[:, None], gps, np.nan)
        gps_lost_s += ~gps_ok * DT

        # 탐지기: 추측항법 예측과 GPS 비교(detectors.py). 경보 뒤에는, 또 GPS가 끊긴 동안에는 추측항법으로 항해한다.
        det.stopped = arrived
        est = det.update(t, gps, vel_meas)
        if features:
            feat_rec.append(det.x.astype(np.float32))
        nav_dr = det.alarmed | ~gps_ok
        gps = np.where(gps_ok[:, None], gps, est)
        nav = np.where(nav_dr[:, None], est, gps)
        # 기준 구간이 다 차기 전에는 속력계·자이로 값을 쓴다(짧은 구간의 GPS 차분은 잡음이 크다).
        cog_pos = nav if i == 0 else cog_pos + cog_vel * DT + np.clip(nav - nav_prev - cog_vel * DT, -COG_CLIP, COG_CLIP)
        nav_prev = nav
        cog_vel = (cog_pos - nav_hist[0]) / (len(nav_hist) * DT) if len(nav_hist) >= COG_BASE else vel_meas_or_route()
        nav_hist.append(cog_pos)
        if len(nav_hist) > COG_BASE:
            nav_hist.pop(0)

        # 거리(가장 가까운 유효 타선)와 충돌
        d = tgt_pos - p[:, None, :]
        rng_all = np.where(tgt_valid, np.hypot(d[..., 0], d[..., 1]), np.inf)
        near = np.argmin(rng_all, axis=1)
        rng_ = rng_all[rows, near]
        xte = (p - origin) @ right
        closer = (rng_ < min_range) & ~arrived
        min_range = np.where(closer, rng_, min_range)
        min_range_t = np.where(closer, t, min_range_t)
        min_range_target = np.where(closer, near, min_range_target)
        max_xte = np.maximum(max_xte, np.where(arrived, 0.0, np.abs(xte)))
        own_vel = water_vel + cur
        hit = np.isnan(collision_t) & (rng_ < COLLISION_M) & ~arrived
        if hit.any():
            hr, hk = np.nonzero(hit)[0], near[hit]
            collision_t[hr] = t
            collision_target[hr] = hk
            tgt_free[hr, hk] = True
            free_pos[hr, hk] = tgt_pos[hr, hk]
            free_vel[hr, hk] = tgt_vel[hr, hk]
            if record:
                for rr, kk in zip(hr, hk):
                    dx, dy = tgt_pos[rr, kk] - p[rr]
                    to_tgt = math.degrees(math.atan2(dx, dy))
                    rel = own_vel[rr] - tgt_vel[rr, kk]
                    events[rr].append({
                        "t": t, "type": "collision", "targetIndex": int(kk),
                        "x": float((p[rr, 0] + tgt_pos[rr, kk, 0]) / 2), "y": float((p[rr, 1] + tgt_pos[rr, kk, 1]) / 2),
                        "relSpeed": float(np.hypot(*rel)),
                        "impactAngle": float((to_tgt - hdg[rr]) % 360.0),
                        "ownPart": _hull_part(to_tgt - hdg[rr]),
                        "targetPart": _hull_part(to_tgt + 180.0 - tgt_hdg[rr, kk]),
                    })
        collided = ~np.isnan(collision_t)

        # 지형·장애물: 가장 가까운 위험물 거리, 좌초(흘수보다 얕거나 장애물 안)
        hz_d, hz_k = chart.hazard_lookup(p[:, 0], p[:, 1])
        closer_h = (hz_d < min_hazard) & ~arrived
        min_hazard = np.where(closer_h, hz_d, min_hazard)
        min_hazard_t = np.where(closer_h, t, min_hazard_t)
        min_hazard_id = np.where(closer_h, hz_k, min_hazard_id)
        aground_new = np.isnan(ground_t) & ~collided & (hz_d < 0) & ~arrived
        if aground_new.any():
            ground_t = np.where(aground_new, t, ground_t)
            ground_hazard = np.where(aground_new, hz_k, ground_hazard)
            if record:
                dep = chart.depth_lookup(p[:, 0], p[:, 1])
                for rr in np.nonzero(aground_new)[0]:
                    events[rr].append({"t": t, "type": "grounding", "hazardIndex": int(hz_k[rr]),
                                       "x": float(p[rr, 0]), "y": float(p[rr, 1]), "depth": float(dep[rr]),
                                       "sog": float(np.hypot(*own_vel[rr]))})
        aground = ~np.isnan(ground_t)
        after = collided | aground
        reached = ~arrived & ~after & ((p - origin) @ forward >= route_len)
        arrive_t = np.where(reached, t, arrive_t)
        arrived = arrived | reached
        ended = after | arrived

        # COLREG 판정은 참 위치로 한다(충돌·좌초·도착 뒤에는 멈춤).
        if mon is not None:
            mon.update(t, p, hdg, own_vel, tgt_pos, tgt_cog, tgt_vel, tgt_valid & ~ended[:, None])

        # 자동항법: 항로 추종(LOS) + 회피. 둘 다 자선이 '믿는' 위치(GPS 또는 추측항법)를 쓴다.
        e = (nav - origin) @ right
        route_cmd = bearing + np.degrees(np.arctan2(-e, 300.0))
        if av is not None:
            cog = np.degrees(np.arctan2(cog_vel[:, 0], cog_vel[:, 1])) % 360.0
            sog = np.hypot(cog_vel[:, 0], cog_vel[:, 1])
            hdg_cmd, active, a_target, _ = av.command(t, nav, cog, sog, route_cmd, a_pos, a_vel,
                                                      a_valid, avoid_on & ~ended)
            active = np.asarray(active, dtype=bool) & ~ended
            a_target = np.where(active, a_target, -1)
        else:
            hdg_cmd, active, a_target = route_cmd, np.zeros(r, dtype=bool), np.full(r, -1)
        # 지형 회피: 믿는 위치에서 앞을 내다봐 위험물에 가까워지면 비키는 침로를 고른다(위조되면 속는다).
        hdg_cmd, hz_avoid = _hazard_avoid(nav, np.asarray(hdg_cmd, dtype=float), avoid_on & ~ended, chart)
        avoid_active_s += (active | (hz_avoid >= 0)) * DT

        if imu_error is not None:
            # 실제 위치 적분에 쓴 대지 속도. GPS/추정 항법값은 사용하지 않는다.
            if imu_vel is None:
                imu_vel = np.where((aground | arrived)[:, None], 0.0, own_vel)
            imu_trace["imu_acc"][i] = _body_acceleration(imu_vel, prev_imu_vel, hdg, DT) + imu_error[seed_idx, i]
            prev_imu_vel = imu_vel
            imu_trace["imu_heading"][i] = imu_heading
            imu_trace["gps"][i] = gps
            imu_trace["gps_ok"][i] = gps_ok

        if record:
            started = active & (~prev_active | (a_target != prev_target))
            ended = prev_active & (~active | (a_target != prev_target))
            for rr in np.nonzero(ended)[0]:
                events[rr].append({"t": t, "type": "avoid_end", "targetIndex": int(prev_target[rr])})
            for rr in np.nonzero(started)[0]:
                events[rr].append({"t": t, "type": "avoid_start", "targetIndex": int(a_target[rr]),
                                   "cmdHdg": float(hdg_cmd[rr] % 360.0)})
            h_end = (hz_prev >= 0) & (hz_avoid != hz_prev)
            h_start = (hz_avoid >= 0) & (hz_avoid != hz_prev)
            for rr in np.nonzero(h_end)[0]:
                events[rr].append({"t": t, "type": "hazard_avoid_end", "hazardIndex": int(hz_prev[rr])})
            for rr in np.nonzero(h_start)[0]:
                events[rr].append({"t": t, "type": "hazard_avoid_start", "hazardIndex": int(hz_avoid[rr]),
                                   "cmdHdg": float(hdg_cmd[rr] % 360.0)})
            rec["own"].append(p.copy())
            rec["hdg"].append(hdg.copy())
            # 좌초하거나 도착한 배는 움직이지 않는다
            rec["sog"].append(np.where(aground | arrived, 0.0, np.hypot(own_vel[:, 0], own_vel[:, 1])))
            rec["gps"].append(gps)
            rec["est"].append(est.copy())
            rec["tgt_pos"].append(a_pos.copy())
            rec["tgt_hdg"].append(np.array(a_hdg))
            rec["tgt_sog"].append(np.hypot(a_vel[..., 0], a_vel[..., 1]))
            rec["tgt_valid"].append(np.array(a_valid))
            rec["gps_ok"].append(gps_ok.copy())
            rec["residual"].append(det.residual.copy())
            rec["score"].append(det.score.copy())
            rec["rule_score"].append(det.rule_score.copy())
            rec["cusum_score"].append(det.cusum_score.copy())
            rec["ml_score"].append(det.ml_score.copy())
            rec["alarm"].append(~np.isnan(det.alarm_t))
            rec["nav_dr"].append(nav_dr)
            rec["avoid_active"].append(active.copy())
            rec["avoid_target"].append(np.array(a_target))
            rec["cmd_hdg"].append(np.asarray(hdg_cmd, dtype=float) % 360.0)
            rec["hz_avoid"].append(hz_avoid.copy())
            enc_rec = np.array(mon.encounter) if mon is not None else np.zeros((r, nt), dtype=int)
            if ghost:
                enc_rec = np.concatenate([enc_rec, np.zeros((r, 1), dtype=enc_rec.dtype)], axis=1)
            rec["encounter"].append(enc_rec)
            rec["range"].append(rng_)
            rec["near"].append(near)
            rec["xte"].append(xte)
            rec["after"].append(after.copy())
            rec["rudder"].append(ship.rudder.copy())
            rec["rot"].append(ship.rot.copy())
            rec["cur"].append(cur.copy())
            rec["wind"].append(np.array(wind))
            rec["hz_d"].append(hz_d)
            rec["hz_k"].append(hz_k)
        prev_active, prev_target = active, np.asarray(a_target)
        hz_prev = hz_avoid

        # 운동: 자동조타기 → 타 → 선회(dynamics.py). 충돌한 배는 감속하며 떠밀리고, 좌초하거나 도착한 배는 멈춘다.
        moored = aground | arrived
        water_vel = ship.step(DT, hdg_cmd, wind, collided=collided, aground=moored)
        p = p + (water_vel + np.where(moored[:, None], 0.0, cur)) * DT
        if imu_error is not None:
            imu_vel = water_vel + np.where(moored[:, None], 0.0, cur)
        if tgt_free.any():
            free_vel = np.where(tgt_free[..., None], free_vel * decay, free_vel)
            free_pos = np.where(tgt_free[..., None], free_pos + (free_vel + cur[:, None, :]) * DT, free_pos)

        # 속력계·자이로 측정값(대수 속력이라 조류도, 바람 압류도 모른다)
        hm = ship.hdg + noise["hdg"][seed_idx, i]
        um = ship.u + np.where(ship.u > 0.05, noise["spd"][seed_idx, i], 0.0)
        if sensor_spoof is not None:   # 이 값은 다음 스텝(t + DT)에 쓰인다
            hm, um = _sensor.apply(sensor_spoof, t + DT, start, hm, um)
        vel_meas = um[:, None] * _unit(hm)
        if imu_error is not None:
            imu_heading = hm

    out = {
        "alarm_t": det.alarm_t,
        "exceed_t": det.exceed_t,
        "alarm_by": det.alarm_by,            # 잔차별 CUSUM의 첫 경보 원인(position, speed, turn, reacq). 없으면 ""
        "spoof_start": spoof_start,
        "sensor_spoof_start": sensor_start,
        "rule_stat_max": det.rule_stat_max,
        "cusum_stat_max": det.cusum_stat_max,
        "speed_cusum_max": det.speed_cusum_max,     # 속도 잔차 CUSUM의 최댓값(보정용)
        "turn_cusum_max": det.turn_cusum_max,       # 선회율 잔차 CUSUM의 최댓값(보정용)
        "ml_stat_max": det.ml_stat_max,
        "plugin_stat_max": det.plugin_stat_max,

        # 정상 구간 기준값용 통계(속도·선회율 잔차의 실행별 합, 제곱합, 개수). 위조 없는 실행에서만 의미가 있다
        "speed_sum": det.speed_sum, "speed_sumsq": det.speed_sumsq, "speed_n": det.speed_n,
        "turn_sum": det.turn_sum, "turn_sumsq": det.turn_sumsq, "turn_n": det.turn_n,
        "plugin_threshold": det.plugin_threshold,
        "reacq_alarm": det.reacq_alarm,
        "reacq_jump": det.reacq_jump,
        "spoof_offset": spoof_offset,        # 끝났을 때 GPS를 옮겨 놓은 거리(m)
        "gps_lost_s": gps_lost_s,
       
        # 실행이 실제로 쓴 임계값. 플러그인 실행은 그 플러그인의 임계값이고 CUSUM h는 없다(nan)
        "rule_threshold": np.where(det.kind == _det.PLUGIN, det.plugin_threshold, det.rule_threshold),
        "cusum_h": np.where(det.kind == _det.PLUGIN, np.nan, det.cusum_h),
        "collision_t": collision_t,
        "collision_target": collision_target,
        "min_range": min_range,
        "min_range_t": min_range_t,
        "min_range_target": min_range_target,
        "max_xte": max_xte,
        "colreg_violations": np.array(mon.violations) if mon is not None else np.zeros(r, dtype=int),
        "first_violation_t": np.array(mon.first_violation_t) if mon is not None else np.full(r, np.nan),
        "avoid_active_s": avoid_active_s,
        "arrive_t": arrive_t,
        "ground_t": ground_t,
        "ground_hazard": ground_hazard,
        "min_hazard": min_hazard,
        "min_hazard_t": min_hazard_t,
        "min_hazard_id": min_hazard_id,
    }
    if features:
        out["features"] = np.stack(feat_rec, axis=1)
    if stat_split:
        out["stat_pre"], out["stat_post"] = det.stat_pre, det.stat_post
    if imu_error is not None:
        window_s = noise["imu_config"]["window_s"]
        imu_data = {"imu_acc": imu_trace["imu_acc"], "imu_heading": imu_trace["imu_heading"]}
        imu_data.update(acceleration_series(imu_trace["gps"], imu_trace["imu_acc"],
                                            imu_trace["imu_heading"], imu_trace["gps_ok"],
                                            window_s=window_s, dt=DT))
        if imu_baseline is not None:
            imu_data.update(normalize_acceleration(imu_data, imu_baseline, window_s=window_s, dt=DT))
        if not record:
            out["imu_series"] = imu_data
    if record:
        out["frames"] = {k: np.stack(v) for k, v in rec.items()}
        if imu_error is not None:
            out["frames"].update(imu_data)
        for rr in range(r):
            if mon is not None and mon.events:
                events[rr].extend(mon.events[rr])
            events[rr].sort(key=lambda ev: ev["t"])
        out["events"] = events
    return out


def _ml_meta(scenario=None, profile=None):
    model = _ml.load_model()
    return {"mlZ": round(_det.params_for(scenario, profile=profile)["ml"]["z"], 3), "mlHold": _ml.HOLD, "mlWindow": _ml.WINDOW,
            "mlModel": {"type": model["type"], "features": model["features"], "trainedAt": model.get("trainedAt")}}


def _num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), 2)


def _attack_meta(spoof_type, start, rate):
    """meta.spoof에 덧붙이는 공격 모양(재밍 구간, 유령 선박 등)."""
    out = {"usesRate": spoof_type in RATE_SPOOFS, "gps": spoof_type in GPS_SPOOFS}
    if start is None:
        return out
    if spoof_type == "jam":
        out["jam"] = {"t0": start, "t1": start + ATTACK["jam_len"]}
    elif spoof_type == "jam_spoof":
        out["jam"] = {"t0": start, "t1": start + ATTACK["jam_gap"]}
    elif spoof_type == "ais_ghost":
        out["ghostId"] = GHOST_META["id"]
    elif spoof_type == "sine":
        out["period"] = ATTACK["sine_period"]
    elif spoof_type == "stealth":
        out["stealthScore"] = ATTACK["stealth_score"]
    return out


def simulate(scenario="headon", spoof_type="drift", rate=1.5, seed=3, threshold=None, avoidance=True,
             detector=DEFAULT_DETECTOR, profile="fixed", sensor_spoof=None, imu=None, imu_baseline=None):
    """리플레이용 로그(스키마 v2)를 만든다. 실행 0 = 탐지기 OFF, 실행 1 = 탐지기 ON.

    sensor_spoof(자이로와 속력계 위조, sensor_spoof.py)를 켜면 실제로 쓴 설정을 meta.sensorSpoof에 남긴다.
    IMU를 켜면 추가 센서 기록만 남긴다. 기존 탐지기 점수와 항법에는 관여하지 않는다.
    """
    sc = SCENARIOS[scenario]
    n_steps = run_steps(scenario)
    trk = scenario_targets(scenario, DT, n_steps * DT)
    if spoof_type not in SPOOF_TYPES:
        raise ValueError(f"알 수 없는 공격 방식: {spoof_type} ({', '.join(SPOOF_TYPES)} 중 하나)")
    targets_meta = trk["meta"] + ([dict(GHOST_META)] if spoof_type == "ais_ghost" else [])
    ids = [m["id"] for m in targets_meta]
    if not _det.known_kind(detector):
        raise ValueError(f"알 수 없는 탐지기: {detector} ({', '.join(_det.all_types())} 중 하나)")
    if profile not in PROFILES:
        raise ValueError(f"알 수 없는 교란 프로필: {profile} (fixed, random 중 하나)")
    noise = make_noise([seed], n_steps, profile, **({"imu": imu} if imu is not None else {}))
    sensor_spoof = _sensor.normalize(sensor_spoof, duration=n_steps * DT)
    avoidance = bool(avoidance)
    res = run_batch(scenario, spoof_type, [rate, rate], [0, 0], [False, True], noise,
                    threshold=threshold, avoidance=avoidance, record=True, detector=detector,
                    sensor_spoof=sensor_spoof, **({"imu_baseline": imu_baseline} if imu_baseline is not None else {}))
    thr, h = float(res["rule_threshold"][1]), float(res["cusum_h"][1])
    budget = _det.PARAMS.get("budget")
    residual_meta = {}
    if detector in _det.RESIDUAL_CUSUMS:
        params = _det.params_for(scenario, profile=profile)
        limits = _det.residual_limits(detector, params)
        residual_meta["residualThresholds"] = limits
        budget = _det.residual_calibration(detector, limits, scenario, profile).get("budget")
    f = res["frames"]
    # 어느 쪽이든 항로 끝에 닿았으면 두 실행이 모두 끝난 때(도착 또는 사고)에서 로그를 맺는다
    finished = np.fmin(res["arrive_t"], np.fmin(res["collision_t"], res["ground_t"]))
    if np.isfinite(res["arrive_t"]).any() and np.isfinite(finished).all():
        n_steps = int(round(finished.max() / DT))
    enc_names = list(_colreg.ENCOUNTERS) if _colreg is not None else ["none"]
    spoof_start = None if spoof_type == "none" else float(res["spoof_start"][0])
    r2 = lambda v: round(float(v), 2)
    r1 = lambda v: round(float(v), 1)
    tid = lambda k: ids[int(k)] if 0 <= int(k) < len(ids) else None
    chart = _env.get_chart(sc.get("chart"))
    route = sc.get("route", ROUTE)
    hid = lambda k: chart.hazards[int(k)]["id"] if 0 <= int(k) < len(chart.hazards) else None
    dep = chart.depth_lookup(f["own"][..., 0], f["own"][..., 1])       # (스텝, 실행)

    def gps_entry(i, k):
        out = {"x": r1(f["gps"][i, k, 0]), "y": r1(f["gps"][i, k, 1])}
        if not f["gps_ok"][i, k]:
            out["valid"] = False     # 재밍으로 끊김: 좌표는 추측항법 추정
        return out

    def gps_events(k):
        """재밍 구간: GPS가 끊긴 시각과 다시 잡힌 시각."""
        ok = f["gps_ok"][:, k]
        out = []
        for i in range(1, ok.size):
            if ok[i - 1] and not ok[i]:
                out.append({"t": r2(i * DT), "type": "gps_lost"})
            elif ok[i] and not ok[i - 1]:
                out.append({"t": r2(i * DT), "type": "gps_reacquired"})
        return out

    def parts(i, k):
        out = {"rule": r2(f["rule_score"][i, k]), "cusum": r2(f["cusum_score"][i, k])}
        if detector == "ml":
            out["ml"] = r2(f["ml_score"][i, k])
        return out

    def imu_entry(i, k):
        def num(value):
            return round(float(value), 9) if np.isfinite(value) else None
        entry = {"usable": bool(f["acc_usable"][i, k])}
        for source, target in (("imu_acc", "acc"), ("gps_acc", "gpsAcc"),
                               ("imu_acc_smooth", "smoothAcc"), ("acc_delta", "delta"),
                               ("acc_z", "z")):
            if source in f:
                entry[target] = [num(x) for x in f[source][i, k]]
        if "acc_residual" in f:
            entry["residual"] = num(f["acc_residual"][i, k])
        return entry

    def run(k):
        frames = []
        for i in range(n_steps + 1):
            frames.append({
                "t": r2(i * DT),
                "own": {"x": r1(f["own"][i, k, 0]), "y": r1(f["own"][i, k, 1]),
                        "hdg": r1(f["hdg"][i, k]), "sog": r2(f["sog"][i, k]),
                        "rudder": round(float(f["rudder"][i, k]), 1), "rot": round(float(f["rot"][i, k]), 2)},
                "gps": gps_entry(i, k),
                **({"imu": imu_entry(i, k)} if "imu_acc" in f else {}),
                "est": {"x": r1(f["est"][i, k, 0]), "y": r1(f["est"][i, k, 1])},
                "targets": [{"id": ids[j], "x": r1(f["tgt_pos"][i, k, j, 0]), "y": r1(f["tgt_pos"][i, k, j, 1]),
                             "hdg": r1(f["tgt_hdg"][i, k, j]), "sog": r1(f["tgt_sog"][i, k, j]),
                             "valid": bool(f["tgt_valid"][i, k, j])} for j in range(len(ids))],
                "det": {"residual": r1(f["residual"][i, k]), "score": r2(f["score"][i, k]),
                        "parts": parts(i, k),
                        "alarm": bool(f["alarm"][i, k]), "nav": "dr" if f["nav_dr"][i, k] else "gps"},
                "avoid": {"active": bool(f["avoid_active"][i, k]), "targetId": tid(f["avoid_target"][i, k]),
                          "cmdHdg": r1(f["cmd_hdg"][i, k]), "hazardId": hid(f["hz_avoid"][i, k])},
                "env": {"cur": [r2(f["cur"][i, k, 0]), r2(f["cur"][i, k, 1])],
                        "wind": [r1(f["wind"][i, k, 0]), r1(f["wind"][i, k, 1])],
                        "depth": r1(dep[i, k]), "hazardDist": round(float(f["hz_d"][i, k])),
                        "hazardId": hid(f["hz_k"][i, k])},
                "colreg": [{"targetId": ids[j], "encounter": enc_names[int(f["encounter"][i, k, j])]}
                           for j in range(len(ids)) if int(f["encounter"][i, k, j]) != 0],
                "m": {"range": r1(min(f["range"][i, k], 99999.0)), "nearestId": tid(f["near"][i, k]),
                      "xte": r1(f["xte"][i, k])},
                "after": bool(f["after"][i, k]),
            })
        log = []
        if spoof_start is not None:
            log.append({"t": spoof_start, "type": "spoof_start"})
        if not math.isnan(res["alarm_t"][k]):
            alarm = {"t": r2(res["alarm_t"][k]), "type": "alarm"}
            if res["reacq_alarm"][k]:
                alarm["reason"] = "reacq"     # 재획득 검사: 다시 잡힌 위치가 추측항법 예측에서 너무 멂
            log.append(alarm)
        log.extend(gps_events(k))
        if spoof_type == "ais_ghost" and spoof_start is not None:
            log.append({"t": r2(spoof_start), "type": "ais_ghost", "targetId": GHOST_META["id"]})
        for ev in res["events"][k]:
            ev = dict(ev)
            if "targetIndex" in ev:
                ev["targetId"] = tid(ev.pop("targetIndex"))
            if "hazardIndex" in ev:
                ev["hazardId"] = hid(ev.pop("hazardIndex"))
            log.append({key: (r2(v) if isinstance(v, float) else v) for key, v in ev.items()})
        log.sort(key=lambda ev: ev["t"])
        summary = {
            "alarmT": _num(res["alarm_t"][k]),
            "exceedT": _num(res["exceed_t"][k]),
            "collisionT": _num(res["collision_t"][k]),
            "collisionTargetId": tid(res["collision_target"][k]),
            "minRange": r2(res["min_range"][k]),
            "minRangeT": r2(res["min_range_t"][k]),
            "minRangeTargetId": tid(res["min_range_target"][k]),
            "maxXte": r2(res["max_xte"][k]),
            "colregViolations": int(res["colreg_violations"][k]),
            "avoidActiveS": r2(res["avoid_active_s"][k]),
            "arrivalT": _num(res["arrive_t"][k]),
            "groundingT": _num(res["ground_t"][k]),
            "groundingHazardId": hid(res["ground_hazard"][k]),
            "minHazardDist": r2(res["min_hazard"][k]),
            "minHazardT": r2(res["min_hazard_t"][k]),
            "minHazardId": hid(res["min_hazard_id"][k]),
        }
        return {"frames": frames, "events": summary, "eventLog": log}

    return {
        "schema": SCHEMA,
        "meta": {
            "source": "python",
            "scenario": scenario,
            "scenarioLabel": sc["label"],
            "rule": sc["rule"],
            "seed": seed,
            "dt": DT,
            "duration": n_steps * DT,
            "route": [list(pt) for pt in route],
            "origin": trk["origin"] or chart.origin,
            "targets": targets_meta,
            "profile": profile,
            **({"imu": {**noise["imu_config"], "axes": ["forward", "starboard"], "unit": "m/s²",
                        **({"baseline": {"mean": list(imu_baseline.mean), "std": list(imu_baseline.std),
                                         "count": imu_baseline.count}} if imu_baseline is not None else {})}}
               if "imu_config" in noise else {}),
            "thresholds": {"collision": COLLISION_M, "danger": DANGER_M, "residual": thr},
            "detector": {"type": detector, "label": _det.all_types()[detector],
                         "gain": _det.BASE["gain"], "holdSteps": _det.BASE["hold_steps"],
                         "ruleThreshold": thr, "cusumH": h, "delta": _det.BASE["delta"],
                         "tauSlow": _det.BASE["tau_slow"], "falseAlarmBudget": budget,
                         "calibration": _det.calibration_label(scenario, profile, kind=detector),
                         **residual_meta,
                         **(_ml_meta(scenario, profile) if detector == "ml" else {}),
                         **({"plugin": True, "pluginThreshold": _num(res["plugin_threshold"][1])}
                            if detector not in _det.TYPES else {})},
            "avoidance": {"enabled": avoidance, "dSafe": D_SAFE},
            "spoof": {"type": spoof_type, "label": SPOOF_TYPES[spoof_type], "rate": rate,
                      "start": spoof_start, "targetId": trk["aim"]["target"], "hazardId": trk["aim"].get("hazard"),
                      **_attack_meta(spoof_type, spoof_start, rate)},
            **({} if sensor_spoof is None else
               {"sensorSpoof": _sensor.resolved(sensor_spoof, _spoof_t0(sc, noise, [0])[0])}),
            "natural": noise["natural"][0],
            "ship": {k: v for k, v in ShipDynamics(1, 0.0).p.items()
                     if k in ("length", "draft", "K", "T", "rudder_max", "rudder_rate", "u_cmd")},
            "environment": chart.export(wind=noise["wind_mean"][0], field_scale=float(noise["field_scale"][0])),
        },
        "runs": {"off": run(0), "on": run(1)},
    }


