"""대지 속도(바닥 추적 도플러) 기록의 독립성과 그 효과 (docs/real-data.md §22).

VBW 문장의 뒤 칸(선수 방향과 옆 방향의 대지 속도, 상태)이 유효(A)로 찍힌 항해 네 개를 쓴다.

1) 독립성. 대지 속도가 대수 속도의 사본도, GNSS에서 계산한 값도 아닌지 본다. 눈금, 설치 각, 재는 자리,
   부두에서의 값, 끊기는 때, GNSS 위치가 튄 때를 본다. 기록에 GNSS가 틀린 구간은 없으므로, GNSS가 틀릴 때에도
   대지 속도가 맞는지는 이 자료로 잴 수 없다.
2) 효과. 속력계와 자이로 대신 대지 속도와 자이로로 추측 항법을 하고, 같은 창과 같은 위조에서 탐지기를 견준다.
   배율과 설치 각, 안테나와 송수파기의 거리는 창보다 앞선 자료로만 맞춘다(real_validate.trailing_scale,
   past_antenna_offset과 같은 방식).

실행: cd python && ../.venv/bin/python -I tools/ground_speed.py -o ../results/ground-speed
"""
from __future__ import annotations

import argparse
import csv
import datetime
import glob
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import ais, numfmt  # noqa: E402

import frame_split as fs  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import roc_curves as rc  # noqa: E402
import scs_nav as sn  # noqa: E402

SCHEMA = "spoofguard.ground-speed/1"
VOYAGES = ("0313281", "0313280", "0307703", "0318582")     # 대지 속도 칸이 유효(A)로 찍힌 항해
SHIP = {"0313281": "Pisces", "0313280": "Pisces", "0307703": "Pisces", "0318582": "Henry B. Bigelow"}
RATES = (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0)
VARIANTS = ("water", "ground1", "ground")
VLAB = {"water": "대수 속도(지금 방식)", "ground1": "대지 속도, 선수 방향만", "ground": "대지 속도, 두 축"}
DETS = ("rule", "cusum", "fused", "ml", "kalman", "kalmanCh")
TARGETS = (0.01, 0.05)
MAIN = 0.05
LENGTH, STRIDE = 540, 270
BLOCK = 60
HOURS = 6.0
B = 1000
SEED = rs.SEED
ZONES = ("open", "harbor", "channel")
GROUPS = ("all",) + ZONES + ("straight", "manoeuvre")
GLAB = {"all": "전체", "straight": "직선 창", "manoeuvre": "변침이나 변속이 있는 창"}
UTC = datetime.timezone.utc


# --- 읽기 -------------------------------------------------------------------------------------------------------

def read_ground(paths):
    """VBW 문장 → (받은 시각, 대수 선수, 대지 선수, 대지 옆, 대지 유효) 행. 속도는 m/s, 빈 칸은 nan이다.

    문장: $--VBW,대수 선수,대수 옆,상태,대지 선수,대지 옆,상태,... (속도는 노트, 상태 A가 유효).
    검사합이 틀리거나 없는 줄은 버린다.
    """
    rows = []
    for path in paths:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                parts = line.strip().split(",", 2)
                if len(parts) < 3 or not parts[0][:1].isdigit():
                    continue
                sentence = parts[2].strip()
                if sn._checksum_ok(sentence) is not True:
                    continue
                fl = sentence[1:].split("*")[0].split(",")
                if fl[0][-3:] != "VBW" or len(fl) < 7:
                    continue
                try:
                    recv = sn._epoch(parts[0])
                    val = [float(x) * sn.KNOT if x != "" else float("nan") for x in (fl[1], fl[4], fl[5])]
                except (ValueError, IndexError):
                    continue
                rows.append((recv, val[0] if fl[3] == "A" else float("nan"), val[1], val[2], 1.0 if fl[6] == "A" else 0.0))
    return np.asarray(rows, dtype=float).reshape(-1, 5)


def ground_track(data_root, voyage):
    """track.csv의 1 Hz 격자에 대지 속도 두 칸(lg: 선수 방향, tg: 우현 방향, m/s)을 붙인다. 유효(A)인 값만 쓴다.

    받은 시각은 scs_nav와 같은 식으로 기록 장치의 시계 오차만큼 고친다(clock_offset). 네 항해에서는 고칠 구간이 없다.
    """
    d = os.path.join(data_root, f"ncei-{voyage}")
    path = os.path.join(d, "track.csv")
    track = dict(rv.load_track(path))
    with open(path, newline="", encoding="utf-8") as f:
        first = next(csv.DictReader(f))
    start = datetime.datetime.strptime(first["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()
    grid = start - float(first["t"]) + track["t"]
    v = read_ground(sorted(glob.glob(os.path.join(d, "download", "*VBW*.log"))))
    rec, _, _ = sn.read_scs(sorted(glob.glob(os.path.join(d, "download", "*GGA*.log"))))
    clock = sn.clock_offset(rec["lag"])
    v[:, 0] = sn.fix_clock(v[:, 0], clock)
    ok = (v[:, 4] > 0) & np.isfinite(v[:, 2]) & np.isfinite(v[:, 3])
    track["epoch"] = grid
    track["lg"] = sn._interp(grid, v[ok, 0], v[ok, 2])
    track["tg"] = sn._interp(grid, v[ok, 0], v[ok, 3])
    track["vbw"] = np.isfinite(sn._interp(grid, v[:, 0], np.zeros(v.shape[0])))     # 문장이 온 초(유효하든 아니든)
    info = {"sentences": int(v.shape[0]), "groundValid": int(ok.sum()), "clockBinsFixed": int(np.count_nonzero(clock[1])),
            "groundFilled": int((np.isfinite(v[:, 2]) & np.isfinite(v[:, 3])).sum())}
    return track, info


# --- 블록 값 -----------------------------------------------------------------------------------------------------

def _heading(track):
    hdg = track["hdg"]
    return np.unwrap(np.radians(np.where(np.isfinite(hdg), hdg, 0.0)))


def second_velocity(track):
    """초마다의 GNSS 속도를 배의 축으로 돌린 값(선수 방향, 우현 방향, m/s)과 선회율(rad/s). i초는 i에서 i+1초까지다.

    위치 차를 그 구간의 가운데 침로로 돌린다. 값이 없으면 nan이다. 마지막 초는 nan이다.
    """
    lat, lon, hdg, t = track["lat"], track["lon"], track["hdg"], track["t"]
    n = t.size
    fin = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg)
    i = np.arange(n - 1)
    la, lo = np.where(fin, lat, 0.0), np.where(fin, lon, 0.0)
    dx, dy = rv._local_step(la, lo, i, i + 1)
    hu = _heading(track)
    hm = (hu[i] + hu[i + 1]) / 2.0
    good = fin[i] & fin[i + 1] & np.isclose(t[i + 1] - t[i], 1.0)
    pad = lambda a: np.concatenate([np.where(good, a, np.nan), [np.nan]])     # noqa: E731
    return pad(dx * np.sin(hm) + dy * np.cos(hm)), pad(dx * np.cos(hm) - dy * np.sin(hm)), pad(hu[i + 1] - hu[i])


def block_table(track, block=BLOCK):
    """block s마다의 평균: GNSS 속도(배의 축), 대지 속도, 대수 속도, 선회율. 값이 하나라도 빠진 블록은 ok가 거짓이다.

    turn은 블록 안의 침로 변화(rad), stwMin과 stwRange는 대수 속도의 최솟값과 범위, yawMin은 20 s 구간 셋의 평균
    선회율 가운데 크기가 가장 작은 값(부호가 바뀌면 0)이다. 꾸준한 선회를 고르는 데 쓴다.
    """
    along, cross, yaw = second_velocity(track)
    n = (track["t"].size - 1) // block
    shape = (n, block)
    cut = lambda a: np.asarray(a, dtype=float)[:n * block].reshape(shape)      # noqa: E731
    al, cr, yw, lg, tg, st = (cut(a) for a in (along, cross, yaw, track["lg"], track["tg"], track["stw"]))
    ok = np.isfinite(al).all(axis=1) & np.isfinite(lg).all(axis=1) & np.isfinite(tg).all(axis=1) & np.isfinite(st).all(axis=1)
    with np.errstate(invalid="ignore"):
        third = yw.reshape(n, 3, block // 3).mean(axis=2)
        same = (np.sign(third) == np.sign(third[:, :1])).all(axis=1)
        out = {"t": cut(track["t"])[:, 0], "ok": ok, "along": al.mean(axis=1), "cross": cr.mean(axis=1),
               "yaw": yw.mean(axis=1), "turn": yw.sum(axis=1), "lg": lg.mean(axis=1), "tg": tg.mean(axis=1),
               "stw": st.mean(axis=1), "stwMin": st.min(axis=1), "stwRange": st.max(axis=1) - st.min(axis=1),
               "yawMin": np.where(same, np.abs(third).min(axis=1), 0.0)}
    return out


# --- 독립성 ------------------------------------------------------------------------------------------------------

def complex_fit(zg, zv):
    """zg ≈ c × zv인 복소 배율 c(최소제곱). |c|는 눈금 배율, 각은 설치 각(우현 쪽이 양수)이다."""
    den = float(np.sum(np.abs(zv) ** 2))
    return complex(np.sum(zg * np.conj(zv)) / den) if den > 0 else complex("nan")


def _runs(mask):
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)


def independence(track, block=BLOCK, min_speed=2.0):
    """대지 속도가 대수 속도의 사본인지, GNSS에서 나온 값인지 가리는 값들."""
    bt = block_table(track, block)
    under = bt["ok"] & (bt["stwMin"] >= min_speed)
    steady = under & (np.abs(bt["turn"]) < math.radians(2.0)) & (bt["stwRange"] < 0.3)
    out = {"blocks": int(bt["ok"].sum()), "underWay": int(under.sum()), "steady": int(steady.sum())}

    # 1) 눈금과 설치 각. 곧게 가는 블록에서는 안테나와 송수파기의 거리가 들어가지 않는다
    zg = (bt["along"] + 1j * bt["cross"])[steady]
    zv = (bt["lg"] + 1j * bt["tg"])[steady]
    c = complex_fit(zg, zv)
    res = zg - c * zv
    out["scale"] = abs(c)
    out["angleDeg"] = math.degrees(math.atan2(c.imag, c.real))
    out["residAlong"] = float(res.real.std())
    out["residCross"] = float(res.imag.std())
    seg = np.floor(bt["t"][steady] / (HOURS * 3600.0)).astype(int)
    parts = []
    for s in np.unique(seg):
        m = seg == s
        if m.sum() >= 30:
            cs = complex_fit(zg[m], zv[m])
            parts.append((abs(cs), math.degrees(math.atan2(cs.imag, cs.real)), int(m.sum())))
    out["segments"] = {"n": len(parts), "scale": [min(p[0] for p in parts), max(p[0] for p in parts)] if parts else None,
                       "angleDeg": [min(p[1] for p in parts), max(p[1] for p in parts)] if parts else None}
    out["waterScale"] = float(bt["along"][steady].sum() / bt["stw"][steady].sum())     # 조류가 섞인 값

    # 2) 대수 속도의 사본인가. 선수 방향의 (대지 − 대수)가 (GNSS − 대수)를 따라가면 대지 속도는 조류를 본다
    a, b = (bt["lg"] - bt["stw"])[under], (bt["along"] - bt["stw"])[under]
    out["alongCurrent"] = {"corr": float(np.corrcoef(a, b)[0, 1]), "sdGround": float(a.std()), "sdGnss": float(b.std())}
    sec = np.isfinite(track["lg"]) & np.isfinite(track["stw"]) & (np.nan_to_num(track["stw"]) >= min_speed)
    out["sameAsWater"] = float((np.abs(track["lg"] - track["stw"])[sec] < 1e-9).mean()) if sec.any() else None

    # 3) 재는 자리. 꾸준한 선회에서 옆 방향 (GNSS − 대지)를 선회율에 맞춘 기울기가 안테나의 앞뒤 위치다(m, 앞이 양수)
    turning = under & (bt["yawMin"] >= math.radians(0.15))
    x = bt["yaw"][turning]
    y = (bt["cross"] - (c * (bt["lg"] + 1j * bt["tg"])).imag)[turning]
    if turning.sum() >= 10:
        lever = float((x @ y) / (x @ x))
        se = float(np.sqrt(np.sum((y - lever * x) ** 2) / max(1, x.size - 1) / (x @ x)))
        out["lever"] = {"n": int(turning.sum()), "antennaAhead": lever, "se": se,
                        "gnssSlope": float((x @ bt["cross"][turning]) / (x @ x)),
                        "groundSlope": float((x @ bt["tg"][turning]) / (x @ x))}
    else:
        out["lever"] = {"n": int(turning.sum())}

    # 4) 끊기는 때. 대지 속도가 GNSS를 따라 끊기는지 본다
    lat, stw, lg = track["lat"], track["stw"], track["lg"]
    move = np.isfinite(stw) & (np.nan_to_num(stw) >= min_speed)
    gnss = np.isfinite(lat)
    lost = move & gnss & ~np.isfinite(lg)
    s, e = _runs(lost)
    out["dropouts"] = {"underWaySeconds": int(move.sum()), "groundLostGnssOk": int(lost.sum()), "runs": int(s.size),
                       "longest": int((e - s).max()) if s.size else 0,
                       "gnssLostGroundOk": int((move & ~gnss & np.isfinite(lg)).sum())}

    # 5) 부두. 대수 속도가 0이고 GNSS로도 서 있는 블록에서 대지 속도가 정확히 0인 초의 몫
    al, cr, _ = second_velocity(track)
    n = bt["ok"].size
    still_b = bt["ok"] & (np.abs(bt["stw"]) < 0.02) & (np.hypot(bt["along"], bt["cross"]) < 0.05)
    still = np.repeat(still_b, block)
    lg_s, tg_s = track["lg"][:n * block][still], track["tg"][:n * block][still]
    if still.sum() >= 600:
        out["moored"] = {"seconds": int(still.sum()), "zeroAlong": float((np.abs(lg_s) < 1e-9).mean()),
                         "zeroCross": float((np.abs(tg_s) < 1e-9).mean()),
                         "gnssBlockSd": float(np.hypot(bt["along"], bt["cross"])[still_b].std()),
                         "groundBlockSd": float(np.hypot(bt["lg"], bt["tg"])[still_b].std())}
    else:
        out["moored"] = {"seconds": int(still.sum())}

    # 6) GNSS 위치가 튄 때. 초마다의 GNSS 속도가 대지 속도와 1 m/s 넘게 어긋난 구간에서 어느 쪽이 튀었는지 센다
    zs = al + 1j * cr
    zd = c * (track["lg"] + 1j * track["tg"])
    lever = out["lever"].get("antennaAhead", 0.0)
    _, _, yaw = second_velocity(track)
    diff = np.abs(zs - zd - 1j * lever * yaw)
    big = np.isfinite(diff) & (diff > 1.0) & move
    s, e = _runs(big)
    dg = np.abs(np.diff(zs, prepend=np.nan))
    dv = np.abs(np.diff(zd, prepend=np.nan))
    g_jump = v_jump = 0
    for a0, b0 in zip(s, e):
        lo, hi = max(0, a0 - 3), min(diff.size, b0 + 3)
        mg, mv = np.nanmax(dg[lo:hi]), np.nanmax(dv[lo:hi])
        if mg > 3.0 * mv:
            g_jump += 1
        elif mv > 3.0 * mg:
            v_jump += 1
    out["jumps"] = {"runs": int(s.size), "seconds": int(big.sum()), "gnssJumped": g_jump, "groundJumped": v_jump}
    return out


# --- 추측 항법의 보정 ---------------------------------------------------------------------------------------------

def trailing_factor(track, hours=HOURS, block=BLOCK, min_blocks=30, min_speed=2.0, max_turn=2.0, max_range=0.3):
    """초마다, 그 초보다 앞선 hours시간의 블록으로 맞춘 복소 배율 c (GNSS 속도 ≈ c × 대지 속도와 자이로의 속도).

    real_validate.trailing_scale과 같은 블록 규칙에 곧게 가는 블록만 쓴다는 조건을 더했다(침로 변화 max_turn도 미만,
    대수 속도의 범위 max_range m/s 미만). 선회 블록에서는 안테나와 송수파기의 거리가 옆 속도로 들어가 각을 한쪽으로 민다.
    블록이 min_blocks개보다 적으면 nan이다.
    """
    t, lat, lon, hdg, stw, lg, tg = (track[k] for k in ("t", "lat", "lon", "hdg", "stw", "lg", "tg"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw) & np.isfinite(lg) & np.isfinite(tg)
    la, lo = np.where(ok, lat, 0.0), np.where(ok, lon, 0.0)
    dr = np.where(ok, (lg + 1j * tg) * np.exp(1j * np.radians(np.where(ok, hdg, 0.0))), 0.0)
    h = _heading(track)
    ends, num, den = [], [], []
    for i in range(0, t.size - block, block):
        sl = slice(i, i + block + 1)
        if not ok[sl].all() or not np.isclose(t[i + block] - t[i], block) or stw[sl].min() < min_speed:
            continue
        if abs(h[i + block] - h[i]) >= math.radians(max_turn) or stw[sl].max() - stw[sl].min() >= max_range:
            continue
        dx, dy = rv._local_step(la, lo, i, i + block)
        zg = complex(dy, dx) / block
        zv = dr[i:i + block].mean()
        ends.append(t[i + block])
        num.append(zg * np.conj(zv))
        den.append(abs(zv) ** 2)
    ends = np.asarray(ends)
    cn = np.concatenate([[0.0], np.cumsum(np.asarray(num, dtype=complex))])
    cd = np.concatenate([[0.0], np.cumsum(np.asarray(den, dtype=float))])
    hi = np.searchsorted(ends, t, side="right")
    lo_i = np.searchsorted(ends, t - hours * 3600.0 + block, side="left")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (cn[hi] - cn[lo_i]) / (cd[hi] - cd[lo_i])
    return np.where(hi - lo_i >= min_blocks, out, complex("nan"))


def past_lever(track, step=10, min_samples=100, min_speed=2.0):
    """초마다, 그 초보다 앞선 자료만으로 잰 안테나의 앞뒤 위치(m, 송수파기보다 앞이면 양수). 표본이 모자라면 nan이다.

    real_validate.past_antenna_offset과 같은 식이다. 다른 점은 옆 방향 GNSS 속도에서 대지 속도의 옆 성분을 뺀다는 것뿐이다.
    """
    t, lat, lon, hdg, stw, tg = (track[k] for k in ("t", "lat", "lon", "hdg", "stw", "tg"))
    n = t.size
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    h = _heading(track)
    idx = np.arange(0, n - step, step)
    ts = np.concatenate([[0.0], np.cumsum(np.nan_to_num(tg))])
    tb = np.concatenate([[0], np.cumsum(~np.isfinite(tg))])
    good = ok[idx] & ok[idx + step] & (np.nan_to_num(stw[idx]) >= min_speed) & (tb[idx + step] - tb[idx] == 0)
    hm = (h[idx] + h[idx + step]) / 2.0
    la, lo = np.where(ok, lat, 0.0), np.where(ok, lon, 0.0)
    dx, dy = rv._local_step(la, lo, idx, idx + step)
    cross = (dx * np.cos(hm) - dy * np.sin(hm)) / step - (ts[idx + step] - ts[idx]) / step
    yaw = (h[idx + step] - h[idx]) / step
    c, w = rv._hp(np.where(good, cross, 0.0)), rv._hp(np.where(good, yaw, 0.0))
    end_t = t[np.minimum(idx + (rv.HP_HALF + 1) * step, n - 1)][good]
    cw = np.concatenate([[0.0], np.cumsum((c * w)[good])])
    ww = np.concatenate([[0.0], np.cumsum((w * w)[good])])
    hi = np.searchsorted(end_t, t, side="left")
    with np.errstate(invalid="ignore", divide="ignore"):
        a = cw[hi] / ww[hi]
    return np.where(hi >= min_samples, a, np.nan)


def paired_windows(track, voyage, length=LENGTH, stride=STRIDE):
    """같은 창을 세 가지 추측 항법으로 만든다. 대지 속도나 보정값이 없는 창은 셋 다에서 뺀다.

    water: 원고의 방식(real-data.md §8). ground1: 선수 방향 대지 속도만 쓴다(자리는 water와 같은 선회 중심).
    ground: 대지 속도 두 축을 쓰고, 위치를 안테나에서 송수파기로 옮긴다.
    반환: {"water": (gps, vel), ...}, 메타 목록, 대수 창 가운데 뺀 수.
    """
    scale = rv.trailing_scale(track, HOURS)
    ahead = rv.past_antenna_offset(track)
    g_w, v_w, meta = rv.make_windows(track, length, stride, 2.0, scale=scale, ahead=ahead)
    c = trailing_factor(track)
    k1 = rv.trailing_scale({**track, "stw": track["lg"]}, HOURS)
    lever = past_lever(track)
    t, lat, lon, hdg, lg, tg = (track[k] for k in ("t", "lat", "lon", "hdg", "lg", "tg"))
    out = {v: ([], []) for v in VARIANTS}
    kept = []
    for j, m in enumerate(meta):
        i = int(np.searchsorted(t, m["t0"]))
        sl = slice(i, i + length)
        if not (np.isfinite(lg[sl]).all() and np.isfinite(tg[sl]).all() and np.isfinite(c[i]) and np.isfinite(k1[i])
                and np.isfinite(lever[i])):
            continue
        unit = rv._unit(hdg[sl])
        x, y = ais.latlon_to_enu(lat[sl], lon[sl], lat[i], lon[i])
        g = np.stack([x, y], axis=1) - lever[i] * unit
        z = c[i] * (lg[sl] + 1j * tg[sl]) * np.exp(1j * np.radians(hdg[sl]))
        out["water"][0].append(g_w[j])
        out["water"][1].append(v_w[j])
        out["ground1"][0].append(g_w[j])
        out["ground1"][1].append(k1[i] * lg[sl, None] * unit)
        out["ground"][0].append(g - g[0])
        out["ground"][1].append(np.stack([z.imag, z.real], axis=1))
        kept.append({**m, "voyage": voyage, "zone": rp.zone_of(voyage, m["lat"], m["lon"]), "factor": abs(c[i]),
                     "factorDeg": math.degrees(math.atan2(c[i].imag, c[i].real)), "lever": float(lever[i]),
                     "hdg": hdg[sl].copy()})
    arr = {v: (np.stack(a), np.stack(b)) if a else (np.zeros((0, length, 2)), np.zeros((0, length, 2)))
           for v, (a, b) in out.items()}
    return arr, kept, len(meta) - len(kept)


# --- 실험 --------------------------------------------------------------------------------------------------------

def disturbance(gps, vel, hdg):
    """창마다의 겉보기 조류 크기와 3분 변화 범위(real_validate.window_features와 같은 값, m/s)."""
    cur, rng = [], []
    for g, v, h in zip(gps, vel, hdg):
        f = rv.window_features(g, v, h)
        cur.append(f["current"])
        rng.append(f["curRange180"])
    return np.asarray(cur), np.asarray(rng)


def paired_boot(st_a, st_b, det, alpha, weights, n_rates):
    """두 추측 항법의 탐지율 차(a − b)의 95% 구간. 재표집마다 임계값을 다시 잡는다."""
    oa, ob = rc.sort_orders(st_a), rc.sort_orders(st_b)
    diff = np.full((weights.shape[0], n_rates), np.nan)
    for i, w in enumerate(weights):
        if w.sum() <= 0:
            continue
        _, _, da = rc.point(st_a, det, alpha, w, oa)
        _, _, db = rc.point(st_b, det, alpha, w, ob)
        diff[i] = rc._mean(da, w) - rc._mean(db, w)
    return [rs.interval(diff[:, m]) for m in range(n_rates)]


def run(data_root, b=B, rates=RATES, voyages=VOYAGES):
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)
    res = {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "rates": list(rates),
           "targets": list(TARGETS), "main": MAIN, "b": b, "hours": HOURS, "voyages": {}, "independence": {}}
    wins = {v: ([], []) for v in VARIANTS}
    meta = []
    for voyage in voyages:
        track, info = ground_track(data_root, voyage)
        res["independence"][voyage] = {"ship": SHIP.get(voyage), **info, **independence(track)}
        arr, kept, dropped = paired_windows(track, voyage)
        for v in VARIANTS:
            wins[v][0].append(arr[v][0])
            wins[v][1].append(arr[v][1])
        meta += kept
        res["voyages"][voyage] = {"windows": len(kept), "dropped": dropped,
                                  "factor": [float(np.min([m["factor"] for m in kept])), float(np.max([m["factor"] for m in kept]))] if kept else None,
                                  "factorDeg": [float(np.min([m["factorDeg"] for m in kept])), float(np.max([m["factorDeg"] for m in kept]))] if kept else None,
                                  "lever": [float(np.min([m["lever"] for m in kept])), float(np.max([m["lever"] for m in kept]))] if kept else None}
        print(f"{voyage}: 창 {len(kept)}개(뺀 창 {dropped}개) {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    voy = np.array([m["voyage"] for m in meta])
    zone = np.array([m["zone"] for m in meta])
    blocks = np.array([f"{m['voyage']}:{int(m['t0'] // (rc.BLOCK_HOURS * 3600.0))}" for m in meta])
    hdg = [m["hdg"] for m in meta]
    params, passes, names = rc.make_passes(data_root)
    fixed = rc.fixed_thresholds(names)
    stats, dist = {}, {}
    for v in VARIANTS:
        gps, vel = np.concatenate(wins[v][0]), np.concatenate(wins[v][1])
        stats[v] = rc.stats_by_group(gps, vel, voy, passes, params, rates)
        dist[v] = disturbance(gps, vel, hdg)
        print(f"{v}: 통계 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    # 변침이나 변속이 있는 창(real-data.md §14의 기준: 침로 폭 20도 초과 또는 속력 폭 1 m/s 초과)
    turn, speed = fs.swing(np.concatenate(wins["water"][1]))
    man = (turn > fs.TURN_DEG) | (speed > fs.SPEED_MS)
    res["manoeuvreRule"] = {"turnDeg": fs.TURN_DEG, "speedMs": fs.SPEED_MS}
    res["zones"] = {}
    for z in GROUPS:
        m = {"all": np.ones(voy.size, dtype=bool), "straight": ~man, "manoeuvre": man}.get(z)
        if m is None:
            m = zone == z
        if m.sum() < rc.MIN_N:
            continue
        weights = rc.block_window_weights(blocks[m], voy[m], b, rng) if b else None
        row = {"n": int(m.sum()), "groups": {g: int((voy[m] == g).sum()) for g in sorted(set(voy[m].tolist()))},
               "variants": {}, "diff": {}}
        for v in VARIANTS:
            st = rc.subset(stats[v], m)
            a = {"fixed": rc.at_fixed(st, fixed, rates),
                 "matched": {f"{x:g}": rc.matched(st, DETS, x, rates) for x in TARGETS},
                 "leaveOneOut": rc.leave_one_out(st, voy[m], DETS, MAIN, rates),
                 "current": {"median": float(np.median(dist[v][0][m])), "p95": float(np.quantile(dist[v][0][m], 0.95))},
                 "range180": {"median": float(np.median(dist[v][1][m])), "p95": float(np.quantile(dist[v][1][m], 0.95))}}
            if b:
                a["boot"] = rc.boot(st, DETS, MAIN, rates, weights, pairs=())
            row["variants"][v] = a
        if b:
            for v in ("ground1", "ground"):
                row["diff"][v] = {d: paired_boot(rc.subset(stats[v], m), rc.subset(stats["water"], m), d, MAIN, weights,
                                                 len(rates)) for d in ("cusum", "ml")}
        res["zones"][z] = row
    res["perVoyage"] = {}
    for g in sorted(set(voy.tolist())):
        for z in ZONES:
            m = (voy == g) & (zone == z)
            if m.sum() >= rc.MIN_N:
                res["perVoyage"][f"{g}:{z}"] = {"n": int(m.sum()), **{v: rc.matched(rc.subset(stats[v], m), DETS, MAIN, rates)
                                                                     for v in VARIANTS}}
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


# --- 보고서 ------------------------------------------------------------------------------------------------------

def _pc(x, nd=1):
    return "-" if x is None else numfmt.fixed(100.0 * x, nd)


def _f(x, nd=2):
    return "-" if x is None or not np.isfinite(x) else numfmt.fixed(x, nd)


def _rng(r, nd=2):
    return "-" if not r else f"{numfmt.fixed(r[0], nd)}~{numfmt.fixed(r[1], nd)}"


def _cr(c):
    return "-" if c is None else numfmt.fixed(c, 2)


def report_md(res):
    rates = res["rates"]
    show = [r for r in (0.1, 0.2, 0.3, 0.5, 0.8) if r in rates]
    L = ["# 대지 속도 기록의 독립성과 효과", "",
         f"만든 때 {res['createdAt']}. 직전 {res['hours']:g}시간의 자료로 배율과 설치 각을 맞춘다. 재표집 {res['b']}번, "
         f"실행 {res['seconds']} s.", "", "## 독립성", "",
         "| 항해 | 배 | 눈금(GNSS ÷ 대지) | 6시간 구간별 눈금 | 설치 각(도) | 곧게 갈 때 남는 차(선수 / 옆, m/s) | "
         "(대지 − 대수)와 (GNSS − 대수)의 상관 | 안테나 위치(m) | 대지 속도만 끊긴 초 | 부두에서 0인 초(%) |",
         "|---|---|---:|---|---:|---|---:|---|---:|---|"]
    for v, d in res["independence"].items():
        lev = d["lever"]
        moor = d["moored"]
        L.append(f"| {v} | {d['ship']} | {_f(d['scale'], 4)} | {_rng(d['segments']['scale'], 3)} | {_f(d['angleDeg'], 2)} | "
                 f"{_f(d['residAlong'], 3)} / {_f(d['residCross'], 3)} | {_f(d['alongCurrent']['corr'], 3)} | "
                 + (f"{_f(lev['antennaAhead'], 1)} ± {_f(lev['se'], 1)} ({lev['n']})" if "antennaAhead" in lev else "-")
                 + f" | {d['dropouts']['groundLostGnssOk']} ({d['dropouts']['runs']}) | "
                 + (f"{_pc(moor['zeroAlong'])} / {_pc(moor['zeroCross'])}" if "zeroAlong" in moor else "-") + " |")
    L += ["", "GNSS 위치가 튄 때(1 m/s 넘게 어긋난 구간):", "", "| 항해 | 구간 | GNSS 쪽이 튐 | 대지 속도 쪽이 튐 |", "|---|---:|---:|---:|"]
    for v, d in res["independence"].items():
        j = d["jumps"]
        L.append(f"| {v} | {j['runs']} | {j['gnssJumped']} | {j['groundJumped']} |")
    L += ["", "## 창", "", "| 항해 | 창 | 대지 속도가 없어 뺀 창 | 배율 | 설치 각(도) | 안테나 위치(m) |", "|---|---:|---:|---|---|---|"]
    for v, d in res["voyages"].items():
        L.append(f"| {v} | {d['windows']} | {d['dropped']} | {_rng(d['factor'], 3)} | {_rng(d['factorDeg'], 2)} | {_rng(d['lever'], 1)} |")
    for z, row in res["zones"].items():
        name = GLAB.get(z) or rp.ZONE_NAMES[z]
        L += ["", f"## {name} (창 {row['n']}개, 항해 {len(row['groups'])}개)", "",
              "겉보기 조류(GNSS 속도 − 추측 항법 속도, m/s):", "",
              "| 추측 항법 | 크기 중앙값 | 크기 95% | 3분 변화 범위 중앙값 | 3분 변화 범위 95% |", "|---|---:|---:|---:|---:|"]
        for v in VARIANTS:
            a = row["variants"][v]
            L.append(f"| {VLAB[v]} | {_f(a['current']['median'], 3)} | {_f(a['current']['p95'], 3)} | "
                     f"{_f(a['range180']['median'], 3)} | {_f(a['range180']['p95'], 3)} |")
        for alpha in TARGETS:
            L += ["", f"오경보율 {alpha * 100:g}%에 맞춘 임계값(같은 창에서 잡음):", "",
                  "| 추측 항법 | 탐지기 | 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " | 90% 탐지 속도 |",
                  "|---|---|---:|" + "---:|" * (len(show) + 1)]
            for v in VARIANTS:
                mt = row["variants"][v]["matched"][f"{alpha:g}"]
                bt = row["variants"][v].get("boot") if alpha == MAIN else None
                for d in DETS:
                    if d not in mt:
                        continue
                    r = mt[d]
                    if r.get("atCap") and r.get("capped"):
                        L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | 잠김 {_pc(r['capped'])}% | " + " | ".join("-" for _ in show) + " | - |")
                        continue
                    cells = []
                    for x in show:
                        k = rates.index(x)
                        cell = _pc(r["detect"][k])
                        if bt:
                            ci = bt["detect"][d][k]
                            cell += f" ({_pc(ci[0])}~{_pc(ci[1])})"
                        cells.append(cell)
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | " + " | ".join(cells)
                             + f" | {_cr(r['crossing'])} |")
        if row["diff"]:
            L += ["", f"탐지율의 차(대지 − 대수, %p, 오경보율 {MAIN * 100:g}%, 95% 구간):", "",
                  "| 추측 항법 | 탐지기 | " + " | ".join(f"{r:g}" for r in show) + " |", "|---|---|" + "---|" * len(show)]
            for v, dd in row["diff"].items():
                for d, ci in dd.items():
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | "
                             + " | ".join(f"{_pc(ci[rates.index(x)][0])}~{_pc(ci[rates.index(x)][1])}" for x in show) + " |")
        loo = row["variants"]["water"]["leaveOneOut"]
        if loo:
            L += ["", f"다른 항해로 잡은 임계값(목표 {MAIN * 100:g}%):", "",
                  "| 추측 항법 | 탐지기 | 오경보 % | 항해별 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " | 90% 탐지 속도 |",
                  "|---|---|---:|---|" + "---:|" * (len(show) + 1)]
            for v in VARIANTS:
                lo = row["variants"][v]["leaveOneOut"]
                for d in DETS:
                    if d not in lo:
                        continue
                    r = lo[d]
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | "
                             f"{_pc(r['faRange'][0])}~{_pc(r['faRange'][1])} | "
                             + " | ".join(_pc(r["detect"][rates.index(x)]) for x in show) + f" | {_cr(r['crossing'])} |")
        L += ["", "지금의 고정 임계값:", "",
              "| 추측 항법 | 임계값 | 탐지기 | 오경보 % | " + " | ".join(f"{r:g}" for r in show) + " | 90% 탐지 속도 |",
              "|---|---|---|---:|" + "---:|" * (len(show) + 1)]
        for v in VARIANTS:
            for prof, rr in row["variants"][v]["fixed"].items():
                for d, r in rr.items():
                    L.append(f"| {VLAB[v]} | `{prof}` | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | "
                             + " | ".join(_pc(r["detect"][rates.index(x)]) for x in show) + f" | {_cr(r['crossing'])} |")
    if res["perVoyage"]:
        L += ["", "## 항해와 해역마다", "", f"그 항해의 창에서 오경보율 {MAIN * 100:g}%에 맞춘 CUSUM. 칸은 0.2 / 0.5 m/s 탐지 %와 90% 탐지 속도다.",
              "", "| 항해: 해역 | 창 | " + " | ".join(VLAB[v] for v in VARIANTS) + " |", "|---|---:|" + "---|" * len(VARIANTS)]
        i2, i5 = rates.index(0.2), rates.index(0.5)
        for key, row in res["perVoyage"].items():
            cells = [f"{_pc(row[v]['cusum']['detect'][i2])} / {_pc(row[v]['cusum']['detect'][i5])}, {_cr(row[v]['cusum']['crossing'])}"
                     for v in VARIANTS]
            L.append(f"| {key} | {row['n']} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data-root", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "results"))
    ap.add_argument("--boot", type=int, default=B)
    ap.add_argument("--voyages", nargs="*", default=list(VOYAGES))
    args = ap.parse_args(argv)
    res = run(args.data_root, args.boot, RATES, tuple(args.voyages))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "ground.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{args.out}에 ground.json과 report.md를 썼습니다 ({res['seconds']} s)", file=sys.stderr)


if __name__ == "__main__":
    main()
