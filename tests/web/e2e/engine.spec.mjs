// 브라우저 안 Python 엔진(Pyodide) 테스트. CDN에서 Pyodide·numpy(약 10 MB)를 받아야 하므로 망이 필요하다.
// OFFLINE=1이면 건너뛴다. `npx playwright test --grep-invert @network`로도 뺄 수 있다.
// Pyodide를 테스트마다 새로 받지 않도록 한 페이지를 직렬로 이어 쓴다(앞 테스트가 실패하면 뒤 테스트는 건너뜀).
import { test, expect, OFFLINE, installRoutes, openViewer, choose } from './helpers.mjs';

test.describe('Python 엔진 (Pyodide)', { tag: '@network' }, () => {
  test.skip(OFFLINE, 'OFFLINE=1: Pyodide CDN에 접속할 수 없는 환경');
  test.describe.configure({ mode: 'serial', timeout: 180_000 });

  /** @type {import('@playwright/test').Page} */
  let page;
  const errors = [];

  test.beforeAll(async ({ browser }) => {
    test.setTimeout(150_000);
    page = await browser.newPage();
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
    page.on('console', (msg) => { if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`); });
    await installRoutes(page, { engine: 'network' });
    await openViewer(page, { state: null });
    const badge = page.locator('#engineBadge');
    await expect(badge, 'Pyodide가 90초 안에 준비돼야 한다').toHaveAttribute('data-state', 'ready', { timeout: 90_000 });
  });

  test.afterAll(async () => {
    await page?.close();
  });

  test('엔진이 준비되면 배지가 ready가 되고 조작부가 풀린다', async () => {
    await expect(page.locator('#engineText')).toContainText('Python');
    await expect(page.locator('#engineBadge')).toHaveAttribute('title', /Pyodide/);
    await expect(page.locator('#rate')).toBeEnabled();
    await expect(page.locator('#reseed')).toBeEnabled();
    await expect(page.locator('#seedCount')).toBeEnabled();
    await expect(page.locator('#rateOut')).not.toContainText('고정');
  });

  test('위조 속도를 바꾸면 브라우저에서 다시 계산해 캡션에 새 속도가 나온다', async () => {
    const caption = page.locator('#summaryCaption');
    await expect(caption).toContainText('1.5 m/s');
    await page.locator('#rate').fill('2.3');
    await expect(page.locator('#rateOut')).toContainText('2.3 m/s');
    await expect(caption).toContainText('서서히 틀기 2.3 m/s', { timeout: 30_000 });
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('탐지기를 바꾸면 ON 쪽을 그 탐지기로 다시 계산한다', async () => {
    await expect(page.locator('#dt-cusum')).toBeEnabled();
    await choose(page, 'dt-cusum');
    const detect = page.locator('#summaryBody tr[data-row="detect"]');
    await expect(detect).toContainText('CUSUM', { timeout: 30_000 });
    await choose(page, 'dt-ml');
    await expect(detect).toContainText('ML', { timeout: 30_000 });
    await choose(page, 'dt-fused');
    await expect(detect).toContainText('결합', { timeout: 30_000 });
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('다른 잡음으로 다시 계산하면 seed가 바뀐다', async () => {
    await page.locator('#reseed').click();
    await expect(page.locator('#seedOut')).toContainText('seed 4');
    await expect(page.locator('#summaryCaption')).toContainText('seed 4', { timeout: 30_000 });
  });

  test('시드 개수를 바꾸면 곡선을 브라우저에서 다시 계산한다', async () => {
    const status = page.locator('#curveStatus');
    await page.locator('#seedCount').selectOption('20');
    await expect(status).toContainText('브라우저', { timeout: 60_000 });
    await expect(status).toContainText('회 실행');
    await expect(page.locator('#curveCaption')).toContainText('잡음 시드 20개');
  });

  test('탐지 한계 곡선을 클릭하면 그 위조 속도로 리플레이를 다시 계산한다', async () => {
    const cv = page.locator('#cv-detect');
    await cv.scrollIntoViewIfNeeded();
    const box = await cv.boundingBox();
    // 오른쪽 끝(가장 빠른 속도, 기본 데이터에서는 3.0 m/s) 근처를 누른다. 지금 속도(2.3)는 곡선 눈금에 없다.
    await cv.click({ position: { x: box.width - 16, y: box.height / 2 } });
    await expect(page.locator('#rate')).not.toHaveValue('2.3');
    const rate = Number(await page.locator('#rate').inputValue());
    expect(rate).toBeGreaterThan(2.3);
    await expect(page.locator('#summaryCaption')).toContainText(`${rate.toFixed(1)} m/s`, { timeout: 30_000 });
    await expect(page.locator('#sp-drift')).toBeChecked();
    // 곡선 위 읽기 값도 그 속도를 가리킨다
    await page.mouse.move(0, 0);
    await expect(page.locator('#ro-detect')).toContainText(`${rate.toFixed(1)} m/s`);
  });

  test('엔진 모드에서도 시나리오를 바꾸면 리플레이와 곡선을 다시 계산한다', async () => {
    await choose(page, 'sc-crossing');
    await expect(page.locator('#summaryCaption')).toContainText('횡단', { timeout: 30_000 });
    await expect(page.locator('#curveCaption')).toContainText('횡단', { timeout: 60_000 });
    await expect(page.locator('#curveStatus')).toContainText('브라우저', { timeout: 60_000 });
    expect(errors).toEqual([]);
  });
});
