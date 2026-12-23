// 서버 계산(api) 테스트. 페이지와 api를 함께 주는 개발 서버가 떠 있을 때만 돈다:
//   python -m spoofguard api --port 8791 --static .   (+ python -m spoofguard worker, PostgreSQL)
//   SPOOFGUARD_E2E_API=http://127.0.0.1:8791 npx playwright test api.spec
// 한 페이지를 직렬로 이어 쓴다(앞 테스트가 실패하면 뒤 테스트는 건너뜀).
import { test, expect, installRoutes, openViewer, choose } from './helpers.mjs';

const API = process.env.SPOOFGUARD_E2E_API;

test.describe('서버 계산 (api)', { tag: '@api' }, () => {
  test.skip(!API, 'SPOOFGUARD_E2E_API가 없으면 건너뛴다(api 개발 서버가 필요)');
  test.describe.configure({ mode: 'serial', timeout: 120_000 });

  /** @type {import('@playwright/test').Page} */
  let page;
  const errors = [];
  const apiCalls = [];

  test.beforeAll(async ({ browser }) => {
    page = await browser.newPage({ baseURL: API });
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
    page.on('console', (msg) => { if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`); });
    page.on('request', (req) => {
      const u = new URL(req.url());
      if (u.pathname.startsWith('/api/')) apiCalls.push(`${req.method()} ${u.pathname}`);
    });
    await installRoutes(page, { engine: 'api' });
    await openViewer(page, { state: 'ready' });
  });

  test.afterAll(async () => {
    await page?.close();
  });

  test('api가 준비되면 배지가 서버 계산이 되고 조작부가 풀린다', async () => {
    await expect(page.locator('#engineText')).toContainText('서버 계산');
    await expect(page.locator('#engineBadge')).toHaveAttribute('title', /api/);
    await expect(page.locator('#rate')).toBeEnabled();
    await expect(page.locator('#reseed')).toBeEnabled();
    await expect(page.locator('#seedCount')).toBeEnabled();
    await expect(page.locator('#rateOut')).not.toContainText('고정');
    expect(apiCalls).toContain('GET /api/health');
  });

  test('위조 속도를 바꾸면 서버에서 다시 계산해 캡션에 새 속도가 나온다', async () => {
    const caption = page.locator('#summaryCaption');
    await expect(caption).toContainText('1.5 m/s');
    const before = apiCalls.filter((c) => c === 'POST /api/simulate').length;
    await page.locator('#rate').fill('2.3');
    await expect(page.locator('#rateOut')).toContainText('2.3 m/s');
    await expect(caption).toContainText('서서히 틀기 2.3 m/s', { timeout: 30_000 });
    expect(apiCalls.filter((c) => c === 'POST /api/simulate').length).toBeGreaterThan(before);
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('탐지기를 바꾸면 ON 쪽을 그 탐지기로 다시 계산한다', async () => {
    await expect(page.locator('#dt-cusum')).toBeEnabled();
    await choose(page, 'dt-cusum');
    const detect = page.locator('#summaryBody tr[data-row="detect"]');
    await expect(detect).toContainText('CUSUM', { timeout: 30_000 });
    await choose(page, 'dt-fused');
    await expect(detect).toContainText('결합', { timeout: 30_000 });
  });

  test('다른 잡음으로 다시 계산하면 seed가 바뀐다', async () => {
    await page.locator('#reseed').click();
    await expect(page.locator('#seedOut')).toContainText('seed 4');
    await expect(page.locator('#summaryCaption')).toContainText('seed 4', { timeout: 30_000 });
  });

  test('시드 개수를 바꾸면 곡선을 서버에서 다시 계산한다', async () => {
    const status = page.locator('#curveStatus');
    await page.locator('#seedCount').selectOption('20');
    await expect(status).toContainText('서버', { timeout: 60_000 });
    await expect(page.locator('#curveCaption')).toContainText('잡음 시드 20개');
  });

  test('시나리오를 바꾸면 리플레이와 곡선을 다시 계산한다', async () => {
    await choose(page, 'sc-crossing');
    await expect(page.locator('#summaryCaption')).toContainText('횡단', { timeout: 30_000 });
    await expect(page.locator('#curveCaption')).toContainText('횡단', { timeout: 60_000 });
    expect(errors).toEqual([]);
  });

  // ── 서버 실험과 통계 화면(src/lab.js) ─────────────────────
  // 작은 실험(실행 8회)을 두 번 건다. 같은 설정이 이미 끝나 있으면 api가 그 결과를 돌려주므로(재사용) 다시 돌려도 DB가 늘지 않는다.

  /** 칩(숨긴 체크박스)을 원하는 값만 켜 둔다. */
  async function setChips(container, values) {
    for (const label of await page.locator(`${container} label`).all()) {
      const input = label.locator('input[type="checkbox"]');
      const want = values.includes(await input.getAttribute('value'));
      if ((await input.isChecked()) !== want) {
        await label.click();
        await expect(input).toBeChecked({ checked: want });
      }
    }
  }

  /** 실험 고르기 상자에서 이름·탐지기로 옵션 value를 찾는다(예: "#9 e2e-lab · 결합 · 8회"). */
  async function expOption(select, name, detector) {
    return page.locator(select).evaluate((el, [n, d]) => {
      const opt = [...el.options].find((o) => o.text.split(' · ')[0].replace(/^#\d+ /, '') === n && o.text.split(' · ')[1] === d);
      return opt ? opt.value : null;
    }, [name, detector]);
  }

  async function submitTinyExperiment(name, detector) {
    await page.locator('#labKindSeg label').filter({ hasText: '실험' }).first().click();
    await page.locator('#labExpName').fill(name);
    await setChips('#labScenarios', ['headon']);
    await setChips('#labSpoofs', ['jump', 'none']);
    await page.locator('#labForm .seg label').filter({ hasText: /^끔$/ }).click();
    await page.locator('#labSeeds').fill('2');
    await page.locator('#labDetector').selectOption(detector);
    await expect(page.locator('#labEstimate')).toContainText('예상 실행 8회');
    await page.locator('#labSubmit').click();
    await expect(page.locator('#labNewStatus')).toContainText(/등록했습니다|이미 끝난 실험/);
    // 새로 돌았으면 끝날 때, 재사용이면 바로 그 실험을 실험 결과에 연다
    await expect(page.locator('#labExpSelect option:checked')).toContainText(`${name} ·`, { timeout: 90_000 });
  }

  test('서버 실험과 통계 화면이 보이고 작업·실험·모델·매개변수 목록을 불러온다', async () => {
    await expect(page.locator('#lab')).toBeVisible();
    await expect(page.locator('#labCaption')).toContainText(/대기 \d+ · 실행 \d+ · 코드 [0-9a-f]{8}/);
    await expect(page.locator('#labScenarios input')).not.toHaveCount(0);
    await expect(page.locator('#labDetector option')).not.toHaveCount(0);
    await expect(page.locator('#labJobs')).not.toContainText('불러오는 중');
    await expect(page.locator('#labModels .lab-active')).toHaveCount(1);
    await expect(page.locator('#labParams .lab-active')).toHaveCount(1);
    // 실험 설정에 따라 예상 실행 수가 바뀐다(시나리오 2 × 위조 조건 4 × 회피 2 × OFF·ON 2 × 시드 20)
    await expect(page.locator('#labEstimate')).toContainText('예상 실행 640회');
  });

  test('작은 실험을 등록하면 끝난 뒤 세 조건 비교 표가 열린다', async () => {
    await submitTinyExperiment('e2e-lab', 'fused');
    const job = page.locator('#labJobs li').filter({ hasText: '실험 · e2e-lab' }).first();
    await expect(job.locator('.lab-state')).toHaveText('완료', { timeout: 30_000 });
    await expect(job.locator('a', { hasText: '보고서' })).toHaveAttribute('href', /^api\/jobs\/[0-9a-f-]+\/files\/report\.md$/);
    const rows = page.locator('.lab-cond tbody tr');
    await expect(rows).toHaveCount(1); // 정면 조우 · 점프 · 회피 끔
    await expect(rows.first()).toContainText('정면 조우');
    await expect(rows.first()).toContainText('점프');
    await expect(rows.first().locator('td.n').first()).toHaveText(/^\d+(\.\d)?%/);
    await expect(page.locator('#labExpInfo a', { hasText: 'runs.csv' })).toHaveAttribute('href', /runs\?format=csv$/);
  });

  test('세 조건 표의 재생 버튼은 그 실행의 로그를 위 리플레이에 연다', async () => {
    await page.locator('.lab-cond button[data-action="play"]').first().click();
    await expect(page.locator('#sourceBadge')).toContainText('불러온 로그', { timeout: 30_000 });
    await expect(page.locator('#labPlayStatus')).toContainText('열었습니다');
    await expect(page.locator('#loadError')).toBeHidden();
  });

  test('탐지기만 다른 두 실험을 탐지기 비교 카드에서 짝 비교한다', async () => {
    await submitTinyExperiment('e2e-lab-rule', 'rule');
    const a = await expOption('#labCmpA', 'e2e-lab', '결합');
    const b = await expOption('#labCmpB', 'e2e-lab-rule', '규칙');
    expect(a, 'e2e-lab(결합) 실험').not.toBeNull();
    expect(b, 'e2e-lab-rule(규칙) 실험').not.toBeNull();
    await page.locator('#labCmpA').selectOption(a);
    await page.locator('#labCmpB').selectOption(b);
    await page.locator('#labCmpRun').click();
    const rows = page.locator('#labCmpResult tbody tr');
    await expect(rows).toHaveCount(2); // 점프(탐지율) + 위조 없음(오경보율)
    await expect(page.locator('#labCmpResult')).toContainText('탐지율');
    await expect(page.locator('#labCmpResult')).toContainText('오경보율');
    await expect(page.locator('#labCmpResult .lab-pair')).toContainText('같은 조건·같은 시드 4쌍');
    expect(errors).toEqual([]);
  });
});
