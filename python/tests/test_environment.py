import numpy as np

from spoofguard import environment as env
from spoofguard.dynamics import ShipDynamics
from spoofguard.scenarios import CORE, SCENARIOS, scenario_targets


def test_route_is_navigable_and_reef_is_shallow():
    y = np.arange(-1800.0, 2601.0, 50.0)
    assert (env.depth(np.zeros_like(y), y) > env.DRAFT + 10).all()
    d, _ = env.hazard_distance(np.zeros_like(y), y)
    assert d.min() > 150                                     # 항로는 위험물에서 150 m 넘게 떨어져 있다
    for rf in env.REEFS:
        assert env.depth(rf["x"], rf["y"]) < env.DRAFT
        hit, k = env.grounded(np.array([rf["x"]]), np.array([rf["y"]]))
        assert hit[0] and env.HAZARDS[k[0]]["id"] == rf["id"]


def test_land_is_negative_depth_and_target_tracks_stay_in_water():
    assert env.depth(-2300.0, 0.0) < 0 and env.depth(1500.0, 1900.0) < 0
    for sc in CORE:                       # 가상 해도를 쓰는 시나리오(실제 해역은 test_realdata.py)
        trk = scenario_targets(sc, 1.0, 540)
        for j in range(len(trk["meta"])):
            v = trk["valid"][j]
            hit, _ = env.grounded(trk["x"][j][v], trk["y"][j][v])
            assert not hit.any(), (sc, trk["meta"][j]["id"])


def test_fast_lookups_match_exact_geometry():
    rng = np.random.default_rng(0)
    x, y = rng.uniform(-2000, 2000, 500), rng.uniform(-2000, 3000, 500)
    d1, _ = env.hazard_distance(x, y)
    d2, _ = env.hazard_lookup(x, y)
    assert np.abs(d1 - d2).max() < 15
    assert np.abs(env.current_field(x, y) - env.current_lookup(x, y)).max() < 0.01


def test_current_field_is_strong_midchannel_and_weak_at_shore():
    mid = np.hypot(*env.current_field(0.0, 0.0))
    shore = np.hypot(*env.current_field(-2080.0, 300.0))
    assert mid > 0.3 and shore < 0.05


def test_export_is_json_ready():
    e = env.export()
    g = e["depthGrid"]
    assert len(g["values"]) == g["nx"] * g["ny"] and e["draft"] == env.DRAFT
    assert {b["type"] for b in e["buoys"]} >= {"port", "starboard", "isolated"}
    assert all(len(r) == 2 for r in e["land"][0]["polygon"])


def test_ship_turns_and_settles_like_an_autopiloted_vessel():
    s = ShipDynamics(1, 0.0)
    for _ in range(60):
        s.step(1.0, 30.0, np.zeros((1, 2)))
    assert abs(s.hdg[0] - 30.0) < 1.5 and abs(s.rot[0]) < 0.1
    s = ShipDynamics(1, 0.0)
    pos, xs = np.zeros(2), []
    for i in range(400):
        pos = pos + s.step(1.0, s.hdg + 90.0, np.zeros((1, 2)))[0]
        xs.append(pos[0])
    diameter = max(xs[150:]) - min(xs[150:])
    assert 80 < diameter < 200                               # 선장(40 m)의 2~5배
    assert abs(s.rudder[0]) <= 35.0


def test_wind_pushes_sideways_and_grounded_ship_stays():
    s = ShipDynamics(2, 0.0)
    wind = np.array([[9.0, 0.0], [9.0, 0.0]])               # 동쪽으로 부는 바람
    v = s.step(1.0, 0.0, wind, aground=np.array([False, True]))
    assert v[0, 0] > 0.1 and abs(v[1, 0]) < 1e-9
