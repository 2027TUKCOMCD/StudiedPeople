import { test, describe } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  SCHEMA, CSV_COLUMNS, upgradeLog, toJson, toNdjson, parseNdjson, toCsv, curveToCsv, iterMessages,
} from '../../../src/logfmt.js';
import { ROOT, readFixture, fixtureJson, pythonHas, runPython } from './helpers.mjs';

const LOGS = ['v1-small', 'v2-multi', 'edge'];
const clone = (v) => JSON.parse(JSON.stringify(v));

describe('Python logio.py와 같은 결과(고정 데이터)', () => {
  for (const name of LOGS) {
    const log = fixtureJson(`${name}.json`);
    test(`${name}: CSV가 글자 그대로 같다`, () => {
      assert.equal(toCsv(log, 'both'), readFixture(`${name}.both.csv`));
      assert.equal(toCsv(log, 'on'), readFixture(`${name}.on.csv`));
    });
    test(`${name}: v2 JSON·NDJSON이 같다`, () => {
      if (name === 'edge') {
        // 1e-07(Python) ↔ 1e-7(JS)처럼 지수 표기만 다르므로 값으로 비교한다
        assert.deepEqual(JSON.parse(toJson(log)), JSON.parse(readFixture(`${name}.v2.json`)));
        assert.deepEqual(toNdjson(log).split('\n').filter(Boolean).map((s) => JSON.parse(s)),
          readFixture(`${name}.ndjson`).split('\n').filter(Boolean).map((s) => JSON.parse(s)));
      } else {
        assert.equal(toJson(log), readFixture(`${name}.v2.json`));
        assert.equal(toNdjson(log), readFixture(`${name}.ndjson`));
      }
    });
    test(`${name}: Python이 쓴 NDJSON을 읽으면 Python v2 JSON과 같다`, () => {
      assert.deepEqual(parseNdjson(readFixture(`${name}.ndjson`)), JSON.parse(readFixture(`${name}.v2.json`)));
    });
  }

  test('끊긴 스트림(end 없음, 마지막 줄 잘림)', () => {
    const log = parseNdjson(readFixture('v2-multi.partial.ndjson'));
    assert.equal(JSON.stringify(log), readFixture('v2-multi.partial.v2.json'));
    assert.ok(log.runs.off.frames.length > 0 && log.runs.off.frames.length < 20);
    assert.equal(log.runs.on.events.alarmT, null);
  });

  test('탐지 한계 곡선 CSV', () => {
    assert.equal(curveToCsv(fixtureJson('curve.json')), readFixture('curve.csv'));
  });
});

describe('upgradeLog', () => {
  test('v1 target → targets, 빠진 키 채우기, 입력은 그대로', () => {
    const v1 = fixtureJson('v1-small.json');
    const before = clone(v1);
    const log = upgradeLog(v1);
    assert.deepEqual(v1, before);
    assert.equal(log.schema, SCHEMA);
    assert.deepEqual(log.meta.targets, [{ id: 'T1', name: '타선', source: 'synthetic', mmsi: null, length: 40 }]);
    const f = log.runs.on.frames[0];
    assert.equal(f.target, undefined);
    assert.deepEqual(f.targets, [{ id: 'T1', x: 10, y: 60, hdg: 180, sog: 5, valid: true }]);
    assert.deepEqual(log.runs.on.eventLog, []);
    assert.equal(log.runs.on.events.collisionT, 11);
    assert.deepEqual(log.runs.on.frames.map((fr) => fr.after), log.runs.on.frames.map((fr) => fr.t > 11));
  });

  test('두 번 올려도 같다', () => {
    for (const name of LOGS) {
      const once = upgradeLog(fixtureJson(`${name}.json`));
      assert.equal(JSON.stringify(upgradeLog(once)), JSON.stringify(once), name);
    }
  });

  test('쓸 수 없는 로그는 한국어 오류', () => {
    assert.throws(() => upgradeLog({ runs: { off: { frames: [] } } }), /runs\.off와 runs\.on/);
    assert.throws(() => upgradeLog({ schema: 'spoofguard.log/9', runs: {} }), /스키마/);
    assert.throws(() => upgradeLog({ runs: { off: { frames: 1 }, on: { frames: [] } } }), /frames 배열/);
  });
});

describe('NDJSON', () => {
  test('JS 안에서 왕복: parseNdjson(toNdjson(log)) = upgradeLog(log)', () => {
    for (const name of LOGS) {
      const log = fixtureJson(`${name}.json`);
      assert.deepEqual(parseNdjson(toNdjson(log)), clone(upgradeLog(log)), name);
    }
  });

  test('메시지 순서: meta → step(그 시각까지의 event) → end', () => {
    const msgs = [...iterMessages(fixtureJson('v2-multi.json'))];
    assert.equal(msgs[0].type, 'meta');
    assert.equal(msgs.at(-1).type, 'end');
    assert.equal(msgs.filter((m) => m.type === 'step').length, 20);
    let lastT = null;
    for (const m of msgs) {
      if (m.type === 'step') lastT = m.t;
      if (m.type === 'event' && m.event.t <= 9.5) assert.ok(lastT !== null && m.event.t <= lastT && lastT < m.event.t + 0.5);
    }
    assert.equal(msgs.at(-2).event.type, 'collision'); // 마지막 프레임 뒤 사건은 end 바로 앞
  });

  test('한 줄짜리 로그 JSON과 v1 프레임 step도 받는다', () => {
    const v1 = fixtureJson('v1-small.json');
    assert.deepEqual(parseNdjson(JSON.stringify(v1)), clone(upgradeLog(v1)));
    const lines = [JSON.stringify({ type: 'meta', meta: v1.meta })];
    v1.runs.off.frames.forEach((fo, i) => lines.push(JSON.stringify({ type: 'step', t: fo.t, off: fo, on: v1.runs.on.frames[i] })));
    const log = parseNdjson('﻿' + lines.join('\r\n'));
    assert.equal(log.runs.off.frames.length, 25);
    assert.equal(log.runs.off.frames[3].targets[0].id, 'T1');
  });

  test('중간 줄이 깨졌거나 meta가 없으면 오류', () => {
    const lines = readFixture('v2-multi.ndjson').split('\n');
    assert.throws(() => parseNdjson(`${lines[0]}\n{망가진 줄\n${lines[1]}\n`), /2번째 줄/);
    assert.throws(() => parseNdjson('{"type":"hello"}\n'), /meta/);
    assert.throws(() => parseNdjson('{"type":"error","message":"계산 실패"}\n'), /계산 실패/);
  });
});

describe('CSV', () => {
  test('열 이름과 값 표기', () => {
    const rows = toCsv(fixtureJson('v2-multi.json')).split('\n');
    const header = rows[0].split(',');
    assert.deepEqual(header.slice(0, CSV_COLUMNS.length), CSV_COLUMNS);
    assert.deepEqual(header.slice(CSV_COLUMNS.length, CSV_COLUMNS.length + 5),
      ['tgt_T1_x', 'tgt_T1_y', 'tgt_T1_hdg', 'tgt_T1_sog', 'tgt_T1_valid']);
    assert.equal(rows.length, 1 + 40 + 1); // 끝 줄바꿈
    const first = Object.fromEntries(header.map((h, i) => [h, rows[1].split(',')[i]]));
    assert.equal(first.own_sog, '6');
    assert.equal(first.alarm, '0');
    assert.equal(first.tgt_440123456_x, '');
    assert.throws(() => toCsv(fixtureJson('v2-multi.json'), 'middle'), /off, on, both/);
  });
});

// 실제 시뮬레이터 로그(541프레임)로 한 번 더: Python이 있을 때만
describe('실제 시뮬레이션 로그로 Python과 비교', { skip: !pythonHas('spoofguard.logio') && 'Python 가상환경이 없습니다' }, () => {
  test('simulate() 결과의 JSON·NDJSON·CSV가 같다', () => {
    const out = JSON.parse(runPython([
      'import json, sys',
      'from spoofguard import simulate, logio',
      'log = simulate("headon", "jump", 1.5, 3)',
      'json.dump({"log": log, "json": logio.to_json(log), "ndjson": logio.to_ndjson(log), "csv": logio.to_csv(log, "both")}, sys.stdout, ensure_ascii=False)',
    ].join('\n')));
    assert.equal(toJson(out.log), out.json);
    assert.equal(toNdjson(out.log), out.ndjson);
    assert.equal(toCsv(out.log, 'both'), out.csv);
    assert.equal(JSON.stringify(parseNdjson(out.ndjson)), out.json);
  });

  test('미리 계산한 리플레이 파일(data/replay)도 같다', (t) => {
    const file = path.join(ROOT, 'data', 'replay', 'crossing-drift.json');
    if (!fs.existsSync(file)) { t.skip('data/replay/crossing-drift.json이 없습니다'); return; }
    const csv = runPython(`from spoofguard import logio; import sys; sys.stdout.write(logio.to_csv(logio.load(${JSON.stringify(file)}), "both"))`);
    assert.equal(toCsv(JSON.parse(fs.readFileSync(file, 'utf8')), 'both'), csv);
  });
});
