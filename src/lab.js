// 서버 실험과 통계 화면(index.html의 #lab).
// 작업 등록과 진행률(WebSocket, 안 되면 2초 폴링), 실험 결과와 세 조건 비교, 탐지기 비교, 모델·탐지기 매개변수.
// main.js가 서버 api 확인(/api/health)이 성공한 뒤에만 불러온다. api가 없으면(정적 서버, 오프라인) 이 모듈은
// 실행되지 않고 화면은 숨겨진 채로 남는다.

const API_HREF = 'api';            // 새 탭으로 여는 파일 링크의 api 주소(페이지 옆의 /api)
const POLL_MS = 2000;              // WebSocket이 안 될 때 작업 목록을 다시 받는 간격
const JOB_LIMIT = 20;
const EXP_LIMIT = 100;
const LOG_TIMEOUT_MS = 120000;
const FLASH_MS = 4000;
const ACTIVE = new Set(['queued', 'running']);
const STATUS_LABELS = { queued: '대기', running: '실행 중', done: '완료', failed: '실패', cancelled: '취소' };
const DETECTOR_SHORT = { rule: '규칙', cusum: 'CUSUM', fused: '결합', ml: 'ML' };
const SOURCE_LABELS = { package: '패키지 기본값', ml_train: 'ML 학습 작업', calibrate: '탐지기 보정 작업' };
const RESULT_KEYS = ['experimentId', 'modelId', 'paramSetId', 'datasetId', 'runs', 'elapsedS', 'files', 'cacheKey'];
// 처음에 켜 두는 위조 방식(세 조건 비교의 기본). 나머지(가속 틀기 등)는 칩으로 더 켤 수 있다.
const DEFAULT_SPOOFS = ['drift', 'jump', 'none'];
// 위조 속도(rates)를 쓰는 방식. /api/meta의 spoofTypes[].usesRate가 우선이고, meta가 없을 때만 이 목록(sim.RATE_SPOOFS)을 쓴다.
const RATE_SPOOFS = ['drift', 'accel', 'sine', 'stealth', 'jam_spoof'];
const DEFAULT_SCENARIOS = ['headon', 'crossing'];
const DEFAULT_MAX_RUNS = 200000;
// /api/meta를 못 받았을 때 쓰는 이름(서버 sim.py·detectors.py와 같은 표기)
const FALLBACK_META = {
  scenarios: [
    { id: 'headon', label: '정면 조우', core: true },
    { id: 'crossing', label: '횡단', core: true },
    { id: 'overtaking', label: '추월', core: true },
    { id: 'reef', label: '암초 유도', core: true },
    { id: 'multi', label: '다중 선박 (AIS)', core: true },
  ],
  spoofTypes: [
    { id: 'drift', label: '서서히 틀기' },
    { id: 'jump', label: '점프' },
    { id: 'none', label: '없음 (자연 교란만)' },
  ],
  detectors: [
    { id: 'rule', label: '규칙 기반' },
    { id: 'cusum', label: 'CUSUM' },
    { id: 'fused', label: '결합 (규칙 OR CUSUM)' },
    { id: 'ml', label: 'ML (로지스틱 회귀)' },
  ],
  profiles: [
    { id: 'fixed', label: '시연용 고정 교란' },
    { id: 'random', label: '평가용 무작위 교란' },
    { id: 'channel', label: '좁은 수로 교란(무작위 + 수로 조류 바뀜)' },
  ],
};

const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (ch) => `&#${ch.charCodeAt(0)};`);
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
const errText = (err) => String(err?.message || err || '알 수 없는 오류');

let S = null; // 화면 상태(initLab이 만든다)

// ── 시작 ─────────────────────────────────────────────────

/**
 * 서버 실험 화면을 연다. 두 번 불러도 한 번만 시작한다.
 * @param {{ request: Function, openLog: Function, health?: object }} deps
 */
export function initLab({ request, openLog, health = null } = {}) {
  if (S) return S.api;
  const root = $('lab');
  if (!root || typeof request !== 'function') return null;
  S = {
    request,
    openLog: typeof openLog === 'function' ? openLog : null,
    health,
    meta: null,
    jobs: [], jobsLoaded: false, jobsError: false,
    exps: [], expsLoaded: false, expsError: null,
    models: null, modelsError: null, params: null, paramsError: null,
    selected: null,            // 실험 결과 카드에서 고른 실험 id
    cond: new Map(),           // 실험 id → /conditions 응답
    detail: new Map(),         // 실험 id → /experiments/{id} 응답(파일 목록)
    condToken: 0, cmpToken: 0,
    sockets: new Map(),        // 작업 id → { ws, got, done, closing }
    noSocket: new Set(),       // WebSocket이 도중에 끊겨 폴링으로 보는 작업
    wsFailed: typeof WebSocket !== 'function',
    pollTimer: null,
    follow: new Set(),         // 이 화면에서 등록한 작업(끝나면 결과를 연다)
    finished: new Set(),       // 끝남 처리를 한 작업
    flash: null,               // { id, until }
    submitting: false, playing: false, cmpPicked: false,
  };
  S.api = {
    refresh: () => Promise.all([refreshJobs(), refreshExperiments(), refreshVersions()]),
  };

  renderForm();
  bind();
  renderCaption();
  renderJobs();
  renderExpSelects();
  renderVersions();
  root.hidden = false;

  loadMeta();
  refreshJobs();
  refreshExperiments();
  refreshVersions();
  return S.api;
}

/** 진행 중인 요청이 있으면 그것을 기다리고, 그 사이 다시 불렸으면 끝난 뒤 한 번 더 돈다. */
function coalesce(fn) {
  let running = null;
  let again = false;
  return function run() {
    if (running) { again = true; return running; }
    running = (async () => {
      try {
        do { again = false; await fn(); } while (again);
      } finally {
        running = null;
      }
    })();
    return running;
  };
}

// ── 표기 ─────────────────────────────────────────────────

const trimNum = (x, digits) => String(Number(x.toFixed(digits)));
const pctVal = (v) => trimNum(v, Math.abs(v) >= 10 ? 0 : 1); // 10% 이상은 정수, 그 아래는 소수 한 자리
const fmtPct = (rate) => (isNum(rate) ? `${pctVal(rate * 100)}%` : '–');
const fmtCi = (ci) => (Array.isArray(ci) && isNum(ci[0]) && isNum(ci[1]) ? `${pctVal(ci[0] * 100)}~${pctVal(ci[1] * 100)}` : '');
const fmtRuns = (n) => (isNum(n) ? `${n.toLocaleString('ko-KR')}회` : '–');
const fmtP = (p) => (!isNum(p) ? '–' : p < 0.001 ? '<0.001' : p.toPrecision(3));
const fmtSec = (s) => (isNum(s) ? `${trimNum(s, s >= 100 ? 0 : 1)} s` : '–');
const fmtAuc = (v) => (isNum(v) ? v.toFixed(3) : '–');

function fmtPP(diff) {
  if (!isNum(diff)) return '–';
  const shown = pctVal(Math.abs(diff) * 100);
  if (shown === '0') return '0%p';
  return `${diff > 0 ? '+' : '−'}${shown}%p`;
}

function fmtElapsed(s) {
  if (!isNum(s)) return '';
  if (s < 60) return `${trimNum(s, 1)}초`;
  const m = Math.floor(s / 60);
  const r = Math.round(s - m * 60);
  return r ? `${m}분 ${r}초` : `${m}분`;
}

function fmtTime(iso) {
  const d = iso ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return '–';
  const p2 = (n) => String(n).padStart(2, '0');
  return `${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}`;
}

const metaList = (key) => (Array.isArray(S?.meta?.[key]) ? S.meta[key] : FALLBACK_META[key]);
const labelOf = (key, id) => metaList(key).find((x) => x.id === id)?.label ?? String(id ?? '–');
const usesRate = (sp) => {
  const m = metaList('spoofTypes').find((x) => x.id === sp);
  return typeof m?.usesRate === 'boolean' ? m.usesRate : RATE_SPOOFS.includes(sp);
};
const scnLabel = (id) => labelOf('scenarios', id);
const detShort = (id) => DETECTOR_SHORT[id] ?? labelOf('detectors', id);
const profileLabel = (id) => labelOf('profiles', id);
const kindLabel = (id) => (Array.isArray(S?.meta?.jobKinds) ? S.meta.jobKinds.find((k) => k.id === id)?.label : null) ?? String(id);

function spoofLabel(id, rate) {
  const label = labelOf('spoofTypes', id);
  return isNum(rate) ? `${label} ${trimNum(rate, 2)} m/s` : label;
}

function expOptionText(e) {
  const parts = [`#${e.id} ${e.name ?? ''}`.trim(), detShort(e.detectorType), fmtRuns(e.totalRuns)];
  if (e.stale) parts.push('이전 코드');
  return parts.join(' · ');
}

function setStatus(id, text, tone = '') {
  const el = $(id);
  if (!el) return;
  el.textContent = text || '';
  if (tone) el.dataset.tone = tone;
  else delete el.dataset.tone;
}

// ── 머리글 ───────────────────────────────────────────────

function renderCaption() {
  const el = $('labCaption');
  if (!el) return;
  const q = S.health?.queue ?? {};
  const n = (v) => (isNum(v) ? v : '–');
  const parts = [`대기 ${n(q.queued)} · 실행 ${n(q.running)}`];
  const code = String(S.meta?.codeVersion ?? S.health?.codeVersion ?? '').slice(0, 8);
  if (code) parts.push(`코드 ${code}`);
  el.textContent = parts.join(' · ');
  if (S.health?.storage?.warning) {
    const warn = document.createElement('b');
    warn.className = 'lab-warn';
    warn.textContent = ' · 저장 공간이 경고 수준을 넘었습니다';
    el.append(warn);
  }
}

// ── 새 작업 ──────────────────────────────────────────────

async function loadMeta() {
  try {
    const { data } = await S.request('/meta');
    S.meta = data && typeof data === 'object' ? data : null;
  } catch (err) {
    setStatus('labNewStatus', `작업 설정을 불러오지 못해 기본 목록을 씁니다. ${errText(err)}`, 'warn');
  }
  renderForm();
  renderCaption();
  // 이름표(시나리오·탐지기)가 meta를 따르므로 다시 그린다
  renderJobs();
  renderExpSelects();
  renderExpDetail();
  if (S.selected !== null && S.cond.has(S.selected)) renderConditions(S.selected, S.cond.get(S.selected));
  renderVersions(); // 관리자 여부(canActivate)에 따라 "사용" 버튼을 잠근다
}

function chip(name, item, checked) {
  return `<label><input type="checkbox" name="${esc(name)}" value="${esc(item.id)}"${checked ? ' checked' : ''}><span>${esc(item.label)}</span></label>`;
}

function checkedValues(containerId) {
  return [...$(containerId).querySelectorAll('input[type="checkbox"]:checked')].map((i) => i.value);
}

function renderForm() {
  // 이미 그린 체크 상태는 지킨다(meta가 늦게 와서 다시 그릴 때)
  const keep = (id) => ($(id).children.length ? new Set(checkedValues(id)) : null);
  const scnKeep = keep('labScenarios');
  const spKeep = keep('labSpoofs');
  $('labScenarios').innerHTML = metaList('scenarios')
    .map((s) => chip('labScenario', s, scnKeep ? scnKeep.has(s.id) : DEFAULT_SCENARIOS.includes(s.id)))
    .join('');
  $('labSpoofs').innerHTML = metaList('spoofTypes')
    .map((s) => chip('labSpoof', s, spKeep ? spKeep.has(s.id) : DEFAULT_SPOOFS.includes(s.id)))
    .join('');

  fillSelect($('labDetector'), metaList('detectors').map((d) => [d.id, d.label]), 'fused');
  fillSelect($('labProfile'), metaList('profiles').map((p) => [p.id, p.label]), 'fixed');
  updateEstimate();
}

function fillSelect(sel, pairs, fallback) {
  const prev = sel.value;
  sel.replaceChildren(...pairs.map(([v, t]) => new Option(t, v)));
  const values = pairs.map(([v]) => v);
  sel.value = values.includes(prev) ? prev : values.includes(fallback) ? fallback : (values[0] ?? '');
}

const currentKind = () => document.querySelector('input[name="labKind"]:checked')?.value ?? 'experiment';

function switchKind() {
  const kind = currentKind();
  for (const f of document.querySelectorAll('#labForm .lab-form')) f.hidden = f.dataset.kind !== kind;
  setStatus('labNewStatus', '');
  updateEstimate();
}

function parseRates(text) {
  const parts = String(text).split(/[\s,，]+/).filter(Boolean);
  const values = [];
  for (const p of parts) {
    const v = Number(p);
    if (!Number.isFinite(v) || v <= 0 || v > 10) {
      return { values: [], bad: `위조 속도 "${p}"를 읽지 못했습니다. 0보다 크고 10 이하인 수(m/s)를 쉼표로 나눠 적으세요.` };
    }
    if (!values.includes(v)) values.push(v);
  }
  values.sort((a, b) => a - b);
  return { values, bad: null };
}

function readInt(id, lo, hi) {
  const raw = String($(id).value).trim();
  const v = Number(raw);
  return raw !== '' && Number.isInteger(v) && v >= lo && v <= hi ? v : null;
}

function readNum(id, lo, hi) {
  const raw = String($(id).value).trim();
  const v = Number(raw);
  return raw !== '' && Number.isFinite(v) && v >= lo && v <= hi ? v : null;
}

function markInvalid(id, bad) {
  const el = $(id);
  if (bad) el.setAttribute('aria-invalid', 'true');
  else el.removeAttribute('aria-invalid');
}

const maxRuns = () => (isNum(S.meta?.limits?.maxRuns) ? S.meta.limits.maxRuns : DEFAULT_MAX_RUNS);

/** 실험 입력을 읽어 api 매개변수, 오류, 예상 실행 수를 만든다. */
function experimentDraft() {
  const name = $('labExpName').value.trim();
  const desc = $('labExpDesc').value.trim();
  const scenarios = checkedValues('labScenarios');
  const spoofs = checkedValues('labSpoofs');
  const rateSpoofs = spoofs.filter(usesRate);
  const needRates = rateSpoofs.length > 0;
  const rates = parseRates($('labRates').value);
  const seeds = readInt('labSeeds', 1, 500);
  const avoidMode = document.querySelector('input[name="labAvoid"]:checked')?.value ?? 'both';
  const avoidance = { off: [false], on: [true] }[avoidMode] ?? [false, true];

  const errors = [];
  const badName = !name || /[\\/]/.test(name);
  if (!name) errors.push('실험 이름을 적으세요.');
  else if (badName) errors.push('실험 이름에는 / 나 \\ 를 쓸 수 없습니다.');
  if (!scenarios.length) errors.push('시나리오를 하나 이상 고르세요.');
  if (!spoofs.length) errors.push('위조 방식을 하나 이상 고르세요.');
  const badRates = needRates && (!!rates.bad || !rates.values.length);
  if (needRates && rates.bad) errors.push(rates.bad);
  else if (needRates && !rates.values.length) {
    errors.push(`${rateSpoofs.map((sp) => labelOf('spoofTypes', sp)).join(', ')}에는 위조 속도가 하나 이상 있어야 합니다.`);
  }
  if (seeds === null) errors.push('시드 수는 1~500 사이의 정수로 적으세요.');
  markInvalid('labExpName', badName);
  markInvalid('labRates', badRates);
  markInvalid('labSeeds', seeds === null);
  $('labRates').disabled = !needRates;

  const spoofConds = spoofs.reduce((n, sp) => n + (usesRate(sp) ? rates.values.length : 1), 0);
  const runs = scenarios.length * spoofConds * avoidance.length * 2 * (seeds ?? 0);
  const params = {
    name,
    scenarios,
    spoof_types: spoofs,
    seeds: { start: 1, count: seeds },
    avoidance,
    detector: [false, true],
    detector_type: $('labDetector').value || 'fused',
    profile: $('labProfile').value || 'fixed',
  };
  if (needRates) params.rates = rates.values;
  if (desc) params.description = desc;
  return {
    params, errors, runs, noBaseline: spoofs.length > 0 && !spoofs.includes('none'),
    parts: { scenarios: scenarios.length, spoofConds, avoid: avoidance.length, seeds },
  };
}

/** 실험 외 작업의 입력. */
function simpleDraft(kind) {
  const errors = [];
  const int = (id, lo, hi, what) => {
    const v = readInt(id, lo, hi);
    markInvalid(id, v === null);
    if (v === null) errors.push(`${what}는 ${lo.toLocaleString('ko-KR')}~${hi.toLocaleString('ko-KR')} 사이의 정수로 적으세요.`);
    return v;
  };
  const budget = (id) => {
    const v = readNum(id, 0.001, 0.5);
    markInvalid(id, v === null);
    if (v === null) errors.push('오경보 예산은 0.001~0.5 사이의 수로 적으세요(0.05 = 5%).');
    return v;
  };
  let params = {};
  if (kind === 'compare') {
    params = { seeds: int('labJobCmpSeeds', 1, 1000, '시드 수'), avoidance: $('labJobCmpAvoid').checked };
  } else if (kind === 'attacks') {
    params = { seeds: int('labJobAtkSeeds', 1, 500, '시드 수') };
  } else if (kind === 'ml_train') {
    params = { seeds: int('labJobMlSeeds', 8, 400, '시드 수'), budget: budget('labJobMlBudget') };
  } else if (kind === 'calibrate') {
    params = {
      budget: budget('labJobCalBudget'),
      seeds: int('labJobCalSeeds', 20, 2000, '보정 시드 수'),
      validation_seeds: int('labJobCalVal', 20, 2000, '검증 시드 수'),
    };
  } else {
    errors.push('알 수 없는 작업 종류입니다.');
  }
  return { params, errors };
}

function updateEstimate() {
  const est = $('labEstimate');
  const note = $('labEstimateNote');
  const btn = $('labSubmit');
  if (!est || !S) return;
  note.textContent = '';
  delete note.dataset.tone;
  if (currentKind() !== 'experiment') {
    const { errors } = simpleDraft(currentKind());
    est.textContent = errors.length ? errors[0] : '예상 실행 수는 등록하면 서버가 알려 줍니다.';
    if (errors.length) est.dataset.tone = 'error';
    else delete est.dataset.tone;
    btn.disabled = S.submitting || errors.length > 0;
    return;
  }
  const d = experimentDraft();
  if (d.errors.length) {
    est.textContent = d.errors[0];
    est.dataset.tone = 'error';
    btn.disabled = true;
    return;
  }
  const p = d.parts;
  est.innerHTML = `예상 실행 <b class="num">${esc(fmtRuns(d.runs))}</b>`
    + ` <span class="lab-muted">= 시나리오 ${p.scenarios} × 위조 조건 ${p.spoofConds} × 회피 ${p.avoid} × 탐지기 OFF·ON 2 × 시드 ${p.seeds}</span>`;
  const over = d.runs > maxRuns();
  est.dataset.tone = over ? 'error' : '';
  if (over) {
    note.textContent = `한도 ${fmtRuns(maxRuns())}을 넘습니다. 시드나 조건 수를 줄이세요.`;
    note.dataset.tone = 'error';
  } else if (d.noBaseline) {
    note.textContent = '위조 없음을 빼면 기준(①)이 없어 세 조건 비교를 할 수 없습니다.';
    note.dataset.tone = 'warn';
  }
  btn.disabled = S.submitting || over;
}

async function submitJob(e) {
  e.preventDefault();
  if (S.submitting) return;
  const kind = currentKind();
  let params;
  if (kind === 'experiment') {
    const d = experimentDraft();
    if (d.errors.length) { setStatus('labNewStatus', d.errors[0], 'error'); return; }
    if (d.runs > maxRuns()) { setStatus('labNewStatus', `예상 실행 ${fmtRuns(d.runs)}이 한도 ${fmtRuns(maxRuns())}을 넘습니다.`, 'error'); return; }
    params = d.params;
  } else {
    const d = simpleDraft(kind);
    if (d.errors.length) { setStatus('labNewStatus', d.errors[0], 'error'); return; }
    params = d.params;
  }

  S.submitting = true;
  $('labSubmit').disabled = true;
  setStatus('labNewStatus', '등록하는 중…');
  try {
    const { data } = await S.request('/jobs', { method: 'POST', body: { kind, params } });
    const id = String(data?.jobId ?? '');
    if (!id) throw new Error('서버 응답에 작업 번호가 없습니다');
    if (data.reused && data.status === 'done') {
      flashJob(id);
      await refreshJobs();
      if (kind === 'experiment') {
        const exp = await showExperimentOfJob(id, { scroll: true });
        setStatus('labNewStatus', exp
          ? `같은 설정으로 이미 끝난 실험 #${exp.id}이(가) 있어 새로 돌리지 않고 그 결과를 엽니다.`
          : '같은 설정으로 이미 끝난 실험이 있어 새로 돌리지 않습니다.', 'good');
      } else {
        setStatus('labNewStatus', '같은 설정으로 이미 끝난 작업이 있어 새로 돌리지 않습니다. 작업 목록에서 결과 파일을 여세요.', 'good');
      }
    } else {
      S.follow.add(id);
      flashJob(id);
      if (data.reused) {
        setStatus('labNewStatus', '같은 설정의 작업이 이미 대기·실행 중입니다. 작업 목록에서 진행 상황을 봅니다.');
      } else {
        const runs = isNum(data.runsEstimate) ? ` 예상 실행 ${fmtRuns(data.runsEstimate)}입니다.` : '';
        setStatus('labNewStatus', `작업을 등록했습니다.${runs} 진행 상황은 작업 목록에 나옵니다.`, 'good');
      }
      await refreshJobs();
    }
  } catch (err) {
    setStatus('labNewStatus', errText(err), 'error');
  } finally {
    S.submitting = false;
    updateEstimate();
  }
}

// ── 작업 목록 ────────────────────────────────────────────

const refreshJobs = coalesce(async () => {
  const [jobsRes, healthRes] = await Promise.allSettled([
    S.request(`/jobs?limit=${JOB_LIMIT}`),
    S.request('/health', { timeout: 10000 }),
  ]);
  if (healthRes.status === 'fulfilled' && healthRes.value?.data) S.health = healthRes.value.data;
  renderCaption();
  if (jobsRes.status === 'rejected') {
    S.jobsError = true;
    setStatus('labJobsStatus', `작업 목록을 불러오지 못했습니다. ${errText(jobsRes.reason)}`, 'error');
    syncLive();
    return;
  }
  if (S.jobsError) { S.jobsError = false; setStatus('labJobsStatus', ''); }
  const list = jobsRes.value?.data?.jobs;
  const jobs = Array.isArray(list) ? list.filter((j) => j && typeof j.id === 'string') : [];
  const prev = new Map(S.jobs.map((j) => [j.id, j]));
  S.jobs = jobs;
  S.jobsLoaded = true;
  renderJobs();
  for (const j of jobs) {
    const before = prev.get(j.id);
    // 이 화면에서 등록한 작업은 처음 받은 목록에서 이미 끝나 있어도(아주 짧은 작업) 끝남 처리를 한다
    const wasActive = (before && ACTIVE.has(before.status)) || S.follow.has(j.id);
    if (wasActive && !ACTIVE.has(j.status)) onJobFinished(j);
  }
  syncLive();
});

function flashJob(id) {
  S.flash = { id, until: Date.now() + FLASH_MS };
  setTimeout(() => {
    if (S.flash?.id !== id) return;
    S.flash = null;
    document.querySelector(`#labJobs li[data-job-id="${CSS.escape(id)}"]`)?.classList.remove('lab-flash');
  }, FLASH_MS);
}

function jobMessage(j) {
  if (ACTIVE.has(j.status)) {
    const pct = Math.round(Math.max(0, Math.min(1, Number(j.progress) || 0)) * 100);
    const msg = j.cancelRequested ? '취소 요청을 보냈습니다' : (j.message ?? '');
    return j.status === 'running' ? `${pct}%${msg ? ` · ${msg}` : ''}` : msg;
  }
  if (j.status === 'failed') return j.error?.message ?? j.message ?? '작업이 실패했습니다';
  if (j.status === 'cancelled') return j.message ?? '';
  return '';
}

function jobFiles(j) {
  const files = Array.isArray(j.result?.files) ? j.result.files.filter((f) => typeof f === 'string') : [];
  if (j.status !== 'done' || !files.length) return '';
  const sorted = [...files].sort((a, b) => (a === 'report.md' ? -1 : b === 'report.md' ? 1 : 0));
  return sorted.map((f) => {
    const href = `${API_HREF}/jobs/${encodeURIComponent(j.id)}/files/${encodeURIComponent(f)}`;
    const label = f === 'report.md' ? '보고서' : f;
    return `<a href="${esc(href)}" target="_blank" rel="noopener"${f === 'report.md' ? ' class="lab-main-link"' : ''}>${esc(label)}</a>`;
  }).join('');
}

function jobItem(j) {
  const active = ACTIVE.has(j.status);
  const mine = !S.meta?.subject || !j.subject || j.subject === S.meta.subject;
  const meta = [fmtTime(j.createdAt)];
  if (j.status === 'done' && isNum(j.result?.runs)) meta.push(`실행 ${fmtRuns(j.result.runs)}`);
  else if (isNum(j.runsEstimate)) meta.push(`예상 ${fmtRuns(j.runsEstimate)}`);
  const elapsed = isNum(j.result?.elapsedS) ? j.result.elapsedS
    : j.startedAt && j.finishedAt ? (new Date(j.finishedAt) - new Date(j.startedAt)) / 1000 : null;
  if (!active && isNum(elapsed) && elapsed >= 0) meta.push(fmtElapsed(elapsed));
  if (isNum(j.attempts) && j.attempts > 1) meta.push(`시도 ${j.attempts}번째`);
  if (!mine) meta.push(`등록 ${j.subject}`);

  const pct = Math.max(0, Math.min(1, Number(j.progress) || 0)) * 100;
  const msg = jobMessage(j);
  const actions = [];
  if (active && mine) {
    actions.push(`<button type="button" class="lab-small" data-action="cancel" data-id="${esc(j.id)}"${j.cancelRequested ? ' disabled' : ''}>취소</button>`);
  }
  if (j.status === 'done' && j.kind === 'experiment' && isNum(j.result?.experimentId)) {
    actions.push(`<button type="button" class="lab-small" data-action="result" data-id="${esc(j.id)}" data-exp="${j.result.experimentId}">결과</button>`);
  }
  const files = jobFiles(j);
  const flash = S.flash && S.flash.id === j.id && Date.now() < S.flash.until;
  return `<li data-job-id="${esc(j.id)}" data-status="${esc(j.status)}"${flash ? ' class="lab-flash"' : ''}>
    <div class="lab-job-top">
      <span class="lab-job-label">${esc(j.label || kindLabel(j.kind))}</span>
      <span class="lab-state" data-status="${esc(j.status)}">${esc(STATUS_LABELS[j.status] ?? j.status)}</span>
    </div>
    <div class="lab-job-meta">${esc(meta.join(' · '))}</div>
    ${active ? `<div class="lab-progress" role="progressbar" aria-label="진행률" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(pct)}"><i style="width:${pct.toFixed(1)}%"></i></div>` : ''}
    <div class="lab-job-msg"${j.status === 'failed' ? ' data-tone="error"' : ''}${msg ? '' : ' hidden'}>${esc(msg)}</div>
    ${actions.length || files ? `<div class="lab-job-actions">${actions.join('')}${files ? `<span class="lab-files">${files}</span>` : ''}</div>` : ''}
  </li>`;
}

function renderJobs() {
  const list = $('labJobs');
  if (!list) return;
  // 다시 그려도 키보드 초점이 같은 버튼에 남게 한다
  const focused = document.activeElement?.closest?.('#labJobs [data-action]');
  const focusKey = focused ? `${focused.dataset.action}|${focused.dataset.id}` : null;
  if (!S.jobsLoaded) {
    list.innerHTML = '<li class="lab-empty">작업 목록을 불러오는 중…</li>';
  } else if (!S.jobs.length) {
    list.innerHTML = '<li class="lab-empty">아직 작업이 없습니다. 새 작업에서 등록하세요.</li>';
  } else {
    list.innerHTML = S.jobs.map(jobItem).join('');
  }
  if (focusKey) {
    const [action, id] = focusKey.split('|');
    const again = [...list.querySelectorAll('[data-action]')].find((b) => b.dataset.action === action && b.dataset.id === id);
    if (again && !again.disabled) again.focus({ preventScroll: true });
  }
}

/** WebSocket 메시지로 한 작업만 고친다. 상태가 바뀌면 목록을 다시 그린다. */
function patchJob(id, patch) {
  const job = S.jobs.find((j) => j.id === id);
  if (!job) return null;
  const statusChanged = patch.status !== undefined && patch.status !== job.status;
  for (const [k, v] of Object.entries(patch)) if (v !== undefined) job[k] = v;
  const li = document.querySelector(`#labJobs li[data-job-id="${CSS.escape(id)}"]`);
  if (statusChanged || !li) { renderJobs(); return job; }
  const bar = li.querySelector('.lab-progress');
  if (bar) {
    const pct = Math.max(0, Math.min(1, Number(job.progress) || 0)) * 100;
    bar.querySelector('i').style.width = `${pct.toFixed(1)}%`;
    bar.setAttribute('aria-valuenow', String(Math.round(pct)));
  }
  const msgEl = li.querySelector('.lab-job-msg');
  const msg = jobMessage(job);
  msgEl.textContent = msg;
  msgEl.hidden = !msg;
  return job;
}

async function cancelJob(id, btn) {
  btn.disabled = true;
  try {
    const { data } = await S.request(`/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' });
    if (data?.status === 'cancelled') patchJob(id, { status: 'cancelled', message: '취소했습니다' });
    else patchJob(id, { cancelRequested: true });
    setStatus('labJobsStatus', data?.status === 'cancelled' ? '작업을 취소했습니다.' : '취소를 요청했습니다. 지금 계산 중인 묶음이 끝나면 멈춥니다.');
    await refreshJobs();
  } catch (err) {
    setStatus('labJobsStatus', errText(err), 'error');
    btn.disabled = false;
    refreshJobs();
  }
}

function onJobFinished(job) {
  if (S.finished.has(job.id)) return;
  S.finished.add(job.id);
  const followed = S.follow.has(job.id);
  S.follow.delete(job.id);
  if (job.kind === 'experiment') {
    refreshExperiments().then(() => {
      if (followed && job.status === 'done') {
        showExperimentOfJob(job.id, { scroll: false }).then((exp) => {
          if (exp) setStatus('labNewStatus', `실험 #${exp.id} ${exp.name ?? ''} 결과를 실험 결과에 열었습니다.`, 'good');
        });
      }
    });
  }
  if (job.kind === 'ml_train' || job.kind === 'calibrate') refreshVersions();
  if (followed && job.status === 'failed') {
    setStatus('labNewStatus', `작업이 실패했습니다. ${job.error?.message ?? job.message ?? ''}`.trim(), 'error');
  } else if (followed && job.status === 'done' && job.kind !== 'experiment') {
    const hint = job.kind === 'ml_train' || job.kind === 'calibrate'
      ? ' 새 버전은 아래 모델과 탐지기 매개변수에서 사용을 눌러야 적용됩니다.' : ' 작업 목록에서 보고서를 열 수 있습니다.';
    setStatus('labNewStatus', `작업이 끝났습니다.${hint}`, 'good');
  }
}

// ── 실시간 진행률 (WebSocket, 안 되면 폴링) ───────────────

function wsUrl(id) {
  // api 링크(API_HREF)처럼 페이지 기준 상대 경로로 만든다. 페이지가 / 아래에 있으면 ws(s)://<host>/ws/jobs/<id>
  const url = new URL(`ws/jobs/${encodeURIComponent(id)}`, document.baseURI);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  return url.href;
}

function pickResult(r) {
  if (!r || typeof r !== 'object') return null;
  const out = {};
  for (const k of RESULT_KEYS) if (k in r) out[k] = r[k];
  return out;
}

function openSocket(id) {
  let ws;
  try {
    ws = new WebSocket(wsUrl(id));
  } catch {
    S.wsFailed = true;
    return;
  }
  const entry = { ws, got: false, done: false, closing: false };
  S.sockets.set(id, entry);
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    entry.got = true;
    if (msg?.type === 'error') {
      // 그런 작업이 없다: 이 작업은 목록 폴링으로 본다
      entry.done = true;
      S.noSocket.add(id);
      closeSocket(id);
      refreshJobs();
      return;
    }
    if (msg?.type !== 'job' || msg.id !== id || typeof msg.status !== 'string') return;
    const before = S.jobs.find((j) => j.id === id)?.status;
    const patch = { status: msg.status, progress: msg.progress, message: msg.message ?? undefined };
    if (msg.status === 'done' && msg.result) patch.result = pickResult(msg.result);
    if (msg.status === 'failed') patch.error = msg.error ?? null;
    const job = patchJob(id, patch);
    if (!ACTIVE.has(msg.status)) {
      entry.done = true;
      closeSocket(id);
      if (job && ((before && ACTIVE.has(before)) || S.follow.has(id))) onJobFinished(job);
      refreshJobs();
    }
  };
  ws.onclose = () => {
    if (S.sockets.get(id) === entry) S.sockets.delete(id);
    if (entry.closing || entry.done) return;
    // 예상하지 못한 끊김: 처음부터 안 되면(프록시·인증) WebSocket을 접고, 도중에 끊기면 이 작업만 폴링으로 본다
    if (!entry.got) S.wsFailed = true;
    else S.noSocket.add(id);
    syncLive();
  };
}

function closeSocket(id) {
  const entry = S.sockets.get(id);
  if (!entry) return;
  entry.closing = true;
  S.sockets.delete(id);
  try { entry.ws.close(); } catch { /* 이미 닫힘 */ }
}

/** 진행 중인 작업마다 WebSocket을 열고, 없는 작업은 닫는다. WebSocket이 없는 작업이 있으면 폴링한다. */
function syncLive() {
  const active = S.jobs.filter((j) => ACTIVE.has(j.status));
  const ids = new Set(active.map((j) => j.id));
  for (const id of [...S.sockets.keys()]) if (!ids.has(id)) closeSocket(id);
  if (!S.wsFailed) {
    for (const j of active) if (!S.sockets.has(j.id) && !S.noSocket.has(j.id)) openSocket(j.id);
  }
  const needPoll = active.some((j) => !S.sockets.has(j.id));
  if (needPoll && !S.pollTimer) {
    S.pollTimer = setTimeout(() => { S.pollTimer = null; refreshJobs(); }, POLL_MS);
  } else if (!needPoll && S.pollTimer) {
    clearTimeout(S.pollTimer);
    S.pollTimer = null;
  }
}

// ── 실험 결과 ────────────────────────────────────────────

const refreshExperiments = coalesce(async () => {
  try {
    const { data } = await S.request(`/experiments?limit=${EXP_LIMIT}`);
    const list = Array.isArray(data?.experiments) ? data.experiments.filter((e) => e && isNum(e.id)) : [];
    S.exps = list.sort((a, b) => String(b.createdAt ?? '').localeCompare(String(a.createdAt ?? '')) || b.id - a.id);
    S.expsLoaded = true;
    S.expsError = null;
  } catch (err) {
    S.expsError = errText(err);
  }
  renderExpSelects();
  const ids = S.exps.map((e) => e.id);
  if (S.selected === null || !ids.includes(S.selected)) {
    if (ids.length) selectExperiment(ids[0]);
    else { S.selected = null; renderExpDetail(); }
  } else {
    renderExpDetail();
  }
});

function renderExpSelects() {
  const sel = $('labExpSelect');
  const a = $('labCmpA');
  const b = $('labCmpB');
  if (!sel) return;
  const opts = S.exps.map((e) => [String(e.id), expOptionText(e)]);
  const empty = S.expsLoaded ? '실험 없음' : '불러오는 중…';
  for (const el of [sel, a, b]) {
    const prev = el.value;
    el.replaceChildren(...(opts.length ? opts.map(([v, t]) => new Option(t, v)) : [new Option(empty, '')]));
    if (opts.some(([v]) => v === prev)) el.value = prev;
    el.disabled = !opts.length;
  }
  if (S.selected !== null && opts.some(([v]) => v === String(S.selected))) sel.value = String(S.selected);
  $('labCmpRun').disabled = opts.length < 2;
  // 탐지기 비교 기본값: B = 가장 최근 실험, A = 탐지기 종류가 다른 가장 최근 실험(없으면 그다음 실험)
  if (!S.cmpPicked && S.exps.length >= 2) {
    const [first] = S.exps;
    const other = S.exps.find((e) => e.id !== first.id && e.detectorType !== first.detectorType) ?? S.exps[1];
    a.value = String(other.id);
    b.value = String(first.id);
  }
  setStatus('labExpListStatus', S.expsError ? `실험 목록을 불러오지 못했습니다. ${S.expsError}` : '', 'error');
}

async function showExperimentOfJob(jobId, { scroll = false } = {}) {
  const find = () => {
    const job = S.jobs.find((j) => j.id === jobId);
    const expId = job?.result?.experimentId;
    return S.exps.find((e) => e.jobId === jobId || (isNum(expId) && e.id === expId)) ?? null;
  };
  let exp = find();
  if (!exp) {
    await refreshExperiments();
    exp = find();
  }
  if (exp) selectExperiment(exp.id, { scroll });
  return exp;
}

function selectExperiment(id, { scroll = false } = {}) {
  S.selected = id;
  const sel = $('labExpSelect');
  if (sel.value !== String(id)) sel.value = String(id);
  renderExpDetail();
  loadExpDetail(id);
  loadConditions(id);
  if (scroll) $('labExpCard').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
}

function configSummary(cfg) {
  if (!cfg || typeof cfg !== 'object') return '';
  const parts = [];
  if (Array.isArray(cfg.scenarios)) parts.push(`시나리오 ${cfg.scenarios.map(scnLabel).join(', ')}`);
  if (Array.isArray(cfg.spoof_types)) {
    const rates = Array.isArray(cfg.rates) ? cfg.rates.filter(isNum) : [];
    parts.push(`위조 ${cfg.spoof_types.map((sp) => (usesRate(sp) && rates.length
      ? `${labelOf('spoofTypes', sp)}(${rates.map((r) => trimNum(r, 2)).join(', ')} m/s)` : labelOf('spoofTypes', sp))).join(', ')}`);
  }
  if (Array.isArray(cfg.avoidance)) parts.push(`회피 ${cfg.avoidance.map((v) => (v ? '켬' : '끔')).join('·')}`);
  const seeds = cfg.seeds;
  const nSeeds = Array.isArray(seeds) ? seeds.length : isNum(seeds?.count) ? seeds.count : null;
  if (nSeeds !== null) parts.push(`시드 ${nSeeds}개`);
  return parts.join(' · ');
}

function renderExpDetail() {
  const box = $('labExpInfo');
  if (!box) return;
  const exp = S.exps.find((e) => e.id === S.selected);
  if (!exp) {
    box.innerHTML = S.expsLoaded && !S.exps.length
      ? '<p class="lab-muted">아직 실험이 없습니다. 새 작업에서 실험을 등록하면 여기에 결과가 나옵니다.</p>'
      : '';
    $('labCond').innerHTML = '';
    return;
  }
  const meta = [
    fmtTime(exp.createdAt),
    `실행 ${fmtRuns(exp.totalRuns)}`,
    fmtElapsed(exp.elapsedS),
    `탐지기 ${detShort(exp.detectorType)}`,
    profileLabel(exp.profile),
    isNum(exp.paramSetId) ? `매개변수 #${exp.paramSetId}` : '',
    isNum(exp.modelId) ? `모델 #${exp.modelId}` : '',
  ].filter(Boolean).join(' · ');
  const highlights = Array.isArray(exp.highlights) ? exp.highlights.filter((h) => typeof h === 'string') : [];
  const detail = S.detail.get(exp.id);
  const hasReport = Array.isArray(detail?.files) ? detail.files.includes('report.md') : null;
  const base = `${API_HREF}/experiments/${encodeURIComponent(exp.id)}`;
  const links = [
    hasReport ? `<a class="lab-main-link" href="${esc(`${base}/files/report.md`)}" target="_blank" rel="noopener">보고서</a>` : '',
    `<a href="${esc(`${base}/runs?format=csv`)}" download>runs.csv</a>`,
    `<a href="${esc(`${base}/stats?format=csv`)}" download>summary.csv</a>`,
  ].filter(Boolean).join('');
  box.innerHTML = `
    <p class="lab-exp-meta">${esc(meta)}</p>
    ${configSummary(exp.config) ? `<p class="lab-exp-meta">${esc(configSummary(exp.config))}</p>` : ''}
    ${exp.description ? `<p class="lab-exp-desc">${esc(exp.description)}</p>` : ''}
    ${exp.stale ? `<p class="lab-note" data-tone="warn">이 실험은 지금과 다른 코드(${esc(String(exp.codeVersion ?? '').slice(0, 8))})로 계산했습니다. 표의 숫자는 그대로 볼 수 있지만, 실행 로그는 지금 코드로 다시 만들 수 없어 재생이 안 될 수 있습니다.</p>` : ''}
    ${highlights.length ? `<ul class="lab-highlights">${highlights.map((h) => `<li>${esc(h)}</li>`).join('')}</ul>` : ''}
    <div class="lab-links"><span class="lab-muted">내려받기</span>${links}</div>`;
}

async function loadExpDetail(id) {
  if (S.detail.has(id)) return;
  try {
    const { data } = await S.request(`/experiments/${encodeURIComponent(id)}`);
    S.detail.set(id, data);
  } catch {
    S.detail.set(id, { files: null }); // 파일 목록을 몰라도 CSV 링크는 그대로 둔다
  }
  if (S.selected === id) renderExpDetail();
}

async function loadConditions(id) {
  const token = ++S.condToken;
  const box = $('labCond');
  if (S.cond.has(id)) { renderConditions(id, S.cond.get(id)); return; }
  box.innerHTML = '<p class="lab-muted">세 조건 비교를 계산하는 중…</p>';
  try {
    const { data } = await S.request(`/experiments/${encodeURIComponent(id)}/conditions`);
    S.cond.set(id, data);
    if (token === S.condToken) renderConditions(id, data);
  } catch (err) {
    if (token !== S.condToken) return;
    box.innerHTML = `<p class="lab-note" data-tone="error">세 조건 비교를 불러오지 못했습니다. ${esc(errText(err))}</p>`;
  }
}

function propCell(P) {
  if (!P || !isNum(P.rate)) return '<td class="n">–</td>';
  const ci = fmtCi(P.ci95);
  return `<td class="n" title="${esc(`${P.k}/${P.n}회${ci ? ` · 95% 신뢰구간 ${ci}%` : ''}`)}">${fmtPct(P.rate)}${ci ? `<small>(${ci})</small>` : ''}</td>`;
}

function rateCell(P, what) {
  if (!P || !isNum(P.rate)) return '<td class="n">–</td>';
  const ci = fmtCi(P.ci95);
  return `<td class="n" title="${esc(`${what} ${P.k}/${P.n}회${ci ? ` · 95% 신뢰구간 ${ci}%` : ''}`)}">${fmtPct(P.rate)}</td>`;
}

function diffCell(v, kind) {
  const text = fmtPP(v);
  let cls = '';
  if (isNum(v) && text !== '0%p') {
    if (kind === 'defense') cls = v > 0 ? 'lab-good' : 'lab-bad';
    else if (v > 0) cls = 'lab-bad';
  }
  return `<td class="n${cls ? ` ${cls}` : ''}">${text}</td>`;
}

function pCell(M, seeds) {
  if (!M || !isNum(M.p)) return '<td class="n">–</td>';
  const title = `같은 시드 ${isNum(seeds) ? `${seeds}쌍` : ''} 중 ②에서만 충돌 ${M.onlyA}건, ③에서만 충돌 ${M.onlyB}건 (McNemar 정확 검정)`;
  return `<td class="n${M.p < 0.05 ? ' lab-sig' : ''}" title="${esc(title)}">${fmtP(M.p)}</td>`;
}

function playButtons(r) {
  const runs = r.exampleRuns ?? {};
  const btn = (key, mark, what) => {
    const id = runs[key];
    if (!isNum(id)) return `<button type="button" class="lab-small" disabled title="${esc(`${what} 실행이 없습니다`)}">${mark} 재생</button>`;
    return `<button type="button" class="lab-small" data-action="play" data-run="${id}" title="${esc(`${what}의 대표 시드(충돌한 시드가 있으면 그 시드)를 위 리플레이에 엽니다 · 실행 #${id}`)}">${mark} 재생</button>`;
  };
  return `<td class="lab-play">${btn('spoofOff', '②', '위조·탐지기 없음')}${btn('spoofOn', '③', '위조·탐지기 있음')}</td>`;
}

function renderConditions(expId, data) {
  const box = $('labCond');
  if (S.selected !== expId) return;
  const rows = Array.isArray(data?.rows) ? data.rows : [];
  const missing = Array.isArray(data?.missing) ? data.missing.filter((m) => typeof m === 'string') : [];
  const head = '<h4 class="lab-subhead">세 조건 비교</h4>';
  if (missing.length) {
    box.innerHTML = `${head}<p class="lab-note" data-tone="warn">이 실험에는 ${esc(missing.join(', '))} 실행이 없어 세 조건(① 위조 없음, ② 위조·탐지기 없음, ③ 위조·탐지기 있음)을 비교할 수 없습니다.
      새 작업에서 위조 방식에 없음(자연 교란만)을 넣어 다시 실험하세요. 이 화면에서 등록하는 실험은 탐지기 OFF·ON을 함께 돌립니다.</p>`;
    return;
  }
  if (!rows.length) {
    box.innerHTML = `${head}<p class="lab-note">비교할 위조 조건이 없습니다.</p>`;
    return;
  }
  // 같은 시나리오에 임계값이 여러 개면 행마다, 시나리오마다 하나씩(해역별 보정값)이면 시나리오 칸에 표시한다
  const thresholds = new Set(rows.map((r) => r.threshold).filter(isNum));
  const thrByScn = new Map();
  for (const r of rows) {
    if (!isNum(r.threshold)) continue;
    if (!thrByScn.has(r.scenario)) thrByScn.set(r.scenario, new Set());
    thrByScn.get(r.scenario).add(r.threshold);
  }
  const multiThr = [...thrByScn.values()].some((s) => s.size > 1);
  const perScnThr = !multiThr && thresholds.size > 1;
  let prevScn = null;
  const body = rows.map((r) => {
    const first = r.scenario !== prevScn;
    prevScn = r.scenario;
    const c = r.collision ?? {};
    let spoof = esc(spoofLabel(r.spoofType, r.rate));
    if (multiThr && isNum(r.threshold)) spoof += `<small>임계 ${esc(trimNum(r.threshold, 2))} m</small>`;
    let scn = first ? esc(scnLabel(r.scenario)) : '';
    if (first && perScnThr && thrByScn.has(r.scenario)) {
      scn += `<small>임계 ${esc(trimNum([...thrByScn.get(r.scenario)][0], 2))} m</small>`;
    }
    return `<tr${first ? ' class="lab-group"' : ''}>
      <th scope="row">${scn}</th>
      <td>${spoof}</td>
      <td>${r.avoidance ? '켬' : '끔'}</td>
      ${propCell(c.none)}${propCell(c.spoofOff)}${propCell(c.spoofOn)}
      ${diffCell(r.spoofEffect, 'spoof')}${diffCell(r.defenseEffect, 'defense')}
      ${pCell(r.pairDefense, r.seeds)}
      ${rateCell(r.detection, '탐지')}
      <td class="n">${fmtSec(r.detectDelayMedian)}</td>
      ${rateCell(r.falseAlarm, '오경보')}
      ${playButtons(r)}
    </tr>`;
  }).join('');
  const thrNote = thresholds.size === 1 ? ` · 탐지기 임계값 ${trimNum([...thresholds][0], 2)} m`
    : perScnThr ? ' · 탐지기 임계값은 시나리오마다 보정값' : '';
  const seedSet = new Set(rows.map((r) => r.seeds).filter(isNum));
  const seedNote = seedSet.size === 1 ? ` · 조건마다 시드 ${[...seedSet][0]}개` : '';
  box.innerHTML = `${head}
    <p class="lab-muted lab-cap">충돌률과 95% 신뢰구간(괄호)${esc(seedNote)}${esc(thrNote)}</p>
    <div class="table-wrap"><table class="lab-table lab-cond">
      <thead>
        <tr>
          <th scope="col" rowspan="2">시나리오</th>
          <th scope="col" rowspan="2">위조</th>
          <th scope="col" rowspan="2">회피</th>
          <th scope="colgroup" colspan="3" class="lab-grp">충돌률</th>
          <th scope="col" rowspan="2" class="n">위조의 영향<small>②−①</small></th>
          <th scope="col" rowspan="2" class="n">방어 효과<small>②−③</small></th>
          <th scope="col" rowspan="2" class="n">짝 비교 p<small>②와 ③</small></th>
          <th scope="col" rowspan="2" class="n">탐지율<small>③</small></th>
          <th scope="col" rowspan="2" class="n">탐지 지연<small>중앙값</small></th>
          <th scope="col" rowspan="2" class="n">오경보율<small>위조 없음</small></th>
          <th scope="col" rowspan="2">재생</th>
        </tr>
        <tr>
          <th scope="col" class="n">① 위조 없음</th>
          <th scope="col" class="n">② 위조·탐지기 없음</th>
          <th scope="col" class="n">③ 위조·탐지기 있음</th>
        </tr>
      </thead>
      <tbody>${body}</tbody>
    </table></div>
    <p class="lab-status" id="labPlayStatus" role="status"></p>
    <p class="lab-explain">① 위조 없음은 GPS 위조 없이 자연 교란만 받은 실행(탐지기 없음), ② 위조·탐지기 없음은 같은 위조를 받고 GPS를 그대로 믿은 실행,
      ③ 위조·탐지기 있음은 같은 위조를 받고 탐지기가 경보를 내면 추측항법으로 바꾼 실행입니다. 세 조건은 같은 시드(같은 잡음)로 돌립니다.
      위조의 영향은 ②−①, 방어 효과는 ②−③이며 단위는 퍼센트포인트(%p)입니다. 짝 비교 p는 같은 시드끼리 ②와 ③의 충돌 여부를 맞대어 본
      McNemar 정확 검정의 p값입니다. 작을수록 두 조건의 차이를 우연으로 보기 어렵고, 0.05 미만은 굵게 표시합니다(칸에 마우스를 올리면 한쪽만 충돌한 수가 나옵니다).
      오경보율은 위조 없는 실행에서 탐지기가 경보를 낸 비율입니다. 재생은 그 조건의 대표 시드(충돌한 시드가 있으면 그 시드)를 위 리플레이에 열고,
      리플레이는 같은 시드의 탐지기 OFF와 ON을 나란히 보여 줍니다.</p>`;
}

// 실행 로그는 캐시에 없으면 api가 다시 계산하므로 계산 요청 한도(429)에 걸릴 수 있다. Retry-After만큼 기다려 두 번까지 다시 보낸다.
async function withRetry(fn) {
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await fn();
    } catch (err) {
      if (err?.status !== 429 || attempt >= 2) throw err;
      await new Promise((r) => setTimeout(r, 1000 * Math.min(10, err.retryAfter ?? 1)));
    }
  }
}

async function playRun(btn) {
  if (S.playing || !S.openLog) return;
  const runId = Number(btn.dataset.run);
  const expId = S.selected;
  if (!Number.isInteger(runId)) return;
  S.playing = true;
  const label = btn.textContent;
  btn.textContent = '불러오는 중…';
  btn.disabled = true;
  btn.setAttribute('aria-busy', 'true');
  setStatus('labPlayStatus', `실행 #${runId} 로그를 불러오는 중입니다.`);
  try {
    const { data } = await withRetry(() => S.request(`/runs/${encodeURIComponent(runId)}/log`, { timeout: LOG_TIMEOUT_MS }));
    S.openLog(data, `실험 #${expId} 실행 #${runId}`);
    setStatus('labPlayStatus', `실험 #${expId} 실행 #${runId}을(를) 위 리플레이에 열었습니다.`, 'good');
  } catch (err) {
    setStatus('labPlayStatus', `실행 #${runId}을(를) 열지 못했습니다. ${errText(err)}`, 'error');
  } finally {
    btn.textContent = label;
    btn.disabled = false;
    btn.removeAttribute('aria-busy');
    S.playing = false;
  }
}

// ── 탐지기 비교 ──────────────────────────────────────────

async function runCompare() {
  const a = Number($('labCmpA').value);
  const b = Number($('labCmpB').value);
  if (!a || !b) { setStatus('labCmpStatus', '실험을 두 개 고르세요.', 'error'); return; }
  if (a === b) { setStatus('labCmpStatus', '서로 다른 두 실험을 고르세요.', 'error'); return; }
  const token = ++S.cmpToken;
  const btn = $('labCmpRun');
  btn.disabled = true;
  setStatus('labCmpStatus', '비교하는 중…');
  try {
    const { data } = await S.request(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
    if (token !== S.cmpToken) return;
    setStatus('labCmpStatus', '');
    renderCompare(data);
  } catch (err) {
    if (token !== S.cmpToken) return;
    $('labCmpResult').innerHTML = '';
    setStatus('labCmpStatus', errText(err), 'error');
  } finally {
    if (token === S.cmpToken) btn.disabled = S.exps.length < 2;
  }
}

function cmpCell(P, delay) {
  if (!P || !isNum(P.rate)) return '<td class="n">–</td>';
  const ci = fmtCi(P.ci95);
  const title = `${P.k}/${P.n}회${ci ? ` · 95% 신뢰구간 ${ci}%` : ''}${isNum(delay) ? ` · 탐지 지연 중앙값 ${fmtSec(delay)}` : ''}`;
  return `<td class="n" title="${esc(title)}">${fmtPct(P.rate)}${ci ? `<small>(${ci})</small>` : ''}</td>`;
}

function renderCompare(data) {
  const box = $('labCmpResult');
  const rows = Array.isArray(data?.rows) ? data.rows : [];
  const side = (e, thr) => {
    if (!e) return '–';
    return `#${e.id} ${e.name ?? ''} · ${detShort(e.detectorType)}${isNum(thr) ? ` · 임계 ${trimNum(thr, 2)} m` : ''}`;
  };
  const sameType = data?.a && data?.b && data.a.detectorType === data.b.detectorType;
  const body = rows.map((r) => {
    const cond = `${scnLabel(r.scenario)} · ${spoofLabel(r.spoofType, r.rate)} · 회피 ${r.avoidance ? '켬' : '끔'}`;
    const measure = r.measure === 'false_alarm' ? '오경보율' : '탐지율';
    const m = r.mcnemar;
    const what = r.measure === 'false_alarm' ? '경보' : '탐지';
    const pairTitle = m ? `같은 시드 ${r.n}쌍 중 A만 ${what} ${m.onlyA}건, B만 ${what} ${m.onlyB}건` : '';
    const pTitle = m ? `보정 전 p ${fmtP(m.p)} · Holm 보정 p ${fmtP(m.pHolm)}` : '';
    return `<tr>
      <th scope="row">${esc(cond)}</th>
      <td>${measure}</td>
      ${cmpCell(r.a, r.delayMedianA)}${cmpCell(r.b, r.delayMedianB)}
      <td class="n"${pairTitle ? ` title="${esc(pairTitle)}"` : ''}>${m ? esc(`${m.onlyA} / ${m.onlyB}`) : '–'}</td>
      <td class="n${m && isNum(m.pHolm) && m.pHolm < 0.05 ? ' lab-sig' : ''}"${pTitle ? ` title="${esc(pTitle)}"` : ''}>${m ? fmtP(m.pHolm) : '–'}</td>
    </tr>`;
  }).join('');
  box.innerHTML = `
    <dl class="lab-pair">
      <div><dt>A</dt><dd>${esc(side(data?.a, data?.thresholdA))}</dd></div>
      <div><dt>B</dt><dd>${esc(side(data?.b, data?.thresholdB))}</dd></div>
      <div><dt>짝</dt><dd>같은 조건·같은 시드 ${esc(isNum(data?.pairs) ? `${data.pairs.toLocaleString('ko-KR')}쌍` : '–')}</dd></div>
    </dl>
    ${sameType ? `<p class="lab-note" data-tone="warn">두 실험의 탐지기 종류가 같습니다(${esc(detShort(data.a.detectorType))}). 탐지기 종류만 다르게 한 실험끼리 비교해야 탐지기 차이를 볼 수 있습니다.</p>` : ''}
    ${rows.length ? `<div class="table-wrap"><table class="lab-table lab-cmp">
      <thead><tr>
        <th scope="col">조건</th><th scope="col">지표</th><th scope="col" class="n">A</th><th scope="col" class="n">B</th>
        <th scope="col" class="n">A만 / B만</th><th scope="col" class="n">p (Holm)</th>
      </tr></thead>
      <tbody>${body}</tbody>
    </table></div>` : '<p class="lab-note">비교할 조건이 없습니다.</p>'}`;
}

// ── 모델과 탐지기 매개변수 ───────────────────────────────

const refreshVersions = coalesce(async () => {
  const [m, p] = await Promise.allSettled([S.request('/models'), S.request('/params')]);
  if (m.status === 'fulfilled') {
    S.models = Array.isArray(m.value?.data?.models) ? m.value.data.models : [];
    S.modelsError = null;
  } else {
    S.modelsError = errText(m.reason);
  }
  if (p.status === 'fulfilled') {
    S.params = Array.isArray(p.value?.data?.paramSets) ? p.value.data.paramSets : [];
    S.paramsError = null;
  } else {
    S.paramsError = errText(p.reason);
  }
  renderVersions();
});

function stateCell(row, kind) {
  if (row.active) return '<td><span class="badge lab-active">활성</span></td>';
  // 서버가 관리자만 바꾸게 했으면(SPOOFGUARD_ADMINS) 버튼을 잠근다. 눌러도 서버가 403으로 거절한다.
  if (S.meta?.canActivate === false) {
    return '<td><button type="button" class="lab-small" disabled title="관리자만 바꿀 수 있습니다">사용</button></td>';
  }
  return `<td><button type="button" class="lab-small" data-action="activate" data-kind="${kind}" data-id="${esc(row.id)}">사용</button></td>`;
}

function cvCell(cv) {
  const folds = Array.isArray(cv?.folds) ? cv.folds.filter((f) => isNum(f?.auc)) : [];
  if (!folds.length) return '<td class="n">–</td>';
  const mean = folds.reduce((s, f) => s + f.auc, 0) / folds.length;
  const title = folds.map((f) => {
    const extra = [isNum(f.false_alarm) ? `오경보 ${fmtPct(f.false_alarm)}` : '', isNum(f.detect_jump) ? `점프 탐지 ${fmtPct(f.detect_jump)}` : '']
      .filter(Boolean).join(', ');
    return `${scnLabel(f.heldOut)} 제외 AUC ${fmtAuc(f.auc)}${extra ? ` (${extra})` : ''}`;
  }).join('\n');
  return `<td class="n" title="${esc(title)}">${fmtAuc(mean)}<small>${esc(cv?.method ?? '')} ${folds.length}겹</small></td>`;
}

function renderModels() {
  const box = $('labModels');
  if (S.modelsError) { box.innerHTML = `<p class="lab-note" data-tone="error">모델 목록을 불러오지 못했습니다. ${esc(S.modelsError)}</p>`; return; }
  if (S.models === null) { box.innerHTML = '<p class="lab-muted">불러오는 중…</p>'; return; }
  if (!S.models.length) { box.innerHTML = '<p class="lab-muted">등록된 모델이 없습니다.</p>'; return; }
  const body = S.models.map((r) => `<tr${r.active ? ' class="lab-active-row"' : ''}>
      <th scope="row">#${esc(r.id)}<small class="num">${esc(r.sha256 ?? '')}</small></th>
      <td>${esc(SOURCE_LABELS[r.source] ?? r.source ?? '–')}</td>
      <td>${esc(r.trainedAt ?? '–')}${isNum(r.runs) ? `<small>실행 ${esc(fmtRuns(r.runs))}</small>` : ''}</td>
      ${cvCell(r.cv)}
      <td class="n">${fmtAuc(r.trainAuc)}</td>
      ${stateCell(r, 'model')}
    </tr>`).join('');
  box.innerHTML = `<div class="table-wrap"><table class="lab-table lab-ver">
    <thead><tr><th scope="col">모델</th><th scope="col">출처</th><th scope="col">학습</th>
      <th scope="col" class="n">교차 검증 AUC<small>평균</small></th><th scope="col" class="n">학습 AUC</th><th scope="col">상태</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function thresholdLines(t) {
  if (!t || typeof t !== 'object') return '–';
  const n = (v, d = 2) => (isNum(v) ? trimNum(v, d) : '–');
  const lines = [];
  if (t.rule) lines.push(`규칙 ${n(t.rule.threshold)} m`);
  if (t.cusum) lines.push(`CUSUM h ${n(t.cusum.h)}`);
  if (t.fused) lines.push(`결합 ${n(t.fused.threshold)} m · h ${n(t.fused.h)}`);
  if (t.ml) lines.push(`ML z ${n(t.ml.z, 3)}`);
  return lines.length ? lines.map((l) => `<span>${esc(l)}</span>`).join('') : '–';
}

function validationLines(v) {
  if (!v || typeof v !== 'object') return '–';
  const lines = ['rule', 'cusum', 'fused', 'ml'].filter((k) => v[k] && isNum(v[k].rate)).map((k) => {
    const x = v[k];
    const ci = fmtCi(x.ci95);
    const title = `${isNum(x.count) ? x.count : '–'}/${isNum(x.runs) ? x.runs : '–'}회${ci ? ` · 95% 신뢰구간 ${ci}%` : ''}`;
    return `<span title="${esc(title)}">${esc(DETECTOR_SHORT[k])} ${fmtPct(x.rate)}</span>`;
  });
  return lines.length ? lines.join('') : '–';
}

// 해역별로 다시 보정한 값(실제 해역 시나리오에만 쓴다)
function regionLines(regions, key, fmt) {
  if (!regions || typeof regions !== 'object') return '';
  return Object.entries(regions).map(([id, reg]) => {
    const label = String((reg && reg.label) || id).split(' (')[0];
    return `<span class="lab-region">${esc(label)} 해역</span>${fmt(reg && reg[key])}`;
  }).join('');
}

function renderParams() {
  const box = $('labParams');
  if (S.paramsError) { box.innerHTML = `<p class="lab-note" data-tone="error">탐지기 매개변수 목록을 불러오지 못했습니다. ${esc(S.paramsError)}</p>`; return; }
  if (S.params === null) { box.innerHTML = '<p class="lab-muted">불러오는 중…</p>'; return; }
  if (!S.params.length) { box.innerHTML = '<p class="lab-muted">등록된 매개변수가 없습니다.</p>'; return; }
  const body = S.params.map((r) => `<tr${r.active ? ' class="lab-active-row"' : ''}>
      <th scope="row">#${esc(r.id)}<small class="num">${esc(r.sha256 ?? '')}</small></th>
      <td>${esc(SOURCE_LABELS[r.source] ?? r.source ?? '–')}<small>${esc(fmtTime(r.createdAt))}</small></td>
      <td class="n">${fmtPct(r.budget)}${isNum(r.seeds) ? `<small>시드 ${esc(r.seeds)}</small>` : ''}</td>
      <td class="lab-lines">${thresholdLines(r.thresholds)}${regionLines(r.regions, 'thresholds', thresholdLines)}</td>
      <td class="lab-lines">${validationLines(r.validation)}${regionLines(r.regions, 'validation', validationLines)}</td>
      ${stateCell(r, 'params')}
    </tr>`).join('');
  box.innerHTML = `<div class="table-wrap"><table class="lab-table lab-ver">
    <thead><tr><th scope="col">매개변수</th><th scope="col">출처</th><th scope="col" class="n">오경보 예산</th>
      <th scope="col">경보 기준</th><th scope="col">검증 오경보율</th><th scope="col">상태</th></tr></thead>
    <tbody>${body}</tbody></table></div>`;
}

function renderVersions() {
  if (!$('labModels')) return;
  renderModels();
  renderParams();
}

async function activateVersion(btn) {
  const kind = btn.dataset.kind === 'model' ? 'model' : 'params';
  const id = btn.dataset.id;
  const what = kind === 'model' ? '모델' : '탐지기 매개변수';
  btn.disabled = true;
  setStatus('labVerStatus', `${what} #${id}(으)로 바꾸는 중…`);
  try {
    await S.request(`/${kind === 'model' ? 'models' : 'params'}/${encodeURIComponent(id)}/activate`, { method: 'POST' });
    setStatus('labVerStatus', `${what} #${id}을(를) 쓰도록 바꿨습니다. 이후 계산과 작업이 이 버전을 씁니다(캐시 키가 바뀌어 다시 계산합니다).`, 'good');
    await refreshVersions();
  } catch (err) {
    setStatus('labVerStatus', errText(err), 'error');
    btn.disabled = false;
  }
}

// ── 이벤트 ───────────────────────────────────────────────

function bind() {
  $('labKindSeg').addEventListener('change', switchKind);
  const form = $('labForm');
  form.addEventListener('submit', submitJob);
  form.addEventListener('input', updateEstimate);
  form.addEventListener('change', updateEstimate);

  $('labJobsRefresh').addEventListener('click', () => { refreshJobs(); refreshExperiments(); refreshVersions(); });
  $('labJobs').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action]');
    if (!btn || btn.disabled) return;
    if (btn.dataset.action === 'cancel') cancelJob(btn.dataset.id, btn);
    if (btn.dataset.action === 'result') {
      const expId = Number(btn.dataset.exp);
      if (S.exps.some((x) => x.id === expId)) selectExperiment(expId, { scroll: true });
      else showExperimentOfJob(btn.dataset.id, { scroll: true });
    }
  });

  $('labExpSelect').addEventListener('change', (e) => {
    const id = Number(e.target.value);
    if (id) selectExperiment(id);
  });
  $('labExpCard').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action="play"]');
    if (btn && !btn.disabled) playRun(btn);
  });

  $('labCmpRun').addEventListener('click', runCompare);
  for (const id of ['labCmpA', 'labCmpB']) $(id).addEventListener('change', () => { S.cmpPicked = true; });

  $('labVerCard').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action="activate"]');
    if (btn && !btn.disabled) activateVersion(btn);
  });
}
