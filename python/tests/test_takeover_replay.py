"""tools/takeover_replay.py: 수신기가 붙잡히는 구간을 실측 항해에 얹기. 내려받은 자료 없이 만든 기록으로 시험한다."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import spoof_replay as sr  # noqa: E402
import takeover_replay as tr  # noqa: E402

L = tr.LENGTH
LAT0, LON0 = 69.275, 15.967
T_START = 14 * 3600 + 50 * 60                                # 파일의 첫 초(14:50:00)


def write_pvt(path, e, n, fix=None, skip=(), scaled=True):
    """동, 북(m)의 1초 열을 nav_pvt.csv로 쓴다. skip의 초는 줄을 뺀다."""
    kx, ky = sr.metres_per_degree(LAT0)
    fix = np.full(len(e), 3) if fix is None else fix
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("timestamp,identity,real_time,fixType,hAcc,lat,lon,numSV\n")
        for i in range(len(e)):
            if i in skip:
                continue
            s = T_START + i
            clock = f"2024-09-11 {s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}.800000"
            lat, lon = float(LAT0 + n[i] / ky), float(LON0 + e[i] / kx)
            if scaled:
                lat, lon = lat * 1e-7, lon * 1e-7
            f.write(f",NAV-PVT,{clock},{int(fix[i])},{0.2 + 0.01 * (i % 5)},{lat!r},{lon!r},{30 - i % 3}\n")


def drag(total=1200, onset=400, speed=0.5, jump_at=None, noise=0.0, seed=0):
    """onset초부터 동쪽으로 speed m/s. jump_at(시작 뒤 초)부터 500 m 건너뛴다."""
    rng = np.random.default_rng(seed)
    t = np.arange(total)
    e = speed * np.maximum(t - onset, 0) + rng.normal(0.0, noise, total)
    n = rng.normal(0.0, noise, total)
    if jump_at is not None:
        e[onset + jump_at:] += 500.0
    return e, n


def clock(sec):
    s = T_START + sec
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def segment(**kw):
    e, n = drag(**kw)
    valid = np.ones(e.size, dtype=bool)
    onset = kw.get("onset", 400)
    lead = min(tr.LEAD, onset)
    sl = slice(onset - lead, onset + L)
    return {"lead": lead, "padded": 0, "filled": 0, "e": e[sl], "n": n[sl], "valid": valid[sl],
            "hacc": np.full(lead + L, 0.2), "nsv": np.full(lead + L, 30.0)}


def test_scaled_coordinates_come_back_as_degrees():
    assert tr._degrees(6.92123919e-06) == pytest.approx(69.2123919)
    assert tr._degrees(69.2123919) == 69.2123919
    assert tr.clock_to_second("14:57:35") == 14 * 3600 + 57 * 60 + 35


def test_load_pvt_makes_a_one_second_grid(tmp_path):
    e, n = drag(total=120, onset=60)
    fix = np.full(120, 3)
    fix[10:13] = 0
    p = str(tmp_path / "a" / "nav_pvt.csv")
    write_pvt(p, e, n, fix=fix, skip={20, 21})
    pvt = tr.load_pvt(p)
    assert pvt["t0"] == T_START and pvt["lat"].size == 120
    assert not pvt["valid"][10:13].any() and not pvt["valid"][20:22].any()
    assert pvt["valid"].sum() == 120 - 5
    assert pvt["lat"][0] == pytest.approx(LAT0, abs=1e-6) and np.isnan(pvt["lat"][20])
    assert pvt["nsv"][1] == 29 and np.isnan(pvt["nsv"][20])


def test_find_pvt_takes_the_stationary_scenario_only(tmp_path):
    e, n = drag(total=10, onset=5)
    for state in ("stationary", "dynamic"):
        write_pvt(str(tmp_path / "Spoofing" / state / "Medium" / "Bands" / "2.3.15,2.3.12" / "nav_pvt.csv"), e, n)
    hit = tr.find_pvt(str(tmp_path), "2.3.15,2.3.12")
    assert "stationary" in hit.split(os.sep)
    with pytest.raises(SystemExit):
        tr.find_pvt(str(tmp_path), "2.3.15")


def test_hold_repeats_the_last_valid_value():
    v = np.array([np.nan, 1.0, np.nan, np.nan, 4.0, np.nan])
    valid = np.array([False, True, False, False, True, False])
    np.testing.assert_allclose(tr.hold(v, valid), [1.0, 1.0, 1.0, 1.0, 4.0, 4.0])


def test_cut_segment_measures_from_the_position_before_the_start(tmp_path):
    e, n = drag(total=1200, onset=400, speed=0.5)
    p = str(tmp_path / "nav_pvt.csv")
    write_pvt(p, e + 12.0, n - 7.0)
    seg = tr.cut_segment(tr.load_pvt(p), clock(400))
    assert seg["lead"] == tr.LEAD and seg["padded"] == 0 and seg["e"].size == tr.LEAD + L
    assert abs(seg["e"][seg["lead"]]) < 0.01 and abs(seg["n"][seg["lead"]]) < 0.01
    assert seg["e"][seg["lead"] + 100] == pytest.approx(50.0, abs=0.01)


def test_cut_segment_joins_short_gaps_and_keeps_long_ones(tmp_path):
    e, n = drag(total=1200, onset=400, speed=0.5)
    fix = np.full(1200, 3)
    fix[500:508] = 0                                         # 여덟 초: 잇지 않는다
    p = str(tmp_path / "nav_pvt.csv")
    write_pvt(p, e, n, fix=fix, skip={450, 451})             # 두 초: 잇는다
    seg = tr.cut_segment(tr.load_pvt(p), clock(400))
    lead = seg["lead"]
    assert seg["filled"] == 2 and seg["e"][lead + 50] == pytest.approx(25.0, abs=0.01)
    assert np.isnan(seg["e"][lead + 100:lead + 108]).all() and not seg["valid"][lead + 100:lead + 108].any()
    assert seg["valid"].sum() == seg["valid"].size - 8
    he, hn = tr.held(seg)
    assert he.size == L and he[103] == pytest.approx(49.5, abs=0.01)
    d = tr.describe_segment(seg)
    assert d["endWhy"] == "lost" and d["span"] == 99 and d["missing"] == 8 and d["filled"] == 2


def test_cut_segment_shortens_the_lead_and_pads_the_tail(tmp_path):
    e, n = drag(total=700, onset=100, speed=0.2)
    p = str(tmp_path / "nav_pvt.csv")
    write_pvt(p, e, n)
    seg = tr.cut_segment(tr.load_pvt(p), clock(100))
    assert seg["lead"] == 100
    seg = tr.cut_segment(tr.load_pvt(p), clock(300))
    assert seg["padded"] == 300 + L - 700 and seg["e"].size == tr.LEAD + L
    assert seg["e"][-1] == seg["e"][-1 - seg["padded"]]
    with pytest.raises(SystemExit):
        tr.cut_segment(tr.load_pvt(p), clock(30))            # 앞의 조용한 구간이 60초보다 짧다
    with pytest.raises(SystemExit):
        tr.cut_segment(tr.load_pvt(p), clock(600))           # 뒤가 창의 절반보다 짧다


def test_span_ends_before_the_first_jump():
    d = tr.describe_segment(segment(speed=0.5, jump_at=200))
    assert d["span"] == 199 and d["endWhy"] == "jump" and d["end"] == 200
    assert d["net"] == pytest.approx(99.5) and d["meanSpeed"] == pytest.approx(0.5)
    assert d["bearing"] == pytest.approx(90.0) and d["maxStep"] == pytest.approx(0.5)
    assert d["replayNet"] == pytest.approx(99.5) and d["replaySpeed"] == pytest.approx(0.5)
    assert d["lastMinuteRate"] == pytest.approx(0.5) and d["path"] == pytest.approx(99.5)
    assert d["afterEnd"] > 500.0 and d["perMinute"] == pytest.approx([30.0, 60.0, 90.0])


def test_span_ends_when_the_fix_is_lost_or_at_the_largest_displacement():
    seg = segment(speed=0.3)
    seg["valid"][seg["lead"] + 150:seg["lead"] + 160] = False
    seg["e"][seg["lead"] + 150:seg["lead"] + 160] = np.nan
    d = tr.describe_segment(seg)
    assert d["endWhy"] == "lost" and d["span"] == 149 and d["missing"] == 10
    back = segment(speed=0.2)
    lead = back["lead"]
    back["e"][lead + 180:] = np.linspace(36.0, 0.0, L - 180)   # 되돌아온다
    d = tr.describe_segment(back)
    assert d["endWhy"] is None and d["end"] is None and d["span"] == 180 and d["afterEnd"] is None


def test_an_onset_away_from_the_quiet_median_does_not_shift_the_replay():
    """시작 초의 위치가 앞 60초의 중앙값과 다르면 두 기준의 변위가 다르다. 얹는 모양은 시작 초에서 잰다."""
    seg = segment(speed=0.2, jump_at=200)
    lead = seg["lead"]
    seg["e"][lead - 3:] += 3.0                               # 시작 직전에 동쪽으로 3 m
    seg["n"][lead - 3:] -= 4.0                               # 남쪽으로 4 m
    d = tr.describe_segment(seg)
    span = d["span"]
    assert span == 199 and d["net"] == pytest.approx(np.hypot(0.2 * 199 + 3.0, 4.0))
    assert d["replayNet"] == pytest.approx(0.2 * 199) and d["replayBearing"] == pytest.approx(90.0)
    assert d["bearing"] != pytest.approx(90.0, abs=1.0)
    start, ang = np.array([100, 150]), np.radians([30.0, 200.0])
    disp = tr.shapes(L, start, ang, {"x": seg}, {"x": d})
    for i in range(2):
        np.testing.assert_allclose(disp["rec:x"][i, start[i]], 0.0, atol=1e-12)
        np.testing.assert_allclose(disp["rec:x"][i, start[i] + span], disp["line:x"][i, start[i] + span], atol=1e-9)
        np.testing.assert_allclose(disp["knots:x"][i, start[i] + span], disp["line:x"][i, start[i] + span], atol=1e-9)


def test_a_missing_fix_at_the_onset_or_a_zero_span_is_refused():
    seg = segment(speed=0.2)
    seg["valid"][seg["lead"]] = False
    seg["e"][seg["lead"]] = np.nan
    with pytest.raises(SystemExit):
        tr.find_span(seg)
    flat = segment(speed=0.0)
    with pytest.raises(SystemExit):
        tr.find_span(flat)


def test_knot_path_keeps_the_speed_profile_and_drops_the_jitter():
    e, n = drag(total=L, onset=0, speed=0.5, noise=0.0)
    ke, kn = tr.knot_path(e, n, 300)
    np.testing.assert_allclose(ke, e, atol=1e-9)             # 곧은 기록은 그대로다
    rng = np.random.default_rng(3)
    noisy_e, noisy_n = e + rng.normal(0.0, 1.0, L), n + rng.normal(0.0, 1.0, L)
    ke, kn = tr.knot_path(noisy_e, noisy_n, 300)
    assert ke[0] == noisy_e[0] and kn[0] == noisy_n[0]       # 시작의 변위는 0이다
    assert np.abs(np.diff(ke[:301], 2)).max() < 0.2          # 마디 사이는 곧다
    assert np.std(np.diff(ke[:301])) < 0.2 * np.std(np.diff(noisy_e[:301]))
    np.testing.assert_array_equal(ke[301:], noisy_e[301:])   # 끌린 구간 뒤는 기록 그대로다


def test_in_time_counts_alarms_inside_the_span_only():
    alarm = np.array([np.nan, 50.0, 100.0, 300.0, 301.0])
    start = np.full(5, 100)
    np.testing.assert_array_equal(tr.in_time(alarm, start, 200), [False, False, True, True, False])


def test_shapes_follow_the_planned_direction():
    seg = segment(speed=0.5, jump_at=200, noise=0.05, seed=4)
    desc = {"x": tr.describe_segment(seg)}
    start = np.array([60, 120, 240])
    ang = np.radians([0.0, 135.0, 270.0])
    disp = tr.shapes(L, start, ang, {"x": seg}, desc)
    assert set(disp) == {"line:x", "knots:x", "rec:x"}
    span = desc["x"]["span"]
    for i in range(3):
        for name in ("line:x", "knots:x", "rec:x"):
            assert np.abs(disp[name][i, :start[i] + 1]).max() == 0.0
            at = disp[name][i, start[i] + span]
            assert np.hypot(*at) == pytest.approx(desc["x"]["net"], abs=1.0)
            assert np.degrees(np.arctan2(at[0], at[1])) % 360.0 == pytest.approx(np.degrees(ang[i]) % 360.0, abs=1.0)
    assert np.hypot(*disp["rec:x"][0, 60 + span + 5]) == pytest.approx(tr.rv.CAP)   # 뜀 뒤는 한도에 걸린다


def test_run_reports_every_segment_shape_and_zone():
    segs = {"fast": segment(speed=1.5, jump_at=250, noise=0.1, seed=1), "slow": segment(speed=0.05, noise=0.1, seed=2)}
    rng = np.random.default_rng(7)
    n = 16
    vel = np.tile(np.array([0.0, 5.0]), (n, L, 1))
    gps = np.cumsum(vel, axis=1) + rng.normal(0.0, 0.3, size=(n, L, 2))
    data = (gps, vel, np.array(["a"] * 8 + ["b"] * 8), np.tile(np.arange(8) * 270.0, 2),
            np.array(["open"] * 6 + ["harbor"] * 4 + ["channel"] * 6))
    res = tr.run(None, None, b=20, data=data, segs=segs)
    assert res["schema"] == tr.SCHEMA and res["windows"]["all"] == n and res["segments"] == []
    for kind in tr.KINDS:
        cell = res["replay"][kind]["segments"]
        assert set(cell) == {"fast", "slow"} and set(cell["fast"]) == {"all", "open", "harbor", "channel"}
        assert set(cell["fast"]["all"]) == {"line", "knots", "record", "recordOverKnots", "recordAny", "spanInside"}
        assert cell["fast"]["all"]["recordAny"]["k"] >= cell["fast"]["all"]["record"]["k"]
    fast, slow = res["replay"]["cusum"]["segments"]["fast"]["open"], res["replay"]["cusum"]["segments"]["slow"]["open"]
    assert fast["record"]["rate"] == 1.0 and fast["line"]["rate"] == 1.0 and slow["record"]["rate"] <= 0.2
    for p in tr.PROFILES:
        c = res["static"][p]["fast"]["cusum"]
        assert c["alarm"] is not None and 0 < c["alarm"] < 250 and c["error"] == pytest.approx(1.5 * c["alarm"], abs=2.0)


def test_report_has_the_three_tables():
    seg = segment(speed=1.0, jump_at=250, noise=0.1, seed=1)
    desc = tr.describe_segment(seg)
    share = {"n": 4, "k": 2, "rate": 0.5, "ci": [0.25, 0.75], "diffCi": [-0.1, 0.3]}
    zones = {z: {"line": share, "knots": share, "record": share, "recordAny": share, "spanInside": 3}
             for z in ("all", "open", "harbor", "channel")}
    res = {"created": "now", "seconds": 1.0, "length": L, "stride": 270, "stepFloor": 20.0, "knot": 30, "bootstrap": 20,
           "windows": {"all": 4, "open": 2, "harbor": 1, "channel": 1},
           "segments": [{"id": "heli", "test": "2.3.15", "onset": "14:57:35", "what": "가상 비행", **desc}],
           "static": {p: {"heli": {k: {"alarm": 185, "error": 66.0, "reacq": False} for k in tr.KINDS}} for p in tr.PROFILES},
           "replay": {k: {"falseAlarm": {z: share for z in zones}, "segments": {"heli": zones}} for k in tr.KINDS}}
    md = tr.report_md(res)
    assert "## 1. 끌린 구간" in md and "## 2. 서 있는 기록에 그대로 돌리기" in md and "## 3. 열두 항해에 얹기" in md
    assert "20 m 이상인 1초 변위" in md and "끌린 길이가 창 안에 다 들어온 창: heli 3개(전체 4개)" in md
    assert "항해에 얹는 변위는 시작 초의 위치에서 잰다: heli " in md
    assert "| heli | 2.3.15 (가상 비행) | 14:57:35 | 249 | 뜀 |" in md
    assert md.count("185 s, 66 m") == 8 and md.count("| heli | 꺾은선, 제때 |") == 4
    for z in ("전체", "넓은 바다", "항만 접근", "좁은 수로"):
        assert f"### {z}" in md
