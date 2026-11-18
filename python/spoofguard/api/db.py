"""PostgreSQL 공용 함수(동기 psycopg 3). api는 시작할 때, worker는 작업마다 쓴다.

스키마는 migrations/NNN_*.sql을 이름 순서로 한 번씩 적용한다. 여러 프로세스가 동시에 떠도 advisory lock으로 하나만 적용한다.
"""
from __future__ import annotations

import json
import os
import time

import psycopg
from psycopg.rows import dict_row

from .versions import PKG_DIR, sha256_obj

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")
MIGRATION_LOCK = 0x5370_6f6f   # advisory lock 번호(아무 값이나 고정)
CHANNEL = "job_progress"


def connect(dsn, *, autocommit=False, retries=30, delay=1.0):
    """DB가 늦게 떠도 기다린다(compose depends_on healthy와 함께 쓴다)."""
    last = None
    for _ in range(max(1, retries)):
        try:
            return psycopg.connect(dsn, autocommit=autocommit, row_factory=dict_row)
        except psycopg.OperationalError as e:
            last = e
            time.sleep(delay)
    raise last


def migrate(conn) -> list[str]:
    """적용하지 않은 마이그레이션을 적용하고 그 이름 목록을 돌려준다."""
    applied_now = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                            version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
        done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
        for name in sorted(os.listdir(MIGRATIONS_DIR)):
            if not name.endswith(".sql") or name in done:
                continue
            with open(os.path.join(MIGRATIONS_DIR, name), encoding="utf-8") as fh:
                conn.execute(fh.read())
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (name,))
            applied_now.append(name)
    return applied_now


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def seed_versions(conn) -> dict:
    """패키지에 든 detector_params.json·ml_model.json을 param_sets·models에 넣는다.

    활성 버전이 없거나, 활성 버전이 예전 패키지 파일이면(사람이 다른 버전을 고르지 않았으면) 새 패키지 파일을 활성으로 바꾼다.
    """
    out = {}
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK + 1,))
        params = _read_json(os.path.join(PKG_DIR, "detector_params.json"))
        if params is not None:
            out["params"] = _seed_one(conn, "param_sets", "body", params, "package", extra={})
        model = _read_json(os.path.join(PKG_DIR, "ml_model.json"))
        if model is not None:
            out["model"] = _seed_one(conn, "models", "weights", model, "package",
                                     extra={"kind": model.get("type", "logistic"), "metrics": json.dumps(model.get("cv"))})
    return out


def _seed_one(conn, table, col, body, source, extra):
    sha = sha256_obj(body)
    row = conn.execute(f"SELECT id FROM {table} WHERE sha256 = %s", (sha,)).fetchone()
    if row is None:
        cols = ["sha256", col, "source"] + list(extra)
        vals = [sha, json.dumps(body), source] + list(extra.values())
        row = conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                           f"RETURNING id", vals).fetchone()
    new_id = row["id"]
    active = conn.execute(f"SELECT id, source FROM {table} WHERE active").fetchone()
    if active is None or (active["source"] == "package" and active["id"] != new_id):
        conn.execute(f"UPDATE {table} SET active = false WHERE active")
        conn.execute(f"UPDATE {table} SET active = true WHERE id = %s", (new_id,))
    return new_id


def active_ids(conn):
    p = conn.execute("SELECT id FROM param_sets WHERE active").fetchone()
    m = conn.execute("SELECT id FROM models WHERE active").fetchone()
    return (p["id"] if p else None), (m["id"] if m else None)


def version_shas(conn, param_set_id, model_id):
    ps = conn.execute("SELECT sha256 FROM param_sets WHERE id = %s", (param_set_id,)).fetchone() if param_set_id else None
    md = conn.execute("SELECT sha256 FROM models WHERE id = %s", (model_id,)).fetchone() if model_id else None
    return (ps["sha256"] if ps else None), (md["sha256"] if md else None)


def version_bodies(conn, param_set_id, model_id) -> dict:
    """compute.apply_versions에 넘길 모양."""
    out = {"params": None, "model": None}
    if param_set_id:
        r = conn.execute("SELECT sha256, body FROM param_sets WHERE id = %s", (param_set_id,)).fetchone()
        if r:
            out["params"] = {"sha256": r["sha256"], "body": r["body"]}
    if model_id:
        r = conn.execute("SELECT sha256, weights FROM models WHERE id = %s", (model_id,)).fetchone()
        if r:
            out["model"] = {"sha256": r["sha256"], "weights": r["weights"]}
    return out


def put_cache(conn, key, kind, params, code_version, path, nbytes):
    conn.execute(
        """INSERT INTO sim_cache (cache_key, kind, params, code_version, path, bytes)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (cache_key) DO UPDATE SET path = EXCLUDED.path, bytes = EXCLUDED.bytes, last_hit_at = now()""",
        (key, kind, json.dumps(params), code_version, path, nbytes))


def notify(conn, job_id, status, progress, message):
    payload = json.dumps({"id": str(job_id), "status": status, "progress": round(float(progress), 4),
                          "message": (message or "")[:500]}, ensure_ascii=False)
    conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, payload))


# ---------------------------------------------------------------- 작업 큐 (worker)

def claim_job(conn, worker):
    """대기 중인 작업 하나를 집어 running으로 바꾼다. 여러 worker가 같은 작업을 집지 않는다(SKIP LOCKED)."""
    with conn.transaction():
        row = conn.execute(
            """UPDATE jobs SET status = 'running', attempts = attempts + 1, worker = %s, started_at = now(),
                      heartbeat_at = now(), message = '시작', progress = 0
               WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at
                           FOR UPDATE SKIP LOCKED LIMIT 1)
               RETURNING *""", (worker,)).fetchone()
        if row:
            notify(conn, row["id"], "running", 0, "시작")
    return row


def reclaim_stale(conn, stale_s, max_attempts):
    """heartbeat가 끊긴 running 작업을 대기열로 되돌린다. 이미 max_attempts번 돌았으면 failed."""
    with conn.transaction():
        rows = conn.execute(
            """UPDATE jobs SET
                   status = CASE WHEN attempts >= %s THEN 'failed' ELSE 'queued' END,
                   message = CASE WHEN attempts >= %s THEN 'worker가 응답하지 않아 멈췄습니다'
                                  ELSE 'worker가 응답하지 않아 다시 대기열에 넣었습니다' END,
                   error = CASE WHEN attempts >= %s THEN '{"code": "worker_lost", "message": "worker가 응답하지 않아 멈췄습니다"}'::jsonb
                                ELSE error END,
                   finished_at = CASE WHEN attempts >= %s THEN now() ELSE NULL END,
                   worker = NULL
               WHERE status = 'running' AND heartbeat_at < now() - make_interval(secs => %s)
               RETURNING id, status, message""",
            (max_attempts, max_attempts, max_attempts, max_attempts, stale_s)).fetchall()
        for r in rows:
            notify(conn, r["id"], r["status"], 0, r["message"])
    return rows


def requeue(conn, job_id, message):
    with conn.transaction():
        conn.execute("""UPDATE jobs SET status = 'queued', worker = NULL, message = %s,
                               attempts = GREATEST(attempts - 1, 0)
                        WHERE id = %s AND status = 'running'""", (message, job_id))
        notify(conn, job_id, "queued", 0, message)


def heartbeat(conn, job_id, progress=None, message=None):
    """heartbeat를 갱신하고 (취소 요청 여부, 아직 내 작업인지)를 돌려준다."""
    with conn.transaction():
        if progress is None:
            row = conn.execute("""UPDATE jobs SET heartbeat_at = now() WHERE id = %s AND status = 'running'
                                  RETURNING cancel_requested""", (job_id,)).fetchone()
        else:
            row = conn.execute("""UPDATE jobs SET heartbeat_at = now(), progress = %s, message = %s
                                  WHERE id = %s AND status = 'running' RETURNING cancel_requested""",
                               (progress, message, job_id)).fetchone()
            if row:
                notify(conn, job_id, "running", progress, message)
    if row is None:
        return False, False
    return bool(row["cancel_requested"]), True


def finish(conn, job_id, status, *, result=None, error=None, message=None):
    conn.execute(
        """UPDATE jobs SET status = %s, result = %s, error = %s, message = %s, finished_at = now(),
                  progress = CASE WHEN %s = 'done' THEN 1 ELSE progress END
           WHERE id = %s""",
        (status, json.dumps(result) if result is not None else None, json.dumps(error) if error else None,
         message, status, job_id))
    notify(conn, job_id, status, 1 if status == "done" else 0, message)
