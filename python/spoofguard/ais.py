"""AIS 기록 읽기와 타선 항적 만들기.

NOAA MarineCadastre AIS CSV(또는 최소 열 CSV)를 읽어 선박(MMSI)별 항적으로 바꾼다.
항적은 시뮬레이터 시간 격자(t_start + i·dt)에 맞춰 보간하고, 보고가 없는 구간은 valid=False로 둔다.
위경도는 원점(lat0, lon0)의 국지 접평면(ENU, x = 동, y = 북, m)으로 옮긴다.
numpy와 표준 라이브러리만 쓴다(Pyodide에서도 실행).

패키지 샘플(samples/*.csv): busan_approach는 가상 데이터다. 나머지는 NOAA MarineCadastre AIS(미국 정부 자료,
퍼블릭 도메인)의 실제 기록을 tools/ais_sample.py로 잘라 낸 것이다(원점은 같은 이름의 실제 해도와 같다).
"""
from __future__ import annotations

import csv
import io
import math
import os
import random
from datetime import datetime, timezone

import numpy as np

KN = 1852.0 / 3600.0   # 1노트 = m/s
EXTRAP_S = 30.0        # 마지막 보고 뒤 COG/SOG로 내다보는 최대 시간(s)
STILL_SOG = 0.3        # m/s, 이보다 느리면 COG는 잡음이라 이동 방향으로 쓰지 않는다
STILL_GAP = 360.0      # s, 제자리에 있던 배는 이만큼 보고가 없어도 있는 것으로 본다(정박선 보고 간격 3분)

# WGS84 타원체
_A = 6378137.0
_E2 = 6.69437999014e-3
_B2 = _A * _A * (1.0 - _E2)

# 열 이름(소문자, 공백·밑줄 제거) → 내부 키. 앞쪽 이름이 우선.
_COLUMNS = {
    "mmsi": ("mmsi",),
    "t": ("basedatetime", "timestamp", "datetime", "time"),
    "lat": ("lat", "latitude"),
    "lon": ("lon", "longitude", "lng"),
    "sog": ("sog",),
    "cog": ("cog",),
    "heading": ("heading", "hdg", "trueheading"),
    "name": ("vesselname", "name", "shipname"),
    "length": ("length",),
}
_REQUIRED = ("mmsi", "t", "lat", "lon")

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "samples")
SAMPLES = {
    "busan_approach": {
        "origin": (35.05, 129.10),
        "start": "2024-05-01T09:00:00Z",
        "spoof_target": "440999101",
        "label": "부산항 접근 (가상 AIS 샘플)",
    },
    "nyc_upper_bay": {
        "origin": (40.6450, -74.0450),
        "start": "2023-06-01T18:02:00Z",
        "spoof_target": "431080000",          # ONE BLUE JAY: 364 m 컨테이너선, 같은 방향으로 가며 자선이 앞지른다
        "label": "뉴욕항 내항 2023-06-01 14:02 EDT (NOAA AIS 실제 기록)",
        "source": "NOAA MarineCadastre AIS, AIS_2023_06_01",
    },
    # 덴마크 DMA 자료로 만든 로컬 샘플. 저장소에 없고 tools/dma_sample.py로 만든다(다시 배포하지 않는다).
    "oresund_helsingor": {
        "origin": (56.0350, 12.6360),
        "start": "2025-03-12T07:08:10Z",
        "spoof_target": "212900000",          # 남행 화물선 88 m. 곧게 간 항적이고, 자선이 동쪽에서 그 뒤를 가로지른다
        "label": "외레순 헬싱외르 앞 2025-03-12 08:08 CET (DMA AIS 실제 기록)",
        "source": "Danish Maritime Authority AIS, aisdk-2025-03-12",
    },
    "sf_golden_gate": {
        "origin": (37.8100, -122.4900),
        "start": "2023-06-01T12:56:00Z",
        "spoof_target": "563048400",          # ONE OLYMPUS: 335 m 컨테이너선, 금문교를 빠져나가며 정면으로 만난다
        "label": "샌프란시스코 금문교 2023-06-01 05:56 PDT (NOAA AIS 실제 기록)",
        "source": "NOAA MarineCadastre AIS, AIS_2023_06_01",
    },
}


class AisRows(list):
    """read_ais_csv 결과. 일반 list이고, 건너뛴(잘못된) 행 수를 skipped에 담는다."""

    def __init__(self, rows=(), skipped=0):
        super().__init__(rows)
        self.skipped = skipped


# ---------------------------------------------------------------- 좌표 변환

def _ecef(lat, lon):
    """타원체 표면(높이 0) 점의 지구중심 좌표."""
    la, lo = np.radians(lat), np.radians(lon)
    n = _A / np.sqrt(1.0 - _E2 * np.sin(la) ** 2)
    return n * np.cos(la) * np.cos(lo), n * np.cos(la) * np.sin(lo), n * (1.0 - _E2) * np.sin(la)


def _enu_basis(lat0, lon0):
    la, lo = math.radians(lat0), math.radians(lon0)
    sp, cp, sl, cl = math.sin(la), math.cos(la), math.sin(lo), math.cos(lo)
    east = (-sl, cl, 0.0)
    north = (-sp * cl, -sp * sl, cp)
    up = (cp * cl, cp * sl, sp)
    return east, north, up


def latlon_to_enu(lat, lon, lat0, lon0):
    """위경도(도) → 원점의 접평면 좌표 (x = 동, y = 북, m). 배열을 그대로 받는다.

    WGS84 지구중심 좌표를 원점의 동·북 축에 사영한다(높이는 버림). 10 km 안에서 오차는 cm 수준.
    """
    x, y, z = _ecef(np.asarray(lat, dtype=float), np.asarray(lon, dtype=float))
    x0, y0, z0 = _ecef(float(lat0), float(lon0))
    dx, dy, dz = x - x0, y - y0, z - z0
    (ex, ey, ez), (nx, ny, nz), _ = _enu_basis(lat0, lon0)
    return ex * dx + ey * dy + ez * dz, nx * dx + ny * dy + nz * dz


def enu_to_latlon(x, y, lat0, lon0):
    """접평면 좌표(m) → 위경도(도). latlon_to_enu의 역변환(점은 타원체 표면에 있다고 본다)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    x0, y0, z0 = _ecef(float(lat0), float(lon0))
    (ex, ey, ez), (nx, ny, nz), (ux, uy, uz) = _enu_basis(lat0, lon0)
    qx, qy, qz = x0 + ex * x + nx * y, y0 + ey * x + ny * y, z0 + ez * x + nz * y
    # 접평면 위 점에서 up 방향으로 타원체 표면까지: a·u² + b·u + c = 0의 0에 가까운 근
    a = (ux * ux + uy * uy) / (_A * _A) + uz * uz / _B2
    b = 2.0 * ((qx * ux + qy * uy) / (_A * _A) + qz * uz / _B2)
    c = (qx * qx + qy * qy) / (_A * _A) + qz * qz / _B2 - 1.0
    u = -2.0 * c / (b + np.sqrt(b * b - 4.0 * a * c))
    px, py, pz = qx + u * ux, qy + u * uy, qz + u * uz
    lat = np.degrees(np.arctan2(pz, (1.0 - _E2) * np.hypot(px, py)))
    lon = np.degrees(np.arctan2(py, px))
    return lat, lon


# ---------------------------------------------------------------- CSV 읽기

def _read_text(source):
    if hasattr(source, "read"):
        data = source.read()
    elif isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    elif isinstance(source, os.PathLike) or (
            isinstance(source, str) and "\n" not in source and ("," not in source or os.path.exists(source))):
        with open(source, "r", encoding="utf-8-sig", newline="") as f:
            return f.read()
    else:
        data = str(source)
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data).decode("utf-8-sig")
    return data.lstrip("﻿")


def _float(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse_time(s):
    """ISO 8601(시간대 없으면 UTC) 또는 epoch 초 → epoch 초(float). 못 읽으면 None."""
    s = (s or "").strip()
    if not s:
        return None
    v = _float(s)
    if v is not None:
        return v
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _mmsi(s):
    s = (s or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s if s.isdigit() else None


def _parse_row(get):
    mmsi, t = _mmsi(get("mmsi")), parse_time(get("t"))
    lat, lon = _float(get("lat")), _float(get("lon"))
    # 위도 91, 경도 181은 AIS의 '위치 없음' 값
    if mmsi is None or t is None or lat is None or lon is None or abs(lat) > 90.0 or abs(lon) > 180.0:
        return None
    sog, cog, hdg, length = _float(get("sog")), _float(get("cog")), _float(get("heading")), _float(get("length"))
    return {
        "mmsi": mmsi,
        "t": t,
        "lat": lat,
        "lon": lon,
        "sog": sog if sog is not None and 0.0 <= sog < 102.3 else None,      # 102.3 = 없음
        "cog": cog if cog is not None and 0.0 <= cog < 360.0 else None,      # 360 = 없음
        "heading": hdg if hdg is not None and 0.0 <= hdg < 360.0 else None,  # 511 = 없음
        "name": get("name").strip().strip("@").strip(),
        "length": length if length is not None and length > 0 else None,
    }


def read_ais_csv(source):
    """AIS CSV를 읽어 행 dict 목록(AisRows)을 돌려준다.

    source: 파일 경로, 파일 객체, 또는 CSV 텍스트.
    열: NOAA MarineCadastre(MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, VesselName, Length ...)
        또는 최소 열(mmsi, timestamp(ISO 또는 epoch 초), lat, lon, sog, cog, heading, name).
    행: mmsi(str), t(epoch 초, UTC), lat, lon, sog(노트), cog, heading(511·없음이면 None), name, length.
    위치가 없거나(91/181, NaN) 시각·MMSI를 못 읽는 행은 건너뛰고 rows.skipped에 센다.
    """
    reader = csv.reader(io.StringIO(_read_text(source)))
    header = next(reader, None)
    rows = AisRows()
    if header is None:
        return rows
    keys = [h.strip().lower().replace("_", "").replace(" ", "") for h in header]
    idx = {}
    for field, names in _COLUMNS.items():
        for nm in names:
            if nm in keys:
                idx[field] = keys.index(nm)
                break
    missing = [f for f in _REQUIRED if f not in idx]
    if missing:
        raise ValueError(f"AIS CSV에 필요한 열이 없습니다: {', '.join(missing)} (머리글: {', '.join(header)})")

    for rec in reader:
        if not any(c.strip() for c in rec):
            continue   # 빈 줄
        def get(field):
            i = idx.get(field)
            return rec[i] if i is not None and i < len(rec) else ""
        row = _parse_row(get)
        if row is None:
            rows.skipped += 1
        else:
            rows.append(row)
    return rows


# ---------------------------------------------------------------- 항적 만들기

def _wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


def _fill_nearest(v):
    """NaN을 가장 가까운 앞(없으면 뒤)의 값으로 채운다."""
    ok = ~np.isnan(v)
    if not ok.any():
        return v
    i = np.where(ok, np.arange(v.size), -1)
    i = np.maximum.accumulate(i)
    i[i < 0] = int(np.argmax(ok))
    return v[i]


def _mmsi_key(m):
    return (len(m), m)


def build_tracks(rows, lat0, lon0, t_start, duration, dt, max_gap=180.0, extrap=EXTRAP_S):
    """AIS 행을 MMSI별 항적으로 만든다. 시간 격자는 t_start + i·dt (i = 0..n, n = duration/dt).

    - 보고 사이 위치·속력은 선형 보간, 침로는 짧은 쪽으로 보간한다.
    - 선수 방향(hdg)은 Heading이 있으면 Heading, 없으면 COG. sog는 m/s.
    - 이동 방향(cog)은 COG, 없으면 보고 사이 이동 방향. Heading은 선체가 향한 쪽이라 쓰지 않는다
      (양끝 페리는 뒤로 가는 쪽이 Heading이고, 끄는 예인선은 옆으로 간다). 느린 배는 hdg를 쓴다.
    - 첫 보고 전, max_gap보다 긴 보고 공백, 마지막 보고 뒤는 valid=False. 다만 보고 직후
      extrap초까지는 COG/SOG로 내다본다(valid=True). 공백 앞뒤 위치가 거의 같으면 STILL_GAP까지 잇는다.
    - valid=False인 칸의 x, y, hdg, cog는 가장 가까운 유효 값을 유지하고 sog는 0이다(NaN 없음).
    - 시간 창 안에 유효한 칸이 하나도 없는 선박은 빠진다. 결과는 MMSI 순.
    반환: [{"id", "mmsi", "name", "length", "x", "y", "hdg", "cog", "sog", "valid"}] (배열 길이 n+1)
    """
    n = int(round(duration / dt))
    tt = np.arange(n + 1) * float(dt)          # t_start 기준 상대 시각
    lo, hi = -max_gap, tt[-1] + max_gap        # 이 밖의 보고는 결과에 영향이 없다

    groups = {}
    for r in rows:
        rel = r["t"] - t_start
        if lo <= rel <= hi:
            groups.setdefault(r["mmsi"], {})[rel] = r   # 같은 시각이면 뒤 행을 쓴다

    tracks = []
    for mmsi in sorted(groups, key=_mmsi_key):
        g = groups[mmsi]
        keys = sorted(g)
        ts = np.array(keys)
        rs = [g[t] for t in keys]
        m = ts.size
        xs, ys = latlon_to_enu([r["lat"] for r in rs], [r["lon"] for r in rs], lat0, lon0)
        xs, ys = np.atleast_1d(xs), np.atleast_1d(ys)
        nan = float("nan")
        hdg_r = np.array([r["heading"] if r["heading"] is not None else
                          (r["cog"] if r["cog"] is not None else nan) for r in rs])
        cog_r = np.array([r["cog"] if r["cog"] is not None else nan for r in rs])
        sog_r = np.array([r["sog"] * KN if r["sog"] is not None else nan for r in rs])

        # 빠진 값 채우기: 보고 사이 이동으로 침로·속력을 추정
        if m > 1:
            j = np.minimum(np.arange(m), m - 2)
            ddx, ddy, ddt = xs[j + 1] - xs[j], ys[j + 1] - ys[j], ts[j + 1] - ts[j]
            move_hdg = np.degrees(np.arctan2(ddx, ddy)) % 360.0
            move_spd = np.hypot(ddx, ddy) / ddt
        else:
            move_hdg, move_spd = np.zeros(1), np.zeros(1)
        hdg_r = _fill_nearest(hdg_r)
        hdg_r = np.where(np.isnan(hdg_r), move_hdg, hdg_r)
        cog_r = np.where(np.isnan(cog_r), np.where(move_spd > 0.0, move_hdg, hdg_r), cog_r)
        sog_r = np.where(np.isnan(sog_r), move_spd, sog_r)
        cog_r = np.where(sog_r < STILL_SOG, hdg_r, cog_r)

        k = np.searchsorted(ts, tt, side="right") - 1      # 직전 보고
        kc, k1 = np.clip(k, 0, m - 1), np.clip(k + 1, 0, m - 1)
        gap = ts[k1] - ts[kc]
        since = tt - ts[kc]
        still = (np.hypot(xs[k1] - xs[kc], ys[k1] - ys[kc]) <= STILL_SOG * gap) & (gap <= STILL_GAP)
        interp = (k >= 0) & (k < m - 1) & ((gap <= max_gap) | still)
        ahead = (k >= 0) & ~interp & (since <= extrap)
        valid = interp | ahead

        w = np.where(interp, since / np.where(gap > 0, gap, 1.0), 0.0)
        c = np.radians(cog_r[kc])
        x = np.where(interp, xs[kc] + w * (xs[k1] - xs[kc]), xs[kc] + sog_r[kc] * np.sin(c) * since)
        y = np.where(interp, ys[kc] + w * (ys[k1] - ys[kc]), ys[kc] + sog_r[kc] * np.cos(c) * since)
        hdg = np.where(interp, (hdg_r[kc] + w * _wrap180(hdg_r[k1] - hdg_r[kc])) % 360.0, hdg_r[kc])
        cog = np.where(interp, (cog_r[kc] + w * _wrap180(cog_r[k1] - cog_r[kc])) % 360.0, cog_r[kc])
        sog = np.where(interp, sog_r[kc] + w * (sog_r[k1] - sog_r[kc]), sog_r[kc])
        if not valid.any():
            continue

        hold = np.where(valid, np.arange(n + 1), -1)
        hold = np.maximum.accumulate(hold)
        hold[hold < 0] = int(np.argmax(valid))
        names = [r["name"] for r in rs if r["name"]]
        lengths = [r["length"] for r in rs if r["length"] is not None]
        tracks.append({
            "id": mmsi,
            "mmsi": mmsi,
            "name": names[-1] if names else f"MMSI {mmsi}",
            "length": lengths[-1] if lengths else None,
            "x": x[hold],
            "y": y[hold],
            "hdg": hdg[hold],
            "cog": cog[hold],
            "sog": np.where(valid, sog, 0.0),
            "valid": valid,
        })
    return tracks


def tracks_to_targets_meta(tracks):
    """로그 meta.targets 항목: [{"id", "name", "source": "ais", "mmsi", "length"}]."""
    out = []
    for tr in tracks:
        length = tr["length"]
        if length is not None:
            length = int(length) if float(length).is_integer() else round(float(length), 1)
        out.append({"id": tr["id"], "name": tr["name"], "source": "ais", "mmsi": tr["mmsi"], "length": length})
    return out


def load_sample(name="busan_approach"):
    """패키지 AIS 샘플: {"origin": (lat0, lon0), "t_start": epoch 초, "rows", "spoof_target", "label"}."""
    if name not in SAMPLES:
        raise ValueError(f"AIS 샘플 '{name}'이(가) 없습니다. 있는 샘플: {', '.join(SAMPLES)}")
    info = SAMPLES[name]
    path = os.path.join(SAMPLE_DIR, f"{name}.csv")
    if not os.path.exists(path):
        raise ValueError(f"AIS 샘플 파일이 없습니다: {path}. 로컬 샘플은 tools/dma_sample.py로 만듭니다")
    rows = read_ais_csv(path)
    return {
        "origin": tuple(info["origin"]),
        "t_start": parse_time(info["start"]),
        "rows": rows,
        "spoof_target": info["spoof_target"],
        "label": info["label"],
    }


# ---------------------------------------------------------------- 가상 샘플 생성

NOAA_HEADER = ("MMSI", "BaseDateTime", "LAT", "LON", "SOG", "COG", "Heading", "VesselName", "IMO",
               "CallSign", "VesselType", "Status", "Length", "Width", "Draft", "Cargo", "TransceiverClass")

# 자선(CSV에는 없음): (0, -1800)에서 북쪽으로 6 m/s, t = 0..540 s. sim.ROUTE·OWN_SPEED와 같다.
_OWN_START = (0.0, -1800.0)
_OWN_VEL = (0.0, 6.0)
_SEED = 20240501

# 설계: 자선이 항로를 곧게 갈 때 최근접 거리 cpa(m)가 시각 tcpa(s)에 나오도록 배치한다.
# side는 그때 타선이 자선의 어느 쪽에 있는지(-1 서쪽·좌현, +1 동쪽·우현). 침로 cog(도), 속력 speed(m/s).
# 서쪽은 영도(태종대)라 좌현 횡단선(CHARLIE)은 남서쪽에서 북동진한다.
_BUSAN = (
    dict(mmsi="440999101", name="SAMPLE ALPHA", call="SMPL1", role="headon",
         cpa=250.0, tcpa=330.0, side=-1, cog=182.0, speed=5.0, crab=1.5,
         vtype=70, status=0, length=110, width=18, draft=6.5, cls="A"),
    dict(mmsi="440999102", name="SAMPLE BRAVO", call="SMPL2", role="crossing_giveway",
         cpa=350.0, tcpa=200.0, side=-1, cog=268.0, speed=5.0, crab=-2.0,
         vtype=80, status=0, length=95, width=16, draft=5.8, cls="A", gap=(300, 500)),
    dict(mmsi="440999103", name="SAMPLE CHARLIE", call="SMPL3", role="crossing_standon",
         cpa=400.0, tcpa=420.0, side=-1, cog=45.0, speed=4.5, crab=1.0,
         vtype=60, status=0, length=48, width=10, draft=2.6, cls="A", bad_at=150),
    dict(mmsi="440999104", name="SAMPLE DELTA", call="SMPL4", role="overtaking",
         cpa=300.0, tcpa=450.0, side=1, cog=2.0, speed=2.0, crab=0.0,
         vtype=30, status=None, length=18, width=5, draft=1.8, cls="B", no_heading=True),
    dict(mmsi="440999105", name="SAMPLE ECHO", call="SMPL5", role="none",
         anchor=(1450.0, 200.0), vtype=70, status=1, length=150, width=25, draft=8.9, cls="A"),
)


def _gauss(rng, sigma=1.0):
    # random()만 써서 Python 판이 달라도 같은 수열이 나온다(Box-Muller).
    u1, u2 = 1.0 - rng.random(), rng.random()
    return sigma * math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


def _randint(rng, lo, hi):
    return lo + int(rng.random() * (hi - lo + 1))


def _cpa_start(v):
    """설계 cpa·tcpa·side를 만족하는 tcpa 시각의 타선 위치."""
    vx, vy = v["speed"] * math.sin(math.radians(v["cog"])), v["speed"] * math.cos(math.radians(v["cog"]))
    rx, ry = vx - _OWN_VEL[0], vy - _OWN_VEL[1]
    px, py = ry, -rx                                   # 상대속도에 수직
    if px * v["side"] < 0:
        px, py = -px, -py
    s = v["cpa"] / math.hypot(px, py)
    ox, oy = _OWN_START[0] + _OWN_VEL[0] * v["tcpa"], _OWN_START[1] + _OWN_VEL[1] * v["tcpa"]
    return (ox + s * px, oy + s * py), (vx, vy)


def _vessel_reports(v, rng):
    """한 척의 보고 목록 [(t, x, y, sog_kn, cog, heading|511)] (t는 시작 기준 초)."""
    times, t = [], -60 + _randint(rng, 0, 5)
    while t <= 600:
        times.append(t)
        t += _randint(rng, 2, 12)                      # 2~12 s 불규칙 간격
    if "gap" in v:                                     # 보고 공백
        g0, g1 = v["gap"]
        times = sorted({tt for tt in times if tt <= g0 or tt >= g1} | {g0, g1})

    if "anchor" not in v:
        (x0, y0), (vx, vy) = _cpa_start(v)
    reps = []
    for t in times:
        if "anchor" in v:                              # 묘박: 선수가 조류 쪽으로 천천히 흔들린다
            h = 205.0 + 8.0 * math.sin(2.0 * math.pi * (t + 60) / 900.0)
            x = v["anchor"][0] - 120.0 * math.sin(math.radians(h))
            y = v["anchor"][1] - 120.0 * math.cos(math.radians(h))
            sog_kn = abs(0.1 + _gauss(rng, 0.05))
            cog = rng.random() * 360.0
        else:
            x, y = x0 + vx * (t - v["tcpa"]), y0 + vy * (t - v["tcpa"])
            h = v["cog"] + v["crab"]
            sog_kn = max(0.0, v["speed"] / KN + _gauss(rng, 0.1))
            cog = v["cog"] + _gauss(rng, 1.0)
        x, y = x + _gauss(rng, 3.5), y + _gauss(rng, 3.5)   # GPS 위치 잡음
        hdg = int(round(h + _gauss(rng, 0.7))) % 360
        if v.get("no_heading") or rng.random() < 0.08:
            hdg = 511
        reps.append((t, x, y, sog_kn, cog, hdg))
    return reps


def generate_busan_approach():
    """가상 AIS 샘플 'busan_approach'의 CSV 텍스트(NOAA 열). 고정 시드라 언제나 같은 결과다.

    samples/busan_approach.csv는 이 함수의 출력이다(python -m spoofguard.ais로 다시 쓴다).
    """
    info = SAMPLES["busan_approach"]
    lat0, lon0 = info["origin"]
    t0 = parse_time(info["start"])
    lines = []
    for i, v in enumerate(_BUSAN):
        reps = _vessel_reports(v, random.Random(_SEED + i))
        lat, lon = enu_to_latlon([r[1] for r in reps], [r[2] for r in reps], lat0, lon0)
        static = [v["name"], "", v["call"], str(v["vtype"]), "" if v["status"] is None else str(v["status"]),
                  str(v["length"]), str(v["width"]), f"{v['draft']:.1f}", "", v["cls"]]
        for (t, _, _, sog_kn, cog, hdg), la, lo in zip(reps, lat, lon):
            lines.append((t, v["mmsi"], [f"{la:.5f}", f"{lo:.5f}", f"{sog_kn:.1f}",
                                         f"{round(cog % 360.0, 1) % 360.0:.1f}", str(hdg)] + static))
        if "bad_at" in v:                              # 위치 없음(91/181) 보고 한 줄
            lines.append((v["bad_at"], v["mmsi"], ["91.00000", "181.00000", "102.3", "360.0", "511"] + static))

    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(NOAA_HEADER)
    for t, mmsi, rest in sorted(lines, key=lambda e: (e[0], e[1])):
        stamp = datetime.fromtimestamp(t0 + t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        w.writerow([mmsi, stamp] + rest)
    return out.getvalue()


if __name__ == "__main__":
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    path = os.path.join(SAMPLE_DIR, "busan_approach.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(generate_busan_approach())
    print(path)
