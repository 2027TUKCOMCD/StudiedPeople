"""tools/onboard_cal.py: 배 위에서 임계값을 맞추는 규칙(지난 창의 분위수, 한계, 수준 옮기기)과 길들이기 흔들림."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import onboard_cal as oc  # noqa: E402
import resample as rs  # noqa: E402


def test_conformal_picks_the_order_statistic():
    x = np.arange(1.0, 20.0)                       # 19개
    assert oc.conformal(x, 0.05) == 19.0           # ⌈20 × 0.95⌉ = 19번째
    assert oc.conformal(x, 0.5) == 10.0
    assert oc.conformal(x, 0.04) == math.inf       # ⌈20 × 0.96⌉ = 20번째는 없다
    rng = np.random.default_rng(0)                 # 바꿔 놓을 수 있는 표본이면 넘을 확률이 a 이하다
    draws = rng.normal(size=(20000, 40))
    over = draws[:, -1] > np.array([oc.conformal(r[:-1], 0.1) for r in draws])
    assert 0.08 < over.mean() <= 0.105


def test_fleet_thresholds_leave_the_own_voyage_out():
    voy = np.array(["a"] * 3 + ["b"] * 3)
    clean = {s: np.array([1.0, 2.0, 3.0, 10.0, 20.0, 30.0]) for s in rs.STATS}
    thr = oc.fleet_thresholds(clean, voy, a=0.5)
    np.testing.assert_array_equal(thr["cusum"], [20.0] * 3 + [2.0] * 3)       # a의 값은 b의 창에서만 나온다
    np.testing.assert_array_equal(thr["fused_h"], [30.0] * 3 + [3.0] * 3)     # 결합은 예산의 절반(0.25)을 쓴다


def test_history_holds_only_windows_that_ended_before_the_start():
    t0 = np.arange(10) * 270.0
    voy = np.array(["a"] * 10)
    hist = oc.history(voy, t0, hours=0.5, length=540)
    assert list(hist[0]) == [] and list(hist[1]) == []        # 바로 앞 창은 아직 끝나지 않았다
    assert list(hist[2]) == [0] and list(hist[9]) == [3, 4, 5, 6, 7]          # 지난 30분, 끝난 창만
    two = oc.history(np.array(["a", "b"] * 5), t0, hours=0.5, length=540)
    assert list(two[8]) == [2, 4, 6]                          # 다른 항해의 창은 쓰지 않는다


def test_trail_uses_past_windows_and_falls_back_when_few():
    n = 30
    t0 = np.arange(n) * 270.0
    voy = np.array(["a"] * n)
    x = np.arange(n, dtype=float)
    fleet = np.full(n, 99.0)
    thr, fb = oc.trail_one(x, voy, t0, fleet, hours=1.0, n_min=5, a=0.2)
    assert fb[:6].all() and not fb[6:].any()                  # 창 6은 끝난 창이 0~4뿐이다
    np.testing.assert_array_equal(thr[:6], 99.0)
    assert thr[6] == 4.0                                      # ⌈6 × 0.8⌉ = 5번째 = 4
    later = x.copy()
    later[20:] = 1e6                                          # 뒤의 값을 바꿔도 앞 임계값은 그대로다
    np.testing.assert_array_equal(oc.trail_one(later, voy, t0, fleet, hours=1.0, n_min=5, a=0.2)[0][:22], thr[:22])
    assert oc.min_windows(6.0) == 40 and oc.min_windows(3.0) == 20 and oc.min_windows(24.0, 1800) == 24


def test_bound_clips_and_reports_which_side():
    thr = {k: np.array([0.5, 5.0, 50.0]) for k in oc.KEYS}
    lo = {k: np.full(3, 1.0) for k in oc.KEYS}
    hi = {k: np.full(3, 10.0) for k in oc.KEYS}
    out, at_lo, at_hi = oc.bound_thresholds(thr, lo, hi)
    np.testing.assert_array_equal(out["cusum"], [1.0, 5.0, 10.0])
    np.testing.assert_array_equal(at_lo, [True, False, False])
    np.testing.assert_array_equal(at_hi, [False, False, True])


def test_zone_thresholds_use_other_voyages_of_the_same_zone():
    voy = np.array(["a"] * 4 + ["b"] * 4 + ["c"] * 4)
    zone = np.array(["open", "open", "harbor", "harbor"] * 3)
    x = np.array([1.0, 2.0, 30.0, 40.0, 3.0, 4.0, 50.0, 60.0, 5.0, 6.0, 70.0, 80.0])
    clean = {s: x for s in rs.STATS}
    fleet = {k: np.full(12, -1.0) for k in oc.KEYS}
    thr = oc.zone_thresholds(clean, voy, zone, fleet, a=0.5, n_min=4)
    # a의 넓은 바다 창은 b와 c의 넓은 바다 값 [3, 4, 5, 6]에서 정한다(⌈5 × 0.5⌉ = 3번째)
    np.testing.assert_array_equal(thr["cusum"][:4], [5.0, 5.0, 70.0, 70.0])
    np.testing.assert_array_equal(thr["cusum"][8:], [3.0, 3.0, 50.0, 50.0])
    few = oc.zone_thresholds(clean, voy, zone, fleet, a=0.5, n_min=5)                  # 다른 항해 창이 모자라면 fleet 값
    assert np.all(few["cusum"] == -1.0)


def test_floor_only_lifts_the_named_zones():
    thr = {k: np.array([1.0, 1.0, 9.0]) for k in oc.KEYS}
    floor = {k: np.array([5.0, 5.0, 5.0]) for k in oc.KEYS}
    out, at = oc.floor_thresholds(thr, floor, np.array(["open", "harbor", "harbor"]))
    np.testing.assert_array_equal(out["cusum"], [1.0, 5.0, 9.0])
    np.testing.assert_array_equal(at, [False, True, False])


def test_trail_same_zone_ignores_other_zone_history():
    n = 12
    voy, t0 = np.array(["a"] * n), np.arange(n) * 600.0
    zone = np.array(["open"] * 8 + ["harbor"] * 4)
    x = np.arange(n, dtype=float)
    fleet = np.full(n, -1.0)
    thr, fb = oc.trail_one(x, voy, t0, fleet, hours=6.0, n_min=2, a=0.5, length=540, same=zone)
    assert fb[8] and fb[9] and thr[8] == -1.0          # 항만에 막 들어온 창은 같은 해역의 지난 창이 없다
    assert not fb[10] and thr[10] == 9.0               # 지난 항만 창 [8, 9]의 ⌈3 × 0.5⌉ = 2번째
    both, fb2 = oc.trail_one(x, voy, t0, fleet, hours=6.0, n_min=2, a=0.5, length=540)
    assert not fb2[8] and both[8] == 4.0               # 해역을 가리지 않으면 넓은 바다 창 [0..7]을 쓴다
    share = oc.open_share(voy, t0, zone)
    assert np.isnan(share[0]) and share[8] == 1.0 and np.isclose(share[11], 8 / 11)


def test_matched_fixed_picks_the_lowest_threshold_within_the_count():
    clean = np.array([1.0, 2.0, 3.0, 4.0, 99.0])
    st = {"clean": {s: clean for s in rs.STATS}, "pre": {s: np.zeros((5, 1)) for s in rs.STATS},
          "post": {s: np.full((5, 1), 3.5) for s in rs.STATS}}
    mask = np.array([True, True, True, True, False])
    m = oc.matched_fixed(st, mask, 1)
    assert m["h"] == 3.0 and m["fa"]["k"] == 1 and m["detect"] == [1.0]        # 4만 넘고, 3.5까지 오르는 위조는 잡는다
    m0 = oc.matched_fixed(st, mask, 0)
    assert m0["h"] == 4.0 and m0["fa"]["k"] == 0 and m0["detect"] == [0.0] and m0["miss"] == [1.0]


def test_combine_takes_the_lower_threshold():
    a = {k: np.array([1.0, 9.0]) for k in oc.KEYS}
    b = {k: np.array([5.0, 5.0]) for k in oc.KEYS}
    np.testing.assert_array_equal(oc.combine(a, b)["cusum"], [1.0, 5.0])
    one = np.ones((2, 1))
    st = {"clean": {s: np.array([3.0, 7.0]) for s in rs.STATS},
          "pre": {s: one * 0.0 for s in rs.STATS}, "post": {s: one * np.array([[3.0], [7.0]]) for s in rs.STATS}}
    either = oc.outcomes(st, a)["cusum"][0] | oc.outcomes(st, b)["cusum"][0]           # 하나라도 넘으면 경보
    np.testing.assert_array_equal(oc.outcomes(st, oc.combine(a, b))["cusum"][0], either)


def test_aci_moves_the_level_only_after_a_window_ended():
    n = 12
    t0 = np.arange(n) * 270.0
    voy = np.array(["a"] * n + ["b"] * 100)
    ref = np.concatenate([np.zeros(n), np.arange(100.0)])             # a의 fleet 분포는 b의 0~99다
    own = np.concatenate([np.zeros(n), np.arange(100.0)])
    own[3] = 1e3                                                      # 창 3에서 경보
    t_all = np.concatenate([t0, np.arange(100) * 270.0])
    thr, lev = oc.aci_one(own, ref, voy, t_all, gamma=0.02, a=0.05, lo=0.01, hi=0.2)
    assert lev[0] == lev[1] == 0.05                                   # 끝난 창이 아직 없다
    assert np.isclose(lev[2], 0.051) and np.isclose(lev[4], 0.053)    # 조용한 창마다 0.02 × 0.05씩 느슨해진다
    assert np.isclose(lev[5], 0.053 + 0.02 * (0.05 - 1.0))            # 창 3의 경보는 창 5부터 반영된다
    assert thr[5] > thr[4]                                            # 수준이 내려가면 임계값이 올라간다
    always = own.copy()
    always[:n] = 1e3
    _, low = oc.aci_one(always, ref, voy, t_all, gamma=0.5, a=0.05, lo=0.01, hi=0.2)
    assert low[:n].min() == 0.01                                      # 아래 한계에서 멈춘다


def test_outcomes_follow_the_split_rule():
    one = np.ones((2, 1))
    st = {"clean": {s: np.array([1.0, 5.0]) for s in rs.STATS},
          "pre": {s: one * np.array([[1.0], [1.0]]) for s in rs.STATS},
          "post": {s: one * np.array([[9.0], [2.0]]) for s in rs.STATS}}
    thr = {k: np.array([3.0, 3.0]) for k in oc.KEYS}
    out = oc.outcomes(st, thr)
    np.testing.assert_array_equal(out["cusum"][0], [False, True])
    np.testing.assert_array_equal(out["cusum"][1][:, 0], [True, False])       # 시작 뒤에 넘어야 탐지다
    np.testing.assert_array_equal(out["cusum"][2][:, 0], [False, True])       # 창 1은 끝까지 경보가 없다(놓침)
    thr["fused_h"] = np.array([10.0, 10.0])                                    # 결합은 둘 중 하나만 넘어도 된다
    np.testing.assert_array_equal(oc.outcomes(st, thr)["fused"][1][:, 0], [True, False])
    np.testing.assert_array_equal(oc.outcomes(st, thr)["fused"][2][:, 0], [False, True])
    st["pre"]["rule"] = one * 4.0                                              # 시작 앞에 이미 넘었으면 탐지도 놓침도 아니다
    np.testing.assert_array_equal(oc.outcomes(st, thr)["fused"][1][:, 0], [False, False])
    np.testing.assert_array_equal(oc.outcomes(st, thr)["fused"][2][:, 0], [False, False])


def test_prime_offsets_continue_across_windows():
    off = oc.prime_offsets(np.array([0.0, 270.0]), 540, rate=0.2, period=300.0)
    np.testing.assert_allclose(off[0, 270:], off[1, :270])                     # 같은 시각이면 같은 값이다
    assert np.all(off[..., 1] == 0.0)
    assert np.isclose(np.abs(off[..., 0]).max(), 0.2 * 300.0 / (2 * math.pi), rtol=1e-3)
    assert np.isclose(np.abs(np.diff(off[0, :, 0])).max(), 0.2, rtol=1e-2)     # 속도 진폭이 rate다


def test_prime_gain_waits_then_grows():
    voy = np.array(["a", "a", "a", "b"])
    t0 = np.array([0.0, 3600.0, 7200.0, 500.0])
    g = oc.prime_gain(voy, t0, 600, wait_h=1.0, ramp_h=1.0)
    assert np.all(g[0] == 0.0) and g[1, 0] == 0.0 and np.isclose(g[1, 360], 0.1)      # 한 시간 기다린 뒤 한 시간에 걸쳐 자란다
    assert np.all(g[2] == 1.0)
    assert np.all(g[3] == 0.0)                                                         # 항해마다 자기 첫 창에서 센다
    off = oc.prime_offsets(t0, 600, rate=0.2, gain=g)
    assert np.all(off[0] == 0.0) and np.isclose(np.abs(off[2, :, 0]).max(), 0.2 * 300.0 / (2 * math.pi), rtol=1e-3)


def _windows(n, length, seed, sigma):
    rng = np.random.default_rng(seed)
    vel = np.zeros((n, length, 2))
    vel[..., 1] = 6.0
    cur = np.cumsum(rng.normal(0.0, sigma, size=(n, length, 2)), axis=1)
    gps = np.cumsum(vel + cur, axis=1) - (vel + cur) + rng.normal(0.0, 1.0, size=(n, length, 2))
    return gps, vel


def test_run_keeps_counts_and_matches_the_detector(tmp_path):
    n = 150
    gps, vel = _windows(n, oc.LENGTH, 3, 0.003)
    voy = np.array(["a"] * 50 + ["b"] * 50 + ["c"] * 50)
    t0 = np.tile(np.arange(50) * 270.0, 3)
    zone = np.array((["open"] * 30 + ["channel"] * 12 + ["harbor"] * 8) * 3)
    res = oc.run(str(tmp_path), b=40, perms=40, windows=(gps, vel, voy, t0, zone), rates=(0.5, 1.0), prime_rates=(0.3,),
                 prime_ramps=((0.3, 0.5, 0.5),))
    assert res["matchesDetector"] is True
    assert res["windows"] == n and res["zones"] == {"open": 90, "harbor": 24, "channel": 36}
    assert set(res["rules"]) == set(oc.RULES)
    for name in oc.RULES:
        cell = res["rules"][name]["cusum"]["all"]
        assert cell["fa"]["n"] == n and len(cell["detect"]) == 2
        assert res["rules"][name]["cusum"]["harbor"]["fa"]["n"] == 24
    assert res["thresholds"]["trail"]["fallback"] > 0.5                        # 40개가 차기 전에는 다른 항해 값이다
    split = res["historySplit"]["trail"]["all"]
    assert split["own"]["n"] + split["fleet"]["n"] == n
    cell = res["rules"]["trail"]["cusum"]["all"]
    assert cell["blind"] == cell["miss"][-1] and all(d + m <= 1.0 + 1e-9 for d, m in zip(cell["detect"], cell["miss"]))
    fixed = res["rules"]["sim"]["cusum"]["all"]["fa"]["rate"]
    primed = res["priming"][0]["rules"]["sim"]["cusum"]["all"]["fa"]["rate"]
    assert primed >= fixed                                                     # 흔들림은 고정 임계값의 경보를 늘린다
    both = res["rules"]["trailSim"]["cusum"]["all"]                            # 낮은 쪽을 쓰므로 놓침이 어느 쪽보다 많지 않다
    for name in ("trail", "simChannel"):
        other = res["rules"][name]["cusum"]["all"]
        assert both["fa"]["k"] >= other["fa"]["k"] and all(a <= b + 1e-9 for a, b in zip(both["miss"], other["miss"]))
    assert both["fa"]["k"] <= res["rules"]["trail"]["cusum"]["all"]["fa"]["k"] + res["rules"]["simChannel"]["cusum"]["all"]["fa"]["k"]
    ramp = res["priming"][1]
    assert ramp["waitHours"] == 0.5 and set(ramp["view"]) == {"full", "build"}
    assert ramp["view"]["full"]["trail"]["primed"]["n"] == ramp["view"]["full"]["trail"]["base"]["n"]
    assert set(res["priming"][0]["view"]) == {"full"}
    hsp = res["harbourSplit"]["trail"]
    assert hsp["fromOpen"]["n"] + hsp["ownOther"]["n"] + hsp["noHistory"]["n"] == hsp["all"]["n"] == res["zones"]["harbor"]
    assert hsp["fromOpen"]["n"] > 0                                            # 넓은 바다 30개 뒤에 들어온 항만 창
    for name in oc.HARBOUR_RULES:                                              # 사후 기준선은 오경보를 규칙보다 많이 내지 않는다
        assert res["harbourMatched"][name]["fa"]["k"] <= res["harbourSplit"][name]["all"]["k"]
    floor, plain = res["rules"]["trailFloor"]["cusum"], res["rules"]["trail"]["cusum"]
    assert floor["harbor"]["fa"]["k"] <= plain["harbor"]["fa"]["k"]            # 아래를 막으면 항만 오경보가 늘지 않는다
    for z in ("open", "channel"):
        assert floor[z]["fa"]["k"] == plain[z]["fa"]["k"]                      # 다른 해역은 그대로다
    assert {s["rule"] for s in res["sensitivity"]} == {"trail", "aci", "trailZone", "trailFloor"}
    md = oc.report_md(res)
    assert "길들이기" in md and "요약: 지난 창이 충분한 창에서" in md and "## 항만 접근" in md
