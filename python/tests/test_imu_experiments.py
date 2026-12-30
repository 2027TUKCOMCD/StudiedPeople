"""#44 기능 3: 설정, 선택형 기록, 레거시 호환."""
import copy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from spoofguard import sim, logio
from spoofguard.experiments import ConfigError, run_experiment, validate_config


def _cfg():
    return dict(name="imu_test", scenarios=["headon"], spoof_types=["none", "jump"],
                seeds=[1001], detector=[False], avoidance=[False])


def _reject(value):
    try:
        validate_config(dict(_cfg(), imu=value))
    except ConfigError:
        return
    raise AssertionError(f"invalid IMU config accepted: {value!r}")


def test_imu_defaults_and_invalid_config():
    clean = validate_config(_cfg())
    assert clean == validate_config(dict(_cfg(), imu={"enabled": False}))
    cfg = validate_config(dict(_cfg(), imu={"enabled": True}))
    assert cfg["imu"] == {"enabled": True, "window_s": 30., "noise_std": sim.IMU_NOISE_STD,
                          "bias_max": sim.IMU_BIAS_MAX}
    assert cfg["imu_baseline_seeds"] == list(range(1, 501))
    for w in range(10, 31):
        assert validate_config(dict(_cfg(), imu={"enabled": True, "window_s": w}))["imu"]["window_s"] == w
    for v in (None, True, {"enabled": "yes"}, {"enabled": True, "window_s": 30.5},
              {"enabled": True, "noise_std": -1}, {"enabled": True, "bias_max": float("nan")},
              {"enabled": True, "unknown": 1}, {"enabled": True, "window_s": 31},
              {"enabled": True, "baseline_seeds": {"start": 1, "count": 10**12}},
              {"enabled": True, "baseline_seeds": [1001]}):
        _reject(v)
    for override in ({}, {"baseline_seeds": [1, 2]}):
        cfg = dict(_cfg(), seeds=[1], imu={"enabled": True, **override})
        try:
            validate_config(cfg)
        except ConfigError:
            pass
        else:
            raise AssertionError("평가 시드와 정상 보정 시드 중복 허용")


def test_imu_records_without_full_replay():
    n = sim.run_steps("headon")
    noise = sim.make_noise([3], n, imu={"enabled": True})
    a = sim.run_batch("headon", "jump", 1.5, [0], [False], noise, record=False)
    b = sim.run_batch("headon", "jump", 1.5, [0], [False], noise, record=True)
    assert "frames" not in a
    for k, v in a["imu_series"].items():
        np.testing.assert_array_equal(v, b["frames"][k])
    old = sim.run_batch("headon", "jump", 1.5, [0], [False], sim.make_noise([3], n))
    assert set(old) == set(a) - {"imu_series"}
    for k, v in old.items():
        np.testing.assert_array_equal(v, a[k])


def test_imu_off_log_exact_and_on_fields_only():
    a = sim.simulate("headon", "jump", seed=3)
    b = sim.simulate("headon", "jump", seed=3, imu={"enabled": False})
    assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)
    c = sim.simulate("headon", "jump", seed=3, imu={"enabled": True})
    assert logio.validate(c) == []
    json.dumps(c, allow_nan=False)
    assert c["meta"]["imu"]["window_s"] == 30
    first = c["runs"]["off"]["frames"][0]["imu"]
    assert first["acc"] == [None, None] and not first["usable"]
    stripped = copy.deepcopy(c)
    del stripped["meta"]["imu"]
    for run in stripped["runs"].values():
        for f in run["frames"]:
            del f["imu"]
    assert stripped == a


def test_imu_experiment_normalized_output_and_off_compatibility():
    config = _cfg()
    with TemporaryDirectory() as temp:
        path = Path(temp)
        default = run_experiment(config, str(path / "default"), quiet=True)
        disabled = run_experiment(dict(config, imu={"enabled": False}), str(path / "disabled"), quiet=True)
        assert default == disabled
        for name in ("runs.csv", "summary.csv", "summary.json"):
            assert (path/"default"/name).read_bytes() == (path/"disabled"/name).read_bytes()
        assert not (path/"disabled"/"imu_summary.csv").exists()
        enabled = run_experiment(dict(config, imu={"enabled": True, "baseline_seeds": [1, 2]}),
                                 str(path / "enabled"), quiet=True)
        assert default["conditions"] == enabled["conditions"]
        report = enabled["imu"]
        assert report["baseline_seeds"] == [1, 2]
        assert report["baselines"][0]["count"] > 0
        assert report["conditions"][1]["imu_peak_z"] > report["conditions"][0]["imu_peak_z"]
        with (path/"enabled"/"imu_summary.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 2 and float(rows[1]["imu_peak_z"]) > 0
        assert (path/"default"/"runs.csv").read_bytes() == (path/"enabled"/"runs.csv").read_bytes()


def test_adis_noise_only_replay_matches_direct_run():
    """민감도 실험의 기록 재사용 방식이 직접 실행한 결과와 동일한지 검증."""
    seeds = [3, 4]
    n = sim.run_steps("headon")
    base = sim.make_noise(seeds, n, "random", imu={"enabled": True})
    alt = sim.make_noise(seeds, n, "random", imu={"enabled": True, "noise_std": 0.0001109})
    for k in base:
        if k not in ("imu_config", "imu_error") and isinstance(base[k], np.ndarray):
            np.testing.assert_array_equal(base[k], alt[k])
    a = sim.run_batch("headon", "jump", 1.5, [0, 1], [False, False], base, record=True)["frames"]
    b = sim.run_batch("headon", "jump", 1.5, [0, 1], [False, False], alt, record=True)["frames"]
    for k in ("gps", "gps_ok", "own", "hdg", "imu_heading"):
        np.testing.assert_array_equal(a[k], b[k])
    adjusted = a["imu_acc"] + (alt["imu_error"] - base["imu_error"]).transpose(1, 0, 2)
    np.testing.assert_allclose(adjusted, b["imu_acc"], rtol=0, atol=1e-15, equal_nan=True)
