import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import baseline  # noqa: E402


def _small(tmp_path):
    cfg = baseline.load_json(os.path.join(baseline.BASELINE, "config.json"))
    cfg.update(seeds=2, scenarios=["headon"])
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return cfg


def test_make_then_check_and_refuse_overwrite(tmp_path, capsys):
    _small(tmp_path)
    folder = str(tmp_path)
    assert baseline.main(["make", "--dir", folder]) == 0
    assert baseline.load_json(tmp_path / "manifest.json")["seedRange"] == [1001, 1002]
    with pytest.raises(SystemExit, match="이미 있습니다"):
        baseline.main(["make", "--dir", folder])
    assert baseline.main(["check", "--dir", folder]) == 0

    saved = baseline.load_json(tmp_path / "compare.json")
    saved["variants"][0]["falseAlarm"]["k"] += 1
    (tmp_path / "compare.json").write_text(json.dumps(saved), encoding="utf-8")
    assert baseline.main(["check", "--dir", folder]) == 1
    assert "variants[0].falseAlarm.k" in capsys.readouterr().out


def test_changed_condition_stops(tmp_path):
    cfg = _small(tmp_path)
    cfg["expect"]["seed0"] = 1
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(SystemExit, match="seed0"):
        baseline.main(["make", "--dir", str(tmp_path)])
    assert not (tmp_path / "compare.json").exists()


def test_diff_ignores_time_but_not_counts():
    a = {"meta": {"createdAt": "x", "seconds": 1.0, "seeds": 2}, "p": 0.1}
    assert baseline.diff(a, {"meta": {"createdAt": "y", "seconds": 2.0, "seeds": 2}, "p": 0.1 + 1e-17}) == []
    assert baseline.diff(a, {"meta": {"createdAt": "x", "seconds": 1.0, "seeds": 3}, "p": 0.1}) == ["meta.seeds: 2 → 3"]


def test_committed_baseline_matches_config():
    cfg = baseline.load_json(os.path.join(baseline.BASELINE, "config.json"))
    res = baseline.load_json(os.path.join(baseline.BASELINE, "compare.json"))
    assert baseline.check_expect(cfg, res) == []
    assert (res["meta"]["seeds"], res["meta"]["scenarios"]) == (cfg["seeds"], cfg["scenarios"])
