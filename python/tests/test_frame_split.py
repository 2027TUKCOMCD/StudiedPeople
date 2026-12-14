"""tools/frame_split.py: 겉보기 조류를 땅의 좌표 몫과 배의 좌표 몫으로 나누기."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import frame_split as fs  # noqa: E402

L = fs.LENGTH


def unit(deg):
    h = np.radians(deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def voyage(n, seed=0, turn=None, earth=(0.0, 0.0), ship=(0.0, 0.0), noise=0.5, speed=5.0, length=L):
    """5 m/s로 가는 배. turn 스텝에서 90도 돈다. earth는 땅에 붙은 조류, ship은 배를 따라 도는 속도(선수, 우현)다."""
    rng = np.random.default_rng(seed)
    hdg = np.zeros(length)
    if turn is not None:
        hdg[turn:] = np.minimum(90.0, 3.0 * (np.arange(length - turn) + 1))   # 30초 동안 돈다
    h = unit(hdg)
    vel = np.tile(speed * h, (n, 1, 1))
    true = speed * h + np.asarray(earth) + ship[0] * h + ship[1] * fs.perp(h)
    gps = np.cumsum(np.tile(true, (n, 1, 1)), axis=1) + rng.normal(0.0, noise, size=(n, length, 2))
    return gps - gps[:, :1], vel


def test_perp_points_to_starboard():
    np.testing.assert_allclose(fs.perp(unit(0.0)), [1.0, 0.0], atol=1e-12)     # 북쪽으로 가면 우현은 동쪽
    np.testing.assert_allclose(fs.perp(unit(90.0)), [0.0, -1.0], atol=1e-12)   # 동쪽으로 가면 우현은 남쪽


def test_body_inputs_split_the_motion_along_and_across_the_heading():
    gps, vel = voyage(1, turn=200, earth=(0.3, 0.0), noise=0.0)
    gb, vb = fs.body_inputs(gps, vel)
    np.testing.assert_allclose(vb[0, :, 0], 5.0)
    np.testing.assert_allclose(vb[0, :, 1], 0.0, atol=1e-12)
    step = np.diff(gb[0], axis=0)
    np.testing.assert_allclose(step[100], [5.0, 0.3], atol=1e-9)      # 북쪽으로 갈 때 동쪽 조류는 우현 쪽
    np.testing.assert_allclose(step[400], [5.3, 0.0], atol=1e-9)      # 동쪽으로 돌면 같은 조류가 선수 쪽
    np.testing.assert_allclose(np.hypot(*step.T), np.hypot(*np.diff(gps[0], axis=0).T), atol=1e-9)


def test_both_frames_give_the_same_statistic_on_a_straight_course():
    gps, vel = voyage(6, seed=1, earth=(0.2, -0.1))
    g_e = fs.trace_g(gps, vel, chunk=4)
    g_b = fs.trace_g(*fs.body_inputs(gps, vel), chunk=4)
    np.testing.assert_allclose(g_e, g_b, atol=1e-3)


def test_each_frame_stays_quiet_for_its_own_kind_of_current_through_a_turn():
    ge, ve = voyage(6, seed=2, turn=250, earth=(0.6, 0.0))       # 땅에 붙은 조류
    gs, vs = voyage(6, seed=3, turn=250, ship=(0.6, 0.0))        # 배를 따라 도는 속도(눈금 오차 12%)
    earth_e, body_e = fs.trace_g(ge, ve).max(axis=1), fs.trace_g(*fs.body_inputs(ge, ve)).max(axis=1)
    earth_s, body_s = fs.trace_g(gs, vs).max(axis=1), fs.trace_g(*fs.body_inputs(gs, vs)).max(axis=1)
    assert earth_e.max() < 10.0 < body_e.min()
    assert body_s.max() < 10.0 < earth_s.min()
    assert np.minimum(earth_e, body_e).max() < 10.0 and np.minimum(earth_s, body_s).max() < 10.0


def track_of(hdg, stw, scale_true=1.0, side=0.0, current=(0.0, 0.0), lat0=40.0, lon0=-70.0):
    """1 Hz 항적. 실제 대수 속도는 scale_true x stw(선수 방향)에 side x stw(우현 방향)를 더한 값이다."""
    h = unit(hdg)
    v = scale_true * stw[:, None] * h + side * stw[:, None] * fs.perp(h) + np.asarray(current)
    pos = np.cumsum(v, axis=0)
    lat = lat0 + pos[:, 1] / 111_132.0
    lon = lon0 + pos[:, 0] / (111_320.0 * np.cos(np.radians(lat0)))
    return {"t": np.arange(hdg.size, dtype=float), "lat": lat, "lon": lon, "hdg": hdg, "stw": stw}


def zigzag(hours=8, leg=1200):
    n = int(hours * 3600)
    return np.where((np.arange(n) // leg) % 2 == 0, 20.0, 80.0), np.full(n, 5.0)


def test_trailing_theta_recovers_a_scale_and_a_side_error_from_course_changes(monkeypatch):
    hdg, stw = zigzag()
    monkeypatch.setattr(fs.rv, "trailing_scale", lambda track, hours: np.ones(track["t"].size))
    monkeypatch.setattr(fs.rv, "past_antenna_offset", lambda track: np.zeros(track["t"].size))
    bt = fs.block_terms(track_of(hdg, stw, scale_true=1.04, side=0.03, current=(0.2, -0.1)))
    pr = fs.pair_terms(bt)
    theta, used = fs.trailing_theta(pr, np.array([8 * 3600.0 - 1, 120.0]), 6.0)
    np.testing.assert_allclose(theta[0], [0.04, 0.03], atol=0.004)
    assert used[0] > 100 and used[1] == 0
    np.testing.assert_allclose(theta[1], [0.0, 0.0])                 # 앞선 쌍이 없으면 0이다


def test_trailing_theta_stays_at_zero_without_course_changes(monkeypatch):
    n = 4 * 3600
    monkeypatch.setattr(fs.rv, "trailing_scale", lambda track, hours: np.ones(track["t"].size))
    monkeypatch.setattr(fs.rv, "past_antenna_offset", lambda track: np.zeros(track["t"].size))
    bt = fs.block_terms(track_of(np.full(n, 45.0), np.full(n, 5.0), scale_true=1.04, current=(0.2, 0.0)))
    theta, used = fs.trailing_theta(fs.pair_terms(bt), np.array([n - 1.0]), 6.0)
    assert used[0] > 100
    np.testing.assert_allclose(theta[0], [0.0, 0.0], atol=1e-3)      # 곧게 가면 눈금 오차와 조류를 가를 수 없다


def test_apply_cal_scales_and_turns_the_log_velocity():
    vel = np.tile(5.0 * unit(0.0), (2, 3, 1))
    out = fs.apply_cal(vel, np.array([[0.1, 0.0], [0.0, 0.02]]))
    np.testing.assert_allclose(out[0, 0], [0.0, 5.5], atol=1e-12)
    np.testing.assert_allclose(out[1, 0], [0.1, 5.0], atol=1e-12)


def test_pair_errors_tell_ship_fixed_from_earth_fixed_changes():
    h = unit(np.array([0.0, 90.0]))
    for ship, key in ((True, "body"), (False, "earth")):
        c = 0.5 * h if ship else np.tile([0.0, 0.5], (2, 1))
        bt = {"c": c, "h": h, "u": np.array([5.0, 5.0]), "hr": np.array([1.0, 9.0]), "sr": np.array([0.1, 0.1])}
        pr = {"i": np.array([0]), "j": np.array([1]), "y": c[1:] - c[:1], "X": np.zeros((1, 2, 2))}
        pe = fs.pair_errors(bt, pr, np.zeros((1, 2)))
        other = "earth" if key == "body" else "body"
        assert pe[key][0] < 1e-9 and pe[other][0] > 0.7 and pe["best"][0] < 1e-9
        assert pe["manoeuvre"][0] and abs(pe["turn"][0] - 90.0) < 1e-6
        np.testing.assert_allclose(pe["gap"][0], 0.5 * np.sqrt(2.0))
        assert not pe["steady"][0]                                   # 뒤 블록 안에서 침로가 9도 움직였다


def test_detected_ignores_alarms_before_the_onset():
    g = np.array([[0.0, 5.0, 0.0, 5.0], [0.0, 0.0, 0.0, 5.0], [0.0, 0.0, 0.0, 0.0]])
    hit, delay = fs.detected(g, np.full(3, 1.0), np.array([2, 2, 2]))
    np.testing.assert_array_equal(hit, [False, True, False])
    assert delay[1] == 1 and np.isnan(delay[0]) and np.isnan(delay[2])


def test_split_max_gives_the_same_detections_as_the_first_alarm():
    rng = np.random.default_rng(5)
    g = np.abs(rng.normal(0.0, 1.0, size=(200, 40))).cumsum(axis=1) * rng.uniform(0.0, 1.0, size=(200, 1))
    g[::3] = g[::3, ::-1]                                           # 일부는 시작 앞에서 먼저 넘는다
    start = rng.integers(5, 30, size=200)
    h = np.full(200, 8.0)
    pre, post = fs.split_max(g, start)
    np.testing.assert_array_equal((pre <= h) & (post > h), fs.detected(g, h, start)[0])


def test_matched_boot_rematches_the_threshold_in_every_resample():
    n = 60
    zone = np.array(["open"] * n)
    stat = {"earth": np.linspace(0.0, 10.0, n), "body": np.linspace(0.0, 5.0, n)}   # body는 누적이 절반이다
    fa0 = stat["earth"] > 9.0
    pre = {v: np.zeros((1, n)) for v in stat}
    post = {"earth": np.full((1, n), 9.5), "body": np.full((1, n), 4.9)}             # 위조한 창의 누적도 절반
    out = fs.matched_boot(stat, pre, post, fa0, zone, np.ones((4, n)))
    assert out["open"]["earth"][0]["ci"] == [1.0, 1.0]
    assert out["open"]["body"][0]["ci"] == [1.0, 1.0]               # 임계값이 함께 내려가므로 똑같이 잡는다
    assert out["open"]["body"][0]["diffCi"] == [0.0, 0.0] and out["all"]["body"][0]["diffCi"] == [0.0, 0.0]


def test_matched_threshold_leaves_exactly_k_values_above():
    stat = np.array([1.0, 7.0, 3.0, 9.0, 5.0])
    for k in range(5):
        assert (stat > fs.matched_threshold(stat, k)).sum() == k
    assert fs.matched_threshold(stat, 5) == float("-inf")


def test_swing_measures_the_course_and_speed_range_after_a_step():
    _, vel = voyage(2, turn=200, noise=0.0)
    turn, speed = fs.swing(vel)
    np.testing.assert_allclose(turn, 90.0, atol=1e-6)
    np.testing.assert_allclose(speed, 0.0, atol=1e-9)
    turn, _ = fs.swing(vel, np.array([300, 210]))
    np.testing.assert_allclose(turn, [0.0, 57.0], atol=1e-6)


def test_run_reports_every_section_on_synthetic_windows():
    g1, v1 = voyage(8, seed=21, earth=(0.2, 0.0))
    g2, v2 = voyage(8, seed=22, turn=250, ship=(0.6, 0.0))            # 배를 따라 도는 속도: 땅의 좌표에서만 오경보
    gps, vel = np.concatenate([g1, g2]), np.concatenate([v1, v2])
    voy = np.array(["a"] * 8 + ["b"] * 8)
    t0 = np.tile(np.arange(8) * 270.0, 2)
    zone = np.array((["open"] * 4 + ["harbor"] * 2 + ["channel"] * 2) * 2)
    theta = {h: np.zeros((16, 2)) for h in fs.CAL_HOURS}
    theta[fs.CAL_HOURS[0]][8:] = [0.12, 0.0]                           # 6시간 보정은 눈금 오차를 안다
    used = {h: np.full(16, 5) for h in fs.CAL_HOURS}
    res = fs.run(None, b=50, data=(gps, vel, voy, t0, zone, theta, used, None), chunk=5,
                 h_zone={"open": 16.0, "harbor": 16.0, "channel": 16.0}, h_random=16.0)
    assert res["windows"] == {"all": 16, "open": 8, "harbor": 4, "channel": 4}
    assert res["manoeuvreWindows"]["all"]["k"] == 8
    va = res["sets"]["zone"]["all"]["variants"]
    assert va["earth"]["fa"]["k"] == 8 and va["earth"]["faManoeuvre"]["k"] == 8
    for name in ("body", "both", "cal6", "cal6both"):
        assert va[name]["fa"]["k"] == 0, name                       # 배의 좌표로 보거나 눈금을 맞추면 사라진다
    assert va["cal1"]["fa"]["k"] == 8                               # 1시간 보정에는 값을 주지 않았다
    assert va["earth"]["detect"][-1]["rate"] > 0.9 and va["both"]["detect"][-1]["rate"] > 0.9   # 1 m/s 위조는 둘 다 잡는다
    assert va["both"]["fa"]["diffCi"][1] < 0
    assert va["earth"]["matched"]["fa"]["k"] == 8 and len(va["both"]["matched"]["detect"]) == len(fs.RATES)
    assert res["mechanism"] is None and set(res["theta"]) == {"6", "1"}
    md = fs.report_md(res)
    for title in ("## 2. 맞춘 값", "## 3. 오경보", "## 4. 탐지율", "## 5. 오경보 수를 맞춘 탐지율", "## 7. 오경보"):
        assert title in md
