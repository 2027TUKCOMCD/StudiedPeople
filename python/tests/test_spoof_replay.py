"""tools/spoof_replay.py: 실제 위조 기록을 실측 항해에 얹기. 내려받은 자료 없이 만든 기록으로 시험한다."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import spoof_replay as sr  # noqa: E402

L = sr.LENGTH
R, PERIOD = 171.8, 3600.0
W = 2.0 * np.pi / PERIOD


def circle(n, cx=-163.0, cy=14.7, r=R, w=W, phase=0.3):
    """원을 따라 도는 1초 열(동, 북). w가 양수면 반시계다."""
    a = phase + w * np.arange(n)
    return cx + r * np.cos(a), cy + r * np.sin(a)


def record(w=W, total=sr.T1 - sr.T0, noise=0.0, seed=0):
    """조용히 서 있다가 송신 시작부터 원을 도는 두 수신기의 기록."""
    rng = np.random.default_rng(seed)
    rec = {}
    for m in (1, 2):
        e = np.full(total, -80.0 - m)
        n = np.full(total, -3.0)
        ce, cn = circle(total - sr.ONSET, w=w)
        e[sr.ONSET:], n[sr.ONSET:] = ce, cn
        rec[m] = {"e": e + rng.normal(0.0, noise, total), "n": n + rng.normal(0.0, noise, total),
                  "spd": np.zeros(total)}
    return rec


def test_load_record_keeps_the_last_row_of_each_second_and_skips_other_days(tmp_path):
    kx, ky = sr.metres_per_degree(sr.ORIGIN[0])
    rows = ["ts,node_id,module_id,fix_type,latitude,longitude,altitude,speed_knots,course",
            f"2025-09-16 16:00:00.100,1,1,2,{sr.ORIGIN[0]},{sr.ORIGIN[1]},0,0.0,0",
            f"2025-09-17 16:00:00.100,1,1,2,{sr.ORIGIN[0]},{sr.ORIGIN[1]},0,0.0,0",
            f"2025-09-17 16:00:00.900,1,1,2,{sr.ORIGIN[0] + 10.0 / ky},{sr.ORIGIN[1] + 20.0 / kx},0,1.0,0",
            f"2025-09-17 16:00:02.000,1,2,2,{sr.ORIGIN[0]},{sr.ORIGIN[1] - 5.0 / kx},0,,0",
            "2025-09-17 16:00:03.000,1,2,2,,,0,0.0,0",
            f"2025-09-17 20:00:00.000,1,1,2,{sr.ORIGIN[0]},{sr.ORIGIN[1]},0,0.0,0"]
    p = tmp_path / "gps.csv"
    p.write_text("\n".join(rows) + "\n", encoding="utf-8")
    rec = sr.load_record(str(p))
    assert sorted(rec) == [1, 2]
    np.testing.assert_allclose([rec[1]["e"][0], rec[1]["n"][0]], [20.0, 10.0], atol=1e-6)
    np.testing.assert_allclose(rec[1]["spd"][0], 0.514444)
    assert np.isnan(rec[1]["e"][1:]).all()                    # 20:00:00은 구간 밖이다
    np.testing.assert_allclose(rec[2]["e"][2], -5.0, atol=1e-6)
    assert np.isnan(rec[2]["spd"][2]) and np.isnan(rec[2]["e"][3])


def test_fill_gaps_joins_short_gaps_and_leaves_long_ones():
    v = np.arange(30, dtype=float)
    v[5] = np.nan
    v[10:19] = np.nan
    out, filled = sr.fill_gaps(v)
    assert filled == 1 and out[5] == 5.0
    assert np.isnan(out[10:19]).all()
    edge = np.array([np.nan, 1.0, 2.0, np.nan])
    out, filled = sr.fill_gaps(edge)
    assert filled == 0 and np.isnan(out[0]) and np.isnan(out[-1])


def test_describe_steady_recovers_the_circle():
    e, n = circle(6000)
    d = sr.describe_steady(e, n)
    np.testing.assert_allclose(d["center"], [-163.0, 14.7], atol=1e-6)
    np.testing.assert_allclose([d["radius"], d["period"], d["speed"]], [R, PERIOD, W * R], rtol=1e-9)
    assert d["omega"] > 0 and d["radialStd"] < 1e-6 and d["alongStd"] < 1e-6
    np.testing.assert_allclose(d["speed60"]["median"], 2.0 * R * np.sin(W * 30.0) / 60.0, rtol=1e-9)


def test_rotate_turns_a_bearing():
    north = np.array([0.0, 1.0])
    np.testing.assert_allclose(sr.rotate(north, np.pi / 2.0), [1.0, 0.0], atol=1e-12)      # 북에서 동으로
    np.testing.assert_allclose(sr.rotate(north, np.radians(30.0)), [0.5, np.sqrt(3) / 2.0], atol=1e-12)


def test_tangent_bearing_follows_the_direction_of_travel():
    for w in (W, -W):
        e, n = circle(2000, w=w)
        brg = sr.tangent_bearing(e[:-1], n[:-1], -163.0, 14.7, w)
        step = np.stack([np.diff(e), np.diff(n)], axis=-1)
        went = np.arctan2(step[:, 0], step[:, 1])
        np.testing.assert_allclose(np.angle(np.exp(1j * (went - brg))), 0.0, atol=abs(w))


def test_arc_starts_along_the_given_bearing_and_bends_like_the_record():
    start = np.array([60, 200])
    ang = np.array([0.4, 3.0])
    for w in (W, -W):
        d = sr.arc_shape(L, start, ang, R, w)
        assert (d[0, :61] == 0).all() and (d[1, :201] == 0).all()
        for i in range(2):
            first = d[i, start[i] + 1] - d[i, start[i]]
            np.testing.assert_allclose(np.arctan2(first[0], first[1]), ang[i] - w / 2.0, atol=1e-9)
            np.testing.assert_allclose(np.hypot(*np.diff(d[i, start[i]:], axis=0).T), 2.0 * R * np.sin(abs(w) / 2.0))
            late = d[i, start[i] + 201] - d[i, start[i] + 200]
            turned = np.angle(np.exp(1j * (np.arctan2(late[0], late[1]) - np.arctan2(first[0], first[1]))))
            np.testing.assert_allclose(turned, -w * 200.0, atol=1e-9)       # 반시계로 돌면 방위가 준다


def test_replay_of_a_perfect_circle_equals_the_arc():
    rec = record()
    steady = {m: sr.describe_steady(*[rec[m][k][slice(*sr.STEADY[m])] for k in ("e", "n")]) for m in (1, 2)}
    rng = np.random.default_rng(3)
    n = 12
    start = rng.integers(60, 241, size=n)
    ang = rng.uniform(0.0, 2.0 * np.pi, size=n)
    disp, used = sr.shapes(n, L, start, ang, rec, steady)
    assert set(disp) == set(sr.SHAPES)
    for name in ("rec1", "rec2"):
        np.testing.assert_allclose(disp[name], disp["arc"], atol=1e-6)
        assert used[name].min() >= 0
    for name in sr.SHAPES:                                   # 위조가 시작되기 전에는 아무것도 더하지 않는다
        for i in range(n):
            assert (disp[name][i, :start[i] + 1] == 0).all()
    net = np.hypot(disp["ramp"][:, -1, 0], disp["ramp"][:, -1, 1])
    np.testing.assert_allclose(net, sr.RATE * (L - 1 - start))
    np.testing.assert_allclose(np.arctan2(disp["ramp"][:, -1, 0], disp["ramp"][:, -1, 1]),
                               np.angle(np.exp(1j * ang)), atol=1e-9)


def test_onset_replay_uses_the_record_from_the_start_of_transmission():
    rec = record()
    rec[2]["e"][sr.ONSET + 40:sr.ONSET + 50] = np.nan        # 긴 빈 값은 그대로 둔다
    rec[2]["n"][sr.ONSET + 40:sr.ONSET + 50] = np.nan
    steady = {m: sr.describe_steady(*[rec[m][k][slice(*sr.STEADY[m])] for k in ("e", "n")]) for m in (1, 2)}
    start = np.array([100])
    disp, _ = sr.shapes(1, L, start, np.array([0.0]), rec, steady)
    d = disp["onset"][0]
    assert np.isnan(d[140:150]).all() and np.isfinite(d[150:]).all()
    want_e = rec[2]["e"][sr.ONSET + 60] - rec[2]["e"][sr.ONSET]
    np.testing.assert_allclose(d[160, 0], want_e, atol=1e-9)
    st = sr.shape_stats(disp, start)
    assert np.isfinite(st["onset"]["maxStep"]["median"])


def test_compare_reports_the_difference_from_the_ramp():
    rng = np.random.default_rng(5)
    n = 24
    vel = np.tile(np.array([0.0, 5.0]), (n, L, 1))
    gps = np.cumsum(vel, axis=1) + rng.normal(0.0, 0.3, size=(n, L, 2))
    voy = np.array(["a"] * 12 + ["b"] * 12)
    t0 = np.tile(np.arange(12) * 270.0, 2)
    zone = np.array(["open"] * 12 + ["channel"] * 12)
    start = np.full(n, 100)
    ang = np.full(n, np.pi / 2.0)
    tau = np.maximum(np.arange(L)[None, :] - start[:, None], 0)[..., None]
    east = np.array([1.0, 0.0])
    disp = {"ramp": 1.0 * tau * east, "arc": 0.0 * tau * east}
    out = sr.compare(gps, vel, voy, t0, zone, disp, start, {"open": 16.0, "harbor": 16.0, "channel": 16.0}, b=50)
    assert out["falseAlarm"]["all"]["k"] == 0
    ramp, still = out["shapes"]["ramp"]["all"], out["shapes"]["arc"]["all"]
    assert ramp["k"] == n and still["k"] == 0
    assert still["onlyRamp"] == n and still["onlyThis"] == 0
    assert "diffCi" in still and "diffCi" not in ramp
    assert out["shapes"]["ramp"]["open"]["n"] == 12 and ramp["delay"]["median"] > 0


def test_static_timeline_alarms_after_the_start_and_stays_quiet_before():
    rec = record(noise=0.02)
    out = sr.static_timeline(rec[1]["e"], rec[1]["n"], "random")
    assert set(out) == set(sr.KINDS)
    assert out["cusum"]["alarm"] is not None and out["cusum"]["alarm"] > 0
    still = {k: np.full(sr.T1 - sr.T0, v) for k, v in (("e", -80.0), ("n", -3.0))}
    quiet = sr.static_timeline(still["e"], still["n"], "random")
    assert all(v["alarm"] is None for v in quiet.values())


def test_static_timeline_reports_a_reacquisition_alarm():
    e = np.full(sr.T1 - sr.T0, -80.0)
    n = np.full(sr.T1 - sr.T0, -3.0)
    e[sr.ONSET + 30:sr.ONSET + 70] = np.nan
    n[sr.ONSET + 30:sr.ONSET + 70] = np.nan
    e[sr.ONSET + 70:] += 2000.0                               # 끊겼다가 2 km 떨어진 곳에서 돌아온다
    out = sr.static_timeline(e, n, "random")
    assert all(v["alarm"] == 70 and v["reacq"] for v in out.values())


def test_report_lists_every_shape_and_zone():
    rec = record(noise=0.05, seed=2)
    rng = np.random.default_rng(7)
    n = 16
    vel = np.tile(np.array([0.0, 5.0]), (n, L, 1))
    gps = np.cumsum(vel, axis=1) + rng.normal(0.0, 0.3, size=(n, L, 2))
    data = (gps, vel, np.array(["a"] * 8 + ["b"] * 8), np.tile(np.arange(8) * 270.0, 2),
            np.array(["open"] * 6 + ["harbor"] * 4 + ["channel"] * 6))
    res = sr.run(None, None, b=20, data=data, rec=rec)
    assert res["schema"] == sr.SCHEMA and res["windows"]["all"] == n
    np.testing.assert_allclose(res["record"]["steady"]["1"]["speed"], W * R, rtol=1e-3)
    md = sr.report_md(res)
    for name in sr.SHAPES:
        assert md.count(sr.SN[name]) == 9                    # 모양 표 하나와 해역 표 넷이 둘
    for z in ("전체", "넓은 바다", "항만 접근", "좁은 수로"):
        assert f"### {z}" in md
    assert "18:17:30~20:00:00" in md and "송신 시작 17:00:00" in md
    assert set(res["kinds"]) == set(sr.KINDS) and "오경보(위조 없음)" in md


def test_compare_kinds_matches_the_cusum_trace_and_picks_the_zone_profile():
    rng = np.random.default_rng(9)
    n = 20
    vel = np.tile(np.array([0.0, 5.0]), (n, L, 1))
    gps = np.cumsum(vel, axis=1) + rng.normal(0.0, 0.3, size=(n, L, 2))
    voy = np.array(["a"] * 10 + ["b"] * 10)
    t0 = np.tile(np.arange(10) * 270.0, 2)
    zone = np.array(["open"] * 10 + ["channel"] * 10)
    start = np.full(n, 100)
    tau = np.maximum(np.arange(L)[None, :] - start[:, None], 0)[..., None]
    disp = {"ramp": 0.5 * tau * np.array([1.0, 0.0]), "arc": 0.0 * tau * np.array([1.0, 0.0])}
    out = sr.compare_kinds(gps, vel, voy, t0, zone, disp, start, b=20)
    trace = sr.compare(gps, vel, voy, t0, zone, disp, start, sr.pa.zone_thresholds(), b=20)
    for z in ("all", "open", "channel"):
        assert out["cusum"]["shapes"]["ramp"][z]["k"] == trace["shapes"]["ramp"][z]["k"]
        assert out["cusum"]["falseAlarm"][z]["k"] == trace["falseAlarm"][z]["k"]
    assert out["cusum"]["shapes"]["arc"]["all"]["k"] == 0
    assert out["cusum"]["shapes"]["ramp"]["open"]["k"] >= out["cusum"]["shapes"]["ramp"]["channel"]["k"]


def test_step_lag_counts_alarms_that_follow_the_jump():
    disp = np.zeros((4, L, 2))
    disp[0, 200:, 0] = 25.0            # 뜀이 든 창, 뜀 4초 뒤 경보
    disp[1, 200:, 0] = 25.0            # 뜀이 든 창, 뜀보다 앞선 경보
    disp[2, 200:, 0] = 25.0            # 뜀이 든 창, 경보 없음
    disp[3, 100:, 0] = 5.0             # 뜀이 없는 창, 경보 있음
    disp[2, 300, :] = np.nan           # 빈 값은 뜀으로 세지 않는다
    alarm = np.array([204.0, 150.0, np.nan, 300.0])
    out = sr.step_lag(alarm, disp, np.full(4, 100))
    assert out["windows"] == 3
    assert out["detected"] == 3
    assert out["withStep"] == 2
    assert out["afterStep"] == 1
    assert out["within10"] == 1
    assert out["lagMedian"] == 4.0
