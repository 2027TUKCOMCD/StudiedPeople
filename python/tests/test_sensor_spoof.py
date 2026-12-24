"""자이로와 속력계 위조(sensor_spoof.py): 계산, 설정 검사, 시뮬레이터와 로그, 실험 집계."""
import csv
import json
import math

import numpy as np
import pytest

from spoofguard import attacks, experiments as ex, logio, sensor_spoof as ss, sim
from spoofguard.sim import DT, make_noise, run_batch, run_steps, simulate

GYRO_JUMP = {"gyro": {"mode": "jump", "start": 120, "offset": 10}}
SPEED_JUMP = {"speed": {"mode": "jump", "start": 120, "scale": 0.1}}
BOTH = {"gyro": {"mode": "drift", "start": 150, "offset": -10, "rate": 0.05},
        "speed": {"mode": "jump", "start": 120, "scale": 0.1}}


# ---------------------------------------------------------------- 계산과 설정 검사

def test_jump_and_drift_shapes():
    jump = ss.normalize(GYRO_JUMP)["gyro"]
    assert [float(ss.amount("gyro", jump, t, 0.0)) for t in (119, 120, 500)] == [0.0, 10.0, 10.0]
    drift = ss.normalize(BOTH)["gyro"]
    got = [float(ss.amount("gyro", drift, t, 0.0)) for t in (149, 150, 170, 350, 500)]
    assert got == pytest.approx([0.0, 0.0, -1.0, -10.0, -10.0])


def test_apply_changes_only_the_listed_sensor():
    hdg, spd = np.array([90.0, 90.0]), np.array([6.0, 6.0])
    h, u = ss.apply(ss.normalize(GYRO_JUMP), 200.0, np.zeros(2), hdg, spd)
    assert h.tolist() == [100.0, 100.0] and u.tolist() == [6.0, 6.0]
    h, u = ss.apply(ss.normalize(SPEED_JUMP), 200.0, np.zeros(2), hdg, spd)
    assert h.tolist() == [90.0, 90.0] and u == pytest.approx([6.6, 6.6])


def test_missing_start_uses_the_start_of_each_run():
    spec = ss.normalize({"gyro": {"mode": "jump", "offset": 5}})
    assert ss.amount("gyro", spec["gyro"], 100.0, np.array([90.0, 110.0])).tolist() == [5.0, 0.0]
    assert ss.first_start(spec, np.array([90.0, 110.0])).tolist() == [90.0, 110.0]
    assert ss.first_start(ss.normalize(BOTH), np.array([90.0, 110.0])).tolist() == [120.0, 120.0]


def test_off_is_none():
    assert ss.normalize(None) is None


@pytest.mark.parametrize("spec, text", [
    ({}, "하나 이상"),
    ([], "하나 이상"),
    ({"radar": {"mode": "jump", "offset": 1}}, "알 수 없는 센서"),
    ({"gyro": 10}, "객체"),
    ({"gyro": {"mode": "jump", "offset": 10, "size": 1}}, "알 수 없는 키"),
    ({"gyro": {"mode": "jump", "scale": 0.1}}, "알 수 없는 키"),
    ({"gyro": {"offset": 10}}, "mode"),
    ({"gyro": {"mode": ["jump"], "offset": 10}}, "mode"),
    ({"gyro": {"mode": "jump"}}, "offset"),
    ({"gyro": {"mode": "jump", "offset": 0}}, "offset"),
    ({"gyro": {"mode": "jump", "offset": 181}}, "offset"),
    ({"gyro": {"mode": "jump", "offset": True}}, "offset"),
    ({"gyro": {"mode": "jump", "offset": math.nan}}, "offset"),
    ({"speed": {"mode": "jump", "scale": -1.5}}, "scale"),
    ({"gyro": {"mode": "jump", "offset": 10, "start": -1}}, "start"),
    ({"gyro": {"mode": "jump", "offset": 10, "start": "120"}}, "start"),
    ({"gyro": {"mode": "jump", "offset": 10, "start": 540}}, "실행 길이"),
    ({"gyro": {"mode": "drift", "offset": 10}}, "rate"),
    ({"gyro": {"mode": "drift", "offset": 10, "rate": 0}}, "rate"),
    ({"gyro": {"mode": "jump", "offset": 10, "rate": 0.1}}, "rate"),
])
def test_bad_settings_are_refused_everywhere(spec, text):
    """run_batch, simulate, 실험 설정이 모두 실행 전에 같은 이유로 막는다."""
    with pytest.raises(ValueError, match=text):
        ss.normalize(spec, duration=540)
    with pytest.raises(ValueError, match=text):
        simulate("headon", "none", 0.0, 3, sensor_spoof=spec)
    with pytest.raises(ex.ConfigError, match=text):
        ex.validate_config(_config(sensor_spoof=spec))


def test_explanations_cover_every_sensor():
    assert set(attacks.SENSOR_TYPES) == set(ss.SENSORS)
    assert all(set(v) == {"vector", "how", "effect", "clue"} for v in attacks.SENSOR_TYPES.values())


# ---------------------------------------------------------------- 시뮬레이터

def _run(spoof_type="none", spec=None, detector_on=False, profile="fixed", seeds=(3, 4), **kw):
    noise = make_noise(seeds, run_steps("headon"), profile)
    return run_batch("headon", spoof_type, 1.5, np.arange(len(seeds)), detector_on, noise, record=True,
                     sensor_spoof=spec, **kw)


@pytest.mark.parametrize("profile", ["fixed", "random", "channel"])
def test_off_gives_exactly_the_same_log(profile):
    args = ("headon", "drift", 1.5, 3, None, True, "fused", profile)
    assert simulate(*args) == simulate(*args, sensor_spoof=None)
    assert "sensorSpoof" not in simulate(*args)["meta"]


@pytest.mark.parametrize("spec", [GYRO_JUMP, SPEED_JUMP, BOTH])
def test_only_measurements_change(spec):
    """탐지기를 끄고 GPS가 멀쩡하면 배는 GPS만 보고 간다. 센서를 위조해도 실제 방향, 속력, 위치는 그대로다."""
    a, b = _run()["frames"], _run(spec=spec)["frames"]
    for key in ("own", "hdg", "sog", "gps"):
        assert np.array_equal(a[key], b[key]), key
    assert not np.array_equal(a["est"], b["est"])


def test_nothing_changes_before_the_start():
    a, b = _run()["frames"], _run(spec=BOTH)["frames"]
    n = int(120 / DT)
    assert np.array_equal(a["est"][:n], b["est"][:n]) and np.array_equal(a["residual"][:n], b["residual"][:n])
    assert not np.array_equal(a["est"][n], b["est"][n])       # 시작 시각의 추측항법부터 위조된 값을 쓴다


def test_measured_velocity_carries_the_offset(monkeypatch):
    """탐지기에 들어가는 vel_meas의 방향과 크기가 정한 만큼 바뀐다."""
    from spoofguard import detectors

    seen = []
    orig = detectors.Detector.update

    def spy(self, t, gps, vel_meas):
        seen.append((t, vel_meas.copy()))
        return orig(self, t, gps, vel_meas)

    monkeypatch.setattr(detectors.Detector, "update", spy)
    _run()
    clean = dict(seen)
    seen.clear()
    _run(spec={"gyro": GYRO_JUMP["gyro"], "speed": SPEED_JUMP["speed"]})
    spoofed = dict(seen)
    assert np.array_equal(clean[119.0], spoofed[119.0])
    for t in (120.0, 300.0):
        hdg = [np.degrees(np.arctan2(v[t][:, 0], v[t][:, 1])) for v in (clean, spoofed)]
        assert (hdg[1] - hdg[0] + 180) % 360 - 180 == pytest.approx([10.0, 10.0])
        assert np.hypot(*spoofed[t].T) / np.hypot(*clean[t].T) == pytest.approx([1.1, 1.1])


def test_can_be_combined_with_gps_spoof():
    gps = _run("drift")
    both = _run("drift", GYRO_JUMP)
    assert np.array_equal(gps["frames"]["gps"], both["frames"]["gps"])          # GPS 위조는 그대로
    assert not np.array_equal(gps["frames"]["est"], both["frames"]["est"])
    assert gps["spoof_start"].tolist() == both["spoof_start"].tolist() == [100.0, 100.0]
    assert np.isnan(gps["sensor_spoof_start"]).all() and both["sensor_spoof_start"].tolist() == [120.0, 120.0]


def test_default_start_follows_the_seed_in_random_profile():
    noise = make_noise((3, 4), run_steps("headon"), "random")
    r = _run(spec={"gyro": {"mode": "jump", "offset": 10}}, profile="random")
    assert np.isnan(r["spoof_start"]).all()
    assert r["sensor_spoof_start"].tolist() == noise["spoof_t0"].tolist()


def test_stat_split_uses_the_earlier_start():
    """센서만 위조해도 통계를 위조 시작 앞뒤로 나눈다."""
    r = _run(spec=GYRO_JUMP, stat_split=True)
    clean = _run(spec=None, stat_split=True)
    assert (r["stat_post"]["cusum"] > r["stat_pre"]["cusum"]).all()
    assert (clean["stat_post"]["cusum"] == 0).all()           # 위조가 없으면 나누지 않는다


def test_matched_spoof_hides_from_the_detector():
    """GPS를 옆으로 미는 속도에 자이로와 속력계를 맞추면 GPS만 위조할 때보다 경보가 훨씬 늦다."""
    v, u = 1.5, sim.OWN_SPEED
    spec = {"gyro": {"mode": "jump", "offset": math.degrees(math.atan2(v, u))},
            "speed": {"mode": "jump", "scale": math.hypot(v, u) / u - 1}}
    seeds = tuple(range(1001, 1021))
    gps = _run("drift", detector_on=True, seeds=seeds, avoidance=True)
    matched = _run("drift", spec, detector_on=True, seeds=seeds, avoidance=True)
    assert np.median(matched["alarm_t"]) > np.median(gps["alarm_t"]) + 100


# ---------------------------------------------------------------- 로그

@pytest.mark.parametrize("spoof_type, spec", [("none", GYRO_JUMP), ("none", SPEED_JUMP), ("drift", BOTH)])
def test_log_passes_validation_and_keeps_the_setting(spoof_type, spec):
    log = json.loads(json.dumps(simulate("headon", spoof_type, 1.5, 3, sensor_spoof=spec)))
    assert logio.validate(log) == []
    assert set(log["meta"]["sensorSpoof"]) == set(spec)
    for k, one in spec.items():
        assert log["meta"]["sensorSpoof"][k] == one
    assert log["meta"]["spoof"]["type"] == spoof_type


def test_log_fills_in_the_default_start():
    log = simulate("headon", "none", 0.0, 3, sensor_spoof={"gyro": {"mode": "jump", "offset": 10}})
    assert log["meta"]["sensorSpoof"]["gyro"]["start"] == 100.0 and log["meta"]["spoof"]["start"] is None


# ---------------------------------------------------------------- 실험

def _config(**kw):
    return {"name": "sensor", "scenarios": ["headon"], "spoof_types": ["drift", "none"], "rates": [1.5],
            "seeds": {"start": 1, "count": 4}, "avoidance": [False], "detector": [False, True], **kw}


def _rows(outdir):
    with open(outdir / "runs.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_sensor_only_alarm_counts_as_detection(tmp_path):
    """GPS 위조가 없어도(none) 센서를 위조했으면, 시작 뒤의 경보는 오경보가 아니라 탐지다."""
    cfg = _config(sensor_spoof=GYRO_JUMP)
    summary = ex.run_experiment(cfg, str(tmp_path / "a"), quiet=True)
    rows = [r for r in _rows(tmp_path / "a") if r["spoof_type"] == "none" and r["detector"] == "1"]
    assert len(rows) == 4
    for r in rows:
        assert float(r["alarm_t"]) >= 120 and r["detected"] == "1" and r["false_alarm"] == "0"
        assert float(r["detect_delay"]) == pytest.approx(float(r["alarm_t"]) - 120)
    cond = next(c for c in summary["conditions"] if c["spoof_type"] == "none" and c["detector"])
    assert cond["detection_rate"] == 1.0 and cond["spoof_label"] == "센서 위조만"
    assert summary["findings"]["false_alarm"][0]["basis"] == "pre_spoof"
    assert summary["definitions"]["sensor_spoof"] == ex.validate_config(cfg)["sensor_spoof"]
    report = (tmp_path / "a" / "report.md").read_text(encoding="utf-8")
    assert "자이로 +10도(120 s부터 한 번에)" in report and "센서 위조만" in report

    # 같은 설정을 다시 돌리면 결과가 같다
    ex.run_experiment(cfg, str(tmp_path / "b"), quiet=True)
    assert _rows(tmp_path / "a") == _rows(tmp_path / "b")


def test_experiment_starts_counting_from_the_earlier_spoof(tmp_path):
    cfg = _config(spoof_types=["drift"], sensor_spoof={"gyro": {"mode": "jump", "start": 60, "offset": 10}})
    ex.run_experiment(cfg, str(tmp_path), quiet=True)
    on = [r for r in _rows(tmp_path) if r["detector"] == "1"]
    assert all(float(r["detect_delay"]) == pytest.approx(float(r["alarm_t"]) - 60) for r in on)


def test_experiment_without_sensor_spoof_keeps_its_settings(tmp_path):
    """null은 끈 것과 같고, 정리된 설정에 새 키가 생기지 않는다."""
    ex.run_experiment(_config(), str(tmp_path / "a"), quiet=True)
    ex.run_experiment(_config(sensor_spoof=None), str(tmp_path / "b"), quiet=True)
    assert _rows(tmp_path / "a") == _rows(tmp_path / "b")
    assert "sensor_spoof" not in ex.validate_config(_config(sensor_spoof=None))
