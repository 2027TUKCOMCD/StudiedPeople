// E2E 테스트용 작은 로그 파일을 만든다. 결과 파일은 저장소에 함께 둔다(테스트 때마다 만들지 않음).
//   node tests/web/e2e/fixtures/make-fixtures.mjs
// 원본: data/replay/headon-drift.json(v1, 1 s 간격 541 프레임) → 5 s 간격으로 줄이고 숫자를 반올림한다.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..', '..', '..', '..');
const src = JSON.parse(readFileSync(join(root, 'data', 'replay', 'headon-drift.json'), 'utf8'));
const STEP = 5;

const r1 = (v) => (typeof v === 'number' ? Math.round(v * 10) / 10 : v);
const round = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, r1(v)]));
const pick = (frames) => frames.filter((f) => Math.round(f.t) % STEP === 0);

// ── v1: 타선 한 척(frame.target). ON 실행은 events를 빼서 뷰어가 프레임에서 요약을 계산하게 한다.
const v1Frame = (f, { withEst }) => {
  const out = {
    t: f.t,
    own: round(f.own),
    gps: round(f.gps),
    target: round(f.target),
    det: { ...f.det, residual: r1(f.det.residual) },
    m: round(f.m),
  };
  if (withEst) out.est = round(f.est);
  return out;
};
const v1 = {
  meta: {
    scenario: 'headon',
    scenarioLabel: '테스트 로그 정면 조우',
    dt: STEP,
    duration: src.meta.duration,
    route: src.meta.route,
    thresholds: src.meta.thresholds,
    spoof: src.meta.spoof,
    natural: src.meta.natural,
  },
  runs: {
    off: { frames: pick(src.runs.off.frames).map((f) => v1Frame(f, { withEst: false })), events: src.runs.off.events },
    on: { frames: pick(src.runs.on.frames).map((f) => v1Frame(f, { withEst: true })) },
  },
};
writeFileSync(join(here, 'v1-headon-small.json'), `${JSON.stringify(v1)}\n`);

// 잘못된 파일 두 가지: JSON 문법 오류, 모양이 틀린 JSON
writeFileSync(join(here, 'broken.json'), '{ "meta": { "scenario": "headon" }, "runs": { "off": [1, 2,\n');
writeFileSync(join(here, 'wrong-shape.json'), `${JSON.stringify({ meta: { scenario: 'headon' }, runs: { off: { frames: [] } } })}\n`);

// ── v2(spoofguard.log/2): 타선 두 척(T1 = 원래 타선, T2 = 멀리 정박한 배). JSON과 NDJSON 두 가지.
const T2 = { x: 900, y: 2100, hdg: 270, sog: 0 };
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const v2Frame = (f, collisionT) => {
  const t1 = { id: 'T1', ...round(f.target), sog: 5, valid: true };
  const t2 = { id: 'T2', ...T2, valid: true };
  const r2 = dist(f.own, T2);
  return {
    t: f.t,
    own: round(f.own),
    gps: round(f.gps),
    est: round(f.est),
    targets: [t1, t2],
    det: { ...f.det, residual: r1(f.det.residual) },
    avoid: { active: false, targetId: null, cmdHdg: r1(f.own.hdg) },
    colreg: [{ targetId: 'T1', encounter: 'headon' }, { targetId: 'T2', encounter: 'none' }],
    m: { range: r1(Math.min(f.m.range, r2)), nearestId: f.m.range <= r2 ? 'T1' : 'T2', xte: r1(f.m.xte) },
    after: collisionT !== null && f.t > collisionT,
  };
};
const v2Run = (run, key) => {
  const ev = run.events;
  const eventLog = [{ t: src.meta.spoof.start, type: 'spoof_start' }];
  if (ev.alarmT !== null) eventLog.push({ t: ev.alarmT, type: 'alarm' });
  if (ev.collisionT !== null) {
    const f = run.frames.find((fr) => fr.t === ev.collisionT);
    eventLog.push({
      t: ev.collisionT, type: 'collision', targetId: 'T1',
      x: r1((f.own.x + f.target.x) / 2), y: r1((f.own.y + f.target.y) / 2),
      relSpeed: 11, impactAngle: 5, ownPart: '선수', targetPart: '선수',
    });
  }
  eventLog.sort((a, b) => a.t - b.t);
  return {
    frames: pick(run.frames).map((f) => v2Frame(f, ev.collisionT)),
    events: {
      ...ev,
      collisionTargetId: ev.collisionT === null ? null : 'T1',
      minRangeTargetId: 'T1',
      colregViolations: 0,
      avoidActiveS: 0,
    },
    eventLog,
    key,
  };
};
const v2Meta = (label, source) => ({
  source,
  scenario: 'headon',
  scenarioLabel: label,
  rule: 'COLREG 제14조',
  seed: src.meta.seed,
  dt: STEP,
  duration: src.meta.duration,
  route: src.meta.route,
  origin: null,
  targets: [
    { id: 'T1', name: '타선 1', source: 'synthetic', mmsi: null, length: 40 },
    { id: 'T2', name: '정박선', source: 'synthetic', mmsi: null, length: 60 },
  ],
  thresholds: src.meta.thresholds,
  detector: src.meta.detector ?? { gain: 0.02, holdSteps: 5 },
  avoidance: { enabled: false, dSafe: 300 },
  spoof: src.meta.spoof,
  natural: src.meta.natural,
});
const runs = { off: v2Run(src.runs.off, 'off'), on: v2Run(src.runs.on, 'on') };
for (const r of Object.values(runs)) delete r.key;

const v2 = { schema: 'spoofguard.log/2', meta: v2Meta('v2 테스트 정면 조우', 'file'), runs };
writeFileSync(join(here, 'v2-headon-small.json'), `${JSON.stringify(v2)}\n`);

// NDJSON(§3): meta → (step + 그 시각의 event)… → end
const lines = [{ type: 'meta', schema: 'spoofguard.log/2', meta: v2Meta('NDJSON 테스트 정면 조우', 'file') }];
const evs = ['off', 'on'].flatMap((k) => runs[k].eventLog.map((event) => ({ run: k, event })));
for (let i = 0; i < runs.off.frames.length; i += 1) {
  const off = runs.off.frames[i], on = runs.on.frames[i];
  lines.push({ type: 'step', t: off.t, off, on });
  for (const e of evs.filter((x) => x.event.t > off.t - STEP && x.event.t <= off.t)) {
    lines.push({ type: 'event', run: e.run, event: e.event });
  }
}
lines.push({ type: 'end', runs: { off: { events: runs.off.events }, on: { events: runs.on.events } } });
writeFileSync(join(here, 'v2-headon-small.ndjson'), `${lines.map((l) => JSON.stringify(l)).join('\n')}\n`);

console.log('fixtures written to', here);
