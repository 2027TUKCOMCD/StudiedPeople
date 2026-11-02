import importlib.util
import io
import math
import os

import numpy as np
import pytest

from spoofguard import ais
from spoofguard.colreg import ColregMonitor
from spoofguard.scenarios import scenario_targets
from spoofguard.sim import make_noise, run_batch

LAT0, LON0 = 35.05, 129.10
T0 = 1714554000.0   # 2024-05-01T09:00:00Z

NOAA_TEXT = """MMSI,BaseDateTime,LAT,LON,SOG,COG,Heading,VesselName,IMO,CallSign,VesselType,Status,Length,Width,Draft,Cargo,TransceiverClass
440000001,2024-05-01T09:00:00,35.05000,129.10000,10.0,90.0,92,TEST ONE,,TST1,70,0,120,20,7.0,,A
440000001,2024-05-01T09:00:10,35.05000,129.10057,10.1,89.5,511,TEST ONE,,TST1,70,0,120,20,7.0,,A
440000002,2024-05-01T09:00:05,35.06000,129.11000,0.0,360.0,511,,,,,,0,,,,B
"""


def _mid_latitude_distance(lat, lon):
    """원점과 점 사이 타원체 거리(중위도 공식, 10 km에서 cm 수준). ENU 구현과 독립인 기준값."""
    a, e2 = 6378137.0, 6.69437999014e-3
    pm = np.radians((lat + LAT0) / 2.0)
    w = 1.0 - e2 * np.sin(pm) ** 2
    m, n = a * (1.0 - e2) / w ** 1.5, a / np.sqrt(w)
    return np.hypot(m * np.radians(lat - LAT0), n * np.cos(pm) * np.radians(lon - LON0))


def test_enu_round_trip_within_10km():
    rng = np.random.default_rng(0)
    x, y = rng.uniform(-10000.0, 10000.0, (2, 2000))
    lat, lon = ais.enu_to_latlon(x, y, LAT0, LON0)
    x2, y2 = ais.latlon_to_enu(lat, lon, LAT0, LON0)
    assert np.max(np.hypot(x2 - x, y2 - y)) < 0.5

    lat = LAT0 + rng.uniform(-0.09, 0.09, 2000)
    lon = LON0 + rng.uniform(-0.11, 0.11, 2000)
    x, y = ais.latlon_to_enu(lat, lon, LAT0, LON0)
    lat2, lon2 = ais.enu_to_latlon(x, y, LAT0, LON0)
    x2, y2 = ais.latlon_to_enu(lat2, lon2, LAT0, LON0)
    assert np.max(np.hypot(x2 - x, y2 - y)) < 0.5


def test_enu_axes_and_distances_are_accurate():
    x, y = ais.latlon_to_enu(LAT0 + 0.045, LON0, LAT0, LON0)       # 정북 약 5 km
    assert abs(float(x)) < 1e-6 and 4900.0 < float(y) < 5100.0
    x, y = ais.latlon_to_enu(LAT0, LON0 + 0.05, LAT0, LON0)        # 정동 약 4.6 km
    assert float(x) > 4500.0 and abs(float(y)) < 2.0
    rng = np.random.default_rng(1)
    lat = LAT0 + rng.uniform(-0.06, 0.06, 500)
    lon = LON0 + rng.uniform(-0.075, 0.075, 500)
    x, y = ais.latlon_to_enu(lat, lon, LAT0, LON0)
    ref = _mid_latitude_distance(lat, lon)
    assert ref.max() > 6000.0
    assert np.max(np.abs(np.hypot(x, y) - ref)) < 1.0


def test_read_noaa_csv_from_text_path_and_file(tmp_path):
    rows = ais.read_ais_csv(NOAA_TEXT)
    assert len(rows) == 3 and rows.skipped == 0
    r = rows[0]
    assert r["mmsi"] == "440000001" and r["t"] == T0
    assert (r["lat"], r["lon"], r["sog"], r["cog"], r["heading"]) == (35.05, 129.1, 10.0, 90.0, 92.0)
    assert r["name"] == "TEST ONE" and r["length"] == 120.0
    assert rows[1]["heading"] is None                     # 511 = 없음
    assert rows[2]["cog"] is None and rows[2]["length"] is None and rows[2]["name"] == ""

    p = tmp_path / "noaa.csv"
    p.write_text(NOAA_TEXT, encoding="utf-8")
    assert ais.read_ais_csv(str(p)) == rows
    assert ais.read_ais_csv(p) == rows
    assert ais.read_ais_csv(io.StringIO(NOAA_TEXT)) == rows
    assert ais.read_ais_csv(io.BytesIO(("﻿" + NOAA_TEXT).encode("utf-8"))) == rows


def test_read_noaa_csv_without_optional_columns():
    text = "MMSI,BaseDateTime,LAT,LON\n440000003,2024-05-01 09:00:00,35.0,129.0\n"
    (r,) = ais.read_ais_csv(text)
    assert r["t"] == T0 and r["sog"] is None and r["heading"] is None and r["name"] == ""


def test_read_minimal_csv_iso_and_epoch():
    text = ("mmsi,timestamp,lat,lon,sog,cog,heading,name\n"
            "440000010,2024-05-01T09:00:00Z,35.05,129.10,8.0,10.0,12,MINI\n"
            f"440000010,{T0 + 30:.0f},35.051,129.10,8.2,11.0,511,MINI\n"
            "440000010,2024-05-01T18:01:00+09:00,35.052,129.10,8.1,,,MINI\n")
    rows = ais.read_ais_csv(text)
    assert [r["t"] for r in rows] == [T0, T0 + 30, T0 + 60]
    assert rows[0]["heading"] == 12.0 and rows[1]["heading"] is None
    assert rows[2]["cog"] is None and rows[2]["sog"] == 8.1
    assert all(r["mmsi"] == "440000010" and r["name"] == "MINI" for r in rows)


def test_invalid_rows_are_skipped_and_counted():
    text = ("mmsi,timestamp,lat,lon,sog,cog,heading,name\n"
            "440000020,0,35.05,129.10,5,0,0,OK\n"
            "440000020,1,91,181,5,0,0,NOPOS\n"
            "440000020,2,35.05,181,5,0,0,BADLON\n"
            "440000020,3,nan,129.10,5,0,0,NAN\n"
            "440000020,4,,129.10,5,0,0,EMPTY\n"
            "440000020,yesterday,35.05,129.10,5,0,0,BADTIME\n"
            ",5,35.05,129.10,5,0,0,NOMMSI\n"
            "\n"
            "440000020,6,35.05,129.10,NaN,0,0,NANSOG\n")
    rows = ais.read_ais_csv(text)
    assert [r["name"] for r in rows] == ["OK", "NANSOG"]
    assert rows[1]["sog"] is None
    assert rows.skipped == 6


def test_missing_required_column_raises():
    with pytest.raises(ValueError):
        ais.read_ais_csv("mmsi,lat,lon\n1,35,129\n")


def _rows_moving_east(mmsi, times, speed=5.0, heading=95.0, cog=90.0, y=100.0):
    """동쪽으로 speed(m/s)로 가는 선박의 보고. heading=None이면 511."""
    lat, lon = ais.enu_to_latlon(np.array([speed * t for t in times]), np.full(len(times), y), LAT0, LON0)
    return [{"mmsi": mmsi, "t": T0 + t, "lat": float(la), "lon": float(lo), "sog": speed / ais.KN,
             "cog": cog, "heading": heading, "name": "EAST", "length": 30.0}
            for t, la, lo in zip(times, lat, lon)]


def test_build_tracks_interpolates_extrapolates_and_marks_gaps():
    times = [10, 20, 30, 40, 50] + [250, 260, 270]        # 50→250: 200 s 공백
    rows = _rows_moving_east("440000030", times)
    rows += _rows_moving_east("440000029", [0, 100], heading=None, cog=90.0, y=-50.0)
    tracks = ais.build_tracks(rows, LAT0, LON0, T0, 300, 1.0)
    assert [tr["id"] for tr in tracks] == ["440000029", "440000030"]   # MMSI 순
    b, a = tracks
    assert a["mmsi"] == "440000030" and b["mmsi"] == "440000029"
    for k in ("x", "y", "hdg", "sog", "valid"):
        assert a[k].shape == (301,)
        assert np.all(np.isfinite(a[k].astype(float)))
    v = a["valid"]
    assert not v[:10].any()                                # 첫 보고 전
    assert v[10:81].all()                                  # 보간 + 공백 첫 30 s 외삽
    assert not v[81:250].any()                             # 긴 공백
    assert v[250:301].all()                                # 마지막 보고 뒤 30 s까지
    assert not ais.build_tracks(rows, LAT0, LON0, T0, 320, 1.0)[1]["valid"][301:].any()

    assert abs(a["x"][35] - 175.0) < 0.05 and abs(a["y"][35] - 100.0) < 0.05   # 보간
    assert abs(a["x"][70] - 350.0) < 0.05                  # 공백 속 외삽 (50 s + 20 s × 5 m/s)
    assert abs(a["x"][290] - 1450.0) < 0.05                # 마지막 보고 뒤 외삽
    assert np.allclose(a["sog"][v], 5.0) and np.all(a["sog"][~v] == 0.0)
    assert np.allclose(a["hdg"][v], 95.0)                  # Heading이 있으면 Heading
    assert a["x"][150] == a["x"][80]                       # 무효 구간은 마지막 값 유지
    assert a["name"] == "EAST" and a["length"] == 30.0

    assert b["valid"][:131].all() and not b["valid"][131:].any()
    assert np.allclose(b["hdg"][b["valid"]], 90.0)         # Heading 없으면 COG
    assert abs(b["x"][50] - 250.0) < 0.05 and abs(b["y"][50] + 50.0) < 0.05


def test_build_tracks_course_comes_from_cog_not_heading():
    rows = _rows_moving_east("440000041", [0, 100], heading=270.0, cog=90.0)     # 양끝 페리: 선수와 반대로 간다
    tr = ais.build_tracks(rows, LAT0, LON0, T0, 100, 1.0)[0]
    assert np.allclose(tr["hdg"][tr["valid"]], 270.0)
    assert np.allclose(tr["cog"][tr["valid"]], 90.0)


def test_build_tracks_missing_cog_uses_movement_not_heading():
    rows = _rows_moving_east("440000042", [0, 100], heading=270.0, cog=None)
    tr = ais.build_tracks(rows, LAT0, LON0, T0, 100, 1.0)[0]
    assert abs(ais._wrap180(tr["cog"][50] - 90.0)) < 1.0


def test_build_tracks_still_vessel_ignores_noisy_cog():
    rows = _rows_moving_east("440000043", [0, 100], speed=0.0, heading=205.0, cog=17.0)
    tr = ais.build_tracks(rows, LAT0, LON0, T0, 100, 1.0)[0]
    assert np.allclose(tr["cog"][tr["valid"]], 205.0)


@pytest.mark.parametrize("scenario", ["nyc", "sf", "multi"])
def test_target_velocity_follows_the_recorded_track(monkeypatch, scenario):
    """시뮬레이터가 쓰는 타선 속도는 항적이 실제로 움직인 방향과 맞아야 한다(양끝 페리·옆으로 가는 예인선 포함)."""
    seen = []
    update = ColregMonitor.update

    def spy(self, t, own_pos, own_hdg, own_vel, tgt_pos, tgt_course, tgt_vel, tgt_valid):
        seen.append((np.array(tgt_course[0]), np.array(tgt_vel[0])))
        update(self, t, own_pos, own_hdg, own_vel, tgt_pos, tgt_course, tgt_vel, tgt_valid)

    monkeypatch.setattr(ColregMonitor, "update", spy)
    run_batch(scenario, "none", 0.0, np.arange(1), False, make_noise(range(1, 2), 540, "random"), avoidance=False)
    course = np.stack([c for c, _ in seen], axis=1)
    vel = np.stack([v for _, v in seen], axis=1)                   # (타선, 시간, 2)

    trk = scenario_targets(scenario, 1.0, 540)
    vx, vy = vel[..., 0], vel[..., 1]
    dx, dy = np.gradient(trk["x"], axis=1), np.gradient(trk["y"], axis=1)
    moving = trk["valid"] & (trk["sog"] > 2.0) & (np.hypot(dx, dy) > 1.0)
    angle = np.degrees(np.abs(np.arctan2(vx * dy - vy * dx, vx * dx + vy * dy)))
    assert moving.sum() > 500
    assert np.percentile(angle[moving], 95) < 90.0
    # COLREG 판정이 받는 침로도 같은 이동 방향이다(선수 방향이 아니다)
    off = (course - np.degrees(np.arctan2(vx, vy)) + 180.0) % 360.0 - 180.0
    assert np.abs(off[moving]).max() < 1e-6


def test_build_tracks_missing_cog_without_movement_uses_heading():
    rows = _rows_moving_east("440000044", [0, 100], speed=8.0, heading=270.0, cog=None)
    rows[1]["lat"], rows[1]["lon"] = rows[0]["lat"], rows[0]["lon"]
    tr = ais.build_tracks(rows, LAT0, LON0, T0, 100, 1.0)[0]
    assert np.allclose(tr["cog"][tr["valid"]], 270.0)


def test_build_tracks_heading_interpolates_through_north():
    rows = _rows_moving_east("440000040", [0, 10], heading=350.0)
    rows[1]["heading"] = 10.0
    (tr,) = ais.build_tracks(rows, LAT0, LON0, T0, 10, 1.0)
    assert abs(tr["hdg"][5] - 0.0) < 1e-9 or abs(tr["hdg"][5] - 360.0) < 1e-9
    assert abs(tr["hdg"][3] - 356.0) < 1e-9


def test_vessel_without_reports_in_window_is_dropped():
    rows = _rows_moving_east("440000050", [-500, -400]) + _rows_moving_east("440000051", [0, 10])
    tracks = ais.build_tracks(rows, LAT0, LON0, T0, 60, 1.0)
    assert [t["id"] for t in tracks] == ["440000051"]


def test_targets_meta():
    rows = ais.read_ais_csv(NOAA_TEXT)
    tracks = ais.build_tracks(rows, LAT0, LON0, T0, 20, 1.0)
    assert ais.tracks_to_targets_meta(tracks) == [
        {"id": "440000001", "name": "TEST ONE", "source": "ais", "mmsi": "440000001", "length": 120},
        {"id": "440000002", "name": "MMSI 440000002", "source": "ais", "mmsi": "440000002", "length": None},
    ]


def test_sample_csv_matches_generator():
    path = os.path.join(os.path.dirname(ais.__file__), "samples", "busan_approach.csv")
    with open(path, encoding="utf-8", newline="") as f:
        assert f.read() == ais.generate_busan_approach()


def test_sample_loads_with_expected_metadata():
    s = ais.load_sample()
    assert s["origin"] == (35.05, 129.10) and s["t_start"] == T0
    assert s["label"] == "부산항 접근 (가상 AIS 샘플)"
    rows = s["rows"]
    assert rows.skipped == 1                                # 위치 없음(91/181) 한 줄
    assert {r["mmsi"] for r in rows} == {f"44099910{i}" for i in range(1, 6)}
    assert all(r["name"].startswith("SAMPLE ") for r in rows)
    ts = np.array([r["t"] for r in rows]) - T0
    assert ts.min() <= -50 and ts.max() >= 590
    assert s["spoof_target"] == "440999101"
    with pytest.raises(ValueError):
        ais.load_sample("nope")


# 설계값: (MMSI, 역할, 최근접 거리 m, 시각 s)
DESIGN = [
    ("440999101", "headon", 250.0, 330.0),
    ("440999102", "crossing_giveway", 350.0, 200.0),
    ("440999103", "crossing_standon", 400.0, 420.0),
    ("440999104", "overtaking", 300.0, 450.0),
]


def test_sample_encounters_match_design():
    s = ais.load_sample()
    tracks = {tr["id"]: tr for tr in ais.build_tracks(s["rows"], *s["origin"], s["t_start"], 540, 1.0)}
    assert len(tracks) == 5
    t = np.arange(541.0)
    own = np.stack([np.zeros_like(t), -1800.0 + 6.0 * t], axis=1)    # 자선 직진
    for mmsi, role, cpa, tcpa in DESIGN:
        tr = tracks[mmsi]
        d = np.where(tr["valid"], np.hypot(tr["x"] - own[:, 0], tr["y"] - own[:, 1]), np.inf)
        i = int(np.argmin(d))
        assert abs(d[i] - cpa) <= 0.3 * cpa, (role, d[i])
        assert abs(t[i] - tcpa) <= 30.0, (role, t[i])

    # 정면 조우 선박은 자선 좌현을 지나간다
    a = tracks["440999101"]
    assert a["x"][330] < 0 and np.all(np.abs(a["hdg"] - 180.0) < 10.0)
    # 우현 횡단선: 시작 때 우현 선수 쪽에서 서쪽으로 간다
    b = tracks["440999102"]
    assert 0 < math.degrees(math.atan2(b["x"][0] - own[0, 0], b["y"][0] - own[0, 1])) < 60
    assert not b["valid"][400] and b["valid"][320] and b["valid"][500]   # 200 s 보고 공백
    # 좌현 횡단선: 시작 때 좌현 선수 쪽
    c = tracks["440999103"]
    assert -90 < math.degrees(math.atan2(c["x"][0] - own[0, 0], c["y"][0] - own[0, 1])) < 0
    # 추월당하는 느린 선박은 우현 쪽, 묘박선은 멀리
    assert np.all(tracks["440999104"]["x"] > 200)
    e = tracks["440999105"]
    assert np.all(np.hypot(e["x"] - own[:, 0], e["y"] - own[:, 1]) > 1000) and np.all(e["sog"] < 0.5)
    for tr in tracks.values():
        if tr["id"] != "440999102":
            assert tr["valid"].all()


def _moored_rows(gap, drift_per_report=0.0):
    """위도 방향으로 drift_per_report m씩 옮기며 gap초마다 보고하는 배."""
    t = np.arange(6) * gap
    lat, lon = ais.enu_to_latlon(np.zeros(6), np.arange(6) * drift_per_report, LAT0, LON0)
    lines = ["mmsi,timestamp,lat,lon,sog,cog,heading,name"]
    lines += [f"1,{T0 + a},{b:.7f},{c:.7f},0.0,0.0,511,MOORED" for a, b, c in zip(t, lat, lon)]
    return ais.read_ais_csv("\n".join(lines) + "\n")


def test_still_vessel_stays_on_screen_between_sparse_reports():
    tr = ais.build_tracks(_moored_rows(184.0), LAT0, LON0, T0, 900, 1.0)[0]
    assert tr["valid"].all(), "정박선은 3분 간격으로 보고해도 그 자리에 있다"


def test_moving_vessel_still_drops_out_during_a_long_gap():
    tr = ais.build_tracks(_moored_rows(184.0, drift_per_report=500.0), LAT0, LON0, T0, 900, 1.0)[0]
    assert not tr["valid"].all()


def test_sample_selection_stops_the_own_ship_at_the_route_end():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "ais_sample.py")
    spec = importlib.util.spec_from_file_location("ais_sample", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    lat, lon = ais.enu_to_latlon(np.zeros(11), np.full(11, 700.0), LAT0, LON0)      # 항로 끝에서 100 m 더 간 곳
    lines = ["mmsi,timestamp,lat,lon,sog,cog,heading,name"]
    lines += [f"1,{T0 + 60.0 * k},{lat[k]:.7f},{lon[k]:.7f},0.0,0.0,511,PAST END" for k in range(11)]
    rows = ais.read_ais_csv("\n".join(lines) + "\n")
    chart = {"origin": {"lat": LAT0, "lon": LON0}}
    picks = tool.select(rows, chart, "2024-05-01T09:00:00Z", [[0.0, 0.0], [0.0, 600.0]], 500.0, 5, 600.0)
    assert [p["name"] for p in picks] == ["PAST END"]
    assert picks[0]["cpa"] == pytest.approx(100.0, abs=2.0)
