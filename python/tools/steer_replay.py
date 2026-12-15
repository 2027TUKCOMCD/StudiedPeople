#!/usr/bin/env python3
"""조타 되먹임이 있는 실측 재생(docs/real-data.md §24).

지금까지의 실측 재생은 기록된 GNSS 위치에 위조를 더하기만 했다. 배는 기록된 대로 간다. 실제 배는 자동조타가
수신기 위치를 계획한 항적에 맞춘다. 그래서 위조가 옆으로 민 만큼 배가 반대쪽으로 실제로 벗어난다. 경보 뒤에는
추측항법의 오차만큼 벗어난다. 이 도구는 기록된 항해에 그 반응을 더해 다시 돌린다.

기록에서 오는 것: GNSS 위치(계획한 항적이고, 위조가 없을 때의 참 위치다), 자이로와 속력계의 추측 항법 속도.
둘의 차(조류, 바람, 센서 오차)는 기록 그대로 남는다.
모형에서 오는 것: 항로 추종(앞보기 거리 300 m), 자동조타기와 타, 선회. 시뮬레이터의 값이다(sim.run_batch,
dynamics.ShipDynamics).

스텝마다 다음을 한다.

1. 침로가 기록보다 Δψ만큼 돌아가 있으면 대수 속도 벡터가 그만큼 돈다. 참 위치는 기록에서 δ만큼 벗어난다.
       δ ← δ + (1 + ε)(R(Δψ) v − v)        v: 기록된 추측 항법 속도, ε: 속력계 눈금 오차(기본 0)
2. 수신기 위치 = 기록 위치 + δ + 위조. 추측 항법 속도 = R(Δψ) v. 탐지기는 이 둘을 받는다.
3. 배가 믿는 위치는 경보 전에는 수신기 위치이고, 경보 뒤에는 탐지기의 추측항법 위치다(Detector.update).
4. 믿는 위치가 계획한 항적에서 옆으로 벗어난 거리 e로 침로 명령을 낸다. Δψ 명령 = atan2(−e, 앞보기 거리).
5. 자동조타기, 타, 선회를 한 스텝 돌려 다음 Δψ를 얻는다.

되먹임을 끄면(Δψ = 0) §13의 재생과 같다. 창, 위조, 임계값은 post_alarm.py와 같다(탐지 구간 540 s와 그 뒤 1,200 s,
CUSUM, 해역 종류로 고른 임계값, 위조 0.3, 0.5, 1.0 m/s, 300 m에서 멈춤).

재는 것은 넷이다.

1. 되먹임이 탐지율과 경보 시각을 바꾸는가.
2. 경보가 날 때 배가 계획한 항적에서 실제로 얼마나 벗어나 있는가. 되먹임 없는 재생은 위조가 옮긴 거리만 알았다.
3. 경보 뒤 추측항법으로 갈 때 배가 실제로 얼마나 벗어나는가(위조를 잡은 뒤와 오경보 뒤).
4. 못 잡은 위조에서 배가 얼마나 벗어나는가.

값은 결과를 보기 전에 정했다. 견주는 설정은 다섯이다.

- open: 되먹임 없음(지금까지의 재생).
- closed: 되먹임 있음. 앞보기 거리 300 m, 시뮬레이터의 배(선회 지연 13 s).
- slow: 앞보기 거리 600 m, 느린 배(선회 지연 30 s, 타 효과 절반).
- logPlus, logMinus: closed에 속력계 눈금 오차 ε = +0.05, −0.05. 배가 실제로 움직인 만큼을 추측 항법이 다 보지 못한다.

한 항해의 창 82개로 처음 돌려 본 뒤, 전체를 돌리기 전에 더한 것은 둘이다. 방어 없음(closed와 같은 설정에서 탐지기를
끄고 수신기 위치를 끝까지 따른다. 값은 closed의 경보 시각에서 고른다)과, 경보 전 침로 변화가 20도를 넘은 창의 수다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/steer_replay.py -o ../results/steer-replay
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors, numfmt  # noqa: E402
from spoofguard.dynamics import ShipDynamics  # noqa: E402

import post_alarm as pa  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402

SCHEMA = "spoofguard.steer-replay/1"
LENGTH, TAIL, STRIDE = pa.LENGTH, pa.TAIL, pa.STRIDE
RATES = pa.RATES
HORIZONS = pa.HORIZONS
CAP = pa.CAP
ZONES = pa.ZONES
LOOKAHEAD = 300.0            # m, 항로 추종의 앞보기 거리(sim.run_batch와 같다)
NORMAL_BASE = 15             # s, 계획한 항적의 방향을 잡는 앞뒤 구간
SLOW_SHIP = {"T": 30.0, "K": 0.06, "kd": 40.0}
VARIANTS = {
    "open": {"feedback": False},
    "closed": {"feedback": True},
    "slow": {"feedback": True, "lookahead": 600.0, "ship": SLOW_SHIP},
    "logPlus": {"feedback": True, "log_err": 0.05},
    "logMinus": {"feedback": True, "log_err": -0.05},
}
VLAB = {"open": "되먹임 없음", "closed": "되먹임 있음", "slow": "앞보기 600 m, 느린 배",
        "logPlus": "속력계 오차 +5%", "logMinus": "속력계 오차 −5%"}
UNDEFENDED = "undefended"   # closed와 같은 설정에서 탐지기를 끈 실행
BIG_TURN = 20.0             # 도, 변침으로 세는 침로 변화(frame_split.TURN_DEG와 같다)
B = pa.B
CHUNK = 256
UTC = datetime.timezone.utc


# --- 한 묶음을 돌린다 --------------------------------------------------------------------------------------------

def rotate(v, deg):
    """속도 벡터(동, 북)를 침로가 deg도 늘어난 쪽(시계 방향)으로 돌린다. v: (..., 2), deg: (...)."""
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    return np.stack([v[..., 0] * c + v[..., 1] * s, -v[..., 0] * s + v[..., 1] * c], axis=-1)


def track_normal(gps, vel, base=NORMAL_BASE):
    """계획한 항적(기록된 GNSS 위치)의 오른쪽 법선 (N, L, 2). 앞뒤 base초의 위치 차로 방향을 잡는다.

    그 사이에 5 m도 가지 않은 곳은 추측 항법 속도의 방향을 쓴다.
    """
    length = gps.shape[1]
    i = np.arange(length)
    d = gps[:, np.clip(i + base, 0, length - 1)] - gps[:, np.clip(i - base, 0, length - 1)]
    slow = np.hypot(d[..., 0], d[..., 1]) < 5.0
    d = np.where(slow[..., None], vel, d)
    norm = np.maximum(np.hypot(d[..., 0], d[..., 1]), 1e-9)
    fwd = d / norm[..., None]
    return np.stack([fwd[..., 1], -fwd[..., 0]], axis=-1)


def simulate(gps, vel, h, offset, feedback=True, lookahead=LOOKAHEAD, ship=None, log_err=0.0):
    """실행 R개를 되먹임과 함께 돌린다.

    gps, vel: 기록 (R, L, 2). h: CUSUM 임계값 (R,). offset: 위조가 수신기 위치에 더하는 값 (R, L, 2).
    반환: alarm(첫 경보 스텝, 없으면 -1), delta(참 위치 − 기록 위치, (R, L, 2)), believed(배가 믿는 위치 (R, L, 2)),
    dpsi(기록보다 돌아간 침로, 도 (R, L)).
    """
    r, length = gps.shape[0], gps.shape[1]
    normal = track_normal(gps, vel)
    det = detectors.Detector(r, "cusum", True, cusum_h=np.asarray(h, dtype=float), dt=1.0)
    boat = ShipDynamics(r, 0.0, ship)
    calm = np.zeros((r, 2))
    dpsi = np.zeros(r)
    delta = np.zeros((r, 2))
    out_delta = np.zeros((r, length, 2))
    out_bel = np.zeros((r, length, 2))
    out_dpsi = np.zeros((r, length))
    for i in range(length):
        v_meas = rotate(vel[:, i], dpsi)
        if i > 0:
            delta = delta + (1.0 + log_err) * (v_meas - vel[:, i])
        fix = gps[:, i] + delta + offset[:, i]
        est = det.update(float(i), fix, v_meas)
        believed = np.where(det.alarmed[:, None], est, fix)
        out_delta[:, i], out_bel[:, i], out_dpsi[:, i] = delta, believed, dpsi
        if feedback:
            e = ((believed - gps[:, i]) * normal[:, i]).sum(axis=1)
            boat.step(1.0, np.degrees(np.arctan2(-e, lookahead)), calm)
            dpsi = (boat.hdg + 180.0) % 360.0 - 180.0
    alarm = np.where(np.isnan(det.alarm_t), -1, np.nan_to_num(det.alarm_t)).astype(int)
    return {"alarm": alarm, "delta": out_delta, "believed": out_bel, "dpsi": out_dpsi, "normal": normal}


def summarise(sim, gps, mag, length=LENGTH, horizons=HORIZONS, alarm=None):
    """실행마다의 값. 경보는 탐지 구간(length) 안의 것만 센다.

    alarm을 주면 그 경보 시각으로 값을 고른다(방어가 없는 실행을 방어가 있는 실행의 경보 시각에서 볼 때).

    dev: 계획한 항적에서 옆으로 벗어난 거리(m). off: 기록 위치에서 벗어난 거리(m). nav: 믿는 위치의 오차(m).
    At이 붙은 값은 경보 뒤 horizons초의 값 (R, H)이고, 탐지 구간 안에 경보가 없으면 nan이다.
    """
    r, total = gps.shape[0], gps.shape[1]
    rows = np.arange(r)
    delta, normal = sim["delta"], sim["normal"]
    dev = np.abs((delta * normal).sum(axis=2))
    off = np.hypot(delta[..., 0], delta[..., 1])
    nav = sim["believed"] - gps - delta
    nav = np.hypot(nav[..., 0], nav[..., 1])
    a = sim["alarm"] if alarm is None else np.asarray(alarm)
    caught = (a > 0) & (a < length)
    i_a = np.where(caught, a, length - 1)
    t_h = np.minimum(i_a[:, None] + np.asarray(horizons)[None, :], total - 1)
    pick = lambda x: np.where(caught[:, None], x[rows[:, None], t_h], np.nan)
    upto = np.arange(total)[None, :] <= i_a[:, None]
    return {"alarm": np.where(caught, a, -1), "alarmAny": a,
            "devAt": pick(dev), "offAt": pick(off), "navAt": pick(nav), "spoofAt": pick(mag),
            "devPre": np.where(upto, dev, 0.0).max(axis=1),               # 경보까지(없으면 탐지 구간 끝까지)의 최댓값
            "devEnd": dev[:, length - 1], "devLast": dev[:, total - 1], "devMax": dev.max(axis=1),
            "turnPre": np.where(upto, np.abs(sim["dpsi"]), 0.0).max(axis=1)}


def run_chunk(gps, vel, h, start, ang, rates, variants):
    """창 묶음 하나를 설정마다 돌린다. 실행은 (위조 없음 n개, 위조 n × m개) 순서다."""
    n, total = gps.shape[0], gps.shape[1]
    m = len(rates)
    spoofed, mag = pa.spoof(gps, start, ang, rates)
    offset = np.concatenate([np.zeros_like(gps), (spoofed - gps[:, None]).reshape(-1, total, 2)])
    all_g = np.concatenate([gps, np.repeat(gps, m, axis=0)])
    all_v = np.concatenate([vel, np.repeat(vel, m, axis=0)])
    all_h = np.concatenate([h, np.repeat(h, m)])
    all_mag = np.concatenate([np.zeros((n, total)), mag.reshape(-1, total)])
    out = {}
    for name, cfg in variants.items():
        sim = simulate(all_g, all_v, all_h, offset, **cfg)
        out[name] = summarise(sim, all_g, all_mag)
    if "closed" in out:
        # 방어 없음: 탐지기를 끄고 수신기 위치를 끝까지 따른다. 값은 closed의 경보 시각에서 고른다
        sim = simulate(all_g, all_v, np.full(all_h.shape, np.inf), offset, **variants["closed"])
        out[UNDEFENDED] = summarise(sim, all_g, all_mag, alarm=out["closed"]["alarmAny"])
    return out


# --- 요약 --------------------------------------------------------------------------------------------------------

def share_diff(a, b, boot):
    """참인 몫의 차(a − b)와 블록 재표집 95% 구간. a, b: 창마다의 참/거짓."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    if d.size == 0:
        return None
    w = boot.w[:, boot.inv]
    tot = w.sum(axis=1)
    ok = tot > 0
    return {"diff": float(d.mean()), "ci": rs.interval((w[ok] @ d) / tot[ok])}


class SubBoot:
    """창의 일부만 볼 때의 재표집. 가중치는 전체 창의 것에서 고른다."""

    def __init__(self, boot, mask):
        self.w = boot.w
        self.inv = boot.inv[mask]


def analyse(parts, voy, t0, zone, start, rates, b=B, variants=VARIANTS):
    n, m = voy.size, len(rates)

    def rows_of(key, name):
        """(위조 없음 n, 위조 n × m) 묶음들을 (N, 1 + m, ...)로 잇는다."""
        chunks = []
        for p in parts:
            arr = p[name][key]
            k = arr.shape[0] // (1 + m)
            chunks.append(np.concatenate([arr[:k, None], arr[k:].reshape((k, m) + arr.shape[1:])], axis=1))
        return np.concatenate(chunks)

    names = list(variants) + ([UNDEFENDED] if UNDEFENDED in parts[0] else [])
    val = {name: {key: rows_of(key, name) for key in parts[0][name]} for name in names}
    boot = pa.Boot(voy, t0, b) if b else None
    win = np.arange(n)
    k_of = {hh: k for k, hh in enumerate(HORIZONS)}
    res = {"windows": {"all": int(n), **{z: int((zone == z).sum()) for z in ZONES}}, "variants": list(variants),
           "falseAlarm": {}, "spoof": []}

    def at(x, sel, hh, ci=False):
        return pa.dist(x[sel][:, k_of[hh]], win[sel], boot if ci else None)

    # 위조 없음: 오경보와 그 뒤에 배가 벗어나는 거리
    for zname, zm in pa.by_zone(zone).items():
        if not zm.any():
            continue
        cell = {"windows": int(zm.sum()), "variants": {}}
        for name in variants:
            v = val[name]
            fa = v["alarm"][:, 0] > 0
            sel = zm & fa
            cell["variants"][name] = {
                "rate": pa.share(fa[zm]),
                "dev": [at(v["devAt"][:, 0], sel, hh, ci=hh == 600) for hh in HORIZONS],
                "off": [at(v["offAt"][:, 0], sel, hh) for hh in HORIZONS],
                "nav": [at(v["navAt"][:, 0], sel, hh, ci=hh == 600) for hh in HORIZONS],
                "devMax": pa.dist(v["devMax"][sel, 0])}
        res["falseAlarm"][zname] = cell

    # 위조
    for j, rate in enumerate(rates):
        entry = {"rate": rate, "zones": {}}
        for zname, zm in pa.by_zone(zone).items():
            if not zm.any():
                continue
            cell = {"windows": int(zm.sum()), "variants": {}, "diff": {}}
            hit0 = None
            for name in variants:
                v = val[name]
                a = v["alarm"][:, 1 + j]
                hit = (a > 0) & (a >= start[:, j])
                miss = a < 0
                sel = zm & hit
                if name == "open":
                    hit0 = hit
                elif boot is not None:
                    cell["diff"][name] = share_diff(hit[zm], hit0[zm], SubBoot(boot, zm))
                cell["variants"][name] = {
                    "detect": pa.share(hit[zm]), "preOnset": pa.share(((a > 0) & (a < start[:, j]))[zm]),
                    "delay": pa.dist((a - start[:, j])[sel]),
                    "spoof": [at(v["spoofAt"][:, 1 + j], sel, hh) for hh in HORIZONS],
                    "dev": [at(v["devAt"][:, 1 + j], sel, hh, ci=hh in (0, 600)) for hh in HORIZONS],
                    "off": [at(v["offAt"][:, 1 + j], sel, hh) for hh in HORIZONS],
                    "nav": [at(v["navAt"][:, 1 + j], sel, hh, ci=hh == 600) for hh in HORIZONS],
                    "devPre": pa.dist(v["devPre"][sel, 1 + j]), "turnPre": pa.dist(v["turnPre"][sel, 1 + j]),
                    "bigTurn": pa.share(v["turnPre"][sel, 1 + j] > BIG_TURN),
                    "missed": {"share": pa.share(miss[zm]), "devEnd": pa.dist(v["devEnd"][zm & miss, 1 + j]),
                               "devLast": pa.dist(v["devLast"][zm & miss, 1 + j]),
                               "devMax": pa.dist(v["devMax"][zm & miss, 1 + j])}}
            if UNDEFENDED in val and "closed" in val:
                c, u = val["closed"], val[UNDEFENDED]
                a = c["alarm"][:, 1 + j]
                sel = zm & (a > 0) & (a >= start[:, j])
                cell["undefended"] = {
                    "dev": [at(u["devAt"][:, 1 + j], sel, hh, ci=hh == 600) for hh in HORIZONS],
                    "better": [pa.share(c["devAt"][sel, 1 + j, k] < u["devAt"][sel, 1 + j, k]) for k in range(len(HORIZONS))],
                    "gain": [pa.dist((u["devAt"][:, 1 + j] - c["devAt"][:, 1 + j])[sel][:, k], win[sel], boot if hh == 600 else None)
                             for k, hh in enumerate(HORIZONS)]}
            # 두 재생이 같은 창에서 잡았을 때 경보 시각의 차
            both = zm & hit0 & ((val["closed"]["alarm"][:, 1 + j] > 0) & (val["closed"]["alarm"][:, 1 + j] >= start[:, j])) \
                if "closed" in val else np.zeros(n, dtype=bool)
            if both.any():
                dt = (val["closed"]["alarm"][:, 1 + j] - val["open"]["alarm"][:, 1 + j])[both]
                cell["alarmShift"] = {"n": int(both.sum()), "same": float((dt == 0).mean()), "within5": float((np.abs(dt) <= 5).mean()),
                                      "median": float(np.median(dt)), "p05": float(np.quantile(dt, 0.05)),
                                      "p95": float(np.quantile(dt, 0.95))}
            entry["zones"][zname] = cell
        res["spoof"].append(entry)
    return res


def check_open(gps, vel, h, start, ang, rates):
    """되먹임 없는 재생의 경보가 post_alarm의 방법으로 센 경보와 같은지 본다(창 묶음 하나)."""
    m = len(rates)
    spoofed, _ = pa.spoof(gps, start, ang, rates)
    all_g = np.concatenate([gps, spoofed.reshape(-1, gps.shape[1], 2)])
    all_v = np.concatenate([vel, np.repeat(vel, m, axis=0)])
    all_h = np.concatenate([h, np.repeat(h, m)])
    ref = pa.first_alarm(pa.trace(all_g, all_v)["g"][:, :LENGTH], all_h)
    got = run_chunk(gps, vel, h, start, ang, rates, {"open": VARIANTS["open"]})["open"]
    return bool(np.array_equal(np.where(ref > 0, ref, -1), got["alarm"])) and bool(np.nanmax(np.nan_to_num(got["devMax"])) == 0.0)


def run(data_root, b=B, windows=None, rates=RATES, chunk=CHUNK, variants=VARIANTS, check=True, h_zone=None, quiet=False):
    t_start = time.perf_counter()
    gps, vel, voy, t0, zone = windows if windows is not None else pa.collect(data_root)
    n = gps.shape[0]
    h_zone = h_zone or pa.zone_thresholds()
    h = np.array([h_zone[z] for z in zone])
    start, ang = rv.spoof_plan(n, list(rates), seed=1)
    parts = []
    for i in range(0, n, chunk):
        sl = slice(i, i + chunk)
        parts.append(run_chunk(gps[sl], vel[sl], h[sl], start[sl], ang[sl], rates, variants))
        if not quiet:
            print(f"창 {min(n, i + chunk)}/{n} {time.perf_counter() - t_start:.0f} s", file=sys.stderr, flush=True)
    res = {"schema": SCHEMA, "created": datetime.datetime.now().isoformat(timespec="seconds"), "length": LENGTH, "tail": TAIL,
           "stride": STRIDE, "rates": list(rates), "horizons": list(HORIZONS), "cap": CAP, "lookahead": LOOKAHEAD,
           "thresholds": h_zone, "bootstrap": b,
           "settings": {k: {kk: vv for kk, vv in v.items()} for k, v in variants.items()},
           "voyages": {str(v): int((voy == v).sum()) for v in np.unique(voy)}}
    res.update(analyse(parts, voy, t0, zone, start, rates, b, variants))
    if check:
        sl = slice(0, min(n, chunk))
        res["openMatchesPostAlarm"] = check_open(gps[sl], vel[sl], h[sl], start[sl], ang[sl], rates)
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 ------------------------------------------------------------------------------------------------------

ZLAB = {"all": "전체", **rp.ZONE_NAMES}


def _m(d, nd=0):
    return "-" if not d or d.get("median") is None else numfmt.fixed(d["median"], nd)


def _mp(d, nd=0):
    return "-" if not d or d.get("median") is None else f"{numfmt.fixed(d['median'], nd)} / {numfmt.fixed(d['p90'], nd)}"


def _ci(d, nd=0):
    c = d.get("medianCi") if d else None
    return "" if not c else f" ({numfmt.fixed(c[0], nd)}~{numfmt.fixed(c[1], nd)})"


def _pc(s):
    return "-" if not s or s.get("rate") is None else f"{numfmt.fixed(100 * s['rate'], 1)}% ({s['k']}/{s['n']})"


def report_md(res):
    hz = res["horizons"]
    k600, k0 = hz.index(600), hz.index(0)
    L = ["# 조타 되먹임이 있는 실측 재생", "",
         f"- 생성: {res['created']}, 창 {res['windows']['all']}개(탐지 구간 {res['length']} s와 그 뒤 {res['tail']} s), 재표집 {res['bootstrap']}번, {res['seconds']} s",
         f"- 앞보기 거리 {res['lookahead']:.0f} m. 임계값: " + ", ".join(f"{ZLAB[z]} h {numfmt.fixed(v, 1)}" for z, v in res["thresholds"].items()),
         "- 칸의 거리는 중앙값 / 90% 지점(m)이다. 괄호는 중앙값의 블록 재표집 95% 구간이다.",
         "- 벗어난 거리는 배의 참 위치가 계획한 항적(기록된 항적)에서 옆으로 벗어난 거리다."]
    if "openMatchesPostAlarm" in res:
        L.append(f"- 되먹임 없는 재생의 경보가 post_alarm.py의 방법으로 센 값과 같은지(첫 묶음): {'같다' if res['openMatchesPostAlarm'] else '다르다'}")
    L += ["", "## 탐지율", "", "| 해역 | 속도 (m/s) | " + " | ".join(VLAB[v] for v in res["variants"]) + " | 되먹임 있음 − 없음 (%p) |",
          "|---|---:|" + "---|" * (len(res["variants"]) + 1)]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            d = cell["diff"].get("closed")
            dtxt = "-" if not d else f"{numfmt.fixed(100 * d['diff'], 1)} ({numfmt.fixed(100 * d['ci'][0], 1)}~{numfmt.fixed(100 * d['ci'][1], 1)})"
            L.append(f"| {ZLAB[z]} | {entry['rate']:g} | " + " | ".join(_pc(cell["variants"][v]["detect"]) for v in res["variants"]) + f" | {dtxt} |")
    L += ["", "두 재생이 같은 창에서 잡았을 때, 경보 시각의 차(되먹임 있음 − 없음, s):", "",
          "| 해역 | 속도 (m/s) | 창 | 같은 초 % | 5 s 안 % | 중앙값 | 5%~95% |", "|---|---:|---:|---:|---:|---:|---|"]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            s = cell.get("alarmShift")
            if s:
                L.append(f"| {ZLAB[z]} | {entry['rate']:g} | {s['n']} | {numfmt.fixed(100 * s['same'], 1)} | {numfmt.fixed(100 * s['within5'], 1)} | {numfmt.fixed(s['median'], 0)} | {numfmt.fixed(s['p05'], 0)}~{numfmt.fixed(s['p95'], 0)} |")
    L += ["", "## 위조를 잡았을 때 배가 벗어난 거리", "",
          "경보가 날 때까지(되먹임 있음). 위조가 옮긴 거리는 수신기 위치가 옮겨진 거리이고, 되먹임 없는 재생이 알던 값이다.", "",
          "| 해역 | 속도 (m/s) | 잡은 창 | 지연 (s) | 위조가 옮긴 거리 | 벗어난 거리 | 침로 변화 (도) | 침로 변화가 20도를 넘은 창 |",
          "|---|---:|---:|---:|---|---|---|---|"]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            c = cell["variants"].get("closed")
            if c:
                L.append(f"| {ZLAB[z]} | {entry['rate']:g} | {c['detect']['k']} | {_m(c['delay'])} | {_mp(c['spoof'][k0])} | {_mp(c['dev'][k0])}{_ci(c['dev'][k0])} | "
                         f"{_mp(c['turnPre'], 1)} | {_pc(c['bigTurn'])} |")
    k1200 = hz.index(1200)
    L += ["", "경보 뒤. 방어 없음은 탐지기를 끄고 수신기 위치를 계속 따른 같은 창의 값이다. 위조는 300 m에서 멈춘다.", "",
          "| 해역 | 속도 (m/s) | 추측항법 오차, 600 s 뒤(되먹임 없음) | 벗어난 거리, 60 s 뒤 | 300 s 뒤 | 600 s 뒤 | 1,200 s 뒤 | 방어 없음, 600 s 뒤 | 방어 없음, 1,200 s 뒤 | 방어가 나은 창, 600 s 뒤 | 1,200 s 뒤 |",
          "|---|---:|---|---|---|---|---|---|---|---|---|"]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            o, c, u = cell["variants"]["open"], cell["variants"].get("closed"), cell.get("undefended")
            if not c or not u:
                continue
            L.append(f"| {ZLAB[z]} | {entry['rate']:g} | {_mp(o['nav'][k600])}{_ci(o['nav'][k600])} | {_mp(c['dev'][hz.index(60)])} | {_mp(c['dev'][hz.index(300)])} | "
                     f"{_mp(c['dev'][k600])}{_ci(c['dev'][k600])} | {_mp(c['dev'][k1200])} | {_mp(u['dev'][k600])}{_ci(u['dev'][k600])} | {_mp(u['dev'][k1200])} | "
                     f"{_pc(u['better'][k600])} | {_pc(u['better'][k1200])} |")
    L += ["", "## 못 잡은 위조에서 배가 벗어난 거리(되먹임 있음)", "",
          "| 해역 | 속도 (m/s) | 못 잡은 창 | 탐지 구간 끝(540 s) | 기록 끝(1,740 s) | 가장 멀리 |", "|---|---:|---|---|---|---|"]
    for entry in res["spoof"]:
        for z, cell in entry["zones"].items():
            c = cell["variants"].get("closed")
            if c:
                ms = c["missed"]
                L.append(f"| {ZLAB[z]} | {entry['rate']:g} | {_pc(ms['share'])} | {_mp(ms['devEnd'])} | {_mp(ms['devLast'])} | {_mp(ms['devMax'])} |")
    L += ["", "## 오경보 뒤에 배가 벗어난 거리", "",
          "| 해역 | 오경보 | 추측항법 오차, 600 s 뒤(되먹임 없음) | 벗어난 거리, 60 s 뒤 | 300 s 뒤 | 600 s 뒤 | 1,200 s 뒤 | 가장 멀리 |", "|---|---|---|---|---|---|---|---|"]
    for z, cell in res["falseAlarm"].items():
        o, c = cell["variants"]["open"], cell["variants"].get("closed")
        if not c:
            continue
        L.append(f"| {ZLAB[z]} | {_pc(c['rate'])} | {_mp(o['nav'][k600])}{_ci(o['nav'][k600])} | {_mp(c['dev'][hz.index(60)])} | {_mp(c['dev'][hz.index(300)])} | "
                 f"{_mp(c['dev'][k600])}{_ci(c['dev'][k600])} | {_mp(c['dev'][hz.index(1200)])} | {_mp(c['devMax'])} |")
    others = [v for v in res["variants"] if v not in ("open", "closed")]
    if others:
        L += ["", "## 설정을 바꿨을 때", "", "칸은 탐지율과, 벗어난 거리의 중앙값(경보 때 / 600 s 뒤, m)이다.", "",
              "| 해역 | 속도 (m/s) | " + " | ".join(VLAB[v] for v in ["closed"] + others) + " |", "|---|---:|" + "---|" * (1 + len(others))]
        for entry in res["spoof"]:
            for z, cell in entry["zones"].items():
                cells = []
                for v in ["closed"] + others:
                    c = cell["variants"][v]
                    cells.append(f"{_pc(c['detect'])}, {_m(c['dev'][k0])} / {_m(c['dev'][k600])}")
                L.append(f"| {ZLAB[z]} | {entry['rate']:g} | " + " | ".join(cells) + " |")
        L += ["", "오경보 뒤(600 s 뒤에 벗어난 거리, 중앙값 / 90% 지점):", "", "| 해역 | " + " | ".join(VLAB[v] for v in ["closed"] + others) + " |",
              "|---|" + "---|" * (1 + len(others))]
        for z, cell in res["falseAlarm"].items():
            L.append(f"| {ZLAB[z]} | " + " | ".join(_mp(cell["variants"][v]["dev"][k600]) for v in ["closed"] + others) + " |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="조타 되먹임이 있는 실측 재생")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data-root", default=os.path.join(HERE, "..", "..", "results"))
    ap.add_argument("-b", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data_root, a.b)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "steer.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 steer.json과 report.md를 썼습니다 ({res['seconds']} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
