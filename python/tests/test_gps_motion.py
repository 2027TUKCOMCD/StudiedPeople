import math

import numpy as np
import pytest

from spoofguard.gps_motion import GpsMotion
from spoofguard.sim import make_noise

SPEED = 6.0     # m/s, 자선 속력(sim.OWN_SPEED)과 같다


def straight(steps, speed=SPEED, hdg=30.0):
    """침로 hdg(도)로 곧게 가는 배의 위치 (스텝, 2). 동, 북(m)."""
    t = np.arange(steps)
    h = math.radians(hdg)
    return np.stack([speed * math.sin(h) * t, speed * math.cos(h) * t], axis=1)


def circle(steps, rate, speed=SPEED, hdg0=0.0):
    """선회율 rate(도/s)로 도는 배의 위치 (스텝, 2). 원호 위의 점을 그대로 쓴다(이산 근사 없음)."""
    w = math.radians(rate)
    r = speed / w                                  # 반지름(m). 오른쪽으로 돌면 양수
    h0 = math.radians(hdg0)
    h = h0 + w * np.arange(steps)
    cx, cy = -r * math.cos(h0), r * math.sin(h0)   # 원의 중심
    return np.stack([cx + r * np.cos(h), cy - r * np.sin(h)], axis=1)


def drive(path, window_s, ok=None, dt=1.0):
    """위치를 한 스텝씩 넣고 (선회율, 속도, 쓸 수 있는지)를 스텝 순서로 모아 돌려준다. 실행은 1개."""
    gm = GpsMotion(1, dt, window_s)
    rate, vel, usable = [], [], []
    for i in range(len(path)):
        r, v, u = gm.update(path[i][None], None if ok is None else ok[i:i + 1])
        rate.append(r[0])
        vel.append(v[0])
        usable.append(u[0])
    return np.array(rate), np.array(vel), np.array(usable)


def test_straight_gives_zero_turn_rate_and_the_speed():
    rate, vel, usable = drive(straight(100), 10)
    assert usable[-1].all()
    assert rate[-1] == pytest.approx(0.0, abs=1e-9)
    h = math.radians(30.0)
    assert vel[-1] == pytest.approx([SPEED * math.sin(h), SPEED * math.cos(h)])


@pytest.mark.parametrize("rate", [1.0, -2.0, 5.0])
def test_circle_gives_the_turn_rate(rate):
    out, _, usable = drive(circle(100, rate), 10)
    assert usable[-1].all()
    assert out[-1] == pytest.approx(rate, abs=1e-9)


def test_turn_rate_does_not_jump_across_north():
    # 침로 350도에서 시작해 0도(360도)를 넘어 도는 동안에도 값이 같다
    rate = 2.0
    out, _, usable = drive(circle(100, rate, hdg0=350.0), 10)
    values = out[usable[:, 1]]
    assert len(values) > 50
    assert values == pytest.approx(rate, abs=1e-9)


def test_not_usable_until_the_window_is_full():
    rate, vel, usable = drive(straight(60), 10)
    # 속도는 위치가 11개(창 하나 + 1) 모인 11번째 스텝부터, 선회율은 21개(창 둘 + 1) 모인 21번째 스텝부터 쓸 수 있다
    assert not usable[:10, 0].any() and usable[10:, 0].all()
    assert not usable[:20, 1].any() and usable[20:, 1].all()
    assert np.isnan(rate[:20]).all() and np.isnan(vel[:10]).all()


def test_gps_dropout_is_marked_not_usable_until_the_window_refills():
    path = straight(150)
    ok = np.ones(len(path), dtype=bool)
    ok[60:70] = False
    path[60:70] = np.nan                      # sim.py는 끊긴 구간의 gps를 nan으로 만든다
    rate, vel, usable = drive(path, 10, ok=ok)
    assert not usable[60:80, 0].any() and usable[80:, 0].all()      # 끊김 뒤 창 하나가 다시 차야 속도
    assert not usable[60:90, 1].any() and usable[90:, 1].all()      # 창 둘이 다시 차야 선회율
    assert np.isnan(rate[60:90]).all() and np.isnan(vel[60:80]).all()


def test_runs_are_independent():
    # 실행 하나가 끊겨도 다른 실행의 값은 그대로다
    gm = GpsMotion(2, 1.0, 5)
    a, b = straight(50), circle(50, 3.0)
    for i in range(50):
        r, v, u = gm.update(np.stack([a[i], b[i]]), np.array([True, i < 30]))
    assert u[0].all() and not u[1].any()
    assert r[0] == pytest.approx(0.0, abs=1e-9) and np.isnan(r[1])


def test_window_shorter_than_step_is_rejected():
    with pytest.raises(ValueError):
        GpsMotion(1, 1.0, 0.5)


def test_longer_window_cuts_the_noise_in_turn_rate():
    # random 프로필의 GPS 잡음을 넣은 곧은 항로에서, 창이 길수록 선회율의 표준편차가 줄어든다
    seeds = range(1001, 1011)
    noise = make_noise(seeds, 300, "random")["gps"]                     # (시드, 스텝, 2)
    path = straight(noise.shape[1], hdg=0.0)[None] + noise
    spread = []
    for window in (1, 10, 30):
        gm = GpsMotion(len(seeds), 1.0, window)
        rates = [gm.update(path[:, i])[0] for i in range(path.shape[1])]
        spread.append(np.nanstd(rates))
    assert spread[0] > spread[1] > spread[2]
    assert spread[1] < 2.0            # 창 10 s면 1~2도/s 아래(0.8도/s 안팎)