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


def test_offsets_cap():
    tau = np.array([-10.0, 0.0, 100.0, 1000.0])
    assert tb.offsets("step", 1.0, tau).tolist() == [0.0, 0.0, 100.0, 300.0]
    assert tb.offsets("ramp", 1e-3, tau).tolist() == [0.0, 0.0, 5.0, 300.0]


def test_mimicry_bound_quantile():
    x = np.linspace(0.0, 1.0, 1001)
    assert tb.mimicry_bound(x, 0.09, 0.9) == pytest.approx(0.9)
    assert tb.mimicry_bound(x, 0.95, 0.9) == 0.0
    assert tb.mimicry_bound(x, 0.0, 0.9) == pytest.approx(1.0)
