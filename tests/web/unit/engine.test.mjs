// src/engine.js(서버 api 창구) 단위 테스트: fetch를 흉내 내서 오류 변환, 429 재시도, 202 작업 대기를 본다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, apiClient, createEngine, waitJob } from '../../../src/engine.js';

const json = (status, body, headers = {}) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json', ...headers },
});

/** 경로별 응답 목록을 차례로 돌려주는 가짜 fetch. 받은 요청은 calls에 쌓인다. */
function fakeFetch(routes) {
  const calls = [];
  const fetchImpl = async (url, init = {}) => {
    calls.push({ url, method: init.method ?? 'GET', body: init.body });
    const key = `${init.method ?? 'GET'} ${url}`;
    const list = routes[key];
    if (!list || !list.length) throw new TypeError(`no route: ${key}`);
    const next = list.length > 1 ? list.shift() : list[0];
    return typeof next === 'function' ? next() : next.clone();
  };
  return { fetchImpl, calls };
}

test('apiClient: 오류 응답을 ApiError(한국어 메시지, 코드, Retry-After)로 바꾼다', async () => {
  const { fetchImpl } = fakeFetch({
    'POST api/simulate': [json(400, { error: { code: 'invalid', message: 'rate은(는) 0~10 사이여야 합니다' } })],
    'GET api/health': [json(503, null)],
    'GET api/meta': [() => new Response('<html>', { status: 200 })],
  });
  const request = apiClient('api/', fetchImpl);
  await assert.rejects(request('/simulate', { method: 'POST', body: { rate: 99 } }), (e) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.status, 400);
    assert.equal(e.code, 'invalid');
    assert.match(e.message, /0~10/);
    return true;
  });
  await assert.rejects(request('/health'), (e) => e.status === 503 && /HTTP 503/.test(e.message));
  await assert.rejects(request('/meta'), (e) => e.code === 'not_json');
});

test('apiClient: 연결 실패는 network 코드가 된다', async () => {
  const request = apiClient('api', async () => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(request('/health'), (e) => e.code === 'network' && /연결하지 못했습니다/.test(e.message));
});

test('createEngine: health가 실패하면 ready가 거부되고 call도 거부된다', async () => {
  const { fetchImpl } = fakeFetch({ 'GET api/health': [json(404, { detail: 'Not Found' })] });
  const engine = createEngine({ apiBase: 'api', fetchImpl });
  await assert.rejects(engine.ready);
  await assert.rejects(engine.call('simulate', {}));
});

test('createEngine: unavailable이면 api를 부르지 않는다', async () => {
  const { fetchImpl, calls } = fakeFetch({});
  const engine = createEngine({ unavailable: '아티팩트', fetchImpl });
  await assert.rejects(engine.ready, /아티팩트/);
  assert.equal(calls.length, 0);
});

test('createEngine.call: 429면 Retry-After만큼 기다렸다 다시 보낸다', async () => {
  const { fetchImpl, calls } = fakeFetch({
    'GET api/health': [json(200, { ok: true, codeVersion: 'abc' })],
    'POST api/simulate': [
      json(429, { error: { code: 'rate_limited', message: '잠시 뒤' } }, { 'retry-after': '0' }),
      json(200, { frames: [] }, { 'x-cache': 'miss', 'x-compute-ms': '42' }),
    ],
  });
  const engine = createEngine({ apiBase: Promise.resolve('api'), fetchImpl });
  const info = await engine.ready;
  assert.equal(info.codeVersion, 'abc');
  const res = await engine.call('simulate', { seed: 3 });
  assert.deepEqual(res.data, { frames: [] });
  assert.equal(res.cache, 'miss');
  assert.equal(res.computeMs, 42);
  assert.equal(calls.filter((c) => c.url === 'api/simulate').length, 2);
  assert.equal(JSON.parse(calls.at(-1).body).seed, 3);
});

test('createEngine.call: 곡선이 202(작업)면 끝날 때까지 기다렸다 다시 요청한다', async () => {
  let polls = 0;
  const { fetchImpl, calls } = fakeFetch({
    'GET api/health': [json(200, { ok: true })],
    'POST api/curve': [
      json(202, { jobId: 'j1', status: 'queued' }),
      json(200, { rates: [1, 2] }, { 'x-cache': 'hit' }),
    ],
    'GET api/jobs/j1': [() => {
      polls += 1;
      return json(200, polls < 2 ? { id: 'j1', status: 'running', progress: 0.5 } : { id: 'j1', status: 'done', progress: 1 });
    }],
  });
  const engine = createEngine({ fetchImpl });
  const seen = [];
  // waitJob 기본 간격(2 s)을 피하려고 waitJob을 직접 시험하고, call은 첫 조회에서 끝나는 경우로 본다
  polls = 1;
  const res = await engine.call('sweep', { seeds: 200 }, { onJob: (j) => seen.push(j.status) });
  assert.deepEqual(res.data, { rates: [1, 2] });
  assert.equal(res.cache, 'hit');
  assert.equal(res.job.status, 'done');
  assert.deepEqual(seen, ['done']);
  assert.equal(calls.filter((c) => c.url === 'api/curve').length, 2);
});

test('waitJob: 진행률을 알리고 실패·취소를 ApiError로 바꾼다', async () => {
  const states = [{ status: 'queued' }, { status: 'running', progress: 0.3 }, { status: 'done', result: { runs: 3 } }];
  const seen = [];
  const request = async () => ({ data: states.shift() });
  const job = await waitJob(request, 'x', { onProgress: (j) => seen.push(j.status), pollMs: 1 });
  assert.equal(job.result.runs, 3);
  assert.deepEqual(seen, ['queued', 'running', 'done']);

  const failed = async () => ({ data: { status: 'failed', error: { code: 'crashed', message: '작업 프로세스가 끝났습니다' } } });
  await assert.rejects(waitJob(failed, 'x', { pollMs: 1 }), (e) => e.code === 'crashed' && /끝났습니다/.test(e.message));
  const cancelled = async () => ({ data: { status: 'cancelled' } });
  await assert.rejects(waitJob(cancelled, 'x', { pollMs: 1 }), (e) => e.code === 'cancelled');
  const stuck = async () => ({ data: { status: 'running' } });
  await assert.rejects(waitJob(stuck, 'x', { pollMs: 1, timeout: 5 }), (e) => e.code === 'timeout');
});
