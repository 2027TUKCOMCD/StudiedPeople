"""여러 실측 항해의 real_validate 결과를 해역 종류별로 모은다(docs/real-data.md §8).

해역 종류는 넓은 바다, 항만 접근, 좁은 수로 셋이다. 창의 해역은 창 첫 점의 위치로 정한다.
항만 입구 둘레의 사각형(HARBORS) 안이면 항만 접근이고, 아니면 항해마다 정한 기본 종류(DEFAULT)다.
입력은 real_validate의 결과 폴더(result.json)이고, 폴더 경로의 ncei-<번호>로 항해를 안다.

    cd python && ../.venv/bin/python -I tools/real_pool.py ../results/ncei-*/random/trail6-ant-core -o pool.md

2026-12-14에 항해 일곱 개를 더했다(EXTRA, docs/real-data.md §11). 처음 다섯 항해(DEFAULT)의 해역은 그대로다.
더한 사각형(REGIONS)은 HARBORS 다음에 본다. 좁은 수로는 양쪽이 약 20 km 안에서 땅으로 막힌 물길(해협, 내해, 섬 사이)이다.
사각형은 탐지 결과를 보기 전에 항적과 해도의 지명만으로 정했다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import numfmt  # noqa: E402
from spoofguard.compare import _prop  # noqa: E402

ZONE_NAMES = {"open": "넓은 바다", "harbor": "항만 접근", "channel": "좁은 수로"}
LABELS = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "kfnis": "칼만", "kfnis_ch": "칼만(수로)"}

# 항만 접근 사각형: 이름, 위도 최소, 최대, 경도 최소, 최대(도)
HARBORS = [
    ("금문교 접근", 37.60, 37.85, -122.75, -122.30),
    ("야키나만 입구", 44.50, 44.70, -124.25, -123.90),
    ("체서피크만 입구", 36.80, 37.15, -76.45, -75.95),
    ("내러갠섯만과 입구", 41.25, 41.70, -71.60, -71.10),
    ("파스카굴라 접근", 30.10, 30.50, -88.80, -88.30),
]
# 항해(NCEI Accession)마다 사각형 밖 창의 종류
DEFAULT = {
    "0302616": "channel",   # 오스카 다이슨호: 퓨젓사운드 ~ 내항로의 좁은 수로
    "0302513": "open",      # 벨 M. 시마다호: 샌프란시스코 ~ 뉴포트(오리건) 연안
    "0313281": "open",      # 파이시스호: 노퍽 ~ 내러갠섯만 연안
    "0309233": "open",      # 고든 건터호: 멕시코만 남동부 ~ 파스카굴라
    "0306558": "open",      # 헨리 B. 비글로호: 내러갠섯만과 로드아일랜드 해협
}


# 2026-12-14에 더한 항해. 사각형 밖 창의 종류
EXTRA = {
    "0311830": "open",      # 오스카 다이슨호: 컬럼비아강 앞 ~ 워싱턴 연안 ~ 후안데푸카 해협
    "0312104": "channel",   # 오스카 다이슨호: 퓨젓사운드 안 짧은 항해
    "0318487": "channel",   # 벨 M. 시마다호: 코디액 ~ 알래스카만 ~ 알래스카 남동부와 브리티시컬럼비아 내항로
    "0313280": "open",      # 파이시스호: 로드아일랜드 해협
    "0307703": "open",      # 파이시스호: 롱아일랜드 해협 ~ 이스트강 ~ 뉴저지와 델마바 연안 ~ 체서피크만 입구
    "0318582": "open",      # 헨리 B. 비글로호: 내러갠섯만과 로드아일랜드 해협
    "0314981": "open",      # 페어웨더호: 알래스카만 ~ 코디액섬 둘레
}
# 더한 사각형: 이름, 종류, 위도 최소, 최대, 경도 최소, 최대(도). HARBORS 다음에 앞에서부터 본다.
REGIONS = [
    ("코디액 접근(치니악만)", "harbor", 57.60, 57.90, -152.65, -152.10),
    ("뉴욕항 접근(로어만)", "harbor", 40.38, 40.60, -74.10, -73.70),
    ("이스트강과 뉴욕 어퍼만", "channel", 40.60, 40.90, -74.10, -73.80),
    ("롱아일랜드 해협(서)", "channel", 40.78, 41.15, -73.80, -73.00),
    ("롱아일랜드 해협(동)", "channel", 40.95, 41.35, -73.00, -71.85),
    ("후안데푸카 해협과 퓨젓사운드", "channel", 47.00, 48.75, -124.70, -122.00),
    ("마멋만과 애포그낵섬 수로", "channel", 57.90, 58.45, -153.00, -151.85),
    ("마멋만과 애포그낵섬 수로", "channel", 57.70, 57.90, -153.00, -152.65),
    ("알래스카만", "open", 55.00, 60.50, -153.50, -136.70),
]
VOYAGES = {**DEFAULT, **EXTRA}


def region_of(voyage, lat, lon):
    """(사각형 이름 또는 None, 해역 종류). HARBORS, REGIONS 순서로 보고, 어디에도 없으면 항해의 기본 종류다."""
    for name, la0, la1, lo0, lo1 in HARBORS:
        if la0 <= lat <= la1 and lo0 <= lon <= lo1:
            return name, "harbor"
    for name, zone, la0, la1, lo0, lo1 in REGIONS:
        if la0 <= lat <= la1 and lo0 <= lon <= lo1:
            return name, zone
    return None, VOYAGES.get(voyage, "open")


def zone_of(voyage, lat, lon):
    return region_of(voyage, lat, lon)[1]


def load(path):
    m = re.search(r"ncei-(\d+)", os.path.abspath(path))
    if not m:
        raise SystemExit(f"{path}: 경로에 ncei-<번호>가 없습니다")
    with open(os.path.join(path, "result.json"), encoding="utf-8") as f:
        return m.group(1), json.load(f)


def pool(runs, kinds=None):
    """runs: [(voyage, result)]. 반환: 항해별 행과 해역 종류별 행. 행은 창 수, 조류 변화 비율, 탐지기별 오경보."""
    if kinds is None:
        kinds = [k for k in runs[0][1]["kinds"] if all(k in r["kinds"] for _, r in runs)]
    rows, acc = [], {}
    for voyage, r in runs:
        meta = r["windowMeta"]
        zone = np.array([zone_of(voyage, m["lat"], m["lon"]) for m in meta])
        cr = np.array([m["curRange180"] for m in meta])
        fa = {}
        for k in kinds:
            hit = np.zeros(len(meta), dtype=bool)
            hit[r["kinds"][k]["falseAlarmWindows"]] = True
            fa[k] = hit
        for z in ZONE_NAMES:
            sel = zone == z
            if not sel.any():
                continue
            row = {"voyage": voyage, "zone": z, "n": int(sel.sum()),
                   "cr3": _prop(cr[sel] >= 0.3), "cr5": _prop(cr[sel] >= 0.5),
                   "fa": {k: _prop(fa[k][sel]) for k in kinds}}
            rows.append(row)
            a = acc.setdefault(z, {"cr": [], "fa": {k: [] for k in kinds}})
            a["cr"].append(cr[sel])
            for k in kinds:
                a["fa"][k].append(fa[k][sel])
    pooled = []
    for z in ZONE_NAMES:
        if z not in acc:
            continue
        cr = np.concatenate(acc[z]["cr"])
        pooled.append({"voyage": "모두", "zone": z, "n": int(cr.size), "cr3": _prop(cr >= 0.3), "cr5": _prop(cr >= 0.5),
                       "fa": {k: _prop(np.concatenate(acc[z]["fa"][k])) for k in kinds}})
    return kinds, rows, pooled


def _p(pr, ci=False):
    if not pr["n"]:
        return "-"
    s = numfmt.prop(pr) + "%"   # 횟수에서 바로 셈한다
    return s + (f" ({numfmt.pct(pr['ci95'][0])}~{numfmt.pct(pr['ci95'][1])}%)" if ci else "")


def report_md(kinds, rows, pooled):
    head = ("| 항해 | 해역 | 창 | 조류 변화 0.3 m/s 이상 | 0.5 m/s 이상 | "
            + " | ".join(LABELS.get(k, k) for k in kinds) + " |")
    sep = "|---|---|---:|---:|---:|" + "---:|" * len(kinds)
    L = ["# 실측 항해의 해역 종류별 오경보\n",
         "조류 변화: 창을 180 s씩 셋으로 나눠 구한 겉보기 조류의 최댓값과 최솟값의 차(real_validate의 curRange180).",
         "항만 접근 사각형: " + ", ".join(f"{n}({a:g}~{b:g}°N, {-d:g}~{-c:g}°W)" for n, a, b, c, d in HARBORS) + "\n",
         "## 항해별\n", head, sep]
    for r in rows:
        L.append(f"| {r['voyage']} | {ZONE_NAMES[r['zone']]} | {r['n']} | {_p(r['cr3'])} | {_p(r['cr5'])} | "
                 + " | ".join(_p(r["fa"][k]) for k in kinds) + " |")
    L += ["\n## 해역 종류별(모든 항해)\n", head, sep]
    for r in pooled:
        L.append(f"| {r['voyage']} | {ZONE_NAMES[r['zone']]} | {r['n']} | {_p(r['cr3'])} | {_p(r['cr5'])} | "
                 + " | ".join(_p(r["fa"][k], ci=True) for k in kinds) + " |")
    L.append("\n칸마다 오경보율(위조 없는 창 가운데 경보가 난 비율). 모은 표의 괄호는 95% 구간(Wilson)이다.\n")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="real_pool", description="실측 항해 결과를 해역 종류별로 모은다")
    ap.add_argument("runs", nargs="+", help="real_validate 결과 폴더(result.json)")
    ap.add_argument("--kinds", help="쉼표로 나눈 탐지기 이름(기본: 모든 입력에 있는 탐지기)")
    ap.add_argument("-o", "--out", required=True, help="출력 report.md")
    args = ap.parse_args(argv)
    runs = [load(p) for p in args.runs]
    kinds, rows, pooled = pool(runs, args.kinds.split(",") if args.kinds else None)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(report_md(kinds, rows, pooled))
    print(f"{args.out}: 항해 {len(runs)}개, 창 {sum(r['n'] for r in pooled)}개", file=sys.stderr)


if __name__ == "__main__":
    main()
