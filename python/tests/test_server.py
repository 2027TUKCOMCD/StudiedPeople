import asyncio
import importlib.util
import json
import os
import time

import pytest

pytest.importorskip("websockets")
from websockets.asyncio.client import connect  # noqa: E402

from spoofguard import logio, server  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(ROOT, "tests", "web", "unit", "fixtures")
_spec = importlib.util.spec_from_file_location("make_fixtures", os.path.join(FIX, "make_fixtures.py"))
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 60))


async def _open(follow):
    srv = await server.start("127.0.0.1", 0, follow)
    return srv, f"ws://127.0.0.1:{server.bound_port(srv)}"


async def _recv(ws, timeout=5.0):
    return json.loads(await asyncio.wait_for(ws.recv(), timeout))


async def _silent(ws, seconds):
    try:
        await asyncio.wait_for(ws.recv(), seconds)
    except TimeoutError:
        return True
    return False


def test_follow_replays_file_then_tails_appended_lines(tmp_path):
    lines = logio.to_ndjson(mf.v2_multi()).splitlines()
    path = tmp_path / "live.ndjson"
    path.write_text("\n".join(lines[:3]) + "\n", encoding="utf-8")

    def append(text):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text)

    async def main():
        srv, url = await _open(follow=str(path))
        async with srv:
            async with connect(url, proxy=None) as ws:
                assert (await _recv(ws))["mode"] == "follow"
                head = [await _recv(ws) for _ in range(3)]
                append(lines[3] + "\n" + lines[4] + "\n")
                tail = [await _recv(ws) for _ in range(2)]
                append(lines[5][:30])                          # 줄이 다 써질 때까지 보내지 않는다
                waited = await _silent(ws, 0.6)
                append(lines[5][30:] + "\n")
                completed = await _recv(ws)
                append("{깨진 줄\n")
                broken = await _recv(ws)
                await ws.send(json.dumps({"type": "simulate", "params": {}}))
                refused = await _recv(ws)
            async with connect(url, proxy=None) as ws2:      # 나중에 온 클라이언트도 처음부터 받는다
                await _recv(ws2)
                replay = [await _recv(ws2) for _ in range(6)]
        return head, tail, waited, completed, broken, refused, replay

    head, tail, waited, completed, broken, refused, replay = run(main())
    expected = [json.loads(line) for line in lines[:6]]
    assert head + tail == expected[:5]
    assert waited and completed == expected[5]
    assert broken["type"] == "error" and "JSON" in broken["message"]
    assert refused["type"] == "error" and "follow" in refused["message"]
    assert replay == expected


def test_follow_waits_for_missing_file(tmp_path):
    path = tmp_path / "later.ndjson"
    line = logio.to_ndjson(mf.v2_multi()).splitlines()[0]

    async def main():
        srv, url = await _open(follow=str(path))
        async with srv, connect(url, proxy=None) as ws:
            await _recv(ws)
            quiet = await _silent(ws, 0.4)
            path.write_text(line + "\n", encoding="utf-8")
            return quiet, await _recv(ws)

    quiet, msg = run(main())
    assert quiet and msg["type"] == "meta"


def test_server_needs_a_file_to_follow():
    with pytest.raises(ValueError):
        run(server.start("127.0.0.1", 0, None))
    with pytest.raises(SystemExit):
        server.main(["--port", "0"])


def test_play_writes_lines_over_time_and_server_relays_them(tmp_path):
    src = tmp_path / "log.json"
    src.write_text(logio.to_json(mf.v2_multi()), encoding="utf-8")
    out = tmp_path / "run.ndjson"

    async def main():
        srv, url = await _open(follow=str(out))
        async with srv, connect(url, proxy=None) as ws:
            await _recv(ws)
            t0 = time.monotonic()
            writer = asyncio.get_running_loop().run_in_executor(
                None, lambda: logio.main(["play", str(src), "-o", str(out), "--pace", "19"]))  # 9.5 s 분량 → 약 0.5 s
            msgs = []
            while not msgs or msgs[-1]["type"] != "end":
                msgs.append(await _recv(ws))
            assert await writer == 0
            return msgs, time.monotonic() - t0

    msgs, elapsed = run(main())
    assert msgs[0]["type"] == "meta" and msgs[-1]["type"] == "end"
    assert sum(m["type"] == "step" for m in msgs) == 20
    assert 0.3 < elapsed < 5.0
    b = logio.LogBuilder()
    for m in msgs:
        b.push(m)
    assert b.done and logio.validate(b.log) == []
