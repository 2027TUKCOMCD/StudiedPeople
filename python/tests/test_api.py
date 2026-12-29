"""api 단위 테스트(DB 없이): 캐시 키, 입력 검증, Portal 신원 미들웨어, 세 조건 통계.

DB가 필요한 끝에서 끝 시험은 test_api_integration.py(SPOOFGUARD_TEST_DB가 있을 때만)에 있다.
"""
import dataclasses
import json
import re

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("psycopg")

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from spoofguard.api import settings as settings_mod, stats, tasks  # noqa: E402
from spoofguard.api.versions import cache_key, canonical, code_version  # noqa: E402


# ---------------------------------------------------------------- 버전·캐시 키

def test_cache_key_ignores_key_order_and_tracks_inputs():
    a = cache_key("simulate", {"seed": 3, "rate": 1.5}, "c1", "p1", "m1")
    b = cache_key("simulate", {"rate": 1.5, "seed": 3}, "c1", "p1", "m1")
    assert a == b
    assert canonical({"b": 1, "a": [1.0, None]}) == canonical({"a": [1.0, None], "b": 1})
    assert cache_key("simulate", {"seed": 3, "rate": 1.5}, "c2", "p1", "m1") != a     # 코드가 바뀌면
    assert cache_key("simulate", {"seed": 3, "rate": 1.5}, "c1", "p2", "m1") != a     # 탐지기 매개변수가 바뀌면
    assert cache_key("simulate", {"seed": 3, "rate": 1.5}, "c1", "p1", "m2") != a     # ML 모델이 바뀌면
    assert cache_key("curve", {"seed": 3, "rate": 1.5}, "c1", "p1", "m1") != a        # 종류가 다르면


def test_code_version_is_stable_hex():
    v = code_version()
    assert len(v) == 16 and int(v, 16) >= 0
    assert code_version() == v


def test_realtime_input_does_not_invalidate_batch_cache(tmp_path):
    from spoofguard.api.versions import code_files

    for name in ("detectors.py", "sim.py", "realtime.py"):
        (tmp_path / name).touch()
    assert code_files(tmp_path) == ["detectors.py", "sim.py"]


# ---------------------------------------------------------------- 입력 검증

def test_validate_simulate_defaults_and_errors():
    p = tasks.validate_simulate({})
    assert p == {"scenario": "headon", "spoof_type": "drift", "rate": 1.5, "seed": 3, "threshold": None,
                 "avoidance": True, "detector": p["detector"], "profile": "fixed"}
    assert tasks.validate_simulate({"rate": 2, "seed": 7})["rate"] == 2.0
    with pytest.raises(tasks.ValidationError, match="알 수 없는 값"):
        tasks.validate_simulate({"seeds": 3})
    with pytest.raises(tasks.ValidationError, match="0~10"):
        tasks.validate_simulate({"rate": 11})
    with pytest.raises(tasks.ValidationError):
        tasks.validate_simulate({"avoidance": "yes"})
    with pytest.raises(tasks.ValidationError):
        tasks.validate_simulate({"scenario": "nowhere"})


def test_validate_simulate_sensor_spoof():
    spec = {"gyro": {"mode": "jump", "offset": 10}}
    p = tasks.validate_simulate({"sensor_spoof": spec})
    assert p["sensor_spoof"] == {"gyro": {"mode": "jump", "start": None, "offset": 10.0}}
    assert tasks.validate_simulate({"sensor_spoof": None}) == tasks.validate_simulate({})   # 끈 요청은 캐시 키가 같다
    with pytest.raises(tasks.ValidationError, match="offset"):
        tasks.validate_simulate({"sensor_spoof": {"gyro": {"mode": "jump", "offset": 0}}})
    with pytest.raises(tasks.ValidationError, match="실행 길이"):
        tasks.validate_simulate({"sensor_spoof": {"gyro": {"mode": "jump", "offset": 10, "start": 540}}})
    with pytest.raises(tasks.ValidationError, match="실험 설정 오류.*알 수 없는 센서"):
        tasks.validate_job("experiment", {"scenarios": ["headon"], "spoof_types": ["none"], "seeds": [1],
                                          "sensor_spoof": {"radar": {}}})


def test_local_scenario_is_refused_on_server():
    from spoofguard import sim

    local = [k for k in sim.SCENARIOS if k == "oresund"]
    if not local:
        pytest.skip("로컬 시나리오가 없는 체크아웃")
    with pytest.raises(tasks.ValidationError) as e:
        tasks.validate_simulate({"scenario": "oresund"})
    assert e.value.code == "scenario_not_allowed"


def test_validate_job_counts_runs_and_enforces_limit():
    cfg = {"name": "t", "scenarios": ["headon"], "spoof_types": ["drift", "none"], "rates": [1.5],
           "seeds": {"start": 1, "count": 5}, "avoidance": [True], "detector": [False, True]}
    p, runs = tasks.validate_job("experiment", cfg, max_runs=1000)
    assert runs == 4 * 5          # (drift, none) × 탐지기 OFF/ON × 시드 5
    with pytest.raises(tasks.ValidationError) as e:
        tasks.validate_job("experiment", cfg, max_runs=10)
    assert e.value.code == "too_many_runs"
    with pytest.raises(tasks.ValidationError, match="kind"):
        tasks.validate_job("rm -rf", {})


def test_validate_calibrate_regions():
    p, runs = tasks.validate_job("calibrate", {"seeds": 20, "validation_seeds": 20}, max_runs=10 ** 6)
    assert p["regions"] == ["nyc", "sf"] and p["region_seeds"] == 2000 and runs == 5 * 20 + 2 * 2000 + 7 * 20
    p, runs = tasks.validate_job("calibrate", {"seeds": 20, "validation_seeds": 20, "region_seeds": 20},
                                 max_runs=10 ** 6)
    assert runs == 7 * 40
    with pytest.raises(tasks.ValidationError):
        tasks.validate_job("calibrate", {"region_seeds": 4001}, max_runs=10 ** 6)
    p, runs = tasks.validate_job("calibrate", {"seeds": 20, "validation_seeds": 20, "regions": []}, max_runs=10 ** 6)
    assert p["regions"] == [] and runs == 5 * 40
    with pytest.raises(tasks.ValidationError, match="실제 해역"):
        tasks.validate_job("calibrate", {"regions": ["headon"]}, max_runs=10 ** 6)
    with pytest.raises(tasks.ValidationError):
        tasks.validate_job("calibrate", {"regions": "sf"}, max_runs=10 ** 6)


# ---------------------------------------------------------------- 신원(Portal 헤더)

@pytest.fixture
def base_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("SPOOFGUARD_DB_PASSWORD_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("SPOOFGUARD_IDENTITY_PROOF_FILE", "")
    monkeypatch.delenv("SPOOFGUARD_DEV_USER", raising=False)
    monkeypatch.setenv("SPOOFGUARD_STORE", str(tmp_path))
    return settings_mod.load()


def _client(settings):
    from spoofguard.api.app import create_app

    # with 없이 쓰면 lifespan(DB 연결)을 돌리지 않는다. 미들웨어가 거절하는 경로만 본다.
    return TestClient(create_app(settings), raise_server_exceptions=False)


def test_api_requires_portal_user(base_settings):
    c = _client(base_settings)
    r = c.get("/api/meta")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"
    with pytest.raises(WebSocketDisconnect) as e:
        with c.websocket_connect("/ws/jobs/x"):
            pass
    assert e.value.code == 4401
    with pytest.raises(WebSocketDisconnect) as e:
        with c.websocket_connect("/ws/realtime"):
            pass
    assert e.value.code == 4401


def test_realtime_owns_one_detector_per_connection(base_settings):
    c = _client(dataclasses.replace(base_settings, dev_user="local"))
    with c.websocket_connect("/ws/realtime") as a, c.websocket_connect("/ws/realtime") as b:
        a.send_json({"t": 0, "gps": {"x": 0, "y": 0}, "gyro": 0, "speed": 6})
        b.send_json({"t": 0, "gps": {"lat": 35, "lon": 129}})
        a.send_json({"t": 11, "gps": {"x": 100, "y": 66}})
        b.send_json({"t": 11, "gps": {"lat": 35, "lon": 129}})
        assert a.receive_json()["t"] == b.receive_json()["t"] == 0
        alarm = a.receive_json()
        assert alarm["alarm"] and alarm["alarmT"] == 11 and alarm["est"] == {"x": 0, "y": 66}
        assert b.receive_json() == {"t": 11, "steps": 11, "est": {"x": 0, "y": 0}, "score": 0,
                                    "alarm": False, "alarmT": None}
    with c.websocket_connect("/ws/realtime") as fresh:
        fresh.send_json({"t": 0, "gps": {"x": 700, "y": 20}})
        assert fresh.receive_json() == {"t": 0, "steps": 1, "est": {"x": 700, "y": 20}, "score": 0,
                                        "alarm": False, "alarmT": None}


def test_realtime_refreshes_cached_thresholds_only_when_connecting(base_settings, monkeypatch):
    """다른 서버가 활성값을 바꿔도 새 연결은 즉시 새 값을 읽고, 기존 연결은 유지한다."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from spoofguard import detectors
    from spoofguard.api import app

    c = _client(dataclasses.replace(base_settings, dev_user="local"))
    state = c.app.app.state.st
    initial = detectors.PARAMS["fused"]["threshold"]
    # 시간을 고정해 5초 캐시가 만료되지 않게 하고, 실제 active_versions의 DB 조회만 대신한다.
    monkeypatch.setattr(app, "time", SimpleNamespace(monotonic=lambda: 1.0))
    pool = MagicMock()
    conn = pool.connection.return_value.__aenter__.return_value
    monkeypatch.setattr(state, "pool", pool)

    def version(pid, threshold):
        return {"pid": pid, "psha": str(pid), "pbody": {"fused": {"threshold": threshold}},
                "mid": None, "msha": None, "mweights": None}

    conn.execute.return_value.fetchone.return_value = version(1, 34.37)
    with c.websocket_connect("/ws/realtime") as a:
        a.send_json({"t": 0, "gps": {"x": 0, "y": 0}})
        assert a.receive_json()["score"] == 0
        conn.execute.return_value.fetchone.return_value = version(2, 10)
        assert asyncio.run(state.active_versions())["param_set_id"] == 1
        with c.websocket_connect("/ws/realtime") as b:
            b.send_json({"t": 0, "gps": {"x": 0, "y": 0}})
            assert b.receive_json()["score"] == 0
            for ws, score in ((a, 10 / 34.37), (b, 1.0)):
                ws.send_json({"t": 1, "gps": {"x": 10, "y": 0}})
                assert ws.receive_json()["score"] == score
    assert conn.execute.await_count == 2
    assert detectors.PARAMS["fused"]["threshold"] == initial


def test_realtime_errors_are_korean_and_do_not_break_stream(base_settings):
    c = _client(dataclasses.replace(base_settings, dev_user="local"))
    with c.websocket_connect("/ws/realtime") as ws:
        ws.send_json({"t": 0, "gps": {"x": 10, "y": 20}, "gyro": 0, "speed": 2})
        assert ws.receive_json()["est"] == {"x": 10, "y": 20}
        for body, code in [
            ("{", "invalid_json"), (b"{}", "invalid_json"), ("[" * 10000, "invalid_json"),
            ("한" * 22000, "too_large"), ("[]", "invalid"), ('{"t":1,"speed":NaN}', "invalid"),
            ('{"t":1,"gyro":1e999}', "invalid"), ('{"t":0}', "invalid"), ('{"t":999999}', "invalid"),
            ('{"t":1,"gps":{"x":1,"y":null}}', "invalid"), ('{"t":1,"gyro":90,"speed":-1}', "invalid"),
        ]:
            if isinstance(body, bytes):
                ws.send_bytes(body)
            else:
                ws.send_text(body)
            reply = ws.receive_json()
            json.dumps(reply, allow_nan=False)
            assert reply["error"]["code"] == code and re.search("[가-힣]", reply["error"]["message"])
        ws.send_json({"t": 1})
        assert ws.receive_json() == {"t": 1, "steps": 1, "est": {"x": 10, "y": 22}, "score": 0,
                                     "alarm": False, "alarmT": None}


def test_ws_still_only_relays_logs(base_settings):
    c = _client(dataclasses.replace(base_settings, dev_user="local", relay_file=None))
    with c.websocket_connect("/ws") as ws:
        assert ws.receive_json()["mode"] == "follow"
        assert "중계할 파일" in ws.receive_json()["message"]
        ws.send_json({"t": 0})
        assert "파일 중계만" in ws.receive_json()["message"]


def test_api_rejects_wrong_proof_and_ignores_dev_user(base_settings):
    s = dataclasses.replace(base_settings, proof="p" * 32, dev_user="local")
    c = _client(s)
    assert c.get("/api/meta").status_code == 401                                      # dev_user는 proof가 있으면 무시
    assert c.get("/api/meta", headers={"X-Portal-User": "lee"}).status_code == 401     # proof 없음
    assert c.get("/api/meta", headers={"X-Portal-User": "lee", "X-Portal-Proof": "q" * 32}).status_code == 401


def test_public_mode_ignores_portal_headers(base_settings):
    """공개 모드에서는 손님이 X-Portal-User·X-Portal-Proof를 꾸며도 모두 같은 subject다."""
    from spoofguard.api.app import IdentityMiddleware

    mw = IdentityMiddleware(None, dataclasses.replace(base_settings, public_user="guest"))
    for headers in ([], [(b"x-portal-user", b"lee")], [(b"x-portal-user", b"lee"), (b"x-portal-proof", b"p" * 32)]):
        assert mw.subject({"type": "http", "path": "/api/meta", "headers": headers}) == "guest"


def test_public_mode_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("SPOOFGUARD_IDENTITY_PROOF_FILE", "")
    monkeypatch.setenv("SPOOFGUARD_PUBLIC_USER", " guest ")
    assert settings_mod.load().public_user == "guest"
    monkeypatch.setenv("SPOOFGUARD_PUBLIC_USER", "two words")
    with pytest.raises(settings_mod.SettingsError):
        settings_mod.load()
    f = tmp_path / "proof"
    f.write_text("x" * 40)
    monkeypatch.setenv("SPOOFGUARD_IDENTITY_PROOF_FILE", str(f))
    monkeypatch.setenv("SPOOFGUARD_PUBLIC_USER", "guest")
    with pytest.raises(settings_mod.SettingsError, match="함께 쓸 수 없습니다"):
        settings_mod.load()


def test_proof_file_must_be_long_enough(monkeypatch, tmp_path):
    f = tmp_path / "proof"
    f.write_text("short")
    monkeypatch.setenv("SPOOFGUARD_IDENTITY_PROOF_FILE", str(f))
    with pytest.raises(settings_mod.SettingsError):
        settings_mod.load()
    f.write_text("x" * 40 + "\n")
    assert settings_mod.load().proof == "x" * 40


# ---------------------------------------------------------------- 세 조건 통계

def _run(i, seed, spoof, det, collided, *, detected=None, delay=None, fa=None, thr=None):
    return {"id": i, "scenario": "headon", "spoof_type": spoof, "rate": None if spoof == "none" else 1.5,
            "avoidance": True, "threshold": thr, "seed": seed, "detector": det, "collided": collided,
            "near_miss": collided, "min_range": 10.0 if collided else 200.0, "detected": detected,
            "detect_delay": delay, "false_alarm": fa}


def _three_condition_runs():
    runs, i = [], 0
    c1 = [False, False, False, False]
    c2 = [True, True, False, True]
    c3 = [False, True, False, False]
    det = [True, True, False, True]
    delay = [10.0, 20.0, None, 30.0]
    fa = [False, False, True, False]
    for k, seed in enumerate(range(1, 5)):
        runs.append(_run(i := i + 1, seed, "none", False, c1[k]))
        runs.append(_run(i := i + 1, seed, "none", True, False, fa=fa[k], thr=50.0))
        runs.append(_run(i := i + 1, seed, "drift", False, c2[k]))
        runs.append(_run(i := i + 1, seed, "drift", True, c3[k], detected=det[k], delay=delay[k], thr=50.0))
    return runs


def test_three_conditions_pairs_by_seed():
    rows = stats.three_conditions(_three_condition_runs())
    assert len(rows) == 1
    r = rows[0]
    assert (r["scenario"], r["spoofType"], r["rate"], r["threshold"], r["seeds"]) == ("headon", "drift", 1.5, 50.0, 4)
    assert r["collision"]["none"]["rate"] == 0.0
    assert r["collision"]["spoofOff"]["rate"] == 0.75
    assert r["collision"]["spoofOn"]["rate"] == 0.25
    assert r["spoofEffect"] == 0.75        # ② − ①
    assert r["defenseEffect"] == 0.5       # ② − ③
    assert r["pairDefense"]["onlyA"] == 2 and r["pairDefense"]["onlyB"] == 0
    assert r["pairSpoof"]["onlyA"] == 3 and r["pairSpoof"]["onlyB"] == 0
    assert r["detection"]["k"] == 3 and r["detection"]["n"] == 4
    assert r["detectDelayMedian"] == 20.0
    assert r["falseAlarm"]["k"] == 1 and r["falseAlarm"]["n"] == 4
    # 재생할 대표 실행: 충돌한 실행 중 첫 시드
    assert r["exampleRuns"]["spoofOff"] == 3      # 시드 1의 조건 ② 실행 id
    assert r["exampleRuns"]["spoofOn"] == 8       # 시드 2의 조건 ③ 실행 id(시드 1은 충돌 안 함)


def test_three_conditions_without_detector_on():
    runs = [r for r in _three_condition_runs() if not r["detector"]]
    rows = stats.three_conditions(runs)
    assert len(rows) == 1
    assert rows[0]["collision"]["spoofOn"] is None and rows[0]["defenseEffect"] is None
    assert rows[0]["spoofEffect"] == 0.75


def test_compare_detectors_picks_threshold_per_scenario():
    """해역별 보정값 실험은 시나리오마다 임계값이 달라도 모든 시나리오를 짝지어 비교한다."""
    a = _three_condition_runs()
    a += [dict(r, id=r["id"] + 100, scenario="nyc", threshold=None if r["threshold"] is None else 60.0) for r in a]
    res = stats.compare_detectors(a, [dict(r) for r in a])
    assert res["pairs"] == 16
    assert res["thresholdA"] is None and res["thresholdsA"] == {"headon": 50.0, "nyc": 60.0}
    assert {r["scenario"] for r in res["rows"]} == {"headon", "nyc"}


def test_compare_detectors_pairs_and_holm():
    a = _three_condition_runs()
    b = [dict(r) for r in a]
    for r in b:
        if r["detector"] and r["spoof_type"] == "drift":
            r["detected"] = True
    res = stats.compare_detectors(a, b)
    assert res["pairs"] == 8 and res["thresholdA"] == 50.0
    drift = next(r for r in res["rows"] if r["spoofType"] == "drift")
    assert drift["measure"] == "detected"
    assert drift["a"]["k"] == 3 and drift["b"]["k"] == 4
    assert drift["mcnemar"]["onlyB"] == 1 and "pHolm" in drift["mcnemar"]
    none = next(r for r in res["rows"] if r["spoofType"] == "none")
    assert none["measure"] == "false_alarm"
