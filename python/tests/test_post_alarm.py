"""tools/post_alarm.py: 경보 뒤 추측항법의 시작점과 위치 오차."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import post_alarm as pa  # noqa: E402

TOTAL = pa.LENGTH + pa.TAIL


def sea(n, seed=0, current=(0.3, 0.1), noise=1.0, turn=None):
    """북쪽으로 5 m/s로 가는 배. 조류는 일정하고, turn이 있으면 그 스텝부터 조류가 바뀐다."""
    rng = np.random.default_rng(seed)
    vel = np.tile(np.array([0.0, 5.0]), (n, TOTAL, 1))
    cur = np.tile(np.asarray(current, dtype=float), (n, TOTAL, 1))
    if turn is not None:
        cur[:, turn:] = np.asarray(current) + np.array([0.4, 0.0])
    gps = np.cumsum(vel + cur, axis=1) + rng.normal(0.0, noise, size=(n, TOTAL, 2))
    return gps - gps[:, :1], vel


def test_first_alarm_gives_the_first_step_over_the_threshold():
    g = np.array([[0.0, 1.0, 3.0, 2.0, 5.0], [0.0, 0.5, 0.5, 0.5, 0.5]])
    np.testing.assert_array_equal(pa.first_alarm(g, 2.5), [2, -1])
    np.testing.assert_array_equal(pa.first_alarm(g, np.array([4.0, 0.2])), [4, 1])


def test_last_before_looks_only_at_earlier_steps():
    flag = np.array([[True, False, True, False, False], [False, False, False, True, True]])
    np.testing.assert_array_equal(pa.last_before(flag, np.array([4, 3])), [2, -1])   # 둘째 줄: 3 앞에는 참이 없다
    np.testing.assert_array_equal(pa.last_before(flag, np.array([2, 4])), [0, 3])    # 자기 스텝은 보지 않는다


def test_start_indices_stay_between_the_warmup_and_the_alarm():
    length = 600
    g = np.ones((2, length))
    g[:, :pa.WARMUP + 1] = 0.0
    g[1, 400] = 0.0                                  # 둘째 실행은 탐지 누적이 400에서 0으로 돌아왔다
    fresh = np.zeros((2, length), dtype=bool)
    fresh[:, :pa.WARMUP + 1] = True
    js = pa.start_indices({"g": g, "fresh": fresh}, np.array([100, 500]))
    np.testing.assert_array_equal(js["alarm"], [99, 499])
    np.testing.assert_array_equal(js["back300"], [pa.WARMUP, 200])      # 워밍업 앞으로는 가지 않는다
    np.testing.assert_array_equal(js["back120"], [pa.WARMUP, 380])
    np.testing.assert_array_equal(js["anchor"], [pa.WARMUP, pa.WARMUP])
    np.testing.assert_array_equal(js["anchorDet"], [pa.WARMUP, 400])
    near = pa.start_indices({"g": g, "fresh": fresh}, np.array([pa.WARMUP + 1, pa.WARMUP + 1]))
    np.testing.assert_array_equal(near["back300"], [pa.WARMUP, pa.WARMUP])   # 경보 앞 스텝을 넘지 않는다


def test_dr_position_adds_the_log_and_the_stored_current():
    vel = np.tile(np.array([1.0, 2.0]), (1, 50, 1))
    cumv = np.cumsum(vel, axis=1)
    tr = {"pos": np.tile(np.array([10.0, 20.0]), (1, 50, 1)), "cur": np.tile(np.array([0.5, -0.25]), (1, 50, 1))}
    j, t = np.array([5]), np.array([25])
    np.testing.assert_allclose(pa.dr_position(tr, cumv, j, t), [[10.0 + 20 * 1.5, 20.0 + 20 * 1.75]])
    np.testing.assert_allclose(pa.dr_position(tr, cumv, j, t, current=False), [[30.0, 60.0]])


def test_spoof_moves_the_fix_along_one_direction_and_stops_at_the_cap():
    gps = np.zeros((1, 2000, 2))
    spoofed, mag = pa.spoof(gps, np.array([[100.0]]), np.array([[np.pi / 2]]), rates=(0.5,))
    assert mag[0, 0, 100] == 0.0 and mag[0, 0, 300] == 100.0 and mag[0, 0, -1] == pa.CAP
    np.testing.assert_allclose(spoofed[0, 0, 300], [100.0, 0.0], atol=1e-9)      # 각 π/2는 동쪽


def test_anchor_positions_equal_what_the_detector_returns_after_an_alarm():
    gps, vel = sea(4, seed=3)
    start = np.full((4, 1), 120.0)
    ang = np.linspace(0.0, 3.0, 4)[:, None]
    out = pa.analyse(gps, vel, np.full(4, 16.0), start, ang, rates=(1.0,), check=True)
    hit = out["alarm"][4:] >= 120
    assert hit.all() and out["match"]
    # 위조가 시작되기 전의 시작점에서 굴리면 위조가 옮긴 거리보다 훨씬 가깝다
    k = pa.HORIZONS.index(300)
    assert np.median(out["err"]["back300"][4:, k]) < 0.2 * np.median(out["gnssErr"][4:, k])
    assert np.allclose(out["gnssErr"][4:, pa.HORIZONS.index(1200)], pa.CAP)
    # 경보 바로 앞의 상태는 위조를 배웠다
    assert np.median(out["err"]["alarm"][4:, k]) > np.median(out["err"]["back300"][4:, k])


def test_stored_current_beats_plain_dead_reckoning_in_a_steady_current():
    gps, vel = sea(6, seed=5)
    out = pa.analyse(gps, vel, np.full(6, np.inf), np.full((6, 1), 120.0), np.zeros((6, 1)), rates=(0.5,), check=False)
    k = pa.HORIZONS.index(600)
    with_cur, without = out["fixedErr"]["alarm"][:, k], out["fixedErr"]["alarmNoCur"][:, k]
    assert np.median(without) > 150.0                 # 조류 0.32 m/s × 600 s
    assert np.median(with_cur) < 0.3 * np.median(without)
    assert (out["alarm"][:6] == -1).all() and (out["cleanAlarm"] == -1).all()
    assert out["anchorAge"].shape == (6, len(pa.AGE_T))


def test_manoeuvre_measures_the_course_and_speed_swing_before_a_step():
    vel = np.tile(np.array([0.0, 5.0]), (2, 600, 1))
    vel[0, 400:] = [5.0, 0.0]                         # 400 s에 북쪽에서 동쪽으로 돈다
    vel[1, 450:] = [0.0, 7.0]                         # 450 s에 2 m/s 빨라진다
    turn, speed = pa.manoeuvre(vel, np.array([500, 500]))
    np.testing.assert_allclose(turn, [90.0, 0.0], atol=1e-9)
    np.testing.assert_allclose(speed, [0.0, 2.0], atol=1e-9)
    turn, speed = pa.manoeuvre(vel, np.array([399, 449]))   # 바뀌기 전까지만 보면 변화가 없다
    np.testing.assert_allclose(np.concatenate([turn, speed]), 0.0, atol=1e-9)
    north = np.tile(np.array([-0.1, -5.0]), (1, 50, 1))
    north[0, 25:] = [0.1, -5.0]                       # 남쪽 침로에서 ±180도를 넘나들어도 폭은 작다
    assert pa.manoeuvre(north, np.array([49]))[0][0] < 3.0


def test_events_join_alarms_that_fall_within_the_gap():
    assert pa.events([]) == 0
    assert pa.events([100.0, 300.0, 650.0, 2000.0], gap=600.0) == 2     # 앞의 셋은 이어져 한 사건이다
    assert pa.events([0.0, 601.0], gap=600.0) == 2


def test_median_ci_brackets_the_sample_median():
    voy = np.array(["a"] * 60 + ["b"] * 60)
    t0 = np.tile(np.arange(60) * 3600.0, 2)
    boot = pa.Boot(voy, t0, b=200, hours=6.0)
    x = np.random.default_rng(1).normal(100.0, 10.0, size=120)
    lo, hi = boot.median_ci(x, np.arange(120))
    assert lo <= np.median(x) <= hi and hi - lo < 15.0
    assert boot.median_ci(x[:1], np.arange(1)) is None


def test_run_reports_every_section_on_synthetic_windows():
    g1, v1 = sea(8, seed=11)
    g2, v2 = sea(8, seed=12, turn=300)               # 탐지 구간 안에서 조류가 바뀐다: 오경보가 난다
    gps, vel = np.concatenate([g1, g2]), np.concatenate([v1, v2])
    voy = np.array(["a"] * 8 + ["b"] * 8)
    t0 = np.tile(np.arange(8) * 270.0, 2)
    zone = np.array((["open"] * 4 + ["harbor"] * 2 + ["channel"] * 2) * 2)
    res = pa.run(None, b=50, windows=(gps, vel, voy, t0, zone), chunk=5,
                 h_zone={"open": 16.0, "harbor": 16.0, "channel": 16.0})
    assert res["matchesDetector"] and res["windows"] == {"all": 16, "open": 8, "harbor": 4, "channel": 4}
    fa = res["falseAlarm"]["all"]
    assert fa["rate"]["k"] == 8 and fa["rate"]["n"] == 16            # 조류가 바뀐 창만 오경보다
    k = pa.HORIZONS.index(600)
    # 조류가 바뀐 뒤에는 바뀌기 전의 조류로 굴린 위치가 0.4 m/s씩 벗어난다
    assert fa["policies"]["anchor"][k]["median"] > 150.0
    assert res["fixed"]["all"]["policies"]["alarm"][k]["median"] < 60.0
    one = res["spoof"][-1]["zones"]["all"]
    assert one["detect"]["n"] == 16 and one["gnss"][-1]["median"] == pa.CAP
    assert set(one["policies"]) == set(pa.POLICIES)
    assert res["alarmByTime"]["all"]["share"][0]["k"] == 8 and res["alarmByTime"]["all"]["hoursBetween"] > 0
    assert fa["manoeuvre"]["falseAlarm"] == {"n": 8, "k": 0, "rate": 0.0}   # 이 가짜 바다에서는 조류만 바뀐다
    assert fa["byVoyage"] == {"a": [0, 8], "b": [8, 8]} and 1 <= fa["events"] <= 8
    md = pa.report_md(res)
    for title in ("## 1. 정해 둔 때", "## 2. 오경보 뒤", "## 3. 위조를 잡은 뒤", "## 4. 기준점의 나이",
                  "## 5. 오경보가 쌓이는 모양", "## 6. GNSS로 돌아가기"):
        assert title in md
