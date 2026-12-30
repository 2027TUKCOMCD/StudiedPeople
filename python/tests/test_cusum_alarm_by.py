"""tools/cusum_alarm_by.py: 첫 경보를 어느 잔차가 울렸는지 세는 도구(#85)."""
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import cusum_alarm_by as tool  # noqa: E402

from spoofguard import experiments as ex  # noqa: E402
from spoofguard import sim  # noqa: E402

EXPERIMENTS = os.path.join(HERE, "..", "experiments")
SPOOF_C = os.path.join(EXPERIMENTS, "spoof_c_sensors.json")
SPOOF_E = os.path.join(EXPERIMENTS, "spoof_e_gyro_jump.json")


def test_classify_splits_the_first_alarm():
    alarm_t = [np.nan, 50.0, 120.0, 130.0, 140.0, 150.0, 160.0]
    by = ["", "position", "speed", "turn", "reacq", "", "weird"]
    out = tool.classify(alarm_t, by, np.full(7, 100.0))
    # 경보 없음, 시작(100 s) 전의 경보, 잔차 이름 셋, reacq, 이름 없음, 모르는 이름
    assert list(out) == ["none", "before", "speed", "turn", "reacq", "other", "other"]


def test_alarm_before_the_start_is_before_whatever_its_name():
    out = tool.classify([10.0, 10.0], ["turn", "position"], [100.0, 100.0])
    assert list(out) == ["before", "before"]


def test_alarm_at_the_start_counts_as_after():
    # experiments도 alarm_t >= 시작이면 위조를 잡은 것으로 센다
    assert list(tool.classify([100.0], ["position"], [100.0])) == ["position"]


def test_every_alarm_is_before_when_nothing_is_forged():
    out = tool.classify([30.0, np.nan], ["position", ""], [np.nan, np.nan])
    assert list(out) == ["before", "none"]


def test_count_labels_has_every_label_and_sums_to_n():
    labels = tool.classify([np.nan, 50.0, 120.0], ["", "turn", "speed"], np.full(3, 100.0))
    counts = tool.count_labels(labels)
    assert tuple(counts) == tool.LABELS and sum(counts.values()) == 3
    assert counts["none"] == 1 and counts["before"] == 1 and counts["speed"] == 1


def _small(path, scenarios, count=3):
    raw = dict(ex.load_config(path))
    raw["scenarios"] = scenarios
    raw["seeds"] = {"start": 1001, "count": count}
    return ex.validate_config(raw)


def test_gyro_only_spoof_is_caught_by_the_position_residual():
    # 자이로만 위조(E)에서는 위치 잔차가 먼저 울렸다(제 환경에서 200개 시드 모두)
    rows = tool.run_config(_small(SPOOF_E, ["headon"]), "multi_cusum", True)
    assert len(rows) == 1 and rows[0]["scenario"] == "headon" and rows[0]["n"] == 3
    assert rows[0]["position"] == 3 and rows[0]["before"] == 0


def test_run_config_matches_run_batch_directly():
    # 도구가 센 값이 run_batch의 alarm_by를 그대로 센 값과 같다
    cfg = _small(SPOOF_C, ["crossing"], count=6)
    row = tool.run_config(cfg, "multi_cusum", True)[0]
    n = sim.run_steps("crossing")
    noise = sim.make_noise(cfg["seeds"], n, cfg["profile"])
    thr = ex._base_threshold("multi_cusum", scenario="crossing", profile=cfg["profile"])
    res = sim.run_batch("crossing", "drift", np.full(6, 1.5), np.arange(6), np.ones(6, dtype=bool), noise,
                        threshold=np.full(6, thr), avoidance=True, detector="multi_cusum",
                        sensor_spoof=cfg["sensor_spoof"])
    start = np.fmin(res["spoof_start"], res["sensor_spoof_start"])
    assert row == {**row, **tool.count_labels(tool.classify(res["alarm_t"], res["alarm_by"], start))}
    assert sum(row[k] for k in tool.LABELS) == 6


def test_total_row_adds_the_conditions():
    cfg = _small(SPOOF_E, ["headon", "crossing"])
    rows = tool.run_config(cfg, "multi_cusum", True)
    total = tool.total_row(rows)
    assert total["scenario"] == "합계" and total["n"] == 6
    assert all(total[k] == sum(r[k] for r in rows) for k in tool.LABELS)


def test_main_prints_a_table_and_writes_csv(tmp_path, capsys):
    out = tmp_path / "alarm_by.csv"
    assert tool.main([SPOOF_E, "--seeds", "2", "-o", str(out)]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("| config | scenario |") and "합계" in printed
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",") == list(tool.COLUMNS) and len(lines) == 1 + 5 + 1   # 시나리오 5개와 합계