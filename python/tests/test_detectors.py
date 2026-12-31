import numpy as np
import pytest

from spoofguard import detectors, simulate
from spoofguard.calibrate import calibrate, wilson
from spoofguard.sim import RANDOM_PROFILE, make_noise


def _feed(det, offsets, speed=6.0):
    """정북으로 6 m/s 가는 배의 GPS에 offsets(스텝별, 실행별 m, 동쪽)를 더해 넣는다."""
    vel = np.tile([0.0, speed], (det.on.size, 1))
    for i, off in enumerate(offsets):
        gps = np.stack([np.asarray(off, dtype=float), np.full(det.on.size, speed * i)], axis=1)
        det.update(float(i), gps, vel)
    return det


def test_rule_needs_hold_steps_above_threshold():
    # 워밍업(60 s) 뒤에 튀게 한다. 워밍업 중에는 기준 조류가 빨리 따라와 큰 튐이 규칙 잔차에 남는다
    det = detectors.Detector(2, "rule", True, rule_threshold=20.0)
    offs = [[0.0, 0.0]] * 70 + [[100.0, 100.0]] * 3 + [[0.0, 0.0]] * 5   # 3스텝 튐: 경보 안 남
    _feed(det, offs)
    assert np.isnan(det.alarm_t).all()
    assert det.rule_stat_max.max() < 20.0
    det = _feed(detectors.Detector(1, "rule", True, rule_threshold=20.0), [[0.0]] * 70 + [[100.0]] * 8)
    assert det.alarm_t[0] == 74.0                                          # 70~74스텝, 5번째에 경보


def test_cusum_catches_slow_drift_that_the_rule_misses():
    drift = [[0.4 * max(0, i - 80)] for i in range(400)]                   # 80 s부터 0.4 m/s
    rule = _feed(detectors.Detector(1, "rule", True, rule_threshold=40.0), drift)
    cus = _feed(detectors.Detector(1, "cusum", True, cusum_h=15.0), drift)
    assert np.isnan(rule.alarm_t[0])
    assert 80 < cus.alarm_t[0] < 400


def test_fused_alarms_when_either_part_does():
    drift = [[0.4 * max(0, i - 80)] for i in range(400)]
    fused = _feed(detectors.Detector(1, "fused", True, rule_threshold=40.0, cusum_h=15.0), drift)
    cus = _feed(detectors.Detector(1, "cusum", True, cusum_h=15.0), drift)
    assert fused.alarm_t[0] == cus.alarm_t[0]
    jump = [[0.0]] * 100 + [[200.0]] * 20
    fused = _feed(detectors.Detector(1, "fused", True, rule_threshold=40.0, cusum_h=1e9), jump)
    assert fused.alarm_t[0] == 104.0


def test_detector_off_records_would_be_alarm_only():
    det = _feed(detectors.Detector(1, "rule", False, rule_threshold=20.0), [[0.0]] * 10 + [[100.0]] * 8)
    assert np.isnan(det.alarm_t[0]) and det.exceed_t[0] == 14.0
    assert not det.alarmed[0]


def test_random_profile_varies_disturbance_and_spoof():
    noise = make_noise(range(1, 21), 540, "random")
    lo, hi = RANDOM_PROFILE["spoof_t0"]
    assert ((noise["spoof_t0"] >= lo) & (noise["spoof_t0"] <= hi)).all()
    assert len({round(float(v), 3) for v in noise["spoof_ang"]}) == 20
    labels = {m["label"] for marks in noise["natural"] for m in marks}
    assert {"조류 변화", "GPS 튐"} <= labels
    again = make_noise(range(1, 21), 540, "random")
    assert np.array_equal(noise["gps"], again["gps"])


def test_simulate_records_detector_scores():
    log = simulate("headon", "drift", 1.5, 3, detector="cusum", profile="random")
    assert log["meta"]["detector"]["type"] == "cusum" and log["meta"]["profile"] == "random"
    det = log["runs"]["on"]["frames"][300]["det"]
    assert set(det["parts"]) == {"rule", "cusum"} and det["score"] == det["parts"]["cusum"]
    with pytest.raises(ValueError):
        simulate("headon", detector="svm")


def test_calibration_meets_budget_and_orders_thresholds():
    loose = calibrate(budget=0.2, seeds=80, validation_seeds=80)
    tight = calibrate(budget=0.05, seeds=80, validation_seeds=80)
    assert tight["rule"]["threshold"] >= loose["rule"]["threshold"]
    assert tight["cusum"]["h"] >= loose["cusum"]["h"]
    for kind in ("rule", "cusum", "fused"):
        assert tight["validation"][kind]["ci95"][0] <= 0.1


def test_wilson_interval():
    lo, hi = wilson(0, 40)
    assert lo == 0.0 and 0.08 < hi < 0.1


def _run_with_current(det, n, cur, spoof=lambda i: 0.0, speed=6.0, seed=0):
    """정북 6 m/s, 동쪽 조류 cur(m/s). 속력계·자이로는 조류를 모른다. 스텝마다 항법 위치의 참 위치 오차(m)를 돌려준다."""
    rng = np.random.default_rng(seed)
    vel = np.tile([0.0, speed], (det.on.size, 1))
    err = []
    for i in range(n):
        true = np.array([cur * i, speed * i])
        gps = true + rng.normal(0.0, 2.0, 2) + np.array([spoof(i), 0.0])
        nav = det.update(float(i), np.tile(gps, (det.on.size, 1)), vel)
        err.append(float(np.hypot(*(nav[0] - true))))
    return np.array(err)


def test_rule_residual_leaves_out_a_steady_current():
    # 조류 1.5 m/s. 추정치가 조류 방향으로 뒤처져 잔차는 c / gain = 75 m 근처에 머문다. 규칙은 기준 조류 몫을 빼고 본다
    det = detectors.Detector(1, "rule", True, rule_threshold=30.0)
    _run_with_current(det, 600, 1.5)
    assert np.isnan(det.alarm_t[0]) and det.rule_stat_max[0] < 15.0


def test_dead_reckoning_through_a_gap_keeps_the_current(monkeypatch):
    # 조류 1.0 m/s에서 GPS가 180 s 끊겼다가 참 위치로 돌아온다. 끊긴 동안 기준 조류를 더해 가므로 재획득 검사를 통과한다.
    # 조류를 더하지 않으면 180 m 벌어져 허용 거리(30 + 0.25 × 180 = 75 m)를 넘는다.
    def run():
        det = detectors.Detector(1, "fused", True, rule_threshold=30.0, cusum_h=20.0)
        rng = np.random.default_rng(1)
        vel = np.array([[0.0, 6.0]])
        for i in range(500):
            true = np.array([1.0 * i, 6.0 * i])
            gps = np.full((1, 2), np.nan) if 200 <= i < 380 else (true + rng.normal(0.0, 2.0, 2))[None]
            det.update(float(i), gps, vel)
        return det
    det = run()
    assert np.isnan(det.alarm_t[0]) and det.reacq_jump[0] < 30.0
    monkeypatch.setitem(detectors.NAV, "current", False)
    plain = run()
    assert plain.reacq_alarm[0] and plain.alarm_t[0] == 380.0


def test_post_alarm_dead_reckoning_keeps_the_current(monkeypatch):
    # 조류 0.5 m/s에서 300 s에 200 m 점프 → 규칙 경보. 경보 뒤 300 s를 추측항법으로 간다.
    jump = lambda i: 200.0 if i >= 300 else 0.0
    det = detectors.Detector(1, "rule", True, rule_threshold=60.0)
    err = _run_with_current(det, 600, 0.5, jump)
    assert det.alarm_t[0] == 304.0
    assert err[-1] < 20.0
    monkeypatch.setitem(detectors.NAV, "current", False)
    plain = _run_with_current(detectors.Detector(1, "rule", True, rule_threshold=60.0), 600, 0.5, jump)
    assert plain[-1] > 150.0            # 조류를 빼면 0.5 m/s × 300 s만큼 벌어진다


def test_post_alarm_position_rolls_back_to_before_the_drift(monkeypatch):
    # 조류 0.3 m/s, 300 s부터 0.8 m/s로 끄는 위조. 경보까지 끌려간 위치를 버리고, 기준점용 누적(δ 0.05)이
    # 마지막으로 0이던 때(위조 전)의 위치와 조류에서 굴린다(docs/detector-design.md §10.1, §11.4).
    drift = lambda i: 0.8 * max(0, i - 300)
    det = detectors.Detector(1, "cusum", True, cusum_h=15.0)
    err = _run_with_current(det, 700, 0.3, drift)
    assert 300 < det.alarm_t[0] < 700
    assert det.anchor_t[0] < 300.0 < det.alarm_t[0]
    assert abs(det.anchor_cur[0, 0] - 0.3) < 0.1
    monkeypatch.setitem(detectors.NAV, "current", False)
    plain = _run_with_current(detectors.Detector(1, "cusum", True, cusum_h=15.0), 700, 0.3, drift)
    assert err[-1] < 30.0 and plain[-1] > 3 * err[-1]


def test_region_params_override_core_only_for_that_scenario():
    saved = {"budget": 0.05, "rule": {"threshold": 50.0}, "cusum": {"h": 70.0}, "fused": {"threshold": 53.0, "h": 77.0},
             "ml": {"z": 1.7}, "regions": {"sf": {"label": "금문교", "rule": {"threshold": 80.0},
                                                    "fused": {"threshold": 84.0, "h": 159.0}, "ml": {"z": 2.3},
                                                    "validation": {}}}}
    p = detectors.merge_params(saved)
    assert p["regions"]["sf"]["rule"]["threshold"] == 80.0
    sf, core = detectors.params_for("sf", p), detectors.params_for("headon", p)
    assert core is p and "region" not in core
    assert sf["region"] == "sf" and sf["rule"]["threshold"] == 80.0 and sf["cusum"]["h"] == 70.0
    assert detectors.thresholds_for("fused", params=sf) == (84.0, 159.0)
    det = detectors.Detector(2, ["rule", "fused"], True, params=sf)
    assert det.rule_threshold.tolist() == [80.0, 84.0] and det.cusum_h.tolist() == [70.0, 159.0]
    from spoofguard.api import compute
    assert compute.merge_params(saved) == p


def test_package_params_have_regions_that_sim_uses():
    from spoofguard import sim
    from spoofguard.calibrate import REGIONS

    assert set(REGIONS) <= set(detectors.PARAMS.get("regions", {}))
    noise = make_noise(range(1, 3), sim.run_steps("sf"), "random")
    res = sim.run_batch("sf", "none", 0.0, np.arange(2), True, noise, detector="fused")
    reg = detectors.PARAMS["regions"]["sf"]["fused"]
    assert res["rule_threshold"][0] == reg["threshold"] and res["cusum_h"][0] == reg["h"]


def test_stats_ignore_runs_that_reached_the_route_end():
    det = detectors.Detector(2, "rule", False, rule_threshold=1e9)
    vel = np.tile([0.0, 6.0], (2, 1))
    for i in range(100):
        det.stopped = np.array([False, i >= 50])
        gps = np.array([[0.0, 6.0 * i], [0.0, 6.0 * i]]) + (np.array([[0.0, 0.0], [300.0, 0.0]]) if i >= 60 else 0.0)
        det.update(float(i), gps, vel)
    assert det.rule_stat_max[1] < 10.0 and det.cusum_stat_max[1] < 10.0
    assert np.isnan(det.exceed_t[1])


def test_region_calibration_raises_thresholds_in_strong_current():
    from spoofguard.calibrate import calibrate_region

    reg = calibrate_region("sf", budget=0.2, seeds=20, validation_seeds=20)
    assert reg["duration"] == 1440.0
    assert reg["rule"]["threshold"] > detectors.PARAMS["rule"]["threshold"]
    assert set(reg["validation"]) >= {"rule", "cusum", "fused"}


def test_region_calibration_seeds_do_not_overlap_other_seed_ranges():
    from spoofguard import calibrate, ml, sweep

    region = range(calibrate.REGION_SEED0, calibrate.REGION_SEED0 + calibrate.REGION_SEEDS)
    for s0 in (calibrate.CAL_SEED0, sweep.CURVE_SEED0, ml.TRAIN_SEED0, calibrate.VAL_SEED0, 200001, 300001):
        assert s0 not in region
    assert region.stop <= 600001  # docs/detector-design.md §9의 오경보 재측정 시드


def test_params_for_profile_overrides_core_and_regions():
    """profiles의 값이 맨 위 값과 해역 값보다 먼저 쓰이고, 없는 프로필은 맨 위 값 그대로다."""
    saved = {"rule": {"threshold": 30.0}, "cusum": {"h": 15.0}, "fused": {"threshold": 33.0, "h": 20.0}, "ml": {"z": 2.0},
             "regions": {"nyc": {"rule": {"threshold": 34.0}, "cusum": {"h": 19.0}}},
             "profiles": {"channel": {"rule": {"threshold": 36.0}, "cusum": {"h": 70.0}, "ml": {"z": 2.8},
                                      "regions": {"nyc": {"cusum": {"h": 100.0}}}}}}
    p = detectors.merge_params(saved)
    assert detectors.params_for(None, p)["cusum"]["h"] == 15.0
    assert detectors.params_for("nyc", p)["cusum"]["h"] == 19.0
    ch = detectors.params_for(None, p, profile="channel")
    assert ch["profile"] == "channel" and ch["cusum"]["h"] == 70.0 and ch["ml"]["z"] == 2.8
    assert ch["fused"]["h"] == 20.0                     # 프로필에 없는 값은 맨 위 값
    chn = detectors.params_for("nyc", p, profile="channel")
    assert chn["cusum"]["h"] == 100.0 and chn["rule"]["threshold"] == 36.0 and chn["region"] == "nyc"
    assert detectors.params_for("sf", p, profile="channel").get("region") is None
    assert detectors.params_for(None, p, profile="other") is p


def test_calibrate_cli_keeps_profiles_apart(tmp_path, monkeypatch):
    """--profile channel은 profiles.channel에만 쓰고, 기본 보정은 따로 둔 프로필 값을 지우지 않는다."""
    from spoofguard import calibrate as cal
    monkeypatch.setattr(cal, "CORE", ("headon",))
    out = tmp_path / "p.json"
    args = ["--seeds", "4", "--regions", "-o", str(out)]
    cal.main(args)
    import json
    first = json.loads(out.read_text(encoding="utf-8"))
    cal.main(args + ["--profile", "channel"])
    both = json.loads(out.read_text(encoding="utf-8"))
    assert both["rule"] == first["rule"] and both["cusum"] == first["cusum"]
    assert both["profiles"]["channel"]["profile"] == "channel"
    assert both["residualCalibration"] == first["residualCalibration"]
    assert both["profiles"]["channel"]["residualCalibration"]["profile"] == "channel"
    channel = detectors.params_for("headon", detectors.load_params(out), profile="channel")
    assert channel["multi_cusum"] == both["profiles"]["channel"]["multi_cusum"]
    cal.main(args)
    again = json.loads(out.read_text(encoding="utf-8"))
    assert again == both
    cal.main(args + ["--regions-only"])
    assert json.loads(out.read_text(encoding="utf-8")) == {**both, "regions": {}}


def test_calibration_label_names_profile_and_region():
    saved = {"profile": "random", "regions": {"nyc": {"cusum": {"h": 19.0}}},
             "profiles": {"channel": {"profile": "channel", "cusum": {"h": 70.0}, "regions": {"nyc": {"cusum": {"h": 100.0}}}}}}
    p = detectors.merge_params(saved)
    assert detectors.calibration_label(None, "random", p) == "core"
    assert detectors.calibration_label("nyc", "fixed", p) == "nyc"
    assert detectors.calibration_label(None, "channel", p) == "channel"
    assert detectors.calibration_label("nyc", "channel", p) == "channel/nyc"


def test_split_statistics_reproduce_alarms_at_any_threshold():
    """탐지기를 끈 실행의 "시작 앞 최댓값 ≤ h < 시작 뒤 최댓값"은 탐지기를 켠 실행의 "첫 경보가 시작 이후"와 같다."""
    from spoofguard import baselines, plugins
    from spoofguard.sim import run_batch, run_steps

    n = 40
    noise = make_noise(range(700001, 700001 + n), run_steps("headon"), "random")
    idx = np.arange(n)
    plugins.register(baselines.KalmanNis)
    try:
        off = run_batch("headon", "drift", 0.5, idx, False, noise, avoidance=True, detector="ml", stat_split=True)
        pre, post = off["stat_pre"], off["stat_post"]
        assert np.array_equal(np.maximum(pre["cusum"], post["cusum"]), off["cusum_stat_max"])
        assert np.array_equal(np.maximum(pre["rule"], post["rule"]), off["rule_stat_max"])
        p = detectors.params_for("headon", profile="random")

        def check(kind, hit, **kw):
            on = run_batch("headon", "drift", 0.5, idx, True, noise, avoidance=True, detector=kind, **kw)
            with np.errstate(invalid="ignore"):
                det = on["alarm_t"] >= on["spoof_start"]
            assert np.array_equal(det, hit), kind
            return int(det.sum())

        seen = []
        for h in (p["cusum"]["h"], 0.6 * p["cusum"]["h"], 2.0 * p["cusum"]["h"]):
            seen.append(check("cusum", (pre["cusum"] <= h) & (post["cusum"] > h), cusum_h=h))
        for thr in (p["rule"]["threshold"], 0.5 * p["rule"]["threshold"]):
            seen.append(check("rule", (pre["rule"] <= thr) & (post["rule"] > thr), threshold=thr))
        thr, h = 0.8 * p["fused"]["threshold"], 0.8 * p["fused"]["h"]
        seen.append(check("fused", (pre["rule"] <= thr) & (pre["cusum"] <= h) & ((post["rule"] > thr) | (post["cusum"] > h)),
                          threshold=thr, cusum_h=h))
        z = p["ml"]["z"]
        seen.append(check("ml", (pre["ml"] <= z) & (post["ml"] > z)))
        kf = run_batch("headon", "drift", 0.5, idx, False, noise, avoidance=True, detector="kfnis", stat_split=True)
        for thr in (400.0, 900.0):
            seen.append(check("kfnis", (kf["stat_pre"]["plugin"] <= thr) & (kf["stat_post"]["plugin"] > thr), threshold=thr))
        assert 0 < min(seen) and max(seen) <= n and len(set(seen)) > 1      # 탐지가 있고, 임계값에 따라 달라진다
    finally:
        plugins.unregister("kfnis")
    clean = run_batch("headon", "none", 0.0, idx, False, noise, avoidance=True, detector="ml", stat_split=True)
    assert (clean["stat_post"]["cusum"] == 0).all() and (clean["stat_pre"]["cusum"] == 0).all()   # 위조 없는 실행은 안 모은다
