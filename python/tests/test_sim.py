import importlib.util

import pytest

from spoofguard import DEFAULT_SEED, limit_curve, simulate
from spoofguard.sim import SCHEMA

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
    # 회피를 켜도 믿는 위치가 위조되면: 정면 조우는 충돌, 추월은 타선을 피하려다 암초에 좌초한다. 탐지기 ON은 둘 다 피한다.
    head = simulate("headon", "drift", 1.5, DEFAULT_SEED, avoidance=True)
    assert head["runs"]["off"]["events"]["collisionT"] is not None
    over = simulate("overtaking", "drift", 1.5, DEFAULT_SEED, avoidance=True)
    assert over["runs"]["off"]["events"]["groundingHazardId"] == "R1"
    for log in (head, over):
        on = log["runs"]["on"]["events"]
        assert on["collisionT"] is None and on["groundingT"] is None and on["minRange"] >= 200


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
