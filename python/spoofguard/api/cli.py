"""명령줄: api 서버, DB 관리.

    python -m spoofguard api [--host 127.0.0.1] [--port 8000]
    python -m spoofguard db migrate                  # 스키마 적용 + 패키지의 탐지기 매개변수·ML 모델 등록
    python -m spoofguard db import results/quick     # 명령줄 실험 결과(runs.csv 등)를 DB에 넣는다
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from . import settings as settings_mod


def serve(argv=None):
    ap = argparse.ArgumentParser(prog="python -m spoofguard api", description="SpoofGuard api 서버(FastAPI, uvicorn)")
    ap.add_argument("--host", default="127.0.0.1", help="묶을 주소(기본 127.0.0.1. 컨테이너 안에서는 0.0.0.0)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--static", help="개발용: 이 폴더(저장소 루트)를 / 에 정적 파일로 붙인다")
    a = ap.parse_args(argv)
    if a.static:
        os.environ["SPOOFGUARD_STATIC_DIR"] = os.path.abspath(a.static)
    try:
        s = settings_mod.load()
    except settings_mod.SettingsError as e:
        print(f"설정 오류: {e}", file=sys.stderr)
        return 2
    import uvicorn

    from .app import create_app

    uvicorn.run(create_app(s), host=a.host, port=a.port, proxy_headers=False, server_header=False,
                date_header=True, ws_max_size=1 << 20, timeout_graceful_shutdown=5)
    return 0


def _code_matches(meta) -> bool:
    """명령줄 결과의 meta.json에 적힌 코드 해시가 지금 파일과 같으면 같은 코드로 계산한 결과로 본다."""
    from .versions import PKG_DIR

    code = meta.get("code_sha256") or {}
    if not code:
        return False
    for fn, sha in code.items():
        try:
            with open(os.path.join(PKG_DIR, fn), "rb") as fh:
                if hashlib.sha256(fh.read()).hexdigest() != sha:
                    return False
        except OSError:
            return False
    return True


def db_main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m spoofguard db", description="DB 스키마와 데이터")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="스키마를 적용하고 패키지의 탐지기 매개변수·ML 모델을 등록한다")
    im = sub.add_parser("import", help="명령줄 실험 결과 폴더(runs.csv, summary.json, meta.json)를 DB에 넣는다")
    im.add_argument("outdir")
    a = ap.parse_args(argv)
    s = settings_mod.load()
    from . import db, tasks
    from .versions import code_version

    conn = db.connect(s.db, autocommit=True, retries=5)
    try:
        applied = db.migrate(conn)
        seeded = db.seed_versions(conn)
        if a.cmd == "migrate":
            print(json.dumps({"applied": applied, "seeded": seeded}, ensure_ascii=False))
            return 0
        with open(os.path.join(a.outdir, "meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
        same = _code_matches(meta)
        pid, mid = db.active_ids(conn)
        with conn.transaction():
            exp_id = tasks.insert_experiment(conn, os.path.abspath(a.outdir), job_id=None,
                                             code_version=code_version() if same else "import-unknown",
                                             param_set_id=pid if same else None, model_id=mid if same else None,
                                             source="import")
        print(json.dumps({"experimentId": exp_id, "sameCode": same}, ensure_ascii=False))
        if not same:
            print("주의: 지금 코드와 다른 코드로 계산한 결과라 실행 로그를 다시 만들 수 없습니다(stale_code)", file=sys.stderr)
        return 0
    finally:
        conn.close()
