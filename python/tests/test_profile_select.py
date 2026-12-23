"""배에서 프로필을 고르는 규칙(tools/profile_select.py)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import profile_select as ps  # noqa: E402


def test_trailing_max_uses_only_windows_that_ended_before():
    t0 = np.arange(10) * 270.0
    pc = np.array([0.1, 0.9, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.5, 0.1])
    tr = ps.trailing_max(t0, pc, 15)             # 900 s
    assert np.isnan(tr[:2]).all()                # 앞 창이 없거나, 겹치는 창뿐이다
    assert tr[2] == 0.1                          # 창 0만 끝났다(창 1은 아직 겹친다). 540 s 전이라 절반(450 s)을 채운다
    assert tr[3] == 0.9 and tr[4] == 0.9         # 창 1이 900 s 안에 있다
    assert tr[5] == 0.1                          # 창 1은 1,080 s 전에 시작해 빠진다
    assert tr[9] == 0.1                          # 창 8은 창 9와 겹쳐 쓰지 않는다
    gap = ps.trailing_max(np.array([0.0, 5000.0]), np.array([0.9, 0.1]), 15)
    assert np.isnan(gap).all()                   # 끊긴 뒤 첫 창은 앞 자료가 없다


def test_use_channel_defaults_to_channel_without_history():
    assert ps.use_channel(np.array([np.nan, 0.1, 0.3, 0.5]), 0.3).tolist() == [True, False, True, True]


def _voyage(n, zone, fa_r, fa_c, pc):
    res = {}
    for k in ps.KINDS:
        res[("random", k)] = (np.full(n, fa_r), np.ones((n, len(ps.RATES)), dtype=bool))
        res[("channel", k)] = (np.full(n, fa_c), np.zeros((n, len(ps.RATES)), dtype=bool))
    return {"voyage": zone, "t0": np.arange(n) * 270.0, "zone": np.array([zone] * n), "pc": np.full(n, pc), "res": res}


def test_summarise_mixes_profiles_by_policy():
    quiet = _voyage(40, "open", False, False, 0.05)
    busy = _voyage(40, "channel", True, False, 0.6)
    out = ps.summarise([quiet, busy])
    assert out["random"]["all"]["detectors"]["cusum"]["fa"] == 0.5 and out["channel"]["all"]["detectors"]["cusum"]["fa"] == 0.0
    assert out["zone"]["open"]["channelShare"] == 0.0 and out["zone"]["channel"]["channelShare"] == 1.0
    assert out["zone"]["all"]["detectors"]["ml"]["detect"] == [0.5] * len(ps.RATES)
    main = out[f"trail{ps.MAIN[0]}-{ps.MAIN[1]:g}"]
    assert main["channel"]["channelShare"] == 1.0                 # 조류 변화가 큰 항해는 모두 channel
    assert 0.0 < main["open"]["channelShare"] < 0.5               # 조용한 항해는 앞 자료가 모자란 처음만 channel
    assert main["channel"]["detectors"]["kalman"]["fa"] == 0.0
    md = ps.report_md({"createdAt": "t", "rates": list(ps.RATES), "length": 540, "stride": 270, "policies": out})
    assert "| 해역 종류로 |" in md and "| 앞 60분, 0.3 m/s |" in md and "## 좁은 수로 (창 40개)" in md
