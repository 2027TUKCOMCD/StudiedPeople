"""#44 기능 1: 가상 IMU 가속도 센서."""
import json

import numpy as np

from spoofguard import sim


def test_body_acceleration_axes_and_turn():
    # 북쪽 직진 가속 및 북쪽에서 우측으로 선회한 속도 벡터
    prev = np.array([[0., 5.], [0., 5.], [6., 0.]])
    now = np.array([[0., 6.], [5., 0.], [6., 0.]])
    hdg = np.array([0., 90., 90.])
    np.testing.assert_allclose(sim._body_acceleration(now, prev, hdg, 1.),
                               [[1., 0.], [5., 5.], [0., 0.]], atol=1e-12)
    assert np.isnan(sim._body_acceleration(now, None, hdg, 1.)).all()


def test_imu_bias_is_fixed_and_bounded():
    cfg = {"enabled": True, "noise_std": 0.0, "bias_max": sim.IMU_BIAS_MAX}
    e = sim.make_noise([3, 4], 20, imu=cfg)["imu_error"]
    np.testing.assert_array_equal(e, np.broadcast_to(e[:, :1], e.shape))
    assert np.abs(e).max() <= sim.IMU_BIAS_MAX
    assert e[0, 0, 0] != e[0, 0, 1]
    assert not np.array_equal(e[0], e[1])


def test_imu_noise_reproducible_and_separate():
    for profile in ("fixed", "random", "channel"):
        base = sim.make_noise([3], 30, profile)
        disabled = sim.make_noise([3], 30, profile, imu={"enabled": False})
        enabled = sim.make_noise([3], 30, profile, imu={"enabled": True})
        again = sim.make_noise([3], 30, profile, imu={"enabled": True})
        assert disabled.keys() == base.keys()
        assert set(enabled) - set(base) == {"imu_config", "imu_error"}
        for k, v in base.items():
            if isinstance(v, np.ndarray):
                np.testing.assert_array_equal(v, disabled[k])
                np.testing.assert_array_equal(v, enabled[k])
            else:
                assert v == disabled[k] == enabled[k]
        np.testing.assert_array_equal(enabled["imu_error"], again["imu_error"])


def test_imu_noise_std_and_same_bias_for_comparison():
    cfg = {"enabled": True, "noise_std": sim.IMU_NOISE_STD, "bias_max": sim.IMU_BIAS_MAX}
    # 같은 시드에서 잡음 크기만 변경하면 초기 편향은 그대로다.
    normal = sim._imu_errors([3], 10000, cfg)
    bias = sim._imu_errors([3], 10000, dict(cfg, noise_std=0.0))
    error = normal - bias
    np.testing.assert_allclose(error.std(axis=1), sim.IMU_NOISE_STD, rtol=.04)
    assert np.abs(error.mean(axis=1)).max() < sim.IMU_NOISE_STD * .04
    smaller = sim._imu_errors([3], 10000, dict(cfg, noise_std=sim.IMU_NOISE_STD / 2))
    np.testing.assert_allclose(smaller - bias, error / 2, atol=1e-16)


def test_imu_recording_does_not_change_existing_frames():
    n = sim.run_steps("headon")
    base = sim.make_noise([3], n)
    enabled = sim.make_noise([3], n, imu={"enabled": True})
    a = sim.run_batch("headon", "jump", [1.5], [0], [False], base, record=True)
    b = sim.run_batch("headon", "jump", [1.5], [0], [False], enabled, record=True)
    assert set(b["frames"]) - set(a["frames"]) == {"imu_acc", "imu_heading", "gps_acc", "imu_acc_smooth", "acc_delta", "acc_usable"}
    for k, v in a["frames"].items():
        np.testing.assert_array_equal(v, b["frames"][k])
    imu = b["frames"]["imu_acc"]
    assert imu.shape == (n + 1, 1, 2)
    assert np.isnan(imu[0]).all()
    assert np.isfinite(imu[1:]).all()


def test_imu_invalid_config_rejected():
    for value in ({"enabled": "yes"}, {"enabled": True, "noise_std": -1},
                  {"enabled": True, "bias_max": float("nan")},
                  {"enabled": True, "noise_std": float("inf")}, {"unexpected": 1}):
        try:
            sim.make_noise([3], 5, imu=value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid IMU config accepted: {value}")


def test_default_log_unchanged_by_imu_noise_generation():
    # 선택형 IMU 생성이 전역 설정이나 기존 로그에 영향을 주지 않는다.
    before = json.dumps(sim.simulate("headon", "drift", seed=3), sort_keys=True)
    sim.make_noise([3], 10, imu={"enabled": True})
    after = json.dumps(sim.simulate("headon", "drift", seed=3), sort_keys=True)
    assert before == after
