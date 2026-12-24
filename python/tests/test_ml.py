import json
import math

import numpy as np
import pytest

from spoofguard import detectors, ml, simulate
from spoofguard.sim import make_noise, run_batch


def test_features_are_causal():
    """t까지의 입력이 같으면 t의 특징도 같다(미래 값을 쓰지 않는다)."""
    rng = np.random.default_rng(1)
    n = 120
    rvec = rng.normal(0, 3, (n, 2, 2))
    rvec[80:, 1] += 50.0                     # 실행 1만 80스텝 뒤부터 크게 달라진다
    dev = rng.normal(0, 0.05, (n, 2, 2))
    vel = np.tile([0.0, 6.0], (2, 1))
    f = ml.Features(2)
    xs = [f.update(rvec[i], dev[i], np.zeros(2), vel).copy() for i in range(n)]
    for i in range(80):
        assert np.allclose(xs[i][0], xs[i][1]) or not np.allclose(rvec[:i + 1, 0], rvec[:i + 1, 1])
    same = ml.Features(2)
    rv = rvec.copy()
    rv[:, 1] = rv[:, 0]
    dv = dev.copy()
    dv[:, 1] = dv[:, 0]
    a = [same.update(rv[i], dv[i], np.zeros(2), vel).copy() for i in range(80)]
    b = ml.Features(2)
    rv2 = rv.copy()
    rv2[60:, 1] += 100.0                     # 60스텝부터만 다르게
    c = [b.update(rv2[i], dv[i], np.zeros(2), vel).copy() for i in range(80)]
    for i in range(60):
        assert np.allclose(a[i][1], c[i][1])
    assert not np.allclose(a[70][1], c[70][1])


def test_features_window_statistics():
    f = ml.Features(1, window=10)
    vel = np.array([[0.0, 6.0]])
    for i in range(10):
        x = f.update(np.array([[float(i), 0.0]]), np.zeros((1, 2)), np.zeros(1), vel)
    names = list(ml.NAMES)
    assert x[0, names.index("res_mean")] == pytest.approx(math.log1p(4.5))
    assert x[0, names.index("res_max")] == pytest.approx(math.log1p(9.0))
    assert x[0, names.index("res_min5")] == pytest.approx(math.log1p(5.0))
    assert x[0, names.index("res_slope")] == pytest.approx(1.0)


def test_logistic_regression_recovers_a_separating_direction():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(4000, 3))
    y = (1.5 * x[:, 0] - 1.0 * x[:, 2] + rng.normal(0, 0.5, 4000) > 0).astype(float)
    coef, intercept = ml.fit_logistic(x, y, l2=1e-4)
    assert coef[0] > 1.0 and coef[2] < -0.5 and abs(coef[1]) < 0.3
    assert ml.auc(x @ coef + intercept, y) > 0.95


def test_auc_handles_ties_and_extremes():
    assert ml.auc([0.1, 0.2, 0.3, 0.4], [0, 0, 1, 1]) == 1.0
    assert ml.auc([0.4, 0.3, 0.2, 0.1], [0, 0, 1, 1]) == 0.0
    assert ml.auc([0.5, 0.5, 0.5, 0.5], [0, 1, 0, 1]) == 0.5
    assert ml.auc([1, 2], [1, 1]) is None


def test_hold_min_needs_consecutive_values():
    z = np.array([[0, 5, 5, 5, 5, 0, 5, 5, 5, 5, 5]], dtype=float)
    h = ml.hold_min(z, 5)
    assert np.isneginf(h[0, :4]).all()
    assert h[0, 4] == 0 and h[0, 10] == 5


def test_shipped_model_matches_the_feature_list():
    model = ml.load_model()
    assert model is not None, "ml_model.json이 패키지에 있어야 한다"
    assert model["features"] == list(ml.NAMES)
    assert len(model["coef"]) == len(ml.NAMES) == len(model["mean"]) == len(model["std"])
    assert {f["heldOut"] for f in model["cv"]["folds"]} >= {"headon", "crossing"}
    assert "ml" in detectors.PARAMS and math.isfinite(detectors.PARAMS["ml"]["z"])


def test_ml_detector_catches_a_moderate_drift_and_stays_quiet_without_spoofing():
    noise = make_noise(range(1001, 1021), 540, "random")
    spoof = run_batch("headon", "drift", 1.0, np.arange(20), True, noise, detector="ml", avoidance=True)
    assert (spoof["alarm_t"] >= spoof["spoof_start"]).mean() >= 0.9
    clean = run_batch("headon", "none", 0.0, np.arange(20), True, noise, detector="ml", avoidance=True)
    assert np.isnan(clean["alarm_t"]).mean() >= 0.8


def test_ml_rows_match_whether_or_not_other_detectors_share_the_batch():
    """특징은 ML 실행의 행만 계산하지만, 결과는 ML만 돌린 배치와 같아야 한다."""
    noise = make_noise(range(1001, 1007), 540, "random")
    alone = run_batch("crossing", "drift", 0.5, np.arange(6), True, noise, detector="ml")
    mixed = run_batch("crossing", "drift", 0.5, np.tile(np.arange(6), 2), True, noise,
                      detector=np.repeat(["fused", "ml"], 6))
    assert np.array_equal(alone["alarm_t"], mixed["alarm_t"][6:], equal_nan=True)


def test_dataset_rows_match_the_detector_features():
    ds = ml.build_dataset(seeds=2, scenarios=["headon"])
    assert ds["X"].shape[1:] == (541, len(ml.NAMES))
    assert set(ds["spoof"]) == {"none", "drift", "jump"}
    x, y = ml._rows(ds, np.arange(ds["X"].shape[0]))
    assert x.shape[0] == y.size and y.any() and not y.all()
    noise = make_noise([int(ds["seed"][0])], 540, "random")
    res = run_batch("headon", "none", 0.0, [0], False, noise, avoidance=True, features=True)
    assert np.allclose(res["features"][0], ds["X"][0], atol=1e-4)


def test_simulate_with_ml_detector_reports_ml_metadata():
    log = simulate("headon", "drift", 1.5, 3, detector="ml", profile="random")
    det = log["meta"]["detector"]
    assert det["type"] == "ml" and det["mlModel"]["type"] == "logistic"
    assert log["runs"]["on"]["frames"][200]["det"]["parts"]["ml"] is not None
    json.dumps(log)


def test_train_cross_validates_by_scenario(tmp_path):
    ds = ml.build_dataset(seeds=6, scenarios=["headon", "crossing"])
    model = ml.train(ds)
    assert [f["heldOut"] for f in model["cv"]["folds"]] == ["headon", "crossing"]
    out = tmp_path / "m.json"
    ml.save_model(model, str(out))
    again = ml.load_model(str(out))
    x = ds["X"][0, 100:110].astype(float)
    assert np.allclose(ml.logit(again, x), ml.logit(model, x), atol=1e-3)


def test_cv_split_keeps_scenario_and_seeds_apart():
    """학습과 처음 보는 시드의 검증은 시나리오도 시드도 겹치지 않는다. 같은 시드의 검증은 시드만 학습과 겹친다."""
    ds = ml.build_dataset(seeds=6, scenarios=["headon", "crossing"])
    seen_once = np.zeros(ds["X"].shape[0], dtype=int)
    for k in range(2):
        for g in range(3):
            tr, unseen, seen = ml.cv_split(ds, k, g, 3)
            assert set(ds["scenario"][tr]) == {1 - k} and set(ds["scenario"][unseen]) | set(ds["scenario"][seen]) == {k}
            assert not set(ds["seed"][tr]) & set(ds["seed"][unseen])
            assert set(ds["seed"][seen]) <= set(ds["seed"][tr])
            seen_once[unseen] += 1
    assert (seen_once == 1).all()                      # 실행마다 처음 보는 시드로 한 번만 검증한다


def test_cross_validate_counts_every_run_once_on_unseen_seeds():
    ds = ml.build_dataset(seeds=6, scenarios=["headon", "crossing"])
    res = ml.cross_validate(ds, seed_folds=3)
    assert [f["heldOut"] for f in res["folds"]] == ["headon", "crossing"]
    for f in res["folds"]:
        u, s = f["unseen"], f["seen"]
        assert u["falseAlarm"]["n"] == 6 and s["falseAlarm"]["n"] == 12            # 위조 없는 실행 6개, seen은 두 번씩
        assert sum(b["n"] for b in u["detectByRate"]) == 6 and u["jump"]["n"] == 2
        assert all(b["k"] <= b["n"] and len(b["rate"]) == 2 for b in u["detectByRate"])
    assert res["pooled"]["unseen"]["falseAlarm"]["n"] == 12

