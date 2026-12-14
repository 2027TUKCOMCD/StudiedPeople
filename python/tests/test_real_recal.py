"""실측 창에서 임계값을 다시 맞추는 도구(tools/real_recal.py)."""
import os
import sys

import numpy as np
import pytest

from spoofguard import baselines, detectors, plugins

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import real_recal as rr  # noqa: E402
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402

RATES = (0.3, 0.8)


@pytest.fixture
def kfnis():
    plugins.register(baselines.KalmanNis)
    plugins.set_params("kfnis", {"threshold": 400.0})
    yield "kfnis"
    plugins.unregister("kfnis")


def _windows(n=24, length=540, sigma=1.0, seed=5):
    """곧게 가는 배의 창. GNSS에 흰 잡음과 창마다 다른 조류를 넣는다."""
    rng = np.random.default_rng(seed)
    vel = np.tile(np.array([[0.0, 5.0]]), (n, length, 1)) + rng.normal(0.0, 0.02, size=(n, length, 2))
    cur = rng.normal(0.0, 0.2, size=(n, 1, 2))
    gps = np.cumsum(vel + cur, axis=1) + rng.normal(0.0, sigma, size=(n, length, 2))
    return gps - gps[:, :1], vel


def test_recount_matches_alarm_times(kfnis):
    """앞뒤 최댓값으로 다시 센 오경보와 탐지가 탐지기를 켜고 경보 시각으로 센 값과 같다."""
    gps, vel = _windows()
    params = detectors.params_for(None, profile="random")
    st = rr.window_stats(gps, vel, kfnis, params, RATES)
    assert st["clean"]["cusum"].shape == (24,) and st["post"]["plugin"].shape == (24, 2)
    thr = rr.fixed_thresholds(params, kfnis)
    assert thr["plugin"] == 400.0 and thr["cusum"] == params["cusum"]["h"]
    o = rr.recount(st, thr)
    for kind, key in (("rule", "rule"), ("cusum", "cusum"), ("fused", "fused"), ("ml", "ml"), (kfnis, "plugin")):
        e = rv.evaluate(gps, vel, [kind], RATES, params, seed=1, per_window=True)["kinds"][kind]["_perWindow"]
        assert np.array_equal(e["falseAlarm"], o[key][0]), kind
        assert np.array_equal(e["detect"], o[key][1]), kind
    assert o["cusum"][1][:, 1].mean() > 0.8          # 0.8 m/s는 거의 다 잡는다


def test_leave_one_out_uses_the_other_groups(kfnis):
    gps, vel = _windows(n=30)
    params = detectors.params_for(None, profile="random")
    st = rr.window_stats(gps, vel, kfnis, params, RATES)
    groups = ["a"] * 10 + ["b"] * 10 + ["c"] * 10
    loo = rr.leave_one_out(st, groups, 0.05, RATES)
    assert set(loo["groups"]) == {"a", "b", "c"} and loo["pooled"]["cusum"]["n"] == 30
    rest = np.array(groups) != "a"
    want = rs.cal_thresholds({k: v[rest] for k, v in st["clean"].items()}, 0.05)
    assert loo["groups"]["a"]["thresholds"] == want
    o = rr.recount(st, want, ~rest)
    assert loo["groups"]["a"]["detectors"]["plugin"]["detect"] == [round(float(x), 4) for x in o["plugin"][1].mean(axis=0)]
    k = sum(g["detectors"]["ml"]["faK"] for g in loo["groups"].values())
    assert loo["pooled"]["ml"]["faK"] == k


def test_quiet_gnss_lowers_the_benign_score(kfnis):
    """GNSS 잡음이 작으면 위조 없는 칼만 점수가 낮고, 같은 임계값에서 느린 위조를 덜 잡는다."""
    params = detectors.params_for(None, profile="random")
    quiet = rr.window_stats(*_windows(sigma=0.2), kfnis, params, (0.4,))
    noisy = rr.window_stats(*_windows(sigma=3.0), kfnis, params, (0.4,))
    assert np.median(quiet["clean"]["plugin"]) < 0.3 * np.median(noisy["clean"]["plugin"])
    thr = {**rr.fixed_thresholds(params, kfnis), "plugin": 600.0}
    assert rr.recount(quiet, thr)["plugin"][1].mean() < rr.recount(noisy, thr)["plugin"][1].mean()
    assert rr.step_mismatch(*_windows(sigma=0.2)).mean() < rr.step_mismatch(*_windows(sigma=3.0)).mean()


def test_report_lists_every_detector(kfnis):
    gps, vel = _windows(n=12)
    params = detectors.params_for(None, profile="random")
    thr = rr.fixed_thresholds(params, kfnis)
    st, d = rr.describe(gps, vel, kfnis, params, thr, rr.RATES)
    d["voyages"] = ["a", "b"]
    d["leaveOneOut"] = rr.leave_one_out(st, ["a"] * 6 + ["b"] * 6, 0.05, rr.RATES)
    res = {"createdAt": "t", "profile": "random", "plugin": kfnis, "budget": 0.05, "rates": list(rr.RATES), "fixedThresholds": thr,
           "matchesBound": None, "real": d, "sim": d, "noiseFree": {k: [{"p50": 1.0}] * len(rr.RATES) for k in rs.STATS},
           "addedNoise": [{"sigma": 0.0, **d}]}
    md = rr.report_md(res)
    for name in ("규칙", "CUSUM", "결합", "ML", "칼만"):
        assert f"| {name} |" in md
