"""위협 모델의 탐지 한계 식을 시뮬레이터와 실측 항해로 확인한다(docs/threat-model.md).

세 가지를 잰다.
- cusum: 겉보기 조류의 계단(일정 속도 위조)과 가속(속도를 천천히 올리는 위조)에 대한 CUSUM의 잡음 없는 응답을
  닫힌 식으로 구하고, 실제 탐지기 코드에 잡음 없는 입력을 넣은 값, 잡음이 있는 시뮬레이터 결과와 맞춰 본다.
- bound: 흉내 한계(자연의 지속 조류 변화 분포의 분위수)를 민감도 분석의 설정마다 구해 잰 90% 탐지 한계와 비교한다.
  실측 항해는 해역 종류마다 오경보, 탐지 한계, 흉내 한계를 함께 잰다.
- ramp: 가속 위조를 실측 넓은 바다의 긴 창(기본 1,800 s)에 넣어 탐지기마다 탐지율과 경보 전에 끈 거리를 잰다.

명령마다 JSON 하나를 쓰고, report가 모아 report.md를 쓴다. 실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/threat_bounds.py cusum -o ../results/threat
    ../.venv/bin/python -I tools/threat_bounds.py bound -o ../results/threat
    ../.venv/bin/python -I tools/threat_bounds.py ramp -o ../results/threat
    ../.venv/bin/python -I tools/threat_bounds.py report ../results/threat
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import compare, detectors, numfmt, plugins, sim  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402

import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import sensitivity as sens  # noqa: E402

SCHEMA = "spoofguard.threat/1"
TAU_F = 1.0 / detectors.BASE["gain"]     # s, 상보 필터(겉보기 조류 추정)의 시간상수, dt = 1 s
TAU_S = detectors.BASE["tau_slow"]        # s, 기준 조류의 시간상수
DELTA = detectors.BASE["delta"]           # m/s, CUSUM이 무시하는 변화
BETA = 0.9                                # "탐지된다"고 볼 탐지율(compare.TARGET_DETECT와 같다)
BLOCK = 180                               # s, 지속 변화를 재는 구간 길이
SMOOTH = 15                               # s, 구간 끝 위치를 다듬는 중앙값의 반폭
CAP = rv.CAP                              # m, 끄는 거리 상한
STEP_RATES = (0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5)
ACCELS = (1e-4, 2e-4, 3e-4, 4e-4, 5e-4, 6e-4, 8e-4, 1e-3, 2e-3)
REAL_RATES = (0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5)
RAMP_SHAPES = (("step", 0.3), ("step", 0.5), ("ramp", 1e-4), ("ramp", 2e-4), ("ramp", 3e-4), ("ramp", 5e-4),
               ("ramp", 1e-3), ("ramp", 2e-3))
PLUGIN = {"random": ("spoofguard.baselines:KalmanNis", "bench-kf/random/plugin_params.json"),
          "channel": ("spoofguard.baselines:KalmanNisChannel", "bench-kf/channel/plugin_params.json")}
ZONE_PROFILE = {"open": "random", "harbor": "channel", "channel": "channel"}   # real-data.md §8의 고르는 규칙


# --- 닫힌 식 ----------------------------------------------------------------------------------------------

def step_response(t, tau_f=TAU_F, tau_s=TAU_S):
    """겉보기 조류가 t = 0에 1 m/s 계단으로 바뀔 때 CUSUM이 보는 d(t)(m/s, 잡음 없음).

    d = |ĉ_fast − ĉ_slow|이고, ĉ_fast는 시간상수 τf, ĉ_slow는 ĉ_fast를 시간상수 τs로 따라간다.
    d(t) = τs / (τs − τf) × (exp(−t/τs) − exp(−t/τf)). t < 0이면 0이다.
    """
    t = np.asarray(t, dtype=float)
    out = tau_s / (tau_s - tau_f) * (np.exp(-np.maximum(t, 0) / tau_s) - np.exp(-np.maximum(t, 0) / tau_f))
    return np.where(t >= 0, out, 0.0)


def ramp_response(t, tau_f=TAU_F, tau_s=TAU_S):
    """겉보기 조류가 t = 0부터 1 m/s²로 커질 때의 d(t)(step_response의 적분). t가 크면 τs에 닿는다."""
    t = np.maximum(np.asarray(t, dtype=float), 0.0)
    return tau_s / (tau_s - tau_f) * (tau_s * (1 - np.exp(-t / tau_s)) - tau_f * (1 - np.exp(-t / tau_f)))


def response(shape, value, tau, cap=CAP):
    """위조가 만드는 d(t)(m/s). shape "step"은 속도 value(m/s), "ramp"는 가속 value(m/s²)이다.

    끄는 거리가 cap에 닿으면 위조 속도가 0으로 돌아간다(겉보기 조류가 다시 바뀐다).
    """
    tau = np.asarray(tau, dtype=float)
    if shape == "step":
        d = value * step_response(tau)
        if cap:
            d = d - value * step_response(tau - cap / value)
    elif shape == "ramp":
        d = value * ramp_response(tau)
        if cap:
            end = math.sqrt(2.0 * cap / value)
            d = d - value * ramp_response(tau - end) - value * end * step_response(tau - end)
    else:
        raise ValueError(shape)
    return np.abs(d)


def cusum_run(d, delta=DELTA):
    """d(t) 줄에서 CUSUM 누적 g(t)를 쌓는다."""
    g = np.zeros_like(np.asarray(d, dtype=float))
    acc = 0.0
    for i, x in enumerate(d):
        acc = max(0.0, acc + x - delta)
        g[i] = acc
    return g


def formula_delay(shape, value, h, start=150.0, length=540, delta=DELTA, cap=CAP):
    """닫힌 식으로 구한 경보 지연(s, 위조 시작부터). 창 안에 경보가 없으면 None. 반환: (지연, 창 안 g의 최댓값)."""
    t = np.arange(length, dtype=float)
    g = cusum_run(np.where(t >= start, response(shape, value, t - start, cap), 0.0), delta)
    over = np.flatnonzero(g > h)
    return (None if over.size == 0 else float(t[over[0]] - start)), float(g.max())


def min_step(h, delta=DELTA, horizon=3000):
    """잡음 없을 때 CUSUM이 끝내 잡는 가장 느린 일정 속도 위조(m/s, 끄는 거리 상한 없음)."""
    lo, hi = delta / step_response(np.arange(horizon)).max(), 5.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        _, gmax = formula_delay("step", mid, h, start=0.0, length=horizon, delta=delta, cap=None)
        lo, hi = (lo, mid) if gmax > h else (mid, hi)
    return hi


# --- 실제 탐지기 코드에 잡음 없는 입력 ----------------------------------------------------------------------

def clean_inputs(length, speed=6.0):
    """잡음, 조류가 없는 직선 항해(북쪽, speed m/s)의 GPS와 속력계, 자이로 속도. (1, L, 2)."""
    t = np.arange(length, dtype=float)
    gps = np.stack([np.zeros_like(t), speed * t], axis=1)[None]
    vel = np.tile(np.array([0.0, speed]), (1, length, 1))
    return gps, vel


def offsets(shape, value, tau, cap=CAP):
    """위조가 옮긴 거리(m). tau = 위조 시작부터 지난 시간(s), 음수면 0."""
    tau = np.maximum(np.asarray(tau, dtype=float), 0.0)
    m = value * tau if shape == "step" else 0.5 * value * tau ** 2
    return np.minimum(cap, m) if cap else m


def code_delay(kind, shape, value, start, length, params=None, cap=CAP):
    """실제 탐지기 코드(detectors.Detector)에 잡음 없는 입력과 위조를 넣었을 때의 경보 지연(s). 없으면 None."""
    gps, vel = clean_inputs(length)
    mag = offsets(shape, value, np.arange(length) - start, cap)
    spoofed = gps + mag[None, :, None] * np.array([1.0, 0.0])   # 동쪽으로 끈다
    res = rv.run_detectors(spoofed, vel, np.array([kind]), params or detectors.PARAMS)
    at = res["alarm_t"][0]
    return None if np.isnan(at) else float(at - start)


# --- 지속 조류 변화와 흉내 한계 ---------------------------------------------------------------------------

def smoothed_residual(gps, vel, smooth=SMOOTH, chunk=128):
    """R(t) = GPS 위치 − 추측항법 위치를 앞뒤 smooth s의 중앙값으로 다듬은 줄. (N, L − 2 × smooth, 2).

    돌려준 줄의 k번째 값은 원래 시각 k + smooth의 값이고, 그 값은 시각 k + 2 × smooth까지의 자료를 쓴다.
    """
    gps = np.asarray(gps, dtype=float)
    vel = np.asarray(vel, dtype=float)
    w = int(smooth)
    out = np.empty((gps.shape[0], gps.shape[1] - 2 * w, 2))
    for lo in range(0, gps.shape[0], chunk):
        g, v = gps[lo:lo + chunk], vel[lo:lo + chunk]
        cv = np.concatenate([np.zeros((g.shape[0], 1, 2)), np.cumsum(v, axis=1)[:, :-1]], axis=1)
        r = g - cv                                                     # (n, L, 2)
        out[lo:lo + chunk] = np.median(np.lib.stride_tricks.sliding_window_view(r, 2 * w + 1, axis=1), axis=-1) if w else r
    return out


def block_change(r, block):
    """다듬은 줄 r(smoothed_residual)에서 이웃한 두 block s 구간의 평균 겉보기 조류 차(벡터 크기). (N, K).

    k번째 값은 구간 [k, k + block)과 [k + block, k + 2 × block)을 견준 값이다(다듬은 줄의 인덱스).
    K = 줄 길이 − 2 × block이다.
    """
    k = r.shape[1] - 2 * block
    if k < 1:
        raise ValueError(f"다듬은 줄 길이 {r.shape[1]}가 구간 둘({2 * block} s)보다 길어야 합니다")
    diff = (r[:, 2 * block:2 * block + k] - 2 * r[:, block:block + k] + r[:, :k]) / block
    return np.hypot(diff[..., 0], diff[..., 1])


def persistent_change(gps, vel, block=BLOCK, smooth=SMOOTH, chunk=128):
    """창마다 이웃한 두 block s 구간의 평균 겉보기 조류 차(벡터 크기)의 최댓값(m/s). gps, vel: (N, L, 2).

    R(t) = GPS 위치 − 추측항법 위치(속력계와 자이로 속도의 누적)는 겉보기 조류를 시간으로 쌓은 값이다.
    구간 [a, b)의 평균 겉보기 조류는 (R(b) − R(a)) / (b − a)다(real_validate의 curRange180과 같은 식).
    구간 끝의 R은 앞뒤 smooth s의 중앙값으로 잡아, GNSS 잡음과 몇 초짜리 튐이 구간 평균을 흔들지 않게 한다.
    block s 넘게 이어진 변화는 제 크기로 잡히고, 짧게 지나가는 변화는 길이 비율만큼 작게 잡힌다.
    일정 속도 v의 위조는 시작 시각이 [smooth + block, L − 1 − smooth − block] 안이면 v로 잡힌다.
    """
    gps = np.asarray(gps, dtype=float)
    n, length, _ = gps.shape
    w = int(smooth)
    if length - 1 - w - 2 * block < w:
        raise ValueError(f"창 길이 {length}가 구간 둘과 다듬는 폭({2 * block + 2 * w} s)보다 짧습니다")
    out = np.empty(n)
    for lo in range(0, n, chunk):
        r = smoothed_residual(gps[lo:lo + chunk], np.asarray(vel, dtype=float)[lo:lo + chunk], w, chunk)
        out[lo:lo + chunk] = block_change(r, block).max(axis=1)
    return out


def mimicry_bound(changes, alpha, beta=BETA):
    """흉내 한계(m/s): 오경보 alpha로 모든 속도 v ≥ v_min에서 beta 이상 잡는 탐지기의 v_min 하한.

    α ≥ β × P(지속 변화 ≥ v_min)이므로 v_min ≥ (1 − α/β) 분위수다. alpha ≥ beta면 0이다.
    """
    changes = np.asarray(changes, dtype=float)
    q = 1.0 - float(alpha) / beta
    if q <= 0:
        return 0.0
    return float(np.quantile(changes, min(q, 1.0)))


def _quantiles(x):
    x = np.asarray(x, dtype=float)
    return {f"q{int(p * 100)}": float(np.quantile(x, p)) for p in (0.5, 0.9, 0.95, 0.99)}


# --- 명령: cusum --------------------------------------------------------------------------------------------

def cmd_cusum(out_dir, sens_root):
    h = float(detectors.PARAMS["cusum"]["h"])
    nominal = _load_nominal(sens_root)
    steps = []
    for v in STEP_RATES:
        fd, gmax = formula_delay("step", v, h)
        steps.append({"rate": v, "formulaDelay": fd, "formulaGmax": float(gmax),
                      "codeDelay": code_delay("cusum", "step", v, 150.0, 540)})
    ramps = []
    for a in ACCELS:
        fd, gmax = formula_delay("ramp", a, h, start=150.0, length=3600, cap=None)
        ramps.append({"accel": a, "dSteady": a * TAU_S, "formulaDelay": fd,
                      "codeDelay": code_delay("cusum", "ramp", a, 150.0, 3600, cap=None)})
    t = np.arange(0, 1201, dtype=float)
    s = step_response(t)
    res = {
        "schema": SCHEMA, "kind": "cusum", "createdAt": _now(),
        "tauF": TAU_F, "tauS": TAU_S, "delta": DELTA, "h": h,
        "stepPeak": {"value": float(s.max()), "t": float(t[np.argmax(s)])},
        "stepArea": float(np.trapezoid(step_response(np.arange(0, 20001.0)))),
        "minStep": float(min_step(h)), "rampLimit": DELTA / TAU_S,
        "step": steps, "ramp": ramps, "measured": nominal,
    }
    _write(out_dir, "cusum.json", res)
    return res


def _load_nominal(sens_root):
    """민감도 분석 기준 설정(random)의 CUSUM 탐지 곡선과 지연."""
    path = os.path.join(sens_root, "random", "nominal.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    m = r["settings"][0]["recal"]["cusum"]
    return {"rates": r["rates"], "detect": m["detect"], "delay05": m["delay05"], "delay10": m["delay10"],
            "falseAlarm": m["falseAlarm"]["rate"], "minRate": m["minRate"]}


# --- 명령: bound --------------------------------------------------------------------------------------------

def _sim_job(job):
    profile, group, value = job
    g = sens.GROUPS[group]
    ov = g["apply"](value)
    with sim.profile_overrides(profile, **ov):
        gps, vel, meta = rv.sim_windows(list(CORE), 200, compare.CURVE_SEED0, profile=profile)
    pc = persistent_change(gps, vel)
    return {"profile": profile, "group": group, "value": value, "text": g["fmt"](value), "n": int(pc.size),
            "changes": [float(x) for x in pc],   # 분위수를 이 값에서 구하므로 반올림하지 않는다
            "curRange180": [m["curRange180"] for m in meta]}


def _summary_rows(sens_root):
    import csv
    path = os.path.join(sens_root, "summary.csv")
    rows = {}
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["mode"] != "recal":
                continue
            rows.setdefault((r["profile"], r["group"], r["text"]), {})[r["detector"]] = {
                "fa": float(r["fa"]), "minRate": float(r["min_rate"]) if r["min_rate"] else None}
    return rows


ANTENNA = "past"     # 실측 창의 안테나 위치: past(창마다 그 앞 자료로 잼) 또는 whole(항해 자료 전체로 잰 한 값, 12-14 이전 결과)


def _real_windows(data_root, voyage, length, stride):
    """real-data.md §8과 같은 방식(직전 6시간 속력계 눈금, 안테나 위치는 ANTENNA)으로 창을 자른다."""
    track = rv.load_track(os.path.join(data_root, f"ncei-{voyage}", "track.csv"))
    if ANTENNA == "whole":
        whole = np.ones(track["t"].size, dtype=bool)
        track = rv.move_antenna(track, rv.fit_antenna_offset(track, whole))
        return rv.make_windows(track, length, stride, 2.0, scale=rv.trailing_scale(track, 6.0))
    ahead = rv.past_antenna_offset(track)
    return rv.make_windows(track, length, stride, 2.0, scale=rv.trailing_scale(track, 6.0), ahead=ahead)


def _use_plugin(profile, data_root):
    spec, params = PLUGIN[profile]
    name = plugins.load(spec).name
    path = os.path.join(data_root, params)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            pp = json.load(f)
        if name in pp:
            plugins.set_params(name, pp[name])
    return name


def _real_zones(data_root):
    """해역 종류마다 540 s 창(gps, vel, 항해)을 모은다."""
    zones = {}
    for voyage in rp.DEFAULT:
        gps, vel, meta = _real_windows(data_root, voyage, 540, 270)
        z = np.array([rp.zone_of(voyage, m["lat"], m["lon"]) for m in meta])
        for zone in rp.ZONE_NAMES:
            sel = z == zone
            if sel.any():
                zones.setdefault(zone, []).append((gps[sel], vel[sel], [voyage] * int(sel.sum())))
    return {z: (np.concatenate([a for a, _, _ in v]), np.concatenate([b for _, b, _ in v]), sum((c for _, _, c in v), []))
            for z, v in zones.items()}


def cmd_bound(out_dir, sens_root, data_root, jobs):
    t0 = time.perf_counter()
    work = [(p, g, v) for p in ("random", "channel") for g in sens.groups_for(p) for v in sens.GROUPS[g]["values"]]
    with mp.get_context("spawn").Pool(jobs) as pool:
        sim_rows = pool.map(_sim_job, work)
    summ = _summary_rows(sens_root)
    for row in sim_rows:
        dets = summ.get((row["profile"], row["group"], row["text"]), {})
        row["detectors"] = {k: {**d, "bound": mimicry_bound(row["changes"], d["fa"]) if d["fa"] > 0 else None}
                            for k, d in dets.items()}
        row["bound5"] = mimicry_bound(row["changes"], 0.05)
        row["quantiles"] = _quantiles(row["changes"])
    print(f"시뮬레이터 {len(sim_rows)}개 설정 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)

    real = []
    zones = _real_zones(data_root)
    for zone, (gps, vel, voyages) in zones.items():
        pc = persistent_change(gps, vel)
        for profile in ("random", "channel"):
            name = _use_plugin(profile, data_root)
            kinds = list(rv.KINDS) + [name]
            params = detectors.params_for(None, profile=profile)
            dets = {}
            for k in kinds:   # 탐지기마다 따로 돌려 메모리를 줄인다(위조 계획은 seed로 같다)
                e = rv.evaluate(gps, vel, [k], REAL_RATES, params, seed=1)["kinds"][k]
                fa = e["falseAlarm"]["rate"]            # k / n 그대로다. 반올림한 비율을 넣으면 분위수가 달라진다
                detect = [d["rate"] for d in e["detect"]]
                dets[k] = {"fa": fa, "faCi": e["falseAlarm"]["ci95"], "detect": detect,
                           "minRate": compare._min_rate(detect, REAL_RATES),
                           "bound": mimicry_bound(pc, fa) if fa > 0 else None}
            real.append({"zone": zone, "profile": profile, "n": int(pc.size), "voyages": sorted(set(voyages)),
                         "quantiles": _quantiles(pc), "bound5": mimicry_bound(pc, 0.05),
                         "share03": float((pc >= 0.3).mean()), "share05": float((pc >= 0.5).mean()),
                         "detectors": dets})
        print(f"실측 {zone} 창 {pc.size}개 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    res = {"schema": SCHEMA, "kind": "bound", "createdAt": _now(), "antenna": ANTENNA, "beta": BETA, "block": BLOCK,
           "simSeeds": 200, "simSeed0": compare.CURVE_SEED0, "scenarios": list(CORE), "realRates": list(REAL_RATES),
           "seconds": round(time.perf_counter() - t0, 1), "sim": sim_rows, "real": real}
    _write(out_dir, "bound.json", res)
    return res


# --- 명령: ramp ---------------------------------------------------------------------------------------------

OUTCOMES = ("preOnset", "beforeCap", "atCap", "afterCap", "noAlarmCap", "noAlarmOpen")


def exclusive_outcomes(alarm_t, start, cap_idx):
    """창마다 결과 하나를 센다. 여섯 범주는 서로 겹치지 않고 합이 창 수다.

    alarm_t는 첫 경보 시각(없으면 nan), start는 위조 시작, cap_idx는 끈 거리가 상한에 닿은 첫 초(창 안에서 못 닿으면 −1)다.
    preOnset: 첫 경보가 시작보다 앞(위조와 상관없는 경보). beforeCap: 시작 뒤, 상한에 닿기 전(못 닿은 창은 창 끝 전).
    atCap: 상한에 닿은 그 초. afterCap: 그 뒤. noAlarmCap: 경보 없이 상한에 닿음. noAlarmOpen: 경보 없이 창이 먼저 끝남.
    capInside는 상한에 닿은 창 수, preOnsetCap은 preOnset 가운데 상한에 닿은 창 수다.
    """
    alarm_t, start, cap_idx = np.asarray(alarm_t, dtype=float), np.asarray(start, dtype=float), np.asarray(cap_idx)
    none, capped = np.isnan(alarm_t), cap_idx >= 0
    at = np.where(none, np.inf, alarm_t)
    pre = ~none & (at < start)
    post = ~none & ~pre
    out = {"preOnset": pre, "beforeCap": post & (~capped | (at < cap_idx)), "atCap": post & capped & (at == cap_idx),
           "afterCap": post & capped & (at > cap_idx), "noAlarmCap": none & capped, "noAlarmOpen": none & ~capped}
    res = {k: int(v.sum()) for k, v in out.items()}
    res.update(capInside=int(capped.sum()), preOnsetCap=int((pre & capped).sum()), n=int(alarm_t.size))
    return res


def evaluate_shapes(gps, vel, kinds, shapes, params, seed=1, cap=CAP):
    """위조 모양(shapes: [(모양, 값)])마다 탐지율, 지연, 경보 전에 끈 거리를 잰다. 탐지기마다 따로 돌린다."""
    n, length = gps.shape[0], gps.shape[1]
    start, ang = rv.spoof_plan(n, [v for _, v in shapes], seed)
    tau = np.arange(length)[None, None, :] - start[:, :, None]
    mag = np.stack([offsets(s, v, tau[:, j], cap) for j, (s, v) in enumerate(shapes)], axis=1)   # (N, M, L)
    sdir = np.stack([np.sin(ang), np.cos(ang)], axis=-1)
    spoofed = (gps[:, None] + mag[..., None] * sdir[:, :, None, :]).reshape(-1, length, 2)
    all_g = np.concatenate([gps, spoofed])
    all_v = np.concatenate([vel, np.repeat(vel, len(shapes), axis=0)])
    out = {}
    for kind in kinds:
        res = rv.run_detectors(all_g, all_v, np.array([kind] * all_g.shape[0], dtype=object), params)
        at = res["alarm_t"]
        clean, sp = at[:n], at[n:].reshape(n, len(shapes))
        hit = sp >= start
        rows = []
        for j, (s, v) in enumerate(shapes):
            i_al = np.where(hit[:, j], sp[:, j], length - 1).astype(int)
            moved = mag[np.arange(n), j, i_al]            # 경보 때(없으면 창 끝) 옮겨 놓은 거리
            capped = mag[:, j, :] >= cap - 1e-9
            reached = capped[:, -1]
            cap_idx = np.where(reached, capped.argmax(axis=1), -1)
            t_cap = (cap / v if s == "step" else math.sqrt(2 * cap / v)) + start[:, j]
            free = reached & (~hit[:, j] | (sp[:, j] >= t_cap))     # 경보 전에 상한(300 m)까지 끌었다
            delay = np.where(hit[:, j], sp[:, j] - start[:, j], np.nan)
            rows.append({"shape": s, "value": v, "detect": compare._prop(hit[:, j]),
                         "delayMedian": None if not hit[:, j].any() else float(np.nanmedian(delay)),
                         "movedMedian": float(np.median(moved)),
                         "movedP90": float(np.quantile(moved, 0.9)),
                         "capFree": compare._prop(free),
                         "outcome": exclusive_outcomes(sp[:, j], start[:, j], cap_idx)})
        out[kind] = {"falseAlarm": compare._prop(~np.isnan(clean)), "shapes": rows}
    return out, mag, start


def long_block_rows(gps, vel, shapes, start, ang, cap, block, thr):
    """위조 모양마다 긴 구간 지표가 임계값 thr를 넘는 비율. start, ang: (N, M). cap이 None이면 멈추지 않는다.

    stopInside는 창 안에서 상한에 닿아 위조가 멈춘 창의 비율이다.
    """
    length = gps.shape[1]
    tau = np.arange(length)[None, :] - start[:, :, None]                      # (N, M, L)
    sdir = np.stack([np.sin(ang), np.cos(ang)], axis=-1)
    rows = []
    for j, (s, v) in enumerate(shapes):
        mag = offsets(s, v, tau[:, j], cap)
        pc = persistent_change(gps + mag[..., None] * sdir[:, j, None, :], vel, block)
        stop = np.zeros(gps.shape[0], dtype=bool) if cap is None else mag[:, -1] >= cap - 1e-9
        rows.append({"shape": s, "value": v, "detect": compare._prop(pc > thr),
                     "median": float(np.median(pc)), "stopInside": float(stop.mean())})
    return rows


def cmd_ramp(out_dir, data_root, length, stride):
    t0 = time.perf_counter()
    gs, vs, metas = [], [], []
    for voyage in rp.DEFAULT:
        if rp.DEFAULT[voyage] != "open":
            continue
        gps, vel, meta = _real_windows(data_root, voyage, length, stride)
        if not meta:
            continue
        # 창 첫 점과 끝 점이 모두 넓은 바다인 창만 쓴다
        ok = []
        for g, m in zip(gps, meta):
            lat1, lon1 = _end_latlon(m, g[-1])
            ok.append(rp.zone_of(voyage, m["lat"], m["lon"]) == "open" and rp.zone_of(voyage, lat1, lon1) == "open")
        ok = np.array(ok)
        gs.append(gps[ok])
        vs.append(vel[ok])
        metas += [{**m, "voyage": voyage} for m, k in zip(meta, ok) if k]
    gps, vel = np.concatenate(gs), np.concatenate(vs)
    print(f"넓은 바다 {length} s 창 {len(metas)}개", file=sys.stderr, flush=True)
    name = _use_plugin("random", data_root)
    kinds = list(rv.KINDS) + [name]
    params = detectors.params_for(None, profile="random")
    res, mag, start = evaluate_shapes(gps, vel, kinds, RAMP_SHAPES, params)
    # 긴 구간 지표: 이웃한 두 구간(창 길이의 1/3)의 평균 겉보기 조류 차. 온라인 탐지기가 아니라 정보가 있는지 본다.
    block = length // 3
    natural = persistent_change(gps, vel, block)
    thr = float(np.quantile(natural, 0.95))
    ang = rv.spoof_plan(gps.shape[0], [v for _, v in RAMP_SHAPES], 1)[1]
    # 세 가지로 잰다. 위조가 상한(300 m)에서 멈추면 그 멈춤도 이웃 구간 차로 잡힌다. 멈춤 효과를 떼어 보려고
    # (1) 탐지기 시험과 같은 위조(시작 60~240 s, 상한에서 멈춤), (2) 같은 시작에 멈추지 않는 위조,
    # (3) 창 가운데 1/3에서 시작하고 멈추지 않는 위조를 같은 창과 같은 임계값으로 잰다.
    mid0 = np.round(np.random.default_rng(2).uniform(length / 3, 2 * length / 3, size=start.shape))
    variants = {"rows": (start, CAP), "rowsNoStop": (start, None), "rowsMidNoStop": (mid0, None)}
    lc = {"block": block, "threshold": float(thr), "natural": _quantiles(natural),
          "midStart": [round(length / 3), round(2 * length / 3)]}
    for key, (st, cap) in variants.items():
        lc[key] = long_block_rows(gps, vel, RAMP_SHAPES, st, ang, cap, block, thr)
    out = {"schema": SCHEMA, "kind": "ramp", "createdAt": _now(), "antenna": ANTENNA, "length": length, "stride": stride,
           "windows": len(metas), "voyages": sorted({m["voyage"] for m in metas}), "cap": CAP,
           "shapes": [list(s) for s in RAMP_SHAPES], "detectors": res, "longCheck": lc,
           "seconds": round(time.perf_counter() - t0, 1)}
    _write(out_dir, "ramp.json", out)
    return out


def _end_latlon(meta, g_end):
    """창 첫 점(위도, 경도)과 끝 점의 동쪽, 북쪽 거리(m)로 끝 점의 위도와 경도를 어림한다."""
    lat = meta["lat"] + g_end[1] / 111_320.0
    lon = meta["lon"] + g_end[0] / (111_320.0 * math.cos(math.radians(meta["lat"])))
    return lat, lon


# --- 보고서 -------------------------------------------------------------------------------------------------

LABELS = {**rp.LABELS}


def _pct(p):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율로 쓴다."""
    if p is None or (isinstance(p, dict) and p.get("rate") is None):
        return ""
    return numfmt.prop(p) + "%"


def _fx(v, nd=2):
    return "없음" if v is None else numfmt.fixed(v, nd)


def _ms(v, unit=" m/s"):
    return "없음" if v is None else f"{v:g}{unit}"


def report_md(root):
    L = ["# 위협 모델의 탐지 한계 식 확인", "",
         "docs/threat-model.md의 식을 시뮬레이터와 실측 항해로 맞춰 본 결과다(`tools/threat_bounds.py`).", ""]
    c = _read(root, "cusum.json")
    if c:
        L += [f"## 1. CUSUM 응답(τf {c['tauF']:g} s, τs {c['tauS']:g} s, δ {c['delta']:g} m/s, h {c['h']:g})", "",
              f"- 계단 응답의 꼭대기: 변화 크기의 {_fx(c['stepPeak']['value'], 3)}배, 시작 뒤 {c['stepPeak']['t']:g} s. "
              f"넓이: 변화 크기 × {numfmt.short(c['stepArea'], 1)} s.",
              f"- 잡음 없을 때 끝내 잡는 가장 느린 일정 속도 위조: {_fx(c['minStep'], 3)} m/s.",
              f"- 가속 사각지대: 가속이 δ / τs = {c['rampLimit']:.2e} m/s² 아래면 잡음 없을 때 경보가 나지 않는다.", "",
              "| 위조 속도 (m/s) | 식의 지연 | 코드(잡음 없음)의 지연 | 식의 g 최댓값 |", "|---:|---:|---:|---:|"]
        for r in c["step"]:
            L.append(f"| {r['rate']:g} | {_ms(r['formulaDelay'], ' s')} | {_ms(r['codeDelay'], ' s')} | {numfmt.short(r['formulaGmax'], 2)} |")
        L += ["", "| 가속 (m/s²) | 정상 상태 d (m/s) | 식의 지연 | 코드(잡음 없음)의 지연 |", "|---:|---:|---:|---:|"]
        for r in c["ramp"]:
            L.append(f"| {r['accel']:.0e} | {r['dSteady']:g} | {_ms(r['formulaDelay'], ' s')} | {_ms(r['codeDelay'], ' s')} |")
        m = c.get("measured")
        if m:
            det = ", ".join(f"{r:g}: {_pct(d)}" for r, d in zip(m["rates"], m["detect"]) if r <= 1.0)
            L += ["", f"잡음이 있는 시뮬레이터(민감도 분석 기준, 오경보 {_pct(m['falseAlarm'])}): 탐지율 {det}. "
                      f"지연 중앙값 0.5 m/s {m['delay05']:g} s, 1.0 m/s {m['delay10']:g} s. 90% 탐지 한계 {m['minRate']:g} m/s.", ""]
    b = _read(root, "bound.json")
    if b:
        L += ["## 2. 흉내 한계와 잰 탐지 한계", "",
              f"지속 변화: 이웃한 두 {b['block']} s 구간의 평균 겉보기 조류 차의 최댓값. 흉내 한계 = 지속 변화의 "
              f"(1 − 오경보/{b['beta']:g}) 분위수. 시뮬레이터는 가상 시나리오 5개 × 시드 {b['simSeeds']}개({b['simSeed0']}~), "
              "탐지 한계와 오경보는 민감도 분석의 재보정 값이다.", "",
              "| 프로필 | 설정 | 지속 변화 50%, 95%, 99% | 한계(오경보 5%) | CUSUM 잰 값 / 한계 | 결합 | ML | 칼만 |",
              "|---|---|---|---:|---|---|---|---|"]
        for r in b["sim"]:
            q = r["quantiles"]
            cells = []
            for k in ("cusum", "fused", "ml", "kfnis" if r["profile"] == "random" else "kfnis_ch"):
                d = r["detectors"].get(k)
                cells.append("" if not d else f"{_ms(d['minRate'], '')} / {_fx(d['bound'])}")
            label = "기준" if r["group"] == "nominal" else f"{sens.GROUPS[r['group']]['label']} {r['text']}"
            L.append(f"| {r['profile']} | {label} | {_fx(q['q50'])}, {_fx(q['q95'])}, {_fx(q['q99'])} "
                     f"| {_fx(r['bound5'])} | " + " | ".join(cells) + " |")
        L += ["", "칸은 \"잰 90% 탐지 한계 / 그 탐지기의 오경보로 구한 흉내 한계\"(m/s). 잰 값이 없으면 1.5 m/s까지 90%에 닿지 않았다.", "",
              "### 실측 항해(해역 종류별)", "",
              "| 해역 | 프로필 | 창 | 지속 변화 0.3 이상, 0.5 이상 | 50%, 95%, 99% | 탐지기: 오경보, 잰 한계 / 흉내 한계 |",
              "|---|---|---:|---|---|---|"]
        for r in b["real"]:
            q = r["quantiles"]
            dets = "; ".join(f"{LABELS.get(k, k)} {_pct(d['fa'])}, {_ms(d['minRate'], '')} / {_fx(d['bound'])}"
                             for k, d in r["detectors"].items())
            L.append(f"| {rp.ZONE_NAMES[r['zone']]} | {r['profile']} | {r['n']} | {_pct(r['share03'])}, {_pct(r['share05'])} "
                     f"| {_fx(q['q50'])}, {_fx(q['q95'])}, {_fx(q['q99'])} | {dets} |")
        L.append("")
    rm = _read(root, "ramp.json")
    if rm:
        L += [f"## 3. 가속 위조(실측 넓은 바다, {rm['length']} s 창 {rm['windows']}개, 상한 {rm['cap']:g} m)", "",
              "| 탐지기 | 위조 없는 경보 | " + " | ".join(
                  (f"{v:g} m/s" if s == "step" else f"{v:.0e} m/s²") for s, v in rm["shapes"]) + " |",
              "|---|---:|" + "---:|" * len(rm["shapes"])]
        for k, d in rm["detectors"].items():
            cells = [f"{_pct(x['detect'])}, {numfmt.short(x['movedMedian'], 1)} m, {_pct(x['capFree'])}" for x in d["shapes"]]
            L.append(f"| {LABELS.get(k, k)} | {_pct(d['falseAlarm'])} | " + " | ".join(cells) + " |")
        lc = rm["longCheck"]
        L += ["", "칸마다 \"탐지율, 경보 때(없으면 창 끝) 옮겨 놓은 거리 중앙값, 경보 전에 상한까지 끈 비율\".", ""]
        if all("outcome" in x for d in rm["detectors"].values() for x in d["shapes"]):
            first = next(iter(rm["detectors"].values()))["shapes"]
            L += ["서로 겹치지 않는 결과(창 수). 칸마다 \"시작 전 경보 / 상한 전 경보 / 상한에 닿은 초의 경보 / 상한 뒤 경보 / "
                  "경보 없이 상한 / 경보 없이 창 끝\"이고 합은 창 수다.", "",
                  "| 탐지기 | " + " | ".join((f"{v:g} m/s" if s == "step" else f"{v:.0e} m/s²") for s, v in rm["shapes"]) + " |",
                  "|---|" + "---|" * len(rm["shapes"]),
                  "| 상한에 닿은 창 | " + " | ".join(str(x["outcome"]["capInside"]) for x in first) + " |"]
            for k, d in rm["detectors"].items():
                L.append(f"| {LABELS.get(k, k)} | " + " | ".join(
                    " / ".join(str(x["outcome"][o]) for o in OUTCOMES) for x in d["shapes"]) + " |")
            L.append("")
        L += [
              f"긴 구간 지표(이웃한 두 {lc['block']} s 구간의 평균 겉보기 조류 차, 위조 없는 창의 95% 지점 "
              f"{_fx(lc['threshold'], 3)} m/s를 넘으면 잡음). 칸마다 \"넘은 비율, 지표 중앙값\"이다.", "",
              "| 위조 | " + " | ".join((f"{v:g} m/s" if s == "step" else f"{v:.0e} m/s²") for s, v in rm["shapes"]) + " |",
              "|---|" + "---:|" * len(rm["shapes"])]
        names = {"rows": "탐지기 시험과 같음(시작 60~240 s, 상한에서 멈춤)", "rowsNoStop": "같은 시작, 멈추지 않음"}
        if "midStart" in lc:
            names["rowsMidNoStop"] = f"시작 {lc['midStart'][0]}~{lc['midStart'][1]} s, 멈추지 않음"
        for key, label in names.items():
            if key in lc:
                L.append(f"| {label} | " + " | ".join(f"{_pct(x['detect'])}, {_fx(x['median'], 3)}" for x in lc[key]) + " |")
        if "rows" in lc and "stopInside" in lc["rows"][0]:
            L += ["", "창 안에서 상한에 닿아 위조가 멈춘 비율(첫 줄): " +
                  ", ".join(f"{(str(v) + ' m/s') if s == 'step' else f'{v:.0e} m/s²'} {_pct(x['stopInside'])}"
                            for (s, v), x in zip(rm["shapes"], lc["rows"]))]
        L.append("")
    return "\n".join(L)


# --- 공통 ---------------------------------------------------------------------------------------------------

def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _write(out_dir, name, obj):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print(f"{path}를 썼습니다", file=sys.stderr)


def _read(root, name):
    path = os.path.join(root, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "results")
    ap = argparse.ArgumentParser(prog="threat_bounds", description="위협 모델의 탐지 한계 식을 확인한다")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("cusum", "bound", "ramp"):
        p = sub.add_parser(name)
        p.add_argument("-o", "--out", default=os.path.join(root, "threat"))
        p.add_argument("--sensitivity", default=os.path.join(root, "sensitivity"), help="민감도 분석 결과 폴더")
        p.add_argument("--data", default=root, help="ncei-<번호>/track.csv와 bench-kf가 있는 폴더")
        p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
        p.add_argument("--length", type=int, default=1800, help="ramp: 창 길이(s)")
        p.add_argument("--stride", type=int, default=900, help="ramp: 창 간격(s)")
        p.add_argument("--antenna", choices=("past", "whole"), default="past",
                       help="실측 창의 안테나 위치: past는 창마다 그 앞 자료로, whole은 항해 자료 전체로 잰다")
    p = sub.add_parser("report")
    p.add_argument("root", nargs="?", default=os.path.join(root, "threat"))
    args = ap.parse_args(argv)
    global ANTENNA
    ANTENNA = getattr(args, "antenna", ANTENNA)
    if args.cmd == "cusum":
        cmd_cusum(args.out, args.sensitivity)
    elif args.cmd == "bound":
        cmd_bound(args.out, args.sensitivity, args.data, args.jobs)
    elif args.cmd == "ramp":
        cmd_ramp(args.out, args.data, args.length, args.stride)
    else:
        text = report_md(args.root)
        with open(os.path.join(args.root, "report.md"), "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{args.root}/report.md를 썼습니다", file=sys.stderr)


if __name__ == "__main__":
    main()
