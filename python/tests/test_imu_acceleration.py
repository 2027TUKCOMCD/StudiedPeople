"""#44 기능 2: GPS 가속도, 시간·좌표 정렬, 독립 정상 기준."""
import numpy as np

from spoofguard import sim
from spoofguard.acceleration import (WINDOW_CANDIDATES, acceleration_series,
                                     fit_acceleration_baseline, normalize_acceleration)


def _trajectory(heading, velocity):
    pos = np.zeros_like(velocity)
    pos[1:] = np.cumsum(velocity[1:], axis=0)
    imu = np.full_like(velocity, np.nan)
    imu[1:] = sim._body_acceleration(velocity[1:].reshape(-1, 2),
                                     velocity[:-1].reshape(-1, 2),
                                     heading[1:].reshape(-1), 1).reshape(imu[1:].shape)
    return pos, imu


def test_constant_speed_all_windows():
    hdg = np.zeros((80, 2))
    v = np.broadcast_to([0., 6.], (80, 2, 2))
    gps, imu = _trajectory(hdg, v)
    for w in WINDOW_CANDIDATES:
        s = acceleration_series(gps, imu, hdg, window_s=w)
        assert not s["acc_usable"][:w].any()
        assert s["acc_usable"][w:].all()
        np.testing.assert_allclose(s["acc_delta"][w:], 0, atol=1e-12)


def test_turn_and_acceleration_match_discrete_kernel():
    t = np.arange(100.)[:, None]
    hdg = np.concatenate((t * 3, -t * 2), axis=1)
    speed = 6 + .03 * t
    v = np.stack((np.sin(np.radians(hdg)) * speed,
                  np.cos(np.radians(hdg)) * speed), axis=-1)
    gps, imu = _trajectory(hdg, v)
    for w in WINDOW_CANDIDATES:
        s = acceleration_series(gps, imu, hdg, window_s=w)
        np.testing.assert_allclose(s["acc_delta"][w:], 0, atol=1e-12)
        assert np.max(np.abs(s["gps_acc"][w:, :, 1])) > .1


def test_gps_loss_and_recovery_and_causality():
    hdg = np.zeros((100, 2))
    gps, imu = _trajectory(hdg, np.broadcast_to([0., 6.], (100, 2, 2)))
    ok = np.ones(hdg.shape, dtype=bool)
    ok[35, 0] = False
    gps[35, 0] = 9999  # 추측항법 값이 들어 있어도 GPS 결측은 반드시 제외
    s = acceleration_series(gps, imu, hdg, ok, window_s=15)
    assert not s["acc_usable"][35:51, 0].any()
    assert s["acc_usable"][51:, 0].all()
    assert s["acc_usable"][15:, 1].all()
    gps[80:] += 300
    changed = acceleration_series(gps, imu, hdg, ok, window_s=15)
    np.testing.assert_array_equal(s["acc_delta"][:80], changed["acc_delta"][:80])


def test_jump_and_independent_normalization():
    hdg = np.zeros((120, 1))
    pos, imu = _trajectory(hdg, np.broadcast_to([0., 6.], (120, 1, 2)))
    rng = np.random.default_rng(7)
    gps = pos + rng.normal(0, 0.5, pos.shape)
    normal = acceleration_series(gps, imu, hdg, window_s=25)
    ref = fit_acceleration_baseline(normal, window_s=25)
    j = gps.copy()
    j[60:, 0, 0] += 100
    attack = acceleration_series(j, imu, hdg, window_s=25)
    normalized = normalize_acceleration(attack, ref, window_s=25)
    assert np.nanmax(normalized["acc_residual"][60:85]) > 10
    np.testing.assert_array_equal(normal["acc_delta"][:60], attack["acc_delta"][:60])
    try:
        normalize_acceleration(attack, ref, window_s=20)
    except ValueError:
        pass
    else:
        raise AssertionError("다른 창의 정상 기준값을 허용함")


def test_invalid_windows():
    for w in (True, "20", 9, 31, float("nan"), float("inf"), 15.5):
        try:
            sim.make_noise([3], 5, imu={"enabled": True, "window_s": w})
        except ValueError:
            pass
        else:
            raise AssertionError(f"잘못된 창 허용: {w}")


def test_simulation_alignment_and_gps_independence():
    n = sim.run_steps("headon")
    noise = sim.make_noise([3], n, imu={"enabled": True, "noise_std": 0, "bias_max": 0})
    normal = sim.run_batch("headon", "none", [0.], [0], [False], noise, record=True)["frames"]
    # 검증용 실제 위치·실제 선수 방향으로 계산하면 물리·시점 일치가 정확해야 한다.
    check = acceleration_series(normal["own"], normal["imu_acc"], normal["hdg"], window_s=20)
    np.testing.assert_allclose(check["acc_delta"][20:], 0, atol=1e-9)
    attack = sim.run_batch("headon", "jump", [1.5], [0], [False], noise, record=True)["frames"]
    truth = acceleration_series(attack["own"], attack["imu_acc"], attack["hdg"], window_s=20)
    np.testing.assert_allclose(truth["acc_delta"][20:], 0, atol=1e-9)
    assert np.nanmax(np.abs(attack["acc_delta"])) > .5


def test_normalized_batch_record():
    n = sim.run_steps("headon")
    noise = sim.make_noise([1, 1001], n, imu={"enabled": True, "window_s": 15})
    normal = sim.run_batch("headon", "none", [0.], [0], [False], noise, record=True)["frames"]
    ref = fit_acceleration_baseline(normal, window_s=15)
    f = sim.run_batch("headon", "jump", [1.5], [1], [False], noise, record=True,
                      imu_baseline=ref)["frames"]
    assert np.isfinite(f["acc_residual"][15:]).all()
    assert np.isnan(f["acc_residual"][:15]).all()
