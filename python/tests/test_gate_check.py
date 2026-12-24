"""tools/gate_check.py: 변침 구간에서 쉬는 동안의 위치 검사."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import frame_split as fs  # noqa: E402
import gate_check as gc  # noqa: E402
import manoeuvre_gate as mg  # noqa: E402

L = gc.LENGTH
H = 16.0
EAST = np.pi / 2.0


def unit(deg):
    h = np.radians(deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def voyage(n, seed=0, turn=None, ship=(0.0, 0.0), current=(0.0, 0.0), noise=0.5, speed=5.0, length=L):
    """5 m/s로 가는 배. turn 스텝에서 30초 동안 90도 돈다. ship은 배를 따라 도는 속도(선수, 우현), current는 조류다."""
    rng = np.random.default_rng(seed)
    hdg = np.zeros(length)
    if turn is not None:
        hdg[turn:] = np.minimum(90.0, 3.0 * (np.arange(length - turn) + 1))
    h = unit(hdg)
    vel = np.tile(speed * h, (n, 1, 1))
    true = speed * h + ship[0] * h + ship[1] * fs.perp(h) + np.array(current)
    gps = np.cumsum(np.tile(true, (n, 1, 1)), axis=1) + rng.normal(0.0, noise, size=(n, length, 2))
    return gps - gps[:, :1], vel


def span(n, *parts, length=L):
    f = np.zeros((n, length), dtype=bool)
    for lo, hi in parts:
        f[:, lo:hi] = True
    return f


def test_hold_trace_is_the_one_of_the_gate_tool():
    gps, vel = voyage(4, seed=1, turn=150, ship=(0.6, 0.0))
    flag = span(4, (157, 457))
    g, dist, sp = gc.trace_checked(gps, vel, flag, chunk=3)
    np.testing.assert_array_equal(g, mg.trace_gated(gps, vel, flag, "hold", chunk=3))
    assert not dist[~flag].any() and not sp[~flag].any()
    np.testing.assert_array_equal(sp[0, 157:457], np.arange(300.0))
    assert (dist[:, 157] == 0).all()


def test_check_starts_at_the_end_of_the_warm_up_when_the_flag_is_already_on():
    gps, vel = voyage(2, seed=2)
    _, dist, sp = gc.trace_checked(gps, vel, span(2, (0, 100)))
    assert not sp[:, :gc.WARMUP + 1].any() and not dist[:, :gc.WARMUP + 1].any()
    np.testing.assert_array_equal(sp[0, gc.WARMUP:100], np.arange(100.0 - gc.WARMUP))


def test_check_restarts_at_every_rising_edge():
    gps, vel = voyage(2, seed=3, current=(0.3, 0.0))
    _, dist, sp = gc.trace_checked(gps, vel, span(2, (100, 200), (300, 400)))
    assert sp[0, 199] == 99 and sp[0, 250] == 0 and sp[0, 300] == 0 and sp[0, 399] == 99
    assert (dist[:, 300] == 0).all()


def test_check_stays_inside_the_allowance_under_a_steady_current():
    gps, vel = voyage(6, seed=4, current=(0.4, -0.2))
    _, dist, sp = gc.trace_checked(gps, vel, span(6, (150, 450)))
    assert dist.max() < 15.0
    for drift in gc.DRIFTS.values():
        assert not gc.over_allowance(dist, sp, drift).any()


def test_check_catches_a_drift_that_starts_with_the_gate():
    gps, vel = voyage(5, seed=5, noise=0.2)
    flag = span(5, (150, 450))
    start = np.full(5, 150)
    fast = fs.spoofed(gps, start, np.full(5, EAST), 1.0)
    g, dist, sp = gc.trace_checked(fast, vel, flag)
    pos = gc.over_allowance(dist, sp, gc.DRIFTS["p"])
    idx, by_check = gc.first_alarm(g, H, pos)
    # 1.0 × T가 30 + 0.25 × T를 넘는 때는 T = 40 s다
    assert (np.abs(idx - 190) <= 3).all() and by_check.all()
    late, _ = gc.first_alarm(g, H)
    assert ((late < 0) | (late >= 450)).all()                  # 검사가 없으면 표시가 꺼진 뒤에야 경보가 난다
    slow = fs.spoofed(gps, start, np.full(5, EAST), 0.2)
    _, dist, sp = gc.trace_checked(slow, vel, flag)
    assert not gc.over_allowance(dist, sp, gc.DRIFTS["p"]).any()   # 허용 속도보다 느린 위조는 넘지 못한다


def test_first_alarm_takes_the_earlier_check_and_says_which_one_it_was():
    g = np.array([[0.0, 5.0, 20.0, 20.0], [0.0, 0.0, 0.0, 0.0], [0.0, 20.0, 20.0, 20.0], [0.0, 0.0, 20.0, 0.0]])
    pos = np.array([[0, 1, 0, 0], [0, 0, 0, 0], [0, 1, 1, 1], [0, 0, 0, 1]], dtype=bool)
    idx, by_check = gc.first_alarm(g, H, pos)
    np.testing.assert_array_equal(idx, [1, -1, 1, 2])
    np.testing.assert_array_equal(by_check, [True, False, False, False])
    idx, by_check = gc.first_alarm(g, np.array([H, H, 30.0, H]))
    np.testing.assert_array_equal(idx, [2, -1, -1, 2])
    assert not by_check.any()


def test_loo_thresholds_count_the_check_against_the_budget():
    stat = np.concatenate([np.arange(10.0), 100.0 + np.arange(10.0)])
    zone = np.array(["open"] * 20)
    voy = np.array(["a"] * 10 + ["b"] * 10)
    pos = np.zeros(20, dtype=bool)
    rate = {"open": 0.2, "harbor": 0.0, "channel": 0.0}
    h = gc.loo_thresholds(stat, pos, zone, voy, rate)
    np.testing.assert_array_equal(h, mg.loo_thresholds(stat, zone, voy, rate))
    assert h[0] == 107.0 and h[10] == 7.0                       # 다른 항해에서 2개가 넘는 값
    pos[19] = True                                              # b의 창 하나에서 위치 검사가 넘는다
    h = gc.loo_thresholds(stat, pos, zone, voy, rate)
    assert h[0] == 107.0 and h[10] == 7.0                       # 남은 9개 가운데 1개(108)가 넘는 값
    pos[[17, 18]] = True                                        # 위치 검사만으로 목표(2개)를 넘는다
    h = gc.loo_thresholds(stat, pos, zone, voy, rate)
    assert np.isinf(h[:10]).all() and (h[10:] == 7.0).all()


def test_check_stat_is_the_smallest_allowed_speed_that_stays_silent():
    dist = np.array([[0.0, 40.0, 90.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 10.0, 20.0, 30.0]])
    sp = np.array([[0.0, 10.0, 20.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 1.0, 2.0, 3.0]])
    stat = gc.check_stat(dist, sp)
    assert stat[0] == 3.0 and np.isneginf(stat[1]) and stat[2] == 0.0
    for drift in (0.5, 2.9, 3.0, 3.1):
        np.testing.assert_array_equal(gc.over_allowance(dist, sp, drift).any(axis=1), stat > drift)
    per = np.array([2.9, 0.0, -1.0])                            # 창마다 다른 허용 속도
    np.testing.assert_array_equal(gc.over_allowance(dist, sp, per).any(axis=1), stat > per)


def test_loo_split_gives_the_check_half_of_the_budget():
    stat = np.concatenate([np.arange(20.0), 100.0 + np.arange(20.0)])
    check = np.concatenate([np.linspace(0.0, 0.19, 20), np.linspace(0.3, 0.49, 20)])[::-1].copy()
    zone = np.array(["open"] * 40)
    voy = np.array(["a"] * 20 + ["b"] * 20)
    d, h = gc.loo_split(stat, check, zone, voy, {"open": 0.2, "harbor": 0.0, "channel": 0.0})
    for mine, other in ((voy == "a", voy == "b"), (voy == "b", voy == "a")):
        dv, hv = d[mine][0], h[mine][0]
        assert (d[mine] == dv).all() and (h[mine] == hv).all()
        pos = check[other] > dv
        assert pos.sum() == 2                                   # 목표 4개의 절반
        assert (pos | (stat[other] > hv)).sum() == 4            # 둘을 합쳐 목표와 같다
    # 검사가 돌지 않은 창뿐이면 허용 속도는 0이고 누적 임계값이 목표를 다 쓴다
    d, h = gc.loo_split(stat, np.full(40, -np.inf), zone, voy, {"open": 0.2, "harbor": 0.0, "channel": 0.0})
    assert (d == 0.0).all() and h[0] == 115.0 and h[20] == 15.0


def test_run_reports_every_section_on_synthetic_windows():
    g1, v1 = voyage(8, seed=21, current=(0.2, 0.1))
    g2, v2 = voyage(8, seed=22, turn=150, ship=(0.6, 0.0))            # 변침 뒤에 겉보기 조류가 0.85 m/s 바뀐다
    gps, vel = np.concatenate([g1, g2]), np.concatenate([v1, v2])
    voy = np.array(["a"] * 8 + ["b"] * 8)
    t0 = np.tile(np.arange(8) * 270.0, 2)
    zone = np.array((["open"] * 4 + ["harbor"] * 2 + ["channel"] * 2) * 2)
    flags = {"300": np.concatenate([span(8), span(8, (157, 457))]), "120": np.concatenate([span(8), span(8, (157, 277))])}
    res = gc.run(None, b=50, data=(gps, vel, voy, t0, zone, flags), chunk=5,
                 h_zone={"open": H, "harbor": H, "channel": H})
    assert res["windows"] == {"all": 16, "open": 8, "harbor": 4, "channel": 4}
    ck = res["check"]["300"]["all"]
    assert ck["gated"]["k"] == 8
    assert ck["alarm"]["p"]["k"] == 8 and ck["ofGated"]["p"]["rate"] == 1.0   # 배에 붙은 오차가 검사를 넘긴다
    assert 0.5 < ck["rate"]["median"] < 0.9
    assert ck["ofEarly"]["n"] == 0 and ck["ofLate"]["k"] == 8             # 표시는 모두 워밍업 뒤에 켜진다
    for name, names in (("zone", set(gc.VARIANTS)), ("loo", set(gc.SPECS))):
        va = res["sets"][name]["all"]
        assert set(va) == names
        assert all(len(va[v]["detect"]) == len(gc.RATES) == len(va[v]["byCheck"]) for v in va)
    va = res["sets"]["zone"]["all"]
    assert va["earth"]["fa"]["k"] == 8 and va["hold300"]["fa"]["k"] < 8
    assert va["hold300p"]["fa"]["k"] == 8 and va["hold300p"]["faCheck"]["k"] >= 1
    assert va["earth"]["cusumOff"]["k"] == 0
    assert va["earth"]["detect"][-1]["rate"] > 0.9
    tm = res["timed"]["zone"]["all"]["300"]
    assert tm["windows"] == 8 and set(tm["variants"]) == set(gc.TIMED_KEYS["300"])
    assert set(res["timed"]["loo"]["all"]["120"]["variants"]) == set(gc.TIMED_KEYS["120"]) | {"holdq"}
    assert set(res["split"]["drift"]) == set(gc.SPLIT) and res["split"]["drift"]["hold300q"]["all"]["n"] == 16
    assert tm["variants"]["holdp"]["benign"]["k"] == 8
    assert len(tm["variants"]["holdp"]["offset"]) == len(gc.RATES)
    md = gc.report_md(res)
    assert "## 1. 위조가 없을 때 위치 검사만의 경보" in md
    assert "## 4. 변침에 맞춘 위조: 지금의 임계값" in md and "## 7. 변침에 맞춘 위조: 다른 항해로 고른 임계값" in md
    assert "## 8. 다른 항해로 고른 허용 속도" in md and "위치 검사(허용 속도를 고름)" in md
