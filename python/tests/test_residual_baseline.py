"""정상 구간 기준값(residual_baseline.py) 테스트."""
import json
import math

import numpy as np
import pytest

from spoofguard import residual_baseline as rb
from spoofguard.calibrate import CAL_SEED0, CAL_SEEDS
from spoofguard.detectors import BASE
from spoofguard.residuals import SpeedResidual
from spoofguard.sim import DT, make_noise, run_batch, run_steps


def test_mean_std_from_sums():
    # 값 1, 2, 3, 4: 평균 2.5, 모집단 표준편차 √1.25
    mean, std = rb.mean_std({"sum": 10.0, "sumsq": 30.0, "n": 4})
    assert mean == pytest.approx(2.5)
    assert std == pytest.approx(math.sqrt(1.25))


def test_mean_std_constant_values_give_zero_std():
    # 값이 모두 같으면 표준편차는 0이다. 부동소수점 오차로 분산이 음수가 돼도 0으로 막는다
    x = 0.1
    n = 1_000_000
    mean, std = rb.mean_std({"sum": x * n, "sumsq": x * x * n, "n": n})
    assert mean == pytest.approx(x)
    assert std == pytest.approx(0.0, abs=1e-6)


def test_mean_std_without_steps_raises():
    with pytest.raises(ValueError):
        rb.mean_std({"sum": 0.0, "sumsq": 0.0, "n": 0})


def test_save_then_load_gives_same_values(tmp_path):
    total = {"speed": {"sum": 12.5, "sumsq": 40.0, "n": 100}, "turn": {"sum": -1.0, "sumsq": 70.0, "n": 100}}
    baseline = rb.make_baseline(total, seeds=200)
    path = tmp_path / "baseline.json"
    rb.save_baseline(baseline, str(path))
    assert rb.load_baseline(str(path)) == baseline      # 저장한 값을 읽으면 똑같다(부동소수점도 그대로)


def test_load_rejects_other_schema(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"schema": "something-else"}), encoding="utf-8")
    with pytest.raises(ValueError):
        rb.load_baseline(str(path))


@pytest.mark.parametrize("seeds", [0, CAL_SEEDS + 1])
def test_collect_rejects_seeds_outside_calibration_range(seeds):
    # 1001번 이후 시드는 곡선·비교에 쓰므로 기준값에 쓸 수 없다
    with pytest.raises(ValueError):
        rb.collect(seeds)


def test_collect_uses_only_calibration_seeds(monkeypatch):
    # 교란을 만들 때 넘기는 시드가 1~1000 안인지 확인한다
    used = []
    real = rb.make_noise

    def spy(seed_list, steps, profile):
        seed_list = list(seed_list)
        used.extend(seed_list)
        return real(seed_list, steps, profile)

    monkeypatch.setattr(rb, "make_noise", spy)
    rb.collect(seeds=3)
    assert used and min(used) == CAL_SEED0 == 1
    assert max(used) <= CAL_SEEDS


def test_detector_counts_steps_after_warmup_only():
    # 위조 없고 GPS가 끊기지 않으면 센 스텝은 (불린 횟수 − 워밍업)이고, 속도와 선회율의 개수가 같다
    seeds = 4
    n = run_steps("headon")
    noise = make_noise(range(CAL_SEED0, CAL_SEED0 + seeds), n, "random")
    res = run_batch("headon", "none", 0.0, np.arange(seeds), False, noise, avoidance=True, detector="fused")
    expected = n + 1 - BASE["warmup"]     # 탐지기는 시각 0부터 n까지 n+1번 불린다
    assert (res["speed_n"] == expected).all()
    assert (res["turn_n"] == expected).all()
    # 합과 제곱합이 서로 맞는지(제곱합 ≥ 합²/개수, 코시-슈바르츠)
    for k in rb.RESIDUALS:
        assert (res[k + "_sumsq"] >= res[k + "_sum"] ** 2 / res[k + "_n"] - 1e-9).all()


def test_packaged_baseline_file_is_valid():
    # 패키지에 들어 있는 기준값 파일: 형식, 보정 시드 범위, 창 길이, 양수 표준편차
    b = rb.load_baseline()
    assert b["seeds"]["first"] == CAL_SEED0
    assert 1 <= b["seeds"]["count"] <= CAL_SEEDS
    assert b["window_s"] == SpeedResidual(1, DT).window_s
    assert b["scenarios"] == list(rb.CORE)
    for k in rb.RESIDUALS:
        assert b[k]["std"] > 0.0 and b[k]["n"] > 0 and math.isfinite(b[k]["mean"])