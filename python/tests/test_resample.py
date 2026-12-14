"""재표집 도구(tools/resample.py): 시드 단위 재표집, 부호 바꾸기 검정, 시간 블록, 겹치지 않는 창."""
import os
import sys

import numpy as np
import pytest

from spoofguard import compare

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import real_validate as rv  # noqa: E402
import resample as rs  # noqa: E402
import threat_bounds as tb  # noqa: E402


def test_crossing_matches_compare_min_rate():
    rng = np.random.default_rng(0)
    rates = [0.2, 0.3, 0.4, 0.5, 0.8]
    for _ in range(200):
        d = rng.choice([0.5, 0.89, 0.9, 0.95, 1.0], size=len(rates))
        want = compare._min_rate(list(d), rates)
        got = rs.crossing(d, rates)
        assert (want is None and np.isinf(got)) or got == want
    many = rng.uniform(0.8, 1.0, size=(7, 3, len(rates)))
    assert rs.crossing(many, rates).shape == (7, 3)


def test_sign_flip_p():
    rng = np.random.default_rng(1)
    assert rs.sign_flip_p(np.zeros(50), 1000, rng) == 1.0
    assert rs.sign_flip_p(np.full(50, 0.2), 2000, rng) < 0.001
    null = rng.normal(0.0, 1.0, 200)
    assert rs.sign_flip_p(null - null.mean(), 2000, rng) > 0.5


def _fake(det, fa, near):
    """run_compare(keep_runs=True)와 같은 모양의 배열과 compare.json의 필요한 칸."""
    nv, ns, nr, n = det.shape
    rates = np.linspace(0.3, 1.5, nr)
    blind = (rates >= 0.3) & (rates <= 0.8)
    ids = [f"v{i}" for i in range(nv)]
    variants = [{"id": ids[j], "label": ids[j], "falseAlarm": compare._prop(fa[j]),
                 "blindDetect": compare._prop(det[j][:, blind]),
                 "minRate": compare._min_rate([float(det[j, :, i].mean()) for i in range(nr)], list(rates))}
                for j in range(nv)]
    runs = {"variants": np.array(ids), "rates": rates, "det": det, "fa": fa, "near": near,
            "jumpDet": np.ones((nv, ns, n), dtype=bool), "nearOff": near[0]}
    res = {"meta": {"blind": [0.3, 0.8], "scenarios": [f"s{k}" for k in range(ns)], "profile": "random", "seed0": 1001},
           "variants": variants, "pairs": []}
    return runs, res


def test_seed_bootstrap_widens_when_seeds_drive_outcomes():
    rng = np.random.default_rng(2)
    nv, ns, nr, n = 2, 5, 4, 200
    shared = rng.random(n) < 0.5                                     # 시드가 모든 시나리오와 속도의 결과를 정한다
    det_shared = np.broadcast_to(shared, (nv, ns, nr, n)).copy()
    det_indep = rng.random((nv, ns, nr, n)) < 0.5
    fa = rng.random((nv, ns, n)) < 0.05
    w_sh = rs.sim_analysis(*_fake(det_shared, fa, det_shared), b=400, perms=500)
    w_in = rs.sim_analysis(*_fake(det_indep, fa, det_indep), b=400, perms=500)
    width = lambda r: r["variants"][0]["blind"]["ci95"][1] - r["variants"][0]["blind"]["ci95"][0]
    assert w_sh["pointsMatchCompare"] and w_in["pointsMatchCompare"]
    assert width(w_sh) > 2.5 * width(w_in)
    pr = w_sh["pairs"][0]                                             # 두 변형이 같다
    assert pr["blind"]["diff"] == 0.0 and pr["blind"]["p"] == 1.0


def test_sim_analysis_on_a_small_comparison(tmp_path):
    res = compare.run_compare(seeds=4, scenarios=["headon"], rates=(0.5, 1.5), quiet=True, keep_runs=True)
    compare.write_outputs(res, str(tmp_path))
    assert (tmp_path / "runs.npz").exists()
    runs, saved = rs.load_runs(str(tmp_path))
    assert "_runs" not in saved and runs["det"].shape == (5, 1, 2, 4)
    out = rs.sim_analysis(runs, saved, b=100, perms=200)
    assert out["pointsMatchCompare"]
    assert len(out["pairs"]) == 10 and all("pHolm" in p["blind"] for p in out["pairs"])


def test_blocks_and_non_overlapping_windows():
    voy = np.array(["a"] * 6 + ["b"] * 3)
    t0 = np.array([0, 270, 540, 810, 3700, 3970, 100, 370, 640], dtype=float)
    keep = rs.non_overlapping(voy, t0, 540)
    assert keep.tolist() == [True, False, True, False, True, False, True, False, True]
    inv, bv = rs.block_ids(voy, t0, 1.0)
    assert len(set(inv[:4])) == 1 and inv[4] == inv[5] != inv[0] and len(set(inv[6:])) == 1
    w = rs.block_weights(bv, 50, np.random.default_rng(3))
    assert np.all(w[:, bv == "a"].sum(1) == 2) and np.all(w[:, bv == "b"].sum(1) == 1)


def test_window_stats_point_and_block_intervals():
    rng = np.random.default_rng(4)
    n = 120
    voy = np.array(["a"] * 60 + ["b"] * 60)
    t0 = np.tile(np.arange(60) * 270.0, 2)
    fa = rng.random(n) < 0.1
    det = rng.random((n, 3)) < np.array([0.5, 0.95, 1.0])
    inv, w = {}, {}
    for h in (1.0, 6.0):
        inv[f"{h:g}h"], bv = rs.block_ids(voy, t0, h)
        w[f"{h:g}h"] = rs.block_weights(bv, 300, rng)
    st = rs.window_stats(fa, det, [0.3, 0.5, 0.8], w, inv, rs.non_overlapping(voy, t0, 540))
    assert st["fa"]["k"] == int(fa.sum()) and st["nonOverlap"]["fa"]["n"] == 60
    lo, hi = st["blocks"]["1h"]["fa"]
    assert lo <= st["fa"]["rate"] <= hi
    assert st["blocks"]["1h"]["n"] == 10 and st["blocks"]["6h"]["n"] == 2   # 창 60개는 4.5 h


def test_profile_diff_uses_the_same_blocks():
    rng = np.random.default_rng(6)
    voy = np.array(["a"] * 40)
    t0 = np.arange(40) * 270.0
    a = rng.random(40) < 0.3
    inv, bv = rs.block_ids(voy, t0, 1.0)
    w = {"1h": rs.block_weights(bv, 300, rng)}
    same = rs.profile_diff(a, a, w, {"1h": inv})
    assert same["diff"] == 0.0 and same["blocks"]["1h"] == [0.0, 0.0]
    assert (same["k"], same["n"]) == (0, 40)
    more = rs.profile_diff(a | (rng.random(40) < 0.5), a, w, {"1h": inv})
    assert more["diff"] > 0 and more["blocks"]["1h"][0] >= 0.0
    assert more["k"] / more["n"] == more["diff"] and more["k"] > 0


def test_evaluate_per_window_matches_counts():
    gps, vel = tb.clean_inputs(540)
    rng = np.random.default_rng(5)
    gps = np.repeat(gps, 4, axis=0) + rng.normal(0.0, 1.5, (4, 540, 2))
    vel = np.repeat(vel, 4, axis=0)
    e = rv.evaluate(gps, vel, ["cusum"], (0.5, 1.5), seed=1, per_window=True)["kinds"]["cusum"]
    pw = e["_perWindow"]
    assert pw["detect"].shape == (4, 2)
    assert int(pw["falseAlarm"].sum()) == e["falseAlarm"]["k"]
    assert [int(pw["detect"][:, m].sum()) for m in range(2)] == [d["k"] for d in e["detect"]]
    assert "_perWindow" not in rv.evaluate(gps, vel, ["cusum"], (0.5,), seed=1)["kinds"]["cusum"]


def test_interval_keeps_unreached_as_none():
    assert rs.interval(np.array([0.4, 0.5, np.inf, np.inf]))[1] is None
    assert rs.crossing_summary(np.array([0.4, 0.4, 0.5, np.inf]))["share"] == {"0.4": 0.5, "0.5": 0.25, "none": 0.25}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))


def _cal_data(rng, n_cal=400, n_eval=60, rates=(0.3, 0.5, 0.8), spread=1.0):
    """통계가 임계값 근처에 퍼진 가짜 묶음 하나. spread가 0이면 보정 통계가 모두 같아 임계값이 흔들리지 않는다."""
    nr = len(rates)
    cal = {k: 10.0 + spread * rng.normal(size=(2, n_cal)) for k in rs.STATS}
    clean = {k: 10.0 + rng.normal(size=(2, n_eval)) for k in rs.STATS}
    pre = {k: 8.0 + rng.normal(size=(2, nr, n_eval)) for k in rs.STATS}
    post = {k: 9.0 + 6.0 * np.asarray(rates)[None, :, None] + rng.normal(size=(2, nr, n_eval)) for k in rs.STATS}
    g = {"label": "core", "cal": ["a", "b"], "eval": ["a", "b"], "seed0": 1, "seeds": n_cal,
         "calStat": cal, "clean": clean, "pre": pre, "post": post}
    return {"profile": "random", "scenarios": ["a", "b"], "plugin": "kfnis", "evalSeeds": n_eval, "rates": list(rates),
            "groups": [g]}


def test_cal_groups_follow_the_calibration_seed_ranges():
    from spoofguard import calibrate as cal
    from spoofguard.scenarios import CORE

    g = rs.cal_groups(["headon", "crossing", "nyc", "sf"])
    assert [x["label"] for x in g] == ["core", "nyc", "sf"]
    assert g[0]["cal"] == list(CORE) and g[0]["eval"] == ["headon", "crossing"]      # 보정은 늘 가상 시나리오 다섯으로 한다
    assert (g[0]["seed0"], g[0]["seeds"]) == (cal.CAL_SEED0, cal.CAL_SEEDS)
    assert (g[1]["seed0"], g[1]["seeds"]) == (cal.REGION_SEED0, cal.REGION_SEEDS) and g[1]["cal"] == ["nyc"]


def test_cal_thresholds_use_the_calibration_rules():
    from spoofguard.calibrate import _pick

    rng = np.random.default_rng(3)
    stat = {k: rng.gamma(2.0, 5.0, size=500) for k in rs.STATS}
    thr = rs.cal_thresholds(stat, 0.05)
    want = _pick(stat["rule"], stat["cusum"], None, 0.05)
    assert thr["rule"] == want["rule"]["threshold"] and thr["cusum"] == want["cusum"]["h"]
    assert (thr["fused_thr"], thr["fused_h"]) == (want["fused"]["threshold"], want["fused"]["h"])
    assert (stat["plugin"] > thr["plugin"]).mean() <= 0.05              # 플러그인: 분위수 바로 위(같은 값이면 경보 없음)
    assert np.nextafter(thr["plugin"], -np.inf) in stat["plugin"]


def test_cal_outcomes_need_a_quiet_start_and_a_late_crossing():
    one = lambda v: {k: np.array(v, dtype=float) for k in rs.STATS}
    g = {"clean": one([[5.0, 12.0]]), "pre": one([[[5.0, 12.0, 5.0]]]), "post": one([[[12.0, 20.0, 9.0]]])}
    thr = {"rule": 10.0, "cusum": 10.0, "ml": 10.0, "plugin": 10.0, "fused_thr": 10.0, "fused_h": 10.0}
    o = rs.cal_outcomes(g, thr)
    for k in rs.CAL_KINDS:
        assert o[k][0].tolist() == [[False, True]]
        assert o[k][1].tolist() == [[[True, False, False]]]      # 시작 전에 넘은 실행과 끝까지 못 넘은 실행은 탐지가 아니다
    thr["fused_h"] = 30.0                                          # 결합: CUSUM이 못 넘어도 규칙이 넘으면 탐지
    assert rs.cal_outcomes(g, thr)["fused"][1].tolist() == [[[True, False, False]]]


def test_cal_analysis_separates_calibration_and_evaluation_uncertainty():
    noisy = rs.cal_analysis(_cal_data(np.random.default_rng(5)), b=300)
    fixed = rs.cal_analysis(_cal_data(np.random.default_rng(5), spread=0.0), b=300)
    for d in fixed["detectors"]:                                   # 보정 통계가 모두 같으면 보정 시드 구간은 한 점이다
        assert d["fa"]["cal"][0] == d["fa"]["cal"][1] == d["fa"]["rate"]
        assert d["fa"]["joint"] == d["fa"]["eval"]
    d = noisy["detectors"][1]
    assert d["id"] == "cusum" and noisy["detectors"][4]["id"] == "kfnis"
    assert d["fa"]["cal"][0] < d["fa"]["cal"][1]
    width = lambda c: c[1] - c[0]
    assert width(d["blind"]["joint"]) >= width(d["blind"]["eval"]) - 1e-9 or width(d["fa"]["joint"]) >= width(d["fa"]["eval"]) - 1e-9
    assert len(d["detect"]) == 3 and set(d["crossing"]) == {"point", "eval", "cal", "joint"}
    g = noisy["groups"][0]["thresholds"]["cusum"]
    assert g["ci95"][0] <= g["point"] <= g["ci95"][1]
    pr = noisy["pairs"][0]
    assert (pr["a"], pr["b"]) == ("rule", "cusum") and len(noisy["pairs"]) == 10
    assert pr["blind"]["joint"][0] <= pr["blind"]["diff"] <= pr["blind"]["joint"][1]
    md = "\n".join(rs._cal_md({**noisy, "name": "t"}))
    assert "## 보정 시드까지 재표집" in md and "짝 비교" in md
    for d in noisy["detectors"]:                                   # 점추정은 횟수도 함께 둔다
        assert d["fa"]["k"] / d["fa"]["n"] == d["fa"]["rate"]
        assert abs(d["blind"]["k"] / d["blind"]["n"] - d["blind"]["rate"]) < 1e-12
        assert all(x["k"] / x["n"] == x["detect"] for x in d["detect"])
    rule, cusum = noisy["detectors"][0], noisy["detectors"][1]
    assert pr["blind"]["k"] == rule["blind"]["k"] - cusum["blind"]["k"] and pr["blind"]["n"] == rule["blind"]["n"]
    assert pr["fa"]["k"] == rule["fa"]["k"] - cusum["fa"]["k"]


def test_report_rounds_rates_and_differences_from_counts():
    # 1574 / 4000은 39.35%다. 속도별 비율의 평균은 0.39349999...가 되어 39.3으로 내려갈 수 있다.
    assert rs._pc({"rate": 0.39349999999999996, "k": 1574, "n": 4000}) == "39.4"
    assert rs._sg({"diff": 0.39349999999999996, "k": 1574, "n": 4000}) == "+39.4"
    assert rs._sg({"diff": -0.032499999999999994, "k": -13, "n": 400}) == "-3.3"
    assert rs._sg({"diff": 0.0, "k": 0, "n": 400}) == "+0.0"
    assert rs._sg({"diff": -0.0325}) == "-3.3" and rs._sg(0.021) == "+2.1"       # 횟수가 없는 옛 결과 파일
    assert rs._pd({"rate": 0.5, "detect": 0.39349999999999996, "k": 1574, "n": 4000}) == "39.4"
    assert rs._pd({"rate": 0.5, "detect": 0.3935}) == "39.4"

