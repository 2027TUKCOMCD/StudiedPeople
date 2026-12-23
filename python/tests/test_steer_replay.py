"""tools/steer_replay.py: 조타 되먹임이 있는 실측 재생. 내려받은 자료 없이 시험한다."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import post_alarm as pa  # noqa: E402
import steer_replay as sr  # noqa: E402

TOTAL = pa.LENGTH + pa.TAIL
SPEED = 6.0


def sea(n, seed=0, current=(0.3, 0.1), noise=1.0, total=TOTAL):
    """북쪽으로 6 m/s로 가는 배와 일정한 조류."""
    rng = np.random.default_rng(seed)
    vel = np.tile(np.array([0.0, SPEED]), (n, total, 1))
    cur = np.tile(np.asarray(current, dtype=float), (n, total, 1))
    gps = np.cumsum(vel + cur, axis=1) + rng.normal(0.0, noise, size=(n, total, 2))
    return gps - gps[:, :1], vel


def ramp(n, total, rate, east=1.0, north=0.0, start=60, cap=sr.CAP):
    """start부터 rate m/s로 한 방향으로 미는 위조 (n, total, 2)."""
    mag = np.minimum(cap, rate * np.maximum(np.arange(total) - start, 0))
    return np.tile(mag[:, None] * np.array([east, north]), (n, 1, 1))


def test_rotate_turns_a_vector_clockwise_with_the_heading():
    north = np.array([[0.0, 5.0]])
    assert np.allclose(sr.rotate(north, np.array([90.0])), [[5.0, 0.0]])       # 북쪽으로 가던 배가 동쪽으로 간다
    assert np.allclose(sr.rotate(north, np.array([-90.0])), [[-5.0, 0.0]])
    assert np.allclose(sr.rotate(north, np.array([0.0])), north)


def test_track_normal_points_to_starboard_and_falls_back_to_the_log_when_stopped():
    gps, vel = sea(2, noise=0.0, current=(0.0, 0.0), total=200)
    normal = sr.track_normal(gps, vel)
    assert np.allclose(normal, [1.0, 0.0])                                      # 북쪽으로 가면 오른쪽은 동쪽이다
    still = np.zeros_like(gps)                                                  # 배가 서 있으면 속력계의 방향을 쓴다
    east = np.tile(np.array([0.1, 0.0]), (2, 200, 1))
    assert np.allclose(sr.track_normal(still, east), [0.0, -1.0])


def test_without_feedback_the_ship_stays_on_the_record():
    gps, vel = sea(4, seed=1, total=600)
    sim = sr.simulate(gps, vel, np.full(4, np.inf), ramp(4, 600, 1.0), feedback=False)
    assert np.all(sim["delta"] == 0.0) and np.all(sim["dpsi"] == 0.0) and np.all(sim["alarm"] == -1)
    assert np.allclose(sim["believed"], gps + ramp(4, 600, 1.0))


def test_feedback_pulls_the_ship_opposite_to_a_cross_track_spoof():
    gps, vel = sea(3, seed=2, noise=0.0, total=600)
    off = ramp(3, 600, 0.5)                                                     # 동쪽(오른쪽)으로 0.5 m/s
    sim = sr.simulate(gps, vel, np.full(3, np.inf), off)
    east = sim["delta"][:, -1, 0]
    # 배는 서쪽으로 끌려간다. 정상 상태의 뒤처짐은 속도 × 앞보기 거리 ÷ 배의 속력 = 0.5 × 300 / 6 = 25 m쯤이다
    assert np.all(east < 0.0)
    pushed = off[:, -1, 0]
    assert np.allclose(-east, pushed - 25.0, atol=6.0)
    assert np.all(np.abs(sim["dpsi"]).max(axis=1) < 10.0)
    # 수신기 위치는 계획한 항적에 붙어 있다(배가 믿는 위치의 옆 오차는 뒤처짐만큼이다)
    assert np.all(np.abs((sim["believed"] - gps)[:, -1, 0]) < 31.0)


def test_an_along_track_spoof_does_not_move_the_ship_sideways():
    gps, vel = sea(3, seed=3, noise=0.0, current=(0.0, 0.0), total=600)       # 조류가 없어 항적이 정북이다
    sim = sr.simulate(gps, vel, np.full(3, np.inf), ramp(3, 600, 0.5, east=0.0, north=1.0))
    assert np.abs(sim["delta"]).max() < 1e-6
    # 조류가 항적을 조금 틀면, 정북으로 미는 위조에도 옆 성분이 생겨 그만큼만 움직인다
    gps, vel = sea(3, seed=3, noise=0.0, total=600)
    sim = sr.simulate(gps, vel, np.full(3, np.inf), ramp(3, 600, 0.5, east=0.0, north=1.0))
    assert 5.0 < np.abs(sim["delta"]).max() < 20.0


def test_feedback_does_not_change_the_alarm_when_the_log_is_exact():
    gps, vel = sea(12, seed=4)
    h = np.full(12, 16.0)
    off = np.concatenate([ramp(6, TOTAL, 0.6, east=0.8, north=0.6), ramp(6, TOTAL, 1.0, east=-0.6, north=0.8)])
    a_open = sr.simulate(gps, vel, h, off, feedback=False)["alarm"]
    closed = sr.simulate(gps, vel, h, off)
    assert np.array_equal(a_open, closed["alarm"]) and np.all(a_open > 0)
    assert np.abs(closed["delta"]).max() > 20.0                                 # 배는 실제로 움직였다
    # 속력계 눈금이 틀리면 배의 반응이 탐지 통계에 새어 든다: 경보 시각이 조금 달라질 수 있다
    skew = sr.simulate(gps, vel, h, off, log_err=0.2)["alarm"]
    assert np.all(skew > 0) and np.abs(skew - a_open).max() < 120


def test_after_an_alarm_the_ship_follows_dead_reckoning_and_stops_following_the_spoof():
    gps, vel = sea(6, seed=5, current=(0.0, 0.0))
    off = ramp(6, TOTAL, 1.0)
    h = np.full(6, 16.0)
    defended = sr.simulate(gps, vel, h, off)
    open_door = sr.simulate(gps, vel, np.full(6, np.inf), off)
    assert np.all(defended["alarm"] > 60) and np.all(open_door["alarm"] == -1)
    dev_def = np.abs(defended["delta"][:, -1, 0])
    dev_none = np.abs(open_door["delta"][:, -1, 0])
    assert np.all(dev_none > 250.0)                                             # 방어가 없으면 300 m 가까이 끌려간다
    assert np.all(dev_def < 0.5 * dev_none)


def test_summarise_reads_values_at_the_alarm_and_marks_runs_without_one():
    gps, vel = sea(4, seed=6, current=(0.0, 0.0))
    off = ramp(4, TOTAL, 1.0)
    h = np.array([16.0, 16.0, np.inf, np.inf])
    sim = sr.simulate(gps, vel, h, off)
    mag = np.hypot(off[..., 0], off[..., 1])
    out = sr.summarise(sim, gps, mag)
    assert np.all(out["alarm"][:2] > 0) and np.all(out["alarm"][2:] == -1)
    assert np.all(np.isfinite(out["devAt"][:2])) and np.all(np.isnan(out["devAt"][2:]))
    k0 = sr.HORIZONS.index(0)
    assert np.allclose(out["spoofAt"][:2, k0], out["alarm"][:2] - 60.0)          # 1 m/s로 60 s부터 민다
    assert np.all(out["devAt"][:2, k0] < out["spoofAt"][:2, k0])                 # 배는 위조보다 덜 움직였다
    assert np.all(out["devMax"] >= out["devPre"]) and np.all(out["devEnd"][2:] > 250.0)
    # 다른 실행의 경보 시각으로 고를 수 있다
    ref = sr.summarise(sim, gps, mag, alarm=np.array([100, 100, 100, -1]))
    assert np.all(ref["alarm"] == [100, 100, 100, -1]) and np.isfinite(ref["devAt"][2, k0])


def test_run_reports_every_table_on_synthetic_windows():
    g1, v1 = sea(8, seed=11)
    g2, v2 = sea(8, seed=12, current=(0.1, -0.2))
    gps, vel = np.concatenate([g1, g2]), np.concatenate([v1, v2])
    voy = np.array(["a"] * 8 + ["b"] * 8)
    t0 = np.tile(np.arange(8) * 270.0, 2)
    zone = np.array((["open"] * 4 + ["harbor"] * 2 + ["channel"] * 2) * 2)
    res = sr.run(None, b=50, windows=(gps, vel, voy, t0, zone), chunk=5, quiet=True,
                 h_zone={"open": 16.0, "harbor": 16.0, "channel": 16.0})
    assert res["openMatchesPostAlarm"] and res["windows"] == {"all": 16, "open": 8, "harbor": 4, "channel": 4}
    one = res["spoof"][-1]["zones"]["all"]
    assert set(one["variants"]) == set(sr.VARIANTS)
    # 속력계가 정확하면 되먹임이 탐지율을 바꾸지 않는다
    assert one["variants"]["open"]["detect"] == one["variants"]["closed"]["detect"]
    assert one["diff"]["closed"]["diff"] == 0.0 and one["alarmShift"]["same"] == 1.0
    assert one["variants"]["open"]["dev"][0]["median"] == 0.0                    # 되먹임이 없으면 배는 움직이지 않는다
    assert one["variants"]["closed"]["dev"][0]["median"] > 10.0
    k = sr.HORIZONS.index(600)
    assert one["undefended"]["dev"][k]["median"] > one["variants"]["closed"]["dev"][k]["median"]
    assert one["undefended"]["better"][k]["rate"] > 0.5
    assert res["falseAlarm"]["all"]["variants"]["closed"]["rate"]["n"] == 16
    md = sr.report_md(res)
    for title in ("## 탐지율", "## 위조를 잡았을 때 배가 벗어난 거리", "## 못 잡은 위조에서 배가 벗어난 거리",
                  "## 오경보 뒤에 배가 벗어난 거리", "## 설정을 바꿨을 때"):
        assert title in md
