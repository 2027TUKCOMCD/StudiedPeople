import csv
import json

import numpy as np
import pytest

from spoofguard import compare, detectors, sweep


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
