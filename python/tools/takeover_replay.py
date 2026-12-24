#!/usr/bin/env python3
"""실제 위조 시험에서 수신기가 붙잡히는 구간을 재고 실측 항해에 얹는다.

  python -I tools/takeover_replay.py --record ../results/sayyaf24/data -o ../results/takeover-replay

자료는 Sayyaf, Ortiz, Renaudin의 JammerTest 2024 기록이다(Zenodo 10.5281/zenodo.15911589, GPL-3.0-or-later).
--record는 압축을 푼 폴더다. 시나리오 폴더마다의 u-blox NAV-PVT 표(nav_pvt.csv)만 읽는다.

이 자료에는 느린 드리프트 시험이 없다. 시험은 큰 뜀, 가상 주행, 가상 비행이다. 다만 서 있는 수신기가 위조
신호에 붙잡히는 동안 보고 위치가 뜀 없이 천천히 끌려간 구간이 셋 있다(SEGMENTS). 이 도구는 그 구간을 쓴다.

  1. 구간의 거동을 잰다: 끌린 길이와 속도, 가장 큰 1초 변위, 수신기가 보고한 정확도, 위성 수.
  2. 기록된 위치와 속도 0을 탐지기 넷에 그대로 준다(서 있는 수신기).
  3. 구간의 변위를 실측 열두 항해의 창에 얹는다. 창, 위조 시작, 방향은 spoof_replay.py와 같다.
     세 모양을 견준다. 탐지는 끌린 구간이 끝나기 전의 경보만 센다(창이 먼저 끝나면 창 끝까지).
       line   끝점이 같은 직선 드리프트(지금의 주입 모형)
       knots  기록을 30초마다 짚어 곧게 이은 꺾은선(30초보다 느린 속도와 방향의 변화는 남고 1초 떨림은 없다)
       rec    기록 그대로

끌린 구간의 끝(span)은 첫 뜀이나 위치를 잃은 때보다 앞에서 변위가 가장 큰 초다.

변위의 기준은 둘이다. 수신기의 오차(net, perMinute, 경보 때의 변위)는 시작 앞 QUIET초의 중앙값에서 잰다.
항해에 얹는 변위는 시작 초의 위치에서 잰다(replayNet, replaySpeed, replayBearing). 위조가 시작될 때 얹는 변위가
0이어야 하기 때문이다. 직선의 속도와 방향, 기록을 돌리는 각은 뒤의 것을 쓴다.
"""
import argparse
import csv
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

import frame_split as fs  # noqa: E402
import post_alarm as pa  # noqa: E402
import real_validate as rv  # noqa: E402
import spoof_replay as sr  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.takeover-replay/1"
LENGTH = sr.LENGTH
LEAD = 300                       # s, 서 있는 기록에서 위조 앞에 두는 조용한 구간. 기록이 짧으면 있는 만큼만 쓴다
QUIET = 60                       # s, 참 위치를 재는 구간(위조 바로 앞)
STEP_FLOOR = sr.STEP_FLOOR       # m, 이 값 이상인 1초 변위를 뜀으로 센다
MAX_FILL = sr.MAX_FILL           # s, 이보다 긴 끊김은 잇지 않는다
KNOT = 30                        # s, 떨림을 뺀 꺾은선의 마디 간격
KNOT_HALF = 2                    # s, 마디의 값은 앞뒤 이만큼의 중앙값이다(처음과 끝의 마디는 그 초의 값)
SHAPES = ("line", "knots", "rec")
KINDS = sr.KINDS
PROFILES = sr.PROFILES
# 시각은 파일의 real_time이다(수신기의 GPS 시각). 구간의 시작은 위성 수가 줄고 보고 정확도가 나빠지기 시작한 때다.
# 재밍: 2.3.15와 2.3.10은 scenario.json의 설명이 재밍이 없다고 적고, 같은 파일의 시험 로그는 그 구간을
# "Initial jamming"이라고 적는다. 어느 쪽이 맞는지 확인하지 못했다. 2.1.1은 설명과 로그가 모두 재밍을 적는다.
SEGMENTS = (
    {"id": "heli", "test": "2.3.15", "folder": "2.3.15,2.3.12", "onset": "14:57:35",
     "what": "가상 비행, GPS와 Galileo의 모든 대역, 재밍 여부는 설명과 로그가 다름"},
    {"id": "drive", "test": "2.3.10", "folder": "2.3.10,2.3.11", "onset": "13:55:35",
     "what": "가상 주행, GPS와 Galileo의 모든 대역, 재밍 여부는 설명과 로그가 다름"},
    {"id": "ramp", "test": "2.1.1", "folder": "2.1.1", "onset": "07:31:05",
     "what": "큰 위치와 시각 뜀, 약한 재밍과 함께 출력을 서서히 올림"},
)


# --- 기록 읽기 ---------------------------------------------------------------------------------------------

def _degrees(v):
    """이 자료의 lat, lon은 도에 1e-7을 한 번 더 곱한 값이다. 도로 되돌린다."""
    return v * 1e7 if abs(v) < 1e-3 else v


def _second_of_day(text):
    """'2024-09-11 14:57:35.800000' → 그날의 초."""
    return int(text[11:13]) * 3600 + int(text[14:16]) * 60 + int(text[17:19])


def clock_to_second(clock):
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def load_pvt(path):
    """nav_pvt.csv를 1초 격자로 읽는다. 반환: {"t0", "lat", "lon", "valid", "hacc", "nsv"}. 빈 초와 3차원 해가 없는 초는 valid가 거짓이다."""
    rows = []
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            try:
                rows.append((_second_of_day(row["real_time"]), _degrees(float(row["lat"])), _degrees(float(row["lon"])),
                             int(float(row["fixType"])), float(row["hAcc"]), int(float(row["numSV"]))))
            except (KeyError, ValueError, IndexError):
                continue
    if not rows:
        raise SystemExit(f"{path}에서 읽을 수 있는 줄이 없습니다")
    t0 = rows[0][0]
    size = max(r[0] for r in rows) - t0 + 1
    out = {"t0": t0, "lat": np.full(size, np.nan), "lon": np.full(size, np.nan), "valid": np.zeros(size, dtype=bool),
           "hacc": np.full(size, np.nan), "nsv": np.full(size, np.nan)}
    for sec, lat, lon, fix, hacc, nsv in rows:
        i = sec - t0
        if i < 0:
            continue
        out["hacc"][i], out["nsv"][i] = hacc, nsv
        if fix >= 3 and np.isfinite(lat) and np.isfinite(lon):
            out["lat"][i], out["lon"][i], out["valid"][i] = lat, lon, True
    return out


def find_pvt(root, folder):
    """서 있는 수신기의 위조 시나리오 가운데 이름이 folder인 폴더의 nav_pvt.csv."""
    hits = [os.path.join(dp, "nav_pvt.csv") for dp, _, fn in os.walk(root)
            if os.path.basename(dp) == folder and "nav_pvt.csv" in fn and "stationary" in dp.split(os.sep)]
    if len(hits) != 1:
        raise SystemExit(f"{root}에서 {folder}의 nav_pvt.csv를 하나로 찾지 못했습니다({len(hits)}개)")
    return hits[0]


def hold(v, valid):
    """valid가 거짓인 초를 바로 앞의 값으로 채운다. 맨 앞의 빈 값은 첫 값으로 채운다."""
    v = np.asarray(v, dtype=float).copy()
    idx = np.where(valid, np.arange(v.size), -1)
    np.maximum.accumulate(idx, out=idx)
    first = int(np.argmax(valid))
    idx[idx < 0] = first
    return v[idx]


def cut_segment(pvt, onset_clock, lead=LEAD, tail=LENGTH, quiet=QUIET):
    """위조 시작 앞 lead초와 뒤 tail초의 변위(m). 참 위치는 시작 바로 앞 quiet초의 중앙값이다.

    반환: {"lead", "padded", "filled", "e", "n", "valid", "hacc", "nsv"}(길이 lead + tail, 시작은 인덱스 lead).
    위치가 없는 초는 spoof_replay.py와 같이 다룬다. MAX_FILL초 이하의 끊김은 앞뒤 값으로 곧게 잇는다(filled).
    더 긴 끊김은 nan으로 남는다. 탐지기는 그 초를 GNSS가 끊긴 것으로 받는다. valid는 nan이 아닌 초다.
    기록이 시작보다 lead초 앞서지 않으면 lead를 있는 만큼으로 줄인다.
    기록이 tail초보다 먼저 끝나면 마지막 값을 이어 길이를 맞추고, 이은 초 수를 padded에 적는다.
    """
    k = clock_to_second(onset_clock) - pvt["t0"]
    lead = min(lead, k)
    a, b = k - lead, min(k + tail, pvt["lat"].size)
    padded = k + tail - b
    if lead < quiet or b - k < tail // 2:
        raise SystemExit(f"기록이 {onset_clock} 앞 {quiet}초와 뒤 {tail // 2}초를 덮지 못합니다")
    q = slice(k - quiet, k)
    if pvt["valid"][q].sum() < quiet // 2:
        raise SystemExit(f"{onset_clock} 앞 {quiet}초에 위치가 너무 적습니다")
    lat0 = float(np.nanmedian(pvt["lat"][q]))
    lon0 = float(np.nanmedian(pvt["lon"][q]))
    kx, ky = sr.metres_per_degree(lat0)
    e, fe = sr.fill_gaps((pvt["lon"][a:b] - lon0) * kx, MAX_FILL)
    n, fn = sr.fill_gaps((pvt["lat"][a:b] - lat0) * ky, MAX_FILL)
    valid = np.isfinite(e) & np.isfinite(n)
    last = int(np.flatnonzero(valid)[-1])
    pad = lambda v, fill: np.concatenate([v, np.full(padded, fill, dtype=v.dtype)])  # noqa: E731
    return {"lead": lead, "padded": padded, "filled": max(fe, fn), "e": pad(e, e[last]), "n": pad(n, n[last]),
            "valid": pad(valid, True), "hacc": pad(pvt["hacc"][a:b], np.nan), "nsv": pad(pvt["nsv"][a:b], np.nan)}


# --- 구간의 거동 -------------------------------------------------------------------------------------------

def held(seg):
    """재는 데 쓰는 변위: 끊긴 초를 바로 앞의 값으로 채운 (e, n). 시작부터다."""
    lead = seg["lead"]
    return hold(seg["e"], seg["valid"])[lead:], hold(seg["n"], seg["valid"])[lead:]


def find_span(seg, floor=STEP_FLOOR):
    """(끌린 구간의 길이 초, 끝난 까닭, 끝의 초). 끝은 첫 뜀이나 위치를 잃은 때다(없으면 기록의 끝)."""
    lead = seg["lead"]
    (e, n), valid = held(seg), seg["valid"][lead:]
    if not valid[0]:
        raise SystemExit("시작 초에 위치가 없습니다. 얹는 변위의 기준이 없어 구간을 쓸 수 없습니다")
    step = np.hypot(np.diff(e), np.diff(n))
    jump = np.flatnonzero(step >= floor)
    lost = np.flatnonzero(~valid[1:])
    end_jump = int(jump[0]) + 1 if jump.size else e.size
    end_lost = int(lost[0]) + 1 if lost.size else e.size
    end = min(end_jump, end_lost)
    why = None if end == e.size else ("lost" if end_lost <= end_jump else "jump")
    span = int(np.argmax(np.hypot(e[:end], n[:end])))
    if span == 0:
        raise SystemExit("끌린 구간의 길이가 0입니다. 시작 시각을 다시 고르십시오")
    return span, why, end


def describe_segment(seg, floor=STEP_FLOOR):
    lead = seg["lead"]
    span, why, end = find_span(seg, floor)
    e, n = held(seg)
    d = np.hypot(e, n)
    step = np.hypot(np.diff(e[:span + 1]), np.diff(n[:span + 1]))
    last = min(60, span)
    after = np.hypot(e[min(end + 30, e.size - 1)], n[min(end + 30, e.size - 1)]) if why else None
    re, rn = e[span] - e[0], n[span] - n[0]                  # 얹는 변위: 시작 초의 위치에서 잰다
    return {"lead": lead, "span": span, "endWhy": why, "end": None if why is None else end,
            "net": float(d[span]), "meanSpeed": float(d[span] / span),
            "path": float(step.sum()), "lastMinuteRate": float((d[span] - d[span - last]) / last),
            "bearing": float(np.degrees(np.arctan2(e[span], n[span])) % 360.0),
            "replayNet": float(np.hypot(re, rn)), "replaySpeed": float(np.hypot(re, rn) / span),
            "replayBearing": float(np.degrees(np.arctan2(re, rn)) % 360.0),
            "maxStep": float(step.max()) if step.size else 0.0,
            "afterEnd": None if after is None else float(after),
            "haccBefore": float(np.nanmedian(seg["hacc"][lead - QUIET:lead])), "haccMax": float(np.nanmax(seg["hacc"][lead:lead + span + 1])),
            "nsvBefore": float(np.nanmedian(seg["nsv"][lead - QUIET:lead])), "nsvMin": float(np.nanmin(seg["nsv"][lead:lead + span + 1])),
            "missing": int((~seg["valid"][lead:]).sum()), "filled": int(seg["filled"]), "padded": int(seg["padded"]),
            "perMinute": [float(d[i]) for i in range(60, min(span, e.size - 1) + 1, 60)]}


def static_run(seg, profile):
    """서 있는 기록을 그대로 돌린다. 탐지기 → 첫 경보(시작부터의 초), 그때의 변위(m), 재획득 검사 여부."""
    lead = seg["lead"]
    out = sr.static_timeline(seg["e"], seg["n"], profile, begin=0, onset=lead)
    d = np.hypot(*held(seg))
    for cell in out.values():
        at = cell["alarm"]
        cell["error"] = None if at is None or not 0 <= at < d.size else float(d[at])
    return out


# --- 실측 항해에 얹기 --------------------------------------------------------------------------------------

def knot_path(e, n, span, knot=KNOT, half=KNOT_HALF):
    """끌린 구간을 knot초마다 짚어 곧게 이은 변위. span 뒤는 기록 그대로다. 시작은 0이다.

    가운데 마디의 값은 그 초 앞뒤 half초의 좌표별 중앙값이다. 처음과 끝의 마디는 그 초의 값이다.
    """
    ks = sorted(set(range(0, span, knot)) | {span})
    def at(v, k):
        h = min(half, k, span - k)                           # 양쪽이 같은 창. 처음과 끝의 마디는 그 초의 값이다
        return float(np.median(v[k - h:k + h + 1]))
    t = np.arange(span + 1)
    out_e, out_n = np.array(e, dtype=float), np.array(n, dtype=float)
    out_e[:span + 1] = np.interp(t, ks, [at(e - e[0], k) for k in ks]) + e[0]
    out_n[:span + 1] = np.interp(t, ks, [at(n - n[0], k) for k in ks]) + n[0]
    return out_e, out_n


def shapes(length, start, ang, segs, desc):
    """구간마다 세 모양(SHAPES). 반환: 이름 → (N, L, 2). 직선과 기록은 위조 시작 뒤 span초에 같은 점에 있다(300 m 한도 안에서)."""
    tau = np.maximum(np.arange(length)[None, :] - start[:, None], 0)
    unit = np.stack([np.sin(ang), np.cos(ang)], axis=-1)[:, None, :]
    zero = np.zeros(start.size, dtype=int)
    out = {}
    for sid, seg in segs.items():
        e, n = seg["e"][seg["lead"]:], seg["n"][seg["lead"]:]
        brg = np.radians(desc[sid]["replayBearing"])
        out[f"line:{sid}"] = np.minimum(rv.CAP, desc[sid]["replaySpeed"] * tau)[..., None] * unit
        out[f"knots:{sid}"] = sr.replay_shape(length, start, *knot_path(e, n, desc[sid]["span"]), zero, ang - brg)
        out[f"rec:{sid}"] = sr.replay_shape(length, start, e, n, zero, ang - brg)
    return out


def first_alarms(gps, vel, zone, disp, kinds=KINDS):
    """탐지기 → 이름 → 창마다의 첫 경보 초(없으면 nan). 보정값은 해역 종류로 고른 프로필의 값이다."""
    n = gps.shape[0]
    names = ("clean",) + tuple(disp)
    alarm = {k: {name: np.full(n, np.nan) for name in names} for k in kinds}
    for profile in sorted(set(tb.ZONE_PROFILE.values())):
        idx = np.flatnonzero(np.isin(zone, [z for z, p in tb.ZONE_PROFILE.items() if p == profile]))
        if idx.size == 0:
            continue
        params = detectors.params_for(None, profile=profile)
        for name in names:
            g = gps[idx] if name == "clean" else gps[idx] + disp[name][idx]
            for kind in kinds:
                r = rv.run_detectors(g, vel[idx], np.repeat(np.array([kind], dtype=object), idx.size), params)
                alarm[kind][name][idx] = r["alarm_t"]
    return alarm


def in_time(alarm, start, span):
    """위조가 시작된 뒤 span초 안에 첫 경보가 난 창."""
    a = np.nan_to_num(alarm, nan=-1.0)
    return (a >= start) & (a <= start + span)


def summarise(alarm, start, zone, voy, t0, desc, b=fs.B, kinds=KINDS):
    """탐지기 → 구간 → 해역마다: 세 모양의 제때 탐지율, 직선과의 차의 구간, 기록의 창 끝까지의 탐지율, 오경보율."""
    boot = fs.RateBoot(voy, t0, b)
    masks = pa.by_zone(zone)
    out = {}
    for kind in kinds:
        cell = {"falseAlarm": {z: fs.share(~np.isnan(alarm[kind]["clean"]), m, boot) for z, m in masks.items()}, "segments": {}}
        for sid, d in desc.items():
            span = d["span"]
            hit = {name: in_time(alarm[kind][f"{name}:{sid}"], start, span) for name in SHAPES}
            late = np.nan_to_num(alarm[kind][f"rec:{sid}"], nan=-1.0) >= start
            covered = start + span <= LENGTH - 1
            cell["segments"][sid] = {z: {"line": fs.share(hit["line"], m, boot),
                                         "knots": fs.share(hit["knots"], m, boot, base=hit["line"]),
                                         "record": fs.share(hit["rec"], m, boot, base=hit["line"]),
                                         "recordOverKnots": boot.mean_ci(hit["rec"].astype(float) - hit["knots"], m),
                                         "recordAny": fs.share(late, m, boot),
                                         "spanInside": int((covered & m).sum())} for z, m in masks.items()}
        out[kind] = cell
    return out


# --- 실행 --------------------------------------------------------------------------------------------------

def run(record_root, data_root, b=fs.B, data=None, segs=None):
    t_start = time.perf_counter()
    if segs is None:
        segs = {s["id"]: cut_segment(load_pvt(find_pvt(record_root, s["folder"])), s["onset"]) for s in SEGMENTS}
    desc = {sid: describe_segment(seg) for sid, seg in segs.items()}
    gps, vel, voy, t0, zone = data if data is not None else sr.collect(data_root)
    n = gps.shape[0]
    start, ang = rv.spoof_plan(n, list(sr.PLAN_RATES), seed=1)
    start, ang = start[:, 0].astype(int), ang[:, 0]
    disp = shapes(gps.shape[1], start, ang, segs, desc)
    alarm = first_alarms(gps, vel, zone, disp)
    res = {"schema": SCHEMA, "created": _now(), "length": LENGTH, "stride": sr.STRIDE, "quiet": QUIET,
           "stepFloor": STEP_FLOOR, "knot": KNOT, "bootstrap": b,
           "windows": {z: int(m.sum()) for z, m in pa.by_zone(zone).items()},
           "segments": [{**s, **desc[s["id"]]} for s in SEGMENTS if s["id"] in desc],
           "static": {p: {sid: static_run(seg, p) for sid, seg in segs.items()} for p in PROFILES},
           "replay": summarise(alarm, start, zone, voy, t0, desc, b)}
    res["seconds"] = round(time.perf_counter() - t_start, 1)
    return res


# --- 보고서 --------------------------------------------------------------------------------------------------

ZN = fs.ZN
KN = sr.KN
WHY = {"jump": "뜀", "lost": "위치를 잃음", None: "끝까지 없음"}


def _f(x, nd=2):
    return "" if x is None else numfmt.fixed(x, nd)


def report_md(res):
    segs = res["segments"]
    L = ["# 수신기가 붙잡히는 구간을 실측 항해에 얹기\n",
         f"- 만든 때: {res['created']} ({res['seconds']:.0f} s)",
         "- 자료: Sayyaf, Ortiz, Renaudin, JammerTest 2024(Zenodo 10.5281/zenodo.15911589), 서 있는 u-blox 수신기의 NAV-PVT",
         f"- 창: {res['length']} s, {res['stride']} s마다. " + ", ".join(f"{ZN[z]} {n}개" for z, n in res["windows"].items()),
         f"- 뜀: {_f(res['stepFloor'], 0)} m 이상인 1초 변위. 재표집: {res['bootstrap']}번\n",
         "## 1. 끌린 구간\n",
         "시작은 파일의 시각이다. 끌린 구간은 시작부터, 첫 뜀이나 위치를 잃은 때보다 앞에서 변위가 가장 큰 초까지다. "
         f"{MAX_FILL}초 이하의 끊김은 앞뒤 값으로 잇고, 더 긴 끊김은 탐지기에 GNSS가 끊긴 것으로 준다.\n",
         "| 구간 | 시험 | 시작 | 길이(s) | 끝난 까닭 | 변위(m) | 평균 속도(m/s) | 마지막 1분의 변위 증가(m/s) | 지나간 길이(m) | 가장 큰 1초 변위(m) | 보고 정확도(m, 앞 → 최대) | 위성 수(앞 → 최소) | 끝난 뒤 30초의 변위(m) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in segs:
        L.append(f"| {s['id']} | {s['test']} ({s['what']}) | {s['onset']} | {s['span']} | {WHY[s['endWhy']]} | {_f(s['net'], 1)} | "
                 f"{_f(s['meanSpeed'], 3)} | {_f(s['lastMinuteRate'], 3)} | {_f(s['path'], 1)} | {_f(s['maxStep'], 2)} | "
                 f"{_f(s['haccBefore'])} → {_f(s['haccMax'])} | {_f(s['nsvBefore'], 0)} → {_f(s['nsvMin'], 0)} | {_f(s['afterEnd'], 0)} |")
    L += ["", "1분마다의 변위(m): " + ". ".join(f"{s['id']} " + ", ".join(_f(v, 0) for v in s["perMinute"]) for s in segs) + ".\n",
          "위의 변위는 시작 앞 60초의 중앙값에서 잰다. 항해에 얹는 변위는 시작 초의 위치에서 잰다: "
          + ". ".join(f"{s['id']} {_f(s['replayNet'], 2)} m({_f(s['replaySpeed'], 3)} m/s, 방위 {_f(s['replayBearing'], 1)}도)" for s in segs)
          + ". 직선의 속도와 방향은 이 값이다.\n",
          "## 2. 서 있는 기록에 그대로 돌리기\n",
          "칸은 첫 경보(시작부터의 초)와 그때의 변위(m)다. 음수는 시작보다 앞선 경보다.\n",
          "| 프로필 | 구간 | 앞의 조용한 구간(s) | 끌린 길이(s) | " + " | ".join(KN[k] for k in KINDS) + " |",
          "|---|---|---|---|" + "---|" * len(KINDS)]
    for p in PROFILES:
        for s in segs:
            cells = []
            for k in KINDS:
                c = res["static"][p][s["id"]][k]
                cells.append("경보 없음" if c["alarm"] is None
                             else f"{c['alarm']} s, {_f(c['error'], 0)} m" + (" (재획득 검사)" if c["reacq"] else ""))
            L.append(f"| {p} | {s['id']} | {s['lead']} | {s['span']} | " + " | ".join(cells) + " |")
    L += ["", "## 3. 열두 항해에 얹기\n",
          "제때 탐지는 위조 시작부터 끌린 길이 안에 난 첫 경보다. 창이 먼저 끝나면 창 끝까지다. "
          "끌린 길이가 창 안에 다 들어온 창: "
          + ", ".join(f"{s['id']} {res['replay'][KINDS[0]]['segments'][s['id']]['all']['spanInside']}개" for s in segs)
          + f"(전체 {res['windows']['all']}개). 직선은 끌린 구간의 끝에서 기록과 같은 점에 있는 직선 드리프트다. "
          f"꺾은선은 기록을 {res['knot']}초마다 짚어 곧게 이은 것이다(가운데 마디는 앞뒤 {KNOT_HALF}초의 좌표별 중앙값). "
          "괄호는 직선과의 차(%p)의 95% 구간이다.\n"]
    for z in ("all", "open", "harbor", "channel"):
        L += [f"### {ZN[z]}\n", "| 구간 | 모양 | " + " | ".join(KN[k] for k in KINDS) + " |", "|---|---|" + "---|" * len(KINDS),
              "| | 오경보(위조 없음) | " + " | ".join(fs._pcn(res["replay"][k]["falseAlarm"][z]) for k in KINDS) + " |"]
        for s in segs:
            sid = s["id"]
            row = {name: [] for name in ("line", "knots", "record", "recordAny")}
            for k in KINDS:
                c = res["replay"][k]["segments"][sid][z]
                row["line"].append(fs._pcn(c["line"]))
                for name in ("knots", "record"):
                    row[name].append(fs._pcn(c[name]) + (f" ({fs._ci(c[name]['diffCi'])})" if c[name].get("diffCi") else ""))
                row["recordAny"].append(fs._pcn(c["recordAny"]))
            L += [f"| {sid} | 직선 {_f(s['replaySpeed'], 2)} m/s, 제때 | " + " | ".join(row["line"]) + " |",
                  f"| {sid} | 꺾은선, 제때 | " + " | ".join(row["knots"]) + " |",
                  f"| {sid} | 기록, 제때 | " + " | ".join(row["record"]) + " |",
                  f"| {sid} | 기록, 창 끝까지 | " + " | ".join(row["recordAny"]) + " |"]
        L.append("")
    return "\n".join(L) + "\n"


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="takeover_replay", description="수신기가 붙잡히는 구간을 실측 항해에 얹어 같은 속도의 직선과 견준다")
    ap.add_argument("--record", required=True, help="JammerTest 2024 자료(Zenodo 15911589)를 푼 폴더")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "..", "results"), help="ncei-<번호>/track.csv가 있는 폴더")
    ap.add_argument("--bootstrap", type=int, default=fs.B)
    a = ap.parse_args(argv)
    res = run(a.record, a.data, a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "takeover_replay.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 takeover_replay.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
