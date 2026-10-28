import numpy as np
import pytest

from spoofguard import detectors, simulate
from spoofguard.calibrate import calibrate, wilson
from spoofguard.sim import RANDOM_PROFILE, make_noise


def _feed(det, offsets, speed=6.0):
    """정북으로 6 m/s 가는 배의 GPS에 offsets(스텝별, 실행별 m, 동쪽)를 더해 넣는다."""
    vel = np.tile([0.0, speed], (det.on.size, 1))
    for i, off in enumerate(offsets):
        gps = np.stack([np.asarray(off, dtype=float), np.full(det.on.size, speed * i)], axis=1)
        det.update(float(i), gps, vel)
    return det


def test_rule_needs_hold_steps_above_threshold():
    det = detectors.Detector(2, "rule", True, rule_threshold=20.0)
    offs = [[0.0, 0.0]] * 10 + [[100.0, 100.0]] * 3 + [[0.0, 0.0]] * 5   # 3스텝 튐: 경보 안 남
    _feed(det, offs)
    assert np.isnan(det.alarm_t).all()
    assert det.rule_stat_max.max() < 20.0
    det = _feed(detectors.Detector(1, "rule", True, rule_threshold=20.0), [[0.0]] * 10 + [[100.0]] * 8)
    assert det.alarm_t[0] == 14.0                                          # 10~14스텝, 5번째에 경보


def test_cusum_catches_slow_drift_that_the_rule_misses():
    drift = [[0.4 * max(0, i - 80)] for i in range(400)]                   # 80 s부터 0.4 m/s
    rule = _feed(detectors.Detector(1, "rule", True, rule_threshold=40.0), drift)
    cus = _feed(detectors.Detector(1, "cusum", True, cusum_h=30.0), drift)
    assert np.isnan(rule.alarm_t[0])
    assert 80 < cus.alarm_t[0] < 400


def test_fused_alarms_when_either_part_does():
    drift = [[0.4 * max(0, i - 80)] for i in range(400)]
    fused = _feed(detectors.Detector(1, "fused", True, rule_threshold=40.0, cusum_h=30.0), drift)
    cus = _feed(detectors.Detector(1, "cusum", True, cusum_h=30.0), drift)
    assert fused.alarm_t[0] == cus.alarm_t[0]
    jump = [[0.0]] * 100 + [[200.0]] * 20
    fused = _feed(detectors.Detector(1, "fused", True, rule_threshold=40.0, cusum_h=1e9), jump)
    assert fused.alarm_t[0] == 104.0


def test_detector_off_records_would_be_alarm_only():
    det = _feed(detectors.Detector(1, "rule", False, rule_threshold=20.0), [[0.0]] * 10 + [[100.0]] * 8)
    assert np.isnan(det.alarm_t[0]) and det.exceed_t[0] == 14.0
    assert not det.alarmed[0]


def test_random_profile_varies_disturbance_and_spoof():
    noise = make_noise(range(1, 21), 540, "random")
    lo, hi = RANDOM_PROFILE["spoof_t0"]
    assert ((noise["spoof_t0"] >= lo) & (noise["spoof_t0"] <= hi)).all()
    assert len({round(float(v), 3) for v in noise["spoof_ang"]}) == 20
    labels = {m["label"] for marks in noise["natural"] for m in marks}
    assert {"조류 변화", "GPS 튐"} <= labels
    again = make_noise(range(1, 21), 540, "random")
    assert np.array_equal(noise["gps"], again["gps"])


def test_simulate_records_detector_scores():
    log = simulate("headon", "drift", 1.5, 3, detector="cusum", profile="random")
    assert log["meta"]["detector"]["type"] == "cusum" and log["meta"]["profile"] == "random"
    det = log["runs"]["on"]["frames"][300]["det"]
    assert set(det["parts"]) == {"rule", "cusum"} and det["score"] == det["parts"]["cusum"]
    with pytest.raises(ValueError):
        simulate("headon", detector="svm")


def test_calibration_meets_budget_and_orders_thresholds():
    loose = calibrate(budget=0.2, seeds=80, validation_seeds=80)
    tight = calibrate(budget=0.05, seeds=80, validation_seeds=80)
    assert tight["rule"]["threshold"] >= loose["rule"]["threshold"]
    assert tight["cusum"]["h"] >= loose["cusum"]["h"]
    for kind in ("rule", "cusum", "fused"):
        assert tight["validation"][kind]["ci95"][0] <= 0.1


def test_wilson_interval():
    lo, hi = wilson(0, 40)
    assert lo == 0.0 and 0.08 < hi < 0.1
