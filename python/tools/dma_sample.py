"""덴마크 해사청(DMA) AIS 일별 CSV에서 로컬 시나리오용 AIS 샘플(spoofguard/samples/<이름>.csv)을 잘라 낸다.

공식 페이지에 이용 조건이 없어(2026-11-02 확인) 잘라 낸 샘플은 다시 배포하지 않는다. 샘플은 .gitignore와
.dockerignore로 저장소와 이미지에서 빼고, 시나리오는 "local"로 표시해 미리 계산 데이터(data/)에도 넣지 않는다.

같이 쓰는 지형 없는 해도(charts/<이름>.json)는 자료가 들어 있지 않아 저장소에 둔다. 해도가 없으면 시뮬레이터가
오류 없이 가상 항만을 쓰므로, 실제 해도를 구하기 전까지 지형이 없다는 것을 드러내는 평평한 격자를 쓴다.

일별 파일은 약 800 MB(zip)다. 원본을 저장하지 않으려면 표준 입력으로 흘려 넣는다.

    cd python
    curl -sSfL http://aisdata.ais.dk/aisdk-2025-03-12.zip | bsdtar -xOf - | ../.venv/bin/python tools/dma_sample.py oresund_helsingor -
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import sys
import zlib
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import ais  # noqa: E402

CHARTS = os.path.join(HERE, "..", "spoofguard", "charts")
DURATION = 540.0
MARGIN = 60.0
FIELDS = ("mmsi", "timestamp", "lat", "lon", "sog", "cog", "heading", "name", "length")
# 열 이름(소문자, 공백·밑줄 제거) → 내부 키. DMA 원본 이름이 앞, 걸러 낸 파일의 이름이 뒤.
COLUMNS = {
    "mmsi": ("mmsi",),
    "t": ("#timestamp", "timestamp", "t"),
    "lat": ("latitude", "lat"),
    "lon": ("longitude", "lon"),
    "sog": ("sog",),
    "cog": ("cog",),
    "heading": ("heading", "hdg"),
    "ship": ("shiptype", "ship"),
    "length": ("length", "len"),
}

SPECS = {
    "oresund_helsingor": {
        "chart": "oresund_flat",
        "start": "2025-03-12T07:08:10Z",          # 실제 CPA 07:14:50의 400 s 전
        "mmsi": ["212900000"],                    # 남행 화물선 88 m. 상대 페리는 자선 자리라 뺀다
    },
}


def iso_time(s):
    """DMA 시각(DD/MM/YYYY HH:MM:SS, UTC) → ISO 8601. 못 읽으면 None."""
    try:
        d = datetime.strptime(s.strip(), "%d/%m/%Y %H:%M:%S")
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def convert(lines, mmsi, start):
    """DMA CSV 줄들에서 고른 선박의 시작 1분 전 ~ 끝 1분 뒤 보고를 샘플 행으로 바꾼다."""
    reader = csv.reader(lines)
    keys = [h.strip().lower().replace("_", "").replace(" ", "") for h in next(reader)]
    idx = {}
    for field, names in COLUMNS.items():
        hit = [keys.index(nm) for nm in names if nm in keys]
        if not hit:
            raise ValueError(f"DMA CSV에 필요한 열이 없습니다: {field} (머리글: {', '.join(keys)})")
        idx[field] = hit[0]
    t0 = ais.parse_time(start)
    keep = set(mmsi)
    rows = {}
    for rec in reader:
        if len(rec) <= max(idx.values()) or rec[idx["mmsi"]].strip() not in keep:
            continue
        stamp = iso_time(rec[idx["t"]])
        if stamp is None or not t0 - MARGIN <= ais.parse_time(stamp) <= t0 + DURATION + MARGIN:
            continue
        # DMA 파일에는 같은 초의 같은 보고가 두 번 든 줄이 있다
        rows.setdefault((rec[idx["mmsi"]].strip(), stamp), {
            "mmsi": rec[idx["mmsi"]].strip(), "timestamp": stamp, "lat": rec[idx["lat"]], "lon": rec[idx["lon"]],
            "sog": rec[idx["sog"]], "cog": rec[idx["cog"]], "heading": rec[idx["heading"]],
            "name": rec[idx["ship"]], "length": rec[idx["length"]]})
    return [rows[k] for k in sorted(rows)]


def flat_chart(name, origin, half=6000.0, depth=30.0):
    """위험물도 조류도 없는 해도. 격자 3×3이면 된다."""
    pack = lambda raw: base64.b64encode(zlib.compress(raw)).decode("ascii")
    cells = 9
    return {
        "schema": "spoofguard.chart/1", "id": name, "name": "외레순 (지형 없음)", "place": "헬싱외르 앞바다",
        "source": {"title": "지형 자료 없음. 조우 시험용 평평한 격자", "notForNavigation": True,
                   "note": "육지, 수심, 조류가 없다. 좌초와 사고율은 잴 수 없고 NOAA 시나리오와 비교할 수 없다."},
        "origin": {"lat": origin[0], "lon": origin[1]}, "area": [-half, half, -half, half], "dx": half, "nx": 3, "ny": 3,
        "draft": 3.0, "tide": {"to": 0.0, "speed": 0.0},
        "depth": pack(int(depth * 10).to_bytes(2, "little", signed=True) * cells),
        "hazardDist": pack((9999).to_bytes(2, "little", signed=True) * cells),
        "hazardIndex": pack(bytes(cells)),
        "hazards": [], "land": [], "reefs": [], "obstacles": [], "buoys": [], "export": {"step": 1},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="DMA AIS로 로컬 시나리오 샘플을 만든다")
    ap.add_argument("name", help=f"샘플 이름: {', '.join(SPECS)}")
    ap.add_argument("source", help="DMA 일별 CSV 경로. -이면 표준 입력")
    a = ap.parse_args(argv)
    if a.name not in SPECS:
        ap.error(f"모르는 샘플: {a.name}")
    spec = SPECS[a.name]
    if a.source == "-":
        rows = convert(sys.stdin, spec["mmsi"], spec["start"])
    else:
        with open(a.source, encoding="utf-8-sig", newline="") as fh:
            rows = convert(fh, spec["mmsi"], spec["start"])
    if not rows:
        raise SystemExit("고른 선박의 보고가 없습니다. 날짜가 맞는 파일인지 확인하세요")
    out = os.path.join(ais.SAMPLE_DIR, f"{a.name}.csv")
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    chart = os.path.join(CHARTS, f"{spec['chart']}.json")
    if not os.path.exists(chart):
        with open(chart, "w", encoding="utf-8") as fh:
            json.dump(flat_chart(spec["chart"], ais.SAMPLES[a.name]["origin"]), fh, ensure_ascii=False)
            fh.write("\n")
    print(f"{len({r['mmsi'] for r in rows})}척, 보고 {len(rows)}개 → {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
