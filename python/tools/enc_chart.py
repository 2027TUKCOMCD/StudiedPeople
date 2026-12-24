"""NOAA ENC(전자해도)로 실제 해역 해도 파일(spoofguard/charts/<이름>.json)을 만든다.

NOAA ENC Direct to GIS(ArcGIS REST)에서 수심 구역·준설 구역·육지·암초·침몰선·장애물·부표·이름 붙은 해역을
GeoJSON으로 받아, 원점의 접평면 좌표(ENU, m)로 옮기고 시뮬레이터가 쓰는 격자로 굽는다.

- 수심: 수심 구역·준설 구역의 DRVAL1(그 구역에서 가장 얕은 수심, 보수적)을 칸마다 채운다. 접근(approach) 축척을
  먼저 칠하고 항만(harbour) 축척으로 덮는다. 육지와 자료가 없는 칸은 육지로 본다.
- 점 위험물: 흘수보다 얕거나 수심을 모르는 암초·침몰선·장애물을 반지름 15 m 원으로 얕게 만든다.
- 위험물: 흘수보다 얕은 칸의 연결 성분(육지, 얕은 곳)마다 하나. 이름은 육지·이름 붙은 해역·암초 이름에서 찾는다.
- 위험물 거리: 칸마다 가장 가까운 위험물까지의 거리(안이면 음수)와 그 위험물 번호.

격자 세 개는 int16·uint8 배열을 zlib으로 압축해 base64로 넣는다(브라우저 Pyodide도 표준 라이브러리로 푼다).
ENC는 미국 정부 저작물(퍼블릭 도메인)이다. 항해용이 아니다.

    cd python && ../.venv/bin/python tools/enc_chart.py nyc_upper_bay    # 받기(캐시) + 굽기
    ../.venv/bin/python tools/enc_chart.py --all
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard.ais import latlon_to_enu  # noqa: E402

BASE = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
CACHE = os.path.join(HERE, "..", "..", "results", "enc-cache")
OUT_DIR = os.path.join(HERE, "..", "spoofguard", "charts")
SCHEMA = "spoofguard.chart/1"
DRAFT = 3.0
DX = 25.0              # 시뮬레이터 격자(m)
EXPORT_DX = 50.0       # 뷰어로 보내는 수심 격자(m)
POINT_R = 15.0         # 점 위험물 반지름(m)
MAX_MARKS = 15         # 뷰어에 그릴 암초·침몰선 수(해안에서 떨어진 것, 원점에서 가까운 순)
LABELED_MARKS = 4      # 그중 이름표를 붙일 수(이름이 있는 것은 모두)
_DIRS = ("북쪽", "북동쪽", "동쪽", "남동쪽", "남쪽", "남서쪽", "서쪽", "북서쪽")
SIMPLIFY = 6.0         # 뷰어용 해안선 단순화 허용 오차(m)

# (서비스, 레이어 번호): 접근 축척을 먼저, 항만 축척을 나중에(더 자세한 쪽이 덮는다)
LAYERS = {
    "depth": [("enc_approach", 232), ("enc_harbour", 227)],
    "dredged": [("enc_approach", 233), ("enc_harbour", 228)],
    "land": [("enc_approach", 238), ("enc_harbour", 233)],
    "named": [("enc_approach", 242), ("enc_harbour", 237)],
    "rock": [("enc_approach", 37), ("enc_harbour", 34)],
    "wreck": [("enc_approach", 39), ("enc_harbour", 36)],
    "obstruction": [("enc_approach", 36), ("enc_harbour", 33)],
    "buoy_lateral": [("enc_approach", 8), ("enc_harbour", 6)],
    "buoy_isolated": [("enc_approach", 7), ("enc_harbour", 5)],
    "buoy_special": [("enc_approach", 10), ("enc_harbour", 8)],
    "buoy_safe": [("enc_approach", 9), ("enc_harbour", 7)],
}

SPECS = {
    "nyc_upper_bay": {
        "name": "뉴욕항 내항 (Upper New York Bay)",
        "place": "미국 뉴욕·뉴저지",
        "bbox": (-74.105, 40.585, -73.995, 40.715),      # 받는 범위: 서경, 남위도, 동경, 북위도
        "origin": (40.6450, -74.0450),                  # 접평면 원점(위도, 경도)
        "area": (-3200.0, 3200.0, -4000.0, 4600.0),     # 격자 범위(m): xmin, xmax, ymin, ymax
        "tide": {"to": 15.0, "speed": 0.45},            # 근사 창조류(내항 쪽, 깊은 곳에서 가장 셈)
    },
    "sf_golden_gate": {
        "name": "샌프란시스코 금문교 (Golden Gate)",
        "place": "미국 캘리포니아",
        "bbox": (-122.555, 37.775, -122.445, 37.845),
        "origin": (37.8100, -122.4900),
        "area": (-4400.0, 4000.0, -3600.0, 3600.0),
        "tide": {"to": 255.0, "speed": 0.9},            # 근사 썰물(바다 쪽으로, 금문 해협은 조류가 세다)
    },
}


# ── 받기 ────────────────────────────────────────────────

def _get(url, params, tries=8):
    data = urllib.parse.urlencode(params).encode()
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=90) as res:
                text = res.read().decode("utf-8")
            if text.lstrip().startswith("{"):
                out = json.loads(text)
                if "error" not in out:
                    return out
        except (OSError, ValueError):
            pass
        time.sleep(3.0 * (k + 1))      # 서버가 바쁘면 "Could not access any server machines"를 돌려준다
    raise RuntimeError(f"ENC 서버가 응답하지 않습니다: {url}")


def fetch_layer(service, layer, bbox, page=1000):
    """bbox(서경, 남위도, 동경, 북위도)에 걸치는 객체를 모두 받는다(페이지 단위)."""
    url = f"{BASE}/{service}/MapServer/{layer}/query"
    feats, offset = [], 0
    while True:
        out = _get(url, {
            "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "outSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "true",
            "f": "geojson", "resultOffset": offset, "resultRecordCount": page,
        })
        got = out.get("features", [])
        feats += got
        more = out.get("exceededTransferLimit") or out.get("properties", {}).get("exceededTransferLimit")
        if not more or not got:
            return feats
        offset += len(got)
        time.sleep(1.0)


def fetch(name, refresh=False):
    spec = SPECS[name]
    os.makedirs(CACHE, exist_ok=True)
    raw = {}
    for kind, sources in LAYERS.items():
        raw[kind] = []
        for service, layer in sources:
            path = os.path.join(CACHE, f"{name}-{service}-{layer}.geojson")
            if refresh or not os.path.exists(path):
                feats = fetch_layer(service, layer, spec["bbox"])
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump({"type": "FeatureCollection", "features": feats}, fh)
                time.sleep(1.5)
            with open(path, encoding="utf-8") as fh:
                raw[kind].append((service, json.load(fh)["features"]))
            print(f"  {kind:<14} {service:<13} {len(raw[kind][-1][1]):>5}개", file=sys.stderr)
    return raw


# ── 기하 ────────────────────────────────────────────────

def _rings(geom):
    """GeoJSON Polygon/MultiPolygon → 다각형마다 고리(위경도 배열) 목록."""
    if not geom:
        return []
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def _enu(ring, origin):
    a = np.asarray(ring, dtype=float)
    x, y = latlon_to_enu(a[:, 1], a[:, 0], *origin)
    return np.stack([x, y], axis=1)


class Grid:
    def __init__(self, area, dx):
        self.xmin, self.xmax, self.ymin, self.ymax = area
        self.dx = dx
        self.nx = int(round((self.xmax - self.xmin) / dx)) + 1
        self.ny = int(round((self.ymax - self.ymin) / dx)) + 1
        self.xs = self.xmin + np.arange(self.nx) * dx
        self.ys = self.ymin + np.arange(self.ny) * dx

    def fill(self, rings):
        """고리들(같은 다각형의 바깥·구멍)을 홀짝 규칙으로 칠한 칸 마스크."""
        mask = np.zeros((self.ny, self.nx), dtype=bool)
        edges = []
        for r in rings:
            if len(r) >= 3:
                edges.append(np.stack([r[:, 0], r[:, 1], np.roll(r[:, 0], -1), np.roll(r[:, 1], -1)], axis=1))
        if not edges:
            return mask
        e = np.concatenate(edges)
        lo, hi = np.minimum(e[:, 1], e[:, 3]).min(), np.maximum(e[:, 1], e[:, 3]).max()
        for j in np.nonzero((self.ys >= lo) & (self.ys <= hi))[0]:
            y = self.ys[j]
            sel = (e[:, 1] > y) != (e[:, 3] > y)
            if not sel.any():
                continue
            s = e[sel]
            xs = np.sort(s[:, 0] + (y - s[:, 1]) * (s[:, 2] - s[:, 0]) / (s[:, 3] - s[:, 1]))
            for a, b in zip(xs[0::2], xs[1::2]):
                i0 = max(0, int(math.ceil((a - self.xmin) / self.dx)))
                i1 = min(self.nx - 1, int(math.floor((b - self.xmin) / self.dx)))
                if i1 >= i0:
                    mask[j, i0:i1 + 1] = True
        return mask

    def disc(self, x, y, r):
        gx, gy = np.meshgrid(self.xs, self.ys)
        return np.hypot(gx - x, gy - y) <= r


def _clip_rect(poly, area):
    """Sutherland–Hodgman: 다각형을 직사각형 안으로 자른다."""
    xmin, xmax, ymin, ymax = area
    out = [tuple(p) for p in poly]
    for inside, cut in (
        (lambda p: p[0] >= xmin, lambda a, b: (xmin, a[1] + (b[1] - a[1]) * (xmin - a[0]) / (b[0] - a[0]))),
        (lambda p: p[0] <= xmax, lambda a, b: (xmax, a[1] + (b[1] - a[1]) * (xmax - a[0]) / (b[0] - a[0]))),
        (lambda p: p[1] >= ymin, lambda a, b: (a[0] + (b[0] - a[0]) * (ymin - a[1]) / (b[1] - a[1]), ymin)),
        (lambda p: p[1] <= ymax, lambda a, b: (a[0] + (b[0] - a[0]) * (ymax - a[1]) / (b[1] - a[1]), ymax)),
    ):
        src, out = out, []
        for k, cur in enumerate(src):
            prev = src[k - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
        if not out:
            return []
    return out


def _simplify(pts, tol):
    """Douglas–Peucker(닫힌 고리는 첫 점을 고정)."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) < 4:
        return pts
    keep = np.zeros(len(pts), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        p, q = pts[a], pts[b]
        seg = q - p
        n = np.hypot(*seg)
        mid = pts[a + 1:b]
        d = (np.abs(seg[0] * (mid[:, 1] - p[1]) - seg[1] * (mid[:, 0] - p[0])) / n if n > 0
             else np.hypot(mid[:, 0] - p[0], mid[:, 1] - p[1]))
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[a + 1 + k] = True
            stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return pts[keep]


def _components(mask):
    """4-연결 성분 번호(배경 -1)."""
    lab = np.full(mask.shape, -1, dtype=int)
    ny, nx = mask.shape
    n = 0
    for j0, i0 in zip(*np.nonzero(mask)):
        if lab[j0, i0] >= 0:
            continue
        stack = [(j0, i0)]
        lab[j0, i0] = n
        while stack:
            j, i = stack.pop()
            for jj, ii in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
                if 0 <= jj < ny and 0 <= ii < nx and mask[jj, ii] and lab[jj, ii] < 0:
                    lab[jj, ii] = n
                    stack.append((jj, ii))
        n += 1
    return lab, n


def _nearest(src_xy, dst_xy, chunk=512):
    """src 점마다 가장 가까운 dst 점의 거리와 번호."""
    d = np.empty(len(src_xy))
    k = np.empty(len(src_xy), dtype=int)
    for a in range(0, len(src_xy), chunk):
        s = src_xy[a:a + chunk]
        dd = np.hypot(s[:, None, 0] - dst_xy[None, :, 0], s[:, None, 1] - dst_xy[None, :, 1])
        k[a:a + chunk] = dd.argmin(axis=1)
        d[a:a + chunk] = dd[np.arange(len(s)), k[a:a + chunk]]
    return d, k


def _side(x, y):
    """원점에서 본 방향(8방위)."""
    return _DIRS[int(((math.degrees(math.atan2(x, y)) % 360.0) + 22.5) // 45.0) % 8]


def _pack(arr, dtype):
    return base64.b64encode(zlib.compress(np.ascontiguousarray(arr, dtype=dtype).tobytes(), 9)).decode("ascii")


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


# ── 굽기 ────────────────────────────────────────────────

def build(name, raw):
    spec = SPECS[name]
    origin = spec["origin"]
    g = Grid(spec["area"], DX)
    # 축척마다 수심·육지를 칠하고, 항만 축척이 있는 칸은 그 값으로 덮는다
    layers = {}
    for service in ("enc_approach", "enc_harbour"):
        dep = np.full((g.ny, g.nx), np.nan)
        lnd = np.zeros((g.ny, g.nx), dtype=bool)
        polys = []
        for kind in ("depth", "dredged"):
            for svc, feats in raw[kind]:
                if svc == service:
                    for f in feats:
                        d1 = _num(f["properties"].get("DRVAL1"))
                        if d1 is None:
                            continue
                        for poly in _rings(f.get("geometry")):
                            dep[g.fill([_enu(r, origin) for r in poly])] = d1
        for svc, feats in raw["land"]:
            if svc == service:
                for f in feats:
                    for poly in _rings(f.get("geometry")):
                        rings = [_enu(r, origin) for r in poly]
                        m = g.fill(rings)
                        lnd |= m
                        polys.append({"name": f["properties"].get("OBJNAM"), "ring": rings[0], "mask": m})
        layers[service] = (dep, lnd, polys)
    dep_a, land_a, polys_a = layers["enc_approach"]
    dep_h, land_h, polys_h = layers["enc_harbour"]
    cov_h = ~np.isnan(dep_h) | land_h
    depth = np.where(cov_h, dep_h, dep_a)
    land = np.where(cov_h, land_h, land_a)
    # 뷰어에 그릴 육지: 항만 축척 전부 + 항만 축척 밖에 주로 있는 접근 축척
    land_polys = polys_h + [p for p in polys_a if p["mask"].any() and (p["mask"] & cov_h).sum() < 0.5 * p["mask"].sum()]
    depth = np.where(land | np.isnan(depth), -2.0, depth)

    # 점 위험물
    points = []
    for kind in ("rock", "wreck", "obstruction"):
        seen = set()
        for svc, feats in raw[kind]:
            for f in feats:
                geom = f.get("geometry") or {}
                if geom.get("type") != "Point":
                    continue
                lon, lat = geom["coordinates"][:2]
                key = (round(lon, 5), round(lat, 5))
                if key in seen:
                    continue
                seen.add(key)
                p = f["properties"]
                val = _num(p.get("VALSOU"))
                if kind == "wreck" and val is None and str(p.get("CATWRK")) == "1":
                    continue      # 위험하지 않은 침몰선
                if kind == "obstruction" and val is None and str(p.get("CATOBS")) in ("6", "7"):
                    continue      # 어초·해초 구역 같은 넓은 표시
                if val is not None and val >= DRAFT:
                    continue
                x, y = latlon_to_enu(lat, lon, *origin)
                if not (g.xmin <= x <= g.xmax and g.ymin <= y <= g.ymax):
                    continue
                top = 0.0 if val is None else max(val, 0.0)
                depth = np.where(g.disc(x, y, POINT_R), np.minimum(depth, top), depth)
                points.append({"kind": kind, "x": float(x), "y": float(y), "top": top,
                               "name": p.get("OBJNAM") or {"rock": "암초", "wreck": "침몰선", "obstruction": "장애물"}[kind]})

    unsafe = depth < DRAFT
    lab, n = _components(unsafe)

    # 위험물 이름: 육지 → 육지 이름, 점 위험물 하나뿐 → 그 이름, 아니면 이름 붙은 해역
    gx, gy = np.meshgrid(g.xs, g.ys)
    named = []
    for svc, feats in raw["named"]:
        for f in feats:
            nm = f["properties"].get("OBJNAM")
            for poly in _rings(f.get("geometry")):
                if nm:
                    m = g.fill([_enu(r, origin) for r in poly])
                    if m.any():
                        named.append((int(m.sum()), nm, m))
    named.sort(key=lambda t: t[0])           # 작은(구체적인) 해역 먼저
    route_c = np.array([0.0, 0.0])
    hazards = []
    for c in range(n):
        cm = lab == c
        cells = int(cm.sum())
        cx, cy = float(gx[cm].mean()), float(gy[cm].mean())
        is_land = bool((cm & land).any())
        name_ = None
        if is_land:
            best = None
            for lp in land_polys:
                if lp["name"]:
                    ov = int((lp["mask"] & cm).sum())
                    if ov and (best is None or ov > best[0]):
                        best = (ov, lp["name"])
            # 큰 육지 안의 작은 섬 이름이 육지 전체 이름이 되지 않게, 성분의 30% 이상을 덮을 때만 쓴다
            name_ = best[1] if best and best[0] >= 0.3 * cells else f"{_side(cx, cy)} 육지"
            kind = "land"
        else:
            inside = [p for p in points if cm[int(round((p["y"] - g.ymin) / DX)), int(round((p["x"] - g.xmin) / DX))]]
            if inside and cells <= 40:
                name_ = inside[0]["name"]
                kind = "reef" if inside[0]["kind"] == "rock" else inside[0]["kind"]
            else:
                kind = "shoal"
                for _, nm, m in named:
                    if (m & cm).sum() >= 0.3 * cells:
                        name_ = f"{nm} 얕은 곳"
                        break
                name_ = name_ or f"{_side(cx, cy)} 얕은 곳"
        hazards.append({"cells": cells, "kind": kind, "name": name_,
                        "dist": float(np.hypot(gx[cm] - route_c[0], gy[cm] - route_c[1]).min())})
    # 원점에서 가까운 순으로 번호를 매기고, 255개가 넘으면 먼 것을 하나로 묶는다
    order = sorted(range(n), key=lambda c: hazards[c]["dist"])
    remap = np.full(n, 0, dtype=int)
    out_h = []
    for rank, c in enumerate(order):
        if rank < 254:
            remap[c] = rank
            h = hazards[c]
            out_h.append({"id": f"H{rank + 1}", "name": h["name"], "kind": h["kind"]})
        else:
            remap[c] = 254
    if n > 254:
        out_h.append({"id": "H255", "name": "기타 얕은 곳", "kind": "shoal"})

    # 부호 있는 거리와 가장 가까운 위험물 번호
    nb = np.zeros_like(unsafe)
    nb[1:] |= unsafe[1:] != unsafe[:-1]
    nb[:-1] |= unsafe[1:] != unsafe[:-1]
    nb[:, 1:] |= unsafe[:, 1:] != unsafe[:, :-1]
    nb[:, :-1] |= unsafe[:, 1:] != unsafe[:, :-1]
    xy = np.stack([gx.ravel(), gy.ravel()], axis=1)
    u, nbf = unsafe.ravel(), nb.ravel()
    bu = np.nonzero(u & nbf)[0]      # 경계의 위험 칸
    bs = np.nonzero(~u & nbf)[0]     # 경계의 안전 칸
    dist = np.zeros(u.size)
    idx = np.zeros(u.size, dtype=int)
    labf = lab.ravel()
    safe = np.nonzero(~u)[0]
    if bu.size:
        d, k = _nearest(xy[safe], xy[bu])
        dist[safe] = d - DX / 2
        idx[safe] = remap[labf[bu[k]]]
    else:
        dist[safe] = 9999.0
    unsafe_i = np.nonzero(u)[0]
    if bs.size and unsafe_i.size:
        d, _ = _nearest(xy[unsafe_i], xy[bs])
        dist[unsafe_i] = -(d - DX / 2)
    idx[unsafe_i] = remap[labf[unsafe_i]]

    # 뷰어용 도형
    land_out = []
    for k, lp in enumerate(land_polys):
        clipped = _clip_rect(lp["ring"], spec["area"])
        if len(clipped) < 3:
            continue
        simp = _simplify(np.asarray(clipped + [clipped[0]]), SIMPLIFY)[:-1]
        if len(simp) >= 3:
            land_out.append({"id": f"L{k + 1}", "name": lp["name"],     # 이름 없는 육지는 이름표 없이 그린다
                             "polygon": [[round(float(a), 1), round(float(b), 1)] for a, b in simp]})
    reefs, obstacles = [], []
    near_land = land.copy()
    for _ in range(3):                      # 해안에서 약 75 m 안
        grow = near_land.copy()
        grow[1:] |= near_land[:-1]
        grow[:-1] |= near_land[1:]
        grow[:, 1:] |= near_land[:, :-1]
        grow[:, :-1] |= near_land[:, 1:]
        near_land = grow
    marks = []
    for k, p in enumerate(points):
        j, i = int(round((p["y"] - g.ymin) / DX)), int(round((p["x"] - g.xmin) / DX))
        if not near_land[j, i]:
            marks.append((math.hypot(p["x"], p["y"]), k, p))
    for rank, (_, k, p) in enumerate(sorted(marks)[:MAX_MARKS]):
        label = rank < LABELED_MARKS or p["name"] not in ("암초", "침몰선", "장애물")
        if p["kind"] == "wreck":
            obstacles.append({"id": f"W{k + 1}", "type": "wreck", "name": p["name"], "x": round(p["x"], 1),
                              "y": round(p["y"], 1), "r": POINT_R, "hdg": 0.0, "depth": p["top"], "label": label})
        else:
            reefs.append({"id": f"R{k + 1}", "name": p["name"], "x": round(p["x"], 1), "y": round(p["y"], 1),
                          "r": POINT_R, "top": p["top"], "dangerR": POINT_R, "label": label})
    buoys = []
    for kind in ("buoy_lateral", "buoy_isolated", "buoy_special", "buoy_safe"):
        seen = set()
        for svc, feats in raw[kind]:
            for f in feats:
                geom = f.get("geometry") or {}
                if geom.get("type") != "Point":
                    continue
                lon, lat = geom["coordinates"][:2]
                key = (round(lon, 5), round(lat, 5))
                if key in seen:
                    continue
                seen.add(key)
                x, y = latlon_to_enu(lat, lon, *origin)
                if not (g.xmin <= x <= g.xmax and g.ymin <= y <= g.ymax):
                    continue
                p = f["properties"]
                if kind == "buoy_lateral":
                    t = {"1": "port", "2": "starboard"}.get(str(p.get("CATLAM")).split(",")[0], "special")
                else:
                    t = {"buoy_isolated": "isolated", "buoy_special": "special", "buoy_safe": "special"}[kind]
                buoys.append({"id": f"B{len(buoys) + 1}", "type": t, "name": p.get("OBJNAM") or "부표",
                              "x": round(float(x), 1), "y": round(float(y), 1)})

    eg = Grid(spec["area"], EXPORT_DX)
    step = int(round(EXPORT_DX / DX))
    return {
        "schema": SCHEMA,
        "id": name,
        "name": spec["name"],
        "place": spec["place"],
        "source": {
            "title": "NOAA Electronic Navigational Charts (ENC Direct to GIS)",
            "url": BASE,
            "license": "미국 정부 저작물(퍼블릭 도메인)",
            "fetched": time.strftime("%Y-%m-%d"),
            "notForNavigation": True,
            "note": "수심은 수심 구역의 DRVAL1(가장 얕은 값). 조류는 근사값(실측 아님).",
        },
        "origin": {"lat": origin[0], "lon": origin[1]},
        "area": list(spec["area"]),
        "dx": DX, "nx": g.nx, "ny": g.ny,
        "draft": DRAFT,
        "tide": spec["tide"],
        "depth": _pack(np.clip(np.round(depth * 10), -32000, 32000), "<i2"),
        "hazardDist": _pack(np.clip(np.round(dist.reshape(g.ny, g.nx)), -32000, 32000), "<i2"),
        "hazardIndex": _pack(idx.reshape(g.ny, g.nx), "u1"),
        "hazards": out_h,
        "land": land_out,
        "reefs": reefs,
        "obstacles": obstacles,
        "buoys": buoys,
        "export": {"dx": EXPORT_DX, "nx": eg.nx, "ny": eg.ny, "step": step},
    }


def preview(chart, route=None, width=110):
    """수심을 글자로 그려 본다(# 육지, : 흘수보다 얕음, . 0~10 m, 공백 10 m 이상, o 항로)."""
    nx, ny = chart["nx"], chart["ny"]
    d = np.frombuffer(zlib.decompress(base64.b64decode(chart["depth"])), "<i2").reshape(ny, nx) / 10.0
    step = max(1, nx // width)
    xmin, _, ymin, _ = chart["area"]
    lines = []
    for j in range(ny - 1, -1, -2 * step):
        row = ""
        for i in range(0, nx, step):
            v = d[j, i]
            ch = "#" if v < 0 else ":" if v < DRAFT else "." if v < 10 else " "
            if route is not None:
                x, y = xmin + i * DX, ymin + j * DX
                (ax, ay), (bx, by) = route
                t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
                if math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) < DX * step:
                    ch = "o"
            row += ch
        lines.append(row)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="NOAA ENC로 실제 해역 해도 파일을 만든다")
    ap.add_argument("names", nargs="*", help=f"해도 이름: {', '.join(SPECS)}")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="캐시를 무시하고 다시 받는다")
    ap.add_argument("--preview", action="store_true", help="수심을 글자 그림으로 보여 준다")
    a = ap.parse_args(argv)
    names = list(SPECS) if a.all else a.names
    bad = [n for n in names if n not in SPECS]
    if bad or not names:
        ap.error(f"해도 이름을 하나 이상 주세요({', '.join(SPECS)}) 또는 --all" if not bad else f"모르는 해도: {', '.join(bad)}")
    os.makedirs(OUT_DIR, exist_ok=True)
    for name in names:
        print(f"{name}: ENC 받기", file=sys.stderr)
        raw = fetch(name, a.refresh)
        chart = build(name, raw)
        path = os.path.join(OUT_DIR, f"{name}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(chart, fh, ensure_ascii=False, separators=(",", ":"))
        print(f"{name}: 격자 {chart['nx']}×{chart['ny']}, 위험물 {len(chart['hazards'])}개, 육지 {len(chart['land'])}개, "
              f"암초 {len(chart['reefs'])}개, 침몰선 {len(chart['obstacles'])}개, 부표 {len(chart['buoys'])}개 → {path} "
              f"({os.path.getsize(path) / 1024:.0f} KB)", file=sys.stderr)
        if a.preview:
            print(preview(chart))
    return 0


if __name__ == "__main__":
    sys.exit(main())
