import csv
import json
import math
import os

import pytest

from spoofguard import experiments as ex

HERE = os.path.dirname(os.path.abspath(__file__))
QUICK = os.path.join(HERE, "..", "experiments", "quick.json")
FULL = os.path.join(HERE, "..", "experiments", "full.json")

# 위조 속도(rates)를 쓰는 방식. sim.RATE_SPOOFS와 따로 적어 두어 실험 격자가 그 목록을 따르는지 확인한다.
RATE_SPOOFS = ("drift", "accel", "sine", "stealth", "jam_spoof")

SMALL = {
    "name": "small",
    "scenarios": ["headon"],
    "spoof_types": ["drift", "none"],
    "rates": [1.5],
    "seeds": {"start": 1, "count": 4},
    "thresholds": [35],
    "avoidance": [False],
    "detector": [False, True],
}


def _read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


def _expected_conditions(cfg):
    """격자 크기를 독립적으로 계산: 속도를 쓰는 방식만 속도 수만큼, 탐지기 ON만 임계값 수만큼."""
    per_spoof = sum(len(cfg["rates"]) if sp in RATE_SPOOFS else 1 for sp in cfg["spoof_types"])
    per_det = sum(len(cfg.get("thresholds", [None])) if d else 1 for d in cfg["detector"])
    return len(cfg["scenarios"]) * per_spoof * len(cfg["avoidance"]) * per_det


def test_quick_config_end_to_end(tmp_path):
    cfg = ex.load_config(QUICK)
    out = tmp_path / "quick"
    summary = ex.run_experiment(cfg, str(out), quiet=True)
    for fn in ("runs.csv", "summary.csv", "summary.json", "meta.json", "report.md"):
        assert (out / fn).is_file(), fn

    n_cond = _expected_conditions(cfg)
    n_seed = cfg["seeds"]["count"]
    head, rows = _read_csv(out / "runs.csv")
    assert tuple(head) == ex.RUN_COLUMNS
    for col in ("scenario", "spoof_type", "rate", "avoidance", "detector", "threshold", "seed", "collided",
                "collision_t", "min_range", "min_range_t", "alarm_t", "detected", "false_alarm", "detect_delay",
                "max_xte", "colreg_violations", "avoid_active_s"):
        assert col in head
    assert len(rows) == n_cond * n_seed == summary["runs"]

    shead, srows = _read_csv(out / "summary.csv")
    assert tuple(shead) == ex.SUMMARY_COLUMNS
    assert len(srows) == n_cond == len(summary["conditions"])

    # 요약의 충돌 수 = 실행별 충돌의 합
    col = {c: i for i, c in enumerate(head)}
    assert sum(r["collisions"] for r in summary["conditions"]) == sum(int(r[col["collided"]]) for r in rows)

    # 탐지기 OFF 실행은 threshold·detected·false_alarm이 빈칸, 위조 없음은 detected가 빈칸
    for r in rows:
        if r[col["detector"]] == "0":
            assert r[col["threshold"]] == r[col["detected"]] == r[col["false_alarm"]] == r[col["alarm_t"]] == ""
        elif r[col["spoof_type"]] == "none":
            assert r[col["detected"]] == "" and r[col["false_alarm"]] in ("0", "1")

    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["total_runs"] == len(rows)
    assert meta["config_sha256"] == ex.config_sha256(cfg)
    assert meta["versions"]["numpy"] and meta["versions"]["python"]
    assert json.loads((out / "summary.json").read_text(encoding="utf-8"))["runs"] == len(rows)
    report = (out / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# 실험 보고서: quick")
    assert "탐지기 OFF vs ON" in report and "회피 끔 vs 켬" in report


def test_detection_and_false_alarm_follow_spoof_start(tmp_path):
    ex.run_experiment(SMALL, str(tmp_path), quiet=True)
    head, rows = _read_csv(tmp_path / "runs.csv")
    col = {c: i for i, c in enumerate(head)}
    start = ex.available_scenarios()["headon"]["spoof_start"]
    for r in rows:
        if r[col["detector"]] != "1":
            continue
        alarm = r[col["alarm_t"]]
        if r[col["spoof_type"]] == "none":
            assert r[col["false_alarm"]] == ("1" if alarm else "0")
        else:
            hit = bool(alarm) and float(alarm) >= start
            assert r[col["detected"]] == ("1" if hit else "0")
            assert r[col["false_alarm"]] == ("1" if alarm and not hit else "0")
            if hit:
                assert float(r[col["detect_delay"]]) == pytest.approx(float(alarm) - start)


@pytest.mark.parametrize("k,n,lo,hi", [
    # Newcombe (1998) Table I, Wilson 점수 구간
    (81, 263, 0.2553, 0.3662),
    (15, 148, 0.0624, 0.1605),
    (0, 20, 0.0, 0.1611),
    (1, 29, 0.0061, 0.1718),
    (5, 10, 0.2366, 0.7634),
    (10, 10, 0.7225, 1.0),
])
def test_wilson_ci_known_values(k, n, lo, hi):
    a, b = ex.wilson_ci(k, n)
    assert a == pytest.approx(lo, abs=5e-5)
    assert b == pytest.approx(hi, abs=5e-5)


def test_wilson_ci_edges():
    assert ex.wilson_ci(0, 0) == (None, None)
    assert ex.wilson_ci(0, 7)[0] == 0.0
    assert ex.wilson_ci(7, 7)[1] == 1.0
    lo, hi = ex.wilson_ci(3, 9)
    assert lo < 3 / 9 < hi


def test_runs_are_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    sa = ex.run_experiment(SMALL, str(a), quiet=True)
    sb = ex.run_experiment(SMALL, str(b), quiet=True)
    assert (a / "runs.csv").read_bytes() == (b / "runs.csv").read_bytes()
    assert (a / "summary.csv").read_bytes() == (b / "summary.csv").read_bytes()
    assert sa == sb


def test_jump_and_none_are_not_multiplied_by_rates(tmp_path):
    cfg = {**SMALL, "spoof_types": ["jump", "none"], "rates": [0.5, 1.0, 2.0], "seeds": [3, 7]}
    conds = ex.expand_conditions(ex.validate_config(cfg))
    # 시나리오 1 × 위조 2 × 회피 1 × (OFF 1 + ON 임계값 1)
    assert len(conds) == 4
    assert all(c["rate"] is None for c in conds)
    summary = ex.run_experiment(cfg, str(tmp_path), quiet=True)
    _, rows = _read_csv(tmp_path / "runs.csv")
    assert len(rows) == summary["runs"] == 4 * 2

    with_drift = ex.expand_conditions(ex.validate_config({**cfg, "spoof_types": ["drift", "jump", "none"]}))
    assert len(with_drift) == (3 + 1 + 1) * 2


def test_every_rate_spoof_expands_rates():
    """drift만이 아니라 속도를 쓰는 모든 방식이 rates만큼 펼쳐진다(2026-11-18 전에는 속도 0으로 돌았다)."""
    from spoofguard import sim

    assert set(sim.RATE_SPOOFS) == set(RATE_SPOOFS)
    cfg = ex.validate_config({**SMALL, "spoof_types": ["accel", "sine", "stealth", "jam_spoof", "jam", "jump", "none"],
                              "rates": [0.5, 2.0], "detector": [False]})
    conds = ex.expand_conditions(cfg)
    rates = {}
    for c in conds:
        rates.setdefault(c["spoof_type"], []).append(c["rate"])
    for sp in ("accel", "sine", "stealth", "jam_spoof"):
        assert rates[sp] == [0.5, 2.0], sp
    for sp in ("jam", "jump", "none"):
        assert rates[sp] == [None], sp
    assert len(conds) == _expected_conditions(cfg)
    # 속도를 쓰는 방식이 있는데 rates가 없으면 거절, 그런 방식이 없으면 rates는 경고 후 무시
    with pytest.raises(ex.ConfigError, match="accel"):
        ex.validate_config({**SMALL, "spoof_types": ["accel", "none"], "rates": []})


def test_rate_spoofs_actually_move_the_ship(tmp_path):
    """가속 틀기·흔들기·재밍 후 위조도 속도대로 위치를 옮겨, 위조 없음보다 항로 이탈이 커진다."""
    cfg = {**SMALL, "spoof_types": ["accel", "sine", "jam_spoof", "none"], "rates": [2.0], "detector": [False],
           "seeds": {"start": 1, "count": 3}}
    ex.run_experiment(cfg, str(tmp_path), quiet=True)
    header, rows = _read_csv(tmp_path / "runs.csv")
    col = {k: i for i, k in enumerate(header)}
    xte = {}
    for r in rows:
        xte.setdefault(r[col["spoof_type"]], []).append(float(r[col["max_xte"]]))
    base = max(xte["none"])
    for sp in ("accel", "sine", "jam_spoof"):
        assert min(xte[sp]) > base + 20, (sp, xte[sp], base)
    assert all(float(r[col["rate"]]) == 2.0 for r in rows if r[col["spoof_type"]] != "none")


def test_detector_off_is_not_multiplied_by_thresholds():
    cfg = ex.validate_config({**SMALL, "thresholds": [15, 35, 50], "avoidance": [False, True]})
    conds = ex.expand_conditions(cfg)
    off = [c for c in conds if not c["detector"]]
    on = [c for c in conds if c["detector"]]
    assert len(off) == 2 * 2 and all(c["threshold"] is None for c in off)   # 위조 2 × 회피 2
    assert len(on) == 2 * 2 * 3
    assert len(conds) == _expected_conditions(cfg)


def test_calibrated_thresholds_follow_each_region():
    """thresholds를 주지 않으면 실제 해역은 해역별로 보정한 임계값을 쓰고, 주면 모든 시나리오가 그 값을 쓴다."""
    from spoofguard.detectors import params_for, thresholds_for
    base = {k: v for k, v in SMALL.items() if k != "thresholds"}
    cfg = ex.validate_config({**base, "scenarios": ["headon", "nyc", "sf"]})
    assert cfg["calibrated"]
    on = {c["scenario"]: c for c in ex.expand_conditions(cfg) if c["detector"]}
    for scn in ("headon", "nyc", "sf"):
        assert on[scn]["threshold"] == round(float(thresholds_for("fused", params=params_for(scn))[0]), 2)
        assert on[scn]["nominal_threshold"] == cfg["thresholds"][0]
    assert on["nyc"]["threshold"] != on["headon"]["threshold"]      # 해역을 따로 보정했다
    fixed = ex.validate_config({**SMALL, "scenarios": ["headon", "nyc"]})
    assert not fixed["calibrated"]
    assert {c["threshold"] for c in ex.expand_conditions(fixed) if c["detector"]} == {35}


def test_calibrated_region_run_records_region_threshold(tmp_path):
    """실제 해역 실행은 해역 임계값으로 돌고 runs.csv와 오경보 집계에도 그 값이 남는다."""
    base = {k: v for k, v in SMALL.items() if k != "thresholds"}
    out = tmp_path / "region"
    summary = ex.run_experiment({**base, "scenarios": ["headon", "nyc"], "seeds": {"start": 1, "count": 2}},
                                str(out), quiet=True)
    head, rows = _read_csv(out / "runs.csv")
    col = {k: i for i, k in enumerate(head)}
    thr = {r[col["scenario"]]: float(r[col["threshold"]]) for r in rows if r[col["threshold"]] != ""}
    assert thr["nyc"] == ex._base_threshold("fused", "nyc") != thr["headon"]
    fa = {d["scenario"]: d for d in summary["findings"]["false_alarm"]}
    assert fa["nyc"]["threshold"] == thr["nyc"] and fa["nyc"]["n"] == 2
    assert fa["headon"]["threshold"] == thr["headon"] and fa["headon"]["n"] == 2
    assert "보정값" in (out / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("patch,needle", [
    ({"scenarios": ["nowhere"]}, "scenarios"),
    ({"scenarios": []}, "scenarios"),
    ({"spoof_types": ["drift", "drift"]}, "두 번"),
    ({"spoof_types": ["laser"]}, "spoof_types"),
    ({"rates": []}, "rates"),
    ({"rates": [0.5, -1]}, "0보다"),
    ({"rates": ["fast"]}, "숫자"),
    ({"seeds": {"start": 1, "count": 0}}, "seeds.count"),
    ({"seeds": {"start": -1, "count": 5}}, "seeds.start"),
    ({"seeds": {"count": 5, "stop": 9}}, "seeds"),
    ({"seeds": []}, "seeds"),
    ({"seeds": [1, 1]}, "두 번"),
    ({"seeds": "many"}, "seeds"),
    ({"thresholds": [0]}, "thresholds"),
    ({"avoidance": ["yes"]}, "avoidance"),
    ({"detector": []}, "detector"),
    ({"duration": 600}, "알 수 없는 설정 키"),
    ({"name": ""}, "name"),
])
def test_config_validation_errors(patch, needle):
    with pytest.raises(ex.ConfigError) as e:
        ex.validate_config({**SMALL, **patch})
    assert needle in str(e.value)


def test_config_requires_core_keys_and_object():
    with pytest.raises(ex.ConfigError, match="필수"):
        ex.validate_config({"name": "x", "scenarios": ["headon"]})
    with pytest.raises(ex.ConfigError, match="객체"):
        ex.validate_config([1, 2])
    # '_'로 시작하는 키는 주석으로 허용, "all"은 전부(표본이 저장소에 없는 로컬 시나리오는 빼고)
    cfg = ex.validate_config({**SMALL, "_note": "주석", "scenarios": "all", "spoof_types": "all"})
    assert cfg["scenarios"] == [k for k, sc in ex.available_scenarios().items() if not sc.get("local")]
    assert "oresund" not in cfg["scenarios"]
    assert ex.validate_config({**SMALL, "scenarios": ["oresund"]})["scenarios"] == ["oresund"]
    assert cfg["spoof_types"] == list(ex.available_spoof_types())


def test_load_config_errors(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"scenarios": [', encoding="utf-8")
    with pytest.raises(ex.ConfigError, match="JSON"):
        ex.load_config(str(bad))
    with pytest.raises(ex.ConfigError, match="찾을 수 없"):
        ex.load_config(str(tmp_path / "missing.json"))
    good = tmp_path / "mine.json"
    good.write_text(json.dumps({k: v for k, v in SMALL.items() if k != "name"}), encoding="utf-8")
    assert ex.load_config(str(good))["name"] == "mine"


def test_example_configs_are_valid():
    ex.load_config(QUICK)
    full = ex.validate_config(ex.load_config(FULL))
    assert full["detector_type"] == "fused" and full["profile"] == "random"
    assert len(full["thresholds"]) == 1          # 보정된 임계값 하나
    assert full["seeds"] == list(range(1, 101))
    assert set(full["avoidance"]) == {False, True} and set(full["detector"]) == {False, True}


def test_cli_seed_override_and_errors(tmp_path, capsys):
    out = tmp_path / "cli"
    assert ex.main([QUICK, "-o", str(out), "--seeds", "3", "--quiet"]) == 0
    assert capsys.readouterr().err == ""
    cfg = ex.load_config(QUICK)
    _, rows = _read_csv(out / "runs.csv")
    assert len(rows) == _expected_conditions(cfg) * 3
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["config"]["seeds"] == {"start": 1, "count": 3}

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**SMALL, "scenarios": ["nowhere"]}), encoding="utf-8")
    assert ex.main([str(bad), "-o", str(tmp_path / "x"), "--quiet"]) == 2
    assert "설정 오류" in capsys.readouterr().err


def test_summary_rates_match_ci():
    summary = ex.run_experiment(SMALL, None, quiet=True)
    for row in summary["conditions"]:
        lo, hi = ex.wilson_ci(row["collisions"], row["n"])
        assert row["collision_ci_low"] == pytest.approx(lo, abs=1e-4)
        assert row["collision_ci_high"] == pytest.approx(hi, abs=1e-4)
        if not row["detector"]:
            assert row["detection_rate"] is None and row["false_alarm_rate"] is None
        if row["spoof_type"] == "none":
            assert row["detection_rate"] is None
        assert not (isinstance(row["min_range_mean"], float) and math.isnan(row["min_range_mean"]))


def test_works_with_old_run_batch(tmp_path, monkeypatch):
    """통합 전 sim.run_batch(avoidance 인자 없음, 새 결과 키 없음)에서도 돌아간다."""
    real = ex.sim.run_batch

    def old_run_batch(scenario, spoof_type, rates, seed_idx, detector_on, noise, threshold=None, record=False):
        res = real(scenario, spoof_type, rates, seed_idx, detector_on, noise, threshold=threshold)
        return {k: res[k] for k in ("alarm_t", "exceed_t", "collision_t", "min_range", "min_range_t", "max_xte")}

    monkeypatch.setattr(ex.sim, "run_batch", old_run_batch)
    summary = ex.run_experiment({**SMALL, "avoidance": [False, True]}, str(tmp_path), quiet=True)
    assert any("avoidance" in w for w in summary["warnings"])
    meta = json.loads((tmp_path / "meta.json").read_text(encoding="utf-8"))
    assert meta["run_batch"]["accepted_kwargs"] == ["threshold"]
    assert "colreg_violations" in meta["run_batch"]["missing_result_keys"]
    head, rows = _read_csv(tmp_path / "runs.csv")
    col = {c: i for i, c in enumerate(head)}
    assert all(r[col["colreg_violations"]] == "" and r[col["avoid_active_s"]] == "" for r in rows)
    assert all(row["colreg_violations_mean"] is None for row in summary["conditions"])


def test_failing_scenario_is_reported_before_the_grid_runs(tmp_path, monkeypatch, capsys):
    real = ex.sim.run_batch
    calls = []

    def flaky(scenario, spoof_type, rates, seed_idx, *a, **kw):
        calls.append(len(seed_idx))
        if spoof_type == "none":
            raise ImportError("ais 모듈 없음")
        return real(scenario, spoof_type, rates, seed_idx, *a, **kw)

    monkeypatch.setattr(ex.sim, "run_batch", flaky)
    with pytest.raises(ex.ExperimentError, match="'none'"):
        ex.run_experiment(SMALL, str(tmp_path / "x"), quiet=True)
    assert all(n == 1 for n in calls)          # 본 격자는 시작하지 않았다
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps(SMALL), encoding="utf-8")
    assert ex.main([str(cfg), "-o", str(tmp_path / "y"), "--quiet"]) == 1
    assert "실행 오류" in capsys.readouterr().err
