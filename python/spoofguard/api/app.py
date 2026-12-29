"""FastAPI 앱 (docs/design-3tier.md 4장 API 계약).

모든 응답은 JSON이고 오류는 { "error": { "code", "message" } }다. message는 화면에 그대로 보여 줄 한국어다.
/api·/ws 요청은 Portal이 붙여 주는 X-Portal-User(서명 링크의 subject)가 있어야 받는다(8장 "사용자 구분").
공개 모드(SPOOFGUARD_PUBLIC_USER)에서는 로그인 없이 모든 요청을 그 subject 하나로 받는다.
"""
from __future__ import annotations

import asyncio
import contextlib
import csv
import datetime
import gzip
import hmac
import io
import json
import multiprocessing
import os
import time
import uuid
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import psycopg
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import compute, stats, tasks
from . import db as dbsync
from .settings import Settings
from .versions import cache_key, code_version, git_commit

TERMINAL = ("done", "failed", "cancelled")
SUBJECT_MAX = 64
JOB_LIST_COLUMNS = ("id, kind, params, status, progress, message, subject, runs_estimate, attempts, cancel_requested, "
                    "error, result, code_version, param_set_id, model_id, created_at, started_at, finished_at")


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers


def error_body(code, message):
    return {"error": {"code": code, "message": message}}


def error_response(status, code, message, headers=None):
    return JSONResponse(error_body(code, message), status_code=status, headers=headers)


def log(event, **fields):
    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "svc": "api",
           "event": event, **fields}
    print(json.dumps(rec, ensure_ascii=False, default=str), flush=True)


def _iso(v):
    return v.isoformat(timespec="seconds") if isinstance(v, datetime.datetime) else v


# ---------------------------------------------------------------- 사용자 구분 (Portal 헤더)

class IdentityMiddleware:
    """/api·/ws는 X-Portal-User가 있어야 받는다. proof가 설정돼 있으면 X-Portal-Proof도 같아야 한다.

    헤더가 없을 때 익명으로 받지 않는다: 클라이언트가 Connection 헤더로 Portal의 헤더를 지우게 해서 한도를 피할 수 있기 때문이다.
    SPOOFGUARD_DEV_USER는 Portal 없이 로컬에서 띄울 때만 쓴다(proof가 있으면 무시).
    공개 모드(SPOOFGUARD_PUBLIC_USER)에서는 헤더를 보지 않고 모두 그 subject다. 손님이 X-Portal-User를 꾸며
    관리자가 되거나 사람마다 정한 한도를 이름을 바꿔 가며 피하지 못하게, 한도도 방문자 전체가 함께 쓴다.
    """

    def __init__(self, app, settings: Settings):
        self.app = app
        self.s = settings

    @staticmethod
    def guarded(path):
        return path == "/api" or path.startswith("/api/") or path == "/ws" or path.startswith("/ws/")

    def subject(self, scope):
        if self.s.public_user:
            return self.s.public_user
        headers = {}
        for k, v in scope.get("headers", []):
            headers[k.decode("latin-1").lower()] = v.decode("latin-1")
        if self.s.proof is not None:
            got = headers.get("x-portal-proof", "")
            if not hmac.compare_digest(got.encode("utf-8"), self.s.proof.encode("utf-8")):
                return None
        user = headers.get("x-portal-user", "").strip()
        if not user and self.s.dev_user and self.s.proof is None:
            user = self.s.dev_user
        if not user or len(user) > SUBJECT_MAX or any(ord(c) < 33 for c in user):
            return None
        return user

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not self.guarded(scope["path"]):
            return await self.app(scope, receive, send)
        subject = self.subject(scope)
        if subject is None:
            if scope["type"] == "websocket":
                await receive()   # websocket.connect
                await send({"type": "websocket.close", "code": 4401})
                return
            resp = error_response(401, "unauthenticated", "Portal 인증 정보가 없습니다. 서명 링크로 접속하세요")
            return await resp(scope, receive, send)
        scope.setdefault("state", {})["subject"] = subject
        return await self.app(scope, receive, send)


# ---------------------------------------------------------------- 상태

class RateLimiter:
    """사람마다 초당 rate회(버스트 2배). 캐시에 없는 계산만 센다."""

    def __init__(self, rate):
        self.rate = max(0.01, float(rate))
        self.cap = max(2.0, self.rate * 2)
        self.buckets = {}

    def take(self, key):
        now = time.monotonic()
        tokens, last = self.buckets.get(key, (self.cap, now))
        tokens = min(self.cap, tokens + (now - last) * self.rate)
        if tokens < 1.0:
            self.buckets[key] = (tokens, now)
            return (1.0 - tokens) / self.rate
        self.buckets[key] = (tokens - 1.0, now)
        return 0.0


class State:
    def __init__(self, settings: Settings):
        self.s = settings
        self.code = code_version()
        self.pool: AsyncConnectionPool | None = None
        self.procs: ProcessPoolExecutor | None = None
        self.subs: dict[str, set[asyncio.Queue]] = {}
        self.listener: asyncio.Task | None = None
        self.limiter = RateLimiter(settings.simulate_per_s)
        self.inflight: dict[str, asyncio.Future] = {}
        self.versions_cache = (0.0, None)
        self.storage_cache = (0.0, None)

    def new_procs(self):
        ctx = multiprocessing.get_context("spawn")
        self.procs = ProcessPoolExecutor(max_workers=max(1, self.s.pool_size), mp_context=ctx)
        for _ in range(max(1, self.s.pool_size)):
            self.procs.submit(compute.warm)

    async def run(self, fn, *args):
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(self.procs, fn, *args)
        except BrokenProcessPool:
            log("pool_broken")
            self.new_procs()
            raise ApiError(503, "compute_unavailable", "계산 프로세스가 멈춰 다시 띄웠습니다. 잠시 뒤 다시 시도하세요")

    async def active_versions(self, force=False):
        ts, v = self.versions_cache
        if not force and v is not None and time.monotonic() - ts < 5.0:
            return v
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT p.id AS pid, p.sha256 AS psha, p.body AS pbody, m.id AS mid, m.sha256 AS msha,
                          m.weights AS mweights
                   FROM (SELECT 1) x LEFT JOIN param_sets p ON p.active LEFT JOIN models m ON m.active""")
            r = await cur.fetchone()
        v = self._versions(r)
        self.versions_cache = (time.monotonic(), v)
        return v

    async def versions_for(self, pid, mid):
        if pid is None and mid is None:
            return await self.active_versions()
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT p.id AS pid, p.sha256 AS psha, p.body AS pbody, m.id AS mid, m.sha256 AS msha,
                          m.weights AS mweights
                   FROM (SELECT 1) x LEFT JOIN param_sets p ON p.id = %s LEFT JOIN models m ON m.id = %s""",
                (pid, mid))
            r = await cur.fetchone()
        return self._versions(r)

    @staticmethod
    def _versions(r):
        return {
            "param_set_id": r["pid"], "model_id": r["mid"], "params_sha": r["psha"], "model_sha": r["msha"],
            "payload": {"params": {"sha256": r["psha"], "body": r["pbody"]} if r["pid"] else None,
                        "model": {"sha256": r["msha"], "weights": r["mweights"]} if r["mid"] else None},
        }


# ---------------------------------------------------------------- 공용

async def read_json(request: Request, settings: Settings):
    body = await request.body()
    if len(body) > settings.max_body:
        raise ApiError(413, "too_large", f"요청 본문이 {settings.max_body // 1024} KB를 넘습니다")
    if not body.strip():
        return {}
    try:
        return json.loads(body)
    except ValueError:
        raise ApiError(400, "invalid_json", "요청 본문이 올바른 JSON이 아닙니다") from None


def _realtime_reply(session, text, max_body):
    if text is None:
        return error_body("invalid_json", "JSON 텍스트로 보내세요")
    if len(text.encode("utf-8")) > max_body:
        return error_body("too_large", f"메시지가 {max_body // 1024} KB를 넘습니다")
    try:
        sample = json.loads(text)
    except (ValueError, RecursionError):
        return error_body("invalid_json", "올바른 JSON이 아닙니다")
    try:
        return session.update(sample)
    except ValueError as exc:
        return error_body("invalid", str(exc))


def gz_response(request: Request, data: bytes, headers=None):
    h = dict(headers or {})
    h["Vary"] = "Accept-Encoding"
    h["Cache-Control"] = "no-store"
    if "gzip" in request.headers.get("accept-encoding", ""):
        h["Content-Encoding"] = "gzip"
        return Response(content=data, media_type="application/json", headers=h)
    return Response(content=gzip.decompress(data), media_type="application/json", headers=h)


def _uuid(v):
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise ApiError(404, "not_found", "그런 작업이 없습니다") from None


def job_view(r, full=False):
    out = {
        "id": str(r["id"]), "kind": r["kind"], "label": tasks.job_label(r["kind"], r["params"] or {}),
        "status": r["status"], "progress": round(float(r["progress"] or 0), 4), "message": r["message"],
        "subject": r["subject"], "runsEstimate": r["runs_estimate"], "attempts": r["attempts"],
        "cancelRequested": r["cancel_requested"], "error": r["error"],
        "createdAt": _iso(r["created_at"]), "startedAt": _iso(r["started_at"]), "finishedAt": _iso(r["finished_at"]),
    }
    res = r["result"] or None
    if full:
        out["params"] = r["params"]
        out["result"] = res
        out["codeVersion"] = r["code_version"]
        out["paramSetId"] = r["param_set_id"]
        out["modelId"] = r["model_id"]
    elif res:
        out["result"] = {k: res[k] for k in ("experimentId", "modelId", "paramSetId", "datasetId", "runs", "elapsedS",
                                              "files", "cacheKey") if k in res}
    return out


def job_message(r):
    msg = {"type": "job", "id": str(r["id"]), "status": r["status"], "progress": round(float(r["progress"] or 0), 4),
           "message": r["message"]}
    if r["status"] == "done":
        msg["result"] = r["result"]
    if r["status"] == "failed":
        msg["error"] = r["error"]
    return msg


RUN_FIELDS = ("id", "experiment_id", "run_id", "scenario", "spoof_type", "rate", "avoidance", "detector",
              "detector_type", "threshold", "seed", "collided", "collision_t", "collision_target", "min_range",
              "min_range_t", "min_range_target", "near_miss", "alarm_t", "detected", "false_alarm", "detect_delay",
              "max_xte", "colreg_violations", "first_violation_t", "avoid_active_s", "pinned", "frames_path")
RUN_SELECT = ", ".join(RUN_FIELDS)
RUN_SELECT_Q = ", ".join(f"runs.{c}" for c in RUN_FIELDS)


# ---------------------------------------------------------------- 앱

def create_app(settings: Settings) -> FastAPI:
    st = State(settings)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        def prepare():
            conn = dbsync.connect(settings.db, autocommit=True, retries=60)
            try:
                applied = dbsync.migrate(conn)
                seeded = dbsync.seed_versions(conn)
            finally:
                conn.close()
            return applied, seeded

        applied, seeded = await asyncio.to_thread(prepare)
        log("startup", code_version=st.code, git=git_commit(), migrations=applied, seeded=seeded,
            identity="proof" if settings.proof else ("dev:" + settings.dev_user if settings.dev_user else "header"))
        os.makedirs(os.path.join(settings.store, "frames"), exist_ok=True)
        st.pool = AsyncConnectionPool(settings.db, min_size=1, max_size=8, open=False,
                                      kwargs={"autocommit": True, "row_factory": dict_row})
        await st.pool.open(wait=True, timeout=60)
        st.new_procs()
        st.listener = asyncio.create_task(listen_loop(st))
        try:
            yield
        finally:
            st.listener.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await st.listener
            await st.pool.close()
            st.procs.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="SpoofGuard Sim API", version="3", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)
    app.state.st = st

    @app.exception_handler(ApiError)
    async def _api_error(request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(tasks.ValidationError)
    async def _validation(request, exc: tasks.ValidationError):
        return error_response(400, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _req_validation(request, exc):
        return error_response(400, "invalid", "요청 값이 올바르지 않습니다")

    @app.exception_handler(StarletteHTTPException)
    async def _http(request, exc):
        msg = {404: "그런 경로가 없습니다", 405: "허용하지 않는 메서드입니다"}.get(exc.status_code, str(exc.detail))
        return error_response(exc.status_code, "not_found" if exc.status_code == 404 else "http_error", msg)

    @app.exception_handler(Exception)
    async def _unhandled(request, exc):
        log("error", path=request.url.path, error=f"{type(exc).__name__}: {exc}")
        return error_response(500, "internal", "서버 오류가 났습니다")

    def subject_of(request) -> str:
        return request.scope.get("state", {}).get("subject") or "unknown"

    async def q_one(sql, args=()):
        async with st.pool.connection() as conn:
            cur = await conn.execute(sql, args)
            return await cur.fetchone()

    async def q_all(sql, args=()):
        async with st.pool.connection() as conn:
            cur = await conn.execute(sql, args)
            return await cur.fetchall()

    # ------------------------------------------------------------ 상태

    @app.get("/healthz")
    async def healthz():
        try:
            await q_one("SELECT 1 AS ok")
        except Exception as e:  # noqa: BLE001
            return error_response(503, "db_unavailable", f"DB에 연결할 수 없습니다: {type(e).__name__}")
        return {"ok": True}

    def _store_bytes():
        total = 0
        for root, _dirs, files in os.walk(settings.store):
            for f in files:
                with contextlib.suppress(OSError):
                    total += os.path.getsize(os.path.join(root, f))
        return total

    @app.get("/api/health")
    async def health():
        try:
            counts = await q_all("SELECT status, count(*) AS n FROM jobs WHERE status IN ('queued', 'running') "
                                 "GROUP BY status")
            workers = await q_one("SELECT count(DISTINCT worker) AS n FROM jobs WHERE status = 'running' "
                                  "AND heartbeat_at > now() - interval '1 minute'")
            db_bytes = (await q_one("SELECT pg_database_size(current_database()) AS b"))["b"]
            cache = await q_one("SELECT count(*) AS n, coalesce(sum(bytes), 0) AS b FROM sim_cache")
        except Exception as e:  # noqa: BLE001
            return error_response(503, "db_unavailable", f"DB에 연결할 수 없습니다: {type(e).__name__}")
        ts, store_b = st.storage_cache
        if store_b is None or time.monotonic() - ts > 60:
            store_b = await asyncio.to_thread(_store_bytes)
            st.storage_cache = (time.monotonic(), store_b)
        total = int(db_bytes) + int(store_b)
        q = {r["status"]: r["n"] for r in counts}
        return {
            "ok": True, "db": "ok", "codeVersion": st.code, "gitCommit": git_commit(),
            "queue": {"queued": q.get("queued", 0), "running": q.get("running", 0), "busyWorkers": workers["n"]},
            "storage": {"dbBytes": int(db_bytes), "storeBytes": int(store_b), "cacheBytes": int(cache["b"]),
                        "cacheEntries": cache["n"], "cacheMaxBytes": settings.cache_max_bytes,
                        "warnBytes": settings.storage_warn_bytes, "warning": total > settings.storage_warn_bytes},
        }

    @app.get("/api/meta")
    async def meta(request: Request):
        from .. import detectors, sim
        from ..scenarios import CORE

        v = await st.active_versions()
        ps = await q_one("SELECT id, sha256, source, body, created_at FROM param_sets WHERE active")
        md = await q_one("SELECT id, sha256, source, weights->>'trainedAt' AS trained, created_at FROM models WHERE active")
        table = tasks.scenario_table(settings.allow_local)
        return {
            "codeVersion": st.code, "gitCommit": git_commit(), "subject": subject_of(request),
            "canActivate": can_activate(request), "public": bool(settings.public_user),
            "scenarios": [{"id": k, "label": s.get("label", k), "core": k in CORE} for k, s in table.items()],
            "spoofTypes": [{"id": k, "label": lbl, "usesRate": k in sim.RATE_SPOOFS} for k, lbl in sim.SPOOF_TYPES.items()],
            "detectors": [{"id": k, "label": lbl} for k, lbl in detectors.TYPES.items()],
            "profiles": [{"id": k, "label": lbl} for k, lbl in sim.PROFILES.items()],
            "jobKinds": [{"id": k, "label": lbl} for k, (lbl, _) in tasks.KINDS.items()],
            "activeParams": None if ps is None else {
                "id": ps["id"], "sha256": ps["sha256"][:12], "source": ps["source"], "createdAt": _iso(ps["created_at"]),
                "budget": ps["body"].get("budget"),
                "thresholds": {k: ps["body"].get(k) for k in ("rule", "cusum", "fused", "ml")}},
            "activeModel": None if md is None else {
                "id": md["id"], "sha256": md["sha256"][:12], "source": md["source"], "trainedAt": md["trained"],
                "createdAt": _iso(md["created_at"])},
            "versions": {"paramSetId": v["param_set_id"], "modelId": v["model_id"]},
            "limits": {"maxRuns": settings.max_runs, "curveSyncSeeds": settings.curve_sync_seeds,
                       "simulatePerS": settings.simulate_per_s, "maxActivePerSubject": settings.max_active_per_subject,
                       "maxQueue": settings.max_queue, "jobTimeoutS": settings.job_timeout_s,
                       "maxBodyBytes": settings.max_body},
        }

    # ------------------------------------------------------------ 짧은 계산

    async def cache_get(key):
        row = await q_one("""UPDATE sim_cache SET hits = hits + 1, last_hit_at = now() WHERE cache_key = %s
                             RETURNING path""", (key,))
        if row is None:
            return None
        try:
            with open(row["path"], "rb") as fh:
                return fh.read()
        except OSError:
            await q_one("DELETE FROM sim_cache WHERE cache_key = %s RETURNING cache_key", (key,))
            return None

    async def cache_put(key, kind, params, data):
        path = os.path.join(settings.store, "frames", f"{key}.json.gz")
        tmp = f"{path}.tmp{os.getpid()}-{uuid.uuid4().hex[:6]}"

        def write():
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)

        await asyncio.to_thread(write)
        async with st.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO sim_cache (cache_key, kind, params, code_version, path, bytes)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (cache_key) DO UPDATE SET path = EXCLUDED.path, bytes = EXCLUDED.bytes,
                                                         last_hit_at = now()""",
                (key, kind, json.dumps(params), st.code, path, len(data)))

    async def computed(request, kind, params, versions, fn):
        """캐시에 있으면 그것을, 없으면 계산해 캐시에 넣고 돌려준다. 같은 키를 동시에 두 번 계산하지 않는다."""
        key = cache_key(kind, params, st.code, versions["params_sha"], versions["model_sha"])
        data = await cache_get(key)
        if data is not None:
            return gz_response(request, data, {"X-Cache": "hit"})
        fut = st.inflight.get(key)
        if fut is None:
            wait = st.limiter.take(subject_of(request))
            if wait > 0:
                raise ApiError(429, "rate_limited", "계산 요청이 너무 잦습니다. 잠시 뒤 다시 시도하세요",
                               {"Retry-After": str(max(1, round(wait)))})
            fut = asyncio.get_running_loop().create_future()
            st.inflight[key] = fut
            t0 = time.perf_counter()
            try:
                try:
                    data = await st.run(fn, params, versions["payload"])
                except ValueError as e:
                    raise ApiError(400, "invalid", str(e)) from None
                ms = round((time.perf_counter() - t0) * 1000)
                await cache_put(key, kind, params, data)
                fut.set_result((data, ms))
            except BaseException as e:
                fut.set_exception(e)
                fut.exception()   # 기다리는 쪽이 없어도 경고가 나지 않게
                raise
            finally:
                st.inflight.pop(key, None)
        else:
            data, ms = await asyncio.shield(fut)
        return gz_response(request, data, {"X-Cache": "miss", "X-Compute-Ms": str(ms)})

    @app.post("/api/simulate")
    async def simulate(request: Request):
        params = tasks.validate_simulate(await read_json(request, settings), settings.allow_local)
        return await computed(request, "simulate", params, await st.active_versions(), compute.simulate_gz)

    @app.post("/api/curve")
    async def curve(request: Request):
        params = tasks.validate_curve(await read_json(request, settings), settings.allow_local)
        versions = await st.active_versions()
        if params["seeds"] <= settings.curve_sync_seeds:
            return await computed(request, "curve", params, versions, compute.curve_gz)
        key = cache_key("curve", params, st.code, versions["params_sha"], versions["model_sha"])
        data = await cache_get(key)
        if data is not None:
            return gz_response(request, data, {"X-Cache": "hit"})
        job = await submit_job(request, "curve", params, reuse_done=False)
        return JSONResponse(job, status_code=202)

    # ------------------------------------------------------------ 작업

    async def submit_job(request, kind, params, *, reuse_done=True):
        p, runs = tasks.validate_job(kind, params, allow_local=settings.allow_local, max_runs=settings.max_runs)
        v = await st.active_versions(force=True)
        key = tasks.job_params_key(kind, p, st.code, v["params_sha"], v["model_sha"])
        subject = subject_of(request)
        async with st.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(%s)", (0x5370_6a6f,))
                cur = await conn.execute(
                    """SELECT j.id, j.status FROM jobs j
                       WHERE j.params_key = %s AND (j.status IN ('queued', 'running') OR (%s AND j.status = 'done'
                             AND (j.kind <> 'experiment' OR EXISTS (SELECT 1 FROM experiments e WHERE e.job_id = j.id))))
                       ORDER BY (j.status = 'done') DESC, j.created_at DESC LIMIT 1""", (key, reuse_done))
                same = await cur.fetchone()
                if same is not None:
                    return {"jobId": str(same["id"]), "status": same["status"], "reused": True}
                cur = await conn.execute(
                    """SELECT count(*) FILTER (WHERE subject = %s) AS mine, count(*) FILTER (WHERE status = 'queued') AS queued
                       FROM jobs WHERE status IN ('queued', 'running')""", (subject,))
                c = await cur.fetchone()
                if c["mine"] >= settings.max_active_per_subject:
                    raise ApiError(429, "too_many_jobs", f"대기·실행 중인 작업이 이미 {c['mine']}개입니다(사람당 "
                                   f"{settings.max_active_per_subject}개). 끝나거나 취소한 뒤 다시 등록하세요")
                if c["queued"] >= settings.max_queue:
                    raise ApiError(503, "queue_full", f"대기열이 가득 찼습니다({settings.max_queue}개). 잠시 뒤 다시 시도하세요")
                jid = uuid.uuid4()
                await conn.execute(
                    """INSERT INTO jobs (id, kind, params, params_key, subject, runs_estimate, code_version,
                                         param_set_id, model_id, message)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '대기 중')""",
                    (jid, kind, json.dumps(p), key, subject, runs, st.code, v["param_set_id"], v["model_id"]))
                await conn.execute("SELECT pg_notify(%s, %s)", (dbsync.CHANNEL, json.dumps(
                    {"id": str(jid), "status": "queued", "progress": 0, "message": "대기 중"})))
        log("job_submitted", id=jid, kind=kind, subject=subject, runs=runs)
        return {"jobId": str(jid), "status": "queued", "reused": False, "runsEstimate": runs}

    @app.post("/api/jobs")
    async def post_job(request: Request):
        body = await read_json(request, settings)
        if not isinstance(body, dict):
            raise ApiError(400, "invalid", "본문은 { \"kind\": ..., \"params\": {...} } 모양이어야 합니다")
        extra = [k for k in body if k not in ("kind", "params")]
        if extra:
            raise ApiError(400, "invalid", f"알 수 없는 값: {', '.join(extra)}")
        job = await submit_job(request, body.get("kind"), body.get("params", {}))
        return JSONResponse(job, status_code=200 if job["status"] == "done" else 202)

    @app.get("/api/jobs")
    async def list_jobs(limit: int = 30):
        rows = await q_all(f"SELECT {JOB_LIST_COLUMNS} FROM jobs ORDER BY created_at DESC LIMIT %s",
                           (max(1, min(limit, 200)),))
        return {"jobs": [job_view(r) for r in rows]}

    async def get_job_row(job_id):
        r = await q_one(f"SELECT {JOB_LIST_COLUMNS} FROM jobs WHERE id = %s", (_uuid(job_id),))
        if r is None:
            raise ApiError(404, "not_found", "그런 작업이 없습니다")
        return r

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        return job_view(await get_job_row(job_id), full=True)

    @app.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str, request: Request):
        r = await get_job_row(job_id)
        if r["subject"] != subject_of(request):
            raise ApiError(403, "forbidden", "다른 사람이 등록한 작업은 취소할 수 없습니다")
        async with st.pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """UPDATE jobs SET status = 'cancelled', finished_at = now(), message = '취소했습니다'
                       WHERE id = %s AND status = 'queued' RETURNING id""", (r["id"],))
                if await cur.fetchone():
                    await conn.execute("SELECT pg_notify(%s, %s)", (dbsync.CHANNEL, json.dumps(
                        {"id": str(r["id"]), "status": "cancelled", "progress": 0, "message": "취소했습니다"})))
                    return {"jobId": str(r["id"]), "status": "cancelled"}
                cur = await conn.execute(
                    """UPDATE jobs SET cancel_requested = true, message = '취소 요청을 보냈습니다'
                       WHERE id = %s AND status = 'running' RETURNING id""", (r["id"],))
                if await cur.fetchone():
                    return {"jobId": str(r["id"]), "status": "running", "cancelRequested": True}
        raise ApiError(409, "already_finished", "이미 끝난 작업입니다")

    @app.get("/api/jobs/{job_id}/files/{name}")
    async def job_file(job_id: str, name: str):
        r = await get_job_row(job_id)
        outdir = os.path.join(settings.store, "reports", str(r["id"]))
        if name not in tasks.report_files(outdir):
            raise ApiError(404, "not_found", "그런 결과 파일이 없습니다")
        return file_response(os.path.join(outdir, name), name)

    def file_response(path, name):
        types = {".md": "text/markdown; charset=utf-8", ".csv": "text/csv; charset=utf-8",
                 ".json": "application/json"}
        ext = os.path.splitext(name)[1]
        with open(path, "rb") as fh:
            data = fh.read()
        disp = "inline" if ext in (".md", ".json") else "attachment"
        return Response(content=data, media_type=types.get(ext, "application/octet-stream"),
                        headers={"Content-Disposition": f'{disp}; filename="{name}"', "Cache-Control": "no-store"})

    # ------------------------------------------------------------ 실험과 통계

    def exp_view(r):
        summary = r.get("summary") or {}
        return {
            "id": r["id"], "jobId": str(r["job_id"]) if r["job_id"] else None, "name": r["name"],
            "description": r["description"], "createdAt": _iso(r["created_at"]), "totalRuns": r["total_runs"],
            "elapsedS": r["elapsed_s"], "detectorType": r["detector_type"], "profile": r["profile"],
            "codeVersion": r["code_version"], "stale": r["code_version"] != st.code, "source": r["source"],
            "paramSetId": r["detector_params_id"], "modelId": r["model_id"],
            "highlights": summary.get("highlights", []), "config": r["config"],
        }

    async def get_exp(exp_id):
        r = await q_one("SELECT * FROM experiments WHERE id = %s", (exp_id,))
        if r is None:
            raise ApiError(404, "not_found", "그런 실험이 없습니다")
        return r

    @app.get("/api/experiments")
    async def list_experiments(limit: int = 50):
        rows = await q_all("SELECT * FROM experiments ORDER BY created_at DESC LIMIT %s", (max(1, min(limit, 500)),))
        return {"experiments": [exp_view(r) for r in rows]}

    @app.get("/api/experiments/{exp_id}")
    async def get_experiment(exp_id: int):
        r = await get_exp(exp_id)
        out = exp_view(r)
        out["summary"] = r["summary"]
        out["resolved"] = r["resolved"]
        out["files"] = tasks.report_files(r["report_path"]) if r["report_path"] else []
        return out

    @app.get("/api/experiments/{exp_id}/files/{name}")
    async def exp_file(exp_id: int, name: str):
        r = await get_exp(exp_id)
        if not r["report_path"] or name not in tasks.report_files(r["report_path"]):
            raise ApiError(404, "not_found", "그런 결과 파일이 없습니다")
        return file_response(os.path.join(r["report_path"], name), name)

    @app.get("/api/experiments/{exp_id}/runs")
    async def exp_runs(exp_id: int, format: str = "json", limit: int = 1000, offset: int = 0):
        await get_exp(exp_id)
        if format == "csv":
            from ..experiments import RUN_COLUMNS, _cell, _param

            rows = await q_all(f"SELECT {RUN_SELECT} FROM runs WHERE experiment_id = %s ORDER BY run_id", (exp_id,))
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(RUN_COLUMNS)
            for r in rows:
                w.writerow([_param(r[c]) if c in ("rate", "threshold") and r[c] is not None
                            else ("" if r[c] is None else _cell(r[c])) for c in RUN_COLUMNS])
            return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="experiment-{exp_id}-runs.csv"'})
        rows = await q_all(f"SELECT {RUN_SELECT} FROM runs WHERE experiment_id = %s ORDER BY run_id LIMIT %s OFFSET %s",
                           (exp_id, max(1, min(limit, 20000)), max(0, offset)))
        total = await q_one("SELECT count(*) AS n FROM runs WHERE experiment_id = %s", (exp_id,))
        return {"total": total["n"], "runs": [{k: v for k, v in r.items() if k != "frames_path"} for r in rows]}

    @app.get("/api/experiments/{exp_id}/stats")
    async def exp_stats(exp_id: int, format: str = "json"):
        await get_exp(exp_id)
        rows = await q_all("SELECT * FROM condition_stats WHERE experiment_id = %s ORDER BY cond_index", (exp_id,))
        if format == "csv":
            # summary.csv와 같은 열·같은 표기(experiments._write_outputs와 같은 함수)
            from ..experiments import SUMMARY_COLUMNS, _cell, _param

            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(SUMMARY_COLUMNS)
            for r in rows:
                w.writerow([_cell(_param(r[k]) if k in ("rate", "threshold") else r[k]) for k in SUMMARY_COLUMNS])
            return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="experiment-{exp_id}-summary.csv"'})
        return {"conditions": [{k: v for k, v in r.items() if k != "experiment_id"} for r in rows]}

    @app.get("/api/experiments/{exp_id}/conditions")
    async def exp_conditions(exp_id: int):
        r = await get_exp(exp_id)
        runs = await q_all(f"SELECT {RUN_SELECT} FROM runs WHERE experiment_id = %s", (exp_id,))
        sensor = bool((r["config"] or {}).get("sensor_spoof"))
        if sensor:   # 센서 위조를 켠 실험에는 위조 없는 실행이 없다(spoof_type이 none이어도 센서는 위조됐다)
            runs = [x for x in runs if x["spoof_type"] != "none"]
        rows = await asyncio.to_thread(stats.three_conditions, runs)
        has_none = any(x["spoof_type"] == "none" for x in runs)
        has_off = any(not x["detector"] for x in runs)
        has_on = any(x["detector"] for x in runs)
        none_txt = "위조 없음(센서 위조를 켠 실험)" if sensor else "위조 없음(spoof_types에 none)"
        missing = [m for m, ok in ((none_txt, has_none), ("탐지기 OFF", has_off),
                                   ("탐지기 ON", has_on)) if not ok]
        return {"experiment": exp_view(r), "rows": rows, "missing": missing}

    @app.get("/api/compare")
    async def compare_experiments(a: int, b: int):
        ea, eb = await get_exp(a), await get_exp(b)
        ra = await q_all(f"SELECT {RUN_SELECT} FROM runs WHERE experiment_id = %s", (a,))
        rb = await q_all(f"SELECT {RUN_SELECT} FROM runs WHERE experiment_id = %s", (b,))
        res = await asyncio.to_thread(stats.compare_detectors, ra, rb)
        if res["pairs"] == 0:
            raise ApiError(409, "no_pairs", "두 실험에 같은 조건·같은 시드의 탐지기 ON 실행이 없습니다")
        return {"a": exp_view(ea), "b": exp_view(eb), **res}

    # ------------------------------------------------------------ 실행 로그

    async def run_with_exp(run_id):
        r = await q_one(f"""SELECT {RUN_SELECT_Q}, e.code_version, e.profile, e.detector_params_id,
                                   e.model_id AS exp_model_id, e.name AS experiment_name,
                                   e.config->'sensor_spoof' AS sensor_spoof
                            FROM runs JOIN experiments e ON e.id = runs.experiment_id WHERE runs.id = %s""", (run_id,))
        if r is None:
            raise ApiError(404, "not_found", "그런 실행이 없습니다")
        return r

    def run_sim_params(r):
        return {"scenario": r["scenario"], "spoof_type": r["spoof_type"], "rate": float(r["rate"] or 0.0),
                "seed": int(r["seed"]), "threshold": None if r["threshold"] is None else float(r["threshold"]),
                "avoidance": bool(r["avoidance"]), "detector": r["detector_type"], "profile": r["profile"],
                **({"sensor_spoof": r["sensor_spoof"]} if r["sensor_spoof"] else {})}   # 실험 전체에 걸린 설정

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: int):
        r = await run_with_exp(run_id)
        return {k: (_iso(v) if isinstance(v, datetime.datetime) else v) for k, v in r.items() if k != "frames_path"}

    @app.get("/api/runs/{run_id}/log")
    async def run_log(run_id: int, request: Request):
        r = await run_with_exp(run_id)
        if r["frames_path"]:
            with contextlib.suppress(OSError):
                with open(r["frames_path"], "rb") as fh:
                    return gz_response(request, fh.read(), {"X-Cache": "pinned"})
        if r["code_version"] != st.code:
            raise ApiError(409, "stale_code", "이전 코드로 계산한 실행이라 다시 만들 수 없습니다")
        versions = await st.versions_for(r["detector_params_id"], r["exp_model_id"])
        return await computed(request, "simulate", run_sim_params(r), versions, compute.simulate_gz)

    @app.post("/api/runs/{run_id}/pin")
    async def pin_run(run_id: int):
        r = await run_with_exp(run_id)
        if r["pinned"]:
            return {"runId": run_id, "pinned": True}
        n = await q_one("SELECT count(*) AS n FROM runs WHERE experiment_id = %s AND pinned", (r["experiment_id"],))
        if n["n"] >= 50:
            raise ApiError(409, "pin_limit", "실험 하나에 고정할 수 있는 실행은 50개까지입니다")
        if r["code_version"] != st.code:
            raise ApiError(409, "stale_code", "이전 코드로 계산한 실행이라 다시 만들 수 없습니다")
        versions = await st.versions_for(r["detector_params_id"], r["exp_model_id"])
        data = await st.run(compute.simulate_gz, run_sim_params(r), versions["payload"])
        path = os.path.join(settings.store, "pinned", f"{run_id}.json.gz")

        def write():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as fh:
                fh.write(data)
            os.replace(path + ".tmp", path)

        await asyncio.to_thread(write)
        await q_one("UPDATE runs SET pinned = true, frames_path = %s WHERE id = %s RETURNING id", (path, run_id))
        return {"runId": run_id, "pinned": True}

    # ------------------------------------------------------------ 모델과 매개변수

    @app.get("/api/models")
    async def list_models():
        rows = await q_all("""SELECT id, kind, sha256, source, active, metrics, dataset_id, job_id, code_version,
                                     weights->>'trainedAt' AS trained_at, weights->'training' AS training, created_at
                              FROM models ORDER BY created_at DESC""")
        return {"models": [{
            "id": r["id"], "kind": r["kind"], "sha256": r["sha256"][:12], "source": r["source"], "active": r["active"],
            "trainedAt": r["trained_at"], "createdAt": _iso(r["created_at"]), "datasetId": r["dataset_id"],
            "jobId": str(r["job_id"]) if r["job_id"] else None,
            "trainAuc": (r["training"] or {}).get("trainAuc"), "runs": (r["training"] or {}).get("runs"),
            "cv": r["metrics"]} for r in rows]}

    @app.get("/api/params")
    async def list_params():
        rows = await q_all("SELECT id, sha256, source, active, body, job_id, created_at FROM param_sets "
                           "ORDER BY created_at DESC")
        return {"paramSets": [{
            "id": r["id"], "sha256": r["sha256"][:12], "source": r["source"], "active": r["active"],
            "createdAt": _iso(r["created_at"]), "jobId": str(r["job_id"]) if r["job_id"] else None,
            "budget": r["body"].get("budget"), "seeds": r["body"].get("seeds"),
            "thresholds": {k: r["body"].get(k) for k in ("rule", "cusum", "fused", "ml")},
            "validation": r["body"].get("validation"),
            "regions": {name: {"label": reg.get("label", name),
                               "thresholds": {k: reg.get(k) for k in ("rule", "cusum", "fused", "ml")},
                               "validation": reg.get("validation")}
                        for name, reg in (r["body"].get("regions") or {}).items()}} for r in rows]}

    def can_activate(request) -> bool:
        if settings.public_user:   # 공개 모드에서는 누가 누군지 모르므로 화면에서 바꾸지 않는다
            return False
        return not settings.admins or subject_of(request) in settings.admins

    async def activate(request, table, row_id, label):
        if not can_activate(request):
            if settings.public_user:
                raise ApiError(403, "forbidden", "로그인 없이 여는 공개 모드에서는 탐지기 매개변수와 ML 모델을 바꿀 수 없습니다. "
                                                 "바꾸면 모든 사람의 계산에 쓰이기 때문입니다")
            raise ApiError(403, "forbidden", "탐지기 매개변수와 ML 모델은 관리자만 바꿀 수 있습니다. 바꾸면 모든 사람의 계산에 쓰이기 때문입니다")
        async with st.pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(f"SELECT id FROM {table} WHERE id = %s", (row_id,))
                if await cur.fetchone() is None:
                    raise ApiError(404, "not_found", f"그런 {label}이(가) 없습니다")
                await conn.execute(f"UPDATE {table} SET active = false WHERE active")
                await conn.execute(f"UPDATE {table} SET active = true WHERE id = %s", (row_id,))
        await st.active_versions(force=True)
        log("activate", table=table, id=row_id, subject=subject_of(request))
        return {"id": row_id, "active": True}

    @app.post("/api/models/{model_id}/activate")
    async def activate_model(model_id: int, request: Request):
        return await activate(request, "models", model_id, "모델")

    @app.post("/api/params/{param_id}/activate")
    async def activate_params(param_id: int, request: Request):
        return await activate(request, "param_sets", param_id, "탐지기 매개변수")

    # ------------------------------------------------------------ WebSocket

    @app.websocket("/ws/realtime")
    async def ws_realtime(ws: WebSocket):
        """연결마다 한 척을 맡는다. 앞 샘플의 처리가 끝난 뒤 다음 메시지를 받는다."""
        from ..realtime import RealtimeSession

        # 다른 서버에서 막 활성화한 보정값도 반영하고, 연결을 수락한 뒤에는 다시 읽지 않는다.
        active = (await st.active_versions(force=True))["payload"]["params"] if st.pool is not None else None
        session = RealtimeSession(params=compute.merge_params(active["body"]) if active else None)
        await ws.accept()
        with contextlib.suppress(WebSocketDisconnect):
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    return
                reply = await asyncio.to_thread(_realtime_reply, session, msg.get("text"), settings.max_body)
                await ws.send_json(reply)

    @app.websocket("/ws/jobs/{job_id}")
    async def ws_job(ws: WebSocket, job_id: str):
        await ws.accept()
        try:
            jid = str(uuid.UUID(job_id))
        except ValueError:
            await ws.send_json({"type": "error", "message": "그런 작업이 없습니다"})
            await ws.close(code=4404)
            return
        q: asyncio.Queue = asyncio.Queue()
        st.subs.setdefault(jid, set()).add(q)
        try:
            r = await q_one(f"SELECT {JOB_LIST_COLUMNS} FROM jobs WHERE id = %s", (jid,))
            if r is None:
                await ws.send_json({"type": "error", "message": "그런 작업이 없습니다"})
                await ws.close(code=4404)
                return
            await ws.send_json(job_message(r))
            last = (r["status"], r["progress"])
            while r["status"] not in TERMINAL:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    msg = None
                if msg is None or msg.get("status") in TERMINAL:
                    r = await q_one(f"SELECT {JOB_LIST_COLUMNS} FROM jobs WHERE id = %s", (jid,))
                    if r is None:
                        break
                    if (r["status"], r["progress"]) != last or r["status"] in TERMINAL:
                        await ws.send_json(job_message(r))
                        last = (r["status"], r["progress"])
                    continue
                await ws.send_json({"type": "job", "id": jid, "status": msg["status"], "progress": msg["progress"],
                                    "message": msg.get("message")})
                last = (msg["status"], msg["progress"])
            await ws.close(code=1000)
        except Exception:  # noqa: BLE001 - 클라이언트가 끊었다
            pass
        finally:
            subs = st.subs.get(jid)
            if subs is not None:
                subs.discard(q)
                if not subs:
                    st.subs.pop(jid, None)

    @app.websocket("/ws")
    async def ws_relay(ws: WebSocket):
        """실시간 중계(예전 server.py --follow와 같은 메시지). 서버 → 클라이언트 단방향."""
        from .. import logio, server as relay

        await ws.accept()
        adapter = _WsAdapter(ws)
        task = None
        try:
            await adapter.send(logio.dumps(relay._hello("follow")))
            if settings.relay_file:
                task = asyncio.create_task(relay._follow(adapter, settings.relay_file))
            else:
                await adapter.send(logio.dumps({"type": "error", "message": "중계할 파일이 설정되지 않았습니다"}))
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                await adapter.send(logio.dumps({"type": "error", "message":
                                                "이 서버는 파일 중계만 합니다. 요청 메시지는 처리하지 않습니다"
                                                " (시뮬레이션은 /api/simulate로 요청합니다)"}))
        except Exception:  # noqa: BLE001
            pass
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    if settings.static_dir:
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")

    return IdentityMiddleware(app, settings)


class _WsAdapter:
    """server._follow가 쓰는 ws.send(text)를 Starlette WebSocket에 잇는다."""

    def __init__(self, ws: WebSocket):
        self.ws = ws

    async def send(self, text):
        await self.ws.send_text(text)


async def listen_loop(st: State):
    """worker가 보내는 NOTIFY job_progress를 받아 /ws/jobs/{id} 구독자에게 넘긴다. 끊기면 다시 붙는다."""
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(st.s.db, autocommit=True) as conn:
                await conn.execute(f"LISTEN {dbsync.CHANNEL}")
                log("listen", channel=dbsync.CHANNEL)
                async for n in conn.notifies():
                    try:
                        msg = json.loads(n.payload)
                    except ValueError:
                        continue
                    for q in list(st.subs.get(msg.get("id"), ())):
                        q.put_nowait(msg)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log("listen_error", error=f"{type(e).__name__}: {e}")
            await asyncio.sleep(2)
