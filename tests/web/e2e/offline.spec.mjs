// 오프라인(미리 계산한 데이터) 모드: 서버 api(/api/...)를 끊으면 화면은 data/의 결과로 돌아가야 한다.
import {
  test, expect, openViewer, choose, readClock, clockT, shotStats, pngDiff, canvas2dStats,
} from './helpers.mjs';

const nextFrames = (page, n = 6) => page.evaluate(
  (count) => new Promise((resolve) => {
    let left = count;
    const step = () => (--left <= 0 ? resolve() : requestAnimationFrame(step));
    requestAnimationFrame(step);
  }),
  n,
);

test.describe('오프라인 모드 (api 차단)', () => {
  test.afterEach(async ({ errors }) => {
    expect(errors, '콘솔 오류나 잡히지 않은 예외가 없어야 한다').toEqual([]);
  });

  test('엔진 배지가 fallback이 되고 미리 계산한 조건으로 고정된다', async ({ page, blockedUrls }) => {
    await openViewer(page);
    await expect(page.locator('#engineBadge')).toHaveAttribute('data-state', 'fallback');
    await expect(page.locator('#engineText')).not.toContainText('불러오는 중');
    expect(blockedUrls.some((u) => new URL(u).pathname === '/api/health'), 'api 요청이 실제로 차단돼야 한다').toBe(true);
    await expect(page.locator('#sourceBadge')).toContainText('가상');
    await expect(page.locator('#rateOut')).toContainText('1.5 m/s');
    await expect(page.locator('#seedOut')).toContainText('seed 3');
    // 엔진이 없으면 위조 속도·시드·시드 개수는 바꿀 수 없다(미리 계산한 조합만)
    await expect(page.locator('#rate')).toBeDisabled();
    await expect(page.locator('#reseed')).toBeDisabled();
    await expect(page.locator('#seedCount')).toBeDisabled();
    // 미리 계산한 데이터는 결합 탐지기뿐이라 탐지기도 고정된다
    await expect(page.locator('#dt-fused')).toBeChecked();
    await expect(page.locator('#dt-cusum')).toBeDisabled();
    await expect(page.locator('#dt-ml')).toBeDisabled();
    // 시나리오·위조 방식은 고를 수 있다
    await expect(page.locator('#sc-crossing')).toBeEnabled();
    await expect(page.locator('#sp-jump')).toBeEnabled();
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('결과 표에 OFF/ON 요약 행이 나온다', async ({ page }) => {
    await openViewer(page);
    const caption = page.locator('#summaryCaption');
    await expect(caption).toContainText('정면 조우');
    await expect(caption).toContainText('1.5 m/s');
    await expect(caption).toContainText('seed 3');

    const rows = page.locator('#summaryBody tr');
    expect(await rows.count()).toBeGreaterThanOrEqual(4);
    const heads = await page.locator('#summaryBody th').allInnerTexts();
    for (const name of ['결과', '최소 타선 거리', '최대 항로 이탈', '스푸핑 탐지']) {
      expect(heads.map((h) => h.trim()), `행 "${name}"`).toContain(name);
    }
    const resultRow = rows.filter({ has: page.locator('th', { hasText: /^결과$/ }) });
    const cells = resultRow.locator('td');
    await expect(cells).toHaveCount(2);
    for (const cell of await cells.all()) {
      await expect(cell.locator('.pill')).toHaveText(/충돌|좌초|근접 위험|안전 통과/);
    }
    const minRow = rows.filter({ has: page.locator('th', { hasText: '최소 타선 거리' }) });
    for (const cell of await minRow.locator('td').all()) await expect(cell).toHaveText(/\d+(\.\d+)?\s*(m|km)/);
    // 1.5 m/s로 서서히 틀면 ON 탐지기는 경보를 낸다
    const detRow = rows.filter({ has: page.locator('th', { hasText: '스푸핑 탐지' }) });
    await expect(detRow.locator('td').nth(1)).toHaveText(/T\+\d+ s/);
  });

  test('시나리오·위조 방식을 바꾸면 결과 캡션과 표가 바뀐다', async ({ page }) => {
    await openViewer(page);
    const caption = page.locator('#summaryCaption');
    const body = page.locator('#summaryBody');
    const headonBody = await body.innerText();

    await choose(page, 'sc-crossing');
    await expect(caption).toContainText('횡단');
    await expect(page.locator('#curveCaption')).toContainText('횡단');
    expect(await body.innerText()).not.toBe(headonBody);

    await choose(page, 'sp-jump');
    await expect(caption).toContainText('점프');
    await expect(caption).toContainText('횡단');

    await choose(page, 'sp-none');
    await expect(caption).toContainText('없음');

    await choose(page, 'sc-overtaking');
    await expect(caption).toContainText('추월');
    await expect(page.locator('#curveCaption')).toContainText('추월');

    await choose(page, 'sc-headon');
    await choose(page, 'sp-drift');
    await expect(caption).toContainText('정면 조우');
    await expect(caption).toContainText('서서히 틀기 1.5 m/s');
    await expect.poll(() => body.innerText()).toBe(headonBody);
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('암초 유도 시나리오: OFF는 좌초하고 해도·바람·수심이 표시된다', async ({ page, errors }) => {
    await openViewer(page);
    await choose(page, 'sc-reef');
    await expect(page.locator('#summaryCaption')).toContainText('암초 유도');
    await expect(page.locator('#summaryCaption')).toContainText('바람');
    const rows = page.locator('#summaryBody tr');
    const result = rows.filter({ has: page.locator('th', { hasText: /^결과$/ }) }).locator('td');
    await expect(result.nth(0)).toContainText('좌초');
    await expect(result.nth(1)).toContainText('안전 통과');
    const grounding = rows.filter({ has: page.locator('th', { hasText: /^좌초$/ }) }).locator('td');
    await expect(grounding.nth(0)).toContainText(/T\+\d+ s/);
    await expect(grounding.nth(0)).toContainText('동쪽 암초');
    await expect(rows.filter({ has: page.locator('th', { hasText: '최소 위험물 거리' }) })).toBeVisible();
    await expect(page.locator('#jumpCollision-off')).toHaveText('좌초 20초 전부터 보기');
    await expect(page.locator('#eventLog-off')).toContainText('좌초 · 동쪽 암초');
    await expect(page.locator('#hud-off')).toContainText('수심');
    await expect(page.locator('#hud-off')).toContainText('타각');
    await expect(page.locator('#wind-off')).toBeVisible();
    await expect(page.locator('#windText-off')).toHaveText(/\d+ m\/s/);
    await expect(page.locator('#view-off .labels')).toContainText('동쪽 암초');
    await nextFrames(page, 5);
    expect(errors).toEqual([]);
  });

  test('실제 해역 시나리오(뉴욕항): NOAA 해도·AIS로 OFF는 예인선과 충돌하고 ON은 피한다', async ({ page, errors }) => {
    await openViewer(page);
    await choose(page, 'sc-nyc');
    const caption = page.locator('#summaryCaption');
    await expect(caption).toContainText('뉴욕항');
    await expect(caption).toContainText('NOAA ENC');
    await expect(caption).toContainText('타선 13척');
    const rows = page.locator('#summaryBody tr');
    const result = rows.filter({ has: page.locator('th', { hasText: /^결과$/ }) }).locator('td');
    await expect(result.nth(0)).toContainText('충돌');
    await expect(result.nth(1)).not.toContainText('충돌');
    const target = rows.filter({ has: page.locator('th', { hasText: '충돌 대상' }) }).locator('td');
    await expect(target.nth(0)).toContainText('MISTER T');
    await expect(page.locator('#eventLog-off')).toContainText('DOBRIN');           // 위조 전에 시작한 출항선 회피
    await choose(page, 'sc-sf');
    await expect(caption).toContainText('금문교');
    await expect(page.locator('#summaryBody')).toContainText('ONE OLYMPUS');
    await nextFrames(page, 5);
    expect(errors).toEqual([]);
  });

  test('공격 시나리오: 고르면 해역·공격 방식이 바뀌고 공격자 의도와 재밍 사건이 보인다', async ({ page, errors }) => {
    await openViewer(page);
    const card = page.locator('#attackCard');
    await expect(card).toBeVisible();                                   // 기본: 서서히 틀기 설명
    await expect(card).toContainText('GPS 위조');
    // 엔진이 없으면 미리 계산한 조합만: 정면 조우에는 가속 틀기 결과가 없다
    await expect(page.locator('#sp-accel')).toBeDisabled();
    await expect(page.locator('#sp-jam')).toBeEnabled();                // 정면 조우 재밍은 공격 시나리오에 있다
    await page.locator('#attackPreset').selectOption('jam-capture');
    await expect(page.locator('#summaryCaption')).toContainText('다중 선박');
    await expect(page.locator('#summaryCaption')).toContainText('재밍 후 위조');
    await expect(page.locator('#sc-multi')).toBeChecked();
    await expect(page.locator('#sp-jam_spoof')).toBeChecked();
    await expect(card).toContainText('재밍 후 포획');
    await expect(card).toContainText('의도');
    await expect(page.locator('#eventLog-on')).toContainText('GPS 끊김');
    await expect(page.locator('#eventLog-on')).toContainText('재획득 검사');
    await page.locator('#attackPreset').selectOption('ais-ghost');
    await expect(page.locator('#summaryCaption')).toContainText('유령 선박');
    await expect(page.locator('#eventLog-off')).toContainText('유령 선박 출현');
    await choose(page, 'sp-drift');                                      // 직접 고르면 공격 시나리오 선택이 풀린다
    await expect(page.locator('#attackPreset')).toHaveValue('');
    expect(errors).toEqual([]);
  });

  test('탐지 한계 곡선의 요약·표·차트가 그려진다', async ({ page }) => {
    await openViewer(page);
    const curve = await (await page.request.get('/data/curve/headon.json')).json();
    await expect(page.locator('#curveStatus')).toContainText('미리 계산');
    await expect(page.locator('#curveCaption')).toContainText('정면 조우');
    await expect(page.locator('#curveCaption')).toContainText(`잡음 시드 ${curve.meta.seeds}개`);

    const facts = page.locator('#curveFacts .fact');
    expect(await facts.count()).toBeGreaterThanOrEqual(3);
    for (const fact of await facts.all()) {
      await expect(fact.locator('.label')).not.toHaveText('');
      await expect(fact.locator('.value')).not.toHaveText('');
    }
    await expect(page.locator('#curveFacts')).toContainText('m/s');

    await page.locator('details summary', { hasText: '표로 보기' }).click();
    await expect(page.locator('#curveTable')).toBeVisible();
    await expect(page.locator('#curveTable tbody tr')).toHaveCount(curve.meta.rates.length);
    await expect(page.locator('#curveTable thead th').first()).toContainText('위조 속도');

    for (const id of ['cv-detect', 'cv-risk']) {
      await expect.poll(async () => (await canvas2dStats(page.locator(`#${id}`))).distinct, { message: `${id}에 곡선이 그려져야 한다` })
        .toBeGreaterThanOrEqual(3);
    }
    // 곡선 위에 마우스를 올리면 그 속도의 값이 읽힌다
    const cv = page.locator('#cv-detect');
    await cv.scrollIntoViewIfNeeded();
    const box = await cv.boundingBox();
    await cv.hover({ position: { x: box.width * 0.5, y: box.height * 0.5 } });
    await expect(page.locator('#ro-detect')).toContainText('m/s');
    // 서버 api가 없으면 클릭해도 다시 계산하지 않고 안내만 한다
    await cv.click({ position: { x: box.width * 0.9, y: box.height * 0.5 } });
    await expect(page.locator('#curveStatus')).toContainText('서버 계산');
    await expect(page.locator('#rateOut')).toContainText('1.5 m/s');
  });

  test('재생 버튼을 누르면 시계가 흐르고, 일시정지하면 멈춘다', async ({ page }) => {
    await openViewer(page);
    const play = page.locator('#play');
    expect((await readClock(page)).total).toBe(540);

    await page.locator('#rewind').click();
    await expect(page.locator('#clock')).toContainText('T+0 s');
    await play.click();
    await expect(play).toHaveText('일시정지');
    await expect.poll(() => clockT(page), { message: '재생 중에는 시계가 앞으로 가야 한다' }).toBeGreaterThanOrEqual(3);

    await play.click();
    await expect(play).toHaveText('재생');
    const paused = await clockT(page);
    await nextFrames(page, 20);
    expect(await clockT(page)).toBe(paused);

    // 끝까지 가면 저절로 멈춘다
    await page.locator('#scrub').fill('536');
    await play.click();
    await expect(page.locator('#clock')).toContainText('T+540 s', { timeout: 5_000 });
    await expect(play).toHaveText('재생');
  });

  test('재생 위치 슬라이더·차트·방향키로 시간을 옮긴다', async ({ page }) => {
    await openViewer(page);
    const scrub = page.locator('#scrub');

    // 정면 조우의 위조 시작은 T+100 s라 그 전 시각에서는 정상 항해
    await scrub.fill('80');
    await expect(page.locator('#clock')).toContainText('T+80 s');
    await expect(page.locator('#ro-res-off')).toContainText('T+80 s');
    await expect(page.locator('#hud-on')).toContainText('침로');
    await expect(page.locator('#status-off')).toHaveText('정상 항해');
    const hud100 = await page.locator('#hud-off').innerText();

    await scrub.fill('250');
    await expect(page.locator('#clock')).toContainText('T+250 s');
    expect(await page.locator('#hud-off').innerText()).not.toBe(hud100);
    await expect(page.locator('#status-off')).not.toHaveText('정상 항해');

    // 방향키: ←/→ 5초 (입력 칸에 초점이 있으면 무시하므로 먼저 초점을 뺀다)
    await page.evaluate(() => document.activeElement?.blur());
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('#clock')).toContainText('T+255 s');
    await page.keyboard.press('ArrowLeft');
    await page.keyboard.press('ArrowLeft');
    await expect(page.locator('#clock')).toContainText('T+245 s');

    // 시간 차트를 누르면 그 시각으로 간다
    const chart = page.locator('#ch-rng-on');
    await chart.scrollIntoViewIfNeeded();
    const box = await chart.boundingBox();
    await chart.click({ position: { x: box.width * 0.2, y: box.height / 2 } });
    await expect.poll(() => clockT(page)).toBeLessThan(200);
    await expect(page.locator('#play')).toHaveText('재생');
  });

  test('시점 버튼(비스듬히·탑뷰·자선 추적)이 3D 화면을 바꾼다', async ({ page }) => {
    await openViewer(page);
    const view = page.locator('#view-off');
    const stats = await shotStats(page, view);
    expect(stats.distinct, '3D 화면이 비어 있지 않아야 한다').toBeGreaterThan(20);
    expect(stats.dominant).toBeLessThan(0.98);

    const shot = () => view.screenshot({ animations: 'disabled' });
    const oblique = await shot();
    await choose(page, 'vw-top');
    await expect.poll(async () => pngDiff(page, oblique, await shot()), { message: '탑뷰로 바꾸면 화면이 달라져야 한다' })
      .toBeGreaterThan(0.02);
    const top = await shot();
    await choose(page, 'vw-follow');
    await expect.poll(async () => pngDiff(page, top, await shot()), { message: '자선 추적으로 바꾸면 화면이 달라져야 한다' })
      .toBeGreaterThan(0.02);
    await choose(page, 'vw-oblique');
    await expect(page.locator('#vw-oblique')).toBeChecked();
    // 두 패널 모두 그려진다
    expect((await shotStats(page, page.locator('#view-on'))).distinct).toBeGreaterThan(20);
    for (const id of ['ch-res-off', 'ch-rng-off', 'ch-res-on', 'ch-rng-on']) {
      expect((await canvas2dStats(page.locator(`#${id}`))).distinct, `${id} 차트`).toBeGreaterThanOrEqual(3);
    }
  });

  test.describe('어두운 테마', () => {
    test.use({ colorScheme: 'dark' });

    test('어두운 테마에서도 3D 화면과 차트가 그려지고, 밝은 테마로 바꾸면 따라 바뀐다', async ({ page }) => {
      await openViewer(page);
      const bg = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      expect(await bg()).toBe('rgb(8, 16, 21)');
      const dark = await shotStats(page, page.locator('#view-off'));
      expect(dark.luma, '어두운 바다').toBeLessThan(0.3);
      expect(dark.distinct).toBeGreaterThan(10);
      for (const id of ['ch-res-off', 'cv-detect']) {
        expect((await canvas2dStats(page.locator(`#${id}`))).distinct, `${id} 차트`).toBeGreaterThanOrEqual(3);
      }
      const ink = await page.evaluate(() => getComputedStyle(document.querySelector('h1')).color);
      expect(ink).toBe('rgb(228, 236, 239)');

      await page.emulateMedia({ colorScheme: 'light' });
      await expect.poll(bg).toBe('rgb(238, 242, 243)');
      await expect.poll(async () => (await shotStats(page, page.locator('#view-off'))).luma, { message: '장면도 밝은 테마로 다시 칠해야 한다' })
        .toBeGreaterThan(0.6);
    });
  });

  test('전형적인 사용 흐름에서 콘솔 오류가 없다', async ({ page, errors }) => {
    await openViewer(page);
    await choose(page, 'sc-overtaking');
    await expect(page.locator('#summaryCaption')).toContainText('추월');
    await choose(page, 'sp-jump');
    await expect(page.locator('#summaryCaption')).toContainText('점프');
    await choose(page, 'vw-follow');
    await page.locator('#speed').selectOption('16');
    await page.locator('#play').click();
    await expect.poll(() => clockT(page)).toBeGreaterThan(0);
    await page.locator('#play').click();
    await page.locator('#scrub').fill('300');
    await page.locator('#cv-risk').hover();
    await page.locator('details summary', { hasText: '표로 보기' }).click();
    await nextFrames(page, 10);
    expect(errors).toEqual([]);
  });

  test.describe('휴대폰 폭 375 px', () => {
    test.use({ viewport: { width: 375, height: 812 }, hasTouch: true });

    const overflow = (page) => page.evaluate(() => ({
      doc: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      body: document.body.scrollWidth - document.body.clientWidth,
    }));

    test('가로 스크롤이 생기지 않고 주요 조작부가 보인다', async ({ page }) => {
      await openViewer(page);
      expect(await overflow(page)).toEqual({ doc: 0, body: 0 });

      for (const id of ['play', 'scrub', 'clock', 'sc-headon', 'view-off', 'summaryBody']) {
        const box = await page.locator(`#${id}`).boundingBox();
        expect(box, `#${id} 상자`).not.toBeNull();
        expect(box.x, `#${id} 왼쪽`).toBeGreaterThanOrEqual(-1);
      }
      await expect(page.locator('#play')).toBeInViewport();
      const views = await Promise.all(['#view-off', '#view-on'].map((s) => page.locator(s).boundingBox()));
      expect(views[1].y, '좁은 화면에서는 두 패널이 위아래로 쌓인다').toBeGreaterThan(views[0].y + views[0].height - 1);

      // 재생 막대의 시간도 좁은 화면에서 움직인다
      await page.locator('#scrub').fill('120');
      await expect(page.locator('#clock')).toContainText('T+120 s');
      expect(await overflow(page)).toEqual({ doc: 0, body: 0 });
    });

    // 회귀 방지: .curve-card에 열 지정(minmax(0, 1fr))이 없으면 <details> 안의 곡선 표가 카드를 넓혀
    // 375 px 화면에서 페이지가 가로로 스크롤됐다(2026-10-28 고침).
    test('곡선 표(표로 보기)를 펼쳐도 페이지가 가로로 넓어지지 않는다', async ({ page }) => {
      await openViewer(page);
      await page.locator('details summary', { hasText: '표로 보기' }).click();
      await expect(page.locator('#curveTable')).toBeVisible();
      expect(await overflow(page), '넓은 표는 자기 상자(.table-wrap) 안에서만 스크롤해야 한다').toEqual({ doc: 0, body: 0 });
    });
  });
});
