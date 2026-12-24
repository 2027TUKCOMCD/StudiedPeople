# 웹 자동화 테스트

SpoofGuard Sim 뷰어(정적 사이트 `index.html` + `src/*.js`)와 시뮬레이터를 자동으로 검사한다.

| 명령 | 내용 |
|---|---|
| `npm run test:unit` | `node --test tests/web/unit/`: 브라우저 모듈(`src/logfmt.js`, `src/live.js`, `src/export.js`) 단위 테스트 |
| `npm run test:e2e` | Playwright E2E(`tests/web/e2e/*.spec.mjs`), 설치된 Google Chrome으로 실행 |
| `npm run test:e2e:offline` | 위와 같지만 `OFFLINE=1`: 로컬이 아닌 외부 요청을 모두 끊는다 |
| `npm run test:py` | `python/tests` pytest(`.venv/bin/python`) |
| `npm test` | 단위 → pytest → E2E 순서로 모두(앞 단계가 실패하면 멈춤) |

Node 26의 `node --test`는 디렉터리 인자를 모듈 하나로 실행하므로 `tests/web/unit/index.js`가 그 디렉터리의 `*.test.mjs`를 모두 불러온다
(단위 테스트 담당 파일). 파일 하나만 돌릴 때는 `node --test tests/web/unit/live.test.mjs`.

## 설치

Node 20 이상(개발 환경은 Node 26, npm 11)과 Google Chrome, Python 가상환경(`.venv`)이 필요하다.
Playwright 브라우저는 내려받지 않고 설치된 Chrome(`channel: 'chrome'`)을 쓴다.

```bash
cd spoofguard-sim
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci          # @playwright/test 1.63.0, three 0.170.0 (정확한 버전 고정)
python3 -m venv .venv && .venv/bin/pip install -r python/requirements.txt pytest websockets   # pytest·실시간 모드용
```

## 실행

```bash
npm run test:e2e                                    # 전부(api.spec은 SPOOFGUARD_E2E_API가 없으면 건너뜀)
SPOOFGUARD_E2E_API=http://127.0.0.1:8791 npx playwright test api.spec   # 떠 있는 api(--static .)로 서버 계산 시험
OFFLINE=1 npm run test:e2e                          # 망 없이
npx playwright test offline                         # 파일 하나만
npx playwright test --grep-invert @api              # 서버 api 테스트 빼고
HEADED=1 npx playwright test import                 # 브라우저 창을 띄워서 보기
npx playwright show-report tests/web/e2e/.report    # 지난 실행의 HTML 보고서
```

Playwright가 `python3 -m http.server 8790 --bind 127.0.0.1`로 저장소 루트를 띄운다(설정의 `webServer`).
8790번에 이미 서버가 떠 있으면 그것을 그대로 쓴다. 8765번은 다른 미리보기가 쓰므로 쓰지 않는다.
결과물(실패 스크린샷, trace)은 `tests/web/e2e/.results/`, HTML 보고서는 `tests/web/e2e/.report/`에 생긴다.

| 환경 변수 | 뜻 |
|---|---|
| `OFFLINE=1` | 로컬이 아닌 외부 요청을 모두 끊는다(Three.js는 node_modules에서, 글꼴은 빈 CSS로) |
| `PW_WORKERS=n` | 병렬 워커 수(기본 3) |
| `PW_DIRECT=1` | 로컬 서버 요청 재시도 라우팅을 끈다(브라우저가 http.server에서 직접 받음) |
| `HEADED=1` | 브라우저 창을 띄운다 |
| `CI=1` | `test.only` 금지, 실패 시 1회 재시도, 8790번 서버를 새로 띄움 |

### http.server와 병렬 실행

`python3 -m http.server`는 listen backlog가 5이고 HTTP/1.0(요청마다 새 연결)이라, 여러 페이지가 동시에 모듈을 받으면
가끔 연결을 끊는다(`net::ERR_CONNECTION_RESET`). ES 모듈 하나만 빠져도 `main.js` 전체가 실행되지 않아 테스트가 엉뚱하게 실패한다
(14코어 기본 7워커에서 약 5%). 그래서 두 가지를 한다.

1. 워커를 기본 3개로 줄인다.
2. 로컬 서버의 하위 리소스(모듈, JSON, 워커 스크립트)는 `route.fetch({ maxRetries: 4 })`로 Playwright가 대신 받아
   **서버 응답을 그대로** 돌려준다(상태 코드·MIME·404 모두 서버 그대로, ECONNRESET만 다시 시도).
   문서(내비게이션)는 가로채지 않는다. 가로채서 돌려주면 Chrome의 Local Network Access가 페이지를 로컬이 아닌 곳으로 보고
   `ws://127.0.0.1` 연결(`ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`)과 내려받기를 막기 때문이다. 문서는 `openViewer()`가 한 번 다시 연다.

## 망(network)과 오프라인 나누기

| | api 차단(기본) | `@api` (api.spec) |
|---|---|---|
| 서버 api(`/api/…`) | `page.route`로 끊음 → 배지 `fallback`, `data/`의 미리 계산한 결과 사용 | `SPOOFGUARD_E2E_API`의 api가 페이지와 api를 함께 줌 → 배지 `ready` |
| Three.js(jsDelivr) | `node_modules/three`의 같은 버전(0.170.0)으로 대신 줌 | 같음 |
| Google Fonts | `OFFLINE=1`이면 빈 CSS로 대신함, 아니면 그대로 | 그대로 |
| 그 밖의 외부 요청 | `OFFLINE=1`이면 모두 끊음 | 그대로 |
| `OFFLINE=1`일 때 | 그대로 돈다 | 그대로 돈다(api는 로컬) |
| `SPOOFGUARD_E2E_API`가 없을 때 | 그대로 돈다 | 건너뜀(skipped) |

api 차단 모드는 서버 없이도 같은 결과가 나와야 하므로 CI의 기본 검사로 쓴다.
`index.html`의 importmap에서 Three.js 버전을 바꾸면 `package.json`의 `three` 버전도 맞춰야 오프라인에서 돈다
(버전이 다르면 라우팅이 CDN으로 넘긴다).

## 스펙별 범위

### `offline.spec.mjs` — 미리 계산한 데이터 모드 (11개)
- `/api/health` 요청이 실제로 차단되고 `#engineBadge[data-state=fallback]`, 위조 속도 1.5 m/s·seed 3 고정, `#rate`·`#reseed`·`#seedCount` 잠금
- 결과 표 `#summaryBody`: 결과·최소 타선 거리·최대 항로 이탈·스푸핑 탐지 행, 결과 칸의 판정 표시
- 시나리오(`sc-*`)·위조 방식(`sp-*`) 전환 → `#summaryCaption`, `#curveCaption`, 표 내용이 바뀌고 되돌아옴
- 탐지 한계 곡선: `#curveFacts` 3개, `#curveStatus`(미리 계산), 표(`#curveTable`) 행 수 = 위조 속도 단계 수, 곡선 차트 픽셀, 마우스 올리면 읽기 값, 엔진 없을 때 클릭 안내
- 재생: `#play` → `#clock` 증가, 일시정지하면 멈춤, 끝에서 저절로 멈춤
- 시간 이동: `#scrub`, 시간 차트 클릭, ←/→ 키(5초)
- 시점 `vw-oblique/top/follow` → 3D 화면 스크린샷이 실제로 달라짐, 두 패널·차트 4개가 그려짐
- 어두운 테마(`colorScheme: 'dark'`)에서 배경·글자색·장면 밝기, 밝은 테마로 바꾸면 장면도 다시 칠함
- 전형적인 사용 흐름에서 콘솔 오류·예외 없음(모든 테스트의 `afterEach`에서도 검사)
- 375 px 폭: 가로 스크롤 없음, 두 패널이 위아래로 쌓임, 재생 막대가 보임
- 375 px 폭에서 곡선 표 펼치기 → 페이지가 가로로 넓어지지 않는다(회귀 방지)

### `import.spec.mjs` — 로그 불러오기 (6개)
- `fixtures/v1-headon-small.json`(v1, 타선 1척, 5초 간격): 출처 배지에 파일 이름, 캡션, OFF는 로그의 요약·ON은 프레임에서 계산한 요약, 조작부 잠금, 재생·이동
- JSON 문법 오류(`broken.json`), 모양 오류(`wrong-shape.json`) → `#loadError`에 파일 이름과 이유, 지금 화면 유지
- 오류 뒤 올바른 파일 → 오류 문구 사라짐
- `#backToSynthetic` → 가상 시나리오로 복귀(캡션·seed·조작부)
- 같은 파일 다시 불러오기

### `api.spec.mjs` — 서버 계산, 태그 `@api` (`SPOOFGUARD_E2E_API`가 있을 때)
api 개발 서버(`python -m spoofguard api --port 8791 --static .`, worker, PostgreSQL)가 떠 있어야 한다. 한 페이지를 직렬로 이어 쓴다.
- 배지 `ready`, 문구 "서버 계산", 조작부 잠금 해제, `GET /api/health`를 불렀는지
- `#rate`를 2.3으로 → `POST /api/simulate`가 나가고 `#summaryCaption`에 "2.3 m/s"
- 탐지기 CUSUM·결합으로 바꾸면 ON 쪽 다시 계산
- `#reseed` → seed 4
- `#seedCount` 20 → `#curveStatus`에 서버 계산 문구, 곡선 캡션 "잡음 시드 20개"
- 시나리오 전환 → 리플레이·곡선 재계산, 콘솔 오류 없음
- 서버 실험과 통계(`#lab`): 패널과 작업·실험 목록이 열린다, 8회짜리 실험을 등록하면 끝난 뒤 세 조건 비교 표가 열린다(두 번째부터는 같은 작업 재사용),
  표의 재생 버튼이 그 실행 로그를 위 리플레이에 연다, 탐지기만 다른 두 실험을 짝 비교한다

### `v2.spec.mjs` — 웹 v2 기능 (11개, 요소가 없으면 이유를 남기고 skipped. 2026-10-28 웹 v2 반영 후 모두 통과)
- `#sc-multi`: 타선 표지 3개 이상(두 패널)
- `#avoidToggle`: 결과 요약이 바뀌고 되돌리면 원래대로
- `#eventLog-off/on`: 항목 표시, 항목 클릭 → `#clock`이 그 사건 시각 근처로
- `#jumpCollision-off/on`: 충돌이 있는 조합을 찾아 누르면 충돌 시각 전 60초 이내로
- `#exportJson`·`#exportNdjson`·`#exportCsv`·`#exportCurveCsv`(`#exportMenu` 안에 있으면 연다): `download` 이벤트, 파일 이름(확장자·시나리오), 내용 파싱(스키마 `spoofguard.log/2`, NDJSON meta→step→end, CSV 머리줄·`tgt_` 열·열 수), JSON은 내려받은 파일을 다시 불러오는 왕복까지.
  프레임 CSV는 실행마다 한 파일(OFF·ON)이라 내려받기 두 개를 모은다. 메뉴를 열면 toggle 처리기가 모듈을 확인하는 동안 버튼을 잠깐 끄므로, 다시 켜질 때까지 기다린 뒤 누른다
- NDJSON 불러오기(`#logFile`의 accept에 `.ndjson`이 있을 때): `fixtures/v2-headon-small.ndjson`(타선 2척)
- v2 JSON 불러오기(페이지가 `src/log.js`를 쓸 때): `fixtures/v2-headon-small.json`
- 실시간 모드(`#liveUrl`·`#liveConnect`·`#liveStatus`, `python/spoofguard/server.py`가 있을 때): 임시 파일을 `--follow`하는 중계 서버를 빈 포트로 띄우고, 외부 프로그램 역할로 `python -m spoofguard log play`가 저장된 로그를 그 파일에 실시간처럼 덧붙여 쓴다. 화면이 받은 시각이 늘어나는지 확인한 뒤 둘 다 끈다

## 픽스처

`tests/web/e2e/fixtures/`의 파일은 `node tests/web/e2e/fixtures/make-fixtures.mjs`로 `data/replay/headon-drift.json`에서 만든다.
결과 파일을 저장소에 함께 두므로 `data/`를 다시 만들어도 테스트 기대값은 바뀌지 않는다.

| 파일 | 내용 |
|---|---|
| `v1-headon-small.json` | v1 로그, 5초 간격 109 프레임, ON 실행은 `events` 없음, OFF 프레임은 `est` 없음 |
| `v2-headon-small.json` | v2 로그(`spoofguard.log/2`), 타선 T1·T2, `eventLog` 포함 |
| `v2-headon-small.ndjson` | 같은 내용의 NDJSON(meta → step/event → end) |
| `broken.json` | JSON 문법 오류 |
| `wrong-shape.json` | `runs.on`이 없는 JSON |

## 테스트 작성 원칙

- 선택자는 `docs/design-v2.md` §6의 ID, 역할, 글자를 쓴다. 숨긴 라디오는 감싼 `label`을 누른다(`choose()`).
- 고정 대기(`waitForTimeout`) 대신 상태를 기다린다: 배지 `data-state`, 글자 변화, `expect.poll`.
- 캔버스는 기준 스크린샷(`toHaveScreenshot`)을 두지 않고 픽셀 통계로 본다:
  `shotStats()`(요소 스크린샷의 색 개수·밝기, WebGL도 됨), `pngDiff()`(두 스크린샷의 다른 픽셀 비율), `canvas2dStats()`(2D 차트).
- 공용 도우미와 라우팅은 `tests/web/e2e/helpers.mjs`에 있다. `test`를 거기서 가져오면 라우팅과 콘솔 오류 수집(`errors`)이 자동으로 붙는다.

## 알려진 페이지 버그

- 375 px에서 곡선 표를 펼치면 가로 스크롤되던 문제(`.curve-card` 열 지정 누락)는 고쳤다. offline.spec이 회귀를 막는다.

## 그 밖에 눈에 띈 점(테스트는 통과)

- 내보내기 메뉴: 버튼이 마크업에서는 켜져 있다가, 메뉴를 열면 비동기 `toggle` 처리기가 모듈 확인 동안 끄고 다시 켠다.
  그 사이(수 ms)에 누른 클릭은 사라진다. 사람에게는 거의 안 보이지만, 버튼을 처음부터 `disabled`로 두면 깔끔하다.
- 내보내기 파일 이름의 속도 표기는 `1.5mps`로 바꿨다(예전 `1.5ms`는 밀리초로 읽혔다).

## 한계

- api.spec은 떠 있는 api·worker·DB에 기댄다. 같은 입력은 캐시에서 오므로 계산 시간 자체는 재지 않는다.
- 3D 화면 검사는 "그려졌는가·바뀌었는가" 수준이다. 배 위치가 맞는지는 픽셀로 보지 않고 HUD·표·시계 글자로 본다.
- 실시간 모드 테스트는 `spoofguard.server`의 명령줄(`--follow`, `--port`), `spoofguard log play`, §3 메시지 계약에 기댄다. 화면 문구는 넓게(연결/수신/완료 등) 받아들인다.
- 테스트는 Chrome 한 가지로만 돈다(Firefox·Safari 없음).
