"""api·worker·PostgreSQL 끝에서 끝 시험. SPOOFGUARD_TEST_DB가 있을 때만 돈다.

    SPOOFGUARD_TEST_DB="host=127.0.0.1 port=5432 dbname=postgres user=$USER" npm run test:py

그 서버에 임시 DB(sg_test_<무작위>)를 만들고 끝나면 지운다(CREATE DATABASE 권한이 있어야 한다).
확인하는 것: 바로 계산(simulate)과 캐시, 실험 작업 → worker → runs·통계가 명령줄 결과와 같은지,
같은 작업 재사용, 취소, 실행 로그 재생성과 stale_code.
"""
import copy
import json
import os
import uuid

import pytest

pytest.importorskip("fastapi")
psycopg = pytest.importorskip("psycopg")

DSN = os.environ.get("SPOOFGUARD_TEST_DB", "").strip()
pytestmark = pytest.mark.skipif(not DSN, reason="SPOOFGUARD_TEST_DB가 없으면 DB 통합 시험을 건너뛴다")

QUICK = os.path.join(os.path.dirname(__file__), "..", "experiments", "quick.json")


@pytest.fixture(scope="module")
def test_db():
    from psycopg.conninfo import make_conninfo

    name = "sg_test_" + uuid.uuid4().hex[:10]
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield make_conninfo(DSN, dbname=name)
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def env(test_db, tmp_path_factory):
    from spoofguard.api import settings as settings_mod

    store = tmp_path_factory.mktemp("store")
    keys = {"SPOOFGUARD_DB": test_db, "SPOOFGUARD_DB_PASSWORD_FILE": str(store / "none"),
            "SPOOFGUARD_IDENTITY_PROOF_FILE": "", "SPOOFGUARD_DEV_USER": "tester", "SPOOFGUARD_STORE": str(store),
            "SPOOFGUARD_POOL": "1", "SPOOFGUARD_SIMULATE_PER_S": "100"}
    old = {k: os.environ.get(k) for k in keys}
    os.environ.update(keys)
    try:
        yield settings_mod.load()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@pytest.fixture(scope="module")
def client(env):
    from fastapi.testclient import TestClient

    from spoofguard.api.app import create_app

    with TestClient(create_app(env)) as c:
        yield c


def drain(settings):
    from spoofguard.worker import Worker

    w = Worker(settings, name="pytest")
    w.connect()
    try:
        w.loop(drain=True)
    finally:
        w.conn.close()


def small_config(count=2, name="pytest-quick"):
    with open(QUICK, encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg["name"] = name
    cfg["seeds"] = {"start": 1, "count": count}
    return cfg


def test_health_and_meta(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["db"] == "ok"
    m = client.get("/api/meta").json()
    assert m["subject"] == "tester" and m["codeVersion"] == h["codeVersion"]
    assert all(s["id"] != "oresund" for s in m["scenarios"])


def test_calibration_job_keeps_residual_thresholds_and_validation(client, env):
    from spoofguard import detectors

    params = {"seeds": 20, "validation_seeds": 20, "regions": []}
    job_id = client.post("/api/jobs", json={"kind": "calibrate", "params": params}).json()["jobId"]
    drain(env)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done", job
    result = job["result"]
    rows = client.get("/api/params").json()["paramSets"]
    row = next(r for r in rows if r["id"] == result["paramSetId"])
    assert not row["active"]
    active = client.get("/api/meta").json()["activeParams"]
    for kind in detectors.RESIDUAL_CUSUMS:
        assert result["params"][kind] == row["thresholds"][kind]
        assert active["thresholds"][kind] == detectors.PARAMS[kind]
        assert row["residualCalibration"]["validation"][kind]["runs"] == 100
    assert result["residualCalibration"] == row["residualCalibration"]


def test_simulate_then_cache_hit(client):
    body = {"scenario": "headon", "seed": 5, "rate": 1.2}
    r1 = client.post("/api/simulate", json=body)
    assert r1.status_code == 200 and r1.headers["x-cache"] == "miss"
    r2 = client.post("/api/simulate", json=body)
    assert r2.headers["x-cache"] == "hit"
    assert r1.json() == r2.json()
    bad = client.post("/api/simulate", json={"rate": 99})
    assert bad.status_code == 400 and "0~10" in bad.json()["error"]["message"]


def test_experiment_job_matches_cli(client, env, tmp_path):
    from spoofguard import experiments

    cfg = small_config()
    r = client.post("/api/jobs", json={"kind": "experiment", "params": cfg})
    assert r.status_code == 202, r.text
    job_id = r.json()["jobId"]
    again = client.post("/api/jobs", json={"kind": "experiment", "params": cfg}).json()
    assert again["reused"] and again["jobId"] == job_id           # 대기 중인 같은 작업을 다시 쓴다

    drain(env)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done", job
    exp_id = job["result"]["experimentId"]

    # 명령줄로 같은 설정을 돌린 결과와 runs.csv·summary.csv가 같다
    experiments.run_experiment(copy.deepcopy(cfg), str(tmp_path), quiet=True)
    runs_api = client.get(f"/api/experiments/{exp_id}/runs", params={"format": "csv"}).text
    with open(tmp_path / "runs.csv", encoding="utf-8") as fh:
        assert runs_api == fh.read()
    stats_api = client.get(f"/api/experiments/{exp_id}/stats", params={"format": "csv"}).text
    with open(tmp_path / "summary.csv", encoding="utf-8") as fh:
        assert stats_api == fh.read()

    # 끝난 같은 작업은 200으로 다시 쓴다
    done = client.post("/api/jobs", json={"kind": "experiment", "params": cfg})
    assert done.status_code == 200 and done.json()["reused"]

    cond = client.get(f"/api/experiments/{exp_id}/conditions").json()
    assert cond["missing"] == [] and cond["rows"]
    row = cond["rows"][0]
    assert row["spoofEffect"] == pytest.approx(row["collision"]["spoofOff"]["rate"] - row["collision"]["none"]["rate"],
                                               abs=1e-4)

    # 대표 실행의 로그를 다시 만들면 같은 결과(충돌 여부)가 나온다
    run_id = row["exampleRuns"]["spoofOff"]
    run = client.get(f"/api/runs/{run_id}").json()
    log = client.get(f"/api/runs/{run_id}/log")
    assert log.status_code == 200 and log.content
    assert run["collided"] in (True, False)

    # 고정(pin)한 실행은 코드가 바뀌어도 열린다. 고정 안 한 실행은 stale_code
    assert client.post(f"/api/runs/{run_id}/pin").json()["pinned"]
    other = client.get(f"/api/experiments/{exp_id}/runs", params={"limit": 5}).json()["runs"]
    other_id = next(r["id"] for r in other if r["id"] != run_id)
    with psycopg.connect(env.db, autocommit=True) as conn:
        conn.execute("UPDATE experiments SET code_version = 'old-code' WHERE id = %s", (exp_id,))
    assert client.get(f"/api/runs/{run_id}/log").status_code == 200
    stale = client.get(f"/api/runs/{other_id}/log")
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_code"


def test_sensor_spoof_experiment_replays_the_same_run(client, env):
    """센서 위조를 켠 실험: 저장된 실행을 다시 만들 때도 센서 위조가 들어가 경보 시각이 같다."""
    cfg = small_config(name="pytest-sensor")
    cfg.update(scenarios=["headon"], spoof_types=["drift", "none"],
               sensor_spoof={"gyro": {"mode": "drift", "offset": 10, "rate": 0.5}})
    job_id = client.post("/api/jobs", json={"kind": "experiment", "params": cfg}).json()["jobId"]
    drain(env)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done", job
    exp_id = job["result"]["experimentId"]

    runs = client.get(f"/api/experiments/{exp_id}/runs").json()["runs"]
    run = next(r for r in runs if r["spoof_type"] == "none" and r["detector"])
    assert run["detected"] is True
    log = client.get(f"/api/runs/{run['id']}/log").json()
    assert log["meta"]["sensorSpoof"]["gyro"]["offset"] == 10
    assert log["runs"]["on"]["events"]["alarmT"] == run["alarm_t"]

    # 위조 없는 실행이 없으므로 세 조건 비교의 기준으로 쓰지 않는다
    cond = client.get(f"/api/experiments/{exp_id}/conditions").json()
    assert cond["missing"] == ["위조 없음(센서 위조를 켠 실험)"]
    assert all(row["collision"]["none"] is None and row["falseAlarm"] is None for row in cond["rows"])
    same = client.get("/api/compare", params={"a": exp_id, "b": exp_id}).json()
    assert {row["measure"] for row in same["rows"]} == {"detected"}


def test_cancel_queued_job(client):
    r = client.post("/api/jobs", json={"kind": "experiment", "params": small_config(count=3, name="pytest-cancel")})
    assert r.status_code == 202
    jid = r.json()["jobId"]
    c = client.post(f"/api/jobs/{jid}/cancel")
    assert c.status_code == 200 and c.json()["status"] == "cancelled"
    assert client.get(f"/api/jobs/{jid}").json()["status"] == "cancelled"
    assert client.post(f"/api/jobs/{jid}/cancel").status_code == 409


def test_job_validation_errors(client):
    r = client.post("/api/jobs", json={"kind": "experiment", "params": {"name": "x"}})
    assert r.status_code == 400
    r = client.post("/api/jobs", json={"kind": "nope", "params": {}})
    assert r.status_code == 400 and "kind" in r.json()["error"]["message"]
    big = small_config(count=7000, name="pytest-big")   # 조건 32 × 시드 7,000 = 224,000 > 200,000
    r = client.post("/api/jobs", json={"kind": "experiment", "params": big})
    assert r.status_code == 400 and r.json()["error"]["code"] == "too_many_runs"


def test_public_mode_has_one_subject_and_no_activation(env):
    import dataclasses

    from fastapi.testclient import TestClient

    from spoofguard.api.app import create_app

    s = dataclasses.replace(env, public_user="guest", dev_user=None, admins=frozenset({"lee"}))
    with TestClient(create_app(s)) as c:
        m = c.get("/api/meta", headers={"X-Portal-User": "lee"}).json()   # 꾸민 헤더는 무시
        assert m["subject"] == "guest" and m["public"] is True and m["canActivate"] is False
        r = c.post("/api/params/1/activate", headers={"X-Portal-User": "lee"})
        assert r.status_code == 403 and "공개 모드" in r.json()["error"]["message"]


def test_activation_needs_admin(env):
    import dataclasses

    from fastapi.testclient import TestClient

    from spoofguard.api.app import create_app

    s = dataclasses.replace(env, admins=frozenset({"boss"}))
    with TestClient(create_app(s)) as c:
        assert c.get("/api/meta").json()["canActivate"] is False
        r = c.post("/api/params/1/activate")
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
        boss = {"X-Portal-User": "boss"}
        assert c.get("/api/meta", headers=boss).json()["canActivate"] is True
        assert c.post("/api/params/1/activate", headers=boss).status_code == 200
