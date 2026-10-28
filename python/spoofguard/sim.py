"""가상 해역 시뮬레이터.

여러 실행(run)을 numpy 배열로 한꺼번에 계산한다. 리플레이는 실행 2개(탐지기 OFF/ON),
탐지 한계 곡선과 실험은 수천 개를 같은 코드로 돌린다. 브라우저(Pyodide)와 일반 Python 양쪽에서
그대로 동작하도록 numpy 외의 의존성을 두지 않는다.

좌표: x = 동(m), y = 북(m). 침로는 북쪽 기준 시계 방향(도).
"""
from __future__ import annotations

import math

import numpy as np

from . import detectors as _det
from . import ml as _ml
from . import environment as _env
from .dynamics import ShipDynamics
from .scenarios import ROUTE, SCENARIOS, scenario_targets

try:  # COLREG 판정·회피 모듈은 병렬 작업 중일 수 있어 없으면 끈 채로 돈다.
    from . import avoidance as _avoidance
    from . import colreg as _colreg
except ImportError:  # pragma: no cover
    _avoidance = _colreg = None

SCHEMA = "spoofguard.log/2"
DT = 1.0              # s
DURATION = 540        # s
COLLISION_M = 50.0    # 이 거리 안이면 충돌로 판정
DANGER_M = 200.0      # 근접 위험 경계
OWN_SPEED = 6.0       # m/s ≈ 11.7 kn
STOP_TAU = 15.0       # 충돌한 두 선박이 멈출 때까지의 감속 시간상수(s)
# 회피·COLREG 판정의 안전 거리. 시나리오의 계획 통과 거리(250~300 m)보다 작게 둬야
# 위조가 없을 때는 회피가 나서지 않고, 위조로 항로가 밀릴 때 회피가 제 역할을 하는지 볼 수 있다.
D_SAFE = 220.0       # m
T_HORIZON = 300.0    # s, 이보다 먼 위험은 아직 회피하지 않는다(멀리 내다볼수록 침로 오차가 커진다)
COG_BASE = 30        # 스텝, 위치 변화로 대지침로·속력을 추정할 때의 기준 구간(GPS 잡음을 누른다)

# 탐지기는 detectors.py에 있다. 이 값은 예전 코드(규칙 기반, 임계 35 m)와의 호환용이다.
DETECTOR = {"gain": _det.BASE["gain"], "threshold": _det.LEGACY_THRESHOLD, "hold_steps": _det.BASE["hold_steps"]}
DEFAULT_DETECTOR = "fused"

SPOOF_TYPES = {
    "drift": "서서히 틀기",
    "jump": "점프",
    "none": "없음 (자연 교란만)",
}

# 자연 교란: 기본 조류 + 느린 변동 + 한 번의 조류 변화 구간(시연용 고정 프로필)
NATURAL_EVENT = {"t0": 10.0, "t1": 50.0, "extra": 0.22, "label": "조류 변화"}

# 평가용 무작위 프로필: 시드마다 교란·센서 오차·위조 시작과 방향을 새로 뽑는다(docs/detector-design.md §4.1).
RANDOM_PROFILE = {
    "current_max": 0.5,          # 기본 조류 세기 U(0, 이 값) m/s
    "ou_sigma": (0.008, 0.02),   # 조류 느린 변동
    "events_max": 3,             # 조류 변화 구간 개수 0~이 값
    "event_len": (20.0, 120.0),  # s
    "event_extra": (0.05, 0.35), # m/s
    "gps_sigma": (1.5, 4.0),     # m
    "glitch_rate": 1.0,          # 실행(540 s)당 평균 GPS 튐(다중 경로) 횟수
    "glitch_len": (2, 8),        # s
    "glitch_mag": (10.0, 40.0),  # m
    "gyro_bias": 1.0,            # 도, U(-이 값, 이 값)
    "log_scale": 0.03,           # 속력계 눈금 오차 U(-이 값, 이 값)
    "spoof_t0": (60.0, 240.0),   # 위조 시작 s
    "wind_max": 14.0,            # 평균 풍속 U(0, 이 값) m/s, 방향은 아무 쪽
    "gust": (0.5, 2.5),          # 돌풍 세기(m/s)
    "field_scale": (0.3, 1.3),   # 해도 조류장(창조류·소용돌이) 세기 배율
}
PROFILES = {"fixed": "시연용 고정 교란", "random": "평가용 무작위 교란"}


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


def make_noise(seeds, n_steps, profile="fixed"):
    """시드별 잡음을 미리 만든다. 같은 시드의 실행은 OFF/ON, 위조 속도와 상관없이 같은 잡음을 쓴다.

    반환 배열의 모양은 [시드, 스텝, ...]. profile="random"이면 교란·센서 오차·위조 시작과 방향도 시드마다 뽑는다.
    """
    if profile == "random":
        return _make_noise_random(seeds, n_steps)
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


def _make_noise_random(seeds, n_steps):
    seeds = list(seeds)
    rp = RANDOM_PROFILE
    s, n = len(seeds), n_steps + 1
    t = np.arange(n) * DT
    dur = n_steps * DT
    g = np.empty((s, n, 8))
    base = np.empty((s, 2))
    ou_sigma = np.empty(s)
    events_sum = np.zeros((s, n, 2))
    glitch = np.zeros((s, n, 2))
    gps_sigma = np.empty(s)
    gyro_bias = np.empty(s)
    log_err = np.empty(s)
    spoof_t0 = np.empty(s)
    spoof_ang = np.empty(s)
    wind_speed, wind_from, gusts, field_scale = np.empty(s), np.empty(s), np.empty(s), np.empty(s)
    natural = []
    for k, seed in enumerate(seeds):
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
        marks = []
        for _ in range(rng.integers(0, rp["events_max"] + 1)):
            t0 = rng.uniform(0.0, dur - 20.0)
            length = rng.uniform(*rp["event_len"])
            ang = rng.uniform(0.0, 2.0 * math.pi)
            w = np.where((t >= t0) & (t <= t0 + length), np.sin(math.pi * (t - t0) / length) ** 2, 0.0)
            events_sum[k] += (rng.uniform(*rp["event_extra"]) * w)[:, None] * np.array([math.sin(ang), math.cos(ang)])
            marks.append({"t0": round(t0, 1), "t1": round(min(dur, t0 + length), 1), "label": "조류 변화"})
        for _ in range(rng.poisson(rp["glitch_rate"])):
            t0 = int(rng.uniform(0.0, dur - 10.0))
            length = int(rng.integers(rp["glitch_len"][0], rp["glitch_len"][1] + 1))
            ang = rng.uniform(0.0, 2.0 * math.pi)
            glitch[k, t0:t0 + length] += rng.uniform(*rp["glitch_mag"]) * np.array([math.sin(ang), math.cos(ang)])
            marks.append({"t0": float(t0), "t1": float(t0 + length), "label": "GPS 튐"})
        gps_sigma[k] = rng.uniform(*rp["gps_sigma"])
        gyro_bias[k] = rng.uniform(-rp["gyro_bias"], rp["gyro_bias"])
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
        current[:, i] = base + ou + events_sum[:, i]
        bias = 0.995 * bias + 0.15 * g[:, i, 2:4]
        gps[:, i] = bias + gps_sigma[:, None] * g[:, i, 4:6] + glitch[:, i]
    return {
        "profile": "random",
        "current": current,
        "gps": gps,
        "hdg": gyro_bias[:, None] + 0.3 * g[:, :, 6],
        "spd": OWN_SPEED * log_err[:, None] + 0.05 * g[:, :, 7],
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


def run_batch(scenario, spoof_type, rates, seed_idx, detector_on, noise,
              threshold=None, avoidance=False, record=False, detector=DEFAULT_DETECTOR, cusum_h=None,
              features=False):
    """실행 여러 개를 한꺼번에 계산한다.

    rates, seed_idx, detector_on, threshold, avoidance, detector, cusum_h는 실행마다 값을 하나씩 갖는
    1차원 배열(또는 스칼라). detector는 "rule" | "cusum" | "fused" | "ml", threshold는 규칙 임계값(m),
    cusum_h는 CUSUM 경보 기준이며 None·nan이면 보정값(detector_params.json)을 쓴다.
    seed_idx는 noise의 첫 번째 축 인덱스다. record=True면 매 스텝의 상태와 실행별 사건 목록도 돌려준다.
    features=True면 ML 탐지기 특징(실행, 스텝, 특징)도 돌려준다(ml.py의 데이터셋용).
    """
    sc = SCENARIOS[scenario]
    route = sc.get("route", ROUTE)
    chart = _env.get_chart(sc.get("chart"))
    fr = _route_frame(route)
    origin, right, bearing = fr["origin"], fr["right"], fr["bearing"]
    seed_idx = np.atleast_1d(np.asarray(seed_idx, dtype=int))
    r = seed_idx.size
    rows = np.arange(r)
    rates = np.broadcast_to(np.asarray(rates, dtype=float), (r,))
    det_on = np.broadcast_to(np.asarray(detector_on, dtype=bool), (r,))
    avoid_on = np.broadcast_to(np.asarray(avoidance, dtype=bool), (r,))
    n = int(round(DURATION / DT))

    trk = scenario_targets(scenario, DT, DURATION)
    nt = len(trk["meta"])
    side, cap = trk["aim"]["side"], trk["aim"]["cap"]
    # 위조 시작과 방향: 고정 프로필은 시나리오 값(타선 쪽으로 끌어가는 옆 방향), 무작위 프로필은 시드마다 뽑은 값.
    start = noise["spoof_t0"][seed_idx] if "spoof_t0" in noise else np.full(r, float(sc["spoof_start"]))
    sdir = _unit(np.degrees(noise["spoof_ang"][seed_idx])) if "spoof_ang" in noise else np.tile(-side * right, (r, 1))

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
    det = _det.Detector(r, detector, det_on, threshold, cusum_h, dt=DT, features=features)
    feat_rec = [] if features else None
    collision_t = np.full(r, np.nan)
    collision_target = np.full(r, -1)
    min_range = np.full(r, np.inf)
    min_range_t = np.zeros(r)
    min_range_target = np.full(r, -1)
    max_xte = np.zeros(r)
    avoid_active_s = np.zeros(r)

    # 충돌한 타선은 그 실행에서만 항적을 벗어나 감속·표류한다.
    tgt_free = np.zeros((r, nt), dtype=bool)
    free_pos = np.zeros((r, nt, 2))
    free_vel = np.zeros((r, nt, 2))
    decay = math.exp(-DT / STOP_TAU)

    use_avoid = _avoidance is not None and bool(avoid_on.any())
    av = _avoidance.Avoidance(r, nt, {"d_safe": D_SAFE, "t_horizon": T_HORIZON}) if use_avoid else None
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
                           "rudder", "rot", "cur", "wind", "hz_d", "hz_k")} if record else None

    for i in range(n + 1):
        t = i * DT
        hdg, speed = ship.hdg, ship.u
        # 조류 = 시드별 교란 + 해도 조류장(위치마다 다름), 바람 = 평균 + 돌풍
        cur = noise["current"][seed_idx, i] + chart.current_lookup(p[:, 0], p[:, 1], field_scale)
        wind = noise["wind"][seed_idx, i] if "wind" in noise else np.zeros((r, 2))

        # 타선: 항적 배열에서 읽고, 충돌한 타선만 실행별 상태로 바꾼다.
        base_pos = np.stack([trk["x"][:, i], trk["y"][:, i]], axis=1)
        base_hdg = trk["hdg"][:, i]
        base_vel = trk["sog"][:, i][:, None] * _unit(base_hdg)
        tgt_pos = np.where(tgt_free[..., None], free_pos, base_pos[None])
        tgt_vel = np.where(tgt_free[..., None], free_vel, base_vel[None])
        tgt_hdg = np.broadcast_to(base_hdg, (r, nt))
        tgt_valid = np.broadcast_to(trk["valid"][:, i], (r, nt)) | tgt_free

        # 위조 오프셋: 정해진 방향으로 GPS 위치를 민다.
        active_spoof = t >= start
        if spoof_type == "none":
            mag = np.zeros(r)
        elif spoof_type == "jump":
            mag = np.where(active_spoof, cap, 0.0)
        else:
            mag = np.where(active_spoof, np.minimum(cap, rates * (t - start)), 0.0)
        gps = p + noise["gps"][seed_idx, i] + mag[:, None] * sdir

        # 탐지기: 추측항법 예측과 GPS 비교(detectors.py). 경보 뒤에는 추측항법 위치로 항해한다.
        est = det.update(t, gps, vel_meas)
        if features:
            feat_rec.append(det.x.astype(np.float32))
        nav_dr = det.alarmed
        nav = np.where(nav_dr[:, None], est, gps)
        # 기준 구간이 다 차기 전에는 속력계·자이로 값을 쓴다(짧은 구간의 GPS 차분은 잡음이 크다).
        cog_vel = (nav - nav_hist[0]) / (len(nav_hist) * DT) if len(nav_hist) >= COG_BASE else vel_meas_or_route()
        nav_hist.append(nav)
        if len(nav_hist) > COG_BASE:
            nav_hist.pop(0)

        # 거리(가장 가까운 유효 타선)와 충돌
        d = tgt_pos - p[:, None, :]
        rng_all = np.where(tgt_valid, np.hypot(d[..., 0], d[..., 1]), np.inf)
        near = np.argmin(rng_all, axis=1)
        rng_ = rng_all[rows, near]
        xte = (p - origin) @ right
        closer = rng_ < min_range
        min_range = np.where(closer, rng_, min_range)
        min_range_t = np.where(closer, t, min_range_t)
        min_range_target = np.where(closer, near, min_range_target)
        max_xte = np.maximum(max_xte, np.abs(xte))
        own_vel = water_vel + cur
        hit = np.isnan(collision_t) & (rng_ < COLLISION_M)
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
        closer_h = hz_d < min_hazard
        min_hazard = np.where(closer_h, hz_d, min_hazard)
        min_hazard_t = np.where(closer_h, t, min_hazard_t)
        min_hazard_id = np.where(closer_h, hz_k, min_hazard_id)
        aground_new = np.isnan(ground_t) & ~collided & (hz_d < 0)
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

        # COLREG 판정은 참 위치로 한다(충돌·좌초 뒤에는 멈춤).
        if mon is not None:
            mon.update(t, p, hdg, own_vel, tgt_pos, tgt_hdg, tgt_vel, tgt_valid & ~after[:, None])

        # 자동항법: 항로 추종(LOS) + 회피. 둘 다 자선이 '믿는' 위치(GPS 또는 추측항법)를 쓴다.
        e = (nav - origin) @ right
        route_cmd = bearing + np.degrees(np.arctan2(-e, 300.0))
        if av is not None:
            cog = np.degrees(np.arctan2(cog_vel[:, 0], cog_vel[:, 1])) % 360.0
            sog = np.hypot(cog_vel[:, 0], cog_vel[:, 1])
            hdg_cmd, active, a_target, _ = av.command(t, nav, cog, sog, route_cmd, tgt_pos, tgt_vel,
                                                      tgt_valid, avoid_on & ~after)
            active = np.asarray(active, dtype=bool) & ~after
            a_target = np.where(active, a_target, -1)
        else:
            hdg_cmd, active, a_target = route_cmd, np.zeros(r, dtype=bool), np.full(r, -1)
        # 지형 회피: 믿는 위치에서 앞을 내다봐 위험물에 가까워지면 비키는 침로를 고른다(위조되면 속는다).
        hdg_cmd, hz_avoid = _hazard_avoid(nav, np.asarray(hdg_cmd, dtype=float), avoid_on & ~after, chart)
        avoid_active_s += (active | (hz_avoid >= 0)) * DT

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
            rec["sog"].append(np.where(aground, 0.0, np.hypot(own_vel[:, 0], own_vel[:, 1])))   # 좌초한 배는 움직이지 않는다
            rec["gps"].append(gps)
            rec["est"].append(est.copy())
            rec["tgt_pos"].append(tgt_pos.copy())
            rec["tgt_hdg"].append(np.array(tgt_hdg))
            rec["tgt_sog"].append(np.hypot(tgt_vel[..., 0], tgt_vel[..., 1]))
            rec["tgt_valid"].append(np.array(tgt_valid))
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
            rec["encounter"].append(np.array(mon.encounter) if mon is not None else np.zeros((r, nt), dtype=int))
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

        # 운동: 자동조타기 → 타 → 선회(dynamics.py). 충돌한 배는 감속하며 떠밀리고, 좌초한 배는 멈춘다.
        water_vel = ship.step(DT, hdg_cmd, wind, collided=collided, aground=aground)
        p = p + (water_vel + np.where(aground[:, None], 0.0, cur)) * DT
        if tgt_free.any():
            free_vel = np.where(tgt_free[..., None], free_vel * decay, free_vel)
            free_pos = np.where(tgt_free[..., None], free_pos + (free_vel + cur[:, None, :]) * DT, free_pos)

        # 속력계·자이로 측정값(대수 속력이라 조류도, 바람 압류도 모른다)
        hm = ship.hdg + noise["hdg"][seed_idx, i]
        um = ship.u + np.where(ship.u > 0.05, noise["spd"][seed_idx, i], 0.0)
        vel_meas = um[:, None] * _unit(hm)

    out = {
        "alarm_t": det.alarm_t,
        "exceed_t": det.exceed_t,
        "spoof_start": np.where(spoof_type == "none", np.nan, start),
        "rule_stat_max": det.rule_stat_max,
        "cusum_stat_max": det.cusum_stat_max,
        "ml_stat_max": det.ml_stat_max,
        "rule_threshold": det.rule_threshold,
        "cusum_h": det.cusum_h,
        "collision_t": collision_t,
        "collision_target": collision_target,
        "min_range": min_range,
        "min_range_t": min_range_t,
        "min_range_target": min_range_target,
        "max_xte": max_xte,
        "colreg_violations": np.array(mon.violations) if mon is not None else np.zeros(r, dtype=int),
        "first_violation_t": np.array(mon.first_violation_t) if mon is not None else np.full(r, np.nan),
        "avoid_active_s": avoid_active_s,
        "ground_t": ground_t,
        "ground_hazard": ground_hazard,
        "min_hazard": min_hazard,
        "min_hazard_t": min_hazard_t,
        "min_hazard_id": min_hazard_id,
    }
    if features:
        out["features"] = np.stack(feat_rec, axis=1)
    if record:
        out["frames"] = {k: np.stack(v) for k, v in rec.items()}
        for rr in range(r):
            if mon is not None and mon.events:
                events[rr].extend(mon.events[rr])
            events[rr].sort(key=lambda ev: ev["t"])
        out["events"] = events
    return out


def _ml_meta():
    model = _ml.load_model()
    return {"mlZ": round(_det.PARAMS["ml"]["z"], 3), "mlHold": _ml.HOLD, "mlWindow": _ml.WINDOW,
            "mlModel": {"type": model["type"], "features": model["features"], "trainedAt": model.get("trainedAt")}}


def _num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), 2)


def simulate(scenario="headon", spoof_type="drift", rate=1.5, seed=3, threshold=None, avoidance=True,
             detector=DEFAULT_DETECTOR, profile="fixed"):
    """리플레이용 로그(스키마 v2)를 만든다. 실행 0 = 탐지기 OFF, 실행 1 = 탐지기 ON."""
    sc = SCENARIOS[scenario]
    trk = scenario_targets(scenario, DT, DURATION)
    ids = [m["id"] for m in trk["meta"]]
    if detector not in _det.TYPES:
        raise ValueError(f"알 수 없는 탐지기: {detector} ({', '.join(_det.TYPES)} 중 하나)")
    if profile not in PROFILES:
        raise ValueError(f"알 수 없는 교란 프로필: {profile} (fixed, random 중 하나)")
    noise = make_noise([seed], int(round(DURATION / DT)), profile)
    avoidance = bool(avoidance)
    res = run_batch(scenario, spoof_type, [rate, rate], [0, 0], [False, True], noise,
                    threshold=threshold, avoidance=avoidance, record=True, detector=detector)
    thr, h = float(res["rule_threshold"][1]), float(res["cusum_h"][1])
    f = res["frames"]
    enc_names = list(_colreg.ENCOUNTERS) if _colreg is not None else ["none"]
    spoof_start = None if spoof_type == "none" else float(res["spoof_start"][0])
    r2 = lambda v: round(float(v), 2)
    r1 = lambda v: round(float(v), 1)
    tid = lambda k: ids[int(k)] if 0 <= int(k) < len(ids) else None
    chart = _env.get_chart(sc.get("chart"))
    route = sc.get("route", ROUTE)
    hid = lambda k: chart.hazards[int(k)]["id"] if 0 <= int(k) < len(chart.hazards) else None
    dep = chart.depth_lookup(f["own"][..., 0], f["own"][..., 1])       # (스텝, 실행)

    def parts(i, k):
        out = {"rule": r2(f["rule_score"][i, k]), "cusum": r2(f["cusum_score"][i, k])}
        if detector == "ml":
            out["ml"] = r2(f["ml_score"][i, k])
        return out

    def run(k):
        frames = []
        for i in range(f["own"].shape[0]):
            frames.append({
                "t": r2(i * DT),
                "own": {"x": r1(f["own"][i, k, 0]), "y": r1(f["own"][i, k, 1]),
                        "hdg": r1(f["hdg"][i, k]), "sog": r2(f["sog"][i, k]),
                        "rudder": round(float(f["rudder"][i, k]), 1), "rot": round(float(f["rot"][i, k]), 2)},
                "gps": {"x": r1(f["gps"][i, k, 0]), "y": r1(f["gps"][i, k, 1])},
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
            log.append({"t": r2(res["alarm_t"][k]), "type": "alarm"})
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
            "duration": DURATION,
            "route": [list(pt) for pt in route],
            "origin": trk["origin"] or chart.origin,
            "targets": trk["meta"],
            "profile": profile,
            "thresholds": {"collision": COLLISION_M, "danger": DANGER_M, "residual": thr},
            "detector": {"type": detector, "label": _det.TYPES[detector],
                         "gain": _det.BASE["gain"], "holdSteps": _det.BASE["hold_steps"],
                         "ruleThreshold": thr, "cusumH": h, "delta": _det.BASE["delta"],
                         "tauSlow": _det.BASE["tau_slow"], "falseAlarmBudget": _det.PARAMS.get("budget"),
                         **(_ml_meta() if detector == "ml" else {})},
            "avoidance": {"enabled": avoidance, "dSafe": D_SAFE},
            "spoof": {"type": spoof_type, "label": SPOOF_TYPES[spoof_type], "rate": rate,
                      "start": spoof_start, "targetId": trk["aim"]["target"], "hazardId": trk["aim"].get("hazard")},
            "natural": noise["natural"][0],
            "ship": {k: v for k, v in ShipDynamics(1, 0.0).p.items()
                     if k in ("length", "draft", "K", "T", "rudder_max", "rudder_rate", "u_cmd")},
            "environment": chart.export(wind=noise["wind_mean"][0], field_scale=float(noise["field_scale"][0])),
        },
        "runs": {"off": run(0), "on": run(1)},
    }
