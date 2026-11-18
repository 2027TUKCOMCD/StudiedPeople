// SpoofGuard Sim 뷰어 E2E 테스트 설정.
// 브라우저는 내려받지 않고 설치된 Google Chrome(channel: 'chrome')을 쓴다.
// OFFLINE=1이면 로컬이 아닌 외부 요청을 끊는다. 서버 api 테스트(api.spec)는 SPOOFGUARD_E2E_API가 있을 때만 돈다.
import { defineConfig } from '@playwright/test';

const PORT = 8790; // 8765는 다른 미리보기가 쓰므로 피한다
const BASE = `http://127.0.0.1:${PORT}`;

export default defineConfig({
  testDir: 'tests/web/e2e',
  testMatch: '**/*.spec.mjs',
  outputDir: 'tests/web/e2e/.results',
  snapshotPathTemplate: 'tests/web/e2e/__screenshots__/{testFilePath}/{arg}{ext}',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  // python3 -m http.server는 listen backlog가 5이고 HTTP/1.0(요청마다 새 연결)이라, 워커가 많으면
  // 모듈을 동시에 받다가 ERR_CONNECTION_RESET이 난다(14코어 기본 7워커에서 약 5%). 3이면 재현되지 않았다.
  workers: Number(process.env.PW_WORKERS) || 3,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: [
    ['list'],
    ['html', { outputFolder: 'tests/web/e2e/.report', open: 'never' }],
  ],
  use: {
    baseURL: BASE,
    channel: 'chrome',
    headless: !process.env.HEADED,
    viewport: { width: 1280, height: 900 },
    locale: 'ko-KR',
    timezoneId: 'Asia/Seoul',
    acceptDownloads: true,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'chrome', use: { channel: 'chrome' } },
  ],
  webServer: {
    command: `python3 -m http.server ${PORT} --bind 127.0.0.1`,
    url: `${BASE}/index.html`,
    reuseExistingServer: !process.env.CI,
    timeout: 20_000,
    stdout: 'ignore',
    stderr: 'ignore',
  },
});
