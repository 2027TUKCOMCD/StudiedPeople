import csv
import json

import numpy as np
import pytest

from spoofguard import compare, detectors, sim, sweep


def test_mcnemar_exact_matches_binomial_tail():
    # 불일치 10쌍이 9:1로 갈리면 양측 p = 2 × P(X ≤ 1), X ~ Bin(10, 0.5) = 22/1024
    a = np.array([True] * 9 + [False] * 1 + [True] * 5)
    b = np.array([False] * 9 + [True] * 1 + [True] * 5)
    r = compare.mcnemar(a, b)
    assert (r["onlyA"], r["onlyB"]) == (9, 1)
    assert r["p"] == pytest.approx(22 / 1024)
    assert compare.mcnemar(a, a)["p"] == 1.0
    assert compare.mcnemar([True, False], [False, True])["p"] == 1.0


def test_mcnemar_stays_finite_for_many_pairs():
    a = np.r_[np.ones(3000, bool), np.zeros(10, bool)]
    b = np.r_[np.zeros(3000, bool), np.ones(10, bool)]
    p = compare.mcnemar(a, b)["p"]
    assert 0.0 <= p < 1e-300 or p == 0.0


def test_holm_adjustment():
    assert compare.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert compare.holm([0.5]) == [0.5]


def test_compare_writes_report_and_pairs(tmp_path):
    res = compare.run_compare(seeds=4, scenarios=["headon"], rates=(0.5, 1.5), quiet=True)
    ids = [v["id"] for v in res["variants"]]
    assert ids == ["legacy", "rule", "cusum", "fused", "ml"]
    assert len(res["pairs"]) == 10
    for v in res["variants"]:
        assert v["detect"][0]["n"] == 4 and v["falseAlarm"]["n"] == 4 and v["jumpDetect"]["n"] == 4
    compare.write_outputs(res, str(tmp_path))
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "McNemar" in report and "ML (보정)" in report and "시나리오 하나 빼기" in report
    rows = list(csv.DictReader(open(tmp_path / "mcnemar.csv", encoding="utf-8")))
    assert {r["scope"] for r in rows} >= {"blind", "false_alarm", "rate=0.5"}
    json.loads((tmp_path / "compare.json").read_text(encoding="utf-8"))


def test_residual_variants_are_separate_from_defaults():
    ids = ["position_cusum", "position_turn_cusum", "multi_cusum"]
    assert [v["id"] for v in sweep.RESIDUAL_VARIANTS] == ids
    assert [v["detector"] for v in sweep.RESIDUAL_VARIANTS] == ids
    assert [v["id"] for v in sweep.VARIANTS] == ["legacy", "rule", "cusum", "fused", "ml"]


def test_old_profile_keeps_only_the_validation_for_inherited_limits(tmp_path):
    original = detectors.PARAMS
    limits = {"h": 1, "h_turn": 4, "h_speed": 12}
    saved = {**original, "profiles": {"channel": {"multi_cusum": limits}}}
    with detectors.use_params(detectors.merge_params(saved)):
        result = compare.run_compare(seeds=2, scenarios=["headon"], variants=compare.RESIDUAL_VARIANTS,
                                     profile="channel", quiet=True)
        replay = sim.simulate("headon", "none", detector="multi_cusum", profile="channel")["meta"]["detector"]
    compare.write_outputs(result, tmp_path)
    data = json.loads((tmp_path / "compare.json").read_text(encoding="utf-8"))
    meta = data["meta"]
    multi = data["variants"][2]
    assert multi["thresholdsByScenario"] == [limits] and replay["residualThresholds"] == limits
    assert replay["calibration"] == "channel" and replay["falseAlarmBudget"] is None
    validation = original["residualCalibration"]["validation"]
    assert meta["validation"] == {k: v for k, v in validation.items() if k != "multi_cusum"}
    assert meta["budget"] is None and "1~1000" not in meta["calibrationSeeds"]
    assert multi["budget"] is None and not multi["overBudget"]
    for row in data["variants"][:2]:
        assert row["budget"] == 0.05 and "1~1000 (random)" in row["calibrationSeeds"]
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "위치 + 선회율 + 속도 오경보 예산과 보정 시드 미기록" in report
    assert "1~400" not in report and "위치 + 선회율 + 속도 ※" not in report
    assert "위치만 오경보 예산 5.0%, 보정 시드 가상 시나리오 1~1000 (random)" in report


@pytest.fixture
def nyc_position_params():
    p = detectors.PARAMS
    nyc = {"position_cusum": p["position_cusum"], "residualCalibration": p["residualCalibration"]}
    return detectors.merge_params({**p, "regions": {"nyc": nyc}})


def test_pooled_position_record_ignores_other_configurations(nyc_position_params):
    kind = "position_cusum"
    record = nyc_position_params["regions"]["nyc"]["residualCalibration"]
    for group in ("calibration", "validation"):
        record[group] = {kind: record[group][kind]}
    with detectors.use_params(nyc_position_params):
        res = compare.run_compare(seeds=1, scenarios=["headon", "nyc"], rates=(0.5,),
                                  variants=compare.RESIDUAL_VARIANTS[:1], quiet=True)
    assert res["meta"]["validation"] == record["validation"]
    assert res["meta"]["budget"] == 0.05
    assert res["meta"]["calibrationSeeds"] == "가상 시나리오 1~1000 (random)"
    assert "오경보 예산 5%(보정 시드 가상 시나리오 1~1000 (random))" in compare.report_md(res)


@pytest.mark.parametrize("group, field", [("calibration", "rank"), ("validation", "count"), (None, "validationSeed0")])
def test_pooled_position_record_rejects_conflicting_data(nyc_position_params, group, field):
    kind = "position_cusum"
    record = nyc_position_params["regions"]["nyc"]["residualCalibration"]
    target = record[group][kind] if group else record
    target[field] += 1
    limits = {sc: nyc_position_params[kind] for sc in ("headon", "nyc")}
    with detectors.use_params(nyc_position_params):
        assert not compare._residual_record(kind, limits, "random")


def test_one_regional_override_invalidates_a_pooled_validation():
    kind = "position_turn_cusum"
    saved = {**detectors.PARAMS, "regions": {"nyc": {kind: {"h_turn": 3}}}}
    with detectors.use_params(detectors.merge_params(saved)):
        res = compare.run_compare(seeds=1, scenarios=["headon", "nyc"], rates=(0.5,),
                                  variants=compare.RESIDUAL_VARIANTS[1:2], quiet=True)
        replay = sim.simulate("nyc", "none", detector=kind, profile="random")["meta"]["detector"]
    assert replay["calibration"] == "nyc" and replay["falseAlarmBudget"] is None
    assert res["variants"][0]["h_turn"] is None
    assert not res["meta"]["validation"] and res["meta"]["budget"] is None
    assert "기록" in res["meta"]["calibrationSeeds"]
    report = compare.report_md(res)
    assert "1~1000" not in report and "미기록" in report


def test_matching_channel_record_reports_its_own_budget_seeds_and_validation():
    kind = "multi_cusum"
    validation = {kind: {"count": 7, "runs": 100, "rate": 0.07}}
    channel = {kind: {"h": 1, "h_turn": 4, "h_speed": 12},
               "residualCalibration": {"budget": 0.1, "seed0": 1, "seeds": 20, "profile": "channel",
                                       "validation": validation}}
    p = detectors.merge_params({**detectors.PARAMS, "profiles": {"channel": channel}})
    with detectors.use_params(p):
        res = compare.run_compare(seeds=1, scenarios=["headon"], rates=(0.5,),
                                  variants=compare.RESIDUAL_VARIANTS[2:], profile="channel", quiet=True)
    assert res["meta"]["validation"] == validation and res["meta"]["budget"] == 0.1
    assert res["meta"]["calibrationSeeds"] == "가상 시나리오 1~20 (channel)"
    assert "오경보 예산 10%(보정 시드 가상 시나리오 1~20 (channel))" in compare.report_md(res)


def test_compare_rejects_unknown_detector_before_noise(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("알 수 없는 탐지기를 검사하기 전에 교란을 만들었다")

    monkeypatch.setattr(sweep, "make_noise", unexpected)
    bad = {"id": "bad", "label": "잘못된 구성", "detector": "unknown_cusum"}
    with pytest.raises(ValueError, match="unknown_cusum"):
        compare.run_compare(seeds=2, scenarios=["headon"], variants=[*sweep.VARIANTS, bad], quiet=True)


def test_residual_compare_same_seeds_and_one_off_group(tmp_path, monkeypatch):
    args = ["--residuals", "--scenarios", "headon", "--seeds", "4", "--save-runs", "--quiet"]
    monkeypatch.chdir(tmp_path)
    a, b = tmp_path / "results" / "compare-residuals", tmp_path / "b"
    assert compare.main(args) == 0
    assert not (tmp_path / "results" / "compare").exists()
    assert compare.main([*args, "-o", str(b)]) == 0
    for name in ("summary.csv", "mcnemar.csv"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    data = json.loads((a / "compare.json").read_text(encoding="utf-8"))
    ids = ["position_cusum", "position_turn_cusum", "multi_cusum"]
    assert [v["id"] for v in data["variants"]] == ids
    # 구성별로 임계값이 달라서 잔차를 더한다고 항상 빨라지지는 않는다.
    assert [v["jumpDelayMedian"] for v in data["variants"]] == [2.0, 3.0, 2.0]
    for v in data["variants"]:
        assert v["thresholdsByScenario"] == [detectors.PARAMS[v["detector"]]]
    assert len(data["pairs"]) == 3
    assert data["meta"]["seed0"] == 1001
    # 속도별 OFF 1 + ON 3, 위조 없음과 점프는 속도에 관계없이 ON만 3개씩
    assert data["meta"]["runs"] == 4 * (len(sweep.RATES) * 4 + 2 * 3)
    assert data["meta"]["validation"] == detectors.PARAMS["residualCalibration"]["validation"]
    assert data["mlCv"] is None
    with np.load(a / "runs.npz") as first, np.load(b / "runs.npz") as second:
        assert first["variants"].tolist() == ids
        assert first["det"].shape == (3, 1, len(sweep.RATES), 4)
        assert first["collOff"].shape == (1, len(sweep.RATES), 4)
        assert first["fa"].shape == first["jumpDet"].shape == (3, 1, 4)
        for key in first:
            np.testing.assert_array_equal(first[key], second[key])
    report = (a / "report.md").read_text(encoding="utf-8")
    assert "| 속도 (m/s) | 위치만 | 위치 + 선회율 | 위치 + 선회율 + 속도 |" in report
    assert "| 0.3 | 25.0% | 75.0% | 75.0% |" in report
    by_scenario = report.split("## 3.", 1)[1].split("## 4.", 1)[0]
    assert "50.0%" in by_scenario
    assert "h (위치 16.51)" in report
    assert "h (위치 21.96, 선회율 52.6)" in report
    assert "h (위치 27.81, 선회율 53.22, 속도 114.41)" in report
    assert "임시" not in report and "재보정 전" not in report and "ML 탐지기 일반화" not in report
    assert "## 6. 해석할 때 주의할 점" in report
