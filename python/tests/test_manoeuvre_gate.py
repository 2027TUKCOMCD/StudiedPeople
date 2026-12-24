"""tools/manoeuvre_gate.py: 변침과 변속 구간을 따로 다루는 규칙."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import frame_split as fs  # noqa: E402
import manoeuvre_gate as mg  # noqa: E402

L = mg.LENGTH
H = 16.0


def unit(deg):
    h = np.radians(deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def voyage(n, seed=0, turn=None, ship=(0.0, 0.0), noise=0.5, speed=5.0, length=L):
    """5 m/s로 가는 배. turn 스텝에서 30초 동안 90도 돈다. ship은 배를 따라 도는 속도(선수, 우현)다."""
    rng = np.random.default_rng(seed)
    hdg = np.zeros(length)
    if turn is not None:
        hdg[turn:] = np.minimum(90.0, 3.0 * (np.arange(length - turn) + 1))
    h = unit(hdg)
    vel = np.tile(speed * h, (n, 1, 1))
    true = speed * h + ship[0] * h + ship[1] * fs.perp(h)
    gps = np.cumsum(np.tile(true, (n, 1, 1)), axis=1) + rng.normal(0.0, noise, size=(n, length, 2))
    return gps - gps[:, :1], vel


def span(n, lo, hi, length=L):
    f = np.zeros((n, length), dtype=bool)
    f[:, lo:hi] = True
    return f


def test_rolling_max_matches_a_direct_scan():
    rng = np.random.default_rng(1)
    x = rng.normal(size=257)
    x[[0, 3, 50, 51, 200]] = np.nan
    for w in (1, 2, 7, 64, 300):
        want = []
        for i in range(x.size):
            part = x[max(0, i - w + 1):i + 1]
            want.append(np.nanmax(part) if np.isfinite(part).any() else -np.inf)
        np.testing.assert_array_equal(mg.rolling_max(x, w), np.array(want))


def test_trailing_range_is_zero_when_nothing_is_recorded():
    x = np.array([np.nan, np.nan, 1.0, 4.0, np.nan, 2.0])
    np.testing.assert_array_equal(mg.trailing_range(x, 2), [0.0, 0.0, 0.0, 3.0, 0.0, 0.0])
    np.testing.assert_array_equal(mg.trailing_range(x, 4), [0.0, 0.0, 0.0, 3.0, 3.0, 3.0])


def test_track_flags_follow_turns_and_speed_changes_with_their_own_look_back():
    t = np.arange(2400.0)
    hdg = np.full(t.size, 350.0)
    hdg[400:] += np.minimum(15.0, np.arange(t.size - 400) + 1.0)        # 15도 변침(절반 기준만 넘는다)
    hdg[1000:] += np.minimum(30.0, np.arange(t.size - 1000) + 1.0)      # 30도 변침, 북쪽을 지나간다
    hdg %= 360.0
    stw = np.full(t.size, 5.0)
    stw[1800:] = 6.5                                                    # 속력 1.5 m/s 변화
    keep = np.ones(t.size, dtype=bool)
    keep[1100:1200] = False                                             # 기록이 빈 100초
    track = {"t": t[keep] + 5000.0, "hdg": hdg[keep], "stw": stw[keep]}
    first, fl = mg.track_flags(track)
    assert first == 5000.0 and set(fl) == set(mg.FLAGS) and fl["300"].size == t.size
    assert not fl["300"][450] and fl["300s"][450] and fl["120s"][450] and not fl["120s"][600]
    assert not fl["300"][1015] and fl["300"][1025] and fl["300"][1300] and not fl["300"][1320]
    assert fl["120"][1025] and fl["120"][1125] and not fl["120"][1140]
    assert not fl["300"][1799] and fl["300"][1800] and fl["300"][2099] and not fl["300"][2100]   # 지난 300 s에 앞의 속력이 든 동안
    assert fl["120"][1919] and not fl["120"][1920]


def test_timed_onset_is_the_first_flagged_step_in_the_range():
    f = np.zeros((4, L), dtype=bool)
    f[0, 30:80] = True          # 범위 첫 스텝에 이미 켜져 있다
    f[1, 150:200] = True
    f[2, 300:] = True           # 범위 밖
    f[3, 240] = True            # 범위 끝
    onset, ok = mg.timed_onset(f)
    assert list(ok) == [True, True, False, True]
    assert onset[0] == 60 and onset[1] == 150 and onset[3] == 240


def test_trace_without_a_flag_is_the_plain_detector():
    gps, vel = voyage(6, seed=3, turn=250, ship=(0.6, 0.0))
    np.testing.assert_array_equal(mg.trace_gated(gps, vel, chunk=4), fs.trace_g(gps, vel, chunk=4))
    np.testing.assert_array_equal(mg.trace_gated(gps, vel, span(6, 0, 0), "hold", chunk=4), fs.trace_g(gps, vel))


def test_hold_stops_the_statistic_on_flagged_steps_only():
    gps, vel = voyage(6, seed=4, turn=250, ship=(0.6, 0.0))
    flag = span(6, 250, 400)
    plain, held = mg.trace_gated(gps, vel), mg.trace_gated(gps, vel, flag, "hold")
    np.testing.assert_array_equal(held[:, :250], plain[:, :250])
    np.testing.assert_array_equal(held[:, 250:400], np.repeat(held[:, 249:250], 150, axis=1))
    assert (plain.max(axis=1) > H).all()                       # 그냥 두면 변침 뒤에 넘는다
    assert (held[:, 399] < plain[:, 399]).all()


def test_reset_restarts_the_detector_when_the_flag_falls():
    gps, vel = voyage(8, seed=5, turn=250, ship=(0.6, 0.0))
    flag = span(8, 255, 370)
    plain = mg.trace_gated(gps, vel)
    held, again = mg.trace_gated(gps, vel, flag, "hold"), mg.trace_gated(gps, vel, flag, "reset")
    assert (plain.max(axis=1) > H).all()
    assert (again[:, 370:].max(axis=1) < 0.5 * H).all()        # 다시 시작하면 새 겉보기 조류가 기준이 된다
    assert held[:, 370:].max(axis=1).mean() > again[:, 370:].max(axis=1).mean()   # 멈추기만 하면 남은 차가 쌓인다
    np.testing.assert_array_equal(again[:, :255], plain[:, :255])


def test_reset_absorbs_a_drift_that_starts_inside_the_flag():
    gps, vel = voyage(8, seed=6)
    n = gps.shape[0]
    x = fs.spoofed(gps, np.full(n, 100), np.full(n, 0.7), 0.5)
    flag = span(n, 100, 250)
    plain, again = mg.trace_gated(x, vel), mg.trace_gated(x, vel, flag, "reset")
    assert (plain.max(axis=1) > H).all()                       # 지금의 탐지기는 0.5 m/s를 잡는다
    assert (again.max(axis=1) < H).all()                       # 표시 안에서 시작하면 기준에 흡수된다
    late = fs.spoofed(gps, np.full(n, 300), np.full(n, 0.7), 0.5)
    assert (mg.trace_gated(late, vel, flag, "reset").max(axis=1) > H).all()   # 표시가 꺼진 뒤에 시작하면 잡는다


def test_matched_thresholds_keep_the_false_alarm_count_of_the_plain_detector():
    zone = np.array(["open"] * 6 + ["channel"] * 6)
    base = np.tile(np.linspace(1.0, 12.0, 12)[:, None], (1, 3))
    g = {"earth": base, "hold300": 0.5 * base}
    h = np.full(12, 4.5)
    hm = mg.matched_thresholds(g, zone, h)
    for z in ("open", "channel"):
        m = zone == z
        k0 = int((g["earth"][m].max(axis=1) > h[m]).sum())
        assert int((g["hold300"][m].max(axis=1) > hm["hold300"][m]).sum()) == k0
        assert int((g["earth"][m].max(axis=1) > hm["earth"][m]).sum()) == k0


def test_loo_thresholds_come_from_the_other_voyages_of_the_same_zone():
    zone = np.array(["open"] * 8 + ["channel"] * 4)
    voy = np.array(["a"] * 4 + ["b"] * 4 + ["c"] * 4)
    stat = np.array([1.0, 2.0, 3.0, 4.0, 10.0, 20.0, 30.0, 40.0, 5.0, 6.0, 7.0, 8.0])
    h = mg.loo_thresholds(stat, zone, voy, {"open": 0.25, "harbor": 0.0, "channel": 0.25})
    np.testing.assert_array_equal(h[:4], 30.0)      # 항해 a는 b의 값으로: 넷 가운데 하나가 넘는 값
    np.testing.assert_array_equal(h[4:8], 3.0)      # 항해 b는 a의 값으로
    assert np.isinf(h[8:]).all()                    # 좁은 수로에는 다른 항해가 없다


def test_run_reports_every_section_on_synthetic_windows():
    g1, v1 = voyage(8, seed=21)
    g2, v2 = voyage(8, seed=22, turn=150, ship=(0.6, 0.0))            # 변침 뒤에 겉보기 조류가 바뀐다
    gps, vel = np.concatenate([g1, g2]), np.concatenate([v1, v2])
    voy = np.array(["a"] * 8 + ["b"] * 8)
    t0 = np.tile(np.arange(8) * 270.0, 2)
    zone = np.array((["open"] * 4 + ["harbor"] * 2 + ["channel"] * 2) * 2)
    on = np.concatenate([span(8, 0, 0), span(8, 157, 457)])           # 20도를 넘은 때부터 300 s
    short = np.concatenate([span(8, 0, 0), span(8, 157, 277)])
    flags = {"300": on, "120": short, "300s": on, "120s": short}
    res = mg.run(None, b=50, data=(gps, vel, voy, t0, zone, flags), chunk=5,
                 h_zone={"open": H, "harbor": H, "channel": H}, h_random=H)
    assert res["windows"] == {"all": 16, "open": 8, "harbor": 4, "channel": 4}
    assert res["gate"]["300"]["all"]["any"]["k"] == 8 and res["gate"]["300"]["all"]["timed"]["k"] == 8
    assert abs(res["gate"]["300"]["all"]["time"] - 0.5 * 300 / (L - 60)) < 1e-3
    va = res["sets"]["zone"]["all"]["variants"]
    assert set(va) == set(mg.VARIANTS)
    assert va["earth"]["fa"]["k"] == 8 and va["earth"]["faManoeuvre"]["k"] == 8
    assert va["hold300"]["fa"]["k"] < 8 and va["reset300"]["fa"]["k"] == 0
    assert va["reset300"]["fa"]["diffCi"][1] < 0
    assert va["earth"]["detect"][-1]["rate"] > 0.9
    assert len(va["reset300"]["matched"]["detect"]) == len(mg.RATES)
    tm = res["timed"]["zone"]["all"]["300"]
    assert tm["windows"] == 8 and set(tm["variants"]) == {"earth", "hold", "reset"}
    assert tm["variants"]["earth"]["benign"]["k"] == 8                 # 위조가 없어도 변침 뒤에 경보가 난다
    assert tm["variants"]["reset"]["benign"]["k"] == 0
    assert tm["variants"]["reset"]["detect"][1]["rate"] < tm["variants"]["earth"]["detect"][1]["rate"]
    assert set(res["loo"]["all"]) == set(mg.VARIANTS) and len(res["loo"]["all"]["earth"]["detect"]) == len(mg.RATES)
    assert "loo" in tm["variants"]["hold"] and "loo" not in res["timed"]["random"]["all"]["300"]["variants"]["hold"]
    md = mg.report_md(res)
    assert "## 10. 다른 항해로 고른 임계값" in md and "## 11. 변침에 맞춘 위조: 다른 항해로 고른 임계값" in md
    for title in ("## 1. 변침 표시가 켜진 몫", "## 2. 오경보", "## 3. 아무 때나 시작하는 위조의 탐지율",
                  "## 4. 오경보 수를 맞춘 탐지율", "## 5. 변침에 맞춘 위조", "## 9. 변침에 맞춘 위조"):
        assert title in md
