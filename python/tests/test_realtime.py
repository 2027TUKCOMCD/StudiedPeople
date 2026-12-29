"""실시간 입력을 시뮬레이터의 일괄 실행과 비교한다."""
import json
import math
from decimal import Decimal

import pytest

from spoofguard import ais, sensor_spoof, sim
from spoofguard.realtime import RealtimeSession


@pytest.mark.parametrize("attack", ["drift", "jam_spoof", "none"])
def test_realtime_matches_every_batch_frame(attack, monkeypatch):
    """속도 벡터를 역산하거나 뷰어 로그를 읽으면 반올림이 생긴다. 변환 직전의 센서 값을 기록한다."""
    readings = {}
    apply = sensor_spoof.apply

    def record(spec, t, start, hdg, spd):
        h, u = apply(spec, t, start, hdg, spd)
        readings[t] = (h.copy(), u.copy())
        return h, u

    with monkeypatch.context() as patch:
        patch.setattr(sensor_spoof, "apply", record)
        batch = sim.run_batch("headon", attack, 1.5, [0, 1], True, sim.make_noise([3, 4], 300),
                              avoidance=True, record=True,
                              sensor_spoof={"gyro": {"mode": "jump", "start": 240, "offset": 5}})

    frames = batch["frames"]
    if attack == "none":
        assert all(math.isnan(t) for t in batch["alarm_t"])
    else:
        assert all(100 <= t < 240 for t in batch["alarm_t"])
    if attack == "jam_spoof":
        assert batch["reacq_alarm"].all()

    for k, alarm_t in enumerate(batch["alarm_t"]):
        session = RealtimeSession()
        for i in range(len(frames["gps"])):
            t = i * sim.DT
            x, y = frames["gps"][i, k]
            gps = {"x": x, "y": y} if frames["gps_ok"][i, k] else None
            # run_batch의 첫 속도 벡터는 0이고, 이후에는 직전 운동 단계에서 잰 값을 쓴다.
            gyro, speed = (readings[t][0][k], readings[t][1][k]) if i else (0, 0)
            out = session.update({"t": t, "gps": gps, "gyro": gyro, "speed": speed})
            assert out["t"] == t
            assert [out["est"]["x"], out["est"]["y"]] == frames["est"][i, k].tolist()
            assert out["score"] == frames["score"][i, k]
            assert out["alarm"] is bool(frames["alarm"][i, k])
            assert out["alarmT"] == (alarm_t if alarm_t <= t else None)


def test_initial_gps_outage_waits_for_a_fix_and_remembers_sensors():
    session = RealtimeSession()
    for sample in ({"t": 0}, {"t": 1, "gps": None, "gyro": 0}, {"t": 2, "speed": 6}):
        assert session.update(sample) == {"t": sample["t"], "steps": 0, "est": None, "score": None,
                                          "alarm": False, "alarmT": None}
    first = session.update({"t": 30, "gps": {"x": 500, "y": 10}})
    assert first == {"t": 30, "steps": 1, "est": {"x": 500, "y": 10}, "score": 0,
                     "alarm": False, "alarmT": None}
    assert session.update({"t": 31})["est"] == {"x": 500, "y": 16}


@pytest.mark.parametrize("first,second", [({"speed": 4}, {"gyro": 0}), ({"gyro": 0}, {"speed": 4})])
def test_missing_gyro_and_speed_are_held_separately(first, second):
    session = RealtimeSession()
    session.update({"t": 0, "gps": {"x": 0, "y": 0}})
    assert session.update({"t": 1, **first})["est"] == {"x": 0, "y": 0}
    assert session.update({"t": 2, **second})["est"] == {"x": 0, "y": 4}
    assert session.update({"t": 3, "gyro": None, "speed": 2})["est"] == {"x": 0, "y": 6}
    assert session.update({"t": 4, "gyro": 90, "speed": None})["est"] == {"x": 2, "y": 6}
    assert session.update({"t": 5, "speed": 0})["est"] == {"x": 2, "y": 6}


def test_missing_sensors_then_normal_recovery_and_later_alarm():
    session = RealtimeSession()
    for t in range(101):
        gps = None if 70 <= t < 85 else {"x": 100 if t >= 95 else 0, "y": 6 * t}
        out = session.update({"t": t, "gps": gps, "gyro": None if 68 <= t < 87 else 0,
                              "speed": None if 72 <= t < 90 else 6})
        json.dumps(out, allow_nan=False)
        if t < 95:
            assert out["est"] == {"x": 0, "y": 6 * t}
        assert out["alarm"] is (t >= 99)
        assert out["alarmT"] == (99 if t >= 99 else None)


def test_latlon_uses_first_fix_as_origin_and_never_switches_frames():
    session = RealtimeSession()
    enu = RealtimeSession()
    origin = (35.05, 129.1)
    for t, lat, lon in [(0, *origin), (1, 35.0501, 129.1), (2, 35.0502, 129.1001)]:
        x, y = ais.latlon_to_enu(lat, lon, *origin)
        assert session.update({"t": t, "gps": {"lat": lat, "lon": lon}}) == enu.update(
            {"t": t, "gps": {"x": x, "y": y}})
    with pytest.raises(ValueError, match="좌표"):
        session.update({"t": 3, "gps": {"x": 0, "y": 0}})
    with pytest.raises(ValueError, match="좌표"):
        enu.update({"t": 3, "gps": {"lat": 35, "lon": 129}})
    assert session.update({"t": 3}) == enu.update({"t": 3})


@pytest.mark.parametrize("bad", [
    None, [], {}, {"t": True}, {"t": "1"}, {"t": -1}, {"t": math.nan}, {"t": 10 ** 400},
    {"t": 1, "heading": 90}, {"t": 1, "gyro": math.inf}, {"t": 1, "gyro": -721},
    {"t": 1, "gyro": 90, "speed": -1}, {"t": 1, "speed": True}, {"t": 1, "speed": 1e300},
    {"t": 1, "gps": []}, {"t": 1, "gps": {"x": 0}}, {"t": 1, "gps": {"x": 0, "y": None}},
    {"t": 1, "gps": {"x": 0, "y": math.nan}}, {"t": 1, "gps": {"x": 1e308, "y": 1}},
    {"t": 1, "gps": {"x": 0, "y": 0, "lat": 1, "lon": 2}},
    {"t": 1, "gps": {"lat": 91, "lon": 0}}, {"t": 1, "gps": {"lat": 0, "lon": -181}},
])
def test_invalid_sample_does_not_consume_time_or_change_state(bad):
    session = RealtimeSession()
    with pytest.raises(ValueError, match="[가-힣]"):
        session.update(bad)
    session.update({"t": 0, "gps": {"x": 5, "y": 8}, "gyro": 0, "speed": 1})
    with pytest.raises(ValueError, match="[가-힣]"):
        session.update(bad)
    assert session.update({"t": 1}) == {"t": 1, "steps": 1, "est": {"x": 5, "y": 9},
                                        "score": 0, "alarm": False, "alarmT": None}


def test_irregular_sampling_uses_first_fix_grid_and_no_future_velocity_in_gaps():
    session = RealtimeSession()
    first = session.update({"t": 0.1, "gps": {"x": 2, "y": 1}, "gyro": 0, "speed": 6})
    # 1초 안에 또 온 GPS는 탐지기에 넣지 않는다. 속력계의 새 값은 이후 결측에 쓴다.
    assert session.update({"t": 0.8, "gps": {"x": 500, "y": 0}, "speed": 2}) == {**first, "steps": 0}
    second = session.update({"t": 1.3})
    assert (second["t"], second["steps"], second["est"]) == (1.1, 1, {"x": 2, "y": 3})
    assert session.update({"t": 2.09}) == {**second, "steps": 0}
    # 4.1 - 0.1은 부동소수점에서 4보다 작다. 놓친 2초에는 이전 센서 값으로 북진한다.
    last = session.update({"t": 4.1, "gyro": 90, "speed": 5})
    assert (last["t"], last["steps"], last["est"]) == (4.1, 3, {"x": 7, "y": 7})
    assert session.update({"t": 4.95}) == {**last, "steps": 0}


@pytest.mark.parametrize("start_ms", [128, 140, 300, 1_700_000_000_128])
def test_decimal_one_second_boundaries_are_exact(start_ms):
    session = RealtimeSession()
    session.update({"t": start_ms / 1000, "gps": {"x": 0, "y": 0}})
    for i in range(1, 20):
        t = (start_ms + 1000 * i) / 1000
        assert session.update({"t": t - 0.0001})["steps"] == 0
        result = session.update({"t": t})
        assert result["t"] == t and result["steps"] == 1


@pytest.mark.parametrize("start", [0.36, 0.14, 1.001, 5 / 7])
def test_float_and_decimal_one_hz_inputs_use_every_gps_fix(start):
    direct, decimal, cumulative = RealtimeSession(), RealtimeSession(), RealtimeSession()
    t = start
    for n in range(20):
        target = float(Decimal(str(start)) + n)
        sample = {"gps": {"x": 10 if n == 1 else 0, "y": 6 * n}, "gyro": 0, "speed": 6}
        result = direct.update({"t": start + n, **sample})
        assert result == decimal.update({"t": target, **sample})
        assert result == cumulative.update({"t": t, **sample})
        t += 1
        assert result["steps"] == 1 and result["t"] == target
        if n == 1:
            assert result["score"] > 0  # 첫 1초의 GPS가 빠지면 이 변화를 놓친다.


def test_one_hz_correction_does_not_advance_an_early_or_off_grid_sample():
    session = RealtimeSession()
    session.update({"t": 0.36, "gps": {"x": 0, "y": 0}})
    previous = session.update({"t": 3.5})
    # 3.36 + 1과 같은 값이지만 직전 입력은 3.5라 아직 1초가 지나지 않았다.
    early = math.nextafter(4.36, -math.inf)
    assert session.update({"t": early, "gps": {"x": 500, "y": 0}}) == {**previous, "steps": 0}
    assert session.update({"t": 4.36})["steps"] == 1
    assert session.update({"t": 4.5})["steps"] == 0
    assert session.update({"t": 5.5})["steps"] == 1


@pytest.mark.parametrize("start, target", [(0, 1), (0.36, 1.36), (0.14, 1.14), (1_700_000_000.1, 1_700_000_001.1)])
def test_only_exact_boundary_representations_advance_and_order_uses_raw_time(start, target):
    session = RealtimeSession()
    initial = session.update({"t": start, "gps": {"x": 0, "y": 0}, "gyro": 0, "speed": 6})
    earlier, later = sorted((target, start + 1))
    before = math.nextafter(earlier, -math.inf)
    assert session.update({"t": before, "gps": {"x": 500, "y": 20}}) == {**initial, "steps": 0}
    out = session.update({"t": earlier})
    assert out["steps"] == 1 and out["t"] == target and out["est"] == {"x": 0, "y": 6}
    for rejected in (earlier, before):
        with pytest.raises(ValueError, match="시각"):
            session.update({"t": rejected, "speed": 0})
    if earlier != later:
        assert session.update({"t": later}) == {**out, "steps": 0}
    assert session.update({"t": start + 2})["est"] == {"x": 0, "y": 12}


def test_float_boundary_does_not_hide_a_gap_over_300_steps():
    session = RealtimeSession()
    start = 5 / 7
    session.update({"t": start, "gps": {"x": 0, "y": 0}})
    with pytest.raises(ValueError, match="300"):
        session.update({"t": start + 301})
    assert session.update({"t": start + 1})["steps"] == 1


def test_slow_samples_match_explicit_missing_gps_and_trigger_reacquisition_alarm():
    slow, regular = RealtimeSession(), RealtimeSession()
    first = {"t": 100.25, "gps": {"x": 0, "y": 0}, "gyro": 0, "speed": 6}
    slow.update(first)
    regular.update(first)
    for i in range(1, 12):
        regular.update({"t": first["t"] + i})
    back = {"t": 112.25, "gps": {"x": 150, "y": 72}}
    result = slow.update(back)
    assert result == {**regular.update(back), "steps": 12}
    assert result["alarm"] and result["alarmT"] == 112.25
    assert slow.update({"t": 113.7})["alarmT"] == 112.25


def test_duplicate_late_and_excessively_distant_times_leave_session_intact():
    session = RealtimeSession()
    session.update({"t": 0.5})
    with pytest.raises(ValueError, match="시각"):
        session.update({"t": 0.5, "gps": {"x": 0, "y": 0}})
    session.update({"t": 1, "gps": {"x": 0, "y": 0}, "speed": 2, "gyro": 0})
    session.update({"t": 1.7})
    for t in (1.7, 1.5, 1, 0):
        with pytest.raises(ValueError, match="시각"):
            session.update({"t": t, "speed": 0})
    for t in (302, 1_700_000_000):
        with pytest.raises(ValueError, match="300"):
            session.update({"t": t, "gyro": 90})
    last = session.update({"t": 301})
    assert last["steps"] == 300 and last["est"] == {"x": 0, "y": 600}
