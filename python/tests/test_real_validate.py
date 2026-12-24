"""실측 검증 도구(tools/real_validate.py): 창 자르기, 합성 위조, 오경보와 탐지 집계."""
import importlib.util
import os

import numpy as np
import pytest

from spoofguard import ais

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "real_validate.py")


def _tool():
    spec = importlib.util.spec_from_file_location("real_validate", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _track(n=2000, speed=6.0, hdg=30.0, current=(0.3, -0.1), seed=3):
    """곧게 가는 배: 조류를 받고, GNSS 잡음 1.5 m, 속력계와 자이로에 작은 오차가 있다."""
    rng = np.random.default_rng(seed)
    h = np.radians(hdg)
    v = speed * np.array([np.sin(h), np.cos(h)]) + np.asarray(current)
    p = np.arange(n)[:, None] * v + rng.normal(0.0, 1.5, (n, 2))
    lat, lon = ais.enu_to_latlon(p[:, 0], p[:, 1], 40.5, -73.9)
    return {"t": np.arange(n, dtype=float), "lat": np.asarray(lat), "lon": np.asarray(lon),
            "hdg": np.full(n, hdg + 0.3), "stw": np.full(n, speed * 1.01)}


def test_windows_skip_gaps_and_slow_parts():
    rv = _tool()
    tr = _track()
    tr["stw"][:300] = 0.5          # 처음 300 s는 부두(느림)
    tr["lat"][1500] = np.nan       # 1500 s에 GNSS가 빠짐
    gps, vel, meta = rv.make_windows(tr, length=540, stride=270, min_speed=2.0)
    for m in meta:
        assert m["t0"] >= 300
        assert not (m["t0"] <= 1500 < m["t0"] + 540)
    assert gps.shape[1:] == (540, 2) and vel.shape == gps.shape
    # 창의 겉보기 조류는 넣은 조류(0.32 m/s)와 속력계 눈금 오차를 합친 크기 근처다
    assert all(0.2 < m["current"] < 0.45 for m in meta)


def test_clean_track_has_no_alarm_and_fast_spoof_is_caught():
    rv = _tool()
    gps, vel, meta = rv.make_windows(_track(n=3000), length=540, stride=270)
    res = rv.evaluate(gps, vel, kinds=("rule", "cusum", "fused"), rates=(1.5,))
    for kind in ("rule", "cusum", "fused"):
        e = res["kinds"][kind]
        assert e["falseAlarm"]["k"] == 0
        assert e["detect"][0]["rate"] == 1.0
        assert 0 < e["delayMedian"][0] < 120


def test_spoof_plan_is_paired_and_reproducible():
    rv = _tool()
    a = rv.spoof_plan(5, (0.5, 1.0), seed=7)
    b = rv.spoof_plan(5, (0.5, 1.0), seed=7)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
    assert a[0].min() >= 60 and a[0].max() <= 240


def test_cli_writes_report(tmp_path):
    rv = _tool()
    tr = _track(n=1500)
    path = tmp_path / "track.csv"
    with open(path, "w", encoding="utf-8") as f:
        f.write("t,lat,lon,hdg,stw\n")
        for i in range(tr["t"].size):
            f.write(f"{tr['t'][i]:.0f},{tr['lat'][i]:.8f},{tr['lon'][i]:.8f},{tr['hdg'][i]:.2f},{tr['stw'][i]:.3f}\n")
    rv.main([str(path), "-o", str(tmp_path / "out"), "--rates", "1.0"])
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "## 1. 오경보" in text and "CUSUM" in text


def test_bad_time_column_is_rejected(tmp_path):
    rv = _tool()
    path = tmp_path / "bad.csv"
    path.write_text("t,lat,lon,hdg,stw\n0,40,-73,0,5\n0,40,-73,0,5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        rv.load_track(str(path))


def test_fit_log_recovers_scale_and_offset():
    """속력계가 참 대수 속력을 0.7배 − 0.2 m/s로 읽으면, 맞춘 값은 a = 1/0.7, b = 0.2/0.7이다."""
    rv = _tool()
    n = 3600
    speed = np.where(np.arange(n) < n // 2, 4.0, 7.0)          # 앞 절반 4 m/s, 뒤 절반 7 m/s
    hdg = np.where(np.arange(n) < n // 2, 30.0, 300.0)
    h = np.radians(hdg)
    p = np.cumsum(speed[:, None] * np.stack([np.sin(h), np.cos(h)], axis=1), axis=0)
    lat, lon = ais.enu_to_latlon(p[:, 0], p[:, 1], 50.0, -125.0)
    tr = {"t": np.arange(n, dtype=float), "lat": np.asarray(lat), "lon": np.asarray(lon),
          "hdg": hdg, "stw": 0.7 * speed - 0.2}
    cal = rv.fit_log(tr, np.ones(n, dtype=bool))
    assert abs(cal["a"] - 1 / 0.7) < 0.01 and abs(cal["b"] - 0.2 / 0.7) < 0.02
    assert cal["blocks"] >= 50 and cal["rms"] < 0.05


def test_trailing_scale_uses_only_earlier_blocks():
    """속력계가 0.7배로 읽으면 배율은 1/0.7이다. 앞선 블록이 30개(30분)보다 적은 초는 nan이다."""
    rv = _tool()
    tr = _track(n=4 * 3600, speed=5.0, current=(0.0, 0.0))
    tr["stw"] = 0.7 * np.full(tr["t"].size, 5.0)
    k = rv.trailing_scale(tr, hours=1.0)
    assert np.all(np.isnan(k[:30 * 60]))
    assert np.allclose(k[2 * 3600:], 1 / 0.7, atol=0.01)
    # 창 첫 초의 배율을 창 전체에 쓴다
    gps, vel, meta = rv.make_windows(tr, scale=k)
    assert meta and all(m["t0"] >= 30 * 60 for m in meta)
    assert np.allclose(np.hypot(*vel[0].T), 5.0, atol=0.06)


def test_antenna_offset_fit_and_move():
    """선회 중심보다 25 m 뒤의 안테나: 잰 값은 -25 m이고, 옮긴 위치는 선회 중심의 궤적이다."""
    rv = _tool()
    n = 7200
    t = np.arange(n, dtype=float)
    hdg = 40.0 * np.sin(2 * np.pi * t / 600.0) + 90.0          # 10분 주기로 ±40° 지그재그
    h = np.radians(hdg)
    hmid = np.radians(40.0 * np.sin(2 * np.pi * (t - 0.5) / 600.0) + 90.0)   # t-1 → t 사이의 침로
    ref = np.cumsum(5.0 * np.stack([np.sin(hmid), np.cos(hmid)], axis=1), axis=0)
    ant = ref - 25.0 * np.stack([np.sin(h), np.cos(h)], axis=1)
    lat, lon = ais.enu_to_latlon(ant[:, 0], ant[:, 1], 50.0, -125.0)
    tr = {"t": t, "lat": np.asarray(lat), "lon": np.asarray(lon), "hdg": hdg, "stw": np.full(n, 5.0)}
    a = rv.fit_antenna_offset(tr, np.ones(n, dtype=bool))
    assert abs(a + 25.0) < 1.0
    moved = rv.move_antenna(tr, -25.0)
    x, y = ais.latlon_to_enu(moved["lat"], moved["lon"], 50.0, -125.0)
    assert np.max(np.hypot(np.asarray(x) - ref[:, 0], np.asarray(y) - ref[:, 1])) < 0.5


def _zigzag_track(ahead, n=7200, speed=5.0):
    """10분 주기로 ±40° 지그재그하는 배. 안테나는 선회 중심보다 선수 쪽으로 ahead m(초마다 한 값도 된다)."""
    t = np.arange(n, dtype=float)
    hdg = 40.0 * np.sin(2 * np.pi * t / 600.0) + 90.0
    h = np.radians(hdg)
    hmid = np.radians(40.0 * np.sin(2 * np.pi * (t - 0.5) / 600.0) + 90.0)
    ref = np.cumsum(speed * np.stack([np.sin(hmid), np.cos(hmid)], axis=1), axis=0)
    ant = ref + np.asarray(ahead, dtype=float).reshape(-1, 1) * np.stack([np.sin(h), np.cos(h)], axis=1)
    lat, lon = ais.enu_to_latlon(ant[:, 0], ant[:, 1], 50.0, -125.0)
    return {"t": t, "lat": np.asarray(lat), "lon": np.asarray(lon), "hdg": hdg, "stw": np.full(n, speed)}, ref


def test_past_antenna_offset_uses_only_earlier_data():
    """창 앞 자료만 쓰는 안테나 위치: 자료가 쌓이면 -25 m에 닿고, 뒤의 자료를 바꿔도 앞의 값은 그대로다."""
    rv = _tool()
    tr, _ = _zigzag_track(-25.0)
    a = rv.past_antenna_offset(tr)
    first = int(np.argmax(np.isfinite(a)))
    assert first >= 100 * 10                                # 10 s 표본 100개가 모이기 전에는 값이 없다
    assert abs(a[-1] + 25.0) < 1.0
    cut = 4000
    later = np.where(np.arange(tr["t"].size) < cut, -25.0, 15.0)   # cut부터 안테나가 다른 곳에 있는 자료
    tr2, _ = _zigzag_track(later)
    a2 = rv.past_antenna_offset(tr2)
    assert np.array_equal(a[:cut + 1], a2[:cut + 1], equal_nan=True)
    assert a2[-1] > a[-1] + 5.0                             # 뒤의 자료는 그 뒤의 값에만 들어간다
    a6 = rv.past_antenna_offset(tr2, hours=0.5)            # 직전 30분만 쓰면 바뀐 위치를 따라간다
    assert abs(a6[-1] - 15.0) < 1.5


def test_make_windows_moves_the_antenna_inside_each_window():
    """창 안에서 옮긴 위치는 궤적 전체를 옮긴 뒤 자른 창과 같고, 값이 없는 초에서 시작하는 창은 뺀다."""
    rv = _tool()
    tr, _ = _zigzag_track(-25.0)
    g_old, v_old, m_old = rv.make_windows(rv.move_antenna(tr, -25.0))
    g_new, v_new, m_new = rv.make_windows(tr, ahead=-25.0)
    assert [m["t0"] for m in m_new] == [m["t0"] for m in m_old]
    # move_antenna는 항해 평균 위치의 접평면에서 옮기므로, 창 첫 점의 접평면과 몇 cm 다르다
    assert np.max(np.abs(g_new - g_old)) < 0.1 and np.array_equal(v_new, v_old)
    assert max(abs(a["lat"] - b["lat"]) + abs(a["lon"] - b["lon"]) for a, b in zip(m_new, m_old)) < 1e-6
    ahead = np.where(tr["t"] < 1000, np.nan, -25.0)
    _, _, m_part = rv.make_windows(tr, ahead=ahead)
    assert m_part and min(m["t0"] for m in m_part) >= 1000 and all(m["antenna"] == -25.0 for m in m_part)


def test_sim_windows_capture_detector_inputs():
    """시뮬레이터 실행에서 탐지기 입력을 기록해 창으로 자른다. 가상 시나리오는 실행 하나가 창 하나다."""
    rv = _tool()
    gps, vel, meta = rv.sim_windows(["headon"], 3)
    assert gps.shape == (3, 540, 2) and vel.shape == gps.shape
    assert np.allclose(gps[:, 0], 0.0)                       # 창 첫 점이 원점
    assert np.all(np.abs(np.hypot(*vel[:, 100:].T).T - 6.0) < 0.5)   # 자선 속력 6 m/s 근처
    assert {m["seed"] for m in meta} == {rv.SIM_SEED0, rv.SIM_SEED0 + 1, rv.SIM_SEED0 + 2}
    assert all("curRange" in m and "yawMax" in m for m in meta)
    from spoofguard import sim, detectors
    assert sim._det.Detector is detectors.Detector           # 기록용 클래스를 되돌려 놓았다


def test_block_current_range_sees_a_current_step():
    """조류가 창 가운데에서 0.4 m/s 바뀌면 180 s 블록 변화 범위는 0.4 m/s 근처, 일정하면 0이다."""
    rv = _tool()
    L = 540
    v = np.tile([0.0, 5.0], (L, 1))
    cur = np.where(np.arange(L)[:, None] < 270, [0.0, 0.0], [0.4, 0.0])
    g = np.concatenate([[[0.0, 0.0]], np.cumsum(v[:-1] + cur[:-1], axis=0)])
    assert abs(rv._block_current_range(g, v, 180) - 0.4) < 0.01
    g0 = np.concatenate([[[0.0, 0.0]], np.cumsum(v[:-1], axis=0)])
    assert rv._block_current_range(g0, v, 180) < 1e-9
