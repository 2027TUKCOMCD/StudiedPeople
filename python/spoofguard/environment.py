"""해도 환경: 육지, 수심, 암초, 장애물, 부표, 조류장, 바람.

해도는 두 종류다. 좌표는 모두 ENU(x = 동, y = 북, m).
- 가상 해도("가상 항만 접근 수로", 이 모듈의 상수·함수): 기본 시나리오가 쓴다. 자선 항로는 (0, -1800) → (0, 2600)이고,
  타선 항적과 겹치지 않게 지형을 놓았다. 수심·위험물 거리를 기하 도형에서 계산한다.
- 실제 해도(charts/<이름>.json, RasterChart): NOAA ENC로 만든 격자(tools/enc_chart.py). 시나리오의 "chart"로 고른다.
get_chart(이름)이 둘 중 하나를 돌려주고, 시뮬레이터는 hazard_lookup·depth_lookup·current_lookup·export만 부른다.
numpy와 표준 라이브러리만 쓴다(브라우저 Pyodide에서도 돈다).
"""
from __future__ import annotations

import base64
import json
import math
import os
import zlib

import numpy as np

NAME = "가상 항만 접근 수로"
AREA = (-2400.0, 2400.0, -2600.0, 3200.0)   # xmin, xmax, ymin, ymax (m)
EXPORT_DX = 50.0                            # 내보내는 수심 격자 간격(m)
CURRENT_DX = 300.0                          # 내보내는 조류 화살표 격자 간격(m)
DRAFT = 3.0                                 # 자선 흘수(m). 수심이 이보다 얕으면 좌초
MAX_DEPTH = 26.0
SHORE_SLOPE = 0.018                         # 해안에서 1 m 멀어질 때 깊어지는 정도(m/m)

# 바람(시연용 고정 프로필): 서북서에서 부는 9 m/s. 방향은 기상 관례대로 "불어오는 쪽"
WIND = {"speed": 9.0, "from": 300.0, "gust": 1.5}
TIDE = {"speed": 0.35, "to": 10.0, "width": 1100.0}                 # 수로 가운데 창조류(북북동으로)
EDDY = {"x": -1150.0, "y": 1950.0, "radius": 450.0, "speed": 0.25}  # 곶 뒤 반시계 소용돌이


def _circle(cx, cy, r, n=28):
    a = np.linspace(0.0, 2.0 * math.pi, n, endpoint=False)
    return [(round(cx + r * math.sin(t), 1), round(cy + r * math.cos(t), 1)) for t in a]


LAND = [
    {"id": "L1", "name": "서쪽 해안", "polygon": [
        (-2400, -2600), (-2050, -2600), (-2000, -1800), (-2120, -900), (-2100, 0), (-2000, 600),
        (-1600, 900), (-1150, 1050), (-900, 1250), (-950, 1500), (-1300, 1700), (-1800, 1850),
        (-2000, 2300), (-2050, 3200), (-2400, 3200)]},
    {"id": "L2", "name": "동쪽 섬", "polygon": _circle(1500.0, 1900.0, 250.0)},
]

# 암초: 꼭대기 수심 top(m), 반지름 r 안은 꼭대기 수심, 바깥 3r까지 주변 수심으로 이어진다.
REEFS = [
    {"id": "R1", "name": "동쪽 암초", "x": 330.0, "y": 1250.0, "r": 70.0, "top": 1.2},
    {"id": "R2", "name": "서쪽 여", "x": -650.0, "y": 2350.0, "r": 90.0, "top": 1.5},
    {"id": "R3", "name": "곶 끝 바위", "x": -820.0, "y": 1250.0, "r": 45.0, "top": 0.5},
]

# 장애물: 침몰선(그 위 수심 depth), 양식장(부이·그물이 있는 구역, 들어가면 걸린다)
OBSTACLES = [
    {"id": "W1", "type": "wreck", "name": "침몰선", "x": -600.0, "y": -1250.0, "r": 30.0, "hdg": 35.0, "depth": 2.5},
    {"id": "F1", "type": "farm", "name": "양식장", "polygon": [(700, -1700), (1050, -1700), (1050, -1400), (700, -1400)]},
]

# 부표(IALA B 지역, 한국): 항로 들어가는 방향(북쪽)으로 볼 때 좌현표지는 녹색, 우현표지는 적색
BUOYS = (
    [{"id": f"G{k + 1}", "type": "port", "name": f"좌현표지 {k + 1}", "x": -450.0, "y": y}
     for k, y in enumerate((-1500.0, -300.0, 900.0, 2100.0))]
    + [{"id": f"S{k + 1}", "type": "starboard", "name": f"우현표지 {k + 1}", "x": 450.0, "y": y}
       for k, y in enumerate((-1500.0, -300.0, 900.0, 2100.0))]
    + [{"id": "I1", "type": "isolated", "name": "고립장해표지(동쪽 암초)", "x": 330.0, "y": 1250.0},
       {"id": "I2", "type": "isolated", "name": "고립장해표지(서쪽 여)", "x": -650.0, "y": 2350.0},
       {"id": "I3", "type": "isolated", "name": "고립장해표지(곶 끝)", "x": -820.0, "y": 1250.0},
       {"id": "E1", "type": "cardinal_e", "name": "동방위표지(침몰선)", "x": -520.0, "y": -1250.0},
       {"id": "Y1", "type": "special", "name": "특수표지(양식장)", "x": 700.0, "y": -1400.0},
       {"id": "Y2", "type": "special", "name": "특수표지(양식장)", "x": 1050.0, "y": -1700.0}]
)


# ── 기하 ────────────────────────────────────────────────

def _polys():
    return [np.asarray(p["polygon"], dtype=float) for p in LAND]


_LAND_POLYS = _polys()
_FARM = np.asarray(OBSTACLES[1]["polygon"], dtype=float)


def _poly_signed_dist(px, py, poly):
    """다각형까지의 거리(바깥 +, 안 -). px, py는 같은 모양의 배열."""
    x0, y0 = poly[:, 0], poly[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    shape = px.shape
    qx, qy = px.reshape(-1, 1), py.reshape(-1, 1)
    ex, ey = x1 - x0, y1 - y0
    t = np.clip(((qx - x0) * ex + (qy - y0) * ey) / (ex * ex + ey * ey), 0.0, 1.0)
    d = np.hypot(qx - (x0 + t * ex), qy - (y0 + t * ey)).min(axis=1)
    # 홀짝 규칙으로 안쪽 판정
    crosses = ((y0 > qy) != (y1 > qy)) & (qx < (x1 - x0) * (qy - y0) / np.where(y1 == y0, 1e-12, y1 - y0) + x0)
    inside = (crosses.sum(axis=1) % 2) == 1
    return np.where(inside, -d, d).reshape(shape)


def land_distance(x, y):
    """가장 가까운 육지까지의 거리(바다 +, 육지 안 -)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    return np.minimum.reduce([_poly_signed_dist(x, y, p) for p in _LAND_POLYS])


def _reef_danger_radius(reef, base=MAX_DEPTH):
    """암초 둘레에서 수심이 흘수보다 얕은 반지름(대략)."""
    if reef["top"] >= DRAFT:
        return 0.0
    frac = (DRAFT - reef["top"]) / max(base - reef["top"], 1e-6)
    return reef["r"] + 2.0 * reef["r"] * _blend_inverse(frac)


def _blend_inverse(frac):
    # 수심 = top + (base - top) * s, s = smoothstep(u). s = frac일 때의 u를 이분법으로 찾는다.
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2.0
        s = mid * mid * (3.0 - 2.0 * mid)
        lo, hi = (mid, hi) if s < frac else (lo, mid)
    return (lo + hi) / 2.0


def depth(x, y):
    """해도 수심(m). 육지는 음수(높이)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    dl = land_distance(x, y)
    d = np.where(dl > 0, np.minimum(MAX_DEPTH, 1.5 + SHORE_SLOPE * dl), -np.minimum(40.0, 0.06 * -dl))
    # 동쪽 뱅크: x 1300 m 너머로 갈수록 얕아진다(최대 8 m)
    d = np.where(dl > 0, d - 8.0 / (1.0 + np.exp(-(x - 1300.0) / 250.0)), d)
    for rf in REEFS:
        u = np.clip((np.hypot(x - rf["x"], y - rf["y"]) - rf["r"]) / (2.0 * rf["r"]), 0.0, 1.0)
        s = u * u * (3.0 - 2.0 * u)
        d = np.where(dl > 0, np.minimum(d, rf["top"] + (d - rf["top"]) * s), d)
    w = OBSTACLES[0]
    d = np.where(np.hypot(x - w["x"], y - w["y"]) <= w["r"], np.minimum(d, w["depth"]), d)
    return d


# 위험물: 육지(해안 얕은 띠 포함), 암초(흘수보다 얕은 곳), 침몰선, 양식장
HAZARDS = ([{"id": p["id"], "name": p["name"], "kind": "land"} for p in LAND]
           + [{"id": r["id"], "name": r["name"], "kind": "reef"} for r in REEFS]
           + [{"id": o["id"], "name": o["name"], "kind": o["type"]} for o in OBSTACLES])
_SHORE_BAND = (DRAFT - 1.5) / SHORE_SLOPE            # 해안에서 수심이 흘수가 되는 거리
_REEF_R = np.array([_reef_danger_radius(r) for r in REEFS])


def hazard_distance(x, y):
    """가장 가까운 위험물까지의 거리(m, 안이면 음수)와 그 위험물 번호(HAZARDS의 인덱스)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ds = [_poly_signed_dist(x, y, p) - _SHORE_BAND for p in _LAND_POLYS]
    ds += [np.hypot(x - r["x"], y - r["y"]) - _REEF_R[k] for k, r in enumerate(REEFS)]
    w = OBSTACLES[0]
    ds.append(np.hypot(x - w["x"], y - w["y"]) - w["r"])
    ds.append(_poly_signed_dist(x, y, _FARM))
    stack = np.stack(ds)
    k = stack.argmin(axis=0)
    return np.take_along_axis(stack, k[None], axis=0)[0], k


def grounded(x, y):
    """좌초·걸림 여부와 위험물 번호."""
    dist, k = hazard_distance(x, y)
    hit = (depth(x, y) < DRAFT) | (dist < 0)
    return hit, k


# ── 빠른 조회(격자 + 쌍선형 보간) ─────────────────────────
# 시뮬레이션은 실행 수천 개 × 스텝마다 위험물 거리·조류를 묻는다. 처음 한 번 격자로 계산해 두고 보간한다.

RASTER_DX = 20.0
_RASTER = {}


def _raster():
    if not _RASTER:
        xmin, xmax, ymin, ymax = AREA
        nx, ny = int(round((xmax - xmin) / RASTER_DX)) + 1, int(round((ymax - ymin) / RASTER_DX)) + 1
        gx, gy = np.meshgrid(xmin + np.arange(nx) * RASTER_DX, ymin + np.arange(ny) * RASTER_DX)
        dist, kind = hazard_distance(gx, gy)
        _RASTER.update(nx=nx, ny=ny, dist=dist, kind=kind, depth=depth(gx, gy), cur=current_field(gx, gy, 1.0))
    return _RASTER


def _bilinear(grid, x, y):
    r = _raster()
    xmin, _, ymin, _ = AREA
    fx = np.clip((np.asarray(x, dtype=float) - xmin) / RASTER_DX, 0.0, r["nx"] - 1.000001)
    fy = np.clip((np.asarray(y, dtype=float) - ymin) / RASTER_DX, 0.0, r["ny"] - 1.000001)
    i, j = fx.astype(int), fy.astype(int)
    ax, ay = fx - i, fy - j
    if grid.ndim == 3:
        ax, ay = ax[..., None], ay[..., None]
    return ((grid[j, i] * (1 - ax) + grid[j, i + 1] * ax) * (1 - ay)
            + (grid[j + 1, i] * (1 - ax) + grid[j + 1, i + 1] * ax) * ay)


def hazard_lookup(x, y):
    """hazard_distance의 빠른 판(격자 보간). 거리(m)와 가장 가까운 위험물 번호."""
    r = _raster()
    xmin, _, ymin, _ = AREA
    i = np.clip(np.rint((np.asarray(x, dtype=float) - xmin) / RASTER_DX).astype(int), 0, r["nx"] - 1)
    j = np.clip(np.rint((np.asarray(y, dtype=float) - ymin) / RASTER_DX).astype(int), 0, r["ny"] - 1)
    return _bilinear(r["dist"], x, y), r["kind"][j, i]


def depth_lookup(x, y):
    return _bilinear(_raster()["depth"], x, y)


def current_lookup(x, y, scale=1.0):
    return _bilinear(_raster()["cur"], x, y) * np.asarray(scale, dtype=float)[..., None]


# ── 조류와 바람 ──────────────────────────────────────────

def current_field(x, y, scale=1.0):
    """조류장(m/s, (…, 2)): 수로 가운데의 창조류 + 곶 뒤 소용돌이. 해안 가까이에서는 약해진다."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    scale = np.asarray(scale, dtype=float)
    shore = np.clip(land_distance(x, y) / 400.0, 0.0, 1.0)
    mag = TIDE["speed"] * np.exp(-(x / TIDE["width"]) ** 2) * shore
    a = math.radians(TIDE["to"])
    vx, vy = mag * math.sin(a), mag * math.cos(a)
    dx, dy = x - EDDY["x"], y - EDDY["y"]
    rho = np.hypot(dx, dy) / EDDY["radius"]
    sw = EDDY["speed"] * rho * np.exp(1.0 - rho) * shore
    nrm = np.maximum(np.hypot(dx, dy), 1e-9)
    vx = vx - sw * dy / nrm          # 반시계 회전의 접선 방향
    vy = vy + sw * dx / nrm
    return np.stack([vx, vy], axis=-1) * scale[..., None]


def wind_noise(seeds, n_steps, dt, mean_speed, mean_from, gust, rngs):
    """바람 속도 벡터(불어 가는 쪽, m/s), 모양 [시드, 스텝, 2]. 세기와 방향에 느린 돌풍(OU)을 얹는다."""
    s, n = len(seeds), n_steps + 1
    mean_speed = np.broadcast_to(np.asarray(mean_speed, dtype=float), (s,))
    mean_from = np.broadcast_to(np.asarray(mean_from, dtype=float), (s,))
    g = np.stack([rng.standard_normal((n, 2)) for rng in rngs])
    out = np.empty((s, n, 2))
    ds, da = np.zeros(s), np.zeros(s)
    for i in range(n):
        ds = ds - ds / 20.0 * dt + gust * math.sqrt(2.0 * dt / 20.0) * g[:, i, 0]
        da = da - da / 60.0 * dt + 8.0 * math.sqrt(2.0 * dt / 60.0) * g[:, i, 1]
        spd = np.maximum(0.0, mean_speed + ds)
        to = np.radians(mean_from + da + 180.0)
        out[:, i, 0], out[:, i, 1] = spd * np.sin(to), spd * np.cos(to)
    return out


# ── 내보내기(뷰어용) ─────────────────────────────────────

def export(wind=None, field_scale=1.0):
    """meta.environment: 해도 도형, 수심 격자, 조류 화살표 격자, 바람."""
    xmin, xmax, ymin, ymax = AREA
    nx, ny = int(round((xmax - xmin) / EXPORT_DX)) + 1, int(round((ymax - ymin) / EXPORT_DX)) + 1
    gx, gy = np.meshgrid(xmin + np.arange(nx) * EXPORT_DX, ymin + np.arange(ny) * EXPORT_DX)
    dep = depth(gx, gy)
    cx = xmin + CURRENT_DX / 2 + np.arange(int((xmax - xmin) // CURRENT_DX)) * CURRENT_DX
    cy = ymin + CURRENT_DX / 2 + np.arange(int((ymax - ymin) // CURRENT_DX)) * CURRENT_DX
    mx, my = np.meshgrid(cx, cy)
    cur = current_field(mx, my, field_scale)
    water = land_distance(mx, my) > 0
    r1 = lambda v: round(float(v), 1)
    return {
        "name": NAME,
        "draft": DRAFT,
        "area": list(AREA),
        "land": [{"id": p["id"], "name": p["name"], "polygon": [[r1(a), r1(b)] for a, b in p["polygon"]]} for p in LAND],
        "reefs": [dict(r, dangerR=r1(_REEF_R[k])) for k, r in enumerate(REEFS)],
        "obstacles": [dict(o, polygon=[[r1(a), r1(b)] for a, b in o["polygon"]]) if "polygon" in o else dict(o)
                      for o in OBSTACLES],
        "buoys": [dict(b) for b in BUOYS],
        "hazards": HAZARDS,
        "depthGrid": {"x0": xmin, "y0": ymin, "dx": EXPORT_DX, "nx": nx, "ny": ny,
                      "values": [r1(v) for v in dep.ravel()]},
        "currentGrid": [{"x": r1(a), "y": r1(b), "u": round(float(u), 3), "v": round(float(v), 3)}
                        for a, b, (u, v), w in zip(mx.ravel(), my.ravel(), cur.reshape(-1, 2), water.ravel()) if w],
        "wind": wind or {"speed": WIND["speed"], "from": WIND["from"], "gust": WIND["gust"]},
    }


# ── 해도 고르기 ──────────────────────────────────────────

CHART_DIR = os.path.join(os.path.dirname(__file__), "charts")


class VirtualChart:
    """이 모듈의 가상 해도를 실제 해도와 같은 창구로 내놓는다."""

    id = "virtual"
    name = NAME
    area = AREA
    draft = DRAFT
    hazards = HAZARDS
    origin = None

    def hazard_lookup(self, x, y):
        return hazard_lookup(x, y)

    def depth_lookup(self, x, y):
        return depth_lookup(x, y)

    def current_lookup(self, x, y, scale=1.0):
        return current_lookup(x, y, scale)

    def export(self, wind=None, field_scale=1.0):
        return export(wind, field_scale)


def _unpack(text, dtype, shape):
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype=dtype).reshape(shape)


class RasterChart:
    """실제 해도(격자). 수심·위험물 거리·위험물 번호는 tools/enc_chart.py가 미리 구워 둔다.

    조류는 실측이 아니라 근사다: 해도의 tide 방향으로, 수심 2 m에서 0, 10 m 이상에서 tide.speed가 되게 키운다.
    """

    def __init__(self, data):
        self.data = data
        self.id, self.name = data["id"], data["name"]
        self.area = tuple(data["area"])
        self.dx = float(data["dx"])
        self.nx, self.ny = int(data["nx"]), int(data["ny"])
        self.draft = float(data["draft"])
        self.hazards = data["hazards"]
        self.origin = data["origin"]
        shape = (self.ny, self.nx)
        self.depth = _unpack(data["depth"], "<i2", shape).astype(float) / 10.0
        self.dist = _unpack(data["hazardDist"], "<i2", shape).astype(float)
        self.kind = _unpack(data["hazardIndex"], "u1", shape).astype(int)
        tide = data.get("tide") or {"to": 0.0, "speed": 0.0}
        a = math.radians(tide["to"])
        mag = tide["speed"] * np.clip((self.depth - 2.0) / 8.0, 0.0, 1.0)
        self.cur = np.stack([mag * math.sin(a), mag * math.cos(a)], axis=-1)

    def _frac(self, x, y):
        xmin, _, ymin, _ = self.area
        fx = np.clip((np.asarray(x, dtype=float) - xmin) / self.dx, 0.0, self.nx - 1.000001)
        fy = np.clip((np.asarray(y, dtype=float) - ymin) / self.dx, 0.0, self.ny - 1.000001)
        return fx, fy

    def _bilinear(self, grid, x, y):
        fx, fy = self._frac(x, y)
        i, j = fx.astype(int), fy.astype(int)
        ax, ay = fx - i, fy - j
        if grid.ndim == 3:
            ax, ay = ax[..., None], ay[..., None]
        return ((grid[j, i] * (1 - ax) + grid[j, i + 1] * ax) * (1 - ay)
                + (grid[j + 1, i] * (1 - ax) + grid[j + 1, i + 1] * ax) * ay)

    def hazard_lookup(self, x, y):
        fx, fy = self._frac(x, y)
        return self._bilinear(self.dist, x, y), self.kind[np.rint(fy).astype(int), np.rint(fx).astype(int)]

    def depth_lookup(self, x, y):
        return self._bilinear(self.depth, x, y)

    def current_lookup(self, x, y, scale=1.0):
        return self._bilinear(self.cur, x, y) * np.asarray(scale, dtype=float)[..., None]

    def export(self, wind=None, field_scale=1.0):
        d = self.data
        xmin, xmax, ymin, ymax = self.area
        step = int(d["export"]["step"])
        dep = self.depth[::step, ::step]
        cstep = max(1, int(round(CURRENT_DX / self.dx)))
        cj, ci = np.meshgrid(np.arange(cstep // 2, self.ny, cstep), np.arange(cstep // 2, self.nx, cstep), indexing="ij")
        cur = self.cur[cj, ci] * float(field_scale)
        water = self.depth[cj, ci] > 0
        r1 = lambda v: round(float(v), 1)
        return {
            "name": self.name,
            "place": d.get("place"),
            "source": d.get("source"),
            "origin": self.origin,
            "draft": self.draft,
            "area": list(self.area),
            "land": d["land"],
            "reefs": d["reefs"],
            "obstacles": d["obstacles"],
            "buoys": d["buoys"],
            "hazards": self.hazards,
            "depthGrid": {"x0": xmin, "y0": ymin, "dx": self.dx * step, "nx": dep.shape[1], "ny": dep.shape[0],
                          "values": [r1(v) for v in dep.ravel()]},
            "currentGrid": [{"x": r1(xmin + i * self.dx), "y": r1(ymin + j * self.dx), "u": round(float(u), 3),
                             "v": round(float(v), 3)}
                            for j, i, (u, v), w in zip(cj.ravel(), ci.ravel(), cur.reshape(-1, 2), water.ravel()) if w],
            "wind": wind or {"speed": WIND["speed"], "from": WIND["from"], "gust": WIND["gust"]},
        }


VIRTUAL = VirtualChart()
_CHARTS = {}


def get_chart(name=None):
    """해도 이름 → 해도. None이나 "virtual"이면 가상 해도."""
    if name in (None, "virtual"):
        return VIRTUAL
    if name not in _CHARTS:
        path = os.path.join(CHART_DIR, f"{name}.json")
        try:
            with open(path, encoding="utf-8") as fh:
                _CHARTS[name] = RasterChart(json.load(fh))
        except OSError as err:
            raise ValueError(f"해도 '{name}'이(가) 없습니다({path}). tools/enc_chart.py로 만드세요") from err
    return _CHARTS[name]
