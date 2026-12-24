// 로그 모델(spoofguard.log/2). v1·v2 JSON을 검증해 뷰어가 쓰는 v2 모양으로 맞춘다.
// 화면 코드는 이 파일이 돌려준 모양만 믿는다: frame.targets 배열, run.events(요약), run.eventLog(사건 목록).

export const SCHEMA_V1 = 'spoofguard.log/1';
export const SCHEMA_V2 = 'spoofguard.log/2';
export const DEFAULT_THRESHOLDS = { collision: 50, danger: 200, residual: 35 };

export const ENCOUNTER_LABELS = {
  none: '',
  headon: '정면 조우',
  crossing_giveway: '횡단 · 피항선',
  crossing_standon: '횡단 · 유지선',
  overtaking: '추월 중',
  overtaken: '추월당함',
};

const num = (v) => typeof v === 'number' && Number.isFinite(v);
const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const fail = (msg) => { throw new Error(msg); };

// ── 검증·변환 ────────────────────────────────────────────

export function normalizeLog(json) {
  if (!isObj(json)) fail('JSON 최상위가 객체가 아닙니다');
  const schema = json.schema;
  if (schema !== undefined && schema !== SCHEMA_V1 && schema !== SCHEMA_V2) {
    fail(`지원하지 않는 로그 스키마입니다 (${String(schema)}). ${SCHEMA_V1} 또는 ${SCHEMA_V2}만 읽습니다`);
  }
  if (!isObj(json.runs)) fail('runs 객체가 없습니다. runs.off와 runs.on이 모두 있어야 합니다');
  for (const k of ['off', 'on']) {
    const run = json.runs[k];
    if (!isObj(run)) fail(`runs.${k} 항목이 없습니다. runs.off와 runs.on이 모두 있어야 합니다`);
    if (!Array.isArray(run.frames)) fail(`runs.${k}.frames 배열이 없습니다`);
    if (run.frames.length < 2) fail(`runs.${k}.frames에 프레임이 2개 이상 있어야 합니다 (지금 ${run.frames.length}개)`);
  }

  const raw = isObj(json.meta) ? json.meta : {};
  const offRaw = json.runs.off.frames, onRaw = json.runs.on.frames;
  for (const [k, frames] of [['off', offRaw], ['on', onRaw]]) {
    for (const i of [0, 1, frames.length - 1]) checkTime(frames[i], `runs.${k}.frames[${i}]`);
  }

  const dt = num(raw.dt) && raw.dt > 0 ? raw.dt : offRaw[1].t - offRaw[0].t;
  if (!(dt > 0)) fail(`프레임 간격(dt)을 알 수 없습니다. meta.dt를 넣거나 frames의 t가 커지게 해 주세요`);
  const lastT = Math.max(offRaw[offRaw.length - 1].t, onRaw[onRaw.length - 1].t);
  const first = offRaw[0], last = offRaw[offRaw.length - 1];
  const route = validRoute(raw.route) ? raw.route : (first.own && last.own && num(first.own.x) && num(last.own.x)
    ? [[first.own.x, first.own.y], [last.own.x, last.own.y]] : [[0, 0], [0, 1]]);

  // 타선 목록: meta.targets가 있으면 그 순서, 없으면 프레임에서 처음 본 순서
  const metaTargets = [];
  const byId = new Map();
  const addTarget = (tg, j) => {
    const id = tg && tg.id != null ? String(tg.id) : `T${j + 1}`;
    if (byId.has(id)) return;
    const entry = {
      source: 'synthetic', mmsi: null, length: 40,
      ...(isObj(tg) ? tg : {}),
      id,
      name: tg && tg.name ? String(tg.name) : (id === 'T1' && !Array.isArray(first.targets) ? '타선' : `타선 ${id.replace(/^T/, '')}`),
    };
    byId.set(id, entry);
    metaTargets.push(entry);
  };
  if (Array.isArray(raw.targets)) raw.targets.forEach((tg, j) => addTarget(tg, j));

  const meta = {
    ...raw,
    source: raw.source ?? 'file',
    scenario: raw.scenario ?? null,
    scenarioLabel: raw.scenarioLabel ?? raw.scenario ?? '불러온 로그',
    rule: raw.rule ?? null,
    seed: raw.seed ?? null,
    dt,
    duration: Math.max(num(raw.duration) ? raw.duration : 0, lastT),
    route,
    origin: isObj(raw.origin) ? raw.origin : null,
    targets: metaTargets,
    thresholds: { ...DEFAULT_THRESHOLDS, ...(isObj(raw.thresholds) ? raw.thresholds : {}) },
    detector: { gain: 0.02, holdSteps: 5, ...(isObj(raw.detector) ? raw.detector : {}) },
    avoidance: { enabled: false, dSafe: 300, ...(isObj(raw.avoidance) ? raw.avoidance : {}) },
    spoof: { type: null, label: '로그 기준', rate: null, start: null, ...(isObj(raw.spoof) ? raw.spoof : {}) },
    natural: Array.isArray(raw.natural) ? raw.natural.filter((n) => isObj(n) && num(n.t0) && num(n.t1)) : [],
  };

  const ctx = { dt, route, addTarget };
  const runs = {};
  for (const k of ['off', 'on']) {
    const src = json.runs[k];
    const where = `runs.${k}.frames`;
    const frames = src.frames.map((f, i) => normFrame(f, i, where, ctx));
    const eventLog = normEvents(src.eventLog, meta, `runs.${k}.eventLog`);
    const computed = summarize(frames, meta.thresholds, { holdSteps: meta.detector.holdSteps, eventLog, dt });
    runs[k] = { ...src, frames, events: mergeSummary(computed, src.events, frames, dt), eventLog };
  }
  return { ...json, schema: SCHEMA_V2, meta, runs };
}

function validRoute(r) {
  return Array.isArray(r) && r.length >= 2 && r.every((p) => Array.isArray(p) && num(p[0]) && num(p[1]));
}

function checkTime(f, where) {
  if (!isObj(f)) fail(`${where} 항목이 객체가 아닙니다`);
  if (!num(f.t)) fail(`${where}.t 값이 숫자가 아닙니다`);
}

function needXY(o, where, name) {
  if (!isObj(o) || !num(o.x) || !num(o.y)) fail(`${where}.${name}에 x, y 숫자가 필요합니다`);
}

function normFrame(f, i, where, ctx) {
  const at = `${where}[${i}]`;
  checkTime(f, at);
  const expect = i * ctx.dt;
  if (Math.abs(f.t - expect) > ctx.dt * 0.05 + 1e-6) {
    fail(`${at}.t 값이 ${f.t}입니다. 프레임은 t = 0부터 ${ctx.dt} s 간격이어야 하므로 기대값은 ${+expect.toFixed(3)}입니다`);
  }
  needXY(f.own, at, 'own');
  needXY(f.gps, at, 'gps');

  let rawTargets;
  if (Array.isArray(f.targets)) rawTargets = f.targets;
  else if (isObj(f.target)) rawTargets = [{ id: 'T1', ...f.target }];
  else fail(`${at}에 targets 배열(v2) 또는 target 객체(v1)가 없습니다`);

  const targets = rawTargets.map((tg, j) => {
    if (!isObj(tg)) fail(`${at}.targets[${j}] 항목이 객체가 아닙니다`);
    const id = tg.id != null ? String(tg.id) : `T${j + 1}`;
    const hasXY = num(tg.x) && num(tg.y);
    if (tg.valid !== false && !hasXY) fail(`${at}.targets[${j}](${id})에 x, y 숫자가 필요합니다. 보이지 않는 타선이면 valid: false로 표시해 주세요`);
    ctx.addTarget({ id }, j);
    return {
      ...tg, id,
      x: hasXY ? tg.x : null, y: hasXY ? tg.y : null,
      hdg: num(tg.hdg) ? tg.hdg : 0,
      sog: num(tg.sog) ? tg.sog : null,
      valid: tg.valid !== false && hasXY,
    };
  });

  const own = { ...f.own, hdg: num(f.own.hdg) ? f.own.hdg : 0, sog: num(f.own.sog) ? f.own.sog : null };
  const gps = { x: f.gps.x, y: f.gps.y, valid: f.gps.valid !== false };   // valid=false: 재밍으로 끊김(좌표는 추측항법)
  const est = isObj(f.est) && num(f.est.x) && num(f.est.y) ? { x: f.est.x, y: f.est.y } : { ...gps };
  const d = isObj(f.det) ? f.det : {};
  const det = { ...d, residual: num(d.residual) ? d.residual : 0, alarm: d.alarm === true, nav: d.nav === 'dr' ? 'dr' : 'gps' };
  const a = isObj(f.avoid) ? f.avoid : {};
  const avoid = {
    ...a, active: a.active === true, targetId: a.targetId != null ? String(a.targetId) : null, cmdHdg: num(a.cmdHdg) ? a.cmdHdg : null,
    hazardId: a.hazardId != null ? String(a.hazardId) : null,
  };
  const colreg = Array.isArray(f.colreg)
    ? f.colreg.filter((c) => isObj(c) && c.targetId != null).map((c) => ({ ...c, targetId: String(c.targetId), encounter: c.encounter || 'none' }))
    : [];

  let nearest = null, nearestD = Infinity;
  for (const tg of targets) {
    if (!tg.valid) continue;
    const dd = Math.hypot(tg.x - own.x, tg.y - own.y);
    if (dd < nearestD) { nearestD = dd; nearest = tg.id; }
  }
  const mm = isObj(f.m) ? f.m : {};
  const m = {
    ...mm,
    range: num(mm.range) ? mm.range : (nearest === null ? null : nearestD),
    nearestId: mm.nearestId != null ? String(mm.nearestId) : nearest,
    xte: num(mm.xte) ? mm.xte : crossTrack(ctx.route, own),
  };

  const { target: _v1target, ...rest } = f;
  return { ...rest, t: f.t, own, gps, est, targets, det, avoid, colreg, m, after: f.after === true };
}

// 계획 항로 첫 구간 기준 항로 이탈(우현 +)
function crossTrack(route, p) {
  const [[x0, y0], [x1, y1]] = route;
  const len = Math.hypot(x1 - x0, y1 - y0) || 1;
  return ((p.x - x0) * (y1 - y0) - (p.y - y0) * (x1 - x0)) / len;
}

function normEvents(list, meta, where) {
  if (list === undefined || list === null) return [];
  if (!Array.isArray(list)) fail(`${where} 항목이 배열이 아닙니다`);
  const out = [];
  list.forEach((e, i) => {
    if (!isObj(e) || !num(e.t) || typeof e.type !== 'string') fail(`${where}[${i}]에 t(숫자)와 type(문자열)이 필요합니다`);
    const ev = { ...e };
    if (ev.targetId == null && num(ev.targetIndex) && meta.targets[ev.targetIndex]) ev.targetId = meta.targets[ev.targetIndex].id;
    if (ev.targetId != null) ev.targetId = String(ev.targetId);
    out.push(ev);
  });
  return out.map((e, i) => [e, i]).sort((a, b) => a[0].t - b[0].t || a[1] - b[1]).map(([e]) => e);
}

// ── 요약 ────────────────────────────────────────────────

// 프레임에서 요약값을 계산한다. 충돌 이후(after) 프레임은 최소 거리·최대 이탈에 넣지 않는다.
export function summarize(frames, thresholds = DEFAULT_THRESHOLDS, opts = {}) {
  const th = { ...DEFAULT_THRESHOLDS, ...thresholds };
  const holdSteps = opts.holdSteps ?? 5;
  const eventLog = opts.eventLog ?? [];
  const dt = opts.dt ?? (frames.length > 1 ? frames[1].t - frames[0].t : 1);
  let alarmT = null, exceedT = null, collisionT = null, collisionTargetId = null;
  let minRange = Infinity, minRangeT = null, minRangeTargetId = null, maxXte = 0, avoidSteps = 0, over = 0;
  let minHazard = Infinity, minHazardT = null, minHazardId = null;
  for (const f of frames) {
    const det = f.det ?? {}, m = f.m ?? {};
    if (alarmT === null && det.alarm) alarmT = f.t;
    over = (det.residual ?? 0) > th.residual ? over + 1 : 0;
    if (exceedT === null && over >= holdSteps) exceedT = f.t;
    if (!f.after) {
      if (num(m.range) && m.range < minRange) { minRange = m.range; minRangeT = f.t; minRangeTargetId = m.nearestId ?? null; }
      maxXte = Math.max(maxXte, Math.abs(m.xte ?? 0));
    }
    if (collisionT === null && num(m.range) && m.range < th.collision) { collisionT = f.t; collisionTargetId = m.nearestId ?? null; }
    if (f.avoid?.active || f.avoid?.hazardId) avoidSteps += 1;
    const env = f.env;
    if (isObj(env) && num(env.hazardDist) && env.hazardDist < minHazard) {
      minHazard = env.hazardDist; minHazardT = f.t; minHazardId = env.hazardId ?? null;
    }
  }
  const col = eventLog.find((e) => e.type === 'collision');
  if (col) { collisionT = col.t; collisionTargetId = col.targetId ?? collisionTargetId; }
  const violations = eventLog.filter((e) => e.type === 'colreg_violation');
  const gr = eventLog.find((e) => e.type === 'grounding');
  return {
    alarmT, exceedT, collisionT, collisionTargetId,
    minRange: minRange === Infinity ? null : minRange, minRangeT, minRangeTargetId,
    maxXte, colregViolations: violations.length, avoidActiveS: avoidSteps * dt,
    groundingT: gr ? gr.t : null, groundingHazardId: gr ? gr.hazardId ?? null : null,
    minHazardDist: minHazard === Infinity ? null : minHazard, minHazardT, minHazardId,
  };
}

// 로그에 있는 요약값을 우선하고, 빠진 키만 계산값으로 채운다.
function mergeSummary(computed, given, frames, dt) {
  if (!isObj(given)) return computed;
  const ev = { ...computed };
  for (const [k, v] of Object.entries(given)) if (v !== undefined) ev[k] = v;
  const nearestAt = (t) => frames[Math.max(0, Math.min(frames.length - 1, Math.round(t / dt)))].m.nearestId;
  if (given.collisionT !== undefined && given.collisionTargetId === undefined) {
    ev.collisionTargetId = given.collisionT === null ? null : nearestAt(given.collisionT);
  }
  if (num(given.minRangeT) && given.minRangeTargetId === undefined) ev.minRangeTargetId = nearestAt(given.minRangeT);
  return ev;
}

// ── 화면에서 함께 쓰는 계산 ───────────────────────────────

export function frameAt(meta, run, t) {
  const f = run.frames;
  return f[Math.max(0, Math.min(f.length - 1, Math.round(t / meta.dt)))];
}

export function lastTime(log) {
  const { off, on } = log.runs;
  return Math.min(log.meta.duration, Math.max(off.frames[off.frames.length - 1].t, on.frames[on.frames.length - 1].t));
}

export function targetName(meta, id) {
  if (id == null) return '–';
  const tg = meta.targets.find((x) => x.id === id);
  return tg ? tg.name : String(id);
}

const wrap360 = (d) => ((d % 360) + 360) % 360;

// 상대 방위(선수 기준 시계 방향)로 선체 부위를 고른다.
export function hullPart(relBearing) {
  const b = wrap360(relBearing);
  if (b < 30 || b > 330) return '선수';
  if (b <= 150) return '우현';
  if (b < 210) return '선미';
  return '좌현';
}

function velocity(frames, i, pick) {
  const cur = pick(frames[i]);
  if (cur && num(cur.sog)) {
    const h = (cur.hdg * Math.PI) / 180;
    return [Math.sin(h) * cur.sog, Math.cos(h) * cur.sog];
  }
  const j = i > 0 ? i - 1 : i + 1;
  const prev = frames[j] && pick(frames[j]);
  if (!cur || !prev || !num(prev.x) || !num(cur.x)) return [0, 0];
  const dt = (frames[i].t - frames[j].t) || 1;
  return [(cur.x - prev.x) / dt, (cur.y - prev.y) / dt];
}

// 충돌 사건. eventLog에 없으면(v1 로그 등) 요약의 collisionT와 그 프레임에서 만들어 낸다(derived: true).
export function collisionEvent(meta, run) {
  const logged = run.eventLog.find((e) => e.type === 'collision');
  const t = logged?.t ?? run.events.collisionT;
  if (t === null || t === undefined) return null;
  const i = Math.max(0, Math.min(run.frames.length - 1, Math.round(t / meta.dt)));
  const f = run.frames[i];
  const id = logged?.targetId ?? run.events.collisionTargetId ?? f.m.nearestId;
  const pickT = (fr) => fr.targets.find((x) => x.id === id && x.valid);
  const tg = pickT(f);
  const ev = { type: 'collision', ...logged, t, targetId: id ?? null, derived: !logged };
  if (!num(ev.x) || !num(ev.y)) {
    ev.x = tg ? (f.own.x + tg.x) / 2 : f.own.x;
    ev.y = tg ? (f.own.y + tg.y) / 2 : f.own.y;
  }
  if (tg) {
    // 속도·침로는 부딪히기 직전 프레임 기준(충돌 프레임에서 이미 멈춘 시뮬레이터도 있다)
    const iv = i > 0 && pickT(run.frames[i - 1]) ? i - 1 : i;
    const fv = run.frames[iv], tv = pickT(fv);
    if (!num(ev.relSpeed)) {
      const vo = velocity(run.frames, iv, (fr) => fr.own), vt = velocity(run.frames, iv, pickT);
      ev.relSpeed = Math.hypot(vo[0] - vt[0], vo[1] - vt[1]);
    }
    if (!num(ev.impactAngle)) {
      const dh = Math.abs(wrap360(fv.own.hdg - tv.hdg));
      ev.impactAngle = dh > 180 ? 360 - dh : dh;
    }
    const brg = (a, b) => (Math.atan2(b.x - a.x, b.y - a.y) * 180) / Math.PI;
    if (!ev.ownPart) ev.ownPart = hullPart(brg(f.own, tg) - f.own.hdg);
    if (!ev.targetPart) ev.targetPart = hullPart(brg(tg, f.own) - tg.hdg);
  }
  return ev;
}

// 좌초 사건. eventLog에 없으면 요약의 groundingT와 그 프레임에서 만든다(derived: true).
export function groundingEvent(meta, run) {
  const logged = run.eventLog.find((e) => e.type === 'grounding');
  const t = logged?.t ?? run.events.groundingT;
  if (!num(t)) return null;
  const i = Math.max(0, Math.min(run.frames.length - 1, Math.round(t / meta.dt)));
  const f = run.frames[i], prev = run.frames[Math.max(0, i - 1)];
  const ev = { type: 'grounding', ...logged, t, derived: !logged };
  ev.hazardId = ev.hazardId ?? run.events.groundingHazardId ?? f.env?.hazardId ?? null;
  if (!num(ev.x) || !num(ev.y)) { ev.x = f.own.x; ev.y = f.own.y; }
  if (!num(ev.depth) && num(f.env?.depth)) ev.depth = f.env.depth;
  if (!num(ev.sog) && num(prev.own.sog)) ev.sog = prev.own.sog;
  return ev;
}

// 위험물(육지·암초·장애물) 이름. 해도가 없는 로그면 id를 그대로
export function hazardName(meta, id) {
  if (id == null) return '–';
  const env = meta.environment;
  if (!isObj(env)) return String(id);
  for (const key of ['hazards', 'reefs', 'obstacles', 'land']) {
    const hit = Array.isArray(env[key]) && env[key].find((h) => isObj(h) && h.id === id);
    if (hit && hit.name) return String(hit.name);
  }
  return String(id);
}

// 회피가 켜져 있던 구간(프레임 기준). 타선 회피는 targetId, 위험물 회피는 hazardId
export function avoidIntervals(meta, run) {
  const out = [];
  let cur = null;
  for (const f of run.frames) {
    const targetId = f.avoid.active ? f.avoid.targetId : null;
    const hazardId = f.avoid.active ? null : f.avoid.hazardId ?? null;
    if (f.avoid.active || hazardId) {
      if (cur && cur.targetId === targetId && cur.hazardId === hazardId) { cur.t1 = f.t; continue; }
      if (cur) out.push(cur);
      cur = { t0: f.t, t1: f.t, targetId, hazardId };
    } else if (cur) {
      out.push(cur);
      cur = null;
    }
  }
  if (cur) out.push(cur);
  for (const iv of out) iv.t1 = Math.min(meta.duration, iv.t1 + meta.dt);
  return out;
}

// 충돌·좌초 이후 구간의 시작 시각: 둘 중 이른 시각, 요약에 없으면 첫 after 프레임
export function afterStart(run) {
  const ts = [run.events.collisionT, run.events.groundingT].filter(num);
  if (ts.length) return Math.min(...ts);
  const f = run.frames.find((x) => x.after);
  return f ? f.t : null;
}

// 사건 목록 화면용: eventLog에 요약에서 알 수 있는 사건(위조 시작, 경보, 충돌, 좌초)이 빠져 있으면 채운다.
export function displayEvents(meta, run, runKey) {
  const list = run.eventLog.map((e) => ({ ...e }));
  const has = (type) => list.some((e) => e.type === type);
  if (!has('spoof_start') && num(meta.spoof.start)) list.push({ t: meta.spoof.start, type: 'spoof_start', derived: true });
  if (!has('alarm') && num(run.events.alarmT)) list.push({ t: run.events.alarmT, type: 'alarm', derived: true });
  if (runKey === 'off' && !has('alarm') && run.events.alarmT == null && num(run.events.exceedT)) {
    list.push({ t: run.events.exceedT, type: 'exceed', derived: true });
  }
  if (!has('collision')) {
    const c = collisionEvent(meta, run);
    if (c) list.push(c);
  }
  if (!has('grounding')) {
    const g = groundingEvent(meta, run);
    if (g) list.push(g);
  }
  return list.map((e, i) => [e, i]).sort((a, b) => a[0].t - b[0].t || a[1] - b[1]).map(([e]) => e);
}
