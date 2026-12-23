"""실제 해역 시나리오: NOAA ENC 해도(charts/)와 NOAA AIS 샘플(samples/)."""
import json

import numpy as np
import pytest

from spoofguard import ais, environment, simulate
from spoofguard.scenarios import CORE, SCENARIOS, scenario_targets

REAL = {"nyc": "nyc_upper_bay", "sf": "sf_golden_gate"}


@pytest.mark.parametrize("sc,name", REAL.items())
def test_chart_matches_its_ais_sample_and_route(sc, name):
    chart = environment.get_chart(name)
    assert chart.depth.shape == (chart.ny, chart.nx)
    lat0, lon0 = ais.SAMPLES[name]["origin"]
    assert (chart.origin["lat"], chart.origin["lon"]) == (lat0, lon0)
    (ax, ay), (bx, by) = SCENARIOS[sc]["route"]
    s = np.linspace(0.0, 1.0, 60)
    x, y = ax + s * (bx - ax), ay + s * (by - ay)
    assert (chart.depth_lookup(x, y) >= chart.draft).all(), "계획 항로는 흘수보다 깊은 물 위에 있어야 한다"
    dist, _ = chart.hazard_lookup(x, y)
    assert dist.min() > 100.0


@pytest.mark.parametrize("name", REAL.values())
def test_hazard_distance_agrees_with_depth(name):
    chart = environment.get_chart(name)
    shallow = chart.depth < chart.draft
    assert shallow.any() and (~shallow).any()
    assert (chart.dist[shallow] <= 0).all() and (chart.dist[~shallow] >= 0).all()
    assert chart.kind.max() < len(chart.hazards)
    kinds = {h["kind"] for h in chart.hazards}
    assert "land" in kinds


def test_real_ais_tracks_are_real_vessels():
    trk = scenario_targets("nyc", 1.0, 540)
    names = {m["name"] for m in trk["meta"]}
    assert {"DOBRIN", "ONE BLUE JAY", "SPIRIT OF AMERICA"} <= names
    assert trk["aim"]["target"] == "431080000"
    assert trk["valid"].mean() > 0.8


def test_new_york_spoof_drives_the_undetected_ship_into_traffic():
    # 시드 3 시연. 시드를 모으면 부딪히는 배는 갈린다(docs/real-data.md §3).
    log = simulate("nyc", "drift", 1.5, 3, avoidance=True)
    off, on = log["runs"]["off"]["events"], log["runs"]["on"]["events"]
    assert off["collisionTargetId"] == "366993880"           # MISTER T(항로 위로 들어오는 예인선)
    assert on["collisionT"] is None and on["alarmT"] is not None and on["arrivalT"] is not None
    env = log["meta"]["environment"]
    assert env["source"]["notForNavigation"] is True and "NOAA" in env["source"]["title"]
    assert log["meta"]["route"] == [list(p) for p in SCENARIOS["nyc"]["route"]]
    json.dumps(log)


def test_new_york_accelerating_spoof_is_caught_later_than_drift():
    alarm = {s: simulate("nyc", s, 1.5, 3, avoidance=True)["runs"]["on"]["events"]["alarmT"] for s in ("drift", "accel")}
    assert alarm["drift"] < alarm["accel"]


def test_golden_gate_spoof_without_avoidance_hits_the_outbound_container_ship():
    log = simulate("sf", "drift", 1.5, 3, avoidance=False)
    assert log["runs"]["off"]["events"]["collisionTargetId"] == "563048400"   # ONE OLYMPUS
    assert log["runs"]["on"]["events"]["collisionT"] is None


def test_real_scenarios_stay_out_of_calibration_and_training():
    assert set(REAL).isdisjoint(CORE)
    assert set(CORE) <= set(SCENARIOS)


def test_virtual_chart_is_the_default():
    assert environment.get_chart(None) is environment.VIRTUAL
    with pytest.raises(ValueError):
        environment.get_chart("no_such_chart")
