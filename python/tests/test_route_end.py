"""실행 길이와 도착 조건: 실제 해역은 시나리오의 평가 길이까지 돌고, 항로 끝에 닿은 실행은 그때 끝난다."""
import numpy as np
import pytest

from spoofguard import simulate
from spoofguard.scenarios import SCENARIOS, scenario_targets
from spoofguard.sim import DT, DURATION, make_noise, run_batch, run_steps

REAL = ("nyc", "sf")


def test_run_length_comes_from_the_scenario():
    assert run_steps("headon") == int(DURATION / DT)
    for scenario in REAL:
        assert run_steps(scenario) == int(SCENARIOS[scenario]["duration"] / DT)


@pytest.mark.parametrize("scenario", REAL)
def test_real_samples_last_the_whole_evaluation(scenario):
    trk = scenario_targets(scenario, DT, SCENARIOS[scenario]["duration"])
    assert trk["valid"][:, -1].any(), "샘플은 평가 길이 끝까지 있어야 한다(해도 밖으로 나간 배는 일찍 끝난다)"


def test_random_disturbances_follow_the_run_length():
    short = make_noise(range(1, 201), 540, "random")["natural"]
    long = make_noise(range(1, 201), 1080, "random")["natural"]
    assert 1.7 < sum(map(len, long)) / sum(map(len, short)) < 2.3


def test_fixed_noise_keeps_its_first_540_s_on_a_longer_run():
    short, long = make_noise([3], 540, "fixed"), make_noise([3], 1100, "fixed")
    for key in ("current", "gps"):
        assert (long[key][:, :541] == short[key]).all()


@pytest.mark.parametrize("detector", [False, True])
def test_nothing_counts_after_arrival(detector):
    seeds = 30
    noise = make_noise(range(1, seeds + 1), run_steps("nyc"), "random")
    res = run_batch("nyc", "none", 0.0, np.arange(seeds), detector, noise, avoidance=True, detector="fused")
    done = np.isfinite(res["arrive_t"])
    assert done.sum() >= 25
    assert np.isnan(res["collision_t"][done]).all() and np.isnan(res["ground_t"][done]).all()
    assert (res["min_range_t"][done] <= res["arrive_t"][done]).all()
    assert (res["min_hazard_t"][done] <= res["arrive_t"][done]).all()
    alarmed = done & np.isfinite(res["alarm_t"])
    assert (res["alarm_t"][alarmed] <= res["arrive_t"][alarmed]).all()


def test_log_ends_when_both_runs_have_arrived():
    log = simulate("nyc", "accel", 1.5, 3, avoidance=True)
    off, on = log["runs"]["off"], log["runs"]["on"]
    (t_first, first), (t_last, _) = sorted([(off["events"]["arrivalT"], "off"), (on["events"]["arrivalT"], "on")])
    assert t_first < t_last == log["meta"]["duration"] == on["frames"][-1]["t"] == off["frames"][-1]["t"]
    tail = [f for f in log["runs"][first]["frames"] if f["t"] >= t_first]
    assert np.hypot(tail[-1]["own"]["x"] - tail[0]["own"]["x"], tail[-1]["own"]["y"] - tail[0]["own"]["y"]) < 24.0, "4 s에 멈춘다"
    assert not any(f["after"] for f in tail), "도착은 사고 뒤 구간이 아니다"
    (ax, ay), (bx, by) = SCENARIOS["nyc"]["route"]
    length = np.hypot(bx - ax, by - ay)
    along = ((tail[0]["own"]["x"] - ax) * (bx - ax) + (tail[0]["own"]["y"] - ay) * (by - ay)) / length
    assert length <= along < length + 2 * 7.0
