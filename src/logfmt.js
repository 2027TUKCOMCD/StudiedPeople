// 로그 형식 변환: v2로 올리기, JSON·NDJSON·CSV. 메시지 모양은 docs/design-v2.md §2·§3.
// python/spoofguard/logio.py와 결과(키 순서, 숫자 표기, CSV 열)가 같도록 맞춰 두었다.
// 한쪽을 고치면 다른 쪽도 고치고 tests/web/unit/fixtures를 다시 만든다(make_fixtures.py).

export const SCHEMA = 'spoofguard.log/2';
const SCHEMA_V1 = 'spoofguard.log/1';
const RUNS = ['off', 'on'];
const DEFAULT_THRESHOLDS = { collision: 50, danger: 200, residual: 35 };
const SUMMARY_KEYS = ['alarmT', 'exceedT', 'collisionT', 'collisionTargetId', 'minRange', 'minRangeT',
  'minRangeTargetId', 'maxXte', 'colregViolations', 'avoidActiveS'];
export const CSV_COLUMNS = ['run', 't', 'own_x', 'own_y', 'own_hdg', 'own_sog', 'gps_x', 'gps_y', 'est_x', 'est_y',
  'residual', 'alarm', 'nav', 'avoid_active', 'avoid_target', 'range', 'nearest_id', 'xte', 'after'];
const CSV_TARGET_FIELDS = ['x', 'y', 'hdg', 'sog', 'valid'];
export const CURVE_CSV_COLUMNS = ['scenario', 'threshold', 'rate', 'detect', 'delay_median', 'collision_on', 'near_on',
  'collision_off', 'near_off', 'false_alarm', 'min_rate', 'variant'];

const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const obj = (v) => (isObj(v) ? v : {});
const r2 = (v) => Math.floor(v * 100 + 0.5) / 100;
const dist = (ax, ay, bx, by) => { const dx = bx - ax, dy = by - ay; return Math.sqrt(dx * dx + dy * dy); };

// ── v1 → v2 ──────────────────────────────────────────────

function nearest(own, targets) {
  if (!(isNum(own.x) && isNum(own.y))) return [null, null];
  let best = null, bestId = null;
  for (const tg of targets) {
    if (!isObj(tg) || tg.valid === false || !(isNum(tg.x) && isNum(tg.y))) continue;
    const d = dist(own.x, own.y, tg.x, tg.y);
    if (best === null || d < best) { best = d; bestId = tg.id ?? null; }
  }
  return best === null ? [null, null] : [r2(best), bestId];
}

// 프레임 하나: target → targets, 빠진 est·avoid·colreg·m 값을 채운다(sog·valid·after는 뒤에서).
function convertFrame(f) {
  if (!isObj(f)) return f;
  const g = {};
  for (const [k, v] of Object.entries(f)) {
    if (k === 'target' && !has(f, 'targets')) {
      if (isObj(v)) {
        const tg = { id: has(v, 'id') ? v.id : 'T1' };
        for (const [kk, vv] of Object.entries(v)) if (kk !== 'id') tg[kk] = vv;
        g.targets = [tg];
      } else {
        g.targets = [];
      }
    } else {
      g[k] = v;
    }
  }
  if (Array.isArray(g.targets)) {
    g.targets = g.targets.map((tg, i) => {
      if (!isObj(tg)) return tg;
      const c = { ...tg };
      if (!has(c, 'id')) c.id = `T${i + 1}`;
      return c;
    });
  }
  if (!has(g, 'est') && isObj(g.gps)) g.est = { ...g.gps };
  if (!has(g, 'avoid')) g.avoid = { active: false, targetId: null, cmdHdg: null };
  if (!has(g, 'colreg')) g.colreg = [];
  if (!has(g, 'm') || isObj(g.m)) {
    const m = { ...obj(g.m) };
    if (!has(m, 'range') || !has(m, 'nearestId')) {
      const [rng, nid] = nearest(obj(g.own), Array.isArray(g.targets) ? g.targets : []);
      if (!has(m, 'range')) m.range = rng;
      if (!has(m, 'nearestId')) m.nearestId = nid;
    }
    if (!has(m, 'xte')) m.xte = null;
    g.m = m;
  }
  return g;
}

// 타선의 빠진 sog는 앞뒤 프레임 위치로 계산하고, 빠진 valid는 true로 둔다.
function fillTargetMotion(frames) {
  const pos = frames.map((f) => {
    const d = new Map();
    if (isObj(f) && Array.isArray(f.targets)) {
      for (const tg of f.targets) if (isObj(tg) && isNum(tg.x) && isNum(tg.y)) d.set(tg.id ?? null, [tg.x, tg.y]);
    }
    return d;
  });
  const speed = (i, j, id) => {
    const a = frames[i], b = frames[j];
    if (!pos[i].has(id) || !pos[j].has(id) || !(isNum(a.t) && isNum(b.t))) return null;
    const dt = b.t - a.t;
    if (dt <= 0) return null;
    const [ax, ay] = pos[i].get(id), [bx, by] = pos[j].get(id);
    return r2(dist(ax, ay, bx, by) / dt);
  };
  const n = frames.length;
  frames.forEach((f, i) => {
    if (!isObj(f) || !Array.isArray(f.targets)) return;
    for (const tg of f.targets) {
      if (!isObj(tg)) continue;
      if (!has(tg, 'sog')) {
        const id = tg.id ?? null;
        let s = i + 1 < n && isObj(frames[i + 1]) ? speed(i, i + 1, id) : null;
        if (s === null && i > 0 && isObj(frames[i - 1])) s = speed(i - 1, i, id);
        tg.sog = s;
      }
      if (!has(tg, 'valid')) tg.valid = true;
    }
  });
}

// 프레임에서 요약값(events)을 계산한다. 로그에 요약이 없거나 스트림이 중간에 끊겼을 때 쓴다.
export function summarizeFrames(frames, thresholds = null, dt = null, eventLog = null) {
  const th = obj(thresholds);
  const coll = isNum(th.collision) ? th.collision : DEFAULT_THRESHOLDS.collision;
  const step = isNum(dt) ? dt : 1;
  let alarmT = null, collisionT = null, collisionId = null;
  let minRange = null, minT = null, minId = null, maxXte = 0, active = 0;
  for (const f of frames) {
    if (!isObj(f)) continue;
    const t = f.t ?? null;
    const det = obj(f.det), m = obj(f.m);
    if (alarmT === null && det.alarm === true) alarmT = t;
    const rng = m.range;
    if (isNum(rng)) {
      if (collisionT === null && rng < coll) { collisionT = t; collisionId = m.nearestId ?? null; }
      if (minRange === null || rng < minRange) { minRange = rng; minT = t; minId = m.nearestId ?? null; }
    }
    if (isNum(m.xte)) maxXte = Math.max(maxXte, Math.abs(m.xte));
    if (obj(f.avoid).active === true) active += 1;
  }
  const violations = (eventLog || []).filter((e) => isObj(e) && e.type === 'colreg_violation').length;
  return {
    alarmT, exceedT: null, collisionT, collisionTargetId: collisionId,
    minRange, minRangeT: minT, minRangeTargetId: minId, maxXte,
    colregViolations: violations, avoidActiveS: r2(active * step),
  };
}

// v1/v2 로그를 완전한 v2 로그로 만든다. 빠진 키는 채우고, 있는 값과 키 순서는 그대로 둔다.
// 입력 객체는 바꾸지 않는다(하위 객체 일부는 결과와 공유한다). 두 번 적용해도 결과가 같다.
export function upgradeLog(log) {
  if (!isObj(log)) throw new Error('로그가 JSON 객체가 아닙니다');
  const schema = log.schema ?? null;
  if (schema !== null && schema !== SCHEMA_V1 && schema !== SCHEMA) throw new Error(`지원하지 않는 스키마입니다: ${schema}`);
  const runsIn = log.runs;
  if (!isObj(runsIn) || !isObj(runsIn.off) || !isObj(runsIn.on)) throw new Error('runs.off와 runs.on이 필요합니다');
  for (const k of RUNS) if (!Array.isArray(runsIn[k].frames)) throw new Error('각 실행에 frames 배열이 필요합니다');

  const v1 = RUNS.some((k) => runsIn[k].frames.some((f) => isObj(f) && has(f, 'target') && !has(f, 'targets')));
  const frames = {};
  for (const k of RUNS) {
    frames[k] = runsIn[k].frames.map(convertFrame);
    fillTargetMotion(frames[k]);
  }

  const meta = isObj(log.meta) ? { ...log.meta } : {};
  const ff = frames.off.filter(isObj);
  if (!has(meta, 'source')) meta.source = 'file';
  if (!has(meta, 'scenarioLabel')) meta.scenarioLabel = meta.scenario ?? '불러온 로그';
  if (!has(meta, 'dt')) meta.dt = ff.length >= 2 && isNum(ff[0].t) && isNum(ff[1].t) ? ff[1].t - ff[0].t : 1;
  if (!has(meta, 'duration')) meta.duration = ff.length && isNum(ff[ff.length - 1].t) ? ff[ff.length - 1].t : 0;
  if (!has(meta, 'route')) {
    const a = ff.length ? obj(ff[0].own) : {}, b = ff.length ? obj(ff[ff.length - 1].own) : {};
    meta.route = [a, b].every((p) => isNum(p.x) && isNum(p.y)) ? [[a.x, a.y], [b.x, b.y]] : [];
  }
  if (!has(meta, 'origin')) meta.origin = null;
  if (!has(meta, 'targets')) {
    const ids = [];
    for (const k of RUNS) {
      for (const f of frames[k]) {
        if (!isObj(f) || !Array.isArray(f.targets)) continue;
        for (const tg of f.targets) if (isObj(tg) && !ids.includes(tg.id ?? null)) ids.push(tg.id ?? null);
      }
    }
    meta.targets = ids.map((id) => ({ id }));
  }
  if (Array.isArray(meta.targets)) {
    meta.targets = meta.targets.map((tg) => {
      if (!isObj(tg)) return tg;
      const c = { ...tg };
      const id = c.id;
      const name = typeof id !== 'string' ? '타선'
        : v1 && id === 'T1' ? '타선' : `타선 ${id.startsWith('T') ? id.slice(1) : id}`;
      for (const [key, val] of [['name', name], ['source', 'synthetic'], ['mmsi', null], ['length', 40]]) {
        if (!has(c, key)) c[key] = val;
      }
      return c;
    });
  }
  const th = isObj(meta.thresholds) ? { ...meta.thresholds } : {};
  for (const [key, val] of Object.entries(DEFAULT_THRESHOLDS)) if (!has(th, key)) th[key] = val;
  meta.thresholds = th;
  const sp = isObj(meta.spoof) ? { ...meta.spoof } : {};
  for (const [key, val] of [['type', null], ['label', '로그 기준'], ['start', null]]) if (!has(sp, key)) sp[key] = val;
  meta.spoof = sp;
  if (!has(meta, 'natural')) meta.natural = [];
  if (!has(meta, 'avoidance')) meta.avoidance = { enabled: false, dSafe: null };

  const runs = {};
  for (const k of RUNS) {
    const src = runsIn[k];
    const eventLog = Array.isArray(src.eventLog) ? [...src.eventLog] : [];
    const ev = isObj(src.events) ? { ...src.events } : {};
    if (SUMMARY_KEYS.some((key) => !has(ev, key))) {
      const calc = summarizeFrames(frames[k], meta.thresholds, meta.dt ?? null, eventLog);
      for (const key of SUMMARY_KEYS) if (!has(ev, key)) ev[key] = calc[key];
    }
    const collT = ev.collisionT;
    for (const f of frames[k]) {
      if (isObj(f) && !has(f, 'after')) f.after = isNum(collT) && isNum(f.t) && f.t > collT;
    }
    const run = { frames: frames[k], events: ev, eventLog };
    for (const [key, val] of Object.entries(src)) if (!has(run, key)) run[key] = val;
    runs[k] = run;
  }
  for (const [key, val] of Object.entries(runsIn)) if (!has(runs, key)) runs[key] = val;

  const out = { schema: SCHEMA, meta, runs };
  for (const [key, val] of Object.entries(log)) if (!has(out, key)) out[key] = val;
  return out;
}

// ── JSON / NDJSON ────────────────────────────────────────

export function toJson(log) {
  return JSON.stringify(upgradeLog(log));
}

const eventT = (e) => (isObj(e) && isNum(e.t) ? e.t : -Infinity);

// 로그를 §3 메시지로 푼다: meta, (step, 그 시각까지의 event…)…, end. hello는 서버가 따로 보낸다.
export function* iterMessages(log) {
  const v2 = upgradeLog(log);
  const runs = v2.runs;
  yield { type: 'meta', schema: SCHEMA, meta: v2.meta };
  const off = runs.off.frames, on = runs.on.frames;
  const ptr = { off: 0, on: 0 };
  function* flush(limit) {
    for (const k of RUNS) {
      const el = runs[k].eventLog;
      while (ptr[k] < el.length && eventT(el[ptr[k]]) <= limit) {
        yield { type: 'event', run: k, event: el[ptr[k]] };
        ptr[k] += 1;
      }
    }
  }
  const n = Math.max(off.length, on.length);
  for (let i = 0; i < n; i++) {
    const fo = i < off.length ? off[i] ?? null : null;
    const fn = i < on.length ? on[i] ?? null : null;
    const t = obj(fo !== null ? fo : fn).t ?? null;
    const msg = { type: 'step', t };
    if (fo !== null) msg.off = fo;
    if (fn !== null) msg.on = fn;
    yield msg;
    yield* flush(isNum(t) ? t : -Infinity);
  }
  yield* flush(Infinity);
  yield { type: 'end', runs: { off: { events: runs.off.events }, on: { events: runs.on.events } } };
}

export function toNdjson(log) {
  let out = '';
  for (const m of iterMessages(log)) out += JSON.stringify(m) + '\n';
  return out;
}

// 메시지를 하나씩 받아 v2 로그를 키운다(logio.py LogBuilder와 같은 동작).
// end 없이 끊긴 스트림이면 요약값을 받은 프레임에서 계산한다. 새 meta가 오면 처음부터 다시 쌓는다.
export class LogBuilder {
  constructor({ source = null } = {}) {
    this.source = source; // 주면 meta.source를 이 값으로 바꾼다(예: 'live')
    this.hello = null;
    this.error = null;
    this._reset();
  }

  _reset() {
    this._schema = null;
    this._meta = null;
    this._frames = { off: [], on: [] };
    this._eventLog = { off: [], on: [] };
    this._summary = {};
    this._done = false;
    this._cache = null;
  }

  push(msg) {
    if (!isObj(msg)) return;
    switch (msg.type) {
      case 'hello':
        this.hello = msg;
        break;
      case 'meta':
        this._reset();
        this._schema = msg.schema ?? null;
        this._meta = isObj(msg.meta) ? { ...msg.meta } : {};
        break;
      case 'step':
        if (this._meta === null) return;
        for (const k of RUNS) if (isObj(msg[k])) this._frames[k].push(msg[k]);
        break;
      case 'event':
        if (this._meta === null) return;
        if (RUNS.includes(msg.run) && isObj(msg.event)) this._eventLog[msg.run].push(msg.event);
        break;
      case 'end': {
        if (this._meta === null) return;
        const runs = obj(msg.runs);
        for (const k of RUNS) {
          const ev = obj(runs[k]).events;
          if (isObj(ev)) this._summary[k] = ev;
        }
        this._done = true;
        break;
      }
      case 'error':
        this.error = msg.message ?? null;
        break;
      default:
        return;
    }
    this._cache = null;
  }

  get done() { return this._done; }

  get frameCount() { return this._frames.off.length; }

  // 지금까지의 v2 로그. meta를 받기 전이면 null. 다음 push 전까지 같은 객체를 돌려준다.
  get log() {
    if (this._meta === null) return null;
    if (this._cache === null) {
      const runs = {};
      for (const k of RUNS) {
        runs[k] = { frames: this._frames[k], eventLog: this._eventLog[k] };
        if (has(this._summary, k)) runs[k].events = this._summary[k];
      }
      const meta = this.source ? { ...this._meta, source: this.source } : this._meta;
      this._cache = upgradeLog({ schema: this._schema, meta, runs });
    }
    return this._cache;
  }
}

// NDJSON 텍스트를 v2 로그 객체로 읽는다. end 없이 끊긴 스트림, 끝이 잘린 마지막 줄,
// 한 줄짜리 로그 JSON(v1/v2)도 받는다.
export function parseNdjson(text) {
  const lines = String(text).replace(/^﻿/, '').split('\n');
  const nonblank = [];
  lines.forEach((s, i) => { if (s.trim()) nonblank.push(i); });
  const last = nonblank.length ? nonblank[nonblank.length - 1] : -1;
  const b = new LogBuilder();
  for (const i of nonblank) {
    let msg;
    try {
      msg = JSON.parse(lines[i]);
    } catch (err) {
      if (i === last) break; // 쓰는 중에 잘린 마지막 줄
      throw new Error(`${i + 1}번째 줄이 JSON이 아닙니다: ${err.message}`);
    }
    if (isObj(msg) && !has(msg, 'type') && has(msg, 'runs')) return upgradeLog(msg);
    b.push(msg);
  }
  if (b.log === null) throw new Error('meta 메시지가 없습니다' + (b.error ? ` (서버 오류: ${b.error})` : ''));
  return b.log;
}

// ── CSV ──────────────────────────────────────────────────

function csvCell(v) {
  if (v === null || v === undefined) return '';
  if (typeof v === 'boolean') return v ? '1' : '0';
  if (typeof v === 'number') return Number.isFinite(v) ? String(v) : '';
  const s = typeof v === 'string' ? v : JSON.stringify(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const csvLine = (cells) => cells.map(csvCell).join(',');

function csvTargetIds(log) {
  const ids = log.meta.targets.filter((tg) => isObj(tg) && typeof tg.id === 'string').map((tg) => tg.id);
  for (const k of RUNS) {
    for (const f of log.runs[k].frames) {
      if (!isObj(f) || !Array.isArray(f.targets)) continue;
      for (const tg of f.targets) if (isObj(tg) && typeof tg.id === 'string' && !ids.includes(tg.id)) ids.push(tg.id);
    }
  }
  return ids;
}

// 프레임당 한 줄. runKey는 'off', 'on', 'both'(off 다음 on). 참/거짓은 1/0, 값이 없으면 빈 칸.
export function toCsv(log, runKey = 'both') {
  if (![...RUNS, 'both'].includes(runKey)) throw new Error(`run은 off, on, both 중 하나여야 합니다 (${runKey})`);
  const v2 = upgradeLog(log);
  const ids = csvTargetIds(v2);
  const header = [...CSV_COLUMNS];
  for (const id of ids) for (const c of CSV_TARGET_FIELDS) header.push(`tgt_${id}_${c}`);
  const lines = [csvLine(header)];
  for (const k of runKey === 'both' ? RUNS : [runKey]) {
    for (const f of v2.runs[k].frames) {
      if (!isObj(f)) continue;
      const own = obj(f.own), gps = obj(f.gps), est = obj(f.est), det = obj(f.det), av = obj(f.avoid), m = obj(f.m);
      const row = [k, f.t, own.x, own.y, own.hdg, own.sog, gps.x, gps.y, est.x, est.y,
        det.residual, det.alarm, det.nav, av.active, av.targetId, m.range, m.nearestId, m.xte, f.after];
      const byId = new Map();
      for (const tg of Array.isArray(f.targets) ? f.targets : []) if (isObj(tg)) byId.set(tg.id ?? null, tg);
      for (const id of ids) {
        const tg = byId.get(id);
        if (tg) for (const c of CSV_TARGET_FIELDS) row.push(tg[c]);
        else row.push(null, null, null, null, false);
      }
      lines.push(csvLine(row));
    }
  }
  return lines.join('\n') + '\n';
}

// 탐지 한계 곡선(sweep 결과)을 계열(탐지기 변형 또는 임계값)×속도마다 한 줄인 표로 쓴다.
export function curveToCsv(curve) {
  const c = obj(curve);
  const meta = obj(c.meta);
  const rates = meta.rates || [];
  // 계열: 새 곡선은 탐지기 변형(variants), 예전 곡선은 임계값(thresholds)
  const series = Array.isArray(meta.variants)
    ? meta.variants.map((v) => [obj(v).id ?? null, obj(v).threshold ?? null])
    : (meta.thresholds || []).map((th) => [null, th]);
  const at = (key, ...idx) => {
    let v = c[key];
    for (const i of idx) {
      if (!Array.isArray(v) || i >= v.length) return null;
      v = v[i];
    }
    return v ?? null;
  };
  const lines = [csvLine(CURVE_CSV_COLUMNS)];
  series.forEach(([variant, th], j) => {
    rates.forEach((rate, i) => {
      lines.push(csvLine([
        meta.scenario ?? null, th, rate, at('detect', j, i), at('delayMedian', j, i),
        at('collisionOn', j, i), at('nearOn', j, i), at('collisionOff', i), at('nearOff', i),
        at('falseAlarm', j), at('minRate', j), variant,
      ]));
    });
  });
  return lines.join('\n') + '\n';
}
