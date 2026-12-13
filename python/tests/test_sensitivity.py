import importlib.util
import json
import os

import numpy as np
import pytest

from spoofguard import detectors, sim


def _tool():
    path = os.path.join(os.path.dirname(__file__), "..", "tools", "sensitivity.py")
    spec = importlib.util.spec_from_file_location("sensitivity", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_profile_overrides_change_only_the_named_noise_and_restore():
    seeds = range(1, 4)
    base = sim.make_noise(seeds, 60, "random")
    with sim.profile_overrides("random", log_noise=0.0, gyro_noise=0.0):
        quiet = sim.make_noise(seeds, 60, "random")
    after = sim.make_noise(seeds, 60, "random")
    # 백색 잡음을 끄면 속력계와 자이로 오차는 시드마다 상수(눈금 오차, 치우침)만 남는다
    assert np.allclose(quiet["spd"].std(axis=1), 0.0)
    assert np.allclose(quiet["hdg"].std(axis=1), 0.0)
    assert not np.allclose(base["spd"].std(axis=1), 0.0)
    # 다른 교란은 같은 시드에서 그대로다
    for key in ("current", "gps", "spoof_t0", "spoof_ang"):
        assert np.array_equal(base[key], quiet[key])
    assert np.array_equal(base["spd"], after["spd"]) and np.array_equal(base["hdg"], after["hdg"])
    assert sim.RANDOM_PROFILE["log_noise"] == 0.05 and sim.RANDOM_PROFILE["gyro_noise"] == 0.3


def test_profile_overrides_reject_unknown_keys_and_keep_values():
    before = dict(sim.CHANNEL_PROFILE)
    with pytest.raises(KeyError):
        with sim.profile_overrides("channel", shift_level=1.0, no_such_value=1):
            pass
    assert sim.CHANNEL_PROFILE == before


def test_use_params_restores_after_an_error():
    old = detectors.PARAMS
    with pytest.raises(RuntimeError):
        with detectors.use_params({"rule": {"threshold": 1.0}}):
            assert detectors.PARAMS["rule"]["threshold"] == 1.0
            raise RuntimeError
    assert detectors.PARAMS is old


def test_groups_name_real_profile_values():
    st = _tool()
    assert "shift_level" not in st.groups_for("random")
    assert {"shift_level", "shift_prob"} <= set(st.groups_for("channel"))
    for gid, g in st.GROUPS.items():
        for v in g["values"]:
            assert set(g["apply"](v)) <= set(sim.CHANNEL_PROFILE), gid
    assert st.GROUPS["gps_sigma"]["apply"](0.5) == {"gps_sigma": (0.75, 2.0)}
    assert st.GROUPS["current"]["apply"](0.0) == {"ou_sigma": (0.0, 0.0), "event_extra": (0.0, 0.0)}
    # 기준 값은 values에 넣지 않는다(nominal 묶음의 결과를 쓴다)
    for g in st.GROUPS.values():
        assert g["nominal"] is None or g["nominal"] not in g["values"]


def test_recalibrated_params_replace_only_that_profile():
    st = _tool()
    picked = {"rule": {"threshold": 1.0}, "cusum": {"h": 2.0}, "fused": {"threshold": 3.0, "h": 4.0}}
    rnd = st._params_with("random", picked)
    assert rnd["cusum"]["h"] == 2.0
    assert rnd["profiles"]["channel"]["cusum"]["h"] == detectors.PARAMS["profiles"]["channel"]["cusum"]["h"]
    ch = st._params_with("channel", picked)
    assert ch["profiles"]["channel"]["fused"] == {**detectors.PARAMS["profiles"]["channel"]["fused"], **picked["fused"]}
    assert ch["cusum"]["h"] == detectors.PARAMS["cusum"]["h"]
    assert detectors.params_for("headon", ch, profile="channel")["rule"]["threshold"] == 1.0


def test_small_run_and_report(tmp_path):
    st = _tool()
    for g in ("nominal", "gyro_noise"):
        res = st.run_group("random", g, seeds=2, cal_seeds=12, plugin="none", scenarios=["headon"], quiet=True)
        os.makedirs(tmp_path / "random", exist_ok=True)
        with open(tmp_path / "random" / f"{g}.json", "w", encoding="utf-8") as fh:
            json.dump(res, fh)
    assert sim.RANDOM_PROFILE["gyro_noise"] == 0.3
    results = st.write_report(str(tmp_path))
    rows = st.table_rows(results["random"])
    assert [text for label, text, _, _ in rows] == ["모든 값 기준", "0.1도", "0.3도 (기준)", "0.6도", "1도"]
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "재보정한 임계값의 90% 탐지 하한" in md and "| 자이로 잡음 | 0.3도 (기준) |" in md
    lines = (tmp_path / "summary.csv").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 + (1 + 3) * 2 * 4   # 설정 4개(기준 포함) × 고정과 재보정 × 내장 탐지기 4종
