// 로그 불러오기: v1 JSON 로그(타선 한 척)를 재생하고, 잘못된 파일은 오류 문구로 알리고, 가상 시나리오로 돌아간다.
// 픽스처는 fixtures/make-fixtures.mjs가 data/replay/headon-drift.json을 5초 간격으로 줄여 만든 것이다.
import { join } from 'node:path';
import { test, expect, openViewer, readClock, FIXTURES } from './helpers.mjs';

const V1 = join(FIXTURES, 'v1-headon-small.json');
const BROKEN = join(FIXTURES, 'broken.json');
const WRONG = join(FIXTURES, 'wrong-shape.json');

const loadFile = (page, path) => page.locator('#logFile').setInputFiles(path);

test.describe('로그 불러오기', () => {
  test.afterEach(async ({ errors }) => {
    expect(errors, '콘솔 오류나 잡히지 않은 예외가 없어야 한다').toEqual([]);
  });

  test.beforeEach(async ({ page }) => {
    await openViewer(page);
  });

  test('v1 로그 파일을 불러와 재생한다', async ({ page }) => {
    await loadFile(page, V1);
    await expect(page.locator('#sourceBadge')).toContainText('v1-headon-small.json');
    await expect(page.locator('#sourceBadge')).toContainText('불러온 로그');
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#backToSynthetic')).toBeVisible();
    await expect(page.locator('#summaryCaption')).toContainText('테스트 로그 정면 조우');
    await expect(page.locator('#summaryCaption')).toContainText('서서히 틀기');

    // OFF는 로그에 적힌 요약(events)을, ON은 events가 없으므로 프레임에서 계산한 요약을 보여 준다
    const resultRow = page.locator('#summaryBody tr').filter({ has: page.locator('th', { hasText: /^결과$/ }) });
    await expect(resultRow.locator('td').nth(0)).toContainText('충돌');
    await expect(resultRow.locator('td').nth(1)).toContainText('안전 통과');
    const minRow = page.locator('#summaryBody tr').filter({ has: page.locator('th', { hasText: '최소 타선 거리' }) });
    await expect(minRow.locator('td').nth(0)).toContainText('48 m');
    const detRow = page.locator('#summaryBody tr').filter({ has: page.locator('th', { hasText: '스푸핑 탐지' }) });
    await expect(detRow.locator('td').nth(1)).toContainText('T+150 s'); // 5초 간격 프레임에서 처음 경보가 켜진 시각

    // 불러온 로그를 보는 동안은 시나리오 조작을 막는다
    for (const id of ['sc-headon', 'sc-crossing', 'sp-drift', 'sp-jump']) await expect(page.locator(`#${id}`)).toBeDisabled();
    await expect(page.locator('#rate')).toBeDisabled();

    // 재생·이동은 된다
    expect((await readClock(page)).total).toBe(540);
    await page.locator('#scrub').fill('200');
    await expect(page.locator('#clock')).toContainText('T+200 s');
    await expect(page.locator('#hud-off')).toContainText('GPS 오차');
    await page.locator('#play').click();
    await expect.poll(async () => (await readClock(page)).t).toBeGreaterThan(200);
    await page.locator('#play').click();
  });

  test('JSON 문법이 틀린 파일은 오류 문구를 보여 주고 지금 화면을 유지한다', async ({ page }) => {
    const caption = await page.locator('#summaryCaption').innerText();
    await loadFile(page, BROKEN);
    const err = page.locator('#loadError');
    await expect(err).toBeVisible();
    await expect(err).toContainText('broken.json');
    await expect(err).not.toHaveText('');
    await expect(page.locator('#sourceBadge')).toContainText('가상');
    await expect(page.locator('#summaryCaption')).toHaveText(caption);
    await expect(page.locator('#backToSynthetic')).toBeHidden();
  });

  test('모양이 틀린 JSON(runs.on 없음)은 검증 오류를 보여 준다', async ({ page }) => {
    await loadFile(page, WRONG);
    const err = page.locator('#loadError');
    await expect(err).toBeVisible();
    await expect(err).toContainText('wrong-shape.json');
    await expect(err).toContainText(/runs|frames|필요|형식|schema/i);
    await expect(page.locator('#sourceBadge')).toContainText('가상');
  });

  test('오류 뒤에 올바른 로그를 불러오면 오류 문구가 사라진다', async ({ page }) => {
    await loadFile(page, BROKEN);
    await expect(page.locator('#loadError')).toBeVisible();
    await loadFile(page, V1);
    await expect(page.locator('#loadError')).toBeHidden();
    await expect(page.locator('#sourceBadge')).toContainText('v1-headon-small.json');
  });

  test('"가상 시나리오로 돌아가기"를 누르면 원래 리플레이로 돌아온다', async ({ page }) => {
    const caption = await page.locator('#summaryCaption').innerText();
    await loadFile(page, V1);
    await expect(page.locator('#backToSynthetic')).toBeVisible();
    await page.locator('#backToSynthetic').click();
    await expect(page.locator('#backToSynthetic')).toBeHidden();
    await expect(page.locator('#sourceBadge')).toContainText('가상');
    await expect(page.locator('#sourceBadge')).not.toContainText('v1-headon-small.json');
    await expect(page.locator('#summaryCaption')).toHaveText(caption);
    await expect(page.locator('#seedOut')).toContainText('seed 3');
    for (const id of ['sc-headon', 'sc-crossing', 'sp-drift', 'sp-jump']) await expect(page.locator(`#${id}`)).toBeEnabled();
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('같은 파일을 두 번 연달아 불러와도 다시 읽는다', async ({ page }) => {
    await loadFile(page, V1);
    await expect(page.locator('#sourceBadge')).toContainText('v1-headon-small.json');
    await page.locator('#backToSynthetic').click();
    await expect(page.locator('#backToSynthetic')).toBeHidden();
    await loadFile(page, V1);
    await expect(page.locator('#sourceBadge')).toContainText('v1-headon-small.json');
    await expect(page.locator('#backToSynthetic')).toBeVisible();
  });
});
