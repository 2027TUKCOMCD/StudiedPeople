"""실시간 중계 서버(WebSocket). 메시지 모양은 docs/design-v2.md §3.

브라우저 밖의 프로그램(외부 시뮬레이터, 기록 장치 등)이 NDJSON 파일에 덧붙여 쓰는 실행을 브라우저로 생중계한다.
가상 시나리오 계산은 브라우저 안 Python(Pyodide)이 하므로 이 서버는 시뮬레이션을 하지 않는다.

    python -m spoofguard serve --follow run.ndjson             # ws://127.0.0.1:8766
    python -m spoofguard serve --follow run.ndjson --port 0    # 빈 포트를 골라 표준 오류에 주소를 알려 준다
    python -m spoofguard log play log.json -o run.ndjson       # 시험용: 로그를 실시간처럼 한 줄씩 덧붙여 쓰기
    (python -m spoofguard.server ... 도 같다)

접속하면 hello("mode": "follow")를 보낸 뒤, 파일을 처음부터 보내고 덧붙는 줄을 계속 보낸다.
클라이언트가 보내는 메시지는 처리하지 않는다(받으면 error로 알린다).

인증이 없다. 같은 컴퓨터의 어떤 프로그램이나 웹 페이지든 접속해 --follow 파일을 읽을 수 있으므로
기본으로 127.0.0.1에만 묶고, 외부 주소(--host 0.0.0.0 등)로 열지 않는다(Docker에서는 nginx 뒤 내부 네트워크에만 둔다).
websockets 패키지가 필요하다(requirements-server.txt). 시뮬레이터 핵심은 이 모듈에 의존하지 않는다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from . import logio

try:
    from websockets.asyncio.server import serve as _ws_serve
    from websockets.exceptions import ConnectionClosed
except ImportError:  # 서버만 못 쓰고 나머지는 그대로 동작한다
    _ws_serve = None

    class ConnectionClosed(Exception):
        pass

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
POLL_S = 0.2              # --follow 파일을 확인하는 간격(s)
READ_CHUNK = 1 << 20      # --follow 파일을 한 번에 읽는 최대 바이트
MISSING = "websockets 패키지가 필요합니다: pip install -r python/requirements-server.txt"


def _hello(mode):
    return {"type": "hello", "schema": logio.SCHEMA, "server": "spoofguard", "mode": mode}


async def _send(ws, msg):
    await ws.send(logio.dumps(msg))


async def _send_error(ws, message):
    try:
        await _send(ws, {"type": "error", "message": message})
    except ConnectionClosed:
        pass


async def _cancel(task):
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, Exception):
        pass


# ── follow ───────────────────────────────────────────────

async def _follow(ws, path, poll=POLL_S):
    """NDJSON 파일을 처음부터 보내고, 그 뒤 덧붙는 줄을 계속 보낸다. 파일이 짧아지면(새로 쓰면) 처음부터 다시."""
    pos, buf, lineno = 0, b"", 0
    while True:
        try:
            size = os.path.getsize(path)
        except OSError:
            size = None
        if size is not None and size < pos:
            pos, buf, lineno = 0, b"", 0
        if size is None or size == pos:
            await asyncio.sleep(poll)
            continue
        with open(path, "rb") as fh:
            fh.seek(pos)
            chunk = fh.read(min(size - pos, READ_CHUNK))
        pos += len(chunk)
        *lines, buf = (buf + chunk).split(b"\n")
        for raw in lines:
            lineno += 1
            text = raw.decode("utf-8", errors="replace").strip().lstrip("﻿")
            if not text:
                continue
            try:
                json.loads(text)
            except ValueError:
                await _send_error(ws, f"{os.path.basename(path)} {lineno}번째 줄이 JSON이 아니라서 건너뜁니다")
                continue
            await ws.send(text)  # 줄을 고치지 않고 그대로 보낸다
        await asyncio.sleep(0)


# ── 연결 ─────────────────────────────────────────────────

async def _handler(ws, follow):
    task = None
    try:
        await _send(ws, _hello("follow"))
        task = asyncio.create_task(_follow(ws, follow))
        async for _raw in ws:
            await _send_error(ws, "이 서버는 --follow 파일 중계만 합니다. 요청 메시지는 처리하지 않습니다"
                                  " (가상 시나리오 계산은 화면의 브라우저 안 Python이 합니다)")
    except ConnectionClosed:
        pass
    finally:
        await _cancel(task)


async def start(host=DEFAULT_HOST, port=DEFAULT_PORT, follow=None):
    """서버를 열어 돌려준다(websockets Server). port=0이면 빈 포트를 고른다 → bound_port(server)."""
    if _ws_serve is None:
        raise RuntimeError(MISSING)
    if not follow:
        raise ValueError("중계할 NDJSON 파일(follow)이 필요합니다")

    async def handler(ws):
        await _handler(ws, follow)

    return await _ws_serve(handler, host, port, max_size=1 << 20)


def bound_port(server):
    return next(iter(server.sockets)).getsockname()[1]


async def serve(host=DEFAULT_HOST, port=DEFAULT_PORT, follow=None):
    """서버를 열고 멈출 때까지 돈다."""
    server = await start(host, port, follow)
    shown = f"[{host}]" if ":" in host else host
    print(f"SpoofGuard 실시간 중계 서버: ws://{shown}:{bound_port(server)} ({follow} 중계 · 인증 없음)",
          file=sys.stderr, flush=True)
    if not os.path.exists(follow):
        print(f"{follow} 파일이 아직 없습니다. 생기면 중계합니다", file=sys.stderr, flush=True)
    try:
        await server.serve_forever()
    finally:
        server.close()
        await server.wait_closed()


def main(argv=None, prog="python -m spoofguard serve"):
    ap = argparse.ArgumentParser(prog=prog, description="SpoofGuard 실시간 중계 서버(WebSocket, 인증 없음). "
                                 "브라우저 밖 프로그램이 쓰는 NDJSON 파일을 생중계한다")
    ap.add_argument("--host", default=DEFAULT_HOST, help="묶을 주소 (기본 127.0.0.1. 인증이 없으니 외부에 열지 않는다)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"포트 (기본 {DEFAULT_PORT}, 0이면 빈 포트)")
    ap.add_argument("--follow", metavar="FILE.ndjson", required=True,
                    help="이 NDJSON 파일을 처음부터 보내고 덧붙는 줄을 계속 중계한다(파일이 아직 없으면 생길 때까지 기다림)")
    a = ap.parse_args(argv)
    if _ws_serve is None:
        print(MISSING, file=sys.stderr)
        return 2
    try:
        asyncio.run(serve(a.host, a.port, a.follow))
    except KeyboardInterrupt:
        print("서버를 멈췄습니다", file=sys.stderr)
    except OSError as e:
        print(f"서버를 열지 못했습니다: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
