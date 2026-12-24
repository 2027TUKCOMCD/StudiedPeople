"""tools/roc_curves.py: 같은 오경보율에 맞춘 운용점, 다른 항해로 잡은 임계값, 재표집. 내려받은 자료 없이 시험한다."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from spoofguard import detectors  # noqa: E402

import real_validate as rv  # noqa: E402
import roc_curves as rc  # noqa: E402

RATES = (0.3, 0.5, 1.0)


def stats(n=400, seed=0, shift=0.0, gain=(0.5, 2.0, 6.0)):
    """탐지기 통계의 본보기. 위조 없는 값은 표준 정규이고, 위조 뒤의 값은 속도마다 gain만큼 오른다."""
    rng = np.random.default_rng(seed)
    clean = rng.normal(shift, 1.0, n)
    pre = np.minimum(clean[:, None], rng.normal(shift - 1.0, 1.0, (n, len(gain))))
    post = clean[:, None] + np.asarray(gain)[None, :] + rng.normal(0.0, 0.3, (n, len(gain)))
    return {"clean": clean, "pre": pre, "post": post}


def test_level_threshold_passes_at_most_alpha():
    x = np.arange(100.0)
    h = rc.level_threshold(x, 0.05)
    assert h == 94.0 and (x > h).mean() == 0.05
    assert rc.level_threshold(x, 0.004) == 99.0                       # 한 창도 넘길 수 없으면 가장 큰 값이다
    assert rc.level_threshold(x, 1.0) == float("-inf")
    w = np.ones(100)
    w[99] = 10.0                                                      # 가장 큰 값의 가중치가 예산보다 크다
    h = rc.level_threshold(x, 0.05, w)
    assert h == 99.0 and (w * (x > h)).sum() / w.sum() <= 0.05
    w[99] = 0.0
    assert rc.level_threshold(x, 0.05, w) == 94.0                     # 가중치가 0인 창은 세지 않는다


def test_single_point_needs_quiet_before_and_alarm_after():
    st = {"clean": np.array([0.0, 1.0, 2.0, 3.0]), "pre": np.array([[0.0], [5.0], [1.0], [1.0]]),
          "post": np.array([[9.0], [9.0], [0.5], [9.0]])}
    h, fa, det = rc.single_point(st, None, thr=2.5)
    assert h == 2.5 and fa.tolist() == [False, False, False, True]
    assert det[:, 0].tolist() == [True, False, False, True]           # 둘째는 위조 앞에 이미 울렸고, 셋째는 울리지 않았다


def test_fused_point_keeps_the_joint_false_alarm_rate():
    a, b = stats(seed=1), stats(seed=2)
    (t, h), fa, det = rc.fused_point(a, b, 0.05)
    assert fa.mean() <= 0.05 + 1e-12
    assert fa.mean() >= 0.035                                         # 예산을 거의 다 쓴다
    assert np.array_equal(fa, (a["clean"] > t) | (b["clean"] > h))
    alone = rc.single_point(a, 0.05)[2].mean(axis=0)
    assert det.mean(axis=0)[-1] >= alone[-1] - 0.02


def test_matched_points_and_crossing():
    st = {"rule": stats(seed=1, gain=(0.2, 1.0, 6.0)), "cusum": stats(seed=2), "ml": stats(seed=3, gain=(2.0, 6.0, 9.0))}
    m = rc.matched(st, ("rule", "cusum", "fused", "ml", "kalman"), 0.05, RATES)
    assert set(m) == {"rule", "cusum", "fused", "ml"}                 # 통계가 없는 탐지기는 뺀다
    for d in m.values():
        assert d["faK"] <= 0.05 * d["n"] and d["n"] == 400
    assert m["ml"]["crossing"] == 0.5 and m["rule"]["crossing"] == 1.0
    assert m["cusum"]["detect"][0] < m["cusum"]["detect"][1] < m["cusum"]["detect"][2]
    assert m["cusum"]["capped"] == 0.0 and not m["cusum"]["atCap"]


def test_capped_share_flags_a_locked_statistic():
    assert rc.capped_share([1.0, 2.0, 5.0, 5.0]) == 0.5
    assert rc.capped_share([1.0, 2.0, 3.0, 5.0]) == 0.0
    st = stats(seed=4)
    st["clean"][:40] = 99.0                                           # 10%가 상한에 붙었다
    m = rc.matched({"kalman": st}, ("kalman",), 0.05, RATES)["kalman"]
    assert m["capped"] == 0.1 and m["atCap"] and m["faK"] == 0 and max(m["detect"]) == 0.0


def test_curve_is_monotone_in_the_false_alarm_rate():
    c = rc.curve({"cusum": stats(seed=5)}, ("cusum",), RATES, grid=(0.01, 0.05, 0.2))["cusum"]
    assert c["fa"] == sorted(c["fa"]) and all(f <= a + 1e-12 for f, a in zip(c["fa"], (0.01, 0.05, 0.2)))
    mid = [row[1] for row in c["detect"]]
    assert mid == sorted(mid)


def test_leave_one_out_shows_a_voyage_that_differs():
    quiet, rough = stats(n=300, seed=6), stats(n=100, seed=7, shift=2.0)
    st = {"cusum": {k: np.concatenate([quiet[k], rough[k]]) for k in quiet}}
    groups = np.array(["a"] * 150 + ["b"] * 150 + ["c"] * 100)
    out = rc.leave_one_out(st, groups, ("cusum",), 0.05, RATES)["cusum"]
    per = out["groups"]
    assert per["c"]["faK"] / per["c"]["n"] > 0.4                      # 조용한 항해로 잡은 임계값은 거친 항해에서 자주 운다
    assert per["a"]["faK"] / per["a"]["n"] < 0.05                     # 거친 항해가 섞인 임계값은 조용한 항해에서 덜 운다
    assert out["n"] == 400 and out["faK"] == sum(p["faK"] for p in per.values())
    assert out["faRange"][1] == per["c"]["faK"] / per["c"]["n"]
    assert rc.leave_one_out(st, np.array(["a"] * 400), ("cusum",), 0.05, RATES) is None


def test_block_weights_draw_whole_blocks_inside_each_voyage():
    blocks = np.array(["a0", "a0", "a1", "a1", "a1", "b0", "b1", "b1"])
    strata = np.array(["a"] * 5 + ["b"] * 3)
    w = rc.block_window_weights(blocks, strata, 200, np.random.default_rng(0))
    assert w.shape == (200, 8)
    assert np.array_equal(w[:, 0], w[:, 1]) and np.array_equal(w[:, 2], w[:, 4]) and np.array_equal(w[:, 6], w[:, 7])
    assert np.all(w[:, 0] + w[:, 2] == 2) and np.all(w[:, 5] + w[:, 6] == 2)      # 항해마다 블록 수가 그대로다
    assert not np.array_equal(w[:, 0], w[:, 2])


def test_boot_intervals_and_paired_difference():
    st = {"cusum": stats(seed=8), "ml": stats(seed=8)}                # 두 탐지기의 통계가 같다
    st["kalman"] = stats(seed=9, gain=(0.0, 0.5, 2.0))
    groups = np.repeat(np.arange(20), 20)
    w = rc.block_window_weights(groups, np.zeros(400, dtype=int), 100, np.random.default_rng(1))
    out = rc.boot(st, ("cusum", "ml", "kalman"), 0.05, RATES, w, pairs=(("cusum", "ml"), ("cusum", "kalman")))
    point = rc.matched(st, ("cusum",), 0.05, RATES)["cusum"]["detect"]
    for m, (lo, hi) in enumerate(out["detect"]["cusum"]):
        assert lo - 0.02 <= point[m] <= hi + 0.02
    assert all(ci == [0.0, 0.0] or tuple(ci) == (0.0, 0.0) for ci in out["diff"]["cusum-ml"]["ci"])
    lo, hi = out["diff"]["cusum-kalman"]["ci"][1]
    assert lo > 0.0 and hi <= 1.0                                     # 0.5 m/s에서 CUSUM 쪽이 높다
    assert out["fa"]["cusum"][1] <= 0.05 + 1e-9


def _windows(n=6, length=540, seed=0):
    """곧게 가는 창. 조류는 창마다 다르고, 셋째 창에는 조류가 갑자기 바뀌는 구간이 있다."""
    rng = np.random.default_rng(seed)
    vel = np.tile(np.array([3.0, 5.0]), (n, length, 1)) + rng.normal(0.0, 0.03, (n, length, 2))
    cur = rng.normal(0.0, 0.3, (n, 1, 2)) + np.zeros((n, length, 2))
    cur[2, 300:] += np.array([0.6, -0.4])
    gps = np.cumsum(vel + cur, axis=1) + rng.normal(0.0, 0.5, (n, length, 2))
    return gps, vel


def test_statistics_reproduce_the_detector_alarms():
    """통계를 임계값과 견줘 센 오경보와 탐지가, 탐지기를 켜고 경보 시각으로 센 값(real_validate.evaluate)과 같다."""
    gps, vel = _windows()
    rates = (0.3, 1.0)
    params = detectors.params_for(None, profile="random")
    st = rc.window_stats(gps, vel, [("ml", {"rule": "rule", "cusum": "cusum", "ml": "ml"}, None)], params, rates)
    assert st["cusum"]["clean"].shape == (6,) and st["cusum"]["post"].shape == (6, 2)
    assert np.all(st["cusum"]["pre"] <= st["cusum"]["clean"][:, None] + 1e-9)       # 위조 앞의 최댓값은 깨끗한 창의 것을 넘지 않는다
    fixed = {"random": {"rule": float(detectors.thresholds_for("rule", params=params)[0]),
                        "cusum": float(detectors.thresholds_for("cusum", params=params)[1]),
                        "fused": [float(x) for x in detectors.thresholds_for("fused", params=params)],
                        "ml": float(params["ml"]["z"])}}
    same = rc.check_detector(gps, vel, st, fixed, params, rates)
    assert same == {"rule": True, "cusum": True, "fused": True, "ml": True}
    grouped = rc.stats_by_group(gps, vel, np.array(["a", "a", "a", "b", "b", "b"]),
                                [("ml", {"cusum": "cusum"}, None)], params, rates)
    assert np.allclose(grouped["cusum"]["clean"], st["cusum"]["clean"])           # 위조 없는 통계는 묶음과 무관하다
    pw = rv.evaluate(gps[:3], vel[:3], ["cusum"], list(rates), params, seed=1, per_window=True)["kinds"]["cusum"]["_perWindow"]
    _, _, det = rc.point(rc.subset(grouped, np.arange(6) < 3), "cusum", None, thr=fixed["random"]["cusum"])
    assert np.array_equal(det, pw["detect"])                                      # 묶음마다 위조 계획을 다시 시작한다
