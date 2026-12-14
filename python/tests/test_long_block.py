"""tools/long_block.py: 긴 구간 지표를 초마다 셈하는 법, 다른 항해로 정하는 임계값, 결과 분류."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import long_block as lb  # noqa: E402
import threat_bounds as tb  # noqa: E402


def _windows(n, length, seed=0, speed=6.0, sigma=0.002):
    """곧게 가는 배에 천천히 바뀌는 조류와 GNSS 잡음을 얹은 창."""
    rng = np.random.default_rng(seed)
    vel = np.zeros((n, length, 2))
    vel[..., 1] = speed
    cur = np.cumsum(rng.normal(0.0, sigma, size=(n, length, 2)), axis=1)
    gps = np.cumsum(vel + cur, axis=1) - (vel + cur) + rng.normal(0.0, 1.0, size=(n, length, 2))
    return gps, vel


def test_online_series_uses_only_past_data():
    gps, vel = _windows(3, 900)
    block, t = 120, 600
    full = lb.online_series(tb.smoothed_residual(gps, vel), block, 900)
    changed = gps.copy()
    changed[:, t + 1:] += 500.0                                  # t초 뒤의 자료만 바꾼다
    part = lb.online_series(tb.smoothed_residual(changed, vel), block, 900)
    assert np.isnan(full[:, :2 * block + 2 * tb.SMOOTH]).all()   # 구간 둘과 다듬는 폭이 차기 전에는 값이 없다
    assert not np.isnan(full[:, 2 * block + 2 * tb.SMOOTH:]).any()
    np.testing.assert_allclose(part[:, :t + 1], full[:, :t + 1], equal_nan=True)
    assert not np.allclose(part[:, t + 1:], full[:, t + 1:])


def test_online_series_peak_matches_persistent_change():
    gps, vel = _windows(4, 900, seed=1)
    series = lb.online_series(tb.smoothed_residual(gps, vel), 180, 900)
    np.testing.assert_allclose(np.nanmax(series, axis=1), tb.persistent_change(gps, vel, 180))


def test_first_alarm_takes_window_thresholds_and_skips_early_seconds():
    series = np.array([[np.nan, 0.5, 0.1, 0.4, 0.2], [np.nan, 0.1, 0.1, 0.1, 0.1], [0.9, 0.1, 0.3, 0.1, 0.1]])
    np.testing.assert_array_equal(lb.first_alarm(series, 0.3), [1.0, np.nan, 0.0])
    np.testing.assert_array_equal(lb.first_alarm(series, 0.3, t0=2), [3.0, np.nan, np.nan])     # 넘어야 경보다(같으면 아님)
    np.testing.assert_array_equal(lb.first_alarm(series, [0.45, 0.05, 0.95]), [1.0, 1.0, np.nan])


def test_lovo_thresholds_leave_the_own_voyage_out():
    peak = np.array([1.0, 2.0, 3.0, 10.0, 20.0, 30.0])
    voy = np.array(["a", "a", "a", "b", "b", "b"])
    thr = lb.lovo_thresholds(peak, voy, 0.5)
    assert thr == {"a": 20.0, "b": 2.0}                          # a의 임계값은 b의 창에서만 나온다


def test_cap_index_is_the_first_second_at_the_cap():
    start = np.array([100.0, 100.0])
    np.testing.assert_array_equal(lb.cap_index("step", 0.5, start, 900), [700, 700])     # 300 m / 0.5 m/s = 600 s
    np.testing.assert_array_equal(lb.cap_index("step", 0.1, start, 900), [-1, -1])       # 창 안에서 못 닿는다
    np.testing.assert_array_equal(lb.cap_index("ramp", 6e-3, start, 900), [417, 417])    # sqrt(2 × 300 / 0.006) = 316.2 s


def test_outcome_counts_alarms_during_the_drag_only():
    start = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
    cap = np.array([700, 700, 700, 700, -1])
    alarm = np.array([50.0, 300.0, 700.0, np.nan, 800.0])       # 시작 전, 끄는 동안, 상한에 닿은 초, 없음, 끄는 동안
    mag = np.tile(np.arange(900.0), (5, 1))
    out, hit = lb.outcome(alarm, start, cap, mag)
    np.testing.assert_array_equal(hit, [False, True, False, False, True])
    assert [out[k] for k in tb.OUTCOMES] == [1, 2, 1, 0, 1, 0]
    assert out["delayMedian"] == 450.0 and out["errorMedian"] == 550.0


def test_model_delay_follows_the_block_formula():
    # 잡음이 없으면 뒤 구간의 평균 속도가 v × (지난 시간) / 구간이다. thr를 넘는 때는 구간 × thr / v 뒤이고, 다듬는 폭만큼 늦다.
    d = lb.model_delay("step", 0.5, 0.3, 600, length=3000, start=1500)
    assert d == pytest.approx(600 * 0.3 / 0.5 + tb.SMOOTH, abs=2)
    assert lb.model_delay("step", 0.25, 0.3, 600, length=3000, start=1500) is None      # 임계값보다 느리면 넘지 못한다
    # 가속 위조는 이웃한 구간의 평균 속도 차가 a × 구간에서 멈춘다
    assert lb.model_delay("ramp", 4e-4, 0.3, 600, length=5400, start=1500) is None
    assert lb.model_delay("ramp", 1e-3, 0.3, 600, length=5400, start=1500) is not None


def test_cusum_series_gives_the_detector_alarm_time():
    from spoofguard import detectors
    import real_validate as rv
    gps, vel = _windows(6, 700, seed=3, sigma=0.004)
    mag = tb.offsets("step", 1.0, np.arange(700) - 200.0, None)
    gps = gps + mag[None, :, None] * np.array([1.0, 0.0])
    params = detectors.params_for(None, profile="random")
    h = float(detectors.thresholds_for("cusum", params=params)[1])
    at = lb.first_alarm(lb.cusum_series(gps, vel, params), h)
    code = rv.run_detectors(gps, vel, np.array(["cusum"] * 6, dtype=object), params)["alarm_t"]
    np.testing.assert_array_equal(at, code)
    assert not np.isnan(at).any()


def test_run_reports_consistent_counts():
    n, length = 12, lb.EVAL0 + 900
    gps, vel = _windows(n, length, seed=5)
    voy = np.array(["a"] * 4 + ["b"] * 4 + ["c"] * 4)
    t0 = np.arange(n) * 7200.0
    shapes = (("step", 1.0), ("ramp", 1e-4))
    res = lb.run(None, b=50, length=length, shapes=shapes, windows=(gps, vel, voy, t0))
    assert res["windows"] == n and res["voyages"] == {"a": 4, "b": 4, "c": 4}
    assert res["calibration"]["cusumSeriesMatchesDetector"] is True
    assert set(res["calibration"]["monitors"]) == {"long300", "long600", "long900", "cusumSim", "cusum", "union"}
    for row in res["shapes"]:
        for variant in ("stop", "noStop"):
            for o in row[variant].values():
                assert sum(o[k] for k in tb.OUTCOMES) == n
        for key in row["stop"]:        # 300 m 전의 경보는 멈춤과 상관없다
            assert row["stop"][key]["beforeCap"] == row["noStop"][key]["beforeCap"]
            assert row["stop"][key]["preOnset"] == row["noStop"][key]["preOnset"]
    fast = res["shapes"][0]["stop"]
    assert fast["long300"]["beforeCap"] >= n - fast["long300"]["preOnset"] - 1          # 1 m/s는 끄는 동안 잡힌다
    ob = res["calibration"]["onboard"]                 # 배 위 규칙: 지난 창이 모자라 모두 다른 항해 값을 쓴다
    assert ob["fallback"] == 1.0
    assert set(ob["rules"]) == set(lb.ONBOARD_RULES) and "trailSplit" in ob["rules"]
    for key in ("long600", "cusum"):
        assert ob["rules"]["trail"][key]["k"] == ob["rules"]["lovo"][key]["k"] and ob["rules"]["aci"][key]["n"] == n
        for row in res["shapes"]:
            assert row["onboard"]["trail"][key]["beforeCap"] == row["onboard"]["lovo"][key]["beforeCap"]
    assert res["shapes"][0]["onboard"]["lovo"]["long600"]["beforeCap"] == res["shapes"][0]["stop"]["long600"]["beforeCap"]
    md = lb.report_md(res)
    assert "지표 600 s" in md and "배 위 규칙" in md
