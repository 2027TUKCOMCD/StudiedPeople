"""작업 큐 worker (docs/design-3tier.md 3.3절).

    python -m spoofguard worker            # 대기열을 계속 본다
    python -m spoofguard worker --drain    # 대기열이 빌 때까지 처리하고 끝낸다(시험용)

jobs에서 SELECT … FOR UPDATE SKIP LOCKED로 작업을 하나 집어 별도 프로세스에서 돌린다. 부모 프로세스는
- 진행률을 jobs에 쓰고 NOTIFY job_progress로 api에 알린다(api가 WebSocket으로 넘긴다).
- heartbeat_at을 주기적으로 갱신한다. heartbeat가 끊긴 작업은 다른 worker가 대기열로 되돌린다(최대 시도 수까지).
- 취소 요청, 작업 시간 상한, 컨테이너 종료(SIGTERM)를 보면 작업 프로세스를 끝낸다. 종료 때는 작업을 대기열로 돌려놓는다.
- 결과 파일을 DB에 넣고(experiments, runs, condition_stats 등) done으로 바꾼다. 이것은 한 트랜잭션이다.
"""
from __future__ import annotations

import argparse
import datetime
import json
import multiprocessing
import os
import shutil
import signal
import socket
import sys
import time
import traceback

PRUNE_EVERY_S = 600
PROGRESS_MIN_S = 0.5
# healthcheck가 보는 파일(compose.yaml의 worker healthcheck). 반복이 멈추면 갱신이 끊긴다.
ALIVE_FILE = os.environ.get("SPOOFGUARD_WORKER_ALIVE", "/tmp/spoofguard-worker.alive")


def log(event, **fields):
    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "svc": "worker",
           "event": event, **fields}
    print(json.dumps(rec, ensure_ascii=False, default=str), flush=True)


def _child(kind, params, outdir, versions, conn):
    """작업 프로세스: 계산하고 결과 파일을 쓴다. 부모와는 파이프로만 이야기한다."""
    from spoofguard.api import tasks

    def progress(frac, message):
        conn.send(("progress", max(0.0, min(1.0, float(frac))), str(message)))

    try:
        payload = tasks.run_task(kind, params, outdir, versions, progress)
        conn.send(("result", payload))
    except (ValueError, KeyError) as e:
        conn.send(("error", "invalid", f"{type(e).__name__}: {e}", traceback.format_exc()))
    except Exception as e:  # noqa: BLE001 - 무엇이든 부모에게 알린다
        conn.send(("error", "error", f"{type(e).__name__}: {e}", traceback.format_exc()))
    finally:
        conn.close()


class Worker:
    def __init__(self, settings, name=None):
        from spoofguard.api import db

        self.s = settings
        self.db = db
        self.name = name or f"{socket.gethostname()}:{os.getpid()}"
        self.stop = False
        self.conn = None
        self.ctx = multiprocessing.get_context("spawn")
        self.last_prune = 0.0
        self.last_alive = 0.0

    def alive(self):
        """컨테이너 healthcheck용: 반복이 돌고 있으면 ALIVE_FILE의 시각을 5초마다 갱신한다."""
        now = time.monotonic()
        if now - self.last_alive < 5:
            return
        self.last_alive = now
        try:
            with open(ALIVE_FILE, "a"):
                pass
            os.utime(ALIVE_FILE)
        except OSError:
            pass

    def connect(self):
        self.conn = self.db.connect(self.s.db, autocommit=True)
        self.db.migrate(self.conn)
        self.db.seed_versions(self.conn)

    def request_stop(self, *_):
        self.stop = True

    # ------------------------------------------------------------ 한 작업

    def run_one(self, job):
        db, conn = self.db, self.conn
        jid = job["id"]
        outdir = os.path.join(self.s.store, "reports", str(jid))
        shutil.rmtree(outdir, ignore_errors=True)   # 앞선 시도가 남긴 파일
        versions = db.version_bodies(conn, job["param_set_id"], job["model_id"])
        log("job_start", id=jid, kind=job["kind"], attempt=job["attempts"], subject=job["subject"])
        recv, send = self.ctx.Pipe(duplex=False)
        proc = self.ctx.Process(target=_child, args=(job["kind"], job["params"], outdir, versions, send), daemon=True)
        proc.start()
        send.close()
        t0 = time.monotonic()
        last_hb = last_write = 0.0
        pending = None
        outcome = None   # ("result", payload) | ("error", code, message, tb) | ("cancelled",) | ("timeout",) | ("stopped",) | ("lost",)
        while outcome is None:
            msg = None
            try:
                if recv.poll(0.5):
                    msg = recv.recv()
            except (EOFError, OSError):
                proc.join(5)
                outcome = ("error", "crashed", f"작업 프로세스가 끝났습니다 (종료 코드 {proc.exitcode})", "")
                break
            if msg is not None:
                if msg[0] == "progress":
                    pending = (msg[1], msg[2])
                else:
                    outcome = msg
                    break
            elif not proc.is_alive():
                if recv.poll(0):
                    continue
                outcome = ("error", "crashed", f"작업 프로세스가 끝났습니다 (종료 코드 {proc.exitcode})", "")
                break
            now = time.monotonic()
            self.alive()
            cancel = mine = None
            if pending is not None and now - last_write >= PROGRESS_MIN_S:
                cancel, mine = db.heartbeat(conn, jid, pending[0], pending[1])
                pending, last_write, last_hb = None, now, now
            elif now - last_hb >= self.s.heartbeat_s:
                cancel, mine = db.heartbeat(conn, jid)
                last_hb = now
            if cancel:
                outcome = ("cancelled",)
            elif mine is False:
                outcome = ("lost",)
            elif now - t0 > self.s.job_timeout_s:
                outcome = ("timeout",)
            elif self.stop:
                outcome = ("stopped",)
        if outcome[0] != "result" and proc.is_alive():
            proc.terminate()
        proc.join(10)
        if proc.is_alive():
            proc.kill()
            proc.join(5)
        recv.close()
        self._settle(job, outdir, outcome, time.monotonic() - t0)

    def _settle(self, job, outdir, outcome, elapsed):
        db, conn = self.db, self.conn
        jid = job["id"]
        kind = outcome[0]
        if kind == "result":
            from spoofguard.api import tasks

            try:
                with conn.transaction():
                    result = tasks.persist(conn, job, outcome[1], outdir, self.s.store)
                    result["elapsedS"] = round(elapsed, 1)
                    db.finish(conn, jid, "done", result=result, message="완료")
                log("job_done", id=jid, kind=job["kind"], elapsed_s=round(elapsed, 1))
                if job["kind"] == "curve":
                    shutil.rmtree(outdir, ignore_errors=True)
            except Exception as e:  # noqa: BLE001
                log("job_persist_failed", id=jid, error=f"{type(e).__name__}: {e}", tb=traceback.format_exc())
                db.finish(conn, jid, "failed", error={"code": "persist_failed", "message": f"결과를 저장하지 못했습니다: {e}"},
                          message="결과를 저장하지 못했습니다")
            return
        shutil.rmtree(outdir, ignore_errors=True)
        if kind == "error":
            code, message, tb = outcome[1], outcome[2], outcome[3]
            log("job_failed", id=jid, kind=job["kind"], code=code, error=message, tb=tb)
            db.finish(conn, jid, "failed", error={"code": code, "message": message}, message="실패")
        elif kind == "cancelled":
            log("job_cancelled", id=jid)
            db.finish(conn, jid, "cancelled", message="취소했습니다")
        elif kind == "timeout":
            log("job_timeout", id=jid)
            minutes = self.s.job_timeout_s // 60
            db.finish(conn, jid, "failed", error={"code": "timeout", "message": f"작업 시간 {minutes}분을 넘었습니다"},
                      message=f"작업 시간 {minutes}분을 넘었습니다")
        elif kind == "stopped":
            log("job_requeued", id=jid, reason="worker stopping")
            db.requeue(conn, jid, "worker가 멈춰서 다시 대기열에 넣었습니다")
        elif kind == "lost":
            log("job_lost", id=jid)

    # ------------------------------------------------------------ 정리

    def prune_cache(self):
        """sim_cache: 30일 동안 안 연 것을 지우고, 합계가 상한을 넘으면 오래 안 연 것부터 지운다."""
        conn = self.conn
        with conn.transaction():
            got = conn.execute("SELECT pg_try_advisory_xact_lock(%s) AS ok", (0x5370_7275,)).fetchone()["ok"]
            if not got:
                return 0
            old = conn.execute("""DELETE FROM sim_cache WHERE last_hit_at < now() - make_interval(days => %s)
                                  RETURNING path""", (self.s.cache_max_age_days,)).fetchall()
            total = conn.execute("SELECT coalesce(sum(bytes), 0) AS b FROM sim_cache").fetchone()["b"]
            over = []
            if total > self.s.cache_max_bytes:
                rows = conn.execute("SELECT cache_key, path, bytes FROM sim_cache ORDER BY last_hit_at").fetchall()
                for r in rows:
                    if total <= self.s.cache_max_bytes:
                        break
                    over.append(r)
                    total -= r["bytes"]
                if over:
                    conn.execute("DELETE FROM sim_cache WHERE cache_key = ANY(%s)", ([r["cache_key"] for r in over],))
        frames = os.path.realpath(os.path.join(self.s.store, "frames"))
        n = 0
        for r in list(old) + over:
            p = os.path.realpath(r["path"])
            if p.startswith(frames + os.sep):
                try:
                    os.remove(p)
                    n += 1
                except OSError:
                    pass
        if n:
            log("cache_pruned", files=n)
        return n

    # ------------------------------------------------------------ 반복

    def loop(self, drain=False):
        log("worker_start", name=self.name)
        while not self.stop:
            self.alive()
            now = time.monotonic()
            if now - self.last_prune > PRUNE_EVERY_S:
                self.last_prune = now
                try:
                    self.prune_cache()
                except Exception as e:  # noqa: BLE001
                    log("prune_failed", error=str(e))
            for r in self.db.reclaim_stale(self.conn, self.s.stale_s, self.s.max_attempts):
                log("job_reclaimed", id=r["id"], status=r["status"])
            job = self.db.claim_job(self.conn, self.name)
            if job is None:
                if drain:
                    break
                time.sleep(self.s.poll_s)
                continue
            self.run_one(job)
        log("worker_stop", name=self.name)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m spoofguard worker", description="작업 큐 worker")
    ap.add_argument("--drain", action="store_true", help="대기열이 비면 끝낸다(시험용)")
    a = ap.parse_args(argv)
    from spoofguard.api import settings as settings_mod

    try:
        s = settings_mod.load()
    except settings_mod.SettingsError as e:
        print(f"설정 오류: {e}", file=sys.stderr)
        return 2
    w = Worker(s)
    signal.signal(signal.SIGTERM, w.request_stop)
    signal.signal(signal.SIGINT, w.request_stop)
    w.connect()
    try:
        w.loop(drain=a.drain)
    finally:
        try:
            w.conn.close()
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
