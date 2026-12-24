#!/usr/bin/env python3
"""자이로 침로와 GNSS 항적 방향의 시간 어긋남을 잰다(docs/real-data.md §20).

기록 장치의 시계를 고친 것이 맞는지 GGA 문장의 시각을 쓰지 않고 확인한다. 침로의 1초 변화율과 GNSS 위치로 낸
항적 방향의 1초 변화율이 가장 잘 맞는 어긋남(교차상관이 가장 큰 초)을 낸다. 양수는 침로 기록이 항적 방향보다
늦다는 뜻이고 음수는 침로가 먼저 바뀐다는 뜻이다. 배가 돌 때는 침로가 항적보다 먼저 바뀌므로 몇 초의 음수가 정상이다.

- 대지 속력이 2~15 m/s인 초만 쓴다. 1초 변화가 5도를 넘는 초는 뺀다(튄 값).
- 두 변화율을 10초 이동 평균으로 고른다. 어긋남은 −90~+90초에서 찾는다.

실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/clock_check.py ../results/ncei-0309233/track.csv
"""
from __future__ import annotations

import argparse
import csv
import sys

import numpy as np

M_PER_DEG = 111194.9
SPAN = 90          # s, 어긋남을 찾는 범위
SMOOTH = 10        # s, 이동 평균
SPEED = (2.0, 15.0)    # m/s, 쓰는 대지 속력의 범위
MAX_STEP = 5.0     # 도, 1초 변화가 이보다 크면 뺀다


def load(path):
    """track.csv → (t, lat, lon, hdg). 위치나 침로가 빈 줄은 뺀다."""
    t, lat, lon, hdg = [], [], [], []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if not row["lat"] or not row["hdg"]:
                continue
            t.append(float(row["t"]))
            lat.append(float(row["lat"]))
            lon.append(float(row["lon"]))
            hdg.append(float(row["hdg"]))
    return np.array(t), np.array(lat), np.array(lon), np.array(hdg)


def _wrap(d):
    return (d + 180.0) % 360.0 - 180.0


def heading_course_shift(t, lat, lon, hdg, span=SPAN, smooth=SMOOTH):
    """(가장 잘 맞는 어긋남 s, 그때의 상관, 0초에서의 상관, 쓴 초의 수). t는 1초 간격의 시각(빈 초가 있어도 된다)."""
    t = np.asarray(t, dtype=float)
    n = int(t[-1] - t[0]) + 1
    idx = (t - t[0]).astype(int)
    la, lo, hd = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    la[idx], lo[idx], hd[idx] = lat, lon, hdg
    north = np.diff(la) * M_PER_DEG
    east = np.diff(lo) * M_PER_DEG * np.cos(np.radians(la[:-1]))
    speed = np.hypot(north, east)
    course = np.degrees(np.arctan2(east, north))
    ok = np.isfinite(course) & (speed > SPEED[0]) & (speed < SPEED[1])
    dc = _wrap(np.diff(course))
    dh = _wrap(np.diff(hd[:-1]))
    good = ok[:-1] & ok[1:] & np.isfinite(dc) & np.isfinite(dh) & (np.abs(dc) < MAX_STEP) & (np.abs(dh) < MAX_STEP)
    kernel = np.ones(smooth) / smooth
    dc = np.convolve(np.where(good, dc, 0.0), kernel, mode="same")
    dh = np.convolve(np.where(good, dh, 0.0), kernel, mode="same")
    corr = {}
    for s in range(-span, span + 1):
        a, b = (dc[: dc.size - s], dh[s:]) if s >= 0 else (dc[-s:], dh[: dh.size + s])
        den = np.sqrt(np.sum(a * a) * np.sum(b * b))
        corr[s] = float(np.sum(a * b) / den) if den > 0 else 0.0
    best = max(corr, key=corr.get)
    return best, corr[best], corr[0], int(good.sum())


def main(argv=None):
    ap = argparse.ArgumentParser(description="자이로 침로와 GNSS 항적 방향의 시간 어긋남")
    ap.add_argument("tracks", nargs="+", help="track.csv 파일들")
    a = ap.parse_args(argv)
    for path in a.tracks:
        s, r, r0, n = heading_course_shift(*load(path))
        print(f"{path}: 어긋남 {s:+d} s (상관 {r:.3f}, 0초에서 {r0:.3f}, 쓴 초 {n})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
