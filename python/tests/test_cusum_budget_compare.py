"""tools/cusum_budget_compare.py: multi_cusum의 오경보 예산을 나누는 방식 비교(#85)."""
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import cusum_budget_compare as tool  # noqa: E402

from spoofguard import detectors  # noqa: E402


def test_threshold_at_rate_lets_at_most_that_share_exceed():
    x = np.arange(100.0)                      # 0, 1, ..., 99
    h = tool.threshold_at_rate(x, 0.05)
    assert h == 94.0 and (x > h).sum() == 5   # 95~99 다섯 개만 넘는다(5%)
    assert (x > tool.threshold_at_rate(x, 0.0)).sum() == 0
    assert tool.threshold_at_rate(x, 1.0) == float("-inf")   # 전부 넘어도 되면 기준이 없다


def test_union_rate_counts_a_run_once_even_if_two_residuals_exceed():
    maxima = {"position": np.array([10.0, 10.0, 0.0, 0.0]),
              "speed": np.array([10.0, 0.0, 10.0, 0.0]),
              "turn": np.zeros(4)}
    h = {"position": 5.0, "speed": 5.0, "turn": 5.0}
    assert tool.union_rate(maxima, h) == 0.75   # 실행 0은 둘이 넘어도 한 번으로 센다


def _maxima(n=1000, seed=0):
    rng = np.random.default_rng(seed)
    return {r: rng.exponential(10.0, n) for r in tool.RESIDUALS}


def test_split_thresholds_follow_each_share():
    m = _maxima()
    h = tool.thresholds_split(m, tool.SPLITS["weighted"])
    for r, share in tool.SPLITS["weighted"].items():
        assert (m[r] > h[r]).mean() <= share + 1e-12
    # 예산이 큰 잔차일수록 기준이 낮다(위치 4%, 속도·선회율 0.5%)
    assert h["position"] < h["speed"] and h["position"] < h["turn"]


def test_joint_thresholds_are_the_most_sensitive_within_the_budget():
    m = _maxima()
    h = tool.thresholds_joint(m, 0.05)
    assert tool.union_rate(m, h) <= 0.05
    # 잔차마다 한 실행씩 더 넘게 하면 예산을 넘는다(가장 민감한 값이다)
    lower = {r: float(np.sort(m[r])[::-1][int(round(1000 * (m[r] > h[r]).mean())) + 1]) for r in tool.RESIDUALS}
    assert tool.union_rate(m, lower) > 0.05


def test_joint_with_zero_budget_gives_the_maxima():
    m = _maxima(200)
    h = tool.thresholds_joint(m, 0.0)
    assert h == {r: float(m[r].max()) for r in tool.RESIDUALS}


def test_use_thresholds_changes_params_only_inside():
    before = dict(detectors.PARAMS["multi_cusum"])
    with tool.use_thresholds({"position": 1.0, "speed": 2.0, "turn": 3.0}):
        assert detectors.PARAMS["multi_cusum"] == {"h": 1.0, "h_speed": 2.0, "h_turn": 3.0}
    assert detectors.PARAMS["multi_cusum"] == before


def test_use_thresholds_restores_params_after_an_error():
    before = dict(detectors.PARAMS["multi_cusum"])
    with pytest.raises(RuntimeError):
        with tool.use_thresholds({"position": 1.0, "speed": 2.0, "turn": 3.0}):
            raise RuntimeError("실행 중 오류")
    assert detectors.PARAMS["multi_cusum"] == before


def test_make_methods_has_the_five_methods_and_the_current_values():
    methods = tool.make_methods(_maxima())
    assert tuple(methods) == tool.METHODS
    cur = detectors.PARAMS["multi_cusum"]
    assert methods["current"] == {"position": cur["h"], "speed": cur["h_speed"], "turn": cur["h_turn"]}


def test_collect_normal_rejects_seeds_over_the_calibration_range():
    for bad in (0, 1001):
        with pytest.raises(ValueError):
            tool.collect_normal(bad)


def test_collect_normal_gives_one_value_per_run_for_every_residual():
    m = tool.collect_normal(2)
    assert set(m) == set(tool.RESIDUALS)
    assert all(len(v) == 2 * 5 and np.isfinite(v).all() for v in m.values())   # 시드 2개 × 시나리오 5개


def test_evaluate_counts_add_up_and_huge_thresholds_never_alarm():
    h = {"position": 1e9, "speed": 1e9, "turn": 1e9}
    res = tool.evaluate(h, seeds=2)
    assert set(res) == {"none", "drift 0.3", "drift 0.5", "drift 0.8"}
    for c in res.values():
        assert c["n"] == 10 and c["detected"] + c["before"] + c["none"] == 10
    assert res["none"]["none"] == 10          # 기준이 아주 크면 위조가 없을 때 경보가 없다


def test_evaluate_uses_the_given_thresholds():
    # 위치 기준이 아주 작으면 위조 시작 전에도 울려서 위조 없는 실행이 모두 오경보다
    h = {"position": 1e-9, "speed": 1e9, "turn": 1e9}
    assert tool.evaluate(h, seeds=2)["none"]["before"] == 10


def test_main_prints_the_four_methods_and_writes_csv(tmp_path, capsys):
    out = tmp_path / "compare.csv"
    assert tool.main(["--cal-seeds", "2", "--eval-seeds", "2", "--sensor-seeds", "0", "-o", str(out)]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("| method |")
    for name in tool.METHODS:
        assert f"| {name} |" in printed
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",") == list(tool.COLUMNS) and len(lines) == 1 + len(tool.METHODS)

    

def test_joint_without_turn_leaves_turn_off_and_keeps_the_budget():
    m = _maxima()
    h = tool.thresholds_joint(m, 0.05, residuals=("position", "speed"))
    assert h["turn"] == float("inf")                       # 선회율로는 경보하지 않는다
    assert tool.union_rate(m, h) <= 0.05
    # 선회율을 빼면 같은 예산을 두 잔차가 나눠 쓰므로 세 잔차 joint보다 기준이 낮다(더 민감하다)
    full = tool.thresholds_joint(m, 0.05)
    assert h["position"] <= full["position"] and h["speed"] <= full["speed"]


def test_joint_residuals_default_is_all_three():
    m = _maxima()
    assert tool.thresholds_joint(m, 0.05) == tool.thresholds_joint(m, 0.05, residuals=tool.RESIDUALS)


def test_use_thresholds_accepts_infinite_threshold():
    before = dict(detectors.PARAMS["multi_cusum"])
    with tool.use_thresholds({"position": 1.0, "speed": 2.0, "turn": float("inf")}):
        assert detectors.PARAMS["multi_cusum"]["h_turn"] == float("inf")
    assert detectors.PARAMS["multi_cusum"] == before


def test_make_methods_has_joint_no_turn_with_turn_off():
    methods = tool.make_methods(_maxima())
    assert "joint_no_turn" in methods and methods["joint_no_turn"]["turn"] == float("inf")


def test_evaluate_sensor_counts_add_up_and_reports_delays():
    h = {"position": 27.81, "speed": 114.41, "turn": 53.22}
    paths = [os.path.join(os.path.dirname(HERE), "experiments", f) for f in tool.SENSOR_CONFIGS]
    res = tool.evaluate_sensor(h, paths, seeds=2)
    assert set(res) == {"spoof_c_sensors", "spoof_e_gyro_jump", "spoof_f_gyro_drift"}
    for c in res.values():
        assert c["detected"] + c["before"] + c["none"] == c["n"]
        if c["detected"]:
            assert 0 <= c["delay_median"] <= c["delay_p90"]


def test_evaluate_sensor_with_huge_thresholds_never_alarms():
    h = {"position": 1e9, "speed": 1e9, "turn": 1e9}
    paths = [os.path.join(os.path.dirname(HERE), "experiments", "spoof_e_gyro_jump.json")]
    c = tool.evaluate_sensor(h, paths, seeds=2)["spoof_e_gyro_jump"]
    assert c["detected"] == 0 and c["none"] == c["n"]
    assert c["delay_median"] != c["delay_median"]           # 경보가 없으면 nan


def test_main_prints_sensor_table_and_writes_its_csv(tmp_path, capsys):
    out = tmp_path / "sensor.csv"
    assert tool.main(["--cal-seeds", "2", "--eval-seeds", "1", "--sensor-seeds", "1",
                      "--sensor-out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "센서 위조" in printed and "| method | config |" in printed
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",") == list(tool.SENSOR_COLUMNS)
    assert len(lines) == 1 + len(tool.METHODS) * len(tool.SENSOR_CONFIGS)