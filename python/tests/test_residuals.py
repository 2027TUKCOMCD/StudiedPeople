"""속도 잔차(spoofguard/residuals.py) 테스트."""
import numpy as np
import pytest

from spoofguard import detectors
from spoofguard.residuals import SpeedResidual

SPEED = 6.0


def _vel(heading_deg, speed):
    h = np.radians(heading_deg)
    return np.asarray(speed)[..., None] * np.stack([np.sin(h), np.cos(h)], axis=-1)


def drive(res, heading, speed=SPEED, meas_scale=1.0, current=(0.0, 0.0), pass_current=True,
          gps_ok=None, gps_extra=None):
    """실행 R개를 스텝마다 돌린다. heading (R, T)은 침로(도), speed는 물에 대한 실제 속력(m/s).

    GPS 위치는 (실제 속도 + 조류)를 쌓아 만든다(잡음 없음). vel_meas는 같은 침로에 속력만 meas_scale배로 잰다.
    pass_current가 참이면 기준 조류로 정확한 조류를 넘기고, 거짓이면 넘기지 않는다.
    gps_extra (T, 2)는 GPS 위치에 더하는 값(위조). 돌려주는 값은 residual (R, T), usable (R, T).
    """
    heading = np.asarray(heading, dtype=float)
    runs, steps = heading.shape
    cur = np.tile(np.asarray(current, dtype=float), (runs, 1))
    pos = np.zeros((runs, 2))
    out, use = [], []
    for t in range(steps):
        pos = pos + (_vel(heading[:, t], np.full(runs, speed)) + cur) * res.dt
        gps = pos + (0.0 if gps_extra is None else gps_extra[t])
        ok = None if gps_ok is None else gps_ok[:, t]
        r, u = res.update(gps, _vel(heading[:, t], np.full(runs, speed * meas_scale)),
                          cur if pass_current else None, ok)
        out.append(r)
        use.append(u)
    return np.stack(out, axis=1), np.stack(use, axis=1)


def _straight(steps=60, heading=45.0):
    return np.full((1, steps), heading)


def _turning(rate, steps=60, start=45.0):
    return (start + rate * np.arange(steps))[None, :]


def test_same_speed_gives_zero():
    r, u = drive(SpeedResidual(1), _straight())
    assert u[0, -1]
    assert abs(r[0, -1]) < 1e-9


def test_speed_log_scale_error_shows_in_residual():
    # 속력계가 10% 크게 읽으면 GPS 속력이 6.0, 속력계가 6.6이라 잔차는 −0.6
    r, u = drive(SpeedResidual(1), _straight(), meas_scale=1.1)
    assert abs(r[0, -1] - (-0.6)) < 1e-9


def test_steady_current_leaves_no_residual_when_subtracted():
    # 위조가 없고 조류만 일정하게 흐르면, 기준 조류를 빼서 잔차가 0이다
    r, u = drive(SpeedResidual(1), _straight(), current=(1.0, 0.5))
    assert abs(r[0, -1]) < 1e-9


def test_steady_current_without_subtracting_stays_in_residual():
    # 기준 조류를 빼지 않으면 조류가 잔차에 그대로 들어온다(이 테스트가 빼는 쪽이 필요하다는 것을 보인다)
    r, u = drive(SpeedResidual(1), _straight(), current=(1.0, 0.5), pass_current=False)
    assert abs(r[0, -1]) > 0.5


def test_turning_does_not_leave_residual():
    # 도는 동안 창 양 끝을 잇는 직선 거리로 재서 속력이 낮게 나오지만, 양쪽이 같아서 잔차는 0이다
    r, u = drive(SpeedResidual(1), _turning(5.0))
    assert abs(r[0, -1]) < 1e-9


def test_gps_jump_spikes_then_returns_to_zero():
    # GPS 위치가 한 번에 튀면 그 뒤 창에서 잔차가 올랐다가, 창이 지나면 0으로 돌아온다
    extra = np.zeros((60, 2))
    extra[30:] = (0.0, 60.0)
    r, u = drive(SpeedResidual(1), _straight(), gps_extra=extra)
    assert np.abs(r[0, 30:40]).max() > 1.0
    assert abs(r[0, -1]) < 1e-9


def test_not_usable_until_window_full():
    # 창 10 s면 속도는 11번째 스텝부터 쓸 수 있다(GpsMotion과 같다)
    r, u = drive(SpeedResidual(1, window_s=10.0), _straight(steps=20))
    assert not u[0, :10].any() and u[0, 10:].all()
    assert np.isnan(r[0, :10]).all() and np.isfinite(r[0, 10:]).all()


def test_gps_dropout_marks_unusable_until_window_refills():
    # GPS가 끊긴 구간은 점수에 넣지 않는다: 끊긴 동안과 창이 다시 찰 때까지 nan이다
    ok = np.ones((1, 60), dtype=bool)
    ok[0, 30:40] = False
    r, u = drive(SpeedResidual(1), _straight(), gps_ok=ok)
    assert u[0, 29]
    assert not u[0, 30:50].any()      # 끊긴 10 스텝 + 창이 다시 찰 때까지 10 스텝
    assert u[0, 50:].all()
    assert np.isnan(r[0, 30:50]).all()


def test_runs_independent():
    h = np.vstack([_straight()[0], _straight()[0]])
    res = SpeedResidual(2)
    pos = np.zeros((2, 2))
    out = None
    for t in range(40):
        pos = pos + _vel(h[:, t], np.full(2, SPEED))
        v = _vel(h[:, t], np.array([SPEED, SPEED * 1.1]))   # 두 번째 실행만 속력계가 10% 크다
        out, _ = res.update(pos, v)
    assert abs(out[0]) < 1e-9
    assert abs(out[1] - (-0.6)) < 1e-9


def test_normalized_by_mean_and_std():
    # 정규화하지 않은 잔차가 −0.6이면 (−0.6 − (−0.1)) / 0.25 = −2
    r, u = drive(SpeedResidual(1, mean=-0.1, std=0.25), _straight(), meas_scale=1.1)
    assert abs(r[0, -1] - (-2.0)) < 1e-9


def test_rejects_non_positive_std():
    with pytest.raises(ValueError):
        SpeedResidual(1, std=0.0)


def _run_detector(current, steps=300):
    det = detectors.Detector(1, "fused", True)
    vel = np.array([[0.0, SPEED]])
    cur = np.array([current], dtype=float)
    pos = np.zeros((1, 2))
    for i in range(steps):
        pos = pos + vel + cur
        det.update(float(i), pos.copy(), vel)
    return det


def test_detector_steady_current_keeps_residual_near_zero():
    # 위조 없이 조류(0.5, 0.3 m/s)만 일정하면, 워밍업이 끝난 뒤 속도 잔차가 0 근처에 머문다
    det = _run_detector((0.5, 0.3))
    assert det.speed_ok[0]
    assert abs(det.speed_resid[0]) < 0.05


def test_detector_gps_dropout_not_usable():
    det = detectors.Detector(1, "fused", True)
    vel = np.array([[0.0, SPEED]])
    pos = np.zeros((1, 2))
    for i in range(100):
        pos = pos + vel
        gps = pos.copy() if not 80 <= i < 85 else np.full((1, 2), np.nan)
        det.update(float(i), gps, vel)
        if 80 <= i < 85:
            assert not det.speed_ok[0] and np.isnan(det.speed_resid[0])


def test_detector_warmup_not_usable():
    # 워밍업(처음 60스텝) 동안은 조류가 있어도 없어도 속도 잔차를 쓸 수 없음으로 둔다. 61번째 호출부터 쓸 수 있다
    det = detectors.Detector(1, "fused", True)
    vel = np.array([[0.0, SPEED]])
    cur = np.array([[0.5, 0.3]])
    pos = np.zeros((1, 2))
    for i in range(80):
        pos = pos + vel + cur
        det.update(float(i), pos.copy(), vel)
        if i < 60:
            assert not det.speed_ok[0] and np.isnan(det.speed_resid[0])
        else:
            assert det.speed_ok[0] and np.isfinite(det.speed_resid[0])