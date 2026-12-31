"""잔차별 CUSUM의 구성별 보정과 파일 호환성."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from spoofguard import calibrate as cal, detectors, sim
from spoofguard.api import compute

PARAMS = Path(detectors.PARAMS_FILE)
KINDS = ("position_cusum", "position_turn_cusum", "multi_cusum")


def test_package_preserves_every_preexisting_parameter():
    # 기존 5종의 기준선을 만들 때 기록한 파일 해시다. 현재 코드나 PARAMS로 기대값을 만들지 않는다.
    manifest = json.loads((PARAMS.parents[2] / "baseline/manifest.json").read_text(encoding="utf-8"))
    saved = json.loads(PARAMS.read_text(encoding="utf-8"))
    for key in (*KINDS, "residualCalibration"):
        assert key in saved
        del saved[key]
    old = json.dumps(saved, ensure_ascii=False, indent=2) + "\n"
    assert hashlib.sha256(old.encode()).hexdigest() == manifest["inputsSha256"][PARAMS.name]


def test_file_and_api_load_per_variant_limits(tmp_path):
    saved = {
        "position_cusum": {"h": 1.0},
        "position_turn_cusum": {"h": 2.0, "h_turn": 20.0},
        "multi_cusum": {"h": 3.0, "h_turn": 30.0, "h_speed": 300.0},
    }
    path = tmp_path / "params.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    p = detectors.load_params(path)
    assert p == compute.merge_params(saved)
    for kind in KINDS:
        assert detectors.residual_limits(kind, p) == saved[kind]
        assert detectors.thresholds_for(kind, params=p)[1] == saved[kind]["h"]
    det = detectors.Detector(4, [*KINDS, "position_turn_cusum"], params=p, cusum_h=[np.nan] * 3 + [9])
    assert det.cusum_h.tolist() == [1, 2, 3, 9]
    assert det.h_turn.tolist() == [np.inf, 20, 30, 20]
    assert det.h_speed.tolist() == [np.inf, np.inf, 300, np.inf]


def test_old_files_still_share_the_multi_cusum_limits():
    for saved, expected in [({}, [35.51, 54.52, 144.2]),
                            ({"multi_cusum": {"h": 4, "h_turn": 5, "h_speed": 6}}, [4, 5, 6])]:
        h, turn, speed = expected
        det = detectors.Detector(3, KINDS, params=detectors.merge_params(saved))
        assert det.cusum_h.tolist() == [h] * 3
        assert det.h_turn.tolist() == [np.inf, turn, turn]
        assert det.h_speed.tolist() == [np.inf, np.inf, speed]


def test_partial_file_only_falls_back_for_missing_keys():
    saved = {"position_turn_cusum": {"h_turn": 9}, "multi_cusum": {"h": 7}}
    assert detectors.residual_limits("position_turn_cusum", saved) == {"h": 7, "h_turn": 9}


def test_profile_and_region_override_only_the_given_limits():
    p = detectors.merge_params({
        "position_turn_cusum": {"h": 2, "h_turn": 20},
        "profiles": {"channel": {"position_turn_cusum": {"h_turn": 30},
                                 "regions": {"nyc": {"position_turn_cusum": {"h": 8}}}}},
    })
    kind = "position_turn_cusum"
    assert detectors.residual_limits(kind, detectors.params_for("nyc", p)) == {"h": 2, "h_turn": 20}
    assert detectors.residual_limits(kind, detectors.params_for("headon", p, "channel")) == {"h": 2, "h_turn": 30}
    assert detectors.residual_limits(kind, detectors.params_for("nyc", p, "channel")) == {"h": 8, "h_turn": 30}
    assert detectors.calibration_label("headon", "channel", p, kind) == "channel"
    assert detectors.calibration_label("nyc", "channel", p, kind) == "channel/nyc"
    assert detectors.calibration_label("nyc", "channel", p, "position_cusum") == "core"


def test_common_rank_counts_each_run_once_per_configuration():
    # 내림차순 앞 두 개씩을 넘기면 위치와 선회율은 0번 실행만 겹친다.
    # 둘의 합집합은 3건, 속도까지 넣으면 5건이라 세 잔차는 한 단계 더 엄격해야 한다.
    pos = np.arange(9, -1, -1, dtype=float)
    stats = {"h": pos[None, :], "h_turn": np.array([[90, 70, 60, 80, 50, 40, 30, 20, 10, 0]]),
             "h_speed": np.array([[0, 1, 2, 3, 9, 8, 7, 6, 5, 4]])}
    picked = cal._pick(pos, pos, None, 0.3, residuals=stats)
    assert picked["position_cusum"] == {"h": 6}
    assert picked["position_turn_cusum"] == {"h": 7, "h_turn": 70}
    assert picked["multi_cusum"] == {"h": 8, "h_turn": 80, "h_speed": 8}
    observed = picked["residualCalibration"]["calibration"]
    assert [observed[k]["count"] for k in KINDS] == [3, 3, 2]
    assert [observed[k]["rank"] for k in KINDS] == [4, 3, 2]


@pytest.mark.parametrize("row, threshold, hits", [
    ([9, 8, 8, 8, 1], 8, 1),             # 같은 값은 모두 경보에서 빠진다.
    ([9, 8.006, 8.004, 1, 0], 8.01, 1),  # 8.00으로 반올림하면 3건으로 늘어난다.
    ([9, 8, 4.07, 1, 0], 4.07, 2),       # 4.07 * 100은 407보다 조금 크지만 4.07은 그대로 쓴다.
    ([0, 0, 0, 0, 0], 0.01, 0),          # 점수를 0으로 나누지 않는다.
])
def test_strict_comparison_uses_the_saved_precision(row, threshold, hits):
    x = np.array(row, dtype=float)
    stats = {key: x[None, :] for key in ("h", "h_turn", "h_speed")}
    picked = json.loads(json.dumps(cal._pick(x, x, None, 0.4, residuals=stats)))
    for kind in KINDS:
        assert set(picked[kind].values()) == {threshold}
        assert picked["residualCalibration"]["calibration"][kind]["count"] == hits


def test_validation_resamples_whole_seeds_and_ignores_inactive_residuals():
    # 같은 시드의 다섯 실행이 똑같이 움직여 독립인 시드는 4개다.
    stats = {key: np.tile(row, (5, 1)) for key, row in {
        "h": [2, 1, 1, 1], "h_turn": [2, 2, 1, 1], "h_speed": [1, 2, 2, 1]}.items()}
    pos = stats["h"].ravel()
    params = cal._pick(pos, pos, None, 0.05)
    for kind in KINDS:
        params[kind] = {"h": 1, "h_speed": 1, "h_turn": 1}
    v = cal._validate(params, pos, pos, None, residuals=stats)
    for kind, k in zip(KINDS, [5, 10, 15]):
        assert (v[kind]["count"], v[kind]["runs"], v[kind]["rate"]) == (k, 20, k / 20)
        assert v[kind]["ci95"] == pytest.approx(cal.wilson(k, 20), abs=0.00005)
    assert v["position_cusum"]["seedCi95"] == [0, 0.75]
    assert v["position_turn_cusum"]["seedCi95"] == [0, 1]


@pytest.mark.parametrize("seeds", [1000, 1001])
def test_calibration_uses_only_clean_calibration_seeds(monkeypatch, seeds):
    calls = []
    monkeypatch.setattr(cal.ml, "load_model", lambda: None)
    monkeypatch.setattr(cal, "make_noise", lambda seeds, n, profile: (list(seeds), profile))

    def clean(sc, spoof, rate, ids, on, noise, avoidance, detector):
        seeds, profile = noise
        assert spoof == "none" and rate == 0 and not on and avoidance
        assert profile == "random"
        np.testing.assert_array_equal(ids, np.arange(len(seeds)))
        calls.append((sc, seeds[0], seeds[-1]))
        x = np.array(seeds, dtype=float)
        return {"rule_stat_max": x, "cusum_stat_max": x, "ml_stat_max": x,
                "turn_cusum_max": x * 10, "speed_cusum_max": x * 100}

    monkeypatch.setattr(cal, "run_batch", clean)
    out = cal.calibrate(seeds=seeds, validation_seeds=4)
    assert calls == [(sc, start, end) for start, end in [(1, seeds), (50001, 50004)] for sc in cal.CORE]
    assert out["seeds"] == seeds
    assert out["multi_cusum"] == {"h": 950, "h_turn": 9500, "h_speed": 95000}
    meta = out["residualCalibration"]
    assert meta["seeds"] == 1000 and meta["validationSeeds"] == 4
    assert all(meta["validation"][k]["count"] == 20 for k in KINDS)
    assert "ml" not in out


def test_missing_normalization_cannot_produce_zero_thresholds(monkeypatch):
    monkeypatch.setattr(detectors, "load_residual_baseline", lambda: None)
    with pytest.raises(ValueError, match="residual_baseline"):
        cal._clean_stats(1, 1, "random", True, ("headon",), residuals=True)


def test_package_records_calibration_and_independent_validation():
    saved = json.loads(PARAMS.read_text(encoding="utf-8"))
    meta = saved["residualCalibration"]
    assert (meta["profile"], meta["avoidance"], meta["budget"]) == ("random", True, 0.05)
    assert meta["scenarios"] == list(cal.CORE)
    assert (meta["seed0"], meta["seeds"], meta["validationSeed0"], meta["validationSeeds"]) == (1, 1000, 50001, 200)
    assert meta["method"] and meta["resid_delta"] == detectors.BASE["resid_delta"]
    assert detectors.PARAMS["residualCalibration"] == meta
    for kind in KINDS:
        assert set(saved[kind]) == set(detectors.RESIDUAL_CUSUMS[kind])
        assert detectors.residual_limits(kind) == saved[kind]
        c, v = meta["calibration"][kind], meta["validation"][kind]
        assert c["runs"] == 5000 and c["rate"] == c["count"] / 5000
        assert 0.049 <= c["rate"] <= 0.05
        assert v["runs"] == 1000 and v["rate"] == v["count"] / 1000
        assert v["ci95"] == pytest.approx(cal.wilson(v["count"], v["runs"]), abs=0.00005)
        assert v["seedCi95"][0] <= v["rate"] <= v["seedCi95"][1]


def test_saved_limits_predict_each_alarm_in_a_mixed_batch():
    # 위치 기준 사이의 값 두 개와 속도, 선회율만 넘는 실행을 같은 배치에 넣는다.
    seeds = [50037, 50053, 50073, 50058]
    noise = sim.make_noise(seeds, sim.run_steps("headon"), "random")
    n = len(seeds)
    r = sim.run_batch("headon", "none", 0, np.tile(np.arange(n), 4), np.repeat([False, True, True, True], n),
                      noise, detector=np.repeat(["fused", *KINDS], n), avoidance=True)
    maxima = {"h": r["cusum_stat_max"][:n], "h_turn": r["turn_cusum_max"][:n], "h_speed": r["speed_cusum_max"][:n]}
    saved = json.loads(PARAMS.read_text(encoding="utf-8"))
    for kind, alarms in zip(KINDS, r["alarm_t"].reshape(4, n)[1:]):
        expected = np.any([maxima[key] > h for key, h in saved[kind].items()], axis=0)
        np.testing.assert_array_equal(np.isfinite(alarms), expected)
    assert r["alarm_by"].reshape(4, n)[1:].tolist() == [
        ["position", "position", "", ""], ["", "position", "", "turn"], ["", "", "speed", "turn"]]


def test_replay_identifies_the_actual_calibration_on_a_different_profile():
    log = sim.simulate("headon", "none", detector="position_turn_cusum", profile="channel")
    meta = log["meta"]["detector"]
    assert meta["calibration"] == "core"
    assert meta["falseAlarmBudget"] == detectors.PARAMS["residualCalibration"]["budget"]
    assert meta["residualThresholds"] == detectors.PARAMS["position_turn_cusum"]
    assert meta["cusumH"] == meta["residualThresholds"]["h"]


@pytest.mark.parametrize("kind, scenario, label, expected, alarm", [
    ("position_cusum", "headon", "channel", {"h": 1}, 229),
    ("position_cusum", "nyc", "channel/nyc", {"h": 2}, 109),
    ("position_turn_cusum", "headon", "channel", {"h": 1, "h_turn": 4}, 107),
    ("position_turn_cusum", "nyc", "channel/nyc", {"h": 2, "h_turn": 8}, 108),
])
def test_replay_labels_inherited_thresholds_from_old_profiles(kind, scenario, label, expected, alarm):
    channel = {"multi_cusum": {"h": 1, "h_turn": 4, "h_speed": 12},
               "regions": {"nyc": {"multi_cusum": {"h": 2, "h_turn": 8}}}}
    with detectors.use_params(detectors.merge_params({"profiles": {"channel": channel}})):
        log = sim.simulate(scenario, "none", seed=3, detector=kind, profile="channel")
    meta = log["meta"]["detector"]
    assert meta["residualThresholds"] == expected and meta["cusumH"] == expected["h"]
    assert log["runs"]["on"]["events"]["alarmT"] == alarm
    assert meta["calibration"] == label


def test_calibration_label_follows_only_the_effective_thresholds():
    # 위치는 구성 전용값이 공통값보다 우선한다. 선회율은 공통값을 물려받고 속도는 꺼져 있다.
    channel = {"multi_cusum": {"h": 1, "h_turn": 4},
               "regions": {"nyc": {"multi_cusum": {"h": 2, "h_speed": 9},
                                   "position_turn_cusum": {"h_speed": 8}},
                           "sf": {"multi_cusum": {"h_turn": 8}}}}
    p = detectors.merge_params({"position_cusum": {"h": 3}, "position_turn_cusum": {"h": 5},
                                "profiles": {"channel": channel}})
    for kind, sc, expected, label in [
        ("position_cusum", "nyc", {"h": 3}, "core"),
        ("position_turn_cusum", "nyc", {"h": 5, "h_turn": 4}, "channel"),
        ("position_turn_cusum", "sf", {"h": 5, "h_turn": 8}, "channel/sf"),
        ("multi_cusum", "nyc", {"h": 2, "h_turn": 4, "h_speed": 9}, "channel/nyc"),
    ]:
        assert detectors.residual_limits(kind, detectors.params_for(sc, p, "channel")) == expected
        assert detectors.calibration_label(sc, "channel", p, kind) == label


def test_only_active_channel_and_region_limits_determine_the_replay_budget():
    kind = "position_turn_cusum"
    channel = {kind: {"h": 11, "h_turn": 22}, "multi_cusum": {"h": 1},
               "residualCalibration": {"budget": 0.1, "validation": {kind: {"rate": 0.09}}},
               "regions": {"nyc": {kind: {"h_speed": 3}}, "sf": {kind: {"h_turn": 4}}}}
    p = detectors.merge_params({**detectors.PARAMS, "profiles": {"channel": channel}})
    with detectors.use_params(p):
        for sc, selected, expected in [("headon", kind, 0.1), ("nyc", kind, 0.1), ("sf", kind, None),
                                       ("headon", "multi_cusum", None), ("headon", "position_cusum", 0.05)]:
            meta = sim.simulate(sc, "none", detector=selected, profile="channel")["meta"]["detector"]
            assert meta["falseAlarmBudget"] == expected


def test_merged_params_exclude_records_for_changed_active_keys():
    original = detectors.PARAMS["residualCalibration"]
    channel = {"multi_cusum": {"h_speed": 12}, "position_cusum": {"h_turn": 4},
               "regions": {"nyc": {"position_turn_cusum": {"h_turn": 3}}}}
    p = detectors.merge_params({**detectors.PARAMS, "profiles": {"channel": channel}})
    for sc, keep in [("headon", KINDS[:2]), ("nyc", KINDS[:1])]:
        meta = detectors.params_for(sc, p, "channel")["residualCalibration"]
        for group in ("calibration", "validation"):
            assert meta[group] == {k: original[group][k] for k in keep}
    assert list(original["validation"]) == list(KINDS)
