"""가상 공격자: 공격 방식(위조 모양·재밍·AIS 위조), 재획득 검사, 공격 시나리오 카탈로그."""
import json
import os

import numpy as np
import pytest

from spoofguard import attacks, detectors, simulate
from spoofguard.scenarios import SCENARIOS
from spoofguard.sim import ATTACK, BASIC_SPOOFS, SPOOF_TYPES, make_noise, run_batch

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data")


@pytest.mark.parametrize("spoof", list(SPOOF_TYPES))
def test_every_attack_type_runs_and_serializes(spoof):
    log = simulate("headon", spoof, 1.5, 3, avoidance=True)
    assert log["meta"]["spoof"]["type"] == spoof
    json.dumps(log)


def test_jamming_cuts_gps_and_ship_falls_back_to_dead_reckoning():
    log = simulate("headon", "jam", 1.5, 3, avoidance=True)
    frames = log["runs"]["off"]["frames"]
    start = log["meta"]["spoof"]["start"]
    jam = log["meta"]["spoof"]["jam"]
    assert jam["t1"] - jam["t0"] == ATTACK["jam_len"]
    inside = frames[int(start) + 10]
    assert inside["gps"]["valid"] is False and inside["det"]["nav"] == "dr"
    assert "valid" not in frames[int(start) - 5]["gps"]
    types = [e["type"] for e in log["runs"]["off"]["eventLog"]]
    assert "gps_lost" in types and "gps_reacquired" in types
    # 위치를 옮기지 않으니 재획득 검사도 통과한다(오경보 없음)
    assert log["runs"]["on"]["events"]["alarmT"] is None


def test_jam_then_spoof_big_jump_trips_the_reacquisition_check():
    log = simulate("multi", "jam_spoof", 1.5, 3, avoidance=True)
    alarm = next(e for e in log["runs"]["on"]["eventLog"] if e["type"] == "alarm")
    jam = log["meta"]["spoof"]["jam"]
    assert alarm["reason"] == "reacq" and alarm["t"] == jam["t1"]
    off = log["runs"]["off"]["events"]
    assert off["collisionT"] is not None or off["groundingT"] is not None


def test_detector_cuts_jam_then_spoof_accidents():
    # 시드 하나의 결과는 복귀 경로에 따라 갈린다. 탐지기 전체의 효과는 시드를 모아 본다(재획득 검사 하나의 효과가 아니다).
    n = 200
    noise = make_noise(range(70001, 70001 + n), 540, "random")
    bad = {}
    for on in (False, True):
        res = run_batch("multi", "jam_spoof", 1.5, np.arange(n), np.full(n, on), noise, avoidance=True)
        bad[on] = (np.isfinite(res["collision_t"]) | np.isfinite(res["ground_t"])).mean()
    assert bad[True] < 0.5 * bad[False]


def test_reacquisition_check_tolerance_grows_with_the_gap():
    det = detectors.Detector(2, "fused", True)
    vel = np.tile([0.0, 6.0], (2, 1))
    for i in range(130):
        jammed = 60 <= i < 120
        y = 6.0 * i
        # 실행 0: 다시 잡힐 때 35 m 옮김(허용 30 + 0.25×60 = 45 m 안), 실행 1: 200 m 옮김
        off = np.array([[35.0, 0.0], [200.0, 0.0]]) if i >= 120 else np.zeros((2, 2))
        gps = np.full((2, 2), np.nan) if jammed else np.array([[0.0, y], [0.0, y]]) + off
        det.update(float(i), gps, vel)
    assert np.isnan(det.alarm_t[0]) and det.alarm_t[1] == 120.0
    assert det.reacq_alarm[1] and not det.reacq_alarm[0]


def test_ghost_ship_forces_avoidance_but_is_not_a_real_vessel():
    log = simulate("reef", "ais_ghost", 1.5, 3, avoidance=True)
    ghost = [t for t in log["meta"]["targets"] if t.get("fake")]
    assert len(ghost) == 1 and ghost[0]["id"] == "GHOST"
    on = log["runs"]["on"]
    assert any(f["avoid"]["targetId"] == "GHOST" for f in on["frames"])
    assert on["events"]["minRangeTargetId"] != "GHOST"           # 근접·충돌은 실제 타선만 센다
    assert on["events"]["alarmT"] is None                          # GPS 탐지기로는 보이지 않는다
    none = simulate("reef", "none", 1.5, 3, avoidance=True)["runs"]["on"]["events"]
    assert on["events"]["maxXte"] > none["maxXte"] + 200            # 회피 기동으로 항로에서 밀려난다


def test_stealth_attacker_gets_less_far_against_cusum_than_rule():
    noise = make_noise(range(1001, 1041), 540, "random")
    far = {}
    for kind in ("rule", "cusum"):
        res = run_batch("headon", "stealth", 1.0, np.arange(40), True, noise, detector=kind, avoidance=False)
        far[kind] = float(np.mean(res["spoof_offset"]))
    assert far["cusum"] < far["rule"]


def test_attack_shapes_follow_their_definition():
    noise = make_noise([3], 540, "fixed")
    start = SCENARIOS["headon"]["spoof_start"]
    accel = run_batch("headon", "accel", 1.0, [0], False, noise, record=True)
    gps_off = np.hypot(*(accel["frames"]["gps"][:, 0] - accel["frames"]["own"][:, 0]).T)
    ramp = ATTACK["accel_ramp"]
    assert gps_off[int(start + ramp / 2)] < gps_off[int(start + ramp)] < 1.0 * ramp
    sine = run_batch("headon", "sine", 1.0, [0], False, noise)
    period = ATTACK["sine_period"]
    assert sine["spoof_offset"][0] <= 1.0 * period / np.pi + 1e-6


def test_catalog_presets_are_consistent_and_precomputed():
    cat = attacks.catalog()
    ids = [p["id"] for p in cat["presets"]]
    assert len(ids) == len(set(ids)) >= 8
    types = {t["id"] for t in cat["types"]}
    assert types == set(SPOOF_TYPES)
    for p in cat["presets"]:
        assert p["scenario"] in SCENARIOS and p["spoof"] in SPOOF_TYPES and p["intent"] and p["story"]
        if p["spoof"] not in BASIC_SPOOFS:
            assert os.path.exists(os.path.join(DATA, "replay", f"{p['scenario']}-{p['spoof']}.json")), p["id"]
    with open(os.path.join(DATA, "attacks.json"), encoding="utf-8") as fh:
        shipped = json.load(fh)
    assert [p["id"] for p in shipped["presets"]] == ids


def test_attack_matrix_reports_every_type_and_detector():
    m = attacks.attack_matrix(seeds=3, scenarios=["headon"], rates=(1.0,), quiet=True)
    kinds = {r["type"] for r in m["rows"]}
    assert {"drift", "accel", "sine", "stealth", "jump", "jam_spoof", "jam"} <= kinds
    assert all(len(r["variants"]) == 5 for r in m["rows"])
    report = attacks.report_md(m, attacks.catalog())
    assert "공격 방식별 탐지기 평가" in report and "탐지기를 아는 공격자" in report
