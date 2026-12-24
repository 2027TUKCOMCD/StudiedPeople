"""tools/clock_check.py: 침로와 항적 방향의 시간 어긋남."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import clock_check as cc  # noqa: E402


def wiggle(n=4000, lead=6, late=0, seed=0):
    """침로가 느리게 흔들리는 배. 항적 방향은 침로보다 lead초 늦게 따라간다. late는 침로 기록이 늦은 초다."""
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=float)
    true = 40.0 * np.sin(2 * np.pi * t / 400.0) + 15.0 * np.sin(2 * np.pi * t / 137.0)
    course = np.radians(np.interp(t - lead, t, true))
    north = np.cumsum(5.0 * np.cos(course))
    east = np.cumsum(5.0 * np.sin(course))
    lat = 30.0 + north / cc.M_PER_DEG
    lon = -88.0 + east / (cc.M_PER_DEG * np.cos(np.radians(30.0)))
    hdg = (np.interp(t - late, t, true) + rng.normal(0.0, 0.05, n)) % 360.0
    return t, lat, lon, hdg


def test_shift_finds_how_far_the_heading_leads_the_course():
    s, r, r0, n = cc.heading_course_shift(*wiggle(lead=6))
    assert -8 <= s <= -5 and r > 0.9 and r0 < r and n > 3000


def test_a_late_heading_record_moves_the_shift_by_the_same_amount():
    base = cc.heading_course_shift(*wiggle(lead=6))[0]
    late = cc.heading_course_shift(*wiggle(lead=6, late=40))[0]
    assert late - base == 40


def test_gaps_in_the_track_do_not_break_the_search():
    t, lat, lon, hdg = wiggle(lead=6)
    keep = np.ones(t.size, dtype=bool)
    keep[1000:1100] = False
    s = cc.heading_course_shift(t[keep], lat[keep], lon[keep], hdg[keep])[0]
    assert -8 <= s <= -5


def test_load_skips_rows_without_a_position_or_heading(tmp_path):
    p = tmp_path / "track.csv"
    p.write_text("t,utc,lat,lon,hdg,stw,stw_tr\n0,x,30.0,-88.0,10.0,5,0\n1,x,,-88.0,10.0,5,0\n2,x,30.1,-88.0,,5,0\n3,x,30.2,-88.0,12.0,5,0\n")
    t, lat, lon, hdg = cc.load(str(p))
    assert t.tolist() == [0.0, 3.0] and hdg.tolist() == [10.0, 12.0]
