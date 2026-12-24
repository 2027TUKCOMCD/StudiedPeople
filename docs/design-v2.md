# SpoofGuard Sim v2 설계 계약

여러 작업자가 동시에 작업하기 위한 인터페이스 약속. 이 문서에 적힌 이름과 모양을 바꾸려면 통합 담당과 먼저 맞춘다.

프로젝트 루트: `spoofguard-sim/` (git 저장소 아님). Python 가상환경: `.venv` (Python 3.11, numpy 2.x).
2026-11-18 세 계층 전환([design-3tier.md](design-3tier.md))으로 브라우저 안 Python(Pyodide)을 없앴다. Python 코드는 서버 이미지(Python 3.12, numpy 2.4)와
로컬 `.venv`(Python 3.11)에서 돌면 된다(numpy 1.26 호환 제약은 풀렸다).
`python/spoofguard`의 시뮬레이터 핵심(sim, colreg, avoidance, ais)은 numpy와 표준 라이브러리만 쓴다(명령줄, api, worker에서 실행). api·DB 의존성(FastAPI, psycopg 등)을 핵심 모듈로 들이지 않는다.

## 1. 파일 소유권

동시에 같은 파일을 고치지 않는다. 자기 목록 밖의 파일은 읽기만 한다.

| 작업 | 소유 파일 |
|---|---|
| 통합(시뮬레이터 핵심) | `python/spoofguard/sim.py`, `scenarios.py`, `sweep.py`, `__init__.py`, `__main__.py`, `python/tests/test_sim.py`, `data/`, `README.md`, `docs/` |
| COLREG·회피 | `python/spoofguard/colreg.py`, `avoidance.py`, `python/tests/test_colreg.py`, `test_avoidance.py` |
| AIS | `python/spoofguard/ais.py`, `python/spoofguard/samples/` (AIS 샘플), `python/tests/test_ais.py` |
| 로그·WebSocket | `python/spoofguard/logio.py`, `server.py`, `python/tests/test_logio.py`, `test_server.py`, `src/logfmt.js`, `src/live.js`, `src/export.js`, `tests/web/unit/` |
| 실험 자동화 | `python/spoofguard/experiments.py`, `python/experiments/` (설정 예시), `python/tests/test_experiments.py` |
| 웹 v2 | `index.html`, `src/main.js`, `src/scene.js`, `src/charts.js`, `src/log.js`, `tests/web/fixtures/` |
| 웹 자동화 테스트 | `package.json`, `playwright.config.mjs`, `tests/web/e2e/`, `tests/web/README.md` |
| 백엔드(api·worker·DB, v3) | `python/spoofguard/api/`, `python/spoofguard/worker.py`, `db/migrations/`, `python/requirements-api.txt`, `docker/api.Dockerfile`, `compose.yaml`의 api·worker·db 서비스, `docker/nginx.conf`의 `/api` 위치, `python/tests/test_api*.py`, `test_worker.py` |

`src/engine.js`(api 창구), `src/lab.js`(서버 작업·통계 화면)는 통합 담당 소유(필요하면 요청). api 계약을 바꾸는 일은 통합 담당과 백엔드 담당이 함께 한다.
`experiments.py`, `ml.py`, `calibrate.py`에 진행률 콜백이나 DB 쓰기를 붙일 때는 각 소유자에게 먼저 요청한다.

## 2. 로그 스키마 v2 (`spoofguard.log/2`)

v1(타선 한 척, `frame.target`)은 계속 읽을 수 있어야 한다. 뷰어는 v1을 v2로 올려서 쓴다(`targets: [target]`, id `"T1"`).

```jsonc
{
  "schema": "spoofguard.log/2",
  "meta": {
    "source": "python" | "file" | "live",
    "scenario": "headon", "scenarioLabel": "정면 조우", "rule": "COLREG 제14조",
    "seed": 3, "dt": 1, "duration": 540,
    "route": [[0, -1800], [0, 2600]],
    "origin": { "lat": 35.08, "lon": 129.08 } | null,      // AIS 기반이면 ENU 원점
    "targets": [ { "id": "T1", "name": "타선 1", "source": "synthetic" | "ais", "mmsi": null | "440123456", "length": 40 } ],
    "thresholds": { "collision": 50, "danger": 200, "residual": 35 },
    "detector": { "gain": 0.02, "holdSteps": 5 },
    "avoidance": { "enabled": true, "dSafe": 300 },
    "spoof": { "type": "drift", "label": "서서히 틀기", "rate": 1.5, "start": 120 },
    "natural": [ { "t0": 10, "t1": 50, "label": "조류 변화" } ]
  },
  "runs": {
    "off": { "frames": [ /* Frame */ ], "events": { /* Summary */ }, "eventLog": [ /* Event */ ] },
    "on":  { ... }
  }
}
```

Frame:

```jsonc
{
  "t": 120,
  "own": { "x": 0.4, "y": -1080, "hdg": 359.6, "sog": 6.0 },
  "gps": { "x": 2.1, "y": -1078 },
  "est": { "x": 0.9, "y": -1079 },
  "targets": [ { "id": "T1", "x": -300, "y": 1500, "hdg": 180, "sog": 5.0, "valid": true } ],
  "det": { "residual": 12.3, "alarm": false, "nav": "gps" | "dr" },
  "avoid": { "active": false, "targetId": null, "cmdHdg": 0.0 },
  "colreg": [ { "targetId": "T1", "encounter": "headon" | "crossing_giveway" | "crossing_standon" | "overtaking" | "overtaken" | "none" } ],
  "m": { "range": 2604, "nearestId": "T1", "xte": 0.4 },
  "after": false           // 충돌 이후 프레임이면 true
}
```

Summary(`events`, 기존 키 유지 + 추가):

```jsonc
{ "alarmT": 149, "exceedT": 149, "collisionT": 350, "collisionTargetId": "T1",
  "minRange": 47.2, "minRangeT": 350, "minRangeTargetId": "T1", "maxXte": 255,
  "colregViolations": 2, "avoidActiveS": 84 }
```

Event(`eventLog`, 시간순):

```jsonc
{ "t": 120, "type": "spoof_start" }
{ "t": 149, "type": "alarm" }
{ "t": 200, "type": "avoid_start", "targetId": "T1", "encounter": "headon", "cmdHdg": 35 }
{ "t": 260, "type": "avoid_end", "targetId": "T1" }
{ "t": 240, "type": "colreg_violation", "targetId": "T2", "rule": "15", "detail": "피항선이 타선 선수 앞을 가로지름" }
{ "t": 350, "type": "collision", "targetId": "T1", "x": -280, "y": 330,
  "relSpeed": 10.8, "impactAngle": 12.0, "ownPart": "선수" | "우현" | "좌현" | "선미", "targetPart": "선수" | ... }
```

충돌 후 처리(시뮬레이터): 충돌한 두 선박은 15 s 시간상수로 감속해 멈추고 조류에 떠밀린다. 그 뒤 프레임은 `after: true`.
`collision` 사건의 `relSpeed`는 두 선박 대지속도 벡터 차이의 크기(m/s), `impactAngle`은 자선 선수 기준 타선의 상대 방위(0~360°, 시계 방향)다.
`ownPart`·`targetPart`는 상대 방위로 고른 부위(선수 ±30°, 우현 30~150°, 선미 150~210°, 좌현 210~330°).

## 3. NDJSON / WebSocket 메시지

NDJSON 한 줄 = WebSocket 메시지 하나. 기록된 스트림이 곧 NDJSON 로그다.

```jsonc
{ "type": "hello", "schema": "spoofguard.log/2", "server": "spoofguard", "mode": "follow" }   // WebSocket만
{ "type": "meta", "schema": "spoofguard.log/2", "meta": { ... } }               // NDJSON 첫 줄
{ "type": "step", "t": 12, "off": Frame, "on": Frame }
{ "type": "event", "run": "off" | "on", "event": Event }
{ "type": "end", "runs": { "off": { "events": Summary }, "on": { "events": Summary } } }
{ "type": "error", "message": "..." }
```

WebSocket 서버(`python -m spoofguard serve --follow file.ndjson`)는 **중계 전용**이다(2026-10-28 변경).
브라우저 밖 프로그램이 NDJSON 파일에 덧붙여 쓰는 줄을, 접속한 클라이언트에 처음부터 보낸 뒤 이어서 그대로 보낸다.
클라이언트 → 서버 메시지는 없다(보내면 `error`). 예전의 `simulate`·`stop` 요청은 없앴다.
가상 시나리오 계산은 WebSocket이 아니라 HTTP가 맡는다: api의 `POST /api/simulate`(2026-11-18 전에는 브라우저 안 Python(Pyodide)이 했다).
시험·시연용으로 `python -m spoofguard log play 로그.json -o file.ndjson --pace 8`이 저장된 로그를 실시간처럼 덧붙여 쓴다.

세 계층 전환 뒤 `/ws`는 api가 맡고 위 메시지와 동작은 그대로다. 작업 진행률은 따로 `/ws/jobs/{id}`로 보낸다(2026-11-18 추가). 이것도 서버 → 클라이언트 단방향이다.

```jsonc
{ "type": "job", "id": "…", "status": "queued" | "running" | "done" | "failed" | "cancelled", "progress": 0.42, "message": "[128/320] 정면 조우 …" }
{ "type": "job", "id": "…", "status": "done", "progress": 1, "result": { "experimentId": 12 } }
{ "type": "job", "id": "…", "status": "failed", "error": { "code": "timeout", "message": "작업 시간 60분을 넘었습니다" } }
```

`/ws/jobs/{id}`를 못 쓰는 환경은 `GET /api/jobs/{id}`를 2 s마다 불러 같은 내용을 받는다.

## 4. Python 인터페이스

모든 배열 함수는 실행(run) 축 R, 타선 축 N으로 벡터화한다. 위치·속도는 `(..., 2)` 배열(x=동, y=북, m, m/s). 침로는 북쪽 기준 시계 방향(도).

### colreg.py

```python
ENCOUNTERS = ("none", "headon", "crossing_giveway", "crossing_standon", "overtaking", "overtaken")
ENCOUNTER_LABELS = {"headon": "정면 조우", ...}

def cpa_tcpa(own_pos, own_vel, tgt_pos, tgt_vel) -> tuple[np.ndarray, np.ndarray]   # dcpa(m), tcpa(s)
def relative_bearing(own_pos, own_hdg, tgt_pos) -> np.ndarray                      # 0~360
def classify(own_pos, own_hdg, own_vel, tgt_pos, tgt_hdg, tgt_vel) -> np.ndarray   # ENCOUNTERS 인덱스(int). tgt_hdg는 타선의 이동 방향(AIS는 COG)

class ColregMonitor:
    def __init__(self, n_runs: int, n_targets: int, params: dict | None = None, record_events: bool = False): ...
    def update(self, t, own_pos, own_hdg, own_vel, tgt_pos, tgt_hdg, tgt_vel, tgt_valid) -> None
        # 실제(참) 위치로 판정한다. 제13~17조 위반을 감지해 내부에 기록
    encounter: np.ndarray        # (R, N) 현재 조우 유형 인덱스(최근 update 기준)
    violations: np.ndarray       # (R,) 누적 위반 수
    first_violation_t: np.ndarray  # (R,) 없으면 nan
    events: list[list[dict]]     # record_events=True일 때 실행별 Event(type="colreg_violation", targetIndex=k, rule, detail)
```

### avoidance.py

```python
DEFAULT_PARAMS = {"d_safe": 300.0, "t_horizon": 600.0, "d_critical": 150.0, "t_critical": 120.0,
                  "turn_step": 5.0, "max_turn": 90.0}

class Avoidance:
    def __init__(self, n_runs: int, n_targets: int, params: dict | None = None): ...
    def command(self, t, nav_pos, own_hdg, own_speed, route_hdg_cmd, tgt_pos, tgt_vel, tgt_valid, enabled):
        # nav_pos는 자선이 '믿는' 위치(GPS 또는 추측항법). 위조되면 회피 판단도 틀린다.
        # 반환: hdg_cmd (R,), active (R,) bool, target_idx (R,) int(-1=없음), encounter (R,) int
```

### ais.py

```python
def read_ais_csv(source) -> list[dict]   # NOAA MarineCadastre 열(MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, VesselName, Length ...)
                                           # 또는 최소 열(mmsi, timestamp, lat, lon, sog, cog, heading, name)
def latlon_to_enu(lat, lon, lat0, lon0) -> tuple[np.ndarray, np.ndarray]
def enu_to_latlon(x, y, lat0, lon0) -> tuple[np.ndarray, np.ndarray]
def build_tracks(rows, lat0, lon0, t_start, duration, dt, max_gap=180.0, extrap=EXTRAP_S) -> list[dict]
    # 각 dict: id, mmsi, name, length, x, y, hdg, cog, sog, valid (길이 n+1 numpy 배열). hdg는 화면의 선체 방향, 이동 방향은 cog
def load_sample(name="busan_approach") -> dict   # {"origin": (lat0, lon0), "t_start": epoch_s, "rows": [...]} 패키지 샘플
```

### sim.py (통합 담당)

```python
def run_batch(scenario, spoof_type, rates, seed_idx, detector_on, noise, threshold=None,
              avoidance=False, record=False) -> dict
    # 실행별 배열: alarm_t, exceed_t, collision_t, collision_target(int, -1), min_range, min_range_t,
    #              min_range_target(int), max_xte, colreg_violations(int), first_violation_t, avoid_active_s
    # record=True면 "frames"(스텝별 배열)와 "events"(실행별 Event 목록)도
def simulate(scenario="headon", spoof_type="drift", rate=1.5, seed=3, threshold=None, avoidance=True) -> dict  # v2 로그
def make_noise(seeds, n_steps) -> dict
SCENARIOS: dict   # scenarios.py에서 정의, 각 시나리오는 targets(합성) 또는 ais(샘플 이름)를 가진다
```

## 5. 브라우저 모듈

```js
// src/log.js (웹 v2)
export function normalizeLog(json) -> Log          // v1/v2 JSON → v2 내부 모델. 검증 실패 시 Error(한국어 메시지)
export function summarize(frames, thresholds) -> Summary

// src/logfmt.js (로그·WebSocket)
export function toJson(log) -> string
export function toNdjson(log) -> string
export function parseNdjson(text) -> object         // v2 JSON 객체(normalizeLog에 넣을 수 있는 모양)
export function toCsv(log, runKey) -> string        // 프레임당 한 줄, 타선은 tgt_<id>_x 같은 열
export function curveToCsv(curve) -> string

// src/live.js (로그·WebSocket)
export class LiveClient {
  constructor(url, { onStatus, onMeta, onStep, onEvent, onEnd, onError })
  connect() -> Promise<void>   // 연결만 한다. 서버(중계 전용)에 보내는 요청은 없다
  close()
}
export class LiveLogBuilder {   // 메시지를 받아 v2 로그 객체를 점점 키운다
  push(message) -> void
  get log()                    // 지금까지의 v2 로그(frames 진행 중)
  get done()
}

// src/export.js (로그·WebSocket)
export function downloadText(filename, text, mime) -> boolean   // 막힌 환경이면 false
export async function copyText(text) -> boolean
```

웹 v2는 `logfmt.js`, `live.js`, `export.js`를 **동적 import**(`await import('./logfmt.js')`)로만 불러온다. 그래야 그 파일들이 아직 없을 때도 나머지 화면이 동작한다.

엔진 호출(`src/engine.js`, 통합 담당): `engine.call('simulate', { scenario, spoof_type, rate, seed, threshold, avoidance })`, `engine.call('sweep', { scenario, seeds })`.
세 계층 전환 1단계부터 같은 호출이 api로 간다: `simulate` → `POST /api/simulate`, `sweep` → `POST /api/curve`. 인자와 응답 모양은 그대로이고 화면 코드는 바꾸지 않는다.
`createEngine`의 `ready`는 `GET /api/health`가 성공하면 풀린다. `POST /api/curve`가 `202`(작업)를 돌려주면 `call`은 작업이 끝날 때까지 기다렸다가 결과를 돌려준다.

미리 계산한 데이터 경로: `data/replay/{scenario}-{spoof}.json`(회피 켬, 기본), `data/replay/{scenario}-{spoof}-noavoid.json`, `data/curve/{scenario}.json`. 파일이 없으면 화면은 오류 문구를 보여 주고 멈추지 않는다.
api가 응답하지 않을 때 화면은 이 데이터로 돌아간다(정적 대체 경로).

## 6. 화면 요소 ID

웹 자동화 테스트가 기대는 기존 ID는 유지한다: `engineBadge`, `engineText`, `sourceBadge`, `logFile`, `backToSynthetic`, `loadError`, `sc-headon`, `sc-crossing`, `sc-overtaking`, `sp-drift`, `sp-jump`, `sp-none`, `rate`, `rateOut`, `reseed`, `seedOut`, `vw-oblique`, `vw-top`, `vw-follow`, `summaryCaption`, `summaryBody`, `panel-off`, `panel-on`, `status-off`, `status-on`, `view-off`, `view-on`, `hud-off`, `hud-on`, `ch-res-off`, `ch-rng-off`, `ch-res-on`, `ch-rng-on`, `curveFacts`, `curveCaption`, `cv-detect`, `cv-risk`, `seedCount`, `curveStatus`, `curveTable`, `play`, `rewind`, `clock`, `scrub`, `speed`.

새로 추가하는 ID(웹 v2): `sc-multi`(AIS 다중 선박 시나리오), `avoidToggle`, `eventLog-off`, `eventLog-on`, `exportMenu`, `exportJson`, `exportNdjson`, `exportCsv`, `exportCurveCsv`, `liveUrl`, `liveConnect`, `liveStatus`, `jumpCollision-off`, `jumpCollision-on`.

해도 환경(v2.2)에서 더한 ID: `sc-reef`(암초 유도 시나리오), `wind-off`·`wind-on`(바람 표시), `windArrow-off`·`windArrow-on`, `windText-off`·`windText-on`.
`jumpCollision-*` 단추는 충돌 또는 좌초 중 이른 사고로 이동하고, 글자도 "충돌/좌초 20초 전부터 보기"로 바뀐다.

## 7. 시나리오 이름

`headon`, `crossing`, `overtaking`(기존, 타선 1척) + `multi`(AIS 샘플 `busan_approach` 기반, 타선 4~6척).
자선 항로와 시간은 기존과 같다: (0, -1800) → (0, 2600), 6 m/s, 540 s, dt 1 s.
실제 해역은 시나리오의 `duration`까지 돌고, 참 위치가 항로 끝 수직선을 지나면 그 실행의 평가가 끝나고 배가 멈춘다. 두 실행이 끝나면(한쪽이라도 도착) 로그도 맺으므로 `meta.duration`이 시나리오 값보다 짧을 수 있다.
`multi`에서 위조 공격은 가장 위험한 타선(id는 시나리오에 지정) 쪽으로 자선을 끌어간다.
`reef`(v2.2): 정박선 한 척(멀리, 정지)과 해도의 암초 R1. 위조는 자선을 암초 쪽으로 끌어가 좌초시키는 것이 목표다(`spoof.hazardId`).

## 8. v2.1 변경 (탐지기 1~2주 차, 2026-10-28)

설계 근거는 [detector-design.md](detector-design.md). 기존 키는 그대로 두고 아래만 더했다.

- `meta.profile`: `"fixed"`(시연용 고정 교란) | `"random"`(평가용 무작위 교란: 조류·변화 구간·GPS 튐·센서 오차·위조 시작과 방향을 시드마다 뽑음)
- `meta.detector`: `{ "type": "fused" | "rule" | "cusum", "label", "gain", "holdSteps", "ruleThreshold", "cusumH", "delta", "tauSlow", "falseAlarmBudget" }`
  `meta.thresholds.residual`은 ON 실행의 규칙 임계값(보정값)이다.
- `meta.natural`: 무작위 프로필에서는 `"조류 변화"`와 `"GPS 튐"` 구간이 여러 개 올 수 있다.
- 프레임 `det`: `{ "residual", "score", "parts": { "rule", "cusum" }, "alarm", "nav" }`.
  `residual`은 규칙 탐지기가 보는 잔차(m)다. 2026-12-10부터 GPS − 예측에서 기준 조류의 몫(기준 조류 × dt ÷ 이득)을 뺀 값이다
  ([detector-design.md §11](detector-design.md)). 그 전 로그의 `residual`은 뺄셈 없는 GPS − 예측이라, 강한 조류에서 더 크다.
  `score`는 1이 경보 기준인 정규화 점수(규칙: 잔차 ÷ 임계값, CUSUM: 누적값 ÷ h, 결합: 둘 중 큰 값). 예전 로그는 뷰어가 `residual ÷ thresholds.residual`로 계산한다.
- 엔진 호출: `engine.call('simulate', { ..., detector })`. 미리 계산한 데이터는 `fused`만 있다.
- 탐지기 보정값: `python/spoofguard/detector_params.json`(`python -m spoofguard calibrate`가 만든다). 브라우저 워커도 이 파일을 읽는다.

탐지 한계 곡선(`sweep.limit_curve`, `data/curve/*.json`) 형식이 "임계값별"에서 "탐지기 변형별"로 바뀌었다. 뷰어와 `curveToCsv`는 두 형식을 다 읽는다.

```jsonc
{
  "meta": { "scenario", "scenarioLabel", "spoofType": "drift", "profile": "random", "spoofStart": null,
            "seeds": 40, "seed0": 1001, "rates": [...],
            "variants": [ { "id": "legacy" | "rule" | "cusum" | "fused", "label", "detector", "threshold", "h" } ],
            "baseVariant": "fused", "budget": 0.05, "targetDetect": 0.9, "holdSteps": 5, "danger": 200,
            "avoidance": true, "runs": 6900 },
  "falseAlarm": [V], "falseAlarmCi": [[lo, hi] × V],
  "detect": [V][R], "delayMedian": [V][R], "collisionOn": [V][R], "nearOn": [V][R],
  "collisionOff": [R], "nearOff": [R], "minRate": [V]
}
```

곡선 CSV에는 마지막 열 `variant`가 붙는다(예전 곡선이면 빈칸).

## 9. v2.2 변경 (선박 운동·해도 환경, 2026-10-28)

새 모듈: `python/spoofguard/dynamics.py`(자선 운동), `python/spoofguard/environment.py`(가상 해도·조류·바람). 브라우저 워커도 두 파일을 읽는다.
기존 키는 그대로 두고 아래만 더했다. 해도가 없는 예전 로그도 뷰어는 그대로 읽는다(해도·바람 표시와 좌초 행만 비어 있음).

- 자선 운동: Nomoto 1차 선회(`T·r' + r = K·δ`), 타각 ±35°·초당 2.3° 제한, PD 자동조타기, 전진 속력 지연(선회·맞바람 손실), 바람 압류.
  추측항법은 대수 속력과 자이로 침로만 알아서 압류와 조류만큼 어긋난다.
- 환경: 육지(서쪽 해안, 동쪽 섬), 암초 3곳, 침몰선, 양식장, IALA B 부표, 수로 방향 창조류 + 소용돌이, 바람(평균 + OU 돌풍).
  흘수(3 m)보다 얕거나 장애물 안이면 좌초. 좌초하면 4 s 시간상수로 멈추고 그 뒤 프레임은 `after: true`.
- 위험물 회피(회피 켬일 때): 믿는 위치(스푸핑에 속을 수 있음) 기준 250 m 앞, 180 m 여유로 우현 먼저 15~60° 돌린다.

```jsonc
"meta": {
  "ship": { "length": 40, "draft": 3, "K": 0.12, "T": 13, "rudder_max": 35, "rudder_rate": 2.3, "u_cmd": 6 },
  "environment": {
    "name": "가상 항만 접근 수로", "draft": 3, "area": [xmin, xmax, ymin, ymax],
    "land": [ { "id": "L1", "name", "polygon": [[x, y], ...] } ],
    "reefs": [ { "id": "R1", "name", "x", "y", "r", "top", "dangerR" } ],      // top: 꼭대기 수심(m)
    "obstacles": [ { "id": "W1", "type": "wreck", "name", "x", "y", "r", "hdg", "depth" },
                   { "id": "F1", "type": "farm", "name", "polygon": [...] } ],
    "buoys": [ { "id": "G1", "type": "port" | "starboard" | "isolated" | "cardinal_e" | "special", "name", "x", "y" } ],
    "hazards": [ { "id", "name", "kind": "land" | "reef" | "wreck" | "farm" } ],   // hazardId가 가리키는 목록
    "depthGrid": { "x0", "y0", "dx": 50, "nx", "ny", "values": [ny × nx, 육지는 음수] },
    "currentGrid": [ { "x", "y", "u", "v" } ],                                   // 300 m 간격, 물 위 칸만
    "wind": { "speed": 9, "from": 300, "gust": 1.5 }
  },
  "spoof": { ..., "hazardId": "R1" | null }
}
```

프레임에 더한 값:

```jsonc
"own": { ..., "rudder": -3.2, "rot": 0.4 },                 // 타각(°, 우현 +), 선회율(°/s)
"avoid": { ..., "hazardId": "R1" | null },                  // 위험물 회피 중이면 그 id(active는 타선 회피만)
"env": { "cur": [u, v], "wind": [u, v],                     // 흘러/불어 가는 쪽 속도 벡터(m/s)
         "depth": 18.6, "hazardDist": 93, "hazardId": "R1" } // 자선 위치 수심, 가장 가까운 위험물까지 거리(m, 안쪽이면 음수)
```

요약(`events`)에 더한 키: `groundingT`, `groundingHazardId`, `minHazardDist`, `minHazardT`, `minHazardId`, `arrivalT`(항로 끝에 닿은 시각, 없으면 null).
`avoidActiveS`는 타선 회피와 위험물 회피 시간을 합친 값이다.

사건(`eventLog`):

```jsonc
{ "t": 460, "type": "grounding", "hazardId": "R1", "x": 287, "y": 1174, "depth": 2.3, "sog": 6.5 }
{ "t": 300, "type": "hazard_avoid_start", "hazardId": "R1", "cmdHdg": 25 }
{ "t": 330, "type": "hazard_avoid_end", "hazardId": "R1" }
```

가상 공격자(docs/attacks.md):
- `meta.spoof.type`: `drift` | `jump` | `accel` | `sine` | `stealth` | `jam` | `jam_spoof` | `ais_ghost` | `none`.
  더한 키: `usesRate`(위조 속도를 쓰는지), `gps`(GPS 위치를 옮기는지), `jam: {t0, t1}`(재밍 구간), `ghostId`, `period`, `stealthScore`.
- `meta.sensorSpoof`(2026-12-24): 자이로와 속력계 위조 설정. 켰을 때만 있다. 모양은 [attacks.md §2](attacks.md)의 `sensor_spoof`와 같고, 비워 둔 `start`는 실제 시작 시각으로 채운다.
- 프레임 `gps.valid: false`: 재밍으로 끊긴 스텝. 좌표는 그때의 추측항법 추정이다. 끊기지 않았으면 키가 없다.
- `meta.targets[]`의 `fake: true`: 유령 선박(AIS 위조). 회피는 보지만 충돌·근접·COLREG 판정에서는 뺀다.
- 사건: `{"type": "gps_lost"}`, `{"type": "gps_reacquired"}`, `{"type": "ais_ghost", "targetId": "GHOST"}`,
  재획득 검사로 난 경보는 `{"type": "alarm", "reason": "reacq"}`.

탐지 한계 곡선: `nearOn`·`nearOff`에 좌초도 넣고(타선 200 m 이내 또는 좌초), `groundingOn` [V][R]과 `groundingOff` [R]을 더했다.
엔진 호출과 미리 계산한 데이터 경로는 그대로이고 `reef` 시나리오가 늘었다(`data/replay/reef-*.json`, `data/curve/reef.json`).

## 10. v3 변경 (세 계층, 2026-11-18, 제안)

설계: [design-3tier.md](design-3tier.md). 로그 스키마는 `spoofguard.log/2` 그대로이고 아래만 바뀐다.

- **계산 위치**: 가상 시나리오와 한계 곡선은 api, 실험·탐지기 비교·공격 평가·ML 학습·보정은 worker가 한다.
  브라우저 워커(`src/py-worker.js`)와 Pyodide는 2026-11-18에 없앴다. §8, §9의 "브라우저 워커도 이 파일을 읽는다"는 이제 "api·worker가 DB에 버전으로 등록해 쓴다"로 읽는다.
- **HTTP API**: 경로와 요청·응답은 design-3tier.md §4. 오류는 `{ "error": { "code", "message" } }`이고 `message`는 화면에 그대로 보여 줄 한국어다.
- **작업 상태 값**: `queued`, `running`, `done`, `failed`, `cancelled` 다섯 개.
- **WebSocket**: `/ws`(실시간 중계, 그대로), `/ws/jobs/{id}`(작업 진행률, §3). 둘 다 서버 → 클라이언트 단방향.
- **사용자 구분**: Portal이 넘기는 `X-Portal-User`(subject)와 `X-Portal-Proof`로 사람을 가른다. api는 두 헤더가 없거나 proof가 틀리면 거절한다(design-3tier.md §8).
- **DB 테이블 이름**: `jobs`, `experiments`, `runs`, `condition_stats`, `param_sets`, `models`, `datasets`, `sim_cache`.
  `runs`와 `condition_stats`의 열 이름은 `experiments.RUN_COLUMNS`, `SUMMARY_COLUMNS`와 같게 둔다. 열 이름을 바꾸려면 CSV와 DB를 함께 바꾼다.
- **탐지기 매개변수와 ML 모델**: `detector_params.json`, `ml_model.json`은 저장소의 기본값으로 남는다. 서버는 DB의 `param_sets`와 사용 중인 `models` 행을 쓴다.
  어떤 버전으로 계산했는지는 로그에 넣지 않고 `GET /api/meta`와 `experiments` 행에서 본다.
- **Python 버전**: 머리말 참고. Pyodide를 없애서 numpy 1.26 호환 제약이 풀렸다.

