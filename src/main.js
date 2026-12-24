import { Panel } from './scene.js';
import { TimeChart, RateChart, refreshChartTokens, thresholdColors } from './charts.js';
import { createEngine } from './engine.js';
import {
  normalizeLog, collisionEvent, groundingEvent, hazardName, displayEvents, avoidIntervals, targetName, lastTime, frameAt,
  ENCOUNTER_LABELS, SCHEMA_V2,
} from './log.js';

// logfmt.js, live.js, export.js는 다른 작업에서 만드는 모듈이라, 필요한 순간에만 동적 import로 불러온다.
// 없어도 나머지 화면은 그대로 동작해야 한다.

const $ = (id) => document.getElementById(id);
const KN = 1.943844;
// 미리 계산한 데이터(data/)의 조건. python/spoofguard의 DEFAULT_SEED와 같아야 한다.
const PRECOMPUTED = { rate: 1.5, seed: 3, seeds: 40 };
const SCENARIO_LABELS = {
  headon: '정면 조우', crossing: '횡단', overtaking: '추월', multi: '다중 선박 (AIS)', reef: '암초 유도',
  nyc: '뉴욕항 (실제 해도·AIS)', sf: '금문교 (실제 해도·AIS)',
};
const SPOOF_LABELS = {
  drift: '서서히 틀기', jump: '점프', accel: '가속 틀기', sine: '흔들기', stealth: '탐지 회피 틀기',
  jam: '재밍', jam_spoof: '재밍 후 위조', ais_ghost: '유령 선박 (AIS 위조)', none: '위조 없음',
};
// 모든 시나리오에 미리 계산해 둔 공격 방식. 나머지는 공격 시나리오(data/attacks.json)의 조합만 미리 계산돼 있다.
const BASIC_SPOOFS = ['drift', 'jump', 'none'];
const LIVE_REFRESH_MS = 250; // 실시간 수신 중 화면 갱신은 1초에 최대 4번
const HAZARD_WARN_M = 100;   // 위험물(얕은 곳·장애물)까지 이보다 가까우면 상태를 '좌초 위험'으로

const state = {
  scenario: 'headon', spoofType: 'drift', rate: PRECOMPUTED.rate, seed: PRECOMPUTED.seed, avoidance: true,
  detector: 'fused', // 탐지기 ON 쪽 탐지기: 'fused' | 'rule' | 'cusum' | 'ml' (미리 계산한 데이터는 fused만)
  view: 'oblique', t: 0, hoverT: null, playing: false, speed: 8,
  data: null, fileName: null,
  engine: 'loading', // 'loading' | 'ready' | 'fallback'
  curve: null, seeds: PRECOMPUTED.seeds, hoverRate: null,
  live: null, // 실시간 연결 세션
  preset: null, // 고른 공격 시나리오 id(data/attacks.json), 직접 고르면 null
};

// 공격 카탈로그: 공격 방식 설명과 공격자의 의도를 담은 공격 시나리오(python -m spoofguard precompute가 씀)
let attackCatalog = null;
const attackType = (id) => attackCatalog?.types.find((t) => t.id === id) ?? null;
const usesRate = (id) => attackType(id)?.usesRate ?? id === 'drift';
const presetById = (id) => attackCatalog?.presets.find((p) => p.id === id) ?? null;
function hasPrecomputed(scenario, spoof, avoidance) {
  if (BASIC_SPOOFS.includes(spoof)) return true;
  return avoidance && !!attackCatalog?.presets.some((p) => p.scenario === scenario && p.spoof === spoof);
}

// 지금 보는 데이터의 출처: 'synthetic'(엔진·미리 계산) | 'file'(불러온 로그) | 'live'(실시간 연결)
function mode() {
  const src = state.data?.meta.source;
  return src === 'file' ? 'file' : src === 'live' ? 'live' : 'synthetic';
}

// 배포 설정(config.json): api 주소(apiUrl, 기본 같은 출처의 api/)와 실시간 연결 기본 주소(liveUrl).
const deployConfig = fetch('config.json', { cache: 'no-store' })
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null);
// Claude 아티팩트 화면은 외부 fetch를 막으므로 서버 api에 닿을 수 없다. 미리 계산한 데이터만 쓴다.
const inArtifact = location.hostname.endsWith('claudeusercontent.com');
const engine = createEngine({
  apiBase: deployConfig.then((cfg) => (typeof cfg?.apiUrl === 'string' && cfg.apiUrl.trim() ? cfg.apiUrl.trim() : 'api')),
  unavailable: inArtifact ? '아티팩트 화면에서는 서버 api에 닿을 수 없습니다. Docker·서버로 열면 서버가 계산합니다' : null,
});

const panels = { off: new Panel($('view-off'), 'off'), on: new Panel($('view-on'), 'on') };

const onHover = (t) => { state.hoverT = t; drawCharts(); };
const onScrub = (t) => { pause(); seek(t); };
const charts = {};
for (const k of ['off', 'on']) {
  charts[k] = {
    res: new TimeChart($(`ch-res-${k}`), { kind: 'residual', panel: k, onHover, onScrub }),
    rng: new TimeChart($(`ch-rng-${k}`), { kind: 'range', panel: k, onHover, onScrub }),
  };
}

const onRateHover = (rate) => {
  state.hoverRate = rate;
  rateCharts.detect.draw(rate);
  rateCharts.risk.draw(rate);
  renderCurveReadout();
};
const onRatePick = (rate) => {
  if (state.engine !== 'ready' || mode() !== 'synthetic') {
    $('curveStatus').textContent = '서버 계산을 쓸 수 있고 가상 시나리오를 볼 때, 클릭한 속도로 리플레이를 다시 계산할 수 있습니다.';
    return;
  }
  state.spoofType = 'drift';
  $('sp-drift').checked = true;
  clearPreset();
  renderAttackCard();
  state.rate = rate;
  $('rate').value = rate;
  updateRateOut();
  pause();
  regenerate();
};
const rateCharts = {
  detect: new RateChart($('cv-detect'), { kind: 'detect', onHover: onRateHover, onPick: onRatePick }),
  risk: new RateChart($('cv-risk'), { kind: 'risk', onHover: onRateHover, onPick: onRatePick }),
};

// 두 패널의 카메라를 맞춘다. 추적 모드에서는 각자 자선을 중심에 둔다.
let syncing = false;
for (const [a, b] of [['off', 'on'], ['on', 'off']]) {
  panels[a].controls.addEventListener('change', () => {
    if (syncing) return;
    syncing = true;
    panels[b].copyCamera(panels[a], state.view === 'follow');
    syncing = false;
    updateCompass();
  });
}

// 나침반과 바람 화살표는 카메라 방위만큼 돌린다(화면에서 북쪽이 어디인지에 맞춰).
const windTo = { off: null, on: null };
function updateCompass() {
  for (const k of ['off', 'on']) {
    const deg = (panels[k].azimuth() * 180) / Math.PI;
    $(`compass-${k}`).setAttribute('transform', `rotate(${deg.toFixed(1)})`);
    if (windTo[k] !== null) $(`windArrow-${k}`).setAttribute('transform', `rotate(${(deg + windTo[k]).toFixed(1)})`);
  }
}

// 바람 표시: 프레임의 env.wind(불어 가는 쪽 속도 벡터)
function renderWind(k, f) {
  const w = f.env?.wind;
  const box = $(`wind-${k}`);
  const ok = Array.isArray(w) && isNum(w[0]) && isNum(w[1]);
  box.hidden = !ok;
  windTo[k] = ok ? (Math.atan2(w[0], w[1]) * 180) / Math.PI : null;
  if (!ok) return;
  const spd = Math.hypot(w[0], w[1]);
  $(`windText-${k}`).textContent = `${spd.toFixed(0)} m/s`;
  box.title = `바람 ${pad3(windTo[k] + 180)}°에서 ${spd.toFixed(1)} m/s · 화살표는 바람이 불어 가는 쪽`;
}

// ── 공통 표시 도우미 ────────────────────────────────────

const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (ch) => `&#${ch.charCodeAt(0)};`);
const fmtM = (v) => (v === null || v === undefined || !Number.isFinite(v) ? '–' : v >= 1000 ? `${(v / 1000).toFixed(2)} km` : `${Math.round(v)} m`);
const fmtT = (t) => (Number.isInteger(t) ? String(t) : t.toFixed(1));
const pad3 = (d) => String(Math.round(((d % 360) + 360) % 360) % 360).padStart(3, '0');
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
// 화면 좁은 곳(HUD·읽음값)용 타선 이름. AIS 이름이 길면 줄인다.
const shortName = (meta, id) => {
  const n = targetName(meta, id);
  return n.length > 12 ? `${n.slice(0, 11)}…` : n;
};
const ruleText = (r) => (r === undefined || r === null || r === '' ? '' : /제|조/.test(String(r)) ? String(r) : `제${r}조`);

// Python 오류는 traceback 전체가 오므로 마지막 줄만 보여 준다.
function shortError(err) {
  const msg = String(err?.message ?? err ?? '').trim();
  const lines = msg.split('\n').map((l) => l.trim()).filter(Boolean);
  const last = lines.length > 1 && /Traceback|File "/.test(msg) ? lines[lines.length - 1] : lines.join(' ');
  const out = last.length > 220 ? `${last.slice(0, 217)}…` : last;
  return out.replace(/[.。]\s*$/, '');
}

function showError(text) {
  $('loadError').textContent = text;
  $('loadError').hidden = false;
}
function clearError() {
  $('loadError').hidden = true;
}

// ── 데이터 ───────────────────────────────────────────────

function initialTime(data) {
  const ev = data.runs.off.events;
  const base = ev.collisionT ?? ev.groundingT ?? ev.minRangeT ?? 0;
  return Math.min(lastTime(data), base + 12);
}

function load(data, { keepTime = false, keepView = keepTime } = {}) {
  state.data = data;
  for (const k of ['off', 'on']) {
    panels[k].setData(data.meta, data.runs[k]);
    charts[k].res.setData(data.meta, data.runs[k]);
    charts[k].rng.setData(data.meta, data.runs[k]);
  }
  $('scrub').max = data.meta.duration;
  const t = keepTime ? Math.min(state.t, lastTime(data)) : initialTime(data);
  state.t = t;
  if (!keepView) applyView();
  renderSummary();
  renderTicks();
  renderSource();
  renderCurve();
  renderEventLists();
  renderJumpButtons();
  setTime(t);
}

// 두 패널이 함께 볼 지점: 탐지기 OFF 실행의 충돌·좌초 지점, 없으면 가장 가까웠던 때 자선과 그 타선의 가운데
function viewFocus() {
  const { meta, runs } = state.data;
  const col = collisionEvent(meta, runs.off) ?? groundingEvent(meta, runs.off);
  if (col) return { x: col.x, y: col.y };
  const f = frameAt(meta, runs.off, runs.off.events.minRangeT ?? 0);
  const tg = f.targets.find((x) => x.id === f.m.nearestId && x.valid);
  return tg ? { x: (f.own.x + tg.x) / 2, y: (f.own.y + tg.y) / 2 } : { x: f.own.x, y: f.own.y };
}

function applyView() {
  const focus = viewFocus();
  for (const k of ['off', 'on']) panels[k].setView(state.view, focus);
}

function simParams() {
  return { scenario: state.scenario, spoof_type: state.spoofType, rate: state.rate, seed: state.seed, avoidance: state.avoidance,
    detector: state.detector };
}

// 리플레이 데이터: 서버 api가 있으면 서버에서 계산하고(같은 입력은 캐시), 없으면 미리 계산한 파일을 쓴다.
// 어느 쪽이든 normalizeLog로 v2 모양으로 맞춘다.
async function fetchReplay() {
  if (state.engine === 'ready') {
    const res = await engine.call('simulate', simParams());
    return normalizeLog(res.data);
  }
  if (state.detector !== 'fused') throw new Error('미리 계산한 결과는 결합 탐지기만 있습니다. 다른 탐지기는 서버 계산이 있어야 합니다');
  if (!hasPrecomputed(state.scenario, state.spoofType, state.avoidance)) {
    throw new Error('이 해역·공격 방식 조합은 미리 계산한 결과가 없습니다. 서버 계산이 있어야 합니다');
  }
  const url = `data/replay/${state.scenario}-${state.spoofType}${state.avoidance ? '' : '-noavoid'}.json`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`미리 계산한 데이터(${url})를 찾지 못했습니다 (HTTP ${res.status})`);
  return normalizeLog(await res.json());
}

function replayErrorText(err) {
  const what = [SCENARIO_LABELS[state.scenario] ?? state.scenario, SPOOF_LABELS[state.spoofType] ?? state.spoofType, state.avoidance ? null : '회피 끔']
    .filter(Boolean).join(' · ');
  const hint = state.scenario === 'multi' ? ' 다중 선박 시나리오가 아직 시뮬레이터나 미리 계산한 데이터에 없을 수 있습니다.' : '';
  const shown = state.data ? ` 지금 화면은 이전 결과(${state.data.meta.scenarioLabel})입니다.` : '';
  return `${what} 리플레이를 불러오지 못했습니다. ${shortError(err)}.${hint}${shown}`;
}

// 슬라이더를 끄는 동안 요청이 쌓이지 않도록, 계산 중에 온 요청은 마지막 하나만 남긴다.
let replayBusy = false;
let replayQueued = null;
async function regenerate(opts = {}) {
  if (replayBusy) {
    replayQueued = { keepTime: (replayQueued?.keepTime ?? true) && !!opts.keepTime, force: !!(replayQueued?.force || opts.force) };
    return;
  }
  replayBusy = true;
  try {
    const data = await fetchReplay();
    // 계산하는 사이에 로그를 불러왔거나 실시간 연결을 시작했으면 그 화면을 덮지 않는다.
    if (mode() === 'synthetic' || opts.force) {
      clearError();
      load(data, opts);
    }
  } catch (err) {
    showError(replayErrorText(err));
  } finally {
    replayBusy = false;
    if (replayQueued) {
      const next = replayQueued;
      replayQueued = null;
      regenerate(next);
    }
  }
}

// ── 탐지 한계 곡선 ───────────────────────────────────────

let curveBusy = false;
let curveQueued = false;
async function loadCurve() {
  if (curveBusy) { curveQueued = true; return; }
  curveBusy = true;
  $('curveStatus').textContent = '계산 중…';
  try {
    let curve, note;
    if (state.engine === 'ready') {
      const { data, ms, cache, job } = await engine.call('sweep', { scenario: state.scenario, seeds: state.seeds }, {
        onJob: (j) => { $('curveStatus').textContent = `서버 작업으로 계산 중 · ${Math.round((j.progress ?? 0) * 100)}% · ${j.message ?? j.status}`; },
      });
      curve = data;
      const how = job ? '서버 작업' : cache === 'hit' ? '서버 캐시' : '서버 계산';
      note = `${data.meta.runs.toLocaleString()}회 실행 · ${(ms / 1000).toFixed(2)}초 (${how})`;
    } else {
      const url = `data/curve/${state.scenario}.json`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(`미리 계산한 곡선(${url})을 찾지 못했습니다 (HTTP ${res.status})`);
      curve = await res.json();
      note = `${curve.meta.runs.toLocaleString()}회 실행 결과 (미리 계산)`;
    }
    state.curve = curve;
    renderCurve();
    $('curveStatus').textContent = note;
  } catch (err) {
    const label = SCENARIO_LABELS[state.scenario] ?? state.scenario;
    const shown = state.curve ? ` 지금 곡선은 ${state.curve.meta.scenarioLabel} 결과입니다.` : '';
    $('curveStatus').textContent = `${label} 곡선을 계산하지 못했습니다. ${shortError(err)}.${shown}`;
  } finally {
    curveBusy = false;
    if (curveQueued) { curveQueued = false; loadCurve(); }
  }
}

const pct = (v) => (v === null || v === undefined ? '–' : `${Math.round(v * 100)}%`);

const DETECTOR_NAMES = { rule: '규칙', cusum: 'CUSUM', fused: '결합', ml: 'ML' };
const detectorName = (meta) => DETECTOR_NAMES[meta.detector?.type] ?? null;

// 곡선 계열: 새 형식은 탐지기 변형(같은 오경보 예산), 예전 형식은 임계값(m).
const VARIANT_COLORS = { legacy: '--base', rule: '--gps', cusum: '--est', fused: '--own', ml: '--avoid' };
function curveSeries(c) {
  const m = c.meta;
  const css = getComputedStyle(document.documentElement);
  const color = (name) => css.getPropertyValue(name).trim();
  if (Array.isArray(m.variants)) {
    const base = Math.max(0, m.variants.findIndex((v) => v.id === m.baseVariant));
    return {
      base,
      items: m.variants.map((v) => ({
        label: v.label,
        short: v.id === 'legacy' ? `규칙 ${v.threshold} m` : DETECTOR_NAMES[v.detector] ?? v.label,
        color: color(VARIANT_COLORS[v.id] ?? '--own'),
        dashed: v.id === 'legacy',
      })),
    };
  }
  const base = m.thresholds.indexOf(m.baseThreshold);
  const colors = thresholdColors(m.thresholds.length, base);
  return { base, items: m.thresholds.map((th, j) => ({ label: `임계 ${th} m`, short: `${th} m`, color: colors[j] })) };
}

// 사각지대: 탐지기가 없으면 절반 이상이 근접 위험인데, 기준 계열의 탐지율은 목표에 못 미치는 속도
function blindZone(c, base) {
  const hits = c.meta.rates.filter((r, i) => c.nearOff[i] >= 0.5 && c.detect[base][i] < c.meta.targetDetect);
  return hits.length ? [hits[0], hits[hits.length - 1]] : null;
}

function replayRate() {
  return state.data && mode() === 'synthetic' && state.spoofType === 'drift' ? state.rate : null;
}

const faText = (c, j) => {
  const n = c.meta.seeds, k = Math.round((c.falseAlarm[j] ?? 0) * n);
  return `${k}/${n}`;
};

function renderCurve() {
  const c = state.curve;
  if (!c) return;
  const m = c.meta;
  const { base, items } = curveSeries(c);
  const blind = blindZone(c, base);
  for (const ch of Object.values(rateCharts)) {
    ch.setData(c, { replayRate: replayRate(), blind, base, colors: items.map((it) => it.color) });
    ch.draw(state.hoverRate);
  }
  const budget = isNum(m.budget) ? ` · 오경보 예산 ${Math.round(m.budget * 100)}%` : '';
  const profile = { random: ' · 평가용 무작위 교란', fixed: ' · 시연용 고정 교란', channel: ' · 좁은 수로 교란' }[m.profile] || '';
  $('curveCaption').textContent = `${m.scenarioLabel} · 서서히 틀기 · 위조 속도 ${m.rates.length}단계 × 잡음 시드 ${m.seeds}개${profile}${budget}`;

  $('keys-detect').innerHTML = items
    .map((it, j) => `<span><i style="background:${it.color}${it.dashed ? ';opacity:.7' : ''}"></i>${escapeHtml(it.label)} · 오경보 ${faText(c, j)}</span>`)
    .join('');
  $('keys-risk').innerHTML = `<span><i style="background:var(--base)"></i>탐지기 OFF</span><span><i style="background:${items[base].color}"></i>탐지기 ON (${escapeHtml(items[base].label)})</span>`;

  const target = Math.round(m.targetDetect * 100);
  const mr = c.minRate[base];
  const delay = mr === null ? null : c.delayMedian[base][m.rates.indexOf(mr)];
  const others = items.map((it, j) => (j === base ? null : `${it.short} ${c.minRate[j] === null ? '없음' : `${c.minRate[j].toFixed(1)} m/s`}`)).filter(Boolean);
  const othersFa = items.map((it, j) => (j === base ? null : `${it.short} ${faText(c, j)}`)).filter(Boolean);
  const facts = [
    {
      label: `${target}% 이상 탐지되는 가장 느린 위조 속도 (${items[base].label})`,
      value: mr === null ? '없음' : `${mr.toFixed(1)} m/s<small>${(mr * KN).toFixed(1)} kn${delay === null ? '' : ` · 지연 중앙값 ${Math.round(delay)} s`}</small>`,
      sub: others.length ? `비교: ${others.join(' · ')}` : '',
    },
    {
      label: `오경보 (위조 없는 실행${budget ? `, 예산 ${Math.round(m.budget * 100)}%` : ''})`,
      value: `${faText(c, base)}<small>${escapeHtml(items[base].label)}</small>`,
      sub: othersFa.length ? `비교: ${othersFa.join(' · ')}` : '',
    },
    {
      label: '사각지대',
      value: blind ? `${blind[0].toFixed(1)}–${blind[1].toFixed(1)} m/s` : '없음',
      sub: `탐지기가 없으면 절반 이상이 근접 위험인데, ${items[base].short} 탐지율은 목표에 못 미치는 구간`,
    },
  ];
  $('curveFacts').innerHTML = facts
    .map((f) => `<div class="fact"><span class="label">${f.label}</span><span class="value num">${f.value}</span><span class="sub">${f.sub}</span></div>`)
    .join('');

  const head = ['위조 속도 (m/s)', ...items.map((it) => `탐지율 ${it.short}`), `탐지 지연 중앙값 (${items[base].short})`,
    '근접 위험 OFF', `근접 위험 ON`, '충돌 OFF', '충돌 ON'];
  const rows = m.rates.map((r, i) => [
    r.toFixed(1), ...items.map((_, j) => pct(c.detect[j][i])),
    c.delayMedian[base][i] === null ? '–' : `${Math.round(c.delayMedian[base][i])} s`,
    pct(c.nearOff[i]), pct(c.nearOn[base][i]), pct(c.collisionOff[i]), pct(c.collisionOn[base][i]),
  ]);
  $('curveTable').innerHTML = `<thead><tr>${head.map((h) => `<th scope="col">${escapeHtml(h)}</th>`).join('')}</tr></thead>`
    + `<tbody>${rows.map((row) => `<tr>${row.map((v) => `<td>${v}</td>`).join('')}</tr>`).join('')}</tbody>`;
  renderCurveReadout();
}

function renderCurveReadout() {
  const c = state.curve;
  if (!c) return;
  const m = c.meta;
  const { base, items } = curveSeries(c);
  const rate = state.hoverRate ?? replayRate();
  const i = rate === null ? -1 : m.rates.indexOf(rate);
  if (i < 0) {
    $('ro-detect').textContent = '';
    $('ro-risk').textContent = '';
    return;
  }
  const stamp = `<span>${rate.toFixed(1)} m/s</span>`;
  $('ro-detect').innerHTML = stamp + items.map((it, j) => `${escapeHtml(it.short)} ${pct(c.detect[j][i])}`).join(' · ');
  $('ro-risk').innerHTML = `${stamp}OFF ${pct(c.nearOff[i])} · ON ${pct(c.nearOn[base][i])}`;
}

// ── 시간 ────────────────────────────────────────────────

function setTime(t) {
  if (!state.data) return;
  const { meta } = state.data;
  const end = lastTime(state.data);
  state.t = Math.max(0, Math.min(end, t));
  const follow = state.view === 'follow';
  for (const k of ['off', 'on']) {
    const cur = panels[k].setTime(state.t, follow);
    renderHud(k, cur);
    renderStatus(k, cur);
    renderWind(k, cur);
  }
  updateCompass();
  $('scrub').value = state.t;
  const tail = state.live && mode() === 'live'
    ? `/ ${Math.round(end)} s 수신${state.live.ended ? '' : ' 중'}`
    : `/ ${meta.duration} s`;
  $('clock').innerHTML = `T+${Math.floor(state.t)} s <span>${tail}</span>`;
  markEvents();
  drawCharts();
}

// 사용자가 시각을 옮겼을 때. 실시간 수신 중에는 맨 끝에 있을 때만 새 시각을 따라간다.
function seek(t) {
  setTime(t);
  if (state.live && state.data) state.live.follow = state.t >= lastTime(state.data) - 1.5;
}

function drawCharts() {
  if (!state.data) return;
  const shown = state.hoverT ?? state.t;
  for (const k of ['off', 'on']) {
    charts[k].res.draw(state.t, state.hoverT);
    charts[k].rng.draw(state.t, state.hoverT);
    const res = charts[k].res.valueAt(shown), rng = charts[k].rng.valueAt(shown);
    const stamp = `<span>T+${Math.round(shown)} s</span>`;
    const resid = charts[k].res.residualAt(shown);
    $(`ro-res-${k}`).innerHTML = `${stamp}${res === null ? '–' : res.toFixed(2)}${resid === null ? '' : ` · 잔차 ${resid.toFixed(1)} m`}`;
    const id = charts[k].rng.nearestAt(shown);
    const hz = charts[k].rng.hazardAt(shown);
    $(`ro-rng-${k}`).innerHTML = `${stamp}${rng === null ? '타선 없음' : `${fmtM(rng)}${id ? ` · ${escapeHtml(shortName(state.data.meta, id))}` : ''}`}`
      + (hz === null ? '' : ` · 위험물 ${hz <= 0 ? '닿음' : fmtM(hz)}`);
  }
}

function play() {
  if (!state.data) return;
  if (state.t >= lastTime(state.data) - 0.01) seek(0);
  state.playing = true;
  $('play').textContent = '일시정지';
}
function pause() {
  state.playing = false;
  $('play').textContent = '재생';
}

let lastTs = null;
function tick(ts) {
  if (state.playing && state.data) {
    const step = lastTs === null ? 0 : Math.min(0.1, (ts - lastTs) / 1000) * state.speed;
    const end = lastTime(state.data);
    const next = state.t + step;
    if (next >= end) {
      setTime(end);
      pause();
      if (state.live) state.live.follow = true;
    } else {
      setTime(next);
    }
  }
  lastTs = ts;
  panels.off.render();
  panels.on.render();
  requestAnimationFrame(tick);
}

// ── 표시 ────────────────────────────────────────────────

// 사고(충돌·좌초) 가운데 이른 것: { t, kind: 'collision' | 'grounding' }
function incident(ev) {
  const list = [];
  if (isNum(ev.collisionT)) list.push({ t: ev.collisionT, kind: 'collision' });
  if (isNum(ev.groundingT)) list.push({ t: ev.groundingT, kind: 'grounding' });
  return list.sort((a, b) => a.t - b.t)[0] ?? null;
}
const INCIDENT_LABEL = { collision: '충돌', grounding: '좌초' };

// 조류 벡터(흘러 가는 쪽) → '010° 0.7 kn'
const vecText = (v) => {
  const to = (Math.atan2(v[0], v[1]) * 180) / Math.PI;
  return `${pad3(to)}° ${(Math.hypot(v[0], v[1]) * KN).toFixed(1)} kn`;
};

function renderHud(k, f) {
  const { meta, runs } = state.data;
  const inc = incident(runs[k].events);
  const tc = inc ? inc.t : null;
  const hit = isNum(tc) && state.t >= tc;
  const xte = f.m.xte ?? 0;
  const gpsErr = Math.hypot(f.gps.x - f.own.x, f.gps.y - f.own.y);
  const rows = [
    ['침로', `${pad3(f.own.hdg)}°`],
    ['속력', `${((f.own.sog ?? 0) * KN).toFixed(1)} kn`],
    ['항로 이탈', `${Math.abs(xte) < 0.5 ? '' : xte > 0 ? '우 ' : '좌 '}${Math.abs(xte).toFixed(0)} m`],
    ['최근접 타선', f.m.range === null ? '없음' : `${fmtM(f.m.range)} · ${escapeHtml(shortName(meta, f.m.nearestId))}`],
    ['위치 기준', f.det.nav === 'dr' ? '추측항법' : 'GPS'],
    ['GPS 오차', `${gpsErr.toFixed(0)} m`],
  ];
  // 선박 운동·환경(해도가 있는 로그만)
  if (isNum(f.own.rudder)) {
    const r = f.own.rudder, rot = f.own.rot;
    rows.splice(2, 0, ['타각 · 선회', `${Math.abs(r) < 0.5 ? '0' : `${r > 0 ? '우' : '좌'} ${Math.abs(r).toFixed(0)}`}° · ${isNum(rot) ? `${(rot * 60).toFixed(0)}°/min` : '–'}`]);
  }
  const env = f.env;
  if (env) {
    const draft = meta.ship?.draft ?? meta.environment?.draft ?? 3;
    if (isNum(env.depth)) rows.push(['수심 · 여유', `${env.depth.toFixed(1)} m · ${env.depth - draft >= 0 ? `${(env.depth - draft).toFixed(1)} m` : '좌초'}`]);
    if (isNum(env.hazardDist)) rows.push(['최근접 위험물', `${env.hazardDist <= 0 ? '닿음' : fmtM(env.hazardDist)} · ${escapeHtml(hazardName(meta, env.hazardId))}`]);
    if (Array.isArray(env.cur)) rows.push(['조류', vecText(env.cur)]);   // 바람은 나침반 아래 표시
  }
  if (f.avoid.active && !hit && f.avoid.cmdHdg !== null) rows.push(['회피 침로', `${pad3(f.avoid.cmdHdg)}° · ${escapeHtml(shortName(meta, f.avoid.targetId))}`]);
  else if (f.avoid.hazardId && !hit && f.avoid.cmdHdg !== null) rows.push(['회피 침로', `${pad3(f.avoid.cmdHdg)}° · ${escapeHtml(hazardName(meta, f.avoid.hazardId))}`]);
  if (hit) rows.push([`${INCIDENT_LABEL[inc.kind]} 후`, `+${Math.floor(state.t - tc)} s`]);
  $(`hud-${k}`).innerHTML = rows.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('');
  $(`hud-${k}`).dataset.after = hit ? 'true' : 'false';
}

function setPill(el, kind, icon, text) {
  el.className = `pill ${kind}`;
  el.dataset.icon = icon;
  el.textContent = text;
}

function renderStatus(k, f) {
  const { meta, runs } = state.data;
  const ev = runs[k].events, t = state.t, el = $(`status-${k}`);
  const spoofing = isNum(meta.spoof.start) && t >= meta.spoof.start;
  const inc = incident(ev);
  if (inc && t >= inc.t) {
    const what = inc.kind === 'collision' ? targetName(meta, ev.collisionTargetId) : hazardName(meta, ev.groundingHazardId);
    setPill(el, 'crit', '✕', `${INCIDENT_LABEL[inc.kind]} 후 +${Math.floor(t - inc.t)} s · ${what}`);
  } else if (f.m.range !== null && f.m.range < meta.thresholds.danger) {
    setPill(el, 'warn', '!', `근접 위험 ${Math.round(f.m.range)} m · ${targetName(meta, f.m.nearestId)}`);
  } else if (isNum(f.env?.hazardDist) && f.env.hazardDist < HAZARD_WARN_M) {
    setPill(el, 'warn', '!', `좌초 위험 ${Math.round(f.env.hazardDist)} m · ${hazardName(meta, f.env.hazardId)}`);
  } else if (f.avoid.active) {
    setPill(el, 'avoid', '↻', `회피 중 · ${targetName(meta, f.avoid.targetId)}`);
  } else if (f.avoid.hazardId) {
    setPill(el, 'avoid', '↻', `위험물 회피 중 · ${hazardName(meta, f.avoid.hazardId)}`);
  } else if (isNum(ev.alarmT) && t >= ev.alarmT) {
    setPill(el, 'warn', '!', '스푸핑 경보 · 추측항법 항해');
  } else if (f.gps.valid === false) {
    setPill(el, 'warn', '!', 'GPS 끊김(재밍) · 추측항법 항해');
  } else if (spoofing && meta.spoof.type === 'ais_ghost') {
    setPill(el, 'info', '~', 'AIS 위조 중 · 유령 선박이 보임');
  } else if (spoofing && meta.spoof.type === 'jam') {
    setPill(el, 'good', '✓', '재밍 뒤 GPS 복구');
  } else if (spoofing) {
    setPill(el, 'info', '~', k === 'off' ? 'GPS 위조 중 · 선박은 모름' : 'GPS 위조 중 · 아직 미탐지');
  } else {
    setPill(el, 'good', '✓', '정상 항해');
  }
}

function outcome(ev, th) {
  const inc = incident(ev);
  if (inc) return ['crit', '✕', INCIDENT_LABEL[inc.kind]];
  if (isNum(ev.minRange) && ev.minRange < th.collision) return ['crit', '✕', '충돌'];
  if (isNum(ev.minRange) && ev.minRange < th.danger) return ['warn', '!', '근접 위험'];
  return ['good', '✓', '안전 통과'];
}

function collisionDetail(meta, c) {
  const bits = [];
  if (isNum(c.relSpeed)) bits.push(`상대속력 ${(c.relSpeed * KN).toFixed(1)} kn`);
  if (isNum(c.impactAngle)) bits.push(`충돌각 ${Math.round(c.impactAngle)}°`);
  if (c.ownPart || c.targetPart) bits.push(`자선 ${c.ownPart ?? '?'} ↔ ${targetName(meta, c.targetId)} ${c.targetPart ?? '?'}`);
  return bits.join(' · ');
}

function renderSummary() {
  const { meta, runs } = state.data;
  const th = meta.thresholds;
  const cell = {};
  for (const k of ['off', 'on']) {
    const run = runs[k], ev = run.events;
    const [cls, icon, label] = outcome(ev, th);
    const col = collisionEvent(meta, run);
    let detect;
    if (k === 'off') {
      detect = `탐지기 없음${isNum(ev.exceedT) ? `<small>탐지 점수는 T+${Math.round(ev.exceedT)} s에 경보 기준 초과</small>` : ''}`;
    } else if (!isNum(ev.alarmT)) {
      detect = !isNum(meta.spoof.start) ? '경보 없음<small>오경보 없음</small>' : '<span class="pill warn" data-icon="!">탐지 못함</span>';
    } else if (!isNum(meta.spoof.start) || ev.alarmT < meta.spoof.start) {
      detect = `<span class="pill crit" data-icon="✕">오경보 T+${Math.round(ev.alarmT)} s</span>`;
    } else {
      detect = `T+${Math.round(ev.alarmT)} s<small>위조 시작 후 ${Math.round(ev.alarmT - meta.spoof.start)} s${detectorName(meta) ? ` · ${escapeHtml(detectorName(meta))}` : ''}</small>`;
    }
    const violations = run.eventLog.filter((e) => e.type === 'colreg_violation');
    const judged = violations.length > 0 || run.frames.some((f) => f.colreg.length > 0);
    const nViol = isNum(ev.colregViolations) ? ev.colregViolations : violations.length;
    let colreg;
    if (!judged && !nViol) colreg = '<span class="num">–</span><small>판정 기록 없음</small>';
    else if (!nViol) colreg = '<span class="num">0건</span>';
    else {
      const v0 = violations[0];
      colreg = `<span class="pill warn" data-icon="!">${nViol}건</span>${v0 ? `<small>첫 위반 T+${fmtT(v0.t)} s${v0.rule ? ` · ${escapeHtml(ruleText(v0.rule))}` : ''}${v0.targetId ? ` · ${escapeHtml(targetName(meta, v0.targetId))}` : ''}</small>` : ''}`;
    }
    const intervals = avoidIntervals(meta, run);
    const avoidName = (iv) => (iv.hazardId ? hazardName(meta, iv.hazardId) : targetName(meta, iv.targetId));
    const avoid = !meta.avoidance.enabled && !intervals.length
      ? '<span class="num">–</span><small>회피 꺼짐</small>'
      : `<span class="num">${Math.round(ev.avoidActiveS ?? 0)} s</span><small>${intervals.length}회${intervals.length ? ` · ${escapeHtml([...new Set(intervals.map(avoidName))].join(', '))}` : ''}</small>`;
    const gr = groundingEvent(meta, run);
    const grBits = gr ? [hazardName(meta, gr.hazardId), isNum(gr.depth) ? `수심 ${gr.depth.toFixed(1)} m` : '', isNum(gr.sog) ? `${(gr.sog * KN).toFixed(1)} kn` : ''].filter(Boolean) : [];
    const hasEnv = !!meta.environment || isNum(ev.minHazardDist);
    cell[k] = {
      result: `<span class="pill ${cls}" data-icon="${icon}">${label}</span>`,
      colTarget: col ? `${escapeHtml(targetName(meta, col.targetId))}${col.targetId ? `<small>${escapeHtml(col.targetId)}</small>` : ''}` : '<span class="num">–</span><small>충돌 없음</small>',
      colDetail: col
        ? `<span class="num">T+${fmtT(col.t)} s</span><small>${escapeHtml(collisionDetail(meta, col))}${col.derived ? ' · 로그 요약에서 추정' : ''}</small>`
        : '<span class="num">–</span>',
      min: isNum(ev.minRange)
        ? `<span class="num">${fmtM(ev.minRange)}</span><small>${ev.minRangeTargetId ? `${escapeHtml(targetName(meta, ev.minRangeTargetId))} · ` : ''}T+${Math.round(ev.minRangeT)} s</small>`
        : '<span class="num">–</span>',
      xte: `<span class="num">${Math.round(ev.maxXte ?? 0)} m</span>`,
      grounding: gr
        ? `<span class="num">T+${fmtT(gr.t)} s</span><small>${escapeHtml(grBits.join(' · '))}${gr.derived ? ' · 로그 요약에서 추정' : ''}</small>`
        : `<span class="num">–</span><small>${hasEnv ? '좌초 없음' : '해도 없는 로그'}</small>`,
      hazard: isNum(ev.minHazardDist)
        ? `<span class="num">${ev.minHazardDist <= 0 ? '닿음' : fmtM(ev.minHazardDist)}</span><small>${ev.minHazardId ? `${escapeHtml(hazardName(meta, ev.minHazardId))} · ` : ''}T+${Math.round(ev.minHazardT)} s</small>`
        : '<span class="num">–</span>',
      detect,
      colreg,
      avoid,
    };
  }
  const rows = [
    ['결과', 'result'], ['충돌 대상', 'colTarget'], ['충돌 상세', 'colDetail'], ['좌초', 'grounding'], ['최소 타선 거리', 'min'],
    ['최소 위험물 거리', 'hazard'], ['최대 항로 이탈', 'xte'], ['스푸핑 탐지', 'detect'], ['COLREG 위반', 'colreg'], ['회피 동작', 'avoid'],
  ];
  $('summaryBody').innerHTML = rows
    .map(([name, key]) => `<tr data-row="${key}"><th scope="row">${name}</th><td>${cell.off[key]}</td><td>${cell.on[key]}</td></tr>`)
    .join('');
  const sp = meta.spoof;
  const spoofText = (sp.usesRate ?? sp.type === 'drift') && isNum(sp.rate) ? `${sp.label} ${sp.rate.toFixed(1)} m/s` : sp.label;
  const parts = [meta.scenarioLabel];
  if (mode() === 'synthetic' && meta.rule) parts.push(meta.rule);
  parts.push(`공격 ${spoofText}`);
  parts.push(meta.avoidance.enabled ? '회피 켬' : '회피 끔');
  const realTargets = meta.targets.filter((tg) => !tg.fake).length;   // 유령 선박(AIS 위조)은 세지 않는다
  if (realTargets > 1) parts.push(`타선 ${realTargets}척`);
  const wind = meta.environment?.wind;
  if (wind && isNum(wind.speed)) parts.push(`바람 ${pad3(wind.from)}°에서 ${wind.speed.toFixed(0)} m/s`);
  // 실제 해역: 해도 출처(항해용 아님)를 밝힌다
  if (meta.environment?.source) parts.push(`해도 ${meta.environment.place ?? ''} NOAA ENC(항해용 아님)`.replace('  ', ' '));
  if (mode() === 'synthetic' && meta.seed !== null) parts.push(`seed ${meta.seed}`);
  $('summaryCaption').textContent = parts.join(' · ');
}

function renderTicks() {
  const { meta, runs } = state.data;
  const marks = [];
  if (isNum(meta.spoof.start)) marks.push([meta.spoof.start, 'var(--gps)', '위조 시작', '']);
  if (isNum(runs.on.events.alarmT)) marks.push([runs.on.events.alarmT, 'var(--crit)', 'ON 탐지', '']);
  if (isNum(runs.off.events.collisionT)) marks.push([runs.off.events.collisionT, 'var(--crit)', 'OFF 충돌', 'bottom']);
  if (isNum(runs.on.events.collisionT)) marks.push([runs.on.events.collisionT, 'var(--crit)', 'ON 충돌', 'bottom']);
  if (isNum(runs.off.events.groundingT)) marks.push([runs.off.events.groundingT, 'var(--crit)', 'OFF 좌초', 'bottom']);
  if (isNum(runs.on.events.groundingT)) marks.push([runs.on.events.groundingT, 'var(--crit)', 'ON 좌초', 'bottom']);
  $('ticks').innerHTML = marks
    .map(([t, color, title, cls]) => `<i class="${cls}" title="${title} T+${Math.round(t)} s" style="left:${(t / meta.duration) * 100}%;background:${color}"></i>`)
    .join('');
}

// 사건 기록: 시각 단추를 누르면 그 장면으로 옮긴다. 지나간 사건과 앞으로 올 사건을 구분해 보여 준다.
const eventItems = { off: [], on: [] };

function describeEvent(meta, e) {
  const name = e.targetId ? targetName(meta, e.targetId) : '';
  switch (e.type) {
    case 'spoof_start':
      return { kind: 'gps', title: '위조 시작', detail: meta.spoof.label ?? '' };
    case 'alarm':
      return {
        kind: 'crit', title: '스푸핑 경보',
        detail: e.reason === 'reacq' ? '재획득 검사: 다시 잡힌 위치가 추측항법 예측과 너무 멂 · 추측항법으로 전환' : '추측항법으로 전환',
      };
    case 'gps_lost':
      return { kind: 'gps', title: 'GPS 끊김 (재밍)', detail: '추측항법으로 버팀' };
    case 'gps_reacquired':
      return { kind: 'gps', title: 'GPS 다시 잡힘', detail: meta.spoof.type === 'jam_spoof' ? '가짜 신호일 수 있음' : '' };
    case 'ais_ghost':
      return { kind: 'warn', title: `유령 선박 출현${name ? ` · ${name}` : ''}`, detail: 'AIS에만 있고 실제로는 없는 배' };
    case 'exceed':
      return { kind: 'muted', title: '잔차 임계 초과', detail: '탐지기가 꺼져 있어 경보 없음' };
    case 'avoid_start':
      return {
        kind: 'avoid', title: `회피 시작${name ? ` · ${name}` : ''}`,
        detail: [ENCOUNTER_LABELS[e.encounter] || '', isNum(e.cmdHdg) ? `침로 ${pad3(e.cmdHdg)}°` : ''].filter(Boolean).join(' · '),
      };
    case 'avoid_end':
      return { kind: 'avoid', title: `회피 종료${name ? ` · ${name}` : ''}`, detail: '' };
    case 'colreg_violation':
      return { kind: 'warn', title: `COLREG ${ruleText(e.rule) ? `${ruleText(e.rule)} ` : ''}위반${name ? ` · ${name}` : ''}`, detail: e.detail ?? '' };
    case 'collision':
      return { kind: 'crit', title: `충돌${name ? ` · ${name}` : ''}`, detail: collisionDetail(meta, e) + (e.derived ? ' · 요약에서 추정' : '') };
    case 'grounding':
      return {
        kind: 'crit', title: `좌초${e.hazardId ? ` · ${hazardName(meta, e.hazardId)}` : ''}`,
        detail: [isNum(e.depth) ? `수심 ${e.depth.toFixed(1)} m` : '', isNum(e.sog) ? `${(e.sog * KN).toFixed(1)} kn` : '', e.derived ? '요약에서 추정' : ''].filter(Boolean).join(' · '),
      };
    case 'hazard_avoid_start':
      return {
        kind: 'avoid', title: `위험물 회피 시작${e.hazardId ? ` · ${hazardName(meta, e.hazardId)}` : ''}`,
        detail: [isNum(e.dist) ? `${Math.round(e.dist)} m 앞` : '', isNum(e.cmdHdg) ? `침로 ${pad3(e.cmdHdg)}°` : ''].filter(Boolean).join(' · '),
      };
    case 'hazard_avoid_end':
      return { kind: 'avoid', title: `위험물 회피 종료${e.hazardId ? ` · ${hazardName(meta, e.hazardId)}` : ''}`, detail: '' };
    default:
      return { kind: 'muted', title: String(e.type), detail: e.detail ? String(e.detail) : '' };
  }
}

function renderEventLists() {
  const { meta, runs } = state.data;
  for (const k of ['off', 'on']) {
    const list = $(`eventLog-${k}`);
    const events = displayEvents(meta, runs[k], k);
    list.replaceChildren();
    eventItems[k] = [];
    if (!events.length) {
      const li = document.createElement('li');
      const span = document.createElement('span');
      span.className = 'empty';
      span.textContent = '기록된 사건이 없습니다';
      li.append(document.createElement('span'), span);
      list.append(li);
    }
    for (const e of events) {
      const d = describeEvent(meta, e);
      const li = document.createElement('li');
      li.dataset.kind = d.kind;
      li.dataset.type = e.type;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'time';
      btn.dataset.t = String(e.t);
      btn.textContent = `T+${fmtT(e.t)} s`;
      btn.title = `T+${fmtT(e.t)} s 장면으로 이동`;
      const what = document.createElement('span');
      what.className = 'what';
      const b = document.createElement('b');
      b.textContent = d.title;
      what.append(document.createElement('i'), b);
      if (d.detail) {
        const small = document.createElement('small');
        small.textContent = d.detail;
        what.append(small);
      }
      li.append(btn, what);
      list.append(li);
      eventItems[k].push([li, e.t]);
    }
    const derived = events.filter((e) => e.derived).length;
    $(`evc-${k}`).textContent = events.length ? `${events.length}건${derived ? ` · ${derived}건은 요약에서 추정` : ''}` : '';
  }
  markEvents();
}

function markEvents() {
  for (const k of ['off', 'on']) {
    let now = null;
    for (const [li, t] of eventItems[k]) {
      const future = t > state.t + 1e-6;
      li.classList.toggle('future', future);
      li.classList.remove('now');
      if (!future) now = li;
    }
    now?.classList.add('now');
  }
}

for (const k of ['off', 'on']) {
  $(`eventLog-${k}`).addEventListener('click', (e) => {
    const btn = e.target.closest('button.time');
    if (!btn) return;
    pause();
    seek(Number(btn.dataset.t));
  });
}

function renderJumpButtons() {
  for (const k of ['off', 'on']) {
    const inc = incident(state.data.runs[k].events);
    const btn = $(`jumpCollision-${k}`);
    btn.hidden = !inc;
    if (!inc) continue;
    const what = INCIDENT_LABEL[inc.kind];
    btn.textContent = `${what} 20초 전부터 보기`;
    btn.title = `${what}(T+${fmtT(inc.t)} s) 20초 전인 T+${fmtT(Math.max(0, inc.t - 20))} s부터 1배속으로 재생합니다`;
  }
}

function jumpCollision(k) {
  const tc = state.data && incident(state.data.runs[k].events)?.t;
  if (!isNum(tc)) return;
  state.speed = 1;
  $('speed').value = '1';
  pause();
  seek(Math.max(0, tc - 20));
  play();
}
$('jumpCollision-off').addEventListener('click', () => jumpCollision('off'));
$('jumpCollision-on').addEventListener('click', () => jumpCollision('on'));

// 조작부 잠금: 불러온 로그나 실시간 연결을 볼 때는 시나리오 조작을 막고,
// 서버 계산이 없으면 미리 계산한 조합(속도 1.5 m/s, seed 3)만 고를 수 있다.
function renderSource() {
  const m = mode();
  const generated = m === 'synthetic';
  const ready = state.engine === 'ready';
  if (m === 'file') $('sourceBadge').innerHTML = `불러온 로그 <b>${escapeHtml(state.fileName ?? '')}</b>`;
  else if (m === 'live') $('sourceBadge').innerHTML = `실시간 연결 <b>${escapeHtml(state.live?.url ?? '')}</b>`;
  else $('sourceBadge').textContent = '가상 시나리오';
  $('sourceBadge').dataset.mode = m;
  $('backToSynthetic').hidden = m !== 'file';
  for (const input of document.querySelectorAll('#scenarioSeg input')) input.disabled = !generated;
  // 서버 계산이 없으면 미리 계산한 조합만: 기본 위조는 어디서나, 나머지 공격은 공격 시나리오의 해역에서(회피 켬)만
  for (const input of document.querySelectorAll('#spoofSeg input')) {
    input.disabled = !generated || (!ready && !hasPrecomputed(state.scenario, input.value, state.avoidance));
  }
  $('attackPreset').disabled = !generated || !attackCatalog;
  $('avoidToggle').disabled = !generated || (!ready && !BASIC_SPOOFS.includes(state.spoofType));
  // 미리 계산한 데이터는 결합 탐지기만 있으므로 서버 계산이 없으면 탐지기를 바꿀 수 없다.
  for (const input of document.querySelectorAll('#detectorSeg input')) input.disabled = !generated || !ready;
  $('detectorHint').textContent = ready || !generated ? '오경보 예산으로 보정한 임계값' : '서버 계산이 있으면 바꿀 수 있음';
  $('reseed').disabled = !generated || !ready;
  $('rate').disabled = !generated || !ready || !usesRate(state.spoofType);
  $('seedCount').disabled = !ready;
  $('seedOut').textContent = generated ? `seed ${state.seed}` : '';
  updateRateOut();
  renderAvoidText();
}

function renderAvoidText() {
  const on = $('avoidToggle').checked;
  $('avoidText').textContent = on ? '켬 · 위험하면 우현으로 변침' : '끔 · 항로만 따라감';
}

function setEngineBadge(kind, text, title) {
  $('engineBadge').dataset.state = kind;
  $('engineText').textContent = text;
  $('engineBadge').title = title;
}

// ── 조작 ────────────────────────────────────────────────

function updateRateOut() {
  const note = state.engine === 'loading' ? ' · 서버 확인 중' : state.engine === 'fallback' ? ' · 고정' : '';
  $('rateOut').textContent = `${state.rate.toFixed(1)} m/s (${(state.rate * KN).toFixed(1)} kn)${note}`;
}

// 공격자 의도 카드: 고른 공격 시나리오(있으면)와 공격 방식의 설명
function renderAttackCard() {
  const card = $('attackCard');
  const type = attackType(state.spoofType);
  if (!type || state.spoofType === 'none' || mode() !== 'synthetic') { card.hidden = true; return; }
  const preset = presetById(state.preset);
  card.hidden = false;
  card.dataset.vector = type.vector.includes('AIS') ? 'ais' : type.vector.includes('재밍') ? 'jam' : 'gps';
  $('attackTitle').textContent = preset ? `공격 시나리오 · ${preset.title}` : `공격 방식 · ${type.label}`;
  $('attackVector').textContent = type.vector;
  $('attackSub').textContent = preset ? `${preset.scenarioLabel} · ${type.label}` : '';
  $('attackStory').textContent = preset ? preset.story : '';
  $('attackIntent').textContent = preset ? preset.intent : '';
  $('attackIntent').parentElement.hidden = !preset;
  $('attackHow').textContent = type.how;
  $('attackEffect').textContent = type.effect;
  $('attackClue').textContent = type.clue;
}

async function loadAttackCatalog() {
  try {
    const res = await fetch('data/attacks.json');
    if (!res.ok) return;
    attackCatalog = await res.json();
  } catch {
    return;
  }
  const sel = $('attackPreset');
  for (const p of attackCatalog.presets) {
    const opt = document.createElement('option');
    opt.value = p.id;
    opt.textContent = `${p.title} · ${p.scenarioLabel.replace(/ \(.*\)$/, '')}`;
    sel.append(opt);
  }
  renderSource();
  renderAttackCard();
}

function clearPreset() {
  if (!state.preset) return;
  state.preset = null;
  $('attackPreset').value = '';
}

$('attackPreset').addEventListener('change', (e) => {
  const p = presetById(e.target.value);
  state.preset = p ? p.id : null;
  if (p) {
    const scenarioChanged = state.scenario !== p.scenario;
    Object.assign(state, { scenario: p.scenario, spoofType: p.spoof, rate: p.rate, seed: p.seed, avoidance: p.avoidance });
    $(`sc-${p.scenario}`).checked = true;
    $(`sp-${p.spoof}`).checked = true;
    $('rate').value = p.rate;
    $('avoidToggle').checked = p.avoidance;
    renderAvoidText();
    if (scenarioChanged) loadCurve();
  }
  renderSource();
  renderAttackCard();
  regenerate();
});
$('scenarioSeg').addEventListener('change', (e) => {
  state.scenario = e.target.value;
  clearPreset();
  // 서버 계산이 없을 때 이 해역에 미리 계산한 결과가 없는 공격이면 서서히 틀기로 돌아간다
  if (state.engine !== 'ready' && !hasPrecomputed(state.scenario, state.spoofType, state.avoidance)) {
    state.spoofType = 'drift';
    $('sp-drift').checked = true;
  }
  renderSource();
  renderAttackCard();
  regenerate();
  loadCurve();
});
$('spoofSeg').addEventListener('change', (e) => {
  state.spoofType = e.target.value;
  clearPreset();
  renderSource();
  renderAttackCard();
  regenerate();
});
$('detectorSeg').addEventListener('change', (e) => { state.detector = e.target.value; regenerate({ keepTime: true }); });
$('avoidToggle').addEventListener('change', (e) => {
  state.avoidance = e.target.checked;
  clearPreset();
  renderAttackCard();
  renderAvoidText();
  regenerate({ keepTime: true });
});
$('rate').addEventListener('input', (e) => {
  state.rate = Number(e.target.value);
  clearPreset();
  renderAttackCard();
  updateRateOut();
  renderCurve();
  regenerate({ keepTime: true });
});
$('reseed').addEventListener('click', () => { state.seed += 1; clearPreset(); renderAttackCard(); regenerate({ keepTime: true }); });
$('seedCount').addEventListener('change', (e) => { state.seeds = Number(e.target.value); loadCurve(); });
$('viewSeg').addEventListener('change', (e) => {
  state.view = e.target.value;
  if (!state.data) return;
  applyView();
  setTime(state.t);
});
$('play').addEventListener('click', () => (state.playing ? pause() : play()));
$('rewind').addEventListener('click', () => seek(0));
$('scrub').addEventListener('input', (e) => { pause(); seek(Number(e.target.value)); });
$('speed').addEventListener('change', (e) => { state.speed = Number(e.target.value); });

// ── 로그 불러오기 (.json, .ndjson) ─────────────────────────

function looksLikeNdjson(text) {
  const nl = text.indexOf('\n');
  if (nl < 0) return false;
  try {
    const first = JSON.parse(text.slice(0, nl));
    return !!first && typeof first === 'object' && (first.type === 'meta' || first.type === 'hello');
  } catch {
    return false;
  }
}

async function parseLogText(name, text) {
  const body = text.replace(/^﻿/, '').trim();
  if (!body) throw new Error('파일이 비어 있습니다');
  if (/\.(ndjson|jsonl)$/i.test(name) || looksLikeNdjson(body)) {
    let fmt;
    try {
      fmt = await import('./logfmt.js');
    } catch {
      throw new Error('NDJSON 로그를 읽는 모듈(src/logfmt.js)을 불러오지 못했습니다. JSON 로그는 그대로 읽을 수 있습니다');
    }
    if (typeof fmt.parseNdjson !== 'function') throw new Error('src/logfmt.js에 parseNdjson 함수가 없습니다');
    let json;
    try {
      json = fmt.parseNdjson(body);
    } catch (err) {
      throw new Error(`NDJSON을 읽지 못했습니다 (${shortError(err)})`);
    }
    return normalizeLog(json);
  }
  let json;
  try {
    json = JSON.parse(body);
  } catch (err) {
    throw new Error(`JSON 문법 오류입니다 (${shortError(err)})`);
  }
  return normalizeLog(json);
}

$('logFile').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  clearError();
  try {
    const data = await parseLogText(file.name, await file.text());
    if (state.live) stopLive({ restore: false });
    data.meta.source = 'file';
    state.fileName = file.name;
    pause();
    load(data);
  } catch (err) {
    showError(`${file.name}을(를) 재생하지 못했습니다. ${shortError(err)}. README의 로그 형식(spoofguard.log/1·2)과 맞는지 확인해 주세요.`);
  }
});
$('backToSynthetic').addEventListener('click', () => { clearError(); regenerate({ force: true }); });

// 서버 실험 화면(lab.js)에서 고른 실행의 로그(GET /api/runs/{id}/log)를 위 두 패널에 연다. 불러온 로그와 같게 다룬다.
function openServerLog(json, name) {
  const data = normalizeLog(json);
  if (state.live) stopLive({ restore: false });
  data.meta.source = 'file';
  state.fileName = name;
  pause();
  clearError();
  load(data);
  document.querySelector('.panels')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ── 내보내기 (logfmt.js + export.js, 동적 import) ─────────

const EXPORT_IDS = ['exportJson', 'exportNdjson', 'exportCsv', 'exportCurveCsv'];
let exportMods = null;
function loadExportModules() {
  if (!exportMods) {
    exportMods = Promise.all([import('./logfmt.js'), import('./export.js')]).then(([fmt, io]) => ({ fmt, io }));
    exportMods.catch(() => { exportMods = null; });
  }
  return exportMods;
}

function setExportStatus(text) {
  $('exportStatus').textContent = text;
}

async function refreshExportMenu() {
  for (const id of EXPORT_IDS) $(id).disabled = true;
  setExportStatus('내보내기 모듈 확인 중…');
  let mods;
  try {
    mods = await loadExportModules();
  } catch {
    $('exportMenu').dataset.unavailable = 'true';
    setExportStatus('내보내기 모듈(src/logfmt.js, src/export.js)을 불러오지 못해 지금은 내보낼 수 없습니다.');
    return;
  }
  delete $('exportMenu').dataset.unavailable;
  const has = (fn) => typeof mods.fmt[fn] === 'function' && typeof mods.io.downloadText === 'function';
  $('exportJson').disabled = !state.data || !has('toJson');
  $('exportNdjson').disabled = !state.data || !has('toNdjson');
  $('exportCsv').disabled = !state.data || !has('toCsv');
  $('exportCurveCsv').disabled = !state.curve || !has('curveToCsv');
  const notes = [];
  if (!state.data) notes.push('리플레이가 아직 없습니다.');
  if (!state.curve) notes.push('탐지 한계 곡선이 아직 없습니다.');
  if (['toJson', 'toNdjson', 'toCsv', 'curveToCsv'].some((fn) => !has(fn))) notes.push('일부 형식은 모듈에 함수가 없어 쓸 수 없습니다.');
  setExportStatus(notes.join(' '));
}

function exportBase() {
  const meta = state.data.meta, m = mode();
  if (m === 'file') return `${(state.fileName ?? 'log').replace(/\.(nd)?jsonl?$/i, '')}-v2`;
  if (m === 'live') {
    const d = new Date(), p = (n) => String(n).padStart(2, '0');
    return `spoofguard-live-${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  }
  const sp = meta.spoof;
  const rate = sp.type === 'drift' && isNum(sp.rate) ? `-${sp.rate.toFixed(1)}mps` : '';
  return `spoofguard-${meta.scenario ?? 'log'}-${sp.type ?? 'spoof'}${rate}-seed${meta.seed ?? 0}${meta.avoidance.enabled ? '' : '-noavoid'}`;
}

async function doExport(kind) {
  let mods;
  try {
    mods = await loadExportModules();
  } catch {
    setExportStatus('내보내기 모듈(src/logfmt.js, src/export.js)을 불러오지 못해 지금은 내보낼 수 없습니다.');
    return;
  }
  const { fmt, io } = mods;
  let files;
  try {
    if (kind === 'json') files = [[`${exportBase()}.json`, fmt.toJson(state.data), 'application/json']];
    else if (kind === 'ndjson') files = [[`${exportBase()}.ndjson`, fmt.toNdjson(state.data), 'application/x-ndjson']];
    else if (kind === 'csv') files = ['off', 'on'].map((k) => [`${exportBase()}-${k}.csv`, fmt.toCsv(state.data, k), 'text/csv']);
    else {
      const cm = state.curve.meta;
      files = [[`spoofguard-curve-${cm.scenario ?? state.scenario}-${cm.seeds}seeds.csv`, fmt.curveToCsv(state.curve), 'text/csv']];
    }
  } catch (err) {
    setExportStatus(`내보낼 내용을 만들지 못했습니다. ${shortError(err)}.`);
    return;
  }
  const blocked = [];
  for (const [name, text, mime] of files) {
    let ok = false;
    try { ok = io.downloadText(name, text, mime) !== false; } catch { ok = false; }
    if (!ok) blocked.push([name, text]);
  }
  const names = files.map(([n]) => n).join(', ');
  if (!blocked.length) {
    setExportStatus(`${names} 파일을 내려받았습니다.`);
    return;
  }
  const text = blocked.length === 1 ? blocked[0][1] : blocked.map(([n, t]) => `# ${n}\n${t}`).join('\n');
  let copied = false;
  try { copied = typeof io.copyText === 'function' && (await io.copyText(text)); } catch { copied = false; }
  setExportStatus(copied
    ? `이 화면에서는 파일 다운로드가 막혀 있어 ${blocked.map(([n]) => n).join(', ')}의 내용을 클립보드에 복사했습니다. 텍스트 편집기에 붙여 넣어 저장해 주세요.`
    : '이 화면에서는 파일 다운로드와 클립보드 복사가 모두 막혀 있어 내보낼 수 없습니다.');
}

$('exportMenu').addEventListener('toggle', () => { if ($('exportMenu').open) refreshExportMenu(); });
$('exportJson').addEventListener('click', () => doExport('json'));
$('exportNdjson').addEventListener('click', () => doExport('ndjson'));
$('exportCsv').addEventListener('click', () => doExport('csv'));
$('exportCurveCsv').addEventListener('click', () => doExport('curve'));
// 메뉴 바깥을 누르면 닫는다. export.js가 내려받기용으로 잠깐 붙였다 누르는 <a download>는 제외한다.
document.addEventListener('click', (e) => {
  if (!$('exportMenu').open || e.target.closest('#exportMenu, a[download]')) return;
  $('exportMenu').open = false;
});

// ── 실시간 연결 (live.js, 동적 import) ─────────────────────

let liveTimer = null;
let liveDirty = false;
let lastLiveRefresh = 0;

function setLiveStatus(kind, text) {
  $('liveStatus').dataset.state = kind;
  $('liveStatus').textContent = text;
}

function renderLiveControls() {
  const s = state.live, btn = $('liveConnect');
  $('liveUrl').disabled = !!s;
  if (!s) btn.textContent = '연결';
  else if (s.phase === 'connecting') btn.textContent = '취소';
  else if (s.phase === 'open') btn.textContent = '연결 끊기';
  else btn.textContent = '이전 화면으로';
}

// LiveClient 콜백 인자를 §3 메시지 모양으로 맞춘다(메시지 전체든 본문만이든 받는다).
function asMessage(type, args) {
  const [a, b] = args;
  if (a && typeof a === 'object' && a.type === type) return a;
  if (type === 'meta') return a && typeof a === 'object' ? { type, schema: SCHEMA_V2, meta: a.meta ?? a } : null;
  if (type === 'step') return a && typeof a === 'object' ? { type, ...a } : null;
  if (type === 'event') {
    if (typeof a === 'string') return { type, run: a, event: b };
    return a && typeof a === 'object' && a.event ? { type, ...a } : null;
  }
  if (type === 'end') return { type, ...(a && typeof a === 'object' ? (a.runs ? a : { runs: a }) : {}) };
  return null;
}

function scheduleLiveRefresh() {
  liveDirty = true;
  if (liveTimer) return;
  liveTimer = setTimeout(refreshLive, Math.max(0, LIVE_REFRESH_MS - (performance.now() - lastLiveRefresh)));
}

function refreshLive() {
  liveTimer = null;
  const s = state.live;
  if (!s || !liveDirty) return;
  liveDirty = false;
  lastLiveRefresh = performance.now();
  let raw;
  try {
    raw = s.builder.log;
  } catch (err) {
    setLiveStatus('error', `받은 기록을 읽지 못했습니다. ${shortError(err)}`);
    return;
  }
  if (!raw?.runs?.off?.frames || raw.runs.off.frames.length < 2 || !raw.runs.on?.frames || raw.runs.on.frames.length < 2) return;
  let data;
  try {
    data = normalizeLog(raw);
  } catch (err) {
    setLiveStatus('error', `받은 기록을 읽지 못했습니다. ${shortError(err)}`);
    return;
  }
  data.meta.source = 'live';
  const first = !s.received;
  s.received = true;
  const follow = s.follow;
  clearError();
  if (first) pause();
  load(data, { keepTime: !first, keepView: !first });
  if (follow) setTime(lastTime(data));
  s.follow = follow;
  if (s.phase === 'open') setLiveStatus('open', s.ended ? `수신 완료 · ${Math.round(lastTime(data))} s` : `수신 중 · T+${Math.round(lastTime(data))} s`);
}

async function connectLive() {
  const url = $('liveUrl').value.trim();
  if (!/^wss?:\/\/\S+$/i.test(url)) {
    setLiveStatus('error', 'ws:// 또는 wss://로 시작하는 주소를 넣어 주세요');
    return;
  }
  setLiveStatus('connecting', '실시간 연결 모듈 불러오는 중…');
  let mod;
  try {
    mod = await import('./live.js');
  } catch {
    setLiveStatus('error', '실시간 연결 모듈(src/live.js)을 불러오지 못해 연결할 수 없습니다');
    return;
  }
  if (typeof mod.LiveClient !== 'function' || typeof mod.LiveLogBuilder !== 'function') {
    setLiveStatus('error', 'src/live.js에 LiveClient 또는 LiveLogBuilder가 없습니다');
    return;
  }
  const session = {
    url, phase: 'connecting', follow: true, received: false, ended: false,
    prev: { data: state.data, fileName: state.fileName },
    builder: new mod.LiveLogBuilder(), client: null,
  };
  const feed = (type) => (...args) => {
    if (state.live !== session) return;
    const msg = asMessage(type, args);
    if (!msg) return;
    try {
      session.builder.push(msg);
    } catch (err) {
      setLiveStatus('error', `메시지를 처리하지 못했습니다. ${shortError(err)}`);
      return;
    }
    if (type === 'end') session.ended = true;
    scheduleLiveRefresh();
  };
  try {
    session.client = new mod.LiveClient(url, {
      onStatus: (st, detail) => onLiveStatus(session, st, detail),
      onMeta: feed('meta'), onStep: feed('step'), onEvent: feed('event'), onEnd: feed('end'),
      onError: (err) => { if (state.live === session) setLiveStatus('error', shortError(err) || '연결 오류'); },
    });
  } catch (err) {
    setLiveStatus('error', `연결을 만들지 못했습니다. ${shortError(err)}`);
    return;
  }
  state.live = session;
  renderLiveControls();
  setLiveStatus('connecting', `${url}에 연결 중…`);
  try {
    await session.client.connect();
  } catch (err) {
    if (state.live !== session) return;
    stopLive({ restore: false });
    setLiveStatus('error', `연결하지 못했습니다. ${shortError(err) || '서버가 응답하지 않습니다'}`);
    return;
  }
  if (state.live !== session) return;
  session.phase = 'open';
  renderLiveControls();
  // 중계 서버는 요청을 받지 않는다. 파일에 쌓인 줄과 새로 붙는 줄을 보내 주기만 한다.
  setLiveStatus('open', '연결됨 · 중계 서버가 보내는 실행을 기다리는 중');
}

// live.js: onStatus(status, detail), status는 'connecting' | 'open' | 'streaming' | 'closed' | 'error'
function onLiveStatus(session, st, detail) {
  if (state.live !== session) return;
  const key = String(typeof st === 'string' ? st : st?.state ?? st?.status ?? st?.type ?? '');
  const msg = typeof detail === 'string' && detail ? detail : st && typeof st === 'object' && st.message ? String(st.message) : '';
  if (/close|disconnect/i.test(key)) {
    if (!session.received) {
      stopLive({ restore: false });
      setLiveStatus('error', msg || '연결이 끊겼습니다');
      return;
    }
    session.phase = 'closed';
    setLiveStatus('idle', `연결이 끊겼습니다 · 받은 ${state.data ? Math.round(lastTime(state.data)) : 0} s 기록을 보고 있습니다`);
  } else if (/streaming/i.test(key)) {
    if (session.phase === 'connecting') session.phase = 'open';
    if (!session.received) setLiveStatus('open', '수신 중…');
  } else if (/open|connected|ready/i.test(key)) {
    if (session.phase === 'connecting') session.phase = 'open';
    setLiveStatus('open', msg || '연결됨');
  } else if (/connecting/i.test(key)) {
    setLiveStatus('connecting', msg || '연결 중…');
  } else if (/error/i.test(key)) {
    setLiveStatus('error', msg || '연결 오류');
  } else if (msg || key) {
    setLiveStatus(session.phase === 'open' ? 'open' : 'connecting', msg || key);
  }
  renderLiveControls();
}

// 연결을 끊는다. restore면 연결 전에 보던 화면(가상 시나리오 또는 불러온 로그)으로 돌아간다.
function stopLive({ restore }) {
  const s = state.live;
  if (!s) return;
  state.live = null;
  clearTimeout(liveTimer);
  liveTimer = null;
  liveDirty = false;
  try { if (s.phase === 'open') s.client?.stop?.(); } catch { /* 이미 닫힘 */ }
  try { s.client?.close?.(); } catch { /* 이미 닫힘 */ }
  renderLiveControls();
  setLiveStatus('idle', '연결 안 됨');
  if (restore && mode() === 'live') {
    pause();
    if (s.prev.data) {
      state.fileName = s.prev.fileName;
      load(s.prev.data);
    } else {
      regenerate({ force: true });
    }
  } else if (state.data) {
    renderSource();
    setTime(state.t);
  }
}

$('liveConnect').addEventListener('click', () => {
  if (state.live) stopLive({ restore: true });
  else connectLive();
});
$('liveUrl').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !state.live) connectLive(); });

// ── 키보드·테마·시작 ─────────────────────────────────────

document.addEventListener('keydown', (e) => {
  if (e.target.closest('input, select, button, textarea, label, summary')) return;
  if (!state.data) return;
  if (e.code === 'Space') { e.preventDefault(); state.playing ? pause() : play(); }
  if (e.key === 'ArrowRight') seek(state.t + 5);
  if (e.key === 'ArrowLeft') seek(state.t - 5);
});

function onTheme() {
  refreshChartTokens();
  panels.off.applyTheme();
  panels.on.applyTheme();
  drawCharts();
  renderCurve();
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', onTheme);
new MutationObserver(onTheme).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

// 시작: 미리 계산한 결과를 먼저 그려 두고(조우 직후 시점에서 멈춤), 서버 api는 뒤에서 확인한다.
state.avoidance = $('avoidToggle').checked;
renderSource();
renderLiveControls();
regenerate();
loadCurve();
loadAttackCatalog();
updateCompass();
document.fonts?.ready.then(() => { refreshChartTokens(); drawCharts(); renderCurve(); });
requestAnimationFrame(tick);

// 실시간 연결 기본 주소(config.json의 liveUrl). 컨테이너 이미지는 같은 출처의 /ws(nginx가 api로 중계)를 쓴다.
deployConfig
  .then((cfg) => {
    const live = typeof cfg?.liveUrl === 'string' ? cfg.liveUrl.trim() : '';
    if (!live) return;
    const url = live.startsWith('/') ? `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${live}` : live;
    const input = $('liveUrl');
    if (input.value === input.defaultValue) input.value = url;
  })
  .catch(() => {});

engine.ready.then(
  (info) => {
    state.engine = 'ready';
    const code = String(info.codeVersion ?? '').slice(0, 8);
    setEngineBadge('ready', `서버 계산 · 코드 ${code}`,
      `서버 api가 python/spoofguard(코드 ${info.codeVersion}${info.gitCommit ? `, 커밋 ${info.gitCommit}` : ''})로 계산합니다. 같은 입력은 캐시에서 바로 돌려줍니다`);
    renderSource();
    if (state.curve) $('curveStatus').textContent += ' · 이제 조건을 바꾸면 서버에서 다시 계산합니다';
    // 서버 실험·통계 화면: api가 있을 때만 불러온다
    import('./lab.js')
      .then((lab) => lab.initLab({ request: engine.request, openLog: openServerLog, health: info }))
      .catch((err) => console.error('서버 실험 화면을 불러오지 못했습니다', err));
  },
  (err) => {
    state.engine = 'fallback';
    setEngineBadge('fallback', '미리 계산한 결과', `서버 api에 닿지 못했습니다: ${err.message}`);
    renderSource();
  },
);
