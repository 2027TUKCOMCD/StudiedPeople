import copy
import importlib.util
import math

import numpy as np
import pytest

from spoofguard import DEFAULT_SEED, limit_curve, sim, simulate
from spoofguard.scenarios import SCENARIOS
from spoofguard.sim import DT, DURATION, SCHEMA, _route_frame, make_noise, run_batch

has = lambda name: importlib.util.find_spec(f"spoofguard.{name}") is not None


def test_same_seed_gives_same_log():
    a = simulate("headon", "drift", 1.5, DEFAULT_SEED)
    b = simulate("headon", "drift", 1.5, DEFAULT_SEED)
    assert a == b


def test_log_follows_schema_v2():
    log = simulate("crossing", "jump", 1.5, DEFAULT_SEED)
    assert log["schema"] == SCHEMA
    ids = [t["id"] for t in log["meta"]["targets"]]
    for run in log["runs"].values():
        frame = run["frames"][0]
        assert [t["id"] for t in frame["targets"]] == ids
        for key in ("own", "gps", "est", "det", "avoid", "colreg", "m", "after"):
            assert key in frame
        times = [ev["t"] for ev in run["eventLog"]]
        assert times == sorted(times)


def test_off_and_on_match_until_alarm():
    log = simulate("crossing", "drift", 1.5, DEFAULT_SEED)
    off, on = log["runs"]["off"], log["runs"]["on"]
    alarm = on["events"]["alarmT"]
    assert alarm is not None
    for f_off, f_on in zip(off["frames"], on["frames"]):
        if f_on["t"] > alarm:
            break
        assert f_off["own"] == f_on["own"]


def test_default_scenarios_show_the_demo_outcome():
    # 회피를 끄면: 탐지기 OFF는 위조에 끌려가 충돌, ON은 탐지 후 추측항법으로 비킨다.
    for sc in ("headon", "crossing", "overtaking"):
        log = simulate(sc, "drift", 1.5, DEFAULT_SEED, avoidance=False)
        assert log["runs"]["off"]["events"]["collisionT"] is not None, sc
        assert log["runs"]["on"]["events"]["collisionT"] is None, sc


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
def test_spoofed_position_defeats_avoidance():
    # 회피를 켜도 믿는 위치가 위조되면 타선과 부딪힌다. 시드 3 시연에서 탐지기 ON은 셋 다 사고를 피한다(추월은 간신히).
    for sc in ("headon", "crossing", "overtaking"):
        log = simulate(sc, "drift", 1.5, DEFAULT_SEED, avoidance=True)
        assert log["runs"]["off"]["events"]["collisionT"] is not None, sc
        on = log["runs"]["on"]["events"]
        assert on["collisionT"] is None and on["groundingT"] is None, sc


def _clean_runs(scenario, n=200, seed0=1001):
    noise = make_noise(range(seed0, seed0 + n), int(round(DURATION / DT)), "random")
    return run_batch(scenario, "none", 0.0, np.arange(n), False, noise, avoidance=True)


def _variant(monkeypatch, base, name, **target):
    sc = copy.deepcopy(SCENARIOS[base])
    sc["targets"][0].update(target)
    monkeypatch.setitem(SCENARIOS, name, sc)
    return name


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
@pytest.mark.parametrize("sc,limit", [("headon", 0.02), ("overtaking", 0.15), ("multi", 0.15)])
def test_gps_noise_alone_does_not_start_avoidance(sc, limit):
    # 계획상 안전한 조우. 믿는 대지침로의 잡음만으로 회피가 움직이면 안 된다(게이트 전에는 70~100%였다).
    assert (_clean_runs(sc)["avoid_active_s"] > 0).mean() <= limit


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
@pytest.mark.parametrize("base,start", [("headon", (0.0, 2100.0)), ("crossing", (1750.0, 300.0)),
                                        ("overtaking", (0.0, -900.0))], ids=["headon", "crossing", "overtaking"])
def test_real_collision_courses_are_still_avoided(monkeypatch, base, start):
    res = _clean_runs(_variant(monkeypatch, base, f"t_course_{base}", start=start))
    assert np.isnan(res["collision_t"]).all() and res["min_range"].min() > 100.0


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
@pytest.mark.parametrize("base,target", [("headon", {"start": (220.0, 2100.0)}),
                                         ("crossing", {"start": (-1450.0, 300.0), "hdg": 90.0}),
                                         ("headon", {"start": (-600.0, 1500.0), "hdg": 135.0, "speed": 3.0})],
                         ids=["headon220", "port1450", "diag600"])
def test_late_turn_does_not_cut_in_front_of_a_passing_ship(monkeypatch, base, target):
    # 안전하게 지나갈 배에게 TCPA 수십 초 전에 90도 변침하면 타선 선수로 파고든다(금지가 없으면 5%).
    # 마지막 순간 동작 때문에 드물게 남을 수 있어(세 칸 36,000 실행에 9건) 정확히 0을 요구하지는 않는다.
    name = _variant(monkeypatch, base, "t_late_" + "_".join(str(v) for v in target.values()), **target)
    n = 200
    noise = make_noise(range(1001, 1001 + n), int(round(DURATION / DT)), "random")
    off = run_batch(name, "none", 0.0, np.arange(n), False, noise, avoidance=False)
    on = run_batch(name, "none", 0.0, np.arange(n), False, noise, avoidance=True)
    assert np.isfinite(on["collision_t"]).sum() <= np.isfinite(off["collision_t"]).sum() + 2


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
def test_alarm_jump_in_nav_does_not_spike_the_course_estimate(monkeypatch):
    # 경보 순간 믿는 위치가 추측항법으로 뛴다. 이 점프가 30 s 차분 COG에 들어가면 없던 위협이 보여 회피가 시작된다.
    # 추월 조준 공격에서 탐지기 ON의 회피 시작: COG_CLIP이 있으면 25.5%, 없으면 52.5%.
    # 경보 뒤 추측항법이 위조 전 위치로 돌아가 점프가 커졌고, 위조에 끌려 타선에 가까워진 참 위치를 보게 되어 실제 위협도
    # 늘었다(2026-12-01 전에는 자르면 7.5%, 안 자르면 31.5%).
    n = 200
    side = SCENARIOS["overtaking"]["aim"]["side"]
    v = -side * _route_frame(SCENARIOS["overtaking"].get("route", ((0.0, -1800.0), (0.0, 2600.0))))["right"]
    noise = dict(make_noise(range(1001, 1001 + n), int(round(DURATION / DT)), "random"))
    noise["spoof_ang"] = np.full(n, math.atan2(v[0], v[1]))
    res = run_batch("overtaking", "drift", 1.0, np.arange(n), np.ones(n, bool), noise, avoidance=True)
    clipped = (res["avoid_active_s"] > 0).mean()
    monkeypatch.setattr(sim, "COG_CLIP", 1e9)
    res = run_batch("overtaking", "drift", 1.0, np.arange(n), np.ones(n, bool), noise, avoidance=True)
    assert clipped <= 0.3 and clipped <= 0.6 * (res["avoid_active_s"] > 0).mean()


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
def test_gate_still_lets_the_spoof_fool_avoidance():
    # 게이트가 위협 판단을 너무 조이면 위조가 회피를 움직이지 못해 조준 공격이 약해진다(MOTION_SIGMA 0.4면 사고 55%, 1.0이면 6%).
    n = 200
    noise = dict(make_noise(range(1001, 1001 + n), int(round(DURATION / DT)), "random"))
    noise.pop("spoof_ang")
    res = run_batch("multi", "drift", 1.0, np.arange(n), False, noise, avoidance=True)
    assert (np.isfinite(res["collision_t"]) | np.isfinite(res["ground_t"])).mean() >= 0.7


def test_reef_scenario_grounds_the_spoofed_ship():
    log = simulate("reef", "drift", 1.5, DEFAULT_SEED)
    off, on = log["runs"]["off"], log["runs"]["on"]
    assert off["events"]["groundingT"] is not None and off["events"]["groundingHazardId"] == "R1"
    hit = [ev for ev in off["eventLog"] if ev["type"] == "grounding"]
    assert len(hit) == 1 and hit[0]["hazardId"] == "R1" and hit[0]["depth"] < log["meta"]["environment"]["draft"]
    frames = {f["t"]: f for f in off["frames"]}
    t0 = off["events"]["groundingT"]
    assert frames[t0]["after"] and frames[t0 + 30]["own"]["sog"] < 0.2          # 좌초하면 멈춘다
    assert on["events"]["groundingT"] is None and on["events"]["minHazardDist"] > 50
    assert on["events"]["alarmT"] is not None


def test_frames_carry_ship_and_environment_state():
    log = simulate("headon", "none", 1.5, DEFAULT_SEED)
    env = log["meta"]["environment"]
    assert {"land", "reefs", "obstacles", "buoys", "depthGrid", "currentGrid", "wind", "hazards"} <= set(env)
    g = env["depthGrid"]
    assert len(g["values"]) == g["nx"] * g["ny"]
    f = log["runs"]["on"]["frames"][200]
    assert {"rudder", "rot"} <= set(f["own"])
    assert {"cur", "wind", "depth", "hazardDist", "hazardId"} <= set(f["env"])
    assert f["env"]["depth"] > env["draft"] and f["env"]["hazardDist"] > 0
    assert abs(f["own"]["rudder"]) <= log["meta"]["ship"]["rudder_max"]


def test_collision_aftermath_decelerates_and_drifts():
    log = simulate("headon", "drift", 1.5, DEFAULT_SEED, avoidance=False)
    off = log["runs"]["off"]
    t_hit = off["events"]["collisionT"]
    assert t_hit is not None
    hit = [ev for ev in off["eventLog"] if ev["type"] == "collision"]
    assert len(hit) == 1
    ev = hit[0]
    assert ev["targetId"] == "T1" and ev["relSpeed"] > 5
    assert ev["ownPart"] in ("선수", "우현", "좌현", "선미")
    frames = {f["t"]: f for f in off["frames"]}
    assert not frames[t_hit - 1]["after"] and frames[t_hit]["after"]
    assert frames[t_hit + 60]["own"]["sog"] < 1.0           # 감속(조류 0.2 m/s 남짓은 남는다)
    assert frames[t_hit + 60]["targets"][0]["sog"] < 1.5


def test_natural_disturbance_alone_raises_no_alarm():
    for sc in ("headon", "crossing", "overtaking"):
        log = simulate(sc, "none", 1.5, DEFAULT_SEED)
        assert log["runs"]["on"]["events"]["alarmT"] is None


@pytest.mark.skipif(not has("ais"), reason="AIS 모듈 없음")
def test_multi_scenario_has_several_ais_targets():
    log = simulate("multi", "drift", 1.5, DEFAULT_SEED)
    assert len(log["meta"]["targets"]) >= 4
    assert log["meta"]["origin"] is not None
    assert all(t["source"] == "ais" for t in log["meta"]["targets"])
    assert log["meta"]["spoof"]["targetId"] in [t["id"] for t in log["meta"]["targets"]]


@pytest.mark.skipif(not has("avoidance"), reason="회피 모듈 없음")
def test_avoidance_keeps_clear_without_spoofing():
    for sc in ("headon", "crossing", "overtaking"):
        log = simulate(sc, "none", 1.5, DEFAULT_SEED, avoidance=True)
        assert log["runs"]["on"]["events"]["minRange"] >= 200, sc


def test_limit_curve_compares_detectors_at_the_same_budget():
    curve = limit_curve("headon", seeds=40)
    m = curve["meta"]
    ids = [v["id"] for v in m["variants"]]
    assert ids == ["legacy", "rule", "cusum", "fused", "ml"] and m["baseVariant"] == "fused"
    assert m["profile"] == "random" and m["seed0"] >= 1000
    fused, rule = ids.index("fused"), ids.index("rule")
    assert curve["detect"][fused][0] < 0.5 and curve["detect"][fused][-1] == 1.0
    assert curve["falseAlarm"][fused] <= 0.1
    # 결합 탐지기는 보정한 규칙 탐지기보다 느린 위조까지 잡는다
    assert curve["minRate"][fused] is not None and curve["minRate"][fused] < curve["minRate"][rule]
    # ML도 같은 예산에서 보정한 규칙 탐지기보다 느린 위조까지 잡는다
    ml_ = ids.index("ml")
    assert m["variants"][ml_]["z"] is not None
    assert curve["minRate"][ml_] is not None and curve["minRate"][ml_] < curve["minRate"][rule]



def test_channel_profile_adds_only_current_shifts():
    """channel 프로필은 같은 시드의 random에 수로 조류 바뀜만 더한다. 바뀐 값은 다음 바뀜까지 이어진다."""
    n = int(round(DURATION / DT))
    seeds = range(2001, 2041)
    on = make_noise(seeds, n, "channel")
    off = make_noise(seeds, n, "random")
    assert on["profile"] == "channel" and off["profile"] == "random"
    for key in ("gps", "hdg", "spd", "wind", "spoof_t0", "spoof_ang"):
        assert np.array_equal(on[key], off[key]), key
    diff = on["current"] - off["current"]
    marks = [[m for m in nat if m["label"] == "수로 조류 바뀜"] for nat in on["natural"]]
    assert 0 < sum(1 for m in marks if m) < len(marks)          # 시드 일부에서만 켜진다
    for k, mk in enumerate(marks):
        if not mk:
            assert np.allclose(diff[k], 0.0)
            continue
        assert np.allclose(diff[k, 0], 0.0)                    # 첫 바뀜 전에는 0
        last = mk[-1]
        if last["t1"] < DURATION - 1:                          # 마지막 바뀜이 끝난 뒤에는 값이 그대로다
            tail = diff[k, int(last["t1"] / DT) + 1:]
            assert np.allclose(tail, tail[0])
            assert np.hypot(*tail[0]) <= sim.CHANNEL_PROFILE["shift_level"] + 1e-9
    assert not any(m["label"] == "수로 조류 바뀜" for nat in off["natural"] for m in nat)
    assert sim.RANDOM_PROFILE["shift_prob"] == 0.0

def _hdg(drift, seeds=range(1001, 1006), steps=540):
    """gyro_drift만 바꿔서 만든 잡음을 돌려준다. 끝나면 원래 값으로 되돌린다."""
    with sim.profile_overrides("random", gyro_drift=drift):
        return sim.make_noise(seeds, steps, "random")


def test_gyro_drift_zero_changes_nothing():
    # 드리프트 0이면 자이로 편향이 실행 내내 고정이다(기존 동작).
    # 고정 편향 + 백색 잡음이라, 같은 시드의 편향 평균이 앞 절반과 뒤 절반에서 거의 같다.
    hdg = _hdg(0.0)["hdg"]
    half = hdg.shape[1] // 2
    assert np.allclose(hdg[:, :half].mean(axis=1), hdg[:, half:].mean(axis=1), atol=0.15)


def test_gyro_drift_leaves_other_noise_unchanged():
    # 드리프트를 켜도 자이로 외의 교란(조류, GPS, 속력계, 위조 시작)은 그대로여야 한다
    off, on = _hdg(0.0), _hdg(0.05)
    for key in ("current", "gps", "spd", "spoof_t0", "spoof_ang", "field_scale", "wind"):
        assert np.array_equal(off[key], on[key]), key
    assert not np.array_equal(off["hdg"], on["hdg"])


def test_gyro_drift_makes_bias_vary_with_time():
    # 드리프트를 켜면 끝으로 갈수록 편향이 벌어진다(랜덤워크라 표준편차가 √t로 커진다)
    diff = _hdg(0.05, seeds=range(1001, 1051))["hdg"] - _hdg(0.0, seeds=range(1001, 1051))["hdg"]
    assert np.abs(diff[:, 0]).max() < 0.5                  # 처음엔 거의 안 벌어졌다
    assert 0.6 < diff[:, -1].std() < 2.4                   # 540 s 뒤 표준편차 약 1.2도(0.05 × √540)