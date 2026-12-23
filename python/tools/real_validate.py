"""실측 항해 기록(GNSS, 자이로, 속력계)으로 탐지기를 검증한다(docs/real-data.md §7).

입력은 1 Hz로 맞춘 CSV다. 열은 t(s), lat, lon(도), hdg(도, 자이로), stw(m/s, 선수 방향 대수 속력)이고,
값이 없는 칸은 비워 둔다. tools/scs_nav.py가 NOAA 선박 SCS 원자료에서 이 파일을 만든다.

실측 기록에는 위조가 없으므로 두 가지를 잰다.
1. 오경보: 항해 중인 구간을 평가 길이(기본 540 s)의 창으로 자르고, 창마다 탐지기를 처음부터 돌린다.
   경보가 한 번이라도 난 창의 비율이 오경보율이다. 시뮬레이터의 오경보 예산(5%)도 실행 540 s당 비율이다.
2. 합성 위조 탐지: 같은 창의 GNSS 위치에 서서히 틀기를 더한다. 모양은 시뮬레이터와 같다
   (60~240 s 사이에 시작, 방향 무작위, 끄는 거리 상한 300 m). 위조 시작 뒤 경보가 난 비율과 지연을 잰다.

임계값은 시뮬레이터에서 보정한 값(detector_params.json)을 그대로 쓴다. 실측 잡음이 시뮬레이터와 다르면
오경보율이 예산에서 벗어난다. 창마다 실측 자료로 다시 맞춘 임계값(5% 분위수)도 함께 적는다.

    cd python && ../.venv/bin/python -I tools/real_validate.py track.csv -o ../results/real-validate
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import ais, detectors, plugins  # noqa: E402
from spoofguard import numfmt  # noqa: E402
from spoofguard.compare import _prop, _ci, _pct, _num  # noqa: E402

KINDS = ("rule", "cusum", "fused", "ml")
LABELS = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML"}
RATES = (0.3, 0.5, 0.8, 1.0, 1.5)
SPOOF_T0 = (60.0, 240.0)   # sim.RANDOM_PROFILE["spoof_t0"]와 같다
CAP = 300.0                # 가상 시나리오 조준의 끄는 거리 상한(m)


def load_track(path):
    """CSV → 열 배열. 숫자가 아닌 칸은 nan이다."""
    cols = {k: [] for k in ("t", "lat", "lon", "hdg", "stw")}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for k in cols:
                try:
                    cols[k].append(float(row.get(k) or "nan"))
                except ValueError:
                    cols[k].append(float("nan"))
    out = {k: np.asarray(v, dtype=float) for k, v in cols.items()}
    if out["t"].size < 2 or not np.all(np.diff(out["t"]) > 0):
        raise ValueError("t는 늘어나는 1 Hz 시각이어야 합니다")
    return out


def _unit(hdg_deg):
    h = np.radians(hdg_deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def make_windows(track, length=540, stride=270, min_speed=2.0, scale=None, ahead=None):
    """항해 중이고 값이 빠짐없는 창을 고른다. 위치는 창 첫 점을 원점으로 한 동쪽, 북쪽 거리(m)다.

    고르는 조건: 창 안의 모든 초에 위치, 침로, 속력이 있고, 대수 속력의 최솟값이 min_speed 이상이다.
    시뮬레이터의 배는 계속 항해하므로, 부두와 정박 구간은 뺀다.
    scale(초마다 한 값)이 있으면 창 첫 초의 값을 창 전체의 속력계 눈금 배율로 쓴다. 값이 없는 창은 뺀다.
    ahead(m, 한 값 또는 초마다 한 값)가 있으면 창 첫 초의 값으로 창 안의 위치를 선회 중심으로 옮긴다(move_antenna와 같은 식).
    초마다 한 값일 때 값이 없는 창은 뺀다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    one_hz = np.concatenate([[True], np.isclose(np.diff(t), 1.0)])
    gps, vel, meta = [], [], []
    i = 0
    n = t.size
    while i + length <= n:
        sl = slice(i, i + length)
        k = 1.0 if scale is None else scale[i]
        a = 0.0 if ahead is None else float(ahead if np.ndim(ahead) == 0 else ahead[i])
        if (np.isfinite(k) and np.isfinite(a) and ok[sl].all() and one_hz[i + 1:i + length].all()
                and k * stw[sl].min() >= min_speed):
            x, y = ais.latlon_to_enu(lat[sl], lon[sl], lat[i], lon[i])
            g = np.stack([x, y], axis=1)
            la0, lo0 = float(lat[i]), float(lon[i])
            if ahead is not None:
                g = g - a * _unit(hdg[sl])
                la0, lo0 = (float(c) for c in ais.enu_to_latlon(g[0, 0], g[0, 1], lat[i], lon[i]))
                g = g - g[0]
            v = k * stw[sl, None] * _unit(hdg[sl])
            gps.append(g)
            vel.append(v)
            m = {"t0": float(t[i]), "lat": la0, "lon": lo0, "scale": float(k)}   # 뒤에서 분위수와 기준값 비교에 쓰므로 반올림하지 않는다
            if ahead is not None:
                m["antenna"] = float(a)
            m.update(window_features(g, v, hdg[sl]))
            meta.append(m)
            i += stride
        else:
            i += 10
    if not gps:
        return np.zeros((0, length, 2)), np.zeros((0, length, 2)), []
    return np.stack(gps), np.stack(vel), meta


def _block_current_range(g, v, block):
    """block s마다 구한 겉보기 조류(GNSS 속도 − 속력계와 자이로 속도)의 최댓값과 최솟값의 차(벡터 크기, m/s).
    마지막 블록은 창 끝까지다(block보다 짧을 수 있다)."""
    edges = list(range(0, g.shape[0] - 1, block)) + [g.shape[0] - 1]
    if edges[-1] - edges[-2] < block // 2:      # 너무 짧은 마지막 블록은 앞 블록에 붙인다
        edges.pop(-2)
    c = np.array([(g[b] - g[a]) / (b - a) - v[a:b].mean(axis=0) for a, b in zip(edges[:-1], edges[1:])])
    return float(np.hypot(*(c.max(axis=0) - c.min(axis=0))))


def window_features(g, v, hdg_deg):
    """창 하나(위치 g, 속력계와 자이로 속도 v: (L, 2), 침로: (L,))의 특징.

    current: 창 평균 겉보기 조류(GNSS 속도 − 속력계와 자이로 속도)의 크기(m/s)
    turn: 첫 초와 마지막 초의 침로 차(도). yawMax: 10 s 평균 선회율의 최댓값(도/s)
    curRange: 60 s마다 구한 겉보기 조류의 변화 범위. GNSS 잡음이 크게 들어간다
    curRange180: 180 s마다 구한 겉보기 조류의 변화 범위. 몇 분 넘게 이어지는 변화를 본다(m/s)
    """
    length = g.shape[0]
    sog = np.hypot(*np.diff(g, axis=0).T)
    app = (g[-1] - g[0]) / (length - 1) - v[:-1].mean(axis=0)
    hu = np.unwrap(np.radians(hdg_deg))
    yaw = np.degrees(np.abs(hu[10:] - hu[:-10])).max() / 10.0
    # 반올림하지 않는다. 이 값들로 창을 나누고(0.3 m/s 이상 같은 기준) 분위수를 구한다.
    return {"stw": float(np.hypot(*v.T).mean()), "sog": float(sog.mean()),
            "current": float(np.hypot(*app)), "turn": float(np.degrees(abs(hu[-1] - hu[0]))),
            "yawMax": float(yaw), "curRange": float(_block_current_range(g, v, 60)),
            "curRange180": float(_block_current_range(g, v, 180))}


SIM_SEED0 = 300001    # 보정(1~, 400001~)과 검증(50001~) 시드와 겹치지 않는 평가 시드


def sim_windows(scenarios, seeds, seed0=SIM_SEED0, length=540, stride=270, min_speed=2.0, avoidance=True,
                profile="random"):
    """시뮬레이터의 위조 없는 실행에서 탐지기가 받는 입력(GPS, 속력계와 자이로 속도)을 기록해 창으로 자른다.

    보정과 같은 조건(평가용 교란 profile, 회피 켬, 탐지기는 항법에 영향 없음)이다. 실행 길이는 시나리오의 평가
    길이다. 가상 시나리오(540 s)는 실행 하나가 창 하나다. 실측과 같은 window_features를 붙인다.
    """
    from spoofguard import sim

    class _Recorder(detectors.Detector):
        log = []

        def update(self, t, gps, vel):
            _Recorder.log.append((np.array(gps, dtype=float), np.array(vel, dtype=float)))
            return super().update(t, gps, vel)

    gps_w, vel_w, meta = [], [], []
    orig = sim._det.Detector
    try:
        sim._det.Detector = _Recorder
        for sc in scenarios:
            n = sim.run_steps(sc)
            noise = sim.make_noise(range(seed0, seed0 + seeds), n, profile)
            _Recorder.log = []
            sim.run_batch(sc, "none", 0.0, np.arange(seeds), False, noise, avoidance=avoidance, detector="rule")
            g_all = np.stack([a for a, _ in _Recorder.log], axis=1)      # (R, 스텝, 2)
            v_all = np.stack([b for _, b in _Recorder.log], axis=1)
            for r in range(seeds):
                i = 0
                while i + length <= g_all.shape[1]:
                    g, v = g_all[r, i:i + length], v_all[r, i:i + length]
                    spd = np.hypot(*v.T)
                    if np.isfinite(g).all() and spd[1:].min() >= min_speed:
                        hdg = np.degrees(np.arctan2(v[:, 0], v[:, 1]))
                        hdg[spd < 0.1] = hdg[np.argmax(spd >= 0.1)]   # 첫 스텝은 속도 0(아직 측정 없음)
                        gps_w.append(g - g[0])
                        vel_w.append(v)
                        m = {"scenario": sc, "seed": seed0 + r, "t0": float(i)}
                        m.update(window_features(g, v, hdg))
                        meta.append(m)
                        i += stride
                    else:
                        i += 10
    finally:
        sim._det.Detector = orig
    if not gps_w:
        return np.zeros((0, length, 2)), np.zeros((0, length, 2)), []
    return np.stack(gps_w), np.stack(vel_w), meta


def fit_log(track, mask, block=60, min_speed=2.0):
    """속력계 눈금을 GNSS로 맞춘다. 블록(block s)마다 선수 방향 대지 속도 ≈ a × stw + b를 최소제곱으로 푼다.

    mask가 참인 초만 쓴다. 조류는 여러 침로와 조석 주기에 걸친 긴 구간에서 평균이 0에 가깝다고 본다(가정).
    반환: {"a", "b", "blocks", "rms"}. 시뮬레이터는 속력계 눈금 오차를 ±3%로 두므로, 실측 속력계를 그만큼 맞춘 뒤 비교한다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = mask & np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    x, y = ais.latlon_to_enu(lat, lon, np.nanmean(lat[ok]), np.nanmean(lon[ok]))
    x, y = np.asarray(x), np.asarray(y)
    along, speed = [], []
    for i in range(0, t.size - block, block):
        sl = slice(i, i + block + 1)
        if not ok[sl].all() or not np.isclose(t[i + block] - t[i], block) or stw[sl].min() < min_speed:
            continue
        h = np.radians(np.mean(np.unwrap(hdg[sl], period=360.0)))
        along.append(((x[i + block] - x[i]) * math.sin(h) + (y[i + block] - y[i]) * math.cos(h)) / block)
        speed.append(stw[sl].mean())
    if len(along) < 10:
        raise SystemExit("속력계를 맞출 블록이 10개보다 적습니다")
    A = np.stack([np.asarray(speed), np.ones(len(speed))], axis=1)
    (a, b), *_ = np.linalg.lstsq(A, np.asarray(along), rcond=None)
    rms = float(np.sqrt(np.mean((A @ [a, b] - np.asarray(along)) ** 2)))
    return {"a": float(a), "b": float(b), "blocks": len(along), "rms": rms}


def trailing_scale(track, hours, block=60, min_blocks=30, min_speed=2.0):
    """초마다, 그 초보다 앞선 hours시간의 블록으로 맞춘 속력계 눈금 배율(Σ선수 방향 대지 속도 / Σstw).

    창은 첫 초의 값을 쓰므로, 배율을 맞춘 구간과 창이 겹치지 않는다. 조류는 이 구간에서 평균이 0에 가깝다고 본다(가정).
    배가 위조 전에 몇 시간 동안 GNSS로 속력계를 맞춰 두었다가 그 값을 고정해 쓰는 경우에 해당한다.
    블록이 min_blocks개보다 적으면 nan이다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    x, y = ais.latlon_to_enu(lat, lon, np.nanmean(lat[ok]), np.nanmean(lon[ok]))
    x, y = np.asarray(x), np.asarray(y)
    ends, along, speed = [], [], []
    for i in range(0, t.size - block, block):
        sl = slice(i, i + block + 1)
        if not ok[sl].all() or not np.isclose(t[i + block] - t[i], block) or stw[sl].min() < min_speed:
            continue
        h = np.radians(np.mean(np.unwrap(hdg[sl], period=360.0)))
        ends.append(t[i + block])
        along.append(((x[i + block] - x[i]) * math.sin(h) + (y[i + block] - y[i]) * math.cos(h)) / block)
        speed.append(stw[sl].mean())
    ends, ca, cs = np.asarray(ends), np.cumsum([0.0] + along), np.cumsum([0.0] + speed)
    hi = np.searchsorted(ends, t, side="right")             # 끝이 t 이하인 블록
    lo = np.searchsorted(ends, t - hours * 3600.0 + block, side="left")
    cnt = hi - lo
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (ca[hi] - ca[lo]) / (cs[hi] - cs[lo])
    return np.where(cnt >= min_blocks, out, np.nan)


def _hp(v, w=61):
    """w개 이동 평균을 뺀 값(긴 주기의 조류를 지운다)."""
    return v - np.convolve(v, np.ones(w) / w, "same")


HP_HALF = 30     # _hp(w=61)의 반폭(표본 수)


def _local_step(lat, lon, i, j):
    """i에서 j로 간 동쪽, 북쪽 거리(m). i 지점의 WGS84 곡률 반경을 쓰므로 투영 원점이 필요 없다(수십 m에서 mm 수준)."""
    a, e2 = 6378137.0, 6.69437999014e-3
    phi = np.radians(lat[i])
    s2 = np.sin(phi) ** 2
    n_rad = a / np.sqrt(1.0 - e2 * s2)
    m_rad = a * (1.0 - e2) / (1.0 - e2 * s2) ** 1.5
    dlon = (lon[j] - lon[i] + 180.0) % 360.0 - 180.0
    return n_rad * np.cos(phi) * np.radians(dlon), m_rad * np.radians(lat[j] - lat[i])


def _antenna_terms(track, mask, step=10, min_speed=2.0, local=False):
    """step s 표본마다 (표본 시작 인덱스, 고역 통과한 옆 방향 대지 속도, 고역 통과한 선회율, 쓸 표본)을 낸다.

    local이 거짓이면 항해 평균 위치를 원점으로 한 접평면에서 거리를 잰다(fit_antenna_offset의 예전 방식).
    참이면 표본마다 그 자리의 거리를 써서 다른 시각의 위치에 기대지 않는다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = mask & np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    h = np.unwrap(np.radians(np.where(np.isfinite(hdg), hdg, 0.0)))
    idx = np.arange(0, t.size - step, step)
    good = ok[idx] & ok[idx + step] & (np.nan_to_num(stw[idx]) >= min_speed)
    hm = (h[idx] + h[idx + step]) / 2.0
    if local:
        la, lo = np.where(ok, lat, 0.0), np.where(ok, lon, 0.0)
        dx, dy = _local_step(la, lo, idx, idx + step)
    else:
        x, y = ais.latlon_to_enu(lat, lon, np.nanmean(lat[ok]), np.nanmean(lon[ok]))
        x, y = np.asarray(x), np.asarray(y)
        dx, dy = x[idx + step] - x[idx], y[idx + step] - y[idx]
    cross = (dx * np.cos(hm) - dy * np.sin(hm)) / step
    yaw = (h[idx + step] - h[idx]) / step
    return idx, _hp(np.where(good, cross, 0.0)), _hp(np.where(good, yaw, 0.0)), good


def fit_antenna_offset(track, mask, step=10, min_speed=2.0):
    """GNSS 안테나가 선회 중심보다 선수 쪽으로 몇 m 앞에 있는지(뒤면 음수) 잰다.

    배가 각속도 ω로 돌면 중심에서 선수 쪽으로 a m 떨어진 안테나는 우현 쪽으로 a × ω만큼 더 움직인다.
    step s마다 옆 방향 대지 속도와 ω를 구하고, 10분 이동 평균을 빼서 조류를 지운 뒤 최소제곱으로 a를 푼다.
    시뮬레이터에는 이 효과가 없다. 실제 배에서는 안테나 설치 위치와 선회 중 옆 미끄러짐이 합쳐진 값이다.
    mask 안의 자료를 모두 쓰므로, 자료 전체로 재면 평가 창과 그 뒤의 자료도 들어간다(past_antenna_offset 참고).
    """
    _, c, w, good = _antenna_terms(track, mask, step, min_speed)
    if good.sum() < 100:
        raise SystemExit("안테나 위치를 잴 자료가 부족합니다")
    return float((c[good] @ w[good]) / (w[good] @ w[good]))


def past_antenna_offset(track, hours=None, step=10, min_samples=100, min_speed=2.0):
    """초마다, 그 초보다 앞선 자료만으로 잰 안테나 위치(m, fit_antenna_offset과 같은 식). 표본이 모자라면 nan이다.

    표본 하나는 고역 통과 때문에 앞뒤로 HP_HALF개 표본(약 5분)의 자료를 쓴다. 그래서 그 자료가 모두 끝난 뒤에만 넣는다.
    hours가 없으면 항해 시작부터, 있으면 그 시간 안의 표본만 쓴다. 창은 첫 초의 값을 쓰므로 창 안의 자료는 들어가지 않는다.
    min_samples는 fit_antenna_offset의 최소 표본 수와 같다.
    """
    t = track["t"]
    n = t.size
    idx, c, w, good = _antenna_terms(track, np.ones(n, dtype=bool), step, min_speed, local=True)
    end_t = t[np.minimum(idx + (HP_HALF + 1) * step, n - 1)][good]
    start_t = t[np.maximum(idx - HP_HALF * step, 0)][good]
    cw = np.concatenate([[0.0], np.cumsum((c * w)[good])])
    ww = np.concatenate([[0.0], np.cumsum((w * w)[good])])
    hi = np.searchsorted(end_t, t, side="left")              # 쓰는 자료가 모두 t보다 앞선 표본
    lo = np.zeros_like(hi) if hours is None else np.minimum(np.searchsorted(start_t, t - hours * 3600.0, side="left"), hi)
    with np.errstate(invalid="ignore", divide="ignore"):
        a = (cw[hi] - cw[lo]) / (ww[hi] - ww[lo])
    return np.where(hi - lo >= min_samples, a, np.nan)


def move_antenna(track, ahead):
    """위치를 안테나에서 선회 중심으로 옮긴다(선수 방향으로 -ahead m)."""
    lat, lon, hdg = track["lat"], track["lon"], track["hdg"]
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg)
    lat0, lon0 = np.nanmean(lat[ok]), np.nanmean(lon[ok])
    x, y = ais.latlon_to_enu(lat, lon, lat0, lon0)
    h = np.radians(np.where(ok, hdg, 0.0))
    la, lo = ais.enu_to_latlon(np.asarray(x) - ahead * np.sin(h), np.asarray(y) - ahead * np.cos(h), lat0, lon0)
    out = dict(track)
    out["lat"] = np.where(ok, np.asarray(la), np.nan)
    out["lon"] = np.where(ok, np.asarray(lo), np.nan)
    return out


def spoof_plan(n_windows, rates, seed=1):
    """창 × 속도마다 위조 시작(s)과 방향(라디안). 탐지기마다 같은 값을 쓴다(짝 비교)."""
    rng = np.random.default_rng(seed)
    start = np.round(rng.uniform(*SPOOF_T0, size=(n_windows, len(rates))))
    ang = rng.uniform(0.0, 2.0 * math.pi, size=(n_windows, len(rates)))
    return start, ang


def run_detectors(gps, vel, kinds, params, scenario=None):
    """실행 R개(gps, vel: (R, L, 2))를 탐지기 종류 kinds((R,))로 돌린다."""
    r, length = gps.shape[0], gps.shape[1]
    det = detectors.Detector(r, np.asarray(kinds), True, params=params, dt=1.0, scenario=scenario)
    for i in range(length):
        det.update(float(i), gps[:, i], vel[:, i])
    return {"alarm_t": det.alarm_t.copy(), "rule_stat_max": det.rule_stat_max.copy(),
            "cusum_stat_max": det.cusum_stat_max.copy(), "ml_stat_max": det.ml_stat_max.copy(),
            "plugin_stat_max": det.plugin_stat_max.copy(), "reacq": det.reacq_alarm.copy()}


def evaluate(gps, vel, kinds=KINDS, rates=RATES, params=None, seed=1, scenario=None, budget=0.05, per_window=False):
    """오경보와 합성 위조 탐지를 잰다. 반환값은 JSON으로 쓸 수 있는 dict다.

    per_window가 참이면 탐지기마다 "_perWindow"에 창별 오경보(N)와 탐지(N, 속도) bool 배열을 더한다(JSON으로 쓰지 않는다).
    """
    p = params or detectors.PARAMS
    n, length = gps.shape[0], gps.shape[1]
    start, ang = spoof_plan(n, rates, seed)
    tau = np.arange(length)[None, None, :] - start[:, :, None]            # (N, M, L)
    mag = np.where(tau >= 0, np.minimum(CAP, np.asarray(rates)[None, :, None] * np.maximum(tau, 0)), 0.0)
    sdir = np.stack([np.sin(ang), np.cos(ang)], axis=-1)                    # (N, M, 2)
    spoofed = gps[:, None] + mag[..., None] * sdir[:, :, None, :]          # (N, M, L, 2)
    # 한 배치: 위조 없음 N개 + 위조 N × M개, 탐지기마다
    base_g = np.concatenate([gps, spoofed.reshape(-1, length, 2)])
    base_v = np.concatenate([vel, np.repeat(vel, len(rates), axis=0)])
    nb = base_g.shape[0]
    all_k = np.repeat(np.asarray(kinds, dtype=object), nb)
    res = run_detectors(np.tile(base_g, (len(kinds), 1, 1)), np.tile(base_v, (len(kinds), 1, 1)), all_k, p,
                        scenario=scenario)
    out = {"windows": n, "length": length, "rates": list(rates), "kinds": {}}
    for j, kind in enumerate(kinds):
        sl = slice(j * nb, (j + 1) * nb)
        at = res["alarm_t"][sl]
        clean = at[:n]
        sp = at[n:].reshape(n, len(rates))
        hit = sp >= start
        delay = np.where(hit, sp - start, np.nan)
        stat_key = {"rule": "rule_stat_max", "cusum": "cusum_stat_max", "ml": "ml_stat_max"}.get(kind)
        thr, h = detectors.thresholds_for(kind, params=p)
        entry = {
            "falseAlarm": _prop(~np.isnan(clean)),
            "falseAlarmWindows": [int(w) for w in np.flatnonzero(~np.isnan(clean))],
            "falseAlarmReacq": int(res["reacq"][sl][:n].sum()),
            "detect": [_prop(hit[:, m]) for m in range(len(rates))],
            "delayMedian": [None if not hit[:, m].any() else float(np.nanmedian(delay[:, m]))
                            for m in range(len(rates))],
            "threshold": (float(p["ml"]["z"]) if kind == "ml" else float(h) if kind == "cusum" else float(thr)),
        }
        if kind == "fused":
            entry["h"] = float(h)
        if per_window:
            entry["_perWindow"] = {"falseAlarm": ~np.isnan(clean), "detect": hit}
        # 실측 자료만으로 다시 맞춘 임계값: 위조 없는 창의 통계 최댓값의 (1 − 예산) 분위수
        if plugins.is_plugin(kind):
            stat_key = "plugin_stat_max"
        if stat_key:
            s = res[stat_key][sl][:n]
            s = s[np.isfinite(s)]
            entry["realThreshold"] = None if s.size == 0 else float(np.quantile(s, 1.0 - budget))
        elif kind == "fused":
            entry["realThreshold"] = {
                "rule": float(np.quantile(res["rule_stat_max"][sl][:n], 1.0 - budget)),
                "h": float(np.quantile(res["cusum_stat_max"][sl][:n], 1.0 - budget))}
        out["kinds"][kind] = entry
    return out


def report_md(res, meta, args):
    L = ["# 실측 항해 기록으로 한 탐지기 검증\n" if args.track else "# 시뮬레이터 실행을 실측과 같은 방식으로 잰 탐지기 검증\n"]
    src = (os.path.basename(args.track) if args.track
           else f"시뮬레이터 {', '.join(args.sim)}(위조 없음, {args.profile} 교란, 시드 {args.sim_seed0}부터 {args.sim_seeds}개, 회피 켬)")
    L.append(f"- 생성: {time.strftime('%Y-%m-%dT%H:%M:%S')}, 입력 {src}, "
             f"창 {res['windows']}개(길이 {res['length']} s, 간격 {args.stride} s, 대수 속력 {args.min_speed} m/s 이상)")
    cur = np.array([m["current"] for m in meta]) if meta else np.zeros(0)
    if cur.size:
        L.append(f"- 창 평균 겉보기 조류(GNSS 속도 − 속력계와 자이로 속도): 중앙값 {np.median(cur):.2f} m/s, "
                 f"90% 지점 {np.quantile(cur, 0.9):.2f} m/s, 최대 {cur.max():.2f} m/s")
    cal = res.get("logCal")
    if cal:
        side = "앞" if cal["train"] == "before" else "뒤"
        L.append(f"- 속력계 보정: stw' = {cal['a']:.3f} × stw {cal['b']:+.3f} m/s. t = {cal['split']:.0f} s {side}의 "
                 f"60 s 블록 {cal['blocks']}개로 맞췄고(잔차 RMS {cal['rms']:.2f} m/s), 창은 반대쪽에서만 잘랐다")
    ant = res.get("antenna")
    if ant:
        spread = f", 창 10~90% {ant['p10']:+.1f}~{ant['p90']:+.1f} m의 중앙값" if "p10" in ant else ""
        L.append(f"- 안테나 위치: 선회 중심보다 선수 쪽으로 {ant['ahead']:+.1f} m({ant['source']}{spread}). 위치를 선회 중심으로 옮겼다")
    tr = res.get("logTrailing")
    if tr:
        L.append(f"- 속력계 보정: 창마다 그 앞 {tr['hours']:g}시간의 GNSS로 맞춘 눈금 배율(창과 겹치지 않음). "
                 f"배율 중앙값 {tr['scaleMedian']:.3f}, 10~90% {tr['scaleP10']:.3f}~{tr['scaleP90']:.3f}")
    L.append(f"- 임계값: 시뮬레이터 보정값({args.thresholds}{', ' + args.profile + ' 프로필' if args.profile != 'random' else ''}). 위조: 서서히 틀기, 시작 60~240 s, 방향 무작위, 상한 {CAP:.0f} m, 시드 {args.seed}\n")
    L.append("## 1. 오경보\n")
    L.append("| 탐지기 | 시뮬레이터 임계값 | 오경보 (95% 구간) | 재획득 검사 경보 | 이 자료로 맞춘 5% 임계값 |")
    L.append("|---|---|---|---|---|")
    for kind, e in res["kinds"].items():
        thr = f"{e['threshold']:.2f}, h {e['h']:.2f}" if "h" in e else f"{e['threshold']:.2f}"
        rt = e.get("realThreshold")
        rts = ("없음" if rt is None else f"{rt['rule']:.2f}, h {rt['h']:.2f}" if isinstance(rt, dict) else f"{rt:.2f}")
        L.append(f"| {LABELS.get(kind, kind)} | {thr} | {_ci(e['falseAlarm'])} | {e['falseAlarmReacq']} | {rts} |")
    L.append("\n## 2. 합성 위조 탐지율과 지연 중앙값\n")
    L.append("| 탐지기 | " + " | ".join(f"{r} m/s" for r in res["rates"]) + " |")
    L.append("|---|" + "---|" * len(res["rates"]))
    for kind, e in res["kinds"].items():
        cells = [_pct(d, 0) + ("" if m is None else f" ({_num(m, ' s')})")
                 for d, m in zip(e["detect"], e["delayMedian"])]
        L.append(f"| {LABELS.get(kind, kind)} | " + " | ".join(cells) + " |")
    L.append("\n칸마다 탐지율(지연 중앙값). 위조 시작 전에 난 경보는 탐지로 세지 않는다.\n")
    L += breakdown_md(res, meta)
    return "\n".join(L)


def breakdown_md(res, meta):
    """오경보를 창의 변침과 창 안 겉보기 조류 변화로 나눈다."""
    if not meta or "curRange180" not in meta[0]:
        return []
    yaw = np.array([m["yawMax"] for m in meta])
    turn = np.array([m["turn"] for m in meta])
    cr = np.array([m["curRange180"] for m in meta])
    straight = (yaw < 0.3) & (turn < 10.0)
    groups = [("직선(선회율 < 0.3°/s, 변침 < 10°)", straight), ("변침", ~straight)]
    for lo, hi in ((0.0, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 0.5), (0.5, np.inf)):
        name = f"조류 변화 {lo:g}~{hi:g} m/s" if np.isfinite(hi) else f"조류 변화 {lo:g} m/s 이상"
        groups.append((name, (cr >= lo) & (cr < hi)))
    kinds = list(res["kinds"])
    L = ["## 3. 오경보가 난 창\n",
         "조류 변화: 창을 180 s씩 셋으로 나눠 구한 겉보기 조류(GNSS 속도 − 속력계와 자이로 속도)의 최댓값과 최솟값의 차(벡터 크기).\n",
         "| 창 | 개수 | " + " | ".join(LABELS.get(k, k) for k in kinds) + " |",
         "|---|---:|" + "---|" * len(kinds)]
    for name, m in groups:
        cells = []
        for k in kinds:
            fa = np.zeros(len(meta), dtype=bool)
            fa[res["kinds"][k]["falseAlarmWindows"]] = True
            cells.append("-" if not m.any() else numfmt.ratio(int(fa[m].sum()), int(m.sum())) + "%")
        L.append(f"| {name} | {int(m.sum())} | " + " | ".join(cells) + " |")
    L.append("")
    return L


def main(argv=None):
    ap = argparse.ArgumentParser(prog="real_validate", description="실측 항해 기록으로 탐지기를 검증한다")
    ap.add_argument("track", nargs="?", help="1 Hz CSV(t, lat, lon, hdg, stw)")
    ap.add_argument("--sim", nargs="+", help="실측 대신 이 시나리오들의 시뮬레이터 실행을 같은 방식으로 잰다")
    ap.add_argument("--sim-seeds", type=int, default=400, help="시나리오마다 시드 수")
    ap.add_argument("--sim-seed0", type=int, default=SIM_SEED0)
    ap.add_argument("-o", "--out", required=True, help="결과 폴더(report.md, result.json)")
    ap.add_argument("--length", type=int, default=540, help="창 길이(s), 기본 540(가상 시나리오 실행 길이)")
    ap.add_argument("--stride", type=int, default=270, help="창 간격(s)")
    ap.add_argument("--min-speed", type=float, default=2.0, help="창 안 대수 속력의 최솟값(m/s)")
    ap.add_argument("--thresholds", default="core", help="core(가상 시나리오 보정값) 또는 해역 이름(nyc, sf)")
    ap.add_argument("--profile", choices=("random", "channel"), default="random",
                    help="보정값을 고를 교란 프로필(channel: 좁은 수로). --sim이면 시뮬레이터 실행의 교란도 이 프로필이다")
    ap.add_argument("--rates", type=float, nargs="+", default=list(RATES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plugin", action="append", default=[], help="플러그인(모듈:클래스 또는 파일.py:클래스)")
    ap.add_argument("--plugin-params", help="bench가 쓴 plugin_params.json")
    ap.add_argument("--cal-split", type=float, help="속력계를 맞출 구간과 검증 구간을 나누는 시각 t(s)")
    ap.add_argument("--cal-train", choices=("before", "after"), default="before",
                    help="속력계를 맞출 쪽(before: t < split). 창은 반대쪽에서만 자른다")
    ap.add_argument("--antenna-offset", help="안테나가 선회 중심보다 선수 쪽으로 앞선 거리(m), auto(자료 전체에서 잰다) "
                                             "또는 past(창마다 그 앞 자료로만 잰다)")
    ap.add_argument("--antenna-hours", type=float,
                    help="past: 창 앞 이 시간(h) 안의 자료만 쓴다(없으면 항해 시작부터)")
    ap.add_argument("--cal-trailing", type=float,
                    help="창마다 그 앞 이 시간(h) 동안의 GNSS로 속력계 눈금 배율을 맞춘다(--cal-split과 같이 쓰지 않는다)")
    args = ap.parse_args(argv)

    kinds = list(KINDS)
    for spec in args.plugin:
        kinds.append(plugins.load(spec).name)
    if args.plugin_params:
        with open(args.plugin_params, encoding="utf-8") as f:
            for name, pp in json.load(f).items():
                if plugins.is_plugin(name):
                    plugins.set_params(name, pp)
    scenario = None if args.thresholds == "core" else args.thresholds
    params = detectors.params_for(scenario, profile=args.profile)
    if args.profile != "random" and params.get("profile") != args.profile:
        raise SystemExit(f"{args.profile} 프로필 보정값이 없습니다(detector_params.json의 profiles)")
    if scenario and not params.get("region"):
        raise SystemExit(f"{scenario}의 해역 보정값이 없습니다(detector_params.json의 regions)")

    if bool(args.track) == bool(args.sim):
        raise SystemExit("항해 기록 CSV와 --sim 가운데 하나만 주세요")
    if args.sim:
        if args.antenna_offset or args.cal_split is not None or args.cal_trailing:
            raise SystemExit("--sim에는 속력계와 안테나 보정을 쓰지 않습니다")
        gps, vel, meta = sim_windows(args.sim, args.sim_seeds, args.sim_seed0, args.length, args.stride,
                                     args.min_speed, profile=args.profile)
        return _finish(args, gps, vel, meta, kinds, params, scenario, None, None, None)
    track = load_track(args.track)
    ant = None
    ahead = None
    if args.antenna_hours is not None and args.antenna_offset != "past":
        raise SystemExit("--antenna-hours는 --antenna-offset past와 같이 씁니다")
    if args.antenna_offset == "past":
        ahead = past_antenna_offset(track, args.antenna_hours)
        ant = {"mode": "past", "hours": args.antenna_hours,
               "source": "창마다 그 앞 자료로 잼" + (f"(직전 {args.antenna_hours:g}시간)" if args.antenna_hours else "(항해 시작부터)")}
    elif args.antenna_offset:
        if args.antenna_offset == "auto":
            whole = np.ones(track["t"].size, dtype=bool)
            ant = {"ahead": fit_antenna_offset(track, whole), "source": "자료 전체에서 잼"}
        else:
            ant = {"ahead": float(args.antenna_offset), "source": "주어진 값"}
        track = move_antenna(track, ant["ahead"])
    cal = None
    if args.cal_split is not None:
        train = track["t"] < args.cal_split if args.cal_train == "before" else track["t"] >= args.cal_split
        cal = fit_log(track, train, min_speed=args.min_speed)
        cal.update(split=args.cal_split, train=args.cal_train)
        track["stw"] = np.where(train, np.nan, cal["a"] * track["stw"] + cal["b"])
    scale = None
    if args.cal_trailing:
        if cal:
            raise SystemExit("--cal-split과 --cal-trailing은 같이 쓰지 않습니다")
        scale = trailing_scale(track, args.cal_trailing, min_speed=args.min_speed)
    gps, vel, meta = make_windows(track, args.length, args.stride, args.min_speed, scale=scale, ahead=ahead)
    if ahead is not None and meta:
        q = np.quantile([m["antenna"] for m in meta], [0.1, 0.5, 0.9])
        ant.update(ahead=float(q[1]), p10=float(q[0]), p90=float(q[2]))
    _finish(args, gps, vel, meta, kinds, params, scenario, cal, ant, scale)


def _finish(args, gps, vel, meta, kinds, params, scenario, cal, ant, scale):
    """창을 평가하고 result.json과 report.md를 쓴다."""
    if not meta:
        raise SystemExit("조건에 맞는 창이 없습니다(값이 빠졌거나 배가 느림)")
    t0 = time.perf_counter()
    res = evaluate(gps, vel, kinds, args.rates, params, args.seed, scenario)
    res["seconds"] = round(time.perf_counter() - t0, 1)
    if cal:
        res["logCal"] = cal
    if ant:
        res["antenna"] = ant
    if scale is not None:
        k = np.array([m["scale"] for m in meta])
        res["logTrailing"] = {"hours": args.cal_trailing, "scaleMedian": float(np.median(k)),
                              "scaleP10": float(np.quantile(k, 0.1)), "scaleP90": float(np.quantile(k, 0.9))}
    res["windowMeta"] = meta
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res, meta, args))
    print(f"{args.out}에 report.md, result.json을 썼습니다(창 {len(meta)}개, {res['seconds']}초)", file=sys.stderr)


if __name__ == "__main__":
    main()
