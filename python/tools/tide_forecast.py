#!/usr/bin/env python3
"""조류 예보 모형의 표층 유속을 추측 항법에 더하면 탐지 한계가 얼마나 내려가는지 잰다 (docs/real-data.md §23).

  python -I tools/tide_forecast.py plan  -o ../results/ofs-sscofs      # 받을 파일과 크기만 센다(격자는 받는다)
  python -I tools/tide_forecast.py fetch -o ../results/ofs-sscofs      # 항적 둘레의 표층 유속을 받는다
  python -I tools/tide_forecast.py run --ofs ../results/ofs-sscofs -o ../results/tide-forecast

자료: NOAA NOS의 Salish Sea and Columbia River 운영 예보 시스템(SSCOFS, FVCOM)이 NCEI THREDDS에 둔 시간별
분석장(nowcast, fields.n001~n006)이다. 항적의 30 s마다의 위치에서 가장 가까운 요소 여섯 개의 표층(시그마 첫 층)
유속 u(동쪽), v(북쪽)만 OPeNDAP으로 받는다. 받은 응답은 그대로 `raw/`에 두고 다시 받지 않는다.

실험: 같은 창을 세 가지 추측 항법으로 만든다.
  water     원고의 방식(대수 속력과 자이로, real-data.md §8)
  forecast  water의 속도에 모형의 표층 유속을 더한다
  fitted    모형 유속에 지난 6시간의 곧은 블록으로 맞춘 복소 배율을 곱해 더한다(크기와 방향을 그 배의 기록에 맞춘다)
모형 자료가 없는 창은 셋 다에서 뺀다. 탐지기와 위조 계획, 오경보율을 맞추는 방법은 roc_curves.py와 같다.

분석장은 그 시각까지의 관측으로 돌린 값이라 예보보다 실제에 가깝다. 배가 미리 받을 수 있는 것은 예보이므로,
이 실험은 예보로 얻을 수 있는 이득의 위쪽 한계에 가깝다.
"""
import argparse
import csv
import datetime
import hashlib
import json
import math
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from spoofguard import numfmt  # noqa: E402

import frame_split as fs  # noqa: E402
import ground_speed as gs  # noqa: E402
import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import roc_curves as rc  # noqa: E402

SCHEMA = "spoofguard.tide-forecast/1"
BASE = "https://www.ncei.noaa.gov/thredds/dodsC/model-SSCOFS-files"
AGENT = "research-client"
VOYAGES = ("0302616", "0311830", "0312104", "0318487")      # SSCOFS 영역을 지난 항해
EPOCH0 = datetime.datetime(2018, 1, 1, tzinfo=datetime.timezone.utc).timestamp()   # 모형 time의 기준
NELE = 433410
SAMPLE = 30                    # s, 항적에서 모형 유속을 읽는 간격
NEAR = 6                       # 점마다 받는 요소 수
USE = 3                        # 보간에 쓰는 요소 수
MAX_DIST = 3000.0              # m, 가장 가까운 요소가 이보다 멀면 모형 자료가 없는 곳으로 본다
CELL = 2000.0                  # m, 이웃 찾기에 쓰는 칸의 크기
GAP = 6000                     # 요소 번호가 이만큼보다 가까운 구간은 한 요청으로 합친다
PAUSE = 0.25                   # s, 요청 사이에 쉬는 시간
RATES = gs.RATES
VARIANTS = ("water", "forecast", "fitted")
VLAB = {"water": "대수 속도(지금 방식)", "forecast": "모형 유속을 더함", "fitted": "모형 유속에 지난 6시간 배율을 곱해 더함"}
DETS = gs.DETS
TARGETS = (0.01, 0.05)
MAIN = 0.05
LENGTH, STRIDE = 540, 270
BLOCK = 60
HOURS = 6.0
B = 1000
SEED = rs.SEED
GROUPS = ("all", "channel", "open", "harbor", "straight", "manoeuvre")
GLAB = {"all": "모형이 덮는 창 전체", "straight": "직선 창", "manoeuvre": "변침이나 변속이 있는 창"}
UTC = datetime.timezone.utc


# --- 모형 파일 ---------------------------------------------------------------------------------------------------

def file_for(hour_epoch):
    """정시(UTC, epoch 초)의 분석장이 든 파일. 주기는 03, 09, 15, 21시이고 nNNN은 주기 6시간 전부터의 시간이다.

    주기 시각의 값은 그 주기의 n006으로 읽는다(다음 주기의 n000과 같은 시각이다).
    """
    d = datetime.datetime.fromtimestamp(hour_epoch, UTC)
    cyc = next(c for c in (3, 9, 15, 21, 27) if c >= d.hour)
    day = d.date() + datetime.timedelta(days=1 if cyc == 27 else 0)
    return f"{day:%Y}/{day:%m}/sscofs.t{cyc % 24:02d}z.{day:%Y%m%d}.fields.n{d.hour - cyc + 6:03d}.nc"


def parse_dods(blob):
    """OPeNDAP의 이진 응답(.dods) → {이름: 1차원 배열}. Float32, Float64, Int32 배열만 읽는다.

    응답은 변수 선언(글), "Data:" 줄, 그리고 변수마다 개수 둘(4바이트 정수 둘)과 큰 끝 값들이다.
    """
    head, sep, body = blob.partition(b"\nData:\n")
    if not sep:
        raise ValueError("Data: 줄이 없습니다: " + blob[:120].decode("utf-8", "replace"))
    out, pos = {}, 0
    for typ, name, dims in re.findall(rb"(Float32|Float64|Int32)\s+(\w+)((?:\[[^\]]*\])+);", head):
        count = int(np.prod([int(x) for x in re.findall(rb"=\s*(\d+)\]", dims)]))
        n1, n2 = struct.unpack(">II", body[pos:pos + 8])
        if n1 != count or n2 != count:
            raise ValueError(f"{name.decode()}: 선언은 {count}개인데 응답은 {n1}, {n2}개입니다")
        dt = np.dtype({b"Float32": ">f4", b"Float64": ">f8", b"Int32": ">i4"}[typ])
        pos += 8
        out[name.decode()] = np.frombuffer(body, dtype=dt, count=count, offset=pos).astype(dt.newbyteorder("="))
        pos += count * dt.itemsize
    if pos != len(body):
        raise ValueError(f"응답에 읽지 않은 {len(body) - pos}바이트가 남았습니다")
    return out


def http_get(url, tries=4, timeout=120):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code in (400, 404):
                break
            time.sleep(2.0 * (k + 1))
    raise RuntimeError(f"{url}: {last}")


# --- 격자와 이웃 -------------------------------------------------------------------------------------------------

class Grid:
    """요소 중심의 위치와 이웃 찾기. 평면 좌표는 격자 가운데를 원점으로 한 동, 북(m)이다."""

    def __init__(self, lonc, latc):
        self.lon = np.where(lonc > 180.0, lonc - 360.0, lonc).astype(float)
        self.lat = np.asarray(latc, dtype=float)
        self.lat0 = float(self.lat.mean())
        self.lon0 = float(self.lon.mean())
        self.x, self.y = self.plane(self.lat, self.lon)
        self.cx = np.floor(self.x / CELL).astype(np.int64)
        self.cy = np.floor(self.y / CELL).astype(np.int64)
        self.ox, self.oy = int(self.cx.min()), int(self.cy.min())
        self.nx = int(self.cx.max()) - self.ox + 1
        key = (self.cy - self.oy) * self.nx + (self.cx - self.ox)
        self.order = np.argsort(key, kind="stable")
        self.key = key[self.order]

    def plane(self, lat, lon):
        k = 111194.9
        return (np.asarray(lon, dtype=float) - self.lon0) * k * math.cos(math.radians(self.lat0)), (np.asarray(lat, dtype=float) - self.lat0) * k

    def nearest(self, lat, lon, k=NEAR, reach=3):
        """점마다 가장 가까운 요소 k개의 번호와 거리(m). 둘레 (2 reach + 1)² 칸에서 찾는다. 모자라면 -1과 inf다."""
        px, py = self.plane(lat, lon)
        idx = np.full((px.size, k), -1, dtype=np.int64)
        dist = np.full((px.size, k), np.inf)
        off = np.arange(-reach, reach + 1)
        for i in range(px.size):
            if not (np.isfinite(px[i]) and np.isfinite(py[i])):
                continue
            ix, iy = int(math.floor(px[i] / CELL)) - self.ox, int(math.floor(py[i] / CELL)) - self.oy
            xs = ix + off
            xs = xs[(xs >= 0) & (xs < self.nx)]
            ys = iy + off
            ys = ys[ys >= 0]
            if xs.size == 0 or ys.size == 0:
                continue
            keys = (ys[:, None] * self.nx + xs[None, :]).ravel()
            lo, hi = np.searchsorted(self.key, keys, side="left"), np.searchsorted(self.key, keys, side="right")
            cand = np.concatenate([self.order[a:b] for a, b in zip(lo, hi)]) if np.any(hi > lo) else np.zeros(0, dtype=np.int64)
            if cand.size == 0:
                continue
            d = np.hypot(self.x[cand] - px[i], self.y[cand] - py[i])
            take = np.argsort(d, kind="stable")[:k]
            idx[i, :take.size], dist[i, :take.size] = cand[take], d[take]
        return idx, dist


def ranges_of(elements, gap=GAP):
    """요소 번호들을 이어진 구간 [(a, b), ...]로 묶는다(b 포함). 구간 사이가 gap보다 가까우면 합친다."""
    e = np.unique(np.asarray(elements, dtype=np.int64))
    if e.size == 0:
        return []
    cut = np.flatnonzero(np.diff(e) > gap)
    starts = np.concatenate([[0], cut + 1])
    ends = np.concatenate([cut, [e.size - 1]])
    return [(int(e[a]), int(e[b])) for a, b in zip(starts, ends)]


# --- 항적 --------------------------------------------------------------------------------------------------------

def track_epoch(path):
    """track.csv의 열과, t = 0에 맞는 UTC epoch(초)."""
    track = dict(rv.load_track(path))
    with open(path, newline="", encoding="utf-8") as f:
        first = next(csv.DictReader(f))
    start = datetime.datetime.strptime(first["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()
    track["epoch"] = start - float(first["t"]) + track["t"]
    return track


def sample_points(track, step=SAMPLE):
    """모형 유속을 읽는 점: step s마다의 초 번호(위치가 있는 초만)."""
    i = np.arange(0, track["t"].size, step)
    return i[np.isfinite(track["lat"][i]) & np.isfinite(track["lon"][i])]


def plan_voyage(track, grid):
    """항해 하나에서 받아야 하는 것: {정시 epoch: 요소 번호 배열}. 점마다 앞뒤 정시의 파일에 그 점의 이웃이 든다."""
    i = sample_points(track)
    idx, dist = grid.nearest(track["lat"][i], track["lon"][i])
    inside = dist[:, 0] <= MAX_DIST
    need = {}
    h0 = np.floor(track["epoch"][i] / 3600.0) * 3600.0
    for hour in np.unique(h0[inside]):
        for h in (hour, hour + 3600.0):
            m = inside & (h0 == hour)
            e = idx[m].ravel()
            need.setdefault(float(h), []).append(e[e >= 0])
    return {h: np.unique(np.concatenate(v)) for h, v in need.items()}, int(inside.sum()), int(i.size)


def load_grid(out, fetch=True):
    """격자(요소 중심의 경도와 위도). 없으면 받는다(약 3.5 MB)."""
    path = os.path.join(out, "raw", "grid.dods")
    if not os.path.exists(path):
        if not fetch:
            raise SystemExit(f"{path}가 없습니다. 먼저 fetch를 돌리세요")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        blob = http_get(f"{BASE}/2025/03/sscofs.t09z.20250302.fields.n003.nc.dods?lonc,latc")
        with open(path, "wb") as f:
            f.write(blob)
    with open(path, "rb") as f:
        d = parse_dods(f.read())
    if d["lonc"].size != NELE or d["latc"].size != NELE:
        raise SystemExit("격자의 요소 수가 다릅니다")
    return Grid(d["lonc"], d["latc"])


def fetch(data_root, out, voyages=VOYAGES, dry=False):
    """항적 둘레의 표층 유속을 받는다. 반환: 색인(파일, 구간, 바이트)."""
    grid = load_grid(out)
    need = {}
    cover = {}
    for voyage in voyages:
        track = track_epoch(os.path.join(data_root, f"ncei-{voyage}", "track.csv"))
        plan, inside, total = plan_voyage(track, grid)
        cover[voyage] = {"points": total, "inside": inside, "hours": len(plan)}
        for h, e in plan.items():
            need.setdefault(h, []).append(e)
        print(f"{voyage}: 점 {total}개 가운데 모형 영역 안 {inside}개, 정시 {len(plan)}개", file=sys.stderr, flush=True)
    index = {"schema": SCHEMA, "base": BASE, "coverage": cover, "files": []}
    total_bytes = requests = 0
    for h in sorted(need):
        elems = np.unique(np.concatenate(need[h]))
        name = file_for(h)
        entry = {"hour": h, "utc": datetime.datetime.fromtimestamp(h, UTC).strftime("%Y-%m-%dT%H:%MZ"), "file": name,
                 "elements": int(elems.size), "ranges": []}
        for a, b in ranges_of(elems):
            local = os.path.join(out, "raw", f"{os.path.basename(name)}.{a}-{b}.dods")
            size = 8 * (b - a + 1)
            requests += 1
            if not dry and not os.path.exists(local):
                blob = http_get(f"{BASE}/{name}.dods?u[0][0][{a}:{b}],v[0][0][{a}:{b}],time")
                d = parse_dods(blob)                              # 형식이 맞을 때만 둔다
                when = EPOCH0 + float(d["time"][0])
                if abs(when - h) > 1.0:
                    raise SystemExit(f"{name}: 파일의 시각이 {when - h:+.0f} s 어긋납니다")
                with open(local, "wb") as f:
                    f.write(blob)
                time.sleep(PAUSE)
            if os.path.exists(local):
                size = os.path.getsize(local)
            total_bytes += size
            entry["ranges"].append({"a": a, "b": b, "path": os.path.relpath(local, out), "bytes": size})
        index["files"].append(entry)
        if not dry:
            print(f"{entry['utc']} {os.path.basename(name)}: 요소 {elems.size}개, 요청 {len(entry['ranges'])}개", file=sys.stderr, flush=True)
    index["requests"], index["bytes"] = requests, total_bytes
    if not dry:
        with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=1)
    return index


# --- 모형 유속 읽기 ----------------------------------------------------------------------------------------------

class Model:
    """받아 둔 표층 유속. 정시마다 요소 번호 → u, v."""

    def __init__(self, out):
        self.grid = load_grid(out, fetch=False)
        with open(os.path.join(out, "index.json"), encoding="utf-8") as f:
            self.index = json.load(f)
        self.hours = {}
        for entry in self.index["files"]:
            ids, us, vs = [], [], []
            for r in entry["ranges"]:
                with open(os.path.join(out, r["path"]), "rb") as f:
                    d = parse_dods(f.read())
                ids.append(np.arange(r["a"], r["b"] + 1))
                us.append(d["u"])
                vs.append(d["v"])
            self.hours[float(entry["hour"])] = (np.concatenate(ids), np.concatenate(us).astype(float), np.concatenate(vs).astype(float))

    def at_hour(self, hour, idx, w):
        """정시의 유속을 요소 번호 idx (P, K)와 가중치 w로 보간한다. 파일이나 요소가 없으면 nan이다."""
        out = np.full((idx.shape[0], 2), np.nan)
        if hour not in self.hours:
            return out
        ids, u, v = self.hours[hour]
        pos = np.searchsorted(ids, idx)
        pos = np.clip(pos, 0, ids.size - 1)
        ok = (ids[pos] == idx).all(axis=1)
        out[ok, 0] = (w[ok] * u[pos[ok]]).sum(axis=1)
        out[ok, 1] = (w[ok] * v[pos[ok]]).sum(axis=1)
        return out


def track_current(track, model, step=SAMPLE):
    """항적의 초마다 모형의 표층 유속(동, 북, m/s). 모형 영역 밖이거나 자료가 없으면 nan이다.

    step s마다의 점에서 가까운 요소 USE개를 거리의 역수로 섞고, 앞뒤 정시의 값을 시간에 따라 섞는다.
    점 사이는 직선으로 잇는다. 이웃한 두 점 가운데 하나라도 값이 없으면 그 사이도 없다.
    """
    n = track["t"].size
    i = sample_points(track, step)
    idx, dist = model.grid.nearest(track["lat"][i], track["lon"][i])
    inside = dist[:, 0] <= MAX_DIST
    idx, dist = idx[:, :USE], dist[:, :USE]
    w = np.where(np.isfinite(dist), 1.0 / (dist + 50.0), 0.0)
    tot = w.sum(axis=1, keepdims=True)
    w = w / np.where(tot > 0.0, tot, 1.0)
    ep = track["epoch"][i]
    h0 = np.floor(ep / 3600.0) * 3600.0
    frac = (ep - h0) / 3600.0
    val = np.full((i.size, 2), np.nan)
    for hour in np.unique(h0[inside]):
        m = inside & (h0 == hour)
        a = model.at_hour(float(hour), idx[m], w[m])
        b = model.at_hour(float(hour + 3600.0), idx[m], w[m])
        val[m] = (1.0 - frac[m, None]) * a + frac[m, None] * b
    out = np.full((n, 2), np.nan)
    if i.size >= 2:
        sec = np.arange(n)
        j = np.clip(np.searchsorted(i, sec, side="right") - 1, 0, i.size - 2)
        span = (i[j + 1] - i[j]).astype(float)
        f = np.clip((sec - i[j]) / span, 0.0, 1.0)
        good = (span <= 2 * step) & (sec >= i[0]) & (sec <= i[-1])
        both = val[j] * (1.0 - f[:, None]) + val[j + 1] * f[:, None]
        out[good] = both[good]
    return out


def trailing_gain(track, cur, scale, hours=HOURS, block=BLOCK, min_blocks=30, min_speed=2.0, max_turn=2.0, min_model=0.05):
    """초마다, 그 초보다 앞선 hours시간의 곧은 블록으로 맞춘 복소 배율 c (겉보기 조류 ≈ c × 모형 유속).

    겉보기 조류는 블록의 GNSS 속도에서 대수 속도(scale은 블록 첫 초의 값)를 뺀 것이다. 모형 유속이 min_model m/s보다
    작은 블록은 뺀다. 블록이 min_blocks개보다 적으면 nan이다. 복소수는 북 + i 동이다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw) & np.isfinite(cur).all(axis=1)
    la, lo = np.where(ok, lat, 0.0), np.where(ok, lon, 0.0)
    h = np.unwrap(np.radians(np.where(np.isfinite(hdg), hdg, 0.0)))
    dr = np.where(ok, np.nan_to_num(stw) * np.exp(1j * np.radians(np.where(ok, hdg, 0.0))), 0.0)
    zm = np.where(ok, cur[:, 1] + 1j * cur[:, 0], 0.0)
    ends, num, den = [], [], []
    for i in range(0, t.size - block, block):
        sl = slice(i, i + block + 1)
        if not ok[sl].all() or not np.isclose(t[i + block] - t[i], block) or stw[sl].min() < min_speed:
            continue
        if abs(h[i + block] - h[i]) >= math.radians(max_turn) or not np.isfinite(scale[i]):
            continue
        dx, dy = rv._local_step(la, lo, i, i + block)
        za = complex(dy, dx) / block - scale[i] * dr[i:i + block].mean()
        m = zm[i:i + block].mean()
        if abs(m) < min_model:
            continue
        ends.append(t[i + block])
        num.append(za * np.conj(m))
        den.append(abs(m) ** 2)
    ends = np.asarray(ends)
    cn = np.concatenate([[0.0], np.cumsum(np.asarray(num, dtype=complex))])
    cd = np.concatenate([[0.0], np.cumsum(np.asarray(den, dtype=float))])
    hi = np.searchsorted(ends, t, side="right")
    lo_i = np.searchsorted(ends, t - hours * 3600.0 + block, side="left")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (cn[hi] - cn[lo_i]) / (cd[hi] - cd[lo_i])
    return np.where(hi - lo_i >= min_blocks, out, complex("nan"))


# --- 창 ----------------------------------------------------------------------------------------------------------

def paired_windows(track, voyage, cur, length=LENGTH, stride=STRIDE):
    """같은 창을 세 가지 추측 항법으로 만든다. 모형 유속이 없는 창은 셋 다에서 뺀다.

    fitted는 배율이 아직 없는 창(모형 영역에 든 지 얼마 안 된 때)에서 배율 1을 쓴다. 그 창의 수를 메타에 남긴다.
    반환: {"water": (gps, vel), ...}, 메타 목록, 대수 창 가운데 뺀 수.
    """
    scale = rv.trailing_scale(track, HOURS)
    ahead = rv.past_antenna_offset(track)
    g_w, v_w, meta = rv.make_windows(track, length, stride, 2.0, scale=scale, ahead=ahead)
    gain = trailing_gain(track, cur, scale)
    t, hdg = track["t"], track["hdg"]
    out = {v: ([], []) for v in VARIANTS}
    kept = []
    for j, m in enumerate(meta):
        i = int(np.searchsorted(t, m["t0"]))
        c = cur[i:i + length]
        if not np.isfinite(c).all():
            continue
        g = gain[i] if np.isfinite(gain[i]) else complex(1.0, 0.0)
        z = g * (c[:, 1] + 1j * c[:, 0])
        out["water"][0].append(g_w[j])
        out["water"][1].append(v_w[j])
        out["forecast"][0].append(g_w[j])
        out["forecast"][1].append(v_w[j] + c)
        out["fitted"][0].append(g_w[j])
        out["fitted"][1].append(v_w[j] + np.stack([z.imag, z.real], axis=1))
        kept.append({**m, "voyage": voyage, "zone": rp.zone_of(voyage, m["lat"], m["lon"]), "hdg": hdg[i:i + length].copy(),
                     "gain": abs(g), "gainDeg": math.degrees(math.atan2(g.imag, g.real)), "gainFitted": bool(np.isfinite(gain[i])),
                     "model": float(np.hypot(c[:, 0], c[:, 1]).mean()),
                     "modelRange": float(np.hypot(*(c.max(axis=0) - c.min(axis=0))))})
    arr = {v: (np.stack(a), np.stack(b)) if a else (np.zeros((0, length, 2)), np.zeros((0, length, 2)))
           for v, (a, b) in out.items()}
    return arr, kept, len(meta) - len(kept)


def explained(gps, vel, cur_add, block=180):
    """모형 유속이 겉보기 조류를 얼마나 설명하는지. 창을 block s로 나눈 값으로 잰다.

    cur_add는 모형이 더한 속도 (N, L, 2)다. 반환: 블록 수, 상관(복소 상관의 크기), 한 배율로 맞춘 배율의 크기와 각(도),
    남은 것의 제곱 평균이 줄어든 몫(배율 1일 때와 맞춘 배율일 때), 창 안의 변화(블록 값 − 창 평균)에서의 같은 값들.
    """
    n, length = gps.shape[:2]
    k = (length - 1) // block
    edges = np.arange(k + 1) * block
    a = (gps[:, edges[1:]] - gps[:, edges[:-1]]) / block - np.stack([vel[:, e0:e1].mean(axis=1) for e0, e1 in zip(edges[:-1], edges[1:])], axis=1)
    m = np.stack([cur_add[:, e0:e1].mean(axis=1) for e0, e1 in zip(edges[:-1], edges[1:])], axis=1)
    za, zm = a[..., 1] + 1j * a[..., 0], m[..., 1] + 1j * m[..., 0]

    def fit(x, y):
        den = float(np.sum(np.abs(y) ** 2))
        if den <= 0 or x.size == 0:
            return None
        c = complex(np.sum(x * np.conj(y)) / den)
        base = float(np.sum(np.abs(x) ** 2))
        return {"corr": float(abs(np.sum(x * np.conj(y))) / math.sqrt(base * den)) if base > 0 else None,
                "gain": abs(c), "gainDeg": math.degrees(math.atan2(c.imag, c.real)),
                "reducedUnit": float(1.0 - np.sum(np.abs(x - y) ** 2) / base) if base > 0 else None,
                "reducedFit": float(1.0 - np.sum(np.abs(x - c * y) ** 2) / base) if base > 0 else None,
                "rmsBefore": math.sqrt(base / x.size), "rmsModel": math.sqrt(den / x.size)}

    return {"blocks": int(za.size), "mean": fit(za.ravel(), zm.ravel()),
            "within": fit((za - za.mean(axis=1, keepdims=True)).ravel(), (zm - zm.mean(axis=1, keepdims=True)).ravel())}


# --- 실험 --------------------------------------------------------------------------------------------------------

def run(data_root, ofs, b=B, rates=RATES, voyages=VOYAGES):
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)
    model = Model(ofs)
    res = {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "rates": list(rates),
           "targets": list(TARGETS), "main": MAIN, "b": b, "hours": HOURS, "sample": SAMPLE, "use": USE, "maxDist": MAX_DIST,
           "source": {"base": model.index["base"], "files": len(model.index["files"]), "requests": model.index["requests"],
                      "bytes": model.index["bytes"]}, "voyages": {}}
    wins = {v: ([], []) for v in VARIANTS}
    meta = []
    for voyage in voyages:
        track = track_epoch(os.path.join(data_root, f"ncei-{voyage}", "track.csv"))
        cur = track_current(track, model)
        arr, kept, dropped = paired_windows(track, voyage, cur)
        for v in VARIANTS:
            wins[v][0].append(arr[v][0])
            wins[v][1].append(arr[v][1])
        meta += kept
        add = arr["forecast"][1] - arr["water"][1]
        res["voyages"][voyage] = {"windows": len(kept), "dropped": dropped,
                                  "gainFitted": int(sum(m["gainFitted"] for m in kept)),
                                  "seconds": int(np.isfinite(cur).all(axis=1).sum()),
                                  "explained": explained(arr["water"][0], arr["water"][1], add) if kept else None,
                                  "modelMedian": float(np.median([m["model"] for m in kept])) if kept else None,
                                  "modelP95": float(np.quantile([m["model"] for m in kept], 0.95)) if kept else None,
                                  "lat": [float(min(m["lat"] for m in kept)), float(max(m["lat"] for m in kept))] if kept else None}
        print(f"{voyage}: 창 {len(kept)}개(뺀 창 {dropped}개) {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    voy = np.array([m["voyage"] for m in meta])
    zone = np.array([m["zone"] for m in meta])
    blocks = np.array([f"{m['voyage']}:{int(m['t0'] // (rc.BLOCK_HOURS * 3600.0))}" for m in meta])
    hdg = [m["hdg"] for m in meta]
    params, passes, names = rc.make_passes(data_root)
    fixed = rc.fixed_thresholds(names)
    stats, dist, cat = {}, {}, {}
    for v in VARIANTS:
        cat[v] = (np.concatenate(wins[v][0]), np.concatenate(wins[v][1]))
        stats[v] = rc.stats_by_group(cat[v][0], cat[v][1], voy, passes, params, rates)
        dist[v] = gs.disturbance(cat[v][0], cat[v][1], hdg)
        print(f"{v}: 통계 {time.perf_counter() - t0:.0f} s", file=sys.stderr, flush=True)
    turn, speed = fs.swing(cat["water"][1])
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
               "variants": {}, "diff": {},
               "explained": {v: explained(cat["water"][0][m], cat["water"][1][m], cat[v][1][m] - cat["water"][1][m])
                             for v in ("forecast", "fitted")}}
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
            for v in ("forecast", "fitted"):
                row["diff"][v] = {d: gs.paired_boot(rc.subset(stats[v], m), rc.subset(stats["water"], m), d, MAIN, weights,
                                                    len(rates)) for d in ("cusum", "ml")}
        res["zones"][z] = row
    res["perVoyage"] = {}
    for g in sorted(set(voy.tolist())):
        for z in rp.ZONE_NAMES:
            m = (voy == g) & (zone == z)
            if m.sum() >= rc.MIN_N:
                res["perVoyage"][f"{g}:{z}"] = {"n": int(m.sum()),
                                                "range180": {v: float(np.median(dist[v][1][m])) for v in VARIANTS},
                                                **{v: rc.matched(rc.subset(stats[v], m), DETS, MAIN, rates) for v in VARIANTS}}
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


# --- 보고서 ------------------------------------------------------------------------------------------------------

def _pc(x, nd=1):
    return "-" if x is None else numfmt.fixed(100.0 * x, nd)


def _f(x, nd=2):
    return "-" if x is None or not np.isfinite(x) else numfmt.fixed(x, nd)


def _ci(c, nd=1):
    return f"{numfmt.fixed(100 * c[0], nd)}~{numfmt.fixed(100 * c[1], nd)}"


def _ex(e):
    if e is None:
        return "- | - | - | - | -"
    return f"{_f(e['rmsBefore'], 3)} | {_f(e['rmsModel'], 3)} | {_f(e['corr'])} | {_f(e['gain'])}, {_f(e['gainDeg'], 0)}° | {_pc(e['reducedUnit'], 0)}, {_pc(e['reducedFit'], 0)}"


def report_md(res):
    rates = res["rates"]
    show = [m for m, r in enumerate(rates) if r in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0)]
    src = res["source"]
    L = ["# 조류 예보 모형의 유속을 추측 항법에 더하기", "",
         f"- 생성: {res['createdAt']}, 재표집 {res['b']}번, {res['seconds']} s",
         f"- 모형 자료: SSCOFS 분석장(NCEI THREDDS), 정시 파일 {src['files']}개, 요청 {src['requests']}번, {numfmt.fixed(src['bytes'] / 1e6, 1)} MB",
         f"- 항적의 {res['sample']} s마다 가까운 요소 {res['use']}개를 섞고, 앞뒤 정시의 값을 시간으로 섞는다. 가장 가까운 요소가 {res['maxDist']:.0f} m보다 멀면 자료가 없는 곳이다.",
         "", "## 항해", "",
         "| 항해 | 창 | 뺀 창 | 배율을 맞춘 창 | 위도 | 모형 유속 중앙값, 95% (m/s) |", "|---|---:|---:|---:|---|---|"]
    for v, d in res["voyages"].items():
        lat = f"{_f(d['lat'][0])}~{_f(d['lat'][1])}" if d["lat"] else "-"
        L.append(f"| {v} | {d['windows']} | {d['dropped']} | {d['gainFitted']} | {lat} | {_f(d['modelMedian'])}, {_f(d['modelP95'])} |")
    L += ["", "모형이 겉보기 조류를 설명하는 정도(180 s 블록). 칸: 겉보기 조류의 제곱 평균 제곱근, 모형의 것, 상관, 한 배율로 맞춘 배율과 각, 남은 제곱 평균이 줄어든 몫(배율 1, 맞춘 배율).", "",
          "| 항해 | 보는 것 | 겉보기 (m/s) | 모형 (m/s) | 상관 | 배율, 각 | 줄어든 몫 % |", "|---|---|---:|---:|---:|---|---|"]
    for v, d in res["voyages"].items():
        if d["explained"]:
            L.append(f"| {v} | 블록 값 | {_ex(d['explained']['mean'])} |")
            L.append(f"| {v} | 창 안의 변화 | {_ex(d['explained']['within'])} |")
    for z, row in res["zones"].items():
        name = GLAB.get(z) or rp.ZONE_NAMES[z]
        L += ["", f"## {name} (창 {row['n']}개, 항해 {len(row['groups'])}개)", "",
              "겉보기 조류(GNSS 속도 − 추측 항법 속도, m/s):", "",
              "| 추측 항법 | 크기 중앙값 | 크기 95% | 3분 변화 범위 중앙값 | 3분 변화 범위 95% |", "|---|---:|---:|---:|---:|"]
        for v in VARIANTS:
            a = row["variants"][v]
            L.append(f"| {VLAB[v]} | {_f(a['current']['median'], 3)} | {_f(a['current']['p95'], 3)} | {_f(a['range180']['median'], 3)} | {_f(a['range180']['p95'], 3)} |")
        L += ["", "모형이 설명하는 정도(180 s 블록):", "", "| 더한 것 | 보는 것 | 겉보기 (m/s) | 모형 (m/s) | 상관 | 배율, 각 | 줄어든 몫 % |", "|---|---|---:|---:|---:|---|---|"]
        for v in ("forecast", "fitted"):
            L.append(f"| {VLAB[v]} | 블록 값 | {_ex(row['explained'][v]['mean'])} |")
            L.append(f"| {VLAB[v]} | 창 안의 변화 | {_ex(row['explained'][v]['within'])} |")
        for x in res["targets"]:
            key = f"{x:g}"
            L += ["", f"오경보율 {_pc(x, 0)}%에 맞춘 임계값(같은 창에서 잡음):", "",
                  "| 추측 항법 | 탐지기 | 오경보 % | " + " | ".join(f"{rates[m]:g}" for m in show) + " | 90% 탐지 속도 |",
                  "|---|---|---:|" + "---:|" * (len(show) + 1)]
            for v in VARIANTS:
                mt = row["variants"][v]["matched"][key]
                bt = row["variants"][v].get("boot") if x == res["main"] else None
                for d in ("cusum", "ml", "kalmanCh"):
                    if d not in mt:
                        continue
                    r = mt[d]
                    if r.get("atCap"):
                        L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | 잠김 {_pc(r['capped'])}% | " + " | ".join("-" for _ in show) + " | - |")
                        continue
                    cells = [_pc(r["detect"][m]) + (f" ({_ci(bt['detect'][d][m])})" if bt else "") for m in show]
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | " + " | ".join(cells) + f" | {_f(r['crossing'])} |")
        if row["diff"]:
            L += ["", "탐지율의 차(모형을 더한 것 − 대수, %p, 오경보율 5%, 95% 구간):", "",
                  "| 추측 항법 | 탐지기 | " + " | ".join(f"{rates[m]:g}" for m in show) + " |", "|---|---|" + "---|" * len(show)]
            for v in ("forecast", "fitted"):
                for d in ("cusum", "ml"):
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | " + " | ".join(_ci(row["diff"][v][d][m]) for m in show) + " |")
        L += ["", "지금의 고정 임계값:", "", "| 추측 항법 | 프로필 | 탐지기 | 오경보 % | " + " | ".join(f"{rates[m]:g}" for m in show) + " | 90% 탐지 속도 |",
              "|---|---|---|---:|" + "---:|" * (len(show) + 1)]
        for v in VARIANTS:
            for prof in ("random", "channel"):
                fx = row["variants"][v]["fixed"][prof]
                for d in ("cusum", "ml"):
                    r = fx[d]
                    L.append(f"| {VLAB[v]} | {prof} | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | " + " | ".join(_pc(r["detect"][m]) for m in show) + f" | {_f(r['crossing'])} |")
        loo = row["variants"]["water"]["leaveOneOut"]
        if loo:
            L += ["", "다른 항해로 잡은 임계값(목표 5%):", "", "| 추측 항법 | 탐지기 | 오경보 % | 항해별 오경보 % | " + " | ".join(f"{rates[m]:g}" for m in show) + " | 90% 탐지 속도 |",
                  "|---|---|---:|---|" + "---:|" * (len(show) + 1)]
            for v in VARIANTS:
                for d in ("cusum", "ml"):
                    r = row["variants"][v]["leaveOneOut"][d]
                    L.append(f"| {VLAB[v]} | {rc.KLAB[d]} | {_pc(r['fa'])} ({r['faK']}/{r['n']}) | {_pc(r['faRange'][0])}~{_pc(r['faRange'][1])} | " + " | ".join(_pc(r["detect"][m]) for m in show) + f" | {_f(r['crossing'])} |")
    if res["perVoyage"]:
        L += ["", "## 항해와 해역마다 (오경보율 5%에 맞춤, CUSUM)", "",
              "| 항해:해역 | 창 | 추측 항법 | 3분 변화 범위 중앙값 | " + " | ".join(f"{rates[m]:g}" for m in show) + " | 90% 탐지 속도 |",
              "|---|---:|---|---:|" + "---:|" * (len(show) + 1)]
        for key, row in res["perVoyage"].items():
            for v in VARIANTS:
                r = row[v]["cusum"]
                L.append(f"| {key} | {row['n']} | {VLAB[v]} | {_f(row['range180'][v], 3)} | " + " | ".join(_pc(r["detect"][m]) for m in show) + f" | {_f(r['crossing'])} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="조류 예보 모형의 유속을 추측 항법에 더한 탐지 실험")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "fetch"):
        p = sub.add_parser(name)
        p.add_argument("-o", "--out", required=True)
        p.add_argument("--data-root", default=os.path.join(HERE, "..", "..", "results"))
        p.add_argument("--voyages", nargs="*", default=list(VOYAGES))
    p = sub.add_parser("run")
    p.add_argument("--ofs", required=True)
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--data-root", default=os.path.join(HERE, "..", "..", "results"))
    p.add_argument("--voyages", nargs="*", default=list(VOYAGES))
    p.add_argument("-b", type=int, default=B)
    a = ap.parse_args(argv)
    if a.cmd in ("plan", "fetch"):
        os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
        idx = fetch(a.data_root, a.out, tuple(a.voyages), dry=a.cmd == "plan")
        elems = sum(f["elements"] for f in idx["files"])
        print(f"정시 파일 {len(idx['files'])}개, 요청 {idx['requests']}번, 요소 {elems}개, 약 {idx['bytes'] / 1e6:.1f} MB")
        return 0
    res = run(a.data_root, a.ofs, a.b, RATES, tuple(a.voyages))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "tide.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 tide.json과 report.md를 썼습니다 ({res['seconds']} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
