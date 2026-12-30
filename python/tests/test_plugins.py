import json
import os

import numpy as np
import pytest

from spoofguard import compare, detectors, experiments, plugins, sim

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "plugins", "velocity_consistency.py")


class Quiet(plugins.DetectorPlugin):
    """점수를 내지 않는 플러그인."""
    name = "t_quiet"
    label = "조용함"

    def step(self, obs):
        return np.full(obs.gps.shape[0], -np.inf)


class Clock(plugins.DetectorPlugin):
    """점수 = 시각. 임계값을 넘은 지 hold_steps째 스텝에 경보해야 한다."""
    name = "t_clock"
    label = "시계"
    hold_steps = 3
    threshold = 100.0

    def step(self, obs):
        return np.full(obs.gps.shape[0], obs.t)


class Spy(plugins.DetectorPlugin):
    """받은 관측을 모아 둔다."""
    name = "t_spy"
    seen = []

    def reset(self, n_runs, dt, scenario):
        Spy.seen = [("reset", n_runs, dt, scenario)]

    def step(self, obs):
        Spy.seen.append(obs)
        return np.zeros(obs.gps.shape[0])


@pytest.fixture(autouse=True)
def _registered():
    for cls in (Quiet, Clock, Spy):
        plugins.register(cls)
    yield
    for cls in (Quiet, Clock, Spy):
        plugins.unregister(cls.name)


def _noise(scenario="headon", seeds=4):
    return sim.make_noise(range(1001, 1001 + seeds), sim.run_steps(scenario), "random")


def test_register_rejects_bad_plugins():
    class Builtin(plugins.DetectorPlugin):
        name = "fused"

        def step(self, obs):
            return np.zeros(len(obs.gps))

    class NoHold(plugins.DetectorPlugin):
        name = "t_nohold"
        hold_steps = 0

    with pytest.raises(ValueError):
        plugins.register(Builtin)
    with pytest.raises(ValueError):
        plugins.register(NoHold)
    with pytest.raises(TypeError):
        plugins.register(object)
    with pytest.raises(ValueError):
        detectors.Detector(2, "t_unknown")


@pytest.mark.parametrize("kind", ["position_cusum", "position_turn_cusum", "multi_cusum"])
def test_plugin_cannot_replace_residual_cusum(kind):
    class Duplicate(Quiet):
        name = kind

    with pytest.raises(ValueError, match="내장"):
        plugins.register(Duplicate)


def test_plugin_rows_do_not_change_builtin_rows():
    noise = _noise()
    only = sim.run_batch("headon", "drift", 0.5, np.arange(4), True, noise, avoidance=True, detector="fused")
    mixed = sim.run_batch("headon", "drift", 0.5, np.tile(np.arange(4), 2), True, noise, avoidance=True,
                          detector=np.repeat(["fused", "t_quiet"], 4))
    for key in ("alarm_t", "collision_t", "min_range", "max_xte", "rule_stat_max", "cusum_stat_max"):
        np.testing.assert_array_equal(np.asarray(mixed[key])[:4], np.asarray(only[key]))
    assert np.isnan(mixed["alarm_t"][4:]).all()   # 점수를 내지 않는 플러그인은 경보하지 않는다


def test_alarm_after_hold_steps_and_navigation_switches():
    noise = _noise(seeds=2)
    res = sim.run_batch("headon", "none", 0.0, np.arange(2), [False, True], noise, detector="t_clock")
    # 점수 t가 100을 넘은 첫 스텝(t=101)부터 3스텝째(t=103)에 경보. 탐지기 OFF 실행은 경보를 기록하지 않는다
    assert np.isnan(res["alarm_t"][0])
    assert res["alarm_t"][1] == pytest.approx(103.0)
    assert res["exceed_t"][0] == pytest.approx(103.0)
    assert res["plugin_threshold"][1] == 100.0
    # 직접 준 임계값이 클래스 기본값보다 앞선다
    res2 = sim.run_batch("headon", "none", 0.0, [0], True, noise, detector="t_clock", threshold=200.0)
    assert res2["alarm_t"][0] == pytest.approx(203.0)


def test_observation_fields():
    noise = _noise(seeds=2)
    sim.run_batch("headon", "jam", 0.0, np.arange(2), False, noise, detector="t_spy")
    assert Spy.seen[0] == ("reset", 2, sim.DT, "headon")
    obs = Spy.seen[1:]
    assert obs[0].step_index == 0 and obs[1].step_index == 1
    o = obs[100]
    assert o.gps.shape == (2, 2) and o.vel_meas.shape == (2, 2) and o.gps_ok.shape == (2,)
    np.testing.assert_allclose(o.current_share, o.current * o.dt / detectors.BASE["gain"])
    ok = o.gps_ok
    np.testing.assert_allclose(o.innovation[ok], (o.gps - o.pred)[ok])
    lost = [x for x in obs if not x.gps_ok.all()]
    assert lost, "재밍 실행에는 GPS가 끊긴 스텝이 있어야 한다"
    assert np.isnan(lost[0].gps[~lost[0].gps_ok]).all()
    assert (lost[0].innovation[~lost[0].gps_ok] == 0).all()
    back = [x for x in obs if x.gps_ok.all() and (x.gap_steps > 0).any()]
    assert back and back[0].gap_steps.max() >= detectors.BASE["reacq_gap"]


def test_bad_score_shape_is_an_error():
    class Bad(plugins.DetectorPlugin):
        name = "t_bad"

        def step(self, obs):
            return np.zeros(3)

    plugins.register(Bad)
    try:
        with pytest.raises(ValueError):
            sim.run_batch("headon", "none", 0.0, np.arange(2), True, _noise(seeds=2), detector="t_bad")
    finally:
        plugins.unregister("t_bad")


def test_report_writes_plugin_thresholds_without_a_distance_unit():
    # 플러그인 점수는 거리가 아니다. 표와 시나리오별 줄이 같은 꼴(유효숫자 넷)로 쓴다
    assert compare._cfg("t_clock", {"threshold": 1044.2133464286526}) == "임계값 1044"
    assert compare._cfg("t_clock", {"threshold": 204.10070191284026}) == "임계값 204.1"
    assert compare._cfg("rule", {"threshold": 34.91}) == "34.91 m"
    assert compare._cfg("fused", {"threshold": 36.54, "h": 27.19}) == "36.54 m · h 27.19"


def test_calibrate_picks_quantile_and_regions():
    out = plugins.calibrate("t_clock", budget=0.1, seeds=4, regions=("sf",), region_seeds=4, validation_seeds=0)
    # 점수 = 시각이므로 실행마다 통계 최댓값은 (평가 길이 − 1) − (hold − 1) 근처. 분위수 바로 위 값을 고른다
    assert out["threshold"] > 0 and out["regions"]["sf"]["threshold"] > out["threshold"]
    assert plugins.threshold_for("t_clock") == out["threshold"]
    assert plugins.threshold_for("t_clock", "sf") == out["regions"]["sf"]["threshold"]
    assert detectors.thresholds_for("t_clock", params=detectors.params_for("sf"))[0] == out["regions"]["sf"]["threshold"]
    plugins.set_params("t_clock", None)
    assert plugins.threshold_for("t_clock") == 100.0


def test_experiment_config_accepts_registered_plugin():
    cfg = experiments.validate_config({"name": "p", "scenarios": ["headon"], "spoof_types": ["none"],
                                       "seeds": {"start": 1, "count": 2}, "detector_type": "t_clock"})
    assert cfg["detector_type"] == "t_clock"


def test_example_plugin_runs_and_bench_writes_reports(tmp_path):
    cls = plugins.load(f"{EXAMPLE}:VelocityConsistency")
    try:
        assert cls.name == "velcons" and plugins.is_plugin("velcons")
        noise = _noise(seeds=3)
        res = sim.run_batch("headon", "drift", 1.5, np.arange(3), False, noise, detector="velcons")
        assert np.isfinite(res["plugin_stat_max"]).all()
        params_path = tmp_path / "p.json"
        params_path.write_text(json.dumps({"velcons": {"threshold": 0.4}}), encoding="utf-8")
        out = plugins.bench([f"{EXAMPLE}:VelocityConsistency"], seeds=2, outdir=str(tmp_path / "bench"),
                            scenarios=["headon"], params_path=str(params_path), quiet=True)
        files = set(os.listdir(tmp_path / "bench"))
        assert {"report.md", "summary.csv", "mcnemar.csv", "compare.json", "plugin_params.json"} <= files
        ids = [v["id"] for v in out["compare"]["variants"]]
        assert "velcons" in ids and "fused" in ids
    finally:
        plugins.unregister("velcons")


def test_lag_compensation_removes_49c_at_gap_start():
    """조류 0.5 m/s 아래에서 GPS가 끊기는 순간 항법 위치가 참 위치에서 49c(약 25 m) 튀지 않는다."""
    c = np.array([0.5, 0.0])
    vel = np.array([[0.0, 6.0]])
    out = {}
    for flag in (False, True):
        detectors.NAV["lag_comp"] = flag
        try:
            det = detectors.Detector(1, "fused", True)
            truth = np.zeros(2)
            for i in range(400):
                truth = truth + (vel[0] + c)
                gps = truth[None, :] if i < 300 else np.full((1, 2), np.nan)
                pos = det.update(float(i), gps, vel)
                if i == 300:
                    out[flag] = float(np.hypot(*(pos[0] - truth)))
        finally:
            detectors.NAV["lag_comp"] = True
    assert out[False] > 20.0          # 예전: 정상 상태 지연 (1 − 0.02) / 0.02 × 0.5 ≈ 24.5 m
    assert out[True] < 2.0
