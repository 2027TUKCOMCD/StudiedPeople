// 계산 창구: 서버 api(POST /api/simulate, /api/curve)를 부른다. 브라우저는 Python을 돌리지 않는다.
// api가 없거나(정적 서버, Claude 아티팩트, 오프라인) 응답하지 않으면 ready가 실패하고,
// 화면은 미리 계산한 데이터(data/replay, data/curve)로 돌아간다.
const HEALTH_TIMEOUT_MS = 6000;
const CALL_TIMEOUT_MS = 120000;
const JOB_POLL_MS = 2000;
const JOB_TIMEOUT_MS = 60 * 60 * 1000;
const PATHS = { simulate: '/simulate', sweep: '/curve' };

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export class ApiError extends Error {
  constructor(message, { status = 0, code = null, retryAfter = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

/** api 주소(기본 'api' = 이 페이지 옆의 /api)를 받아 JSON 요청 함수를 만든다. */
export function apiClient(apiBase = 'api', fetchImpl = (...a) => fetch(...a)) {
  const basePromise = Promise.resolve(apiBase).then((b) => String(b || 'api').replace(/\/+$/, ''));
  return async function request(path, { method = 'GET', body, timeout = CALL_TIMEOUT_MS } = {}) {
    const base = await basePromise;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeout);
    try {
      const res = await fetchImpl(`${base}${path}`, {
        method,
        headers: body === undefined ? undefined : { 'content-type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: ctrl.signal,
        cache: 'no-store',
        credentials: 'same-origin',
      });
      const text = await res.text();
      let data = null;
      try { data = text ? JSON.parse(text) : null; } catch { data = null; }
      if (!res.ok) {
        const msg = data?.error?.message ?? `서버가 요청을 처리하지 못했습니다 (HTTP ${res.status})`;
        throw new ApiError(msg, { status: res.status, code: data?.error?.code ?? null,
          retryAfter: Number(res.headers.get('retry-after')) || null });
      }
      if (data === null) throw new ApiError('서버 응답이 JSON이 아닙니다', { status: res.status, code: 'not_json' });
      return { data, status: res.status, headers: res.headers };
    } catch (err) {
      if (err?.name === 'AbortError') throw new ApiError('서버가 제시간에 응답하지 않았습니다', { code: 'timeout' });
      if (err instanceof ApiError) throw err;
      throw new ApiError(`서버에 연결하지 못했습니다: ${err?.message ?? err}`, { code: 'network' });
    } finally {
      clearTimeout(timer);
    }
  };
}

/** 끝날 때까지 작업을 2초마다 본다. onProgress(job)를 매번 부른다. */
export async function waitJob(request, jobId, { onProgress, timeout = JOB_TIMEOUT_MS, pollMs = JOB_POLL_MS } = {}) {
  const t0 = Date.now();
  for (;;) {
    const { data: job } = await request(`/jobs/${encodeURIComponent(jobId)}`);
    onProgress?.(job);
    if (job.status === 'done') return job;
    if (job.status === 'failed') throw new ApiError(job.error?.message ?? '작업이 실패했습니다', { code: job.error?.code ?? 'failed' });
    if (job.status === 'cancelled') throw new ApiError('작업이 취소됐습니다', { code: 'cancelled' });
    if (Date.now() - t0 > timeout) throw new ApiError('작업이 제시간에 끝나지 않았습니다', { code: 'timeout' });
    await sleep(pollMs);
  }
}

export function createEngine({ apiBase = 'api', unavailable = null, fetchImpl } = {}) {
  const request = apiClient(apiBase, fetchImpl);

  const ready = unavailable
    ? Promise.reject(new Error(unavailable))
    : request('/health', { timeout: HEALTH_TIMEOUT_MS }).then(({ data }) => {
      if (!data?.ok) throw new Error('서버 api가 준비되지 않았습니다');
      return data;
    });
  ready.catch(() => {}); // 쓰는 쪽이 처리한다(처리 안 된 거부 경고를 막음)

  // 같은 요청이 너무 잦으면(429) Retry-After만큼 기다렸다가 다시 보낸다(세 번까지).
  async function post(path, params) {
    for (let attempt = 0; ; attempt += 1) {
      try {
        return await request(path, { method: 'POST', body: params });
      } catch (err) {
        if (err.status === 429 && attempt < 3) { await sleep(1000 * (err.retryAfter ?? 1)); continue; }
        throw err;
      }
    }
  }

  // kind: 'simulate' | 'sweep'. 곡선은 시드가 많으면 api가 작업으로 돌리고 202를 준다 → 끝나면 다시 요청(캐시).
  async function call(kind, params, { onJob } = {}) {
    await ready;
    const path = PATHS[kind];
    if (!path) throw new Error(`알 수 없는 계산: ${kind}`);
    const t0 = performance.now();
    let res = await post(path, params);
    let job = null;
    if (res.status === 202 && res.data?.jobId) {
      job = await waitJob(request, res.data.jobId, { onProgress: onJob });
      res = await post(path, params);
    }
    return {
      data: res.data,
      ms: performance.now() - t0,
      cache: res.headers.get('x-cache'),
      computeMs: Number(res.headers.get('x-compute-ms')) || null,
      job,
    };
  }

  return { ready, call, request };
}
