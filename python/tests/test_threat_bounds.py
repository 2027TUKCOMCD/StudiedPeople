import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import threat_bounds as tb  # noqa: E402


def test_step_response_peak_and_area():
    t = np.arange(0, 20001.0)
    s = tb.step_response(t)
    assert s[0] == 0.0
    assert s.max() == pytest.approx(0.699, abs=0.002)
    assert 105 <= t[np.argmax(s)] <= 110
    assert np.trapezoid(s, t) == pytest.approx(tb.TAU_S, abs=1.0)
    assert tb.step_response(-5.0) == 0.0


def test_ramp_response_is_integral_of_step():
    t = np.arange(0, 1000.0)
    r = tb.ramp_response(t)
    assert np.allclose(np.diff(r), tb.step_response(t[:-1] + 0.5), atol=1e-3)
    assert tb.ramp_response(1e6) == pytest.approx(tb.TAU_S)


def test_formula_matches_detector_code():
    h = float(tb.detectors.PARAMS["cusum"]["h"])
    for v in (0.5, 1.0):
        fd, _ = tb.formula_delay("step", v, h)
        assert abs(fd - tb.code_delay("cusum", "step", v, 150.0, 540)) <= 2
    # 가속이 δ / τs 아래면 잡음 없을 때 경보가 없다
    assert tb.formula_delay("ramp", 4e-4, h, length=2400, cap=None)[0] is None
    assert tb.code_delay("cusum", "ramp", 4e-4, 150.0, 2400, cap=None) is None


def test_min_step_between_detect_and_miss():
    h = float(tb.detectors.PARAMS["cusum"]["h"])
    v = tb.min_step(h)
    assert tb.DELTA / 0.7 < v < 0.5
    assert tb.formula_delay("step", v * 1.02, h, start=0.0, length=3000, cap=None)[0] is not None
    assert tb.formula_delay("step", v * 0.98, h, start=0.0, length=3000, cap=None)[0] is None


def test_persistent_change_measures_spoof_rate():
    gps, vel = tb.clean_inputs(540)
    assert tb.persistent_change(gps, vel).max() < 1e-9
    mag = tb.offsets("step", 0.5, np.arange(540) - 270.0, cap=None)
    spoofed = gps + mag[None, :, None] * np.array([1.0, 0.0])
    assert tb.persistent_change(spoofed, vel)[0] == pytest.approx(0.5, abs=1e-9)
    # 몇 초짜리 GNSS 튐은 중앙값으로 걸러진다
    glitch = gps.copy()
    glitch[0, 268:274, 0] += 40.0
    assert tb.persistent_change(glitch, vel)[0] < 0.01
    with pytest.raises(ValueError):
        tb.persistent_change(gps[:, :300], vel[:, :300])


def test_long_block_rows_separate_the_stop_from_the_drift():
    """긴 구간 지표는 창 앞쪽에서 시작한 위조를 멈춤이 있을 때만 크게 잰다. 가운데서 시작하면 멈춤 없이도 잰다."""
    gps, vel = tb.clean_inputs(1800)
    gps, vel = np.repeat(gps, 3, axis=0), np.repeat(vel, 3, axis=0)
    shapes = [("step", 0.3)]
    ang = np.full((3, 1), math.pi / 2)                  # 동쪽
    early = np.array([[100.0], [150.0], [200.0]])
    mid = np.array([[800.0], [900.0], [1000.0]])
    stop = tb.long_block_rows(gps, vel, shapes, early, ang, 300.0, 600, 0.2)[0]
    free = tb.long_block_rows(gps, vel, shapes, early, ang, None, 600, 0.2)[0]
    centre = tb.long_block_rows(gps, vel, shapes, mid, ang, None, 600, 0.2)[0]
    assert stop["stopInside"] == 1.0 and stop["median"] == pytest.approx(0.3, abs=1e-6)
    assert free["stopInside"] == 0.0 and free["median"] < 0.1 and free["detect"]["rate"] == 0.0
    assert centre["median"] == pytest.approx(0.3, abs=1e-6) and centre["detect"]["rate"] == 1.0


def test_exclusive_outcomes_give_each_window_one_result():
    """창마다 결과는 하나다. 범주의 합은 창 수이고, 옛 두 비율(탐지, 경보 전 상한)은 범주의 합으로 다시 나온다."""
    alarm = np.array([np.nan, np.nan, 50.0, 150.0, 400.0, 500.0, 600.0, 100.0])
    start = np.full(8, 100.0)
    cap_idx = np.array([400, -1, 400, 400, 400, 400, -1, 400])
    o = tb.exclusive_outcomes(alarm, start, cap_idx)
    assert [o[k] for k in tb.OUTCOMES] == [1, 3, 1, 1, 1, 1]      # 시작 전, 상한 전(창 끝 전 포함), 그 초, 뒤, 없이 상한, 없이 창 끝
    assert sum(o[k] for k in tb.OUTCOMES) == o["n"] == 8
    assert o["capInside"] == 6 and o["preOnsetCap"] == 1
    hit = alarm >= start                                          # 옛 정의: 시작 뒤 첫 경보
    free = (cap_idx >= 0) & (~hit | (alarm >= cap_idx))           # 옛 정의: 그 전에 경보 없이 상한
    assert o["beforeCap"] + o["atCap"] + o["afterCap"] == int(hit.sum())
    assert o["preOnsetCap"] + o["atCap"] + o["afterCap"] + o["noAlarmCap"] == int(free.sum())


def test_evaluate_shapes_outcomes_match_detect_and_cap_free():
    """깨끗한 직선 항적: 0.5 m/s는 상한 전에 잡고, 2×10⁻⁴ m/s² 가속은 30분 안에 상한에 못 닿고 경보도 없다."""
    gps, vel = tb.clean_inputs(1800)
    gps, vel = np.repeat(gps, 4, axis=0), np.repeat(vel, 4, axis=0)
    params = tb.detectors.params_for(None, profile="random")
    res, mag, start = tb.evaluate_shapes(gps, vel, ["cusum"], [("step", 0.5), ("ramp", 2e-4)], params)
    step, ramp = res["cusum"]["shapes"]
    for row in (step, ramp):
        o = row["outcome"]
        assert sum(o[k] for k in tb.OUTCOMES) == o["n"] == 4
        assert o["beforeCap"] + o["atCap"] + o["afterCap"] == row["detect"]["k"]
        assert o["preOnsetCap"] + o["atCap"] + o["afterCap"] + o["noAlarmCap"] == row["capFree"]["k"]
    assert step["outcome"]["beforeCap"] == 4 and step["outcome"]["capInside"] == 4
    assert ramp["outcome"]["noAlarmOpen"] == 4 and ramp["outcome"]["capInside"] == 0


def test_offsets_cap():
    tau = np.array([-10.0, 0.0, 100.0, 1000.0])
    assert tb.offsets("step", 1.0, tau).tolist() == [0.0, 0.0, 100.0, 300.0]
    assert tb.offsets("ramp", 1e-3, tau).tolist() == [0.0, 0.0, 5.0, 300.0]


def test_mimicry_bound_quantile():
    x = np.linspace(0.0, 1.0, 1001)
    assert tb.mimicry_bound(x, 0.09, 0.9) == pytest.approx(0.9)
    assert tb.mimicry_bound(x, 0.95, 0.9) == 0.0
    assert tb.mimicry_bound(x, 0.0, 0.9) == pytest.approx(1.0)
