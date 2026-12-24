import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import net from 'node:net';
import { spawn } from 'node:child_process';
import { appendFileSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { LiveClient, LiveLogBuilder, SCHEMA } from '../../../src/live.js';
import { PY, PY_CWD, readFixture, fixtureMessages, pythonHas } from './helpers.mjs';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(cond, ms = 5000, what = '조건') {
  const end = Date.now() + ms;
  while (!cond()) {
    if (Date.now() > end) throw new Error(`${what}을(를) 기다리다 시간이 지났습니다`);
    await sleep(10);
  }
}

describe('LiveLogBuilder (NDJSON 메시지 재생)', () => {
  const msgs = fixtureMessages('v2-multi.ndjson');

  test('meta 전에는 null, step마다 프레임이 늘고 end에서 요약이 들어온다', () => {
    const b = new LiveLogBuilder();
    assert.equal(b.log, null);
    b.push({ type: 'hello', schema: SCHEMA, server: 'spoofguard' });
    assert.equal(b.log, null);
    b.push(msgs[0]);
    assert.equal(b.log.schema, SCHEMA);
    assert.equal(b.log.runs.off.frames.length, 0);
    let steps = 0;
    for (const m of msgs.slice(1)) {
      b.push(m);
      if (m.type === 'step') {
        steps += 1;
        assert.equal(b.log.runs.on.frames.length, steps);
        assert.equal(b.frameCount, steps);
      }
      if (m.type === 'step' && m.t === 2) {
        // 끝나기 전: 요약은 받은 프레임에서 계산(경보는 t=4라 아직 없음)
        assert.equal(b.done, false);
        assert.equal(b.log.runs.on.events.alarmT, null);
        assert.deepEqual(b.log.runs.on.eventLog, [{ t: 0, type: 'alarm' }, { t: 1, type: 'spoof_start' }]);
      }
    }
    assert.equal(b.done, true);
    assert.equal(b.hello.server, 'spoofguard');
    assert.equal(JSON.stringify(b.log), readFixture('v2-multi.v2.json'));
  });

  test('log는 다음 push 전까지 같은 객체, 새 meta가 오면 처음부터', () => {
    const b = new LiveLogBuilder();
    for (const m of msgs) b.push(m);
    assert.equal(b.log, b.log);
    const before = b.log;
    b.push(msgs[0]);
    assert.notEqual(b.log, before);
    assert.equal(b.log.runs.off.frames.length, 0);
    assert.equal(b.done, false);
  });

  test('source를 주면 meta.source를 바꾸고, error·이상한 메시지는 로그를 망가뜨리지 않는다', () => {
    const b = new LiveLogBuilder({ source: 'live' });
    b.push({ type: 'step', t: 0, off: {}, on: {} }); // meta 전 step은 버린다
    for (const m of msgs.slice(0, 5)) b.push(m);
    b.push(null);
    b.push({ type: 'mystery' });
    b.push({ type: 'error', message: '계산 실패' });
    assert.equal(b.log.meta.source, 'live');
    assert.equal(b.error, '계산 실패');
    assert.equal(b.log.runs.off.frames.length, 3);
  });

  test('v1 프레임으로 된 step도 v2 로그가 된다', () => {
    const v1 = JSON.parse(readFixture('v1-small.json'));
    const b = new LiveLogBuilder();
    b.push({ type: 'meta', meta: v1.meta });
    v1.runs.off.frames.forEach((f, i) => b.push({ type: 'step', t: f.t, off: f, on: v1.runs.on.frames[i] }));
    assert.equal(b.log.runs.off.frames[0].targets[0].id, 'T1');
    assert.equal(b.log.meta.targets[0].id, 'T1');
  });
});

// 가짜 WebSocket: 테스트가 open/receive/fail을 직접 일으킨다
class FakeSocket extends EventTarget {
  static last = null;
  constructor(url) {
    super();
    if (!String(url).startsWith('ws')) throw new SyntaxError('bad url');
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    FakeSocket.last = this;
  }
  send(data) { this.sent.push(JSON.parse(data)); }
  close(code = 1000) {
    this.readyState = 3;
    queueMicrotask(() => this.dispatchEvent(Object.assign(new Event('close'), { code })));
  }
  open() { this.readyState = 1; this.dispatchEvent(new Event('open')); }
  receive(msg) {
    this.dispatchEvent(Object.assign(new Event('message'), { data: typeof msg === 'string' ? msg : JSON.stringify(msg) }));
  }
  fail(code = 1006) {
    this.readyState = 3;
    this.dispatchEvent(new Event('error'));
    this.dispatchEvent(Object.assign(new Event('close'), { code }));
  }
}

describe('LiveClient (가짜 WebSocket)', () => {
  test('상태 흐름과 콜백', async () => {
    const statuses = [], seen = [], errors = [];
    const c = new LiveClient('ws://fake', {
      WebSocket: FakeSocket,
      onStatus: (s) => statuses.push(s),
      onMeta: () => seen.push('meta'), onStep: (m) => seen.push(`step${m.t}`), onEvent: () => seen.push('event'),
      onEnd: () => seen.push('end'), onError: (e) => errors.push(e.message), onHello: () => seen.push('hello'),
    });
    const p = c.connect();
    FakeSocket.last.open();
    await p;
    assert.equal(c.connected, true);
    assert.deepEqual(FakeSocket.last.sent ?? [], [], '중계 서버에는 아무 요청도 보내지 않는다');
    const s = FakeSocket.last;
    s.receive({ type: 'hello', schema: SCHEMA, server: 'spoofguard' });
    s.receive({ type: 'meta', schema: SCHEMA, meta: {} });
    s.receive({ type: 'step', t: 0, off: {}, on: {} });
    s.receive({ type: 'event', run: 'on', event: { t: 0, type: 'alarm' } });
    s.receive('JSON 아님');
    s.receive({ type: 'error', message: '서버 오류 문장' });
    s.receive({ type: 'end', runs: {} });
    assert.deepEqual(seen, ['hello', 'meta', 'step0', 'event', 'end']);
    assert.deepEqual(errors, ['서버 메시지를 읽지 못했습니다 (JSON이 아님)', '서버 오류 문장']);
    assert.equal(c.hello.server, 'spoofguard');
    c.close();
    await waitFor(() => c.status === 'closed');
    assert.deepEqual(statuses, ['connecting', 'open', 'streaming', 'open', 'closed']);
    assert.equal(typeof c.simulate, 'undefined', '시뮬레이션 요청은 없다(계산은 브라우저 안 Python이 한다)');
  });

  test('연결 실패·끊김·잘못된 주소·시간 초과는 error', async () => {
    const statuses = [];
    const c = new LiveClient('ws://fake', { WebSocket: FakeSocket, onStatus: (s, d) => statuses.push([s, d]) });
    const p = c.connect();
    FakeSocket.last.fail();
    await assert.rejects(p, /연결하지 못했습니다/);
    assert.equal(c.status, 'error');

    const d = new LiveClient('ws://fake', { WebSocket: FakeSocket });
    const q = d.connect();
    FakeSocket.last.open();
    await q;
    FakeSocket.last.fail(); // 연결 뒤 서버가 죽음
    assert.equal(d.status, 'error');

    await assert.rejects(new LiveClient('http:/nope', { WebSocket: FakeSocket }).connect(), /주소가 올바르지 않습니다/);
    await assert.rejects(new LiveClient('ws://slow', { WebSocket: FakeSocket, timeoutMs: 30 }).connect(), /응답 없음/);
    await assert.rejects(new LiveClient('ws://x', { WebSocket: {} }).connect(), /WebSocket을 쓸 수 없습니다/);
  });
});

async function freePort() {
  const srv = net.createServer();
  await new Promise((r) => srv.listen(0, '127.0.0.1', r));
  const { port } = srv.address();
  await new Promise((r) => srv.close(r));
  return port;
}

const canServe = typeof globalThis.WebSocket === 'function' && pythonHas('websockets', 'spoofguard.server');

describe('실제 Python 중계 서버와 연결', { skip: !canServe && 'Python 가상환경 또는 websockets가 없습니다' }, () => {
  let proc, url, dir, file;
  const lines = readFixture('v2-multi.ndjson').trim().split('\n');

  before(async () => {
    dir = mkdtempSync(join(tmpdir(), 'spoofguard-follow-'));
    file = join(dir, 'run.ndjson');
    writeFileSync(file, `${lines.slice(0, 3).join('\n')}\n`);
    proc = spawn(PY, ['-m', 'spoofguard.server', '--follow', file, '--port', '0'], { cwd: PY_CWD, stdio: ['ignore', 'ignore', 'pipe'] });
    url = await new Promise((resolve, reject) => {
      let buf = '';
      const timer = setTimeout(() => reject(new Error(`서버가 시작되지 않았습니다: ${buf}`)), 20000);
      proc.stderr.setEncoding('utf8');
      proc.stderr.on('data', (d) => {
        buf += d;
        const m = buf.match(/ws:\/\/127\.0\.0\.1:\d+/);
        if (m) { clearTimeout(timer); resolve(m[0]); }
      });
      proc.on('exit', (code) => { clearTimeout(timer); reject(new Error(`서버가 끝났습니다 (${code}): ${buf}`)); });
    });
  });

  after(() => {
    proc?.kill();
    if (dir) rmSync(dir, { recursive: true, force: true });
  });

  test('파일에 쌓인 줄을 먼저 받고, 덧붙는 줄을 이어 받아 v2 로그가 완성된다', async () => {
    const statuses = [], errors = [];
    const b = new LiveLogBuilder();
    let ended = false;
    const c = new LiveClient(url, {
      onStatus: (s) => statuses.push(s), onMessage: (m) => b.push(m),
      onEnd: () => { ended = true; }, onError: (e) => errors.push(e.message),
    });
    await c.connect();
    await waitFor(() => b.frameCount >= 1, 10000, '처음 쌓인 step');
    assert.equal(c.hello?.mode, 'follow');
    appendFileSync(file, `${lines.slice(3).join('\n')}\n`);       // 외부 프로그램이 나머지를 덧붙임
    await waitFor(() => ended, 10000, 'end 메시지');
    const log = b.log;
    assert.equal(b.done, true);
    assert.deepEqual(log, JSON.parse(readFixture('v2-multi.v2.json')));
    assert.deepEqual(errors, []);
    c.close();
    await waitFor(() => c.status === 'closed', 5000, '연결 닫힘');
    assert.deepEqual(statuses, ['connecting', 'open', 'streaming', 'open', 'closed']);
  });

  test('아무도 듣지 않는 포트는 연결 실패', async () => {
    const port = await freePort();
    const statuses = [];
    const c = new LiveClient(`ws://127.0.0.1:${port}`, { onStatus: (s) => statuses.push(s) });
    await assert.rejects(c.connect(), /연결하지 못했습니다/);
    assert.deepEqual(statuses, ['connecting', 'error']);
  });
});
