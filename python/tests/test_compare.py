import csv
import json

import numpy as np
import pytest

from spoofguard import compare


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
