import importlib.util
import os

import numpy as np

from spoofguard import baselines, plugins, sim


def _obs(k, gps, ok, vel, dt=1.0):
    n = gps.shape[0]
    z = np.zeros((n, 2))
    return plugins.Observation(t=k * dt, dt=dt, gps=np.where(ok[:, None], gps, np.nan), gps_ok=ok, vel_meas=vel,
                               pred=z, innovation=z, current=z, current_share=z, gap_steps=np.zeros(n, dtype=int),
                               step_index=k, scenario=None)


def _drive(det, steps, drift=0.0, current=(0.3, -0.2), noise=1.0, seed=0, gap=None, outlier=None):
    """배 2척(행 2개): 0번은 위조 없음, 1번은 시각 200 s부터 drift m/s로 동쪽으로 밀린다."""
    rng = np.random.default_rng(seed)
    det.reset(2, 1.0, None)
    vel = np.array([[2.0, 1.0], [2.0, 1.0]])
    pos = np.zeros((2, 2))
    out = []
    for k in range(steps):
        pos = pos + vel + np.asarray(current)
        meas = pos + rng.normal(0.0, noise, (2, 2))
        meas[1, 0] += drift * max(0, k - 200)
        ok = np.ones(2, dtype=bool)
        if gap is not None and gap[0] <= k < gap[1]:
            ok[:] = False
        if outlier is not None and k == outlier:
            meas[0, 0] += 200.0
        out.append(det.step(_obs(k, meas, ok, vel + rng.normal(0.0, 0.05, (2, 2)))))
    return np.array(out)


def test_filter_learns_constant_current_and_drift_raises_score():
    det = baselines.KalmanNis()
    s = _drive(det, 500, drift=0.5)
    clean, spoofed = s[:, 0], s[:, 1]
    np.testing.assert_allclose(det.cur[0], [0.3, -0.2], atol=0.05)
    assert np.all(np.isneginf(s[:60]))                  # 워밍업 동안은 판단하지 않는다
    assert clean[100:].max() < 4.0 * det.window          # 잡음만 있으면 NIS 합은 자유도(2 × 창) 근처다
    assert spoofed[450:].min() > 2.0 * clean[100:].max()


def test_first_fix_only_initialises_the_filter():
    """첫 측정은 위치를 측정값으로, 공분산을 측정 분산으로 둘 뿐 갱신하지 않는다."""
    det = baselines.KalmanNis()
    det.reset(2, 1.0, None)
    vel = np.zeros((2, 2))
    gps = np.array([[10.0, -5.0], [3.0, 4.0]])
    ok = np.array([True, False])
    det.step(_obs(0, gps, ok, vel))
    np.testing.assert_allclose(det.pos[0], gps[0])
    assert det.p00[0] == det.r                     # 갱신했다면 r/2가 된다
    assert det.p01[0] == 0.0 and det.p11[0] == det.cur0 ** 2
    assert not det.init[1]                         # 측정이 없던 실행은 아직 시작하지 않았다
    det.step(_obs(1, gps, np.array([True, True]), vel))
    assert det.p00[1] == det.r                      # 두 번째 스텝에서 처음 측정한 실행도 같다
    assert det.p00[0] < det.r + det.q_pos + 1e-12   # 이미 시작한 실행은 예측 뒤 갱신했다


def test_gate_caps_one_outlier_and_keeps_the_state():
    det = baselines.KalmanNis()
    s = _drive(det, 300, outlier=250)
    ref = baselines.KalmanNis()
    s_ref = _drive(ref, 300)
    jump = s[250, 0] - s[249, 0]
    assert jump <= det.gate + 1e-9
    np.testing.assert_allclose(det.cur[0], ref.cur[0], atol=0.02)
    assert abs(s[299, 0] - s_ref[299, 0]) <= det.gate + 1e-9


def test_gps_gap_gives_no_score_and_filter_recovers():
    det = baselines.KalmanNis()
    s = _drive(det, 400, gap=(150, 180))
    assert np.all(np.isneginf(s[150:180]))
    assert np.all(np.isfinite(s[180:]))
    assert s[300:, 0].max() < 4.0 * det.window


def test_rows_are_independent():
    both = _drive(baselines.KalmanNis(), 300, drift=0.5)
    one = baselines.KalmanNis()
    one.reset(1, 1.0, None)
    rng = np.random.default_rng(0)
    vel = np.array([[2.0, 1.0], [2.0, 1.0]])
    pos = np.zeros((2, 2))
    solo = []
    for k in range(300):
        pos = pos + vel + np.array([0.3, -0.2])
        meas = pos + rng.normal(0.0, 1.0, (2, 2))
        meas[1, 0] += 0.5 * max(0, k - 200)
        v = vel + rng.normal(0.0, 0.05, (2, 2))
        solo.append(one.step(_obs(k, meas[:1], np.ones(1, dtype=bool), v[:1]))[0])
    np.testing.assert_array_equal(np.array(solo), both[:, 0])


def test_baselines_run_in_the_simulator():
    noise = sim.make_noise(range(1001, 1005), sim.run_steps("headon"), "random")
    plugins.set_params("kfnis", {"threshold": 1e9})
    try:
        res = sim.run_batch("headon", "drift", 1.0, np.arange(4), True, noise, detector="kfnis")
    finally:
        plugins.set_params("kfnis", None)
    stat = np.asarray(res["plugin_stat_max"])
    assert stat.shape == (4,) and np.all(np.isfinite(stat))
    assert np.all(np.isnan(res["alarm_t"]))             # 임계값이 아주 크면 경보하지 않는다
    assert baselines.KalmanNisChannel.q_cur > baselines.KalmanNis.q_cur
    assert plugins.is_plugin("kfnis") and plugins.is_plugin("kfnis_ch")


def test_bench_passes_the_profile_to_calibration_and_compare(tmp_path, monkeypatch):
    seen = {}

    def fake_calibrate(name, **kw):
        seen["calibrate"] = kw["profile"]
        plugins.set_params(name, {"threshold": 1e9})
        return {"threshold": 1e9}

    def fake_compare(seeds, scenarios, variants=None, profile="random", quiet=False, keep_runs=False):
        seen["compare"] = profile
        seen["keep"] = keep_runs
        return {"variants": variants}

    monkeypatch.setattr(plugins, "calibrate", fake_calibrate)
    from spoofguard import compare
    monkeypatch.setattr(compare, "run_compare", fake_compare)
    monkeypatch.setattr(compare, "write_outputs", lambda res, outdir: None)
    plugins.main(["--plugin", "spoofguard.baselines:KalmanNis", "--profile", "channel", "--seeds", "1",
                  "-o", str(tmp_path), "--quiet", "--save-runs"])
    assert seen == {"calibrate": "channel", "compare": "channel", "keep": True}
    plugins.set_params("kfnis", None)


def _tune_tool():
    path = os.path.join(os.path.dirname(__file__), "..", "tools", "tune_baseline.py")
    spec = importlib.util.spec_from_file_location("tune_baseline", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tuning_skips_designs_that_lock_up(monkeypatch):
    tb = _tune_tool()

    seen = []

    def fake_evaluate(name, scenarios, noise, n, budget, avoidance=False):
        seen.append(avoidance)
        cls = plugins.get(name)
        cap = cls.window * baselines.GATE_CHI2_2
        if cls.q_cur < 1e-6:          # 조류를 거의 상수로 보는 설계: 탐지율은 높지만 해역에서 잠긴다
            return (cap, [0.0, 0.0, 0.0]) if scenarios != tb.SETS["core"] else (100.0, [0.9, 1.0, 1.0])
        return 100.0, [0.3, 0.8, 1.0]

    monkeypatch.setattr(tb, "evaluate", fake_evaluate)
    monkeypatch.setattr(tb.sim, "make_noise", lambda *a, **k: None)
    rows, best = tb.tune("random", 2, [1e-7, 1e-6], [60], quiet=True)
    assert [r["locked"] for r in rows] == [["nyc", "sf"], []]
    assert best["q_cur"] == 1e-6 and best["window"] == 60
    assert not plugins.is_plugin("tune_1e-07_60")
    assert seen and not any(seen)                       # 기본은 회피를 끄고 고른다(2026-12-13의 표)
    seen.clear()
    tb.tune("random", 2, [1e-6], [60], quiet=True, avoidance=True)
    assert seen and all(seen)                           # --avoidance는 묶음 셋 모두에 회피를 켠다
