// 웹 v2 기능(docs/design-v2.md §5·§6). 해당 요소가 아직 페이지에 없으면 이유를 남기고 건너뛴다.
// 요소가 있는데 동작이 틀리면 실패한다(통합 단계에서 계약 위반을 잡기 위해).
// 모두 엔진 차단(미리 계산한 데이터) 모드에서 돈다. 실시간 모드만 로컬 spoofguard.server를 직접 띄운다.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import net from 'node:net';
import { join } from 'node:path';
import {
  test, expect, ROOT, FIXTURES, openViewer, hasElement, choose, flip, readClock, clockT,
} from './helpers.mjs';

const OWN_TAGS = /^(자선|GPS|추정)/;

/** 요소가 없으면 건너뛴다(웹 v2 미구현). */
async function need(page, selector, what) {
  test.skip(!(await hasElement(page, selector)), `${what}: ${selector} 요소가 아직 페이지에 없음`);
}

/** 접힌 <details> 안에 있으면 사용자처럼 summary를 눌러 펼친다. */
async function reveal(page, selector) {
  for (let i = 0; i < 3; i += 1) {
    const closed = page.locator(`details:not([open]):has(${selector}), details${selector}:not([open])`);
    if ((await closed.count()) === 0) return;
    await closed.first().locator(':scope > summary').click();
  }
}

/** 3D 패널의 타선 표지 수(자선·GPS·추정 표지와 사건 표지를 뺀 것). */
async function targetTagCount(page, k) {
  // 해도 라벨(암초·장애물·육지 이름)은 타선이 아니다
  const texts = await page.locator(`#view-${k} .tag:not(.event):not(.hazard):not(.land)`).allTextContents();
  return texts.map((s) => s.trim()).filter((s) => s && !OWN_TAGS.test(s)).length;
}

/** 사건 목록 항목: 버튼(또는 링크)이 있으면 그것, 없으면 li */
async function eventItems(page, k) {
  const root = page.locator(`#eventLog-${k}`);
  const clickable = root.locator('button, [role="button"], a[href]');
  return (await clickable.count()) > 0 ? clickable : root.locator('li');
}

const tOf = (text) => {
  const m = /T\+\s*(\d+(?:\.\d+)?)/.exec(text ?? '');
  return m ? Number(m[1]) : null;
};

const summaryText = async (page) => `${await page.locator('#summaryCaption').innerText()}\n${await page.locator('#summaryBody').innerText()}`;

test.describe('웹 v2 기능', () => {
  test.afterEach(async ({ errors }) => {
    expect(errors, '콘솔 오류나 잡히지 않은 예외가 없어야 한다').toEqual([]);
  });

  test('sc-multi: AIS 다중 선박 시나리오는 타선 표지를 여러 개 보여 준다', async ({ page }) => {
    await openViewer(page);
    await need(page, '#sc-multi', 'AIS 다중 선박 시나리오');
    expect(await targetTagCount(page, 'off'), '정면 조우는 타선 1척').toBeLessThanOrEqual(1);

    await choose(page, 'sc-multi');
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#summaryCaption')).not.toContainText('정면 조우');
    // 설계: multi는 타선 4~6척. 화면 밖이거나 아직 AIS가 없는 배도 있으니 3척 이상이면 통과
    await expect.poll(() => targetTagCount(page, 'off'), { message: 'OFF 패널의 타선 표지 수', timeout: 15_000 }).toBeGreaterThanOrEqual(3);
    expect(await targetTagCount(page, 'on'), 'ON 패널의 타선 표지 수').toBeGreaterThanOrEqual(3);
  });

  test('avoidToggle: 충돌 회피를 끄고 켜면 결과 요약이 바뀌고 되돌아온다', async ({ page }) => {
    await openViewer(page);
    await need(page, '#avoidToggle', '충돌 회피 켜기/끄기');
    const before = await summaryText(page);
    await flip(page, '#avoidToggle');
    await expect.poll(() => summaryText(page), { message: '회피 설정을 바꾸면 결과 요약이 달라져야 한다', timeout: 15_000 })
      .not.toBe(before);
    await expect(page.locator('#loadError')).toBeHidden();
    await flip(page, '#avoidToggle');
    await expect.poll(() => summaryText(page), { timeout: 15_000 }).toBe(before);
  });

  test('eventLog: 사건 목록을 보여 주고, 항목을 누르면 그 시각으로 간다', async ({ page }) => {
    await openViewer(page);
    await need(page, '#eventLog-on', '사건 목록');
    await need(page, '#eventLog-off', '사건 목록');
    await reveal(page, '#eventLog-on');
    const on = await eventItems(page, 'on');
    await expect.poll(() => on.count(), { message: 'ON 실행: 위조 시작·경보 등 사건이 2개 이상' }).toBeGreaterThanOrEqual(2);
    await expect.poll(async () => (await eventItems(page, 'off')).count(), { message: 'OFF 실행 사건' }).toBeGreaterThanOrEqual(1);
    await expect(page.locator('#eventLog-on')).toContainText(/위조|스푸핑|경보/);

    await page.locator('#rewind').click();
    await expect(page.locator('#clock')).toContainText('T+0 s');
    // 시각이 가장 늦은 항목을 누른다
    const texts = await on.allInnerTexts();
    let idx = texts.length - 1, best = -1;
    texts.forEach((s, i) => { const t = tOf(s); if (t !== null && t > best) { best = t; idx = i; } });
    await on.nth(idx).scrollIntoViewIfNeeded();
    await on.nth(idx).click();
    await expect.poll(() => clockT(page), { message: '사건을 누르면 시계가 움직여야 한다' }).toBeGreaterThan(0);
    if (best > 0) {
      const t = await clockT(page);
      expect(t, `사건 시각 T+${best} s 근처로 가야 한다`).toBeLessThanOrEqual(best + 1);
      expect(t).toBeGreaterThanOrEqual(best - 30);
    }
  });

  test('jumpCollision: 충돌 직전으로 시계를 옮긴다', async ({ page }) => {
    await openViewer(page);
    await need(page, '#jumpCollision-off', '충돌 직전으로 이동');
    await need(page, '#jumpCollision-on', '충돌 직전으로 이동');

    // 충돌이 있는 조합을 찾는다(기본 데이터에서는 정면 조우·서서히 틀기의 OFF 실행)
    const combos = [['sc-headon', 'sp-drift'], ['sc-headon', 'sp-jump'], ['sc-crossing', 'sp-drift'], ['sc-crossing', 'sp-jump'], ['sc-overtaking', 'sp-drift']];
    let run = null;
    for (const [sc, sp] of combos) {
      await choose(page, sc);
      await choose(page, sp);
      await expect(page.locator('#summaryCaption')).not.toHaveText('');
      for (const k of ['off', 'on']) {
        const b = page.locator(`#jumpCollision-${k}`);
        if (await b.isVisible() && await b.isEnabled()) { run = k; break; }
      }
      if (run) break;
    }
    test.skip(!run, '미리 계산한 어떤 조합에도 충돌이 없어 버튼이 모두 꺼져 있음');

    const btn = page.locator(`#jumpCollision-${run}`);
    // 충돌 시각: 버튼 글/제목에 있으면 그것, 없으면 끝으로 보내 상태 표시(충돌 T+N s)에서 읽는다
    let collisionT = tOf(`${await btn.innerText()} ${await btn.getAttribute('title') ?? ''} ${await btn.getAttribute('aria-label') ?? ''}`);
    if (collisionT === null) {
      const { total } = await readClock(page);
      await page.locator('#scrub').fill(String(total));
      await expect(page.locator(`#status-${run}`)).toContainText('충돌');
      collisionT = tOf(await page.locator(`#status-${run}`).innerText());
    }
    expect(collisionT, '충돌 시각을 읽을 수 있어야 한다').not.toBeNull();

    await page.locator('#rewind').click();
    await expect(page.locator('#clock')).toContainText('T+0 s');
    await btn.click();
    await expect.poll(() => clockT(page)).toBeGreaterThan(0);
    const t = await clockT(page);
    expect(t, `충돌(T+${collisionT} s) 전이어야 한다`).toBeLessThan(collisionT);
    expect(t, '충돌 직전(60초 이내)이어야 한다').toBeGreaterThanOrEqual(collisionT - 60);
  });

  // ── 내보내기 ────────────────────────────────────────────

  async function openExport(page, id) {
    await need(page, `#${id}`, '내보내기');
    const btn = page.locator(`#${id}`);
    if (!(await btn.isVisible()) && await hasElement(page, '#exportMenu')) {
      const toggles = [
        '#exportMenu > summary',
        'button[aria-controls="exportMenu"]',
        '#exportMenu:is(button, [aria-haspopup], [aria-expanded])',
        '#exportMenu > button[aria-expanded]',
      ];
      for (const sel of toggles) {
        const tg = page.locator(sel).first();
        if ((await tg.count()) && await tg.isVisible()) { await tg.click(); break; }
      }
    }
    await expect(btn, `#${id} 버튼이 보여야 한다(내보내기 메뉴 #exportMenu를 열어도)`).toBeVisible();
    // 메뉴를 열면 toggle 처리기가 모듈(logfmt.js, export.js)을 확인하는 동안 버튼을 잠깐 끈다.
    // toggle 이벤트는 비동기라, 한 태스크 기다린 뒤 다시 켜질 때까지 기다려야 클릭이 씹히지 않는다.
    await page.evaluate(() => new Promise((r) => setTimeout(r, 0)));
    await expect(btn).toBeEnabled({ timeout: 15_000 });
    await expect(page.locator('#exportStatus')).not.toContainText('확인 중');
    return btn;
  }

  async function download(page, btn) {
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 10_000 }), btn.click()]);
    const name = dl.suggestedFilename();
    const text = readFileSync(await dl.path(), 'utf8');
    test.info().annotations.push({ type: 'download', description: `${name} (${text.length} bytes)` });
    return { name, text };
  }

  // 따옴표("a,b", "" 이스케이프)를 지키는 작은 CSV 해석기
  const csvRows = (text) => {
    const rows = [];
    let row = [], cell = '', quoted = false;
    const src = text.replace(/^\s+/, ''); // JS의 \s는 BOM(U+FEFF)도 포함
    for (let i = 0; i < src.length; i += 1) {
      const ch = src[i];
      if (quoted) {
        if (ch === '"' && src[i + 1] === '"') { cell += '"'; i += 1; } else if (ch === '"') quoted = false; else cell += ch;
      } else if (ch === '"') quoted = true;
      else if (ch === ',') { row.push(cell); cell = ''; }
      else if (ch === '\n' || ch === '\r') {
        if (ch === '\r' && src[i + 1] === '\n') i += 1;
        row.push(cell); rows.push(row); row = []; cell = '';
      } else cell += ch;
    }
    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
    return rows.filter((r) => !(r.length === 1 && r[0] === ''));
  };

  test('exportJson: v2 JSON 로그를 내려받고, 다시 불러올 수 있다', async ({ page }, testInfo) => {
    await openViewer(page);
    const btn = await openExport(page, 'exportJson');
    const { name, text } = await download(page, btn);
    expect(name).toMatch(/^[^/\\]+\.json$/);
    expect(name).toMatch(/headon|spoofguard/i);
    const log = JSON.parse(text);
    expect(log.schema).toBe('spoofguard.log/2');
    expect(log.meta?.scenario).toBe('headon');
    for (const k of ['off', 'on']) {
      expect(log.runs[k].frames.length, `runs.${k}.frames`).toBeGreaterThan(10);
      expect(Array.isArray(log.runs[k].frames[0].targets), `runs.${k}.frames[0].targets`).toBe(true);
      expect(log.runs[k].events).toBeTruthy();
    }
    // 내려받은 파일을 그대로 다시 불러온다(왕복)
    const path = testInfo.outputPath(name);
    await import('node:fs').then((fs) => fs.writeFileSync(path, text));
    await page.locator('#logFile').setInputFiles(path);
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#sourceBadge')).toContainText(name);
  });

  test('exportNdjson: NDJSON 스트림(meta → step… → end)을 내려받는다', async ({ page }) => {
    await openViewer(page);
    const btn = await openExport(page, 'exportNdjson');
    const { name, text } = await download(page, btn);
    expect(name).toMatch(/^[^/\\]+\.ndjson$/);
    expect(name).toMatch(/headon|spoofguard/i);
    const lines = text.trim().split(/\r?\n/).map((l, i) => {
      try { return JSON.parse(l); } catch { throw new Error(`${i + 1}번째 줄이 JSON이 아닙니다: ${l.slice(0, 80)}`); }
    });
    expect(lines[0].type).toBe('meta');
    expect(lines[0].schema).toBe('spoofguard.log/2');
    expect(lines.filter((l) => l.type === 'step').length).toBeGreaterThan(10);
    const step = lines.find((l) => l.type === 'step');
    expect(step.off && step.on, 'step에는 off/on 프레임이 모두 있어야 한다').toBeTruthy();
    expect(lines[lines.length - 1].type).toBe('end');
  });

  test('exportCsv: 프레임당 한 줄인 CSV를 내려받는다(실행마다 한 파일이면 OFF·ON 두 개)', async ({ page }) => {
    await openViewer(page);
    const btn = await openExport(page, 'exportCsv');
    // 화면 설명: "실행마다 한 파일 (OFF, ON)" → 내려받기가 두 번 올 수 있다. 두 번째는 잠깐만 기다린다.
    const files = [];
    const onDownload = async (dl) => files.push({ name: dl.suggestedFilename(), text: readFileSync(await dl.path(), 'utf8') });
    page.on('download', onDownload);
    await btn.click();
    await expect.poll(() => files.length, { message: 'CSV 내려받기가 시작돼야 한다' }).toBeGreaterThanOrEqual(1);
    await expect.poll(() => files.length, { timeout: 3_000 }).toBeGreaterThanOrEqual(2).catch(() => {});
    page.off('download', onDownload);
    test.info().annotations.push({ type: 'download', description: files.map((f) => `${f.name} (${f.text.length} bytes)`).join(', ') });

    for (const { name, text } of files) {
      expect(name).toMatch(/^[^/\\]+\.csv$/);
      expect(name).toMatch(/headon|spoofguard/i);
      const rows = csvRows(text);
      const head = rows[0];
      expect(head).toContain('t');
      expect(head.some((h) => /^tgt_/.test(h)), `타선 열(tgt_<id>_x 등)이 있어야 한다: ${head.join(',')}`).toBe(true);
      expect(rows.length - 1, `${name} 데이터 줄 수`).toBeGreaterThan(100);
      for (const r of rows.slice(1)) expect(r.length, '열 수가 머리줄과 같아야 한다').toBe(head.length);
      const ti = head.indexOf('t');
      expect(Number.isFinite(Number(rows[1][ti]))).toBe(true);
    }
    if (files.length >= 2) {
      const names = files.map((f) => f.name).join(' ');
      expect(names, '두 파일이면 OFF와 ON을 이름으로 구분해야 한다').toMatch(/off/i);
      expect(names).toMatch(/on/i);
      expect(files[0].name).not.toBe(files[1].name);
    }
  });

  test('exportCurveCsv: 탐지 한계 곡선 CSV를 내려받는다', async ({ page }) => {
    await openViewer(page);
    const curve = await (await page.request.get('/data/curve/headon.json')).json();
    const btn = await openExport(page, 'exportCurveCsv');
    const { name, text } = await download(page, btn);
    expect(name).toMatch(/^[^/\\]+\.csv$/);
    expect(name).toMatch(/curve|곡선|headon/i);
    const rows = csvRows(text);
    expect(rows.length - 1, '위조 속도 단계마다 한 줄 이상').toBeGreaterThanOrEqual(curve.meta.rates.length);
    for (const r of rows.slice(1)) expect(r.length).toBe(rows[0].length);
  });

  // ── v2 로그 불러오기 ─────────────────────────────────────

  test('NDJSON 로그를 불러와 재생한다(타선 2척)', async ({ page }) => {
    await openViewer(page);
    const accept = (await page.locator('#logFile').getAttribute('accept')) ?? '';
    test.skip(!/ndjson/i.test(accept), `#logFile accept="${accept}"에 .ndjson이 없음 (NDJSON 불러오기 미구현)`);
    await page.locator('#logFile').setInputFiles(join(FIXTURES, 'v2-headon-small.ndjson'));
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#sourceBadge')).toContainText('v2-headon-small.ndjson');
    await expect(page.locator('#summaryCaption')).toContainText('NDJSON 테스트 정면 조우');
    const resultRow = page.locator('#summaryBody tr').filter({ has: page.locator('th', { hasText: /^결과$/ }) });
    await expect(resultRow.locator('td').nth(0)).toContainText('충돌');
    await expect.poll(() => targetTagCount(page, 'off'), { message: '타선 T1, T2 표지' }).toBeGreaterThanOrEqual(2);
    await page.locator('#scrub').fill('200');
    await expect(page.locator('#clock')).toContainText('T+200 s');
  });

  test('v2 JSON 로그를 불러와 재생한다(타선 2척)', async ({ page }) => {
    await openViewer(page);
    const usesLogJs = await page.evaluate(() => performance.getEntriesByType('resource').some((e) => /\/src\/log\.js(\?|$)/.test(e.name)));
    test.skip(!usesLogJs, '페이지가 아직 src/log.js(v2 로그 모델)를 쓰지 않음');
    await page.locator('#logFile').setInputFiles(join(FIXTURES, 'v2-headon-small.json'));
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#sourceBadge')).toContainText('v2-headon-small.json');
    await expect(page.locator('#summaryCaption')).toContainText('v2 테스트 정면 조우');
    await expect.poll(() => targetTagCount(page, 'off'), { message: '타선 T1, T2 표지' }).toBeGreaterThanOrEqual(2);
  });

  // ── 실시간(WebSocket) 모드 ───────────────────────────────

  const freePort = () => new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => { const { port } = srv.address(); srv.close(() => resolve(port)); });
  });

  const canConnect = (port, host) => new Promise((resolve) => {
    const sock = net.connect({ port, host });
    sock.once('connect', () => { sock.destroy(); resolve(true); });
    sock.once('error', () => resolve(false));
  });

  async function waitForServer(port, proc, timeoutMs) {
    const until = Date.now() + timeoutMs;
    while (Date.now() < until) {
      if (proc.exitCode !== null) return null;
      for (const host of ['127.0.0.1', 'localhost']) if (await canConnect(port, host)) return host;
      await new Promise((r) => setTimeout(r, 150));
    }
    return null;
  }

  test('live: 외부 프로그램이 쓰는 NDJSON을 spoofguard.server(--follow)로 실시간 중계받는다', async ({ page }) => {
    test.setTimeout(90_000);
    await openViewer(page);
    await need(page, '#liveConnect', '실시간 모드');
    await need(page, '#liveUrl', '실시간 모드');
    await need(page, '#liveStatus', '실시간 모드');
    const python = join(ROOT, '.venv', 'bin', 'python');
    test.skip(!existsSync(join(ROOT, 'python', 'spoofguard', 'server.py')), 'python/spoofguard/server.py가 아직 없음');
    test.skip(!existsSync(python), '.venv/bin/python이 없음');

    const port = await freePort();
    const dir = mkdtempSync(join(tmpdir(), 'spoofguard-live-'));
    const file = join(dir, 'run.ndjson');
    const env = { ...process.env, PYTHONPATH: join(ROOT, 'python'), PYTHONUNBUFFERED: '1' };
    const proc = spawn(python, ['-m', 'spoofguard.server', '--follow', file, '--port', String(port)], {
      cwd: join(ROOT, 'python'), env, stdio: ['ignore', 'pipe', 'pipe'],
    });
    let writer = null;
    let out = '';
    proc.stdout.on('data', (d) => { out += d; });
    proc.stderr.on('data', (d) => { out += d; });
    try {
      const host = await waitForServer(port, proc, 20_000);
      test.skip(!host && /No module named .*server|ModuleNotFoundError/.test(out), `spoofguard.server를 실행할 수 없음: ${out.slice(-200)}`);
      expect(host, `spoofguard.server가 ${port}번 포트에서 뜨지 않았다:\n${out}`).toBeTruthy();

      await reveal(page, '#liveUrl');
      await page.locator('#liveUrl').fill(`ws://${host === 'localhost' ? 'localhost' : '127.0.0.1'}:${port}`);
      const status = page.locator('#liveStatus');
      await page.locator('#liveConnect').click();
      // 외부 시뮬레이터 대신: 저장된 로그를 실시간처럼(실제 1초에 시뮬레이션 8초) 파일에 덧붙여 쓴다
      writer = spawn(python, ['-m', 'spoofguard', 'log', 'play', join(ROOT, 'data', 'replay', 'headon-drift.json'), '-o', file, '--pace', '8'], {
        cwd: join(ROOT, 'python'), env, stdio: ['ignore', 'ignore', 'pipe'],
      });
      await expect.poll(async () => status.innerText(), { message: '#liveStatus가 연결/수신 상태를 보여야 한다', timeout: 15_000 })
        .toMatch(/연결됨|수신|완료|live|connected|stream/i);
      await expect(page.locator('#sourceBadge'), '자료 출처가 실시간 연결로 바뀐다').toContainText(/실시간|live/i, { timeout: 15_000 });
      // 서버가 보낸 step이 계속 쌓인다: 상태 문구의 받은 시각(T+N s 또는 N s)이 늘어난다
      const received = async () => {
        const m = /(?:T\+\s*)?(\d+)\s*s/.exec(await status.innerText());
        return m ? Number(m[1]) : -1;
      };
      await expect.poll(received, { message: '받은 시뮬레이션 시각이 보여야 한다', timeout: 20_000 }).toBeGreaterThan(0);
      const first = await received();
      await expect.poll(received, { message: '받은 시뮬레이션 시각이 늘어나야 한다', timeout: 20_000 }).toBeGreaterThan(first);
      await expect(status).not.toContainText(/오류|실패|끊김|error|fail/i);
      await expect(page.locator('#summaryBody tr').first()).toBeVisible();
      await expect(page.locator('#loadError')).toBeHidden();
    } finally {
      writer?.kill('SIGTERM');
      proc.kill('SIGTERM');
      rmSync(dir, { recursive: true, force: true });
    }
  });
});
