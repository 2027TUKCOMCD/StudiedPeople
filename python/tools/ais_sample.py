"""NOAA MarineCadastre AIS(실제 기록)에서 시나리오용 AIS 샘플(spoofguard/samples/<이름>.csv)을 잘라 낸다.

1. 일별 파일(zip, 약 350 MB)을 받으며 바로 풀어 해도 범위 안의 행만 남긴다(results/ais-cache/에 캐시).
   원본 zip은 디스크에 남기지 않는다. curl과 tar(bsdtar 또는 GNU tar)가 필요하다.
2. 시작 시각부터 시나리오의 평가 길이(scenarios.py의 "duration") 동안 자선이 계획 항로를 6 m/s로 갈 때,
   그 경로에 가장 가까이 오는 거리(CPA)가 max_cpa 안인 선박을 가까운 순으로 max_vessels척 고른다.
3. 고른 선박의 보고(시작 1분 전 ~ 끝 1분 뒤)를 NOAA 열 그대로 쓴다.

NOAA AIS는 미국 정부 자료(퍼블릭 도메인)이고 2015년 이후 일별 파일은 선박마다 1분 간격으로 걸러져 있다.

    cd python && ../.venv/bin/python tools/ais_sample.py nyc_upper_bay
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import ais  # noqa: E402
from spoofguard.scenarios import SCENARIOS  # noqa: E402

CACHE = os.path.join(HERE, "..", "..", "results", "ais-cache")
CHARTS = os.path.join(HERE, "..", "spoofguard", "charts")
NOAA = "https://coast.noaa.gov/htdata/CMSP/AISDataHandler/{year}/AIS_{date}.zip"
OWN_SPEED = 6.0
MIN_SEEN = 270.0      # s, 창 안에서 이만큼은 보고가 있는 선박만 고른다

SPECS = {
    "nyc_upper_bay": {
        "scenario": "nyc",
        "chart": "nyc_upper_bay",
        "date": "2023-06-01",
        "start": "2023-06-01T18:02:00Z",          # 현지 14:02(동부 서머타임)
        "route": [[-1000.0, -1300.0], [-300.0, 3300.0]],
        "max_cpa": 500.0,
        "max_vessels": 20,
    },
    "sf_golden_gate": {
        "scenario": "sf",
        "chart": "sf_golden_gate",
        "date": "2023-06-01",
        "start": "2023-06-01T12:56:00Z",          # 현지 05:56(태평양 서머타임)
        "route": [[-2120.0, -90.0], [3080.0, 1160.0]],
        "max_cpa": 800.0,
        "max_vessels": 8,
    },
}


def _bbox(chart):
    """해도 격자 범위를 위경도 사각형으로(조금 넓게)."""
    xmin, xmax, ymin, ymax = chart["area"]
    lat0, lon0 = chart["origin"]["lat"], chart["origin"]["lon"]
    lat, lon = ais.enu_to_latlon(np.array([xmin, xmax, xmin, xmax]), np.array([ymin, ymin, ymax, ymax]), lat0, lon0)
    return float(lat.min()) - 0.01, float(lat.max()) + 0.01, float(lon.min()) - 0.01, float(lon.max()) + 0.01


def fetch_day(date, name, chart):
    """그날 NOAA 일별 파일을 내려받으며 풀어, 해도 범위 안의 행만 캐시 CSV로 쓴다."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{date}-{name}.csv")
    if os.path.exists(path):
        return path
    url = NOAA.format(year=date[:4], date=date.replace("-", "_"))
    la0, la1, lo0, lo1 = _bbox(chart)
    print(f"  {url} 받는 중(약 350 MB, 해도 범위만 남김)", file=sys.stderr)
    curl = subprocess.Popen(["curl", "-sfL", url], stdout=subprocess.PIPE)
    untar = subprocess.Popen(["tar", "-xOf", "-"], stdin=curl.stdout, stdout=subprocess.PIPE)
    curl.stdout.close()
    kept = 0
    with open(path + ".part", "w", encoding="utf-8", newline="") as out:
        for k, line in enumerate(io.TextIOWrapper(untar.stdout, encoding="utf-8", errors="replace")):
            if k == 0:
                out.write(line)
                continue
            parts = line.split(",", 4)
            try:
                lat, lon = float(parts[2]), float(parts[3])
            except (IndexError, ValueError):
                continue
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                out.write(line)
                kept += 1
    if untar.wait() != 0 or curl.wait() != 0:
        raise RuntimeError(f"내려받기·풀기에 실패했습니다: {url}")
    os.replace(path + ".part", path)
    print(f"  {kept}행 → {path}", file=sys.stderr)
    return path


def select(rows, chart, start, route, max_cpa, max_vessels, duration, dt=5.0):
    """자선 계획 경로(항로 시작점에서 OWN_SPEED, 항로 끝에서 멈춤)에 가장 가까이 오는 선박을 고른다."""
    lat0, lon0 = chart["origin"]["lat"], chart["origin"]["lon"]
    tracks = ais.build_tracks(rows, lat0, lon0, ais.parse_time(start), duration, dt)
    (ax, ay), (bx, by) = route
    length = math.hypot(bx - ax, by - ay)
    t = np.arange(len(tracks[0]["x"])) * dt if tracks else np.zeros(0)
    own = np.array([ax, ay]) + np.minimum(OWN_SPEED * t, length)[:, None] * np.array([(bx - ax) / length, (by - ay) / length])
    picks = []
    for tr in tracks:
        v = tr["valid"]
        if v.sum() * dt < MIN_SEEN:
            continue
        d = np.where(v, np.hypot(tr["x"] - own[:, 0], tr["y"] - own[:, 1]), np.inf)
        k = int(np.argmin(d))
        if d[k] <= max_cpa:
            picks.append({"mmsi": str(tr["mmsi"]), "name": tr["name"], "cpa": float(d[k]), "tcpa": float(t[k]),
                          "sog": float(np.nanmax(tr["sog"][v]))})
    picks.sort(key=lambda p: p["cpa"])
    return picks[:max_vessels]


def write_sample(src_path, picks, start, duration, out_path):
    t0 = ais.parse_time(start)
    keep = {p["mmsi"] for p in picks}
    n = 0
    with open(src_path, encoding="utf-8", newline="") as fh, open(out_path, "w", encoding="utf-8", newline="") as out:
        r = csv.reader(fh)
        w = csv.writer(out, lineterminator="\n")
        w.writerow(next(r))
        for row in r:
            if row[0] in keep and t0 - 60 <= ais.parse_time(row[1]) <= t0 + duration + 60:
                w.writerow(row)
                n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="NOAA AIS로 시나리오 AIS 샘플을 만든다")
    ap.add_argument("name", help=f"샘플 이름: {', '.join(SPECS)}")
    ap.add_argument("--start", help="시작 시각(UTC, 예: 2023-06-01T18:02:00Z). 없으면 설정값")
    ap.add_argument("--route", help='계획 항로 JSON(예: "[[-1000,-1300],[-300,3300]]"). 없으면 설정값')
    a = ap.parse_args(argv)
    if a.name not in SPECS:
        ap.error(f"모르는 샘플: {a.name}")
    spec = dict(SPECS[a.name])
    spec["start"] = a.start or spec["start"]
    spec["route"] = json.loads(a.route) if a.route else spec["route"]
    if not spec["start"] or not spec["route"]:
        ap.error("시작 시각과 항로를 정해 주세요(--start, --route)")
    with open(os.path.join(CHARTS, f"{spec['chart']}.json"), encoding="utf-8") as fh:
        chart = json.load(fh)
    src = fetch_day(spec["date"], spec["chart"], chart)
    rows = ais.read_ais_csv(src)
    duration = SCENARIOS[spec["scenario"]]["duration"]
    picks = select(rows, chart, spec["start"], spec["route"], spec["max_cpa"], spec["max_vessels"], duration)
    out = os.path.join(ais.SAMPLE_DIR, f"{a.name}.csv")
    n = write_sample(src, picks, spec["start"], duration, out)
    for p in picks:
        print(f"  {p['mmsi']} {p['name'] or '-':<22} CPA {p['cpa']:5.0f} m @ {p['tcpa']:3.0f} s  최대 {p['sog']:.1f} m/s",
              file=sys.stderr)
    print(f"{len(picks)}척, 보고 {n}개 → {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
