// E2E 공용 도우미: 망 차단/대체 라우팅, 콘솔 오류 수집, 화면 값 읽기, 캔버스 픽셀 검사.
import { test as base, expect } from '@playwright/test';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

export { expect };

export const E2E_DIR = dirname(fileURLToPath(import.meta.url));
export const ROOT = normalize(join(E2E_DIR, '..', '..', '..'));
export const FIXTURES = join(E2E_DIR, 'fixtures');
export const OFFLINE = !!process.env.OFFLINE && process.env.OFFLINE !== '0';

// 서버 api(같은 출처의 /api/...). 'blocked' 모드에서 끊으면 화면이 미리 계산한 데이터로 돌아간다.
const API_PATH = /^\/api(\/|$)/;
const THREE_DIR = join(ROOT, 'node_modules', 'three');
const THREE_VERSION = existsSync(join(THREE_DIR, 'package.json'))
  ? JSON.parse(readFileSync(join(THREE_DIR, 'package.json'), 'utf8')).version
  : null;
const MIME = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm' };

/**
 * 페이지 라우팅.
 * - engine: 'blocked'이면 서버 api(/api/...) 요청을 끊어 화면이 미리 계산한 데이터(data/)로 돌아가게 한다.
 *   'api'이면 그대로 둔다(api.spec: `python -m spoofguard api --static .`가 페이지와 api를 함께 준다).
 * - Three.js(jsDelivr)는 node_modules/three에 같은 버전이 있으면 그것을 대신 준다(빠르고 망이 없어도 됨).
 * - OFFLINE=1이면 나머지 외부 요청은 모두 끊고, Google Fonts CSS는 빈 파일로 대신한다.
 * - 로컬 서버(127.0.0.1:8790) 요청은 Playwright가 대신 받아 그대로 돌려준다(응답·상태 코드·MIME은 서버 그대로).
 *   python3 -m http.server는 listen backlog가 5라서 병렬 실행 중 가끔 연결을 끊는데(ERR_CONNECTION_RESET),
 *   그때 모듈 하나만 빠져도 페이지 전체가 멈추므로 ECONNRESET만 몇 번 다시 시도한다. PW_DIRECT=1이면 끈다.
 */
export async function installRoutes(page, { engine = 'blocked' } = {}) {
  const blocked = [];
  if (!process.env.PW_DIRECT) {
    await page.route((url) => url.hostname === '127.0.0.1' && url.port === '8790', async (route) => {
      // 문서(내비게이션)는 브라우저가 직접 받아야 한다. 가로채서 돌려주면 Chrome의 Local Network Access가
      // 페이지를 '로컬이 아닌 곳'으로 보고 ws://127.0.0.1 연결과 blob 내려받기를 막는다.
      if (route.request().isNavigationRequest()) return route.fallback();
      try {
        return await route.fulfill({ response: await route.fetch({ maxRetries: 4 }) });
      } catch {
        return route.continue(); // 그래도 안 되면 브라우저가 직접 받게 둔다(실패는 화면/콘솔 검사에서 드러남)
      }
    });
  }
  if (OFFLINE) {
    await page.route((url) => url.hostname !== '127.0.0.1' && url.hostname !== 'localhost', (route) => {
      blocked.push(route.request().url());
      return route.abort('internetdisconnected');
    });
    await page.route('https://fonts.googleapis.com/**', (route) => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
  }
  await page.route('https://cdn.jsdelivr.net/npm/three@*/**', async (route) => {
    const m = /\/npm\/three@([^/]+)\/(.+)$/.exec(new URL(route.request().url()).pathname);
    if (m && m[1] === THREE_VERSION) {
      const file = normalize(join(THREE_DIR, m[2]));
      if (file.startsWith(THREE_DIR) && existsSync(file)) {
        const ext = file.slice(file.lastIndexOf('.'));
        return route.fulfill({ status: 200, contentType: MIME[ext] ?? 'application/octet-stream', body: readFileSync(file) });
      }
    }
    return route.fallback();
  });
  if (engine === 'blocked') {
    await page.route((url) => API_PATH.test(url.pathname), (route) => {
      blocked.push(route.request().url());
      return route.abort('blockedbyclient');
    });
  }
  return blocked;
}

/** 오프라인(차단) 모드 기본 테스트. `errors`에는 콘솔 오류와 잡히지 않은 예외가 쌓인다. */
export const test = base.extend({
  engineMode: ['blocked', { option: true }],
  // auto: 테스트가 page만 써도 goto 전에 라우팅이 깔리도록
  blockedUrls: [async ({ page, engineMode }, use) => {
    await use(await installRoutes(page, { engine: engineMode }));
  }, { auto: true }],
  errors: [async ({ page, blockedUrls }, use) => {
    const errors = [];
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
    page.on('console', (msg) => {
      if (msg.type() !== 'error') return;
      const url = msg.location()?.url ?? '';
      // 우리가 일부러 끊은 요청 때문에 생기는 "Failed to load resource"는 무시한다
      if (/Failed to load resource/.test(msg.text()) && blockedUrls.includes(url)) return;
      errors.push(`console.error: ${msg.text()}${url ? ` (${url})` : ''}`);
    });
    await use(errors);
  }, { auto: true }],
});

// ── 화면 열기 ───────────────────────────────────────────

/** 뷰어를 열고 첫 리플레이가 그려질 때까지 기다린다. 엔진 차단 모드에서는 배지가 fallback이 될 때까지. */
export async function openViewer(page, { state = 'fallback' } = {}) {
  // 문서 요청은 재시도 라우팅을 거치지 않으므로, 서버가 연결을 끊었을 때만 한 번 더 연다
  try {
    await page.goto('/index.html');
  } catch (err) {
    if (!/ERR_CONNECTION_RESET|ERR_EMPTY_RESPONSE|ERR_CONNECTION_REFUSED/.test(String(err))) throw err;
    await page.goto('/index.html');
  }
  if (state) await expect(page.locator('#engineBadge')).toHaveAttribute('data-state', state, { timeout: state === 'ready' ? 90_000 : 20_000 });
  await expect(page.locator('#summaryBody tr').first()).toBeVisible();
  await expect(page.locator('#summaryCaption')).not.toHaveText('');
  await expect(page.locator('#clock')).toContainText('T+');
}

/** 페이지에 요소가 있는지(v2 기능 감지용). */
export async function hasElement(page, selector) {
  return (await page.locator(selector).count()) > 0;
}

/** 서버에 파일이 있는지(HEAD 대신 GET; http.server는 HEAD도 되지만 단순하게). */
export async function serverHas(page, path) {
  const res = await page.request.get(path);
  return res.ok();
}

// ── 값 읽기 ─────────────────────────────────────────────

/** #clock "T+362 s / 540 s" → { t: 362, total: 540 } */
export async function readClock(page) {
  const text = (await page.locator('#clock').innerText()).replace(/\s+/g, ' ');
  const t = /T\+\s*(-?\d+(?:\.\d+)?)/.exec(text);
  const total = /\/\s*(\d+(?:\.\d+)?)/.exec(text);
  return { t: t ? Number(t[1]) : NaN, total: total ? Number(total[1]) : NaN, text };
}

export const clockT = async (page) => (await readClock(page)).t;

/** 숨긴 라디오(분할 버튼) 고르기: 라디오를 감싼 label을 누르고 checked가 됐는지 확인한다. */
export async function choose(page, id) {
  const input = page.locator(`#${id}`);
  await page.locator('label').filter({ has: input }).first().click();
  await expect(input).toBeChecked();
}

/** 체크박스/토글 버튼을 한 번 뒤집는다(input이면 checked, 아니면 aria-pressed를 확인). */
export async function flip(page, selector) {
  const el = page.locator(selector);
  const info = await el.evaluate((n) => ({ tag: n.tagName, type: n.type, checked: n.checked, pressed: n.getAttribute('aria-pressed') }));
  if (info.tag === 'INPUT' && (info.type === 'checkbox' || info.type === 'radio')) {
    const label = page.locator('label').filter({ has: el });
    if (await el.isVisible() && (await el.evaluate((n) => getComputedStyle(n).pointerEvents)) !== 'none') await el.click();
    else if (await label.count()) await label.first().click();
    else await el.dispatchEvent('click');
    await expect(el).toBeChecked({ checked: !info.checked });
  } else {
    await el.click();
    if (info.pressed !== null) await expect(el).not.toHaveAttribute('aria-pressed', info.pressed);
  }
}

// ── 캔버스 픽셀 ─────────────────────────────────────────

/**
 * 요소 스크린샷을 브라우저에서 풀어 간단한 통계를 낸다(WebGL 캔버스도 됨).
 * distinct: 4비트 양자화한 색 개수, dominant: 가장 많은 색의 비율, luma: 평균 밝기(0~1)
 */
export async function shotStats(page, locator) {
  const png = await locator.screenshot({ animations: 'disabled' });
  return page.evaluate(async (b64) => {
    const img = new Image();
    img.src = `data:image/png;base64,${b64}`;
    await img.decode();
    const c = new OffscreenCanvas(img.width, img.height);
    const ctx = c.getContext('2d');
    ctx.drawImage(img, 0, 0);
    const { data } = ctx.getImageData(0, 0, img.width, img.height);
    const counts = new Map();
    let luma = 0;
    for (let i = 0; i < data.length; i += 4) {
      const key = ((data[i] >> 4) << 8) | ((data[i + 1] >> 4) << 4) | (data[i + 2] >> 4);
      counts.set(key, (counts.get(key) ?? 0) + 1);
      luma += (0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]) / 255;
    }
    const n = data.length / 4;
    return { width: img.width, height: img.height, distinct: counts.size, dominant: Math.max(...counts.values()) / n, luma: luma / n };
  }, png.toString('base64'));
}

/** 두 스크린샷(PNG Buffer)에서 눈에 띄게(채널 차 > 24) 달라진 픽셀 비율 */
export async function pngDiff(page, a, b) {
  return page.evaluate(async ([a64, b64]) => {
    const load = async (b) => {
      const img = new Image();
      img.src = `data:image/png;base64,${b}`;
      await img.decode();
      const c = new OffscreenCanvas(img.width, img.height);
      const ctx = c.getContext('2d');
      ctx.drawImage(img, 0, 0);
      return ctx.getImageData(0, 0, img.width, img.height);
    };
    const [x, y] = await Promise.all([load(a64), load(b64)]);
    if (x.width !== y.width || x.height !== y.height) return 1;
    let diff = 0;
    for (let i = 0; i < x.data.length; i += 4) {
      if (Math.abs(x.data[i] - y.data[i]) > 24 || Math.abs(x.data[i + 1] - y.data[i + 1]) > 24 || Math.abs(x.data[i + 2] - y.data[i + 2]) > 24) diff += 1;
    }
    return diff / (x.data.length / 4);
  }, [a.toString('base64'), b.toString('base64')]);
}

/** 2D 캔버스(차트)에 무언가 그려졌는지: 불투명 픽셀 비율과 색 개수 */
export async function canvas2dStats(locator) {
  return locator.evaluate((cv) => {
    const ctx = cv.getContext('2d');
    if (!ctx || !cv.width || !cv.height) return { painted: 0, distinct: 0 };
    const { data } = ctx.getImageData(0, 0, cv.width, cv.height);
    let painted = 0;
    const colors = new Set();
    for (let i = 0; i < data.length; i += 4) {
      if (data[i + 3] > 0) {
        painted += 1;
        colors.add(((data[i] >> 4) << 8) | ((data[i + 1] >> 4) << 4) | (data[i + 2] >> 4));
      }
    }
    return { painted: painted / (data.length / 4), distinct: colors.size };
  });
}
