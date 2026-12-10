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
