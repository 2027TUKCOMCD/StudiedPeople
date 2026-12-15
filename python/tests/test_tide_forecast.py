"""tools/tide_forecast.py: 모형 파일 읽기, 이웃 찾기, 항적의 모형 유속, 지난 자료로 맞춘 배율. 내려받은 자료 없이 시험한다."""
import json
import math
import os
import struct
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from spoofguard import ais  # noqa: E402

import roc_curves as rc  # noqa: E402
import tide_forecast as tf  # noqa: E402

LAT0, LON0 = 48.0, -123.0
T0 = 1740787200.0                                   # 2025-03-01T00:00Z
GAIN = 0.8 * np.exp(1j * math.radians(10.0))        # 겉보기 조류 = GAIN × 모형 유속 (북 + i 동)
NX, NY, STEP = 41, 41, 500.0                        # 요소 중심의 격자(500 m 간격, 20 km × 20 km)


def _dods(arrays):
    """(자료형, 이름, 차원 글, 값) 목록 → OPeNDAP 이진 응답."""
    code = {"Float32": ">f4", "Float64": ">f8", "Int32": ">i4"}
    head = "Dataset {\n" + "".join(f"    {t} {n}{d};\n" for t, n, d, _ in arrays) + "} fields.nc;\n"
    body = b"".join(struct.pack(">II", len(v), len(v)) + np.asarray(v, dtype=code[t]).tobytes() for t, _, _, v in arrays)
    return head.encode() + b"\nData:\n" + body


def model_at(hour):
    """정시의 모형 유속(동, 북). 12.4시간 주기로 도는 조류다. 자리마다 같다."""
    w = 2.0 * math.pi * (hour - T0) / (12.4 * 3600.0)
    return np.array([0.6 * math.cos(w), 0.4 * math.sin(w)])


def model_curve(epoch):
    """정시 값을 직선으로 이은 모형 유속 (N, 2)."""
    h0 = np.floor(epoch / 3600.0) * 3600.0
    f = ((epoch - h0) / 3600.0)[:, None]
    a = np.stack([model_at(h) for h in h0])
    b = np.stack([model_at(h + 3600.0) for h in h0])
    return (1.0 - f) * a + f * b


def write_model(out, hours, slope=0.0):
    """요소 격자와 정시 파일을 쓴다. slope는 동쪽 유속이 동쪽으로 1 m 갈 때 느는 양이다."""
    os.makedirs(os.path.join(out, "raw"), exist_ok=True)
    xs = (np.arange(NX) - NX // 2) * STEP
    ys = (np.arange(NY) - NY // 2) * STEP
    x, y = [a.ravel() for a in np.meshgrid(xs, ys)]
    lat, lon = ais.enu_to_latlon(x, y, LAT0, LON0)
    n = x.size
    with open(os.path.join(out, "raw", "grid.dods"), "wb") as f:
        f.write(_dods([("Float32", "lonc", f"[nele = {n}]", np.asarray(lon) + 360.0), ("Float32", "latc", f"[nele = {n}]", lat)]))
    files = []
    for h in hours:
        u, v = model_at(h)
        blob = _dods([("Float64", "time", "[time = 1]", [h - tf.EPOCH0]),
                      ("Float32", "u", f"[time = 1][siglay = 1][nele = {n}]", u + slope * x),
                      ("Float32", "v", f"[time = 1][siglay = 1][nele = {n}]", np.full(n, v))])
        path = os.path.join("raw", f"{int(h)}.dods")
        with open(os.path.join(out, path), "wb") as f:
            f.write(blob)
        files.append({"hour": h, "ranges": [{"a": 0, "b": n - 1, "path": path, "bytes": len(blob)}]})
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"base": "test", "files": files, "requests": len(files), "bytes": 0}, f)
    return n


def voyage(hours=9.0, seed=0, gain=GAIN):
    """곧은 구간 20분과 우현 90도 선회 3분을 되풀이하는 항해. 배는 gain × 모형 유속에 실려 간다."""
    rng = np.random.default_rng(seed)
    n = int(hours * 3600)
    yaw = np.zeros(n)
    for start in range(1200, n - 400, 1380):
        yaw[start:start + 180] = math.radians(0.5)
    h = math.radians(40.0) + np.concatenate([[0.0], np.cumsum(yaw)[:-1]])
    stw = np.full(n, 5.0)
    hm = h + yaw / 2.0
    epoch = T0 + np.arange(n, dtype=float)
    c = model_curve(epoch)
    z = gain * (c[:, 1] + 1j * c[:, 0])
    cur = np.stack([z.imag, z.real], axis=1)
    step = stw[:, None] * np.stack([np.sin(hm), np.cos(hm)], axis=1) + cur
    pos = np.concatenate([[[0.0, 0.0]], np.cumsum(step, axis=0)[:-1]]) + rng.normal(0.0, 0.02, (n, 2))
    lat, lon = ais.enu_to_latlon(pos[:, 0], pos[:, 1], LAT0, LON0)
    return {"t": np.arange(n, dtype=float), "epoch": epoch, "lat": np.asarray(lat), "lon": np.asarray(lon),
            "hdg": np.degrees(h) % 360.0, "stw": stw}, c


@pytest.fixture()
def model(tmp_path, monkeypatch):
    out = str(tmp_path / "ofs")
    n = write_model(out, [T0 + 3600.0 * k for k in range(11)])
    monkeypatch.setattr(tf, "NELE", n)
    return tf.Model(out)


def test_file_for_maps_an_hour_to_its_cycle_file():
    day = 1740873600.0                                                    # 2025-03-02T00:00Z
    assert tf.file_for(day + 6 * 3600) == "2025/03/sscofs.t09z.20250302.fields.n003.nc"
    assert tf.file_for(day + 3 * 3600) == "2025/03/sscofs.t03z.20250302.fields.n006.nc"
    assert tf.file_for(day + 4 * 3600) == "2025/03/sscofs.t09z.20250302.fields.n001.nc"
    assert tf.file_for(day + 22 * 3600) == "2025/03/sscofs.t03z.20250303.fields.n001.nc"    # 다음 날의 03시 주기
    assert tf.file_for(day - 3600) == "2025/03/sscofs.t03z.20250302.fields.n002.nc"         # 달이 바뀌는 날


def test_parse_dods_reads_arrays_in_order_and_rejects_a_short_answer():
    blob = _dods([("Float64", "time", "[time = 1]", [123.5]), ("Float32", "u", "[time = 1][siglay = 1][nele = 3]", [0.1, -0.2, 0.3]),
                  ("Int32", "k", "[nele = 2]", [7, -8])])
    d = tf.parse_dods(blob)
    assert d["time"][0] == 123.5 and np.allclose(d["u"], [0.1, -0.2, 0.3]) and d["k"].tolist() == [7, -8]
    with pytest.raises(ValueError):
        tf.parse_dods(blob[:-4])
    with pytest.raises(ValueError):
        tf.parse_dods(b"Error {\n    code = 400;\n};\n")


def test_ranges_of_merges_elements_that_are_close():
    assert tf.ranges_of([5, 6, 7, 5000, 5001], gap=100) == [(5, 7), (5000, 5001)]
    assert tf.ranges_of([5, 6, 7, 90, 5001], gap=100) == [(5, 90), (5001, 5001)]
    assert tf.ranges_of([]) == []


def test_grid_nearest_matches_a_full_search(model):
    rng = np.random.default_rng(3)
    x, y = rng.uniform(-9000, 9000, 40), rng.uniform(-9000, 9000, 40)
    lat, lon = ais.enu_to_latlon(x, y, LAT0, LON0)
    idx, dist = model.grid.nearest(np.asarray(lat), np.asarray(lon), k=4)
    px, py = model.grid.plane(lat, lon)
    full = np.hypot(model.grid.x[None, :] - px[:, None], model.grid.y[None, :] - py[:, None])
    assert np.allclose(dist, np.sort(full, axis=1)[:, :4], atol=1e-6)
    assert (dist[:, 0] <= STEP).all() and (idx >= 0).all()
    far_lat, far_lon = ais.enu_to_latlon(np.array([60000.0]), np.array([0.0]), LAT0, LON0)
    idx, dist = model.grid.nearest(np.asarray(far_lat), np.asarray(far_lon))
    assert (idx == -1).all() and np.isinf(dist).all()


def test_track_current_follows_the_model_in_time_and_is_empty_outside(model):
    tr, c = voyage(hours=3.0)
    cur = tf.track_current(tr, model)
    assert cur.shape == (tr["t"].size, 2)
    last = int(tf.sample_points(tr)[-1])                                  # 마지막 점 뒤의 초에는 값이 없다
    assert np.isfinite(cur[:last + 1]).all() and np.isnan(cur[last + 1:]).all()
    assert np.abs(cur[:last + 1] - c[:last + 1]).max() < 2e-3             # 점 사이를 직선으로 이은 오차
    away = dict(tr)
    lat, lon = ais.enu_to_latlon(np.full(600, 60000.0), np.zeros(600), LAT0, LON0)
    away["lat"], away["lon"] = tr["lat"].copy(), tr["lon"].copy()
    away["lat"][3000:3600], away["lon"][3000:3600] = lat, lon             # 10분 동안 모형 영역 밖
    cur = tf.track_current(away, model)
    assert np.isnan(cur[3030:3570]).all() and np.isfinite(cur[2000:2900]).all() and np.isfinite(cur[3700:4000]).all()
    late = dict(tr)
    late["epoch"] = tr["epoch"] + 20 * 3600.0                             # 받아 둔 정시가 없는 때
    assert np.isnan(tf.track_current(late, model)).all()


def test_track_current_mixes_the_nearest_elements(tmp_path, monkeypatch):
    out = str(tmp_path / "ofs")
    n = write_model(out, [T0 + 3600.0 * k for k in range(4)], slope=1e-5)     # 1 km에 0.01 m/s
    monkeypatch.setattr(tf, "NELE", n)
    m = tf.Model(out)
    tr, c = voyage(hours=2.0)
    cur = tf.track_current(tr, m)
    px, _ = m.grid.plane(tr["lat"], tr["lon"])
    ok = np.isfinite(cur[:, 0])
    assert np.abs(cur[ok, 0] - (c[ok, 0] + 1e-5 * px[ok])).max() < 1e-5 * STEP + 2e-3
    assert np.abs(cur[ok, 1] - c[ok, 1]).max() < 2e-3


def test_plan_lists_the_hour_before_and_after_each_point(model):
    tr, _ = voyage(hours=2.5)
    need, inside, total = tf.plan_voyage(tr, model.grid)
    assert inside == total == tf.sample_points(tr).size
    assert sorted(need) == [T0, T0 + 3600.0, T0 + 7200.0, T0 + 10800.0]
    assert all(e.size >= tf.NEAR and e.min() >= 0 for e in need.values())


def test_trailing_gain_recovers_the_gain_from_the_past_only(model):
    tr, c = voyage()
    scale = np.ones(tr["t"].size)
    g = tf.trailing_gain(tr, c, scale)
    assert np.isnan(g[:1800]).all()                                       # 블록 30개가 쌓이기 전
    assert abs(abs(g[-1]) - 0.8) < 0.01 and abs(math.degrees(np.angle(g[-1])) - 10.0) < 0.5
    late = dict(tr)
    late["stw"] = tr["stw"].copy()
    late["stw"][20000:] *= 1.2                                            # 뒤의 자료를 바꿔도 앞의 값은 그대로다
    assert np.array_equal(np.nan_to_num(tf.trailing_gain(late, c, scale)[:20000]), np.nan_to_num(g[:20000]))
    weak = tf.trailing_gain(tr, c * 0.01, scale)                          # 모형 유속이 너무 작으면 맞추지 않는다
    assert np.isnan(weak).all()


def test_adding_the_model_current_removes_the_apparent_current(model):
    tr, _ = voyage()
    cur = tf.track_current(tr, model)
    arr, kept, dropped = tf.paired_windows(tr, "0302616", cur)
    assert len(kept) > 20 and dropped >= 0
    drift = {}
    for v in tf.VARIANTS:
        g, vel = arr[v]
        assert g.shape == vel.shape == (len(kept), tf.LENGTH, 2)
        end = g[:, -1] - g[:, 0] - vel[:, :-1].sum(axis=1)                # GNSS 변위 − 추측 항법 변위
        drift[v] = np.hypot(*end.T) / (tf.LENGTH - 1)
    fitted = np.array([m["gainFitted"] for m in kept])
    assert fitted.any() and not fitted.all()
    assert np.allclose(arr["fitted"][1][~fitted], arr["forecast"][1][~fitted])                # 배율이 없으면 1을 쓴다
    late = np.array([m["t0"] >= 6 * 3600.0 for m in kept])               # 속력계 배율이 자리를 잡은 뒤(사각형 네 바퀴)
    assert late.sum() >= 20 and fitted[late].all()
    assert np.median(drift["water"][late]) > 0.25                         # 0.8 × 모형 유속이 그대로 남는다
    assert np.median(drift["forecast"][late]) < 0.6 * np.median(drift["water"][late])         # 배율 1로는 덜 지운다
    assert np.median(drift["fitted"][late]) < 0.03
    assert abs(np.median([m["gain"] for m, f in zip(kept, late) if f]) - 0.8) < 0.02


def test_windows_without_model_current_are_dropped_from_every_variant(model):
    tr, _ = voyage()
    cur = tf.track_current(tr, model)
    base = len(tf.paired_windows(tr, "0302616", cur)[1])
    cur[25000:25100] = np.nan
    arr, kept, dropped = tf.paired_windows(tr, "0302616", cur)
    assert len(kept) < base and dropped >= 1
    assert all(arr[v][0].shape[0] == len(kept) for v in tf.VARIANTS)


def test_explained_gives_the_gain_and_the_share_removed():
    rng = np.random.default_rng(5)
    n, length = 30, tf.LENGTH
    m = np.repeat(rng.normal(0.0, 0.3, (n, 3, 2)), 180, axis=1)[:, :length]            # 180 s마다 바뀌는 모형 유속
    m = np.concatenate([m, np.repeat(m[:, -1:], length - m.shape[1], axis=1)], axis=1) if m.shape[1] < length else m
    z = GAIN * (m[..., 1] + 1j * m[..., 0])
    true = np.stack([z.imag, z.real], axis=-1)
    vel = np.tile(np.array([3.0, 4.0]), (n, length, 1))
    gps = np.concatenate([np.zeros((n, 1, 2)), np.cumsum(vel + true, axis=1)[:, :-1]], axis=1)
    e = tf.explained(gps, vel, m)
    for part in ("mean", "within"):
        assert abs(e[part]["gain"] - 0.8) < 1e-6 and abs(e[part]["gainDeg"] - 10.0) < 1e-6
        assert e[part]["corr"] > 0.999999 and e[part]["reducedFit"] > 0.999999
        assert 0.8 < e[part]["reducedUnit"] < 0.95                                     # 배율 1은 조금 남긴다
    assert tf.explained(gps, vel, np.zeros_like(m))["mean"] is None


def test_report_is_written_from_a_small_result():
    st = {"clean": np.linspace(0, 1, 50), "pre": np.zeros((50, len(tf.RATES))), "post": np.ones((50, len(tf.RATES)))}
    stats = {k: {a: v.copy() for a, v in st.items()} for k in ("rule", "cusum", "ml", "kalman", "kalmanCh")}
    ex = {"rmsBefore": 0.5, "rmsModel": 0.4, "corr": 0.7, "gain": 0.9, "gainDeg": -4.0, "reducedUnit": 0.48, "reducedFit": 0.49}
    one = rc.matched(stats, tf.DETS, 0.05, tf.RATES)
    row = {"n": 50, "groups": {"0302616": 50}, "diff": {}, "variants": {},
           "explained": {v: {"mean": ex, "within": ex} for v in ("forecast", "fitted")}}
    for v in tf.VARIANTS:
        row["variants"][v] = {"fixed": {p: {d: {**one[d], "detect": list(one[d]["detect"])} for d in ("cusum", "ml")} for p in ("random", "channel")},
                              "matched": {f"{x:g}": rc.matched(stats, tf.DETS, x, tf.RATES) for x in tf.TARGETS},
                              "leaveOneOut": None, "current": {"median": 0.3, "p95": 1.1},
                              "range180": {"median": 0.14, "p95": 0.7}}
    res = {"createdAt": "2026-12-16T00:00:00", "b": 0, "seconds": 1.0, "rates": list(tf.RATES), "targets": list(tf.TARGETS),
           "main": tf.MAIN, "sample": tf.SAMPLE, "use": tf.USE, "maxDist": tf.MAX_DIST,
           "source": {"files": 2, "requests": 2, "bytes": 1234567},
           "voyages": {"0302616": {"windows": 50, "dropped": 3, "gainFitted": 40, "lat": [47.6, 52.1], "modelMedian": 0.22,
                                   "modelP95": 1.3, "explained": {"mean": ex, "within": ex}}},
           "zones": {"all": row}, "perVoyage": {"0302616:channel": {"n": 50, "range180": {v: 0.19 for v in tf.VARIANTS},
                                                                    **{v: one for v in tf.VARIANTS}}}}
    text = tf.report_md(res)
    assert "## 항해" in text and "모형 유속을 더함" in text and "| 0302616 | 50 | 3 | 40 | 47.60~52.10 |" in text
    assert "1.2 MB" in text and "## 항해와 해역마다" in text
    assert not any(chr(c) in text for c in (0x2013, 0x2014, 0x00B7))
