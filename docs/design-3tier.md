# SpoofGuard Sim 세 계층 설계 (frontend · backend · DB)

상태: **구현, 서버에 배포**(엔진은 2026-11-24에 kiri에서 GVX Desktop으로 옮김) (2026-11-18 작성·구현). 정적 프런트엔드와 브라우저 안 Python(Pyodide)으로 된 구조를 frontend, backend, DB 세 계층으로 바꾼 설계다.
구현하면서 이 문서와 달라진 것은 [12장](#12-구현-기록-2026-11-18)에 모았다. 1장의 "지금 구조"는 바꾸기 전 구조다.
로그 스키마 v2와 NDJSON 메시지는 [design-v2.md](design-v2.md)를 그대로 따르고, 배포 방식은 [deploy.md](deploy.md)를 바탕으로 한다.
이 문서의 API 모양, 테이블 이름, 작업 상태 값을 바꾸려면 팀과 먼저 맞춘다.

## 1. 배경과 목표

### 지금 구조

| 무엇 | 어디서 | 비고 |
|---|---|---|
| 시뮬레이션 1회(`simulate`), 한계 곡선(`limit_curve`) | 브라우저 Web Worker 안 Pyodide (`src/py-worker.js`) | Pyodide·numpy를 jsDelivr에서 받는다. 부팅을 최대 90 s 기다린다 |
| 엔진을 못 쓸 때 | 미리 계산한 `data/replay`(49개, 55 MB), `data/curve` | `python -m spoofguard precompute`로 만든다 |
| 실험·탐지기 비교·공격 평가·ML 학습·보정 | 명령줄 (`experiment`, `compare`, `attacks`, `ml`, `calibrate`) | 결과를 `results/`에 CSV·JSON·`report.md`로 쓴다. 화면에서는 부를 수 없다 |
| 실시간 중계 | `server.py` (compose `relay` 프로필) | NDJSON 파일을 `/ws`로 흘려보내기만 한다 |
| 저장 | 없음 | 결과는 파일로만 남는다. 실행 이력, 재현 정보, 모델 버전을 한곳에서 볼 수 없다 |

### 바꾸는 이유

- 수백 시드 평가, 탐지기 비교, 학습을 화면에서 요청하고 진행 상황과 결과를 볼 수 있어야 한다.
- 시드별 실행 결과를 쌓아 두어야 새 탐지기를 넣었을 때 같은 시드로 다시 짝 비교할 수 있다. 집계값만으로는 McNemar 검정을 다시 할 수 없다.
- 결과마다 어떤 코드, 어떤 탐지기 매개변수, 어떤 모델로 냈는지 남겨 재현할 수 있어야 한다.
- 브라우저 쪽의 Pyodide 부팅 대기와 CDN 의존을 없앤다.

### 목표

1. 시뮬레이션과 ML 계산을 backend로 옮긴다. 시뮬레이터 코드(`python/spoofguard`)는 고치지 않고 감싸서 쓴다.
2. 짧은 계산은 요청-응답으로, 긴 계산은 작업 큐로 처리한다.
3. 실행 결과와 재현 정보를 PostgreSQL에 쌓고, 통계는 거기서 계산한다.
4. 화면 코드는 계산을 부르는 창구(`src/engine.js`)만 바꾸고 나머지는 그대로 둔다.

### 하지 않는 것

- 시뮬레이터, 탐지기, 회피 알고리즘 변경
- 로그 스키마 v2(`spoofguard.log/2`) 변경
- 범위 확장. GPS 위치 조작만 다루고, AIS는 주변 선박 움직임 데이터로만 쓰며, 레이더는 제외한다. 이것은 세 계층 전환 작업의 범위다. 연구 범위에는 2026-12-24에 레이더, 수심, 다중 선박 협력을 넣었다.
- 자체 회원 가입과 로그인. 접근 통제는 지금처럼 Portal 서명 링크가 맡는다.

## 2. 시스템 아키텍처

```mermaid
flowchart TB
    user(["사용자 브라우저<br/>Three.js 뷰어 · 차트"])
    prelay["Portal 릴레이<br/><릴레이 도메인>"]
    ext["브라우저 밖 프로그램<br/>NDJSON 기록 (선택)"]

    subgraph host["Mac Studio · Docker"]
        direction TB
        subgraph net_edge["edge 네트워크"]
            direction LR
            portal["portal<br/>서명 링크 관문 · TLS 종료"]
            fe["frontend<br/>nginx: 정적 파일, /api · /ws 프록시"]
        end
        subgraph net_back["backend-net (internal)"]
            api["api<br/>FastAPI: 짧은 계산 · 작업 접수 · 통계 · WebSocket"]
            worker["worker × N<br/>experiment · compare · attacks · ml · calibrate"]
            db[("PostgreSQL<br/>재현 정보 · 실행 결과 · 작업 · 모델")]
            store[("store 볼륨<br/>프레임 gz · 데이터셋 npz · 보고서")]
        end
    end

    user -->|HTTPS| prelay
    prelay -->|"SNI만 보고 넘김"| portal
    portal --> fe
    fe -->|"/api, /ws"| api
    api -->|"SQL, LISTEN"| db
    worker -->|"SQL, NOTIFY"| db
    api --- store
    worker --- store
    ext -.->|"relay/run.ndjson"| api
```

| 구성 요소 | 하는 일 | 기술 | 네트워크·포트 |
|---|---|---|---|
| portal | 서명 링크 확인, TLS 종료. 지금과 같다 | `ghcr.io/gosuda/portal-tunnel:2.8.0`(2026-12-01까지 2.7.0) | edge. 호스트 포트 없음 |
| frontend | 정적 파일(`index.html`, `src/`), `/api`·`/ws`를 api로 넘김 | nginx | edge + backend-net. Portal 구성에서는 호스트 포트 없음 |
| api | 입력 검증, 짧은 계산, 캐시, 작업 접수, 통계 조회, WebSocket(진행률, 실시간 중계) | Python 3.12, FastAPI, uvicorn, psycopg 3 | backend-net만. 포트 publish 없음 |
| worker | 작업 큐에서 긴 계산을 꺼내 돌리고 결과를 DB와 store에 씀 | api와 같은 이미지, 다른 명령 | backend-net만 |
| db | 재현 정보, 실행 결과, 작업, 모델, 통계 캐시 | PostgreSQL 16 | backend-net만. 포트 publish 없음 |
| store | 행으로 풀기에 큰 파일: 프레임 로그(gzip), ML 데이터셋(npz), 실험 보고서 | Docker named volume | api와 worker가 함께 붙임 |

`backend-net`은 지금처럼 `internal: true`로 둔다. api, worker, db는 바깥으로 나가는 길도 없고, 호스트에서 들어오는 길도 없다.
바깥에서 닿는 길은 Portal → frontend → api 하나뿐이므로 Portal 관문을 돌아갈 수 없다.

## 3. 구성 요소

### 3.1 frontend

- nginx 설정에 `location /api/`를 더해 `http://api:8000`으로 넘긴다. `/ws`는 backend 대신 api로 넘긴다.
- `src/engine.js`의 `createEngine`이 같은 모양(`ready`, `call(kind, params)`)을 유지하되 내부를 Web Worker 대신 `fetch('/api/…')`로 바꾼다.
  `main.js`의 `engine.call('simulate', …)`, `engine.call('sweep', …)` 호출은 그대로 둔다.
- `config.json`에 `apiUrl`(기본 `/api`)을 더한다. 값이 없거나 api가 응답하지 않으면 지금처럼 미리 계산한 데이터(`data/replay`, `data/curve`)로 돌아간다.
  Pyodide를 없앤 뒤에도 이 정적 대체 경로는 남긴다. Claude 아티팩트 화면은 지금도 Pyodide 없이 이 데이터만 쓰므로 그대로 동작한다.
- **Pyodide 제거**(2026-11-18 결정): 브라우저는 Python을 돌리지 않는다. 1~5단계 동안은 api가 안 될 때를 대비해 Pyodide 워커를 남겨 두고, 6단계에서 지운다.
  지우는 것: `src/py-worker.js`, `src/wasmcheck*`, `engine.js`의 워커 경로, nginx의 `.py`·`.csv` 위치, frontend 이미지에 복사하던 `python/spoofguard/` 파일, jsDelivr CDN 의존.
  그러면 시뮬레이터 Python 원본과 AIS 샘플이 더는 브라우저로 나가지 않는다([deploy.md](deploy.md) "한계"의 원본 노출 항목이 줄어든다).
- 새 화면: 작업 목록(상태·진행률), 실험별 통계(세 조건 비교, 탐지기 비교), 모델 목록.

### 3.2 api

`python/spoofguard/api/` 패키지로 만들고 `python -m spoofguard api`로 띄운다. 시뮬레이터 핵심은 이 패키지에 의존하지 않는다.

- **짧은 계산**: `simulate`, 시드 수가 상한 이하인 `limit_curve`. 먼저 `sim_cache`를 보고, 없으면 계산해 저장한다.
  이벤트 루프를 막지 않도록 프로세스 풀(`ProcessPoolExecutor`, 크기 2)에서 돌린다.
- **작업 접수**: 입력을 검증하고 한도를 확인한 뒤 `jobs`에 `queued`로 넣는다. 같은 캐시 키의 끝난 작업이 있으면 그 결과를 돌려준다.
- **통계 조회**: 실험이 끝날 때 worker가 써 둔 `condition_stats`를 읽고, 짝 비교는 `runs`에서 계산한다.
- **WebSocket**: `/ws`는 지금의 실시간 중계(`server.py`의 `--follow`)를 그대로 옮긴다. 작업 진행률은 `/ws/jobs/{id}`로 따로 보낸다.
  두 경로 모두 지금처럼 서버 → 클라이언트 단방향이다.
  `/ws/realtime`은 한 척의 센서 값을 받아 탐지 결과를 돌려주는 양방향 연결이다.
- **진행률 전달**: PostgreSQL `LISTEN job_progress`로 worker의 알림을 받아 WebSocket으로 넘긴다. Redis 같은 별도 브로커를 두지 않는다.

### 3.3 worker

`python -m spoofguard worker`로 띄운다. 이미지는 api와 같다.

- `jobs`에서 `SELECT … FOR UPDATE SKIP LOCKED`로 하나를 집어 `running`으로 바꾸고 돌린다. worker 여러 개가 같은 작업을 집지 않는다.
- 작업 종류는 지금 명령줄 하위 명령에 대응한다.

  | kind | 부르는 함수 | 결과 |
  |---|---|---|
  | `experiment` | `experiments.run_experiment` | `experiments`, `runs`, `condition_stats`, store의 `report.md` |
  | `compare` | `compare` 모듈 | 탐지기별 `runs`, 짝 비교 결과 |
  | `attacks` | `attacks` 모듈 | 공격 카탈로그 평가 |
  | `curve` | `sweep.limit_curve` (시드 수가 동기 상한을 넘을 때) | `sim_cache` |
  | `ml_dataset` | `ml dataset` | store의 npz, `datasets` 행 |
  | `ml_train` | `ml train` | `models` 행 (교차 검증 지표 포함) |
  | `calibrate` | `calibrate` | `param_sets` 행 |
  | `precompute` | `precompute` | 고정 리플레이(시연용) |

- 진행률은 `experiments._Progress`에 콜백을 꽂아 받는다. 지금 표준 오류로 찍는 `[done/total]`을 `jobs.progress`에 쓰고 `NOTIFY job_progress`를 보낸다.
- 10 s마다 `heartbeat_at`을 갱신한다. 120 s 넘게 갱신이 없는 `running` 작업은 다른 worker가 `queued`로 되돌린다(처음 포함 3번까지, 그 뒤 `failed`).
- 취소 요청이 오면 `cancel_requested`를 보고 다음 진행률 갱신 때 멈춘다.
- 컨테이너 수는 서버 실행 환경(11장 1항)의 CPU 수에 맞춘다. 지금은 kiri VM 8 CPU에 api 1(계산 프로세스 2), db 1, worker 2(`SPOOFGUARD_WORKERS`)다.

### 3.4 db

PostgreSQL 16. 데이터는 named volume(`spoofguard_pg`)에 둔다. 지금 서버의 colima는 바인드 마운트가 sshfs라서 DB 파일을 호스트 폴더에 두지 않는다.
스키마는 `python/spoofguard/api/migrations/NNN_*.sql` 파일로 관리하고 api와 worker가 뜰 때 적용한다(advisory lock으로 한 번만). 테이블이 적어서 ORM 없이 psycopg 3와 SQL로 쓴다.

### 3.5 store

named volume(`spoofguard_store`)을 `/store`에 붙인다. 볼륨 하나를 실행 중인 컨테이너 하나만 붙일 수 있는 엔진(GVX Desktop의
Sandbox Engine)에서는 api와 worker가 함께 붙일 수 없어서, `.env`의 `SPOOFGUARD_STORE_SOURCE=./store`로 호스트 폴더를 대신 붙인다.
서버가 그렇게 돈다. `.env`와 `store/`는 git과 rsync에 넣지 않는다.

```
/store/frames/<cache_key>.json.gz     # simulate 결과(로그 v2) 또는 고정 리플레이
/store/datasets/<id>.npz              # ML 학습 데이터셋
/store/reports/<experiment_id>/       # report.md, summary.csv 등 지금 results/와 같은 파일
```

## 4. API 계약

모든 응답은 JSON이다. 오류는 `{ "error": { "code": "...", "message": "..." } }` 모양이고, `message`는 한국어로 화면에 그대로 보여 줄 수 있게 쓴다.

| 메서드·경로 | 처리 | 설명 |
|---|---|---|
| `GET /api/health` | 즉시 | DB 연결, 대기 작업 수 |
| `GET /api/meta` | 즉시 | 시나리오·위조 종류·탐지기 종류 목록, 코드 버전, 사용 중인 모델과 탐지기 매개변수 |
| `POST /api/simulate` | 동기, 캐시 | 본문은 `simulate()`의 인자. 응답은 지금 `simulate_json`과 같은 로그 v2 |
| `POST /api/curve` | 동기, 캐시 | 본문은 `limit_curve()`의 인자. 시드가 동기 상한을 넘으면 `202`와 `jobId` |
| `POST /api/jobs` | 작업 | `{ "kind": "experiment", "params": {...} }` → `202 { "jobId": "..." }`. `params`는 지금 실험 설정 JSON과 같다 |
| `GET /api/jobs` | 즉시 | 최근 작업 목록 |
| `GET /api/jobs/{id}` | 즉시 | 상태, 진행률, 메시지, 오류, 결과 위치. WebSocket을 못 쓰는 환경은 이것을 2 s마다 부른다 |
| `POST /api/jobs/{id}/cancel` | 즉시 | 대기 중이면 바로 취소, 실행 중이면 취소 요청 |
| `GET /api/experiments` | 즉시 | 실험 목록과 재현 정보 |
| `GET /api/experiments/{id}/runs` | 즉시 | 실행 결과 행. `?format=csv`면 지금 `runs.csv`와 같은 열 |
| `GET /api/experiments/{id}/stats` | 즉시 | 조건별 비율과 95% 신뢰구간(`summary.csv`와 같은 열) |
| `GET /api/experiments/{id}/conditions` | 즉시 | 세 조건 비교: 위조의 영향과 탐지기의 방어 효과 (5장) |
| `GET /api/compare?a=..&b=..` | 즉시 | 두 탐지기의 같은 시드 짝 비교(McNemar, Holm 보정) |
| `GET /api/runs/{id}/log` | 즉시 또는 재계산 | 그 실행의 로그 v2. 프레임 파일이 없으면 같은 입력으로 다시 계산한다 |
| `GET /api/models` | 즉시 | 모델 버전, 학습 데이터, 지표 |
| `POST /api/models/{id}/activate` | 즉시 | 이후 계산에 쓸 ML 모델을 바꾼다 |
| `WS /ws` | 스트림 | 실시간 중계. 메시지는 design-v2 §3과 같다 |
| `WS /ws/realtime` | 샘플마다 응답 | 한 척의 GPS, 자이로, 속력계 측정값으로 위치를 추정하고 위조를 탐지한다 |
| `WS /ws/jobs/{id}` | 스트림 | `{ "type": "job", "id", "status", "progress", "message" }`, 끝나면 `{ "type": "job", "status": "done", "result": {...} }` |

작업 상태 값은 `queued`, `running`, `done`, `failed`, `cancelled` 다섯 개다.

### 실시간 탐지 입력 (`WS /ws/realtime`)

연결 하나가 한 척을 맡는다. JSON 텍스트 한 건에 샘플 하나를 보내면 받은 순서대로 처리해 한 건씩 답한다.
서버는 연결을 수락하기 직전에 DB에서 활성 보정값을 한 번 읽어 결합 탐지기(`fused`)를 만든다.
다른 서버에서 보정값을 바꿔도 새 연결은 5초 캐시가 만료되기를 기다리지 않는다. 기존 연결은 처음 읽은 값을 유지하며 샘플마다 DB를 조회하지 않는다.
같은 사용자의 다른 연결과 상태를 공유하지 않는다. 연결을 닫으면 상태를 버리고, 다시 열면 처음부터 시작한다.
샘플과 결과는 DB나 계산 캐시에 남기지 않는다. Python에서는 `spoofguard.realtime.RealtimeSession()`의 `update(샘플)`을 순서대로 부른다.

| 입력 | 단위와 범위 |
|---|---|
| `t` | 필수. 초 단위 시각(소수 허용, 0 이상 10,000,000,000 이하). 직전 정상 입력보다 커야 한다 |
| `gps` | `{"x":0,"y":0}` 형태의 동쪽, 북쪽 거리(m, 각각 절댓값 10,000,000 이하) 또는 `{"lat":35.05,"lon":129.1}` 형태의 위도(-90도에서 90도), 경도(-180도에서 180도) |
| `gyro` | 북쪽에서 시계 방향으로 잰 자이로 방향(도). 0도와 360도 부근의 잡음을 그대로 받도록 -720도에서 720도까지 허용한다 |
| `speed` | 속력계가 잰 물에 대한 속력(0 이상 100 m/s 이하). 0 m/s도 유효한 측정값이다 |

위경도는 첫 GPS를 원점으로 삼아 `ais.latlon_to_enu`로 바꾼다. 한 연결에서 좌표 형식을 바꿀 수 없다.
장거리 항해에서 생기는 투영 오차는 보정하지 않는다. 속도는 시뮬레이터와 같이 방향의 사인에 속력을 곱한 동쪽 성분과 코사인에 속력을 곱한 북쪽 성분으로 만든다.

#### 시각과 결측 처리

- `t` 외의 값은 빠지면 생략하거나 `null`로 보낸다. GPS가 끊기면 `gps` 전체를 비운다. 좌표 한쪽만 보내면 오류다.
- 첫 GPS가 오기 전에는 탐지기를 진행하지 않는다. 입력 시각과 함께 `steps: 0`, `est: null`, `score: null`, `alarm: false`, `alarmT: null`을 돌려준다.
  이후 GPS가 끊긴 초에는 기존 탐지기가 추측항법으로 이어 간다. 10스텝 이상 끊긴 뒤 처음 잡힌 위치는 기존 재획득 검사를 거친다.
- 방향과 속력은 각각 마지막 측정값을 유지한다. 둘 중 하나라도 받은 적이 없으면 속도 벡터를 0으로 둔다. 결측이 길거나 그 사이 방향이나 속력이 바뀌면 추정 오차와 오경보가 늘 수 있다.
- 첫 GPS 시각부터 1초씩 구간을 나눈다. 각 구간에 처음 온 샘플을 구간 시작 시각에 넣는다. 예를 들어 첫 GPS가 0.1초에 오면 1.3초 입력의 결과 시각은 1.1초다.
  같은 구간에 더 들어오면 방향과 속력만 기억하고 직전 결과를 `steps: 0`으로 돌려준다. 같은 시각이나 더 이른 시각은 거절한다.
- 첫 GPS 시각 `t0`에 정수 초 `n`을 십진수로 더한 뒤 `float`로 바꾼 값과, `float`로 직접 계산한 `t0 + n`을 모두 구간 시작으로 인정한다.
  예를 들어 `0.36 + 1`은 `1.3599999999999999`다. 이 값은 `1.36` 바로 아래의 `float`와 구분할 수 없어 1초 간격 전송을 우선한다.
  중복과 역순은 입력 시각으로 판정하고 응답의 `t`와 `alarmT`는 십진수 계산을 따른다.
- `t += 1`을 반복해 같은 구간에 남아도 직전 정상 입력에 `float`로 1초를 더한 값과 정확히 같으면 한 스텝 진행한다.
  예를 들어 `3.36 + 1`은 `4.359999999999999`다. 직전 입력이 `3.36`이면 경계 직전의 측정과 구분할 수 없어 1초 간격 전송을 우선한다.
  직전 입력이 `3.5`라면 같은 값도 이전 구간에 남긴다.
- 첫 시각이 360 ms라면 매번 `t = (360 + 1000 * n) / 1000`으로 계산해 `0.36`, `1.36`, `2.36` 순으로 보낼 수 있다.
- 메시지가 오지 않는 동안에는 계산하지 않는다. 다음 샘플이 오면 비어 있던 초를 직전 센서 값과 GPS 결측으로 채우고 마지막 스텝에 새 샘플을 넣는다.
  한 번에 300스텝을 넘기면 거절한다. 이때는 중간 시각의 샘플부터 보내거나 연결을 다시 연다.

#### 요청과 응답 예시

먼저 다음 샘플을 보낸다.

```json
{"t":0,"gps":{"x":0,"y":0},"gyro":0,"speed":6}
```

```json
{"t":0,"steps":1,"est":{"x":0,"y":0},"score":0,"alarm":false,"alarmT":null}
```

다음 샘플이 11초에 동쪽으로 100 m 벗어나면 기본 보정값에서 재획득 경보가 난다.

```json
{"t":11,"gps":{"x":100,"y":66}}
```

```json
{"t":11,"steps":11,"est":{"x":0,"y":66},"score":2.909514111143439,"alarm":true,"alarmT":11}
```

`t`는 마지막으로 계산한 시각, `steps`는 이번에 진행한 스텝 수다. `est`는 `Detector.update`가 돌려준 항법 위치(동쪽 x, 북쪽 y, m), `score`는 반올림하지 않은 탐지 점수다.
처음 60스텝은 CUSUM의 준비 구간이다. 규칙과 재획득 검사는 그때도 경보할 수 있다. 경보 뒤에는 점수가 내려가도 `alarm`은 참이고 `alarmT`는 첫 경보 시각(초)으로 유지된다.

#### 오류 예시

위 연결에서 `{"t":11}`을 다시 보내면 다음과 같이 답한다.

```json
{"error":{"code":"invalid","message":"시각 t는 직전 샘플의 시각보다 커야 합니다"}}
```

알 수 없는 키, 잘못된 좌표나 시각, 숫자 대신 보낸 문자열이나 불리언, 범위를 벗어난 값과 유한하지 않은 수도 `invalid`다.
JSON 문법 오류와 바이너리 메시지는 `invalid_json`, UTF-8로 64 KiB를 넘는 텍스트는 `too_large`다.
오류가 난 샘플은 시각과 센서 값, 탐지기 상태에 반영하지 않는다. 같은 연결에서 바로잡아 보낼 수 있다.
단, 서버의 WebSocket 수신 한도(1 MiB)를 넘으면 앱에 도달하기 전에 연결이 닫힐 수 있다.

### 한도

계산이 사용자 브라우저에서 서버로 오므로 첫 단계부터 한도를 둔다. 값은 서버에서 잰 뒤 조정한다.

| 항목 | 처음 값 |
|---|---|
| 요청 본문 | 64 KB |
| `simulate` | 초당 2회 |
| `curve` 동기 처리 | 시드 100개 이하, 넘으면 작업으로 |
| 작업 하나의 실행 수 | 조건 수 × 시드 수 200,000 이하(`full.json` 193,200회가 들어가게. 서버 worker 하나로 265 s) |
| 동시 실행 작업 | 사람당 2개, 대기열 전체 20개 |
| 작업 시간 | 60분, 넘으면 `failed` |

사람 단위 한도는 Portal이 넘겨 주는 `X-Portal-User`(서명 링크의 subject)로 센다. 받는 방법과 검증은 8장 "사용자 구분"을 따른다.

### 캐시 키

```
cache_key = sha256(kind, 정렬한 매개변수 JSON, code_version, detector_params sha256, 사용 중인 모델 sha256)
```

`code_version`은 시뮬레이터 파일 내용(`python/spoofguard/*.py`, 샘플 CSV, 차트 JSON)의 sha256 앞 16자다(`api/versions.py`). 처음에는 git 커밋으로 하려 했으나,
작업 트리가 깨끗하지 않을 때도 같은 코드면 캐시를 쓰고 rsync로 올린 서버에 `.git`이 없어도 되도록 내용 해시로 바꿨다. git 커밋은 화면 표시용(`SPOOFGUARD_GIT_COMMIT`)으로만 남는다.
시뮬레이터는 같은 입력이면 같은 결과를 내므로, 키가 같으면 다시 계산하지 않는다. 코드나 매개변수가 바뀌면 키가 달라져 옛 결과를 쓰지 않는다.
일괄 계산에 쓰지 않는 `realtime.py`는 중계 서버와 마찬가지로 이 해시에서 뺀다.

## 5. 데이터 모델

DB의 중심은 **실행 한 건 = 한 행**인 `runs`다. 통계는 여기서 계산하는 파생값이다.
통계만 저장하면 같은 시드의 짝 정보가 사라져 새 탐지기와의 McNemar 비교를 다시 할 수 없다.

```mermaid
erDiagram
    jobs ||--o| experiments : "만든다"
    experiments ||--o{ runs : "포함한다"
    experiments ||--o{ condition_stats : "요약한다"
    param_sets ||--o{ experiments : "탐지기 매개변수"
    models |o--o{ experiments : "ML 모델"
    datasets ||--o{ models : "학습 데이터"

    jobs {
        uuid id PK
        text kind "experiment, compare, ml_train 등"
        jsonb params
        text params_key "캐시 키"
        text status "queued, running, done, failed, cancelled"
        real progress "0 ~ 1"
        text message
        text subject "X-Portal-User 값, 로컬은 local"
        int attempts
        bool cancel_requested
        timestamptz heartbeat_at
        timestamptz created_at
        timestamptz finished_at
        jsonb result
    }
    experiments {
        bigint id PK
        uuid job_id FK "명령줄로 넣은 실험은 null"
        text name
        jsonb config
        text config_sha256
        text code_version
        bigint detector_params_id FK
        bigint model_id FK
        text report_path
        timestamptz created_at
    }
    runs {
        bigint id PK
        bigint experiment_id FK
        text scenario
        text spoof_type
        real rate
        bool avoidance
        bool detector "탐지기 OFF 또는 ON"
        text detector_type "rule, cusum, fused, ml"
        real threshold
        int seed
        bool collided
        real collision_t
        real min_range
        bool near_miss
        real alarm_t
        bool detected
        bool false_alarm
        real detect_delay
        real max_xte
        int colreg_violations
        real avoid_active_s
        text frames_path "없으면 재계산"
    }
    condition_stats {
        bigint experiment_id FK
        text scenario
        text spoof_type
        real rate
        bool avoidance
        bool detector
        int n
        real collision_rate
        real collision_ci_low
        real collision_ci_high
        real detection_rate
        real false_alarm_rate
        real detect_delay_median
    }
    param_sets {
        bigint id PK
        text sha256 UK
        jsonb body "detector_params.json 내용"
        text source "calibrate 작업 또는 파일"
        timestamptz created_at
    }
    models {
        bigint id PK
        text kind "logistic"
        text sha256 UK
        jsonb weights "ml_model.json 내용"
        real threshold "보정한 경보 기준"
        jsonb metrics "교차 검증 지표"
        bigint dataset_id FK
        text code_version
        bool active
        timestamptz created_at
    }
    datasets {
        bigint id PK
        text kind "ais_sample, chart, ml_dataset"
        text name
        text source
        text license
        bool redistributable
        text path
        text sha256
    }
    sim_cache {
        text cache_key PK
        text kind "simulate, curve"
        jsonb params
        text code_version
        text path "store 안 gzip 파일"
        int bytes
        int hits
        timestamptz last_hit_at
    }
```

### 테이블별 메모

- **runs**: 지금 `experiments.RUN_COLUMNS`를 그대로 옮긴다(그림에는 일부 열만 적었다. `collision_target`, `min_range_t`, `min_range_target`, `first_violation_t`도 같은 이름으로 둔다).
  `(experiment_id, scenario, spoof_type, rate, avoidance, detector, detector_type, threshold, seed)`에 유일 제약을 건다.
- **condition_stats**: 지금 `SUMMARY_COLUMNS`와 같은 열이다(그림에는 일부만). 실험이 끝날 때 worker가 **지금 Python 코드(`wilson_ci` 등)로 계산해 넣는다**.
  SQL로 다시 구현하지 않아야 `summary.csv`, 보고서와 숫자가 정확히 같다.
- **models**: `active = true`인 행은 하나만 있도록 부분 유일 인덱스를 건다.
- **datasets**: `redistributable = false`인 데이터는 배포 DB에 넣지 않는다(8장).
- **sim_cache**: 보관량은 아래 "프레임 보관량"을 따른다.

### 프레임(시계열)을 행으로 풀지 않는 이유

`simulate` 결과 하나가 0.7~2.8 MB다(2026-11-18 측정: 정면·횡단 0.7 MB, 금문교 1.8 MB, 뉴욕항 2.8 MB).
시드 200개에 탐지기 여러 종류와 위조 속도 여러 개를 곱하면 실험 하나에 수천 건, 수 GB가 된다.
그래서 실험 실행은 요약 행만 저장하고, 프레임은 시연용 고정 리플레이와 화면에서 연 실행(`sim_cache`)만 gzip 파일로 둔다. 나머지는 `GET /api/runs/{id}/log`가 같은 입력으로 다시 계산한다.

### 프레임 보관량 (2026-11-18 결정)

gzip(레벨 6)으로 줄이면 원래의 약 11%다. 측정값: 정면·횡단 0.079 MB, 금문교 0.19 MB, 뉴욕항 0.32 MB.

| 대상 | 보관 | 크기 |
|---|---|---|
| 고정 리플레이(`precompute`, 지금 `data/replay` 49개) | 지우지 않는다 | gzip 약 6 MB |
| `sim_cache`(화면에서 연 시뮬레이션과 다시 만든 실행 로그) | 합계 **1 GB** 상한. 넘으면 `last_hit_at`이 오래된 것부터 지운다. 30일 동안 안 열린 것도 지운다 | 1 GB면 3,000~12,000건 |
| 실험 실행의 프레임 | 저장하지 않는다. 열 때 다시 만들어 `sim_cache`에 넣는다 | 0 |
| DB(`runs` 등) | 지우지 않는다 | `runs` 한 행이 인덱스 포함 약 300 B(추정), 100만 행에 약 0.3 GB |
| 실험 보고서(`/store/reports`) | 지우지 않는다 | 실험 하나에 수십 KB |

근거: 팀 몇 명이 화면에서 여는 양을 하루 수십~수백 건으로 잡으면(가정) 1 GB면 몇 주 치가 남는다. 서버 Docker 디스크는 다른 프로젝트와 같이 쓰고(2026-11-18 기준 98 GB 중 54 GB 남음), DB와 store를 합쳐 5 GB를 넘으면 `GET /api/health`가 경고를 낸다.

다시 만들기는 **그 실행을 계산한 `code_version`이 지금 이미지와 같을 때만** 한다. 코드가 바뀐 뒤에는 같은 입력이라도 결과가 달라질 수 있으므로,
`GET /api/runs/{id}/log`는 `409 { "error": { "code": "stale_code" } }`로 "이전 코드로 계산한 실행이라 다시 만들 수 없습니다"를 알린다.
보고서에 넣을 실행은 실험이 끝날 때 `pin: true`로 지정해 프레임을 따로 남긴다(실험당 50건 상한).

## 6. 작업 처리 흐름

```mermaid
sequenceDiagram
    autonumber
    participant B as 브라우저
    participant A as api
    participant D as PostgreSQL
    participant W as worker

    B->>A: POST /api/jobs (kind, params)
    A->>A: 검증, 한도 확인, 캐시 키 계산
    alt 같은 키의 끝난 작업이 있음
        A-->>B: 200 (jobId, status done)
    else 새 작업
        A->>D: INSERT jobs (queued)
        A-->>B: 202 (jobId)
    end
    B->>A: WS /ws/jobs/{id} 연결
    W->>D: SELECT ... FOR UPDATE SKIP LOCKED
    W->>D: UPDATE jobs (running)
    loop 실행 중
        W->>W: spoofguard 계산
        W->>D: UPDATE progress, NOTIFY job_progress
        D-->>A: LISTEN 알림
        A-->>B: job 메시지 (progress)
    end
    W->>D: INSERT experiments, runs, condition_stats
    W->>D: UPDATE jobs (done), NOTIFY
    A-->>B: job 메시지 (done, result)
    B->>A: GET /api/experiments/{id}/conditions
    A->>D: runs, condition_stats 조회
    A-->>B: 세 조건 비교 결과
```

짧은 계산(`POST /api/simulate`)은 이 흐름을 거치지 않는다. api가 `sim_cache`를 보고, 없으면 프로세스 풀에서 계산해 바로 돌려준다.

## 7. 통계

- **조건별 비율**: 충돌, 근접, 탐지, 오경보 비율과 Wilson 95% 신뢰구간. `condition_stats`에서 읽는다.
- **세 조건 비교**: 팀 주제의 핵심 산출물이다. 같은 `(scenario, rate, avoidance, seed)`로 짝을 지어 계산한다.

  | 조건 | runs에서 고르는 행 |
  |---|---|
  | 1. 위조 없음 | `spoof_type = 'none'` |
  | 2. 위조, 탐지기 없음 | `spoof_type <> 'none'`, `detector = false` |
  | 3. 위조, 탐지기 있음 | `spoof_type <> 'none'`, `detector = true` |

  위조의 영향은 2와 1의 차이, 탐지기의 방어 효과는 2와 3의 차이다. 충돌 여부, 최소 접근 거리, 탐지 지연을 각각 비교한다.
- **탐지기 비교**: 같은 시드에서 A만 맞힌 수와 B만 맞힌 수로 McNemar 검정을 하고 Holm으로 보정한다. 지금 `compare.py`의 계산을 그대로 부른다.
- 통계 공식은 Python 한 곳(`experiments.py`, `compare.py`)에만 둔다. api는 그 함수를 부르거나 worker가 저장한 결과를 읽기만 한다.

## 8. 보안과 운영

- **접근 통제**: Portal 관문은 `/api`, `/ws`를 포함한 모든 경로에 걸린다. api는 별도 로그인을 두지 않고 Portal 뒤에서만 닿게 한다.
  (2026-11-19부터 시연용 공개 모드: 관문 없이 `--hide`로 숨기기만 하고, api는 `SPOOFGUARD_PUBLIC_USER`(guest) 하나로 모든 요청을 받는다.
  손님의 `X-Portal-*` 헤더는 믿지 않고 활성화는 막는다. 아래는 서명 링크 모드의 설계다. [deploy.md](deploy.md))
- **사용자 구분** (portal-tunnel v2.7.0 소스로 확인, 2026-11-18):
  - portal 명령에 `--auth-identity-headers`를 더하면, 인증을 통과한 요청에 `X-Portal-User: <subject>`와 `X-Portal-Auth: credential`이 붙어 nginx로 간다. 기본값은 꺼짐이라 지금은 아무것도 오지 않는다.
  - `AUTH_IDENTITY_PROOF` 환경 변수(16자 이상)를 주면 `X-Portal-Proof: <비밀>`도 붙는다. 비밀은 `secrets/portal-identity-proof.txt`에 두고 portal과 api에만 넘긴다. 명령줄 인자로 넘기지 않는다(프로세스 목록에 보인다).
  - 클라이언트가 보낸 `X-Portal-User`, `X-Portal-Auth`, `X-Portal-Proof`는 대소문자나 밑줄 표기와 상관없이 Portal이 지운다. 서명 링크 쿠키(`__Host-portal_access`)와 `X-Portal-Access-Credential`도 nginx까지 오지 않는다.
  - 헤더는 JWT 같은 서명값이 아니라 그냥 문자열이다. 그래서 api는 `X-Portal-Proof`를 상수 시간 비교로 확인하고, `X-Portal-User`가 **없는 요청은 거절한다**.
    클라이언트가 `Connection: X-Portal-User`를 보내면 Portal이 쓰는 Go 표준 리버스 프록시가 그 헤더를 지울 수 있어서, 헤더가 없을 때 익명 공용 한도로 넘기면 한도를 피할 수 있기 때문이다.
  - WebSocket(`/ws`, `/ws/realtime`, `/ws/jobs/{id}`)은 업그레이드 요청에 같은 헤더가 붙는다(코드 구조로 추정, Portal 시험은 없음). 연결할 때 한 번 확인한다.
  - 사람마다 subject를 따로 발급한다([deploy.md](deploy.md) "다른 사람에게 주기"). 지금은 `lee` 하나뿐이라 링크를 받은 사람이 모두 같은 한도를 나눠 쓴다.
  - Portal 없이 로컬에서 띄울 때(`compose.yaml`만, 127.0.0.1)는 api가 `SPOOFGUARD_DEV_USER=local`일 때만 헤더 없이 `local`로 받는다. Portal 구성에서는 이 값을 넣지 않는다.
- **포트**: api, worker, db는 호스트에 포트를 열지 않는다. db는 `backend-net`에만 붙는다.
- **DB 비밀번호**: `secrets/db-password.txt`(권한 600)를 Docker secret으로 넘긴다. `compose.yaml`이나 이미지에 넣지 않는다. 지금 rsync의 `--exclude secrets/`가 그대로 지켜 준다.
- **데이터 라이선스**: DMA 표본(`samples/oresund_*.csv`)과 그 항적은 지금처럼 서버 디스크, 이미지, 배포 DB 어디에도 넣지 않는다.
  그래서 서버의 api는 `oresund` 시나리오를 목록에서 빼고, 요청이 오면 거절한다. `datasets.redistributable`이 거짓인 행은 로컬 DB에만 둔다.
- **컨테이너 권한**: 지금 backend처럼 nonroot, 읽기 전용 루트 파일 시스템, `cap_drop: ALL`, `no-new-privileges`. worker는 `/store`와 `/tmp`에만 쓴다.
- **백업**: 배포 전에 `pg_dump`를 서버 `~/spoofguard-sim/backups/`에 남긴다. 실행 결과는 다시 계산할 수 있지만, 모델과 보정 결과는 이력이 사라지면 재현이 어렵다.
- **관찰**: api와 worker는 JSON 한 줄 로그를 표준 출력으로 낸다. 작업 시간과 실패 이유는 `jobs`에 남는다.

## 9. 테스트

| 종류 | 무엇을 | 방법 |
|---|---|---|
| Python 단위 | 캐시 키, 입력 검증, 한도, 작업 상태 전이, `X-Portal-User`·`X-Portal-Proof` 확인(없거나 틀리면 거절), `stale_code` 처리 | `npm run test:py`에 추가. DB 없이 돈다 |
| Python 통합 | 작업 접수 → worker 실행 → `runs`, `condition_stats` 저장 → 통계 조회 | compose `test` 프로필의 PostgreSQL로 돈다. `SKIP LOCKED`, `LISTEN/NOTIFY`는 SQLite로 흉내 낼 수 없다 |
| 같은 결과 확인 | `POST /api/simulate` 응답 = 같은 인자의 `simulate_json`. api로 돌린 실험의 `summary.csv` = 명령줄 실험의 `summary.csv` | Python 통합 테스트 |
| 실시간 탐지 | `run_batch`가 사용한 센서 값을 한 척씩 넣고 매초 추정 위치, 점수, 경보 여부와 첫 경보 시각을 비교한다. 결측, 시각 오류와 연결별 상태도 확인한다 | `test_realtime.py`, `test_api.py` |
| 웹 단위 | `engine.js`의 fetch 경로, api 실패 시 미리 계산한 데이터로 돌아가기 | `npm run test:unit` |
| 웹 e2e | 화면에서 시뮬레이션, 작업 등록, 진행률, 통계 표 | Playwright로 compose 전체를 띄워 돈다 |

## 10. 옮기는 순서

단계마다 기존 테스트(`npm run test:py`, `test:unit`, `test:e2e`)가 계속 통과해야 다음으로 간다.

| 단계 | 할 일 | 끝났다고 보는 기준 |
|---|---|---|
| 0 | 서버 실행 환경 정하기(11장 1항): kiri 설치와 측정, spoofguard만 옮기기 | 서버에서 `simulate` 1회가 1 s 이하이고, Portal 주소와 서명 링크가 그대로다 |
| 1 | api로 `simulate`, `curve` 감싸기. nginx `/api` 프록시. `engine.js`를 fetch로. 한도 적용 | 화면이 Pyodide 없이 같은 결과를 그린다. Pyodide와 미리 계산한 데이터는 대체 경로로 남는다 |
| 2 | PostgreSQL, 마이그레이션, `sim_cache`, `experiments`·`runs`·`condition_stats` 저장 | 명령줄 실험 결과를 DB로 넣고 `summary.csv`와 같은 숫자를 api로 읽는다 |
| 3 | `jobs`와 worker. `experiment`, `compare`, `attacks`부터. `/ws/jobs/{id}` 진행률 | 화면에서 실험을 걸고 진행률과 결과를 본다. worker를 죽였다 살려도 작업이 이어진다 |
| 4 | 통계 API와 화면(세 조건 비교, 탐지기 비교) | 화면의 표가 보고서 숫자와 같다 |
| 5 | `ml_dataset`, `ml_train`, `calibrate` 작업, `models`·`param_sets` 버전 관리 | 모델을 바꾸면 캐시 키가 바뀌고, 결과마다 어떤 모델인지 보인다 |
| 6 | Pyodide 제거(3.1절 목록), `server.py`를 api의 `/ws`로 흡수, `relay` 프로필 정리. Pyodide에 기대던 e2e 시험(`engine.spec.mjs`)을 api 시험으로 바꾼다 | 화면이 api만으로 돌고, api가 꺼지면 미리 계산한 데이터로 돌아간다. 브라우저가 `.py` 파일과 CDN을 받지 않는다 |

### 바뀌는 파일

| 새로 만들기 | 고치기 |
|---|---|
| `python/spoofguard/api/` (앱, 라우트, DB, 캐시, 작업), `python/spoofguard/worker.py`, `db/migrations/*.sql`, `python/requirements-api.txt`, `docker/api.Dockerfile`, `secrets/db-password.txt`·`secrets/portal-identity-proof.txt`(둘 다 커밋 안 함) | `compose.yaml`(api, worker, db, 볼륨), `compose.portal.yaml`(`--auth-identity-headers`, `AUTH_IDENTITY_PROOF`), `docker/nginx.conf`(`/api`), `config.json`, `src/engine.js`, `src/main.js`(작업·통계 화면), `experiments.py`(진행률 콜백, 결과 쓰기 대상), `ml.py`·`calibrate.py`(결과를 DB에도 씀), `docs/deploy.md` |

6단계에서 지우는 파일: `src/py-worker.js`, `src/wasmcheck.js`, `src/wasmcheck-worker.js`, `src/wasmcheck-dummy.js`, `src/wasmcheck.wasm`. `docker/frontend.Dockerfile`의 `python/spoofguard` 복사 줄도 지운다.

시뮬레이터 핵심(`sim.py`, `colreg.py`, `avoidance.py`, `ais.py`, `detectors.py`)은 고치지 않는다.
Pyodide가 남아 있는 5단계까지는 지금처럼 Python 3.11/3.12, numpy 1.26/2.x 양쪽에서 돌아야 한다. 그 뒤에는 서버 이미지와 로컬 `.venv`만 맞춘다.

Pyodide를 없애면 [pytorch-in-browser.md](pytorch-in-browser.md)의 "ML 모델은 브라우저 추론을 전제로 작게" 제약도 풀린다.
다만 ML 탐지기는 시뮬레이션 안에서 1 s마다 추론하므로, PyTorch 같은 큰 의존성을 쓰려면 "시뮬레이터 핵심은 numpy만" 원칙과 함께 다시 정한다.

## 11. 결정 사항과 남은 일 (2026-11-18)

| # | 문제 | 결정 | 상태 |
|---|---|---|---|
| 1 | 서버 실행 환경 | spoofguard만 colima(QEMU x86_64)에서 kiri(arm64)로 옮긴다. 다른 프로젝트 컨테이너는 colima에 그대로 둔다 | 옮김(2026-11-18). VM 8 CPU·12 GB |
| 2 | Portal subject 전달 | `--auth-identity-headers`와 `AUTH_IDENTITY_PROOF`로 받는다 | 구현·배포 |
| 3 | Pyodide | 6단계에서 없앤다. 미리 계산한 데이터는 정적 대체 경로로 남긴다 | 없앰(1~6단계를 한 번에) |
| 4 | 프레임 보관량 | `sim_cache` 1 GB, 30일. 실험 실행의 프레임은 저장하지 않고 다시 만든다 | 결정(5장) |
| 5 | 설계 계약 | design-v2의 머리말, §1, §3, §5를 고치고 §10을 더했다 | 반영 |

### 1. 서버 실행 환경

서버는 Apple M4 Max(arm64, 16코어, 64 GB, macOS 26.5.1)다. 지금 spoofguard와 다른 프로젝트의 Docker는 colima `default` 프로필의 **QEMU x86_64 에뮬레이션** VM(6 CPU, 12 GB)에서 돈다.
2026-11-18에 같은 코드를 일회용 컨테이너로 돌려 시간을 쟀다(시뮬레이터 코드는 커밋 3712632과 같음, 값은 두 번째 실행).

| 계산 | 이 Mac (arm64 네이티브, Python 3.11) | 서버 colima (QEMU x86_64) | 서버 kiri, arm64 이미지 | 서버 kiri, amd64 이미지(Rosetta) |
|---|---|---|---|---|
| `simulate` 정면 | 0.20 s | 5.8 s | 0.22 s | 0.44 s |
| `simulate` 횡단 | 0.20 s | 5.8 s | 0.22 s | 0.43 s |
| `simulate` 뉴욕항 | 0.43 s | 11.8 s | 0.47 s | 0.94 s |
| `simulate` 금문교 | 0.53 s | 14.6 s | 0.57 s | 1.12 s |
| `limit_curve` 정면 40 시드 | 1.7 s | 40.0 s | 1.8 s | 4.8 s |
| `quick.json` 실험 (320 실행) | 3.5 s | 107.7 s | 3.7 s | 7.9 s |

colima(QEMU)는 약 30배 느려서 화면에서 시뮬레이션 한 번에 6~15 s를 기다려야 한다. kiri에서 arm64 이미지는 이 Mac 네이티브와 거의 같다(5~10% 차이).
그래서 **spoofguard는 kiri에서 arm64 이미지로 돌린다.** 다른 프로젝트 컨테이너는 colima에 그대로 둔다. 서버 Docker의 기본 context도 지금처럼 `colima`다.

#### kiri ([libracoder/kiri](https://github.com/libracoder/kiri)) 설치 기록 (2026-11-18)

- 버전 v0.2.1. GitHub 릴리스의 `Kiri-0.2.1-arm64.dmg`(50,666,199 B)를 받았다. SHA-256 `c42c518e…7827fffa`가 GitHub 기록과 같다.
  `codesign --verify --deep --strict`가 통과했고, `spctl` 결과는 "Notarized Developer ID"(팀 Z44N5GDT9Q)다. `/Applications/Kiri.app`에 설치했다.
- `kiri setup --no-domains`를 실행했다. `--no-domains`는 관리자 암호가 필요한 `/etc/resolver/kiri.local`과 `/var/run/docker.sock` 연결을 건너뛴다. setup이 바꾼 것과 처리는 아래와 같다.

  | setup이 바꾼 것 | 처리 |
  |---|---|
  | docker context `kiri` → `unix://~/.kiri/run/docker.sock` | 남김. 기본 context는 `colima` 그대로다 |
  | LaunchAgent `~/Library/LaunchAgents/dev.kiri.daemon.plist`(로그인 때 엔진 시작) | 남김. 서버는 콘솔 로그인 상태라 재부팅 뒤에도 뜬다 |
  | `~/.zshrc`, `~/.zprofile`, `~/.bashrc`, `~/.bash_profile` 끝에 `~/.kiri/bin`을 PATH **뒤쪽**에 붙이는 줄 | 남김. 기존 `docker`가 먼저 잡힌다 |
  | `~/.docker/config.json`에 `cliPluginsExtraDirs`(kiri에 든 compose·buildx) | **되돌림.** 이 설정은 context와 상관없이 모든 `docker compose`를 kiri의 v5.6.1로 바꿔, colima를 쓰는 다른 프로젝트의 compose가 2.33.0에서 바뀌었다 |
  | `~/.testcontainers.properties`(Testcontainers를 kiri로 보냄) | **지움.** 이 Mac의 CI 러너 등 다른 프로젝트 시험에 영향을 줄 수 있다 |

  바꾸기 전 파일은 서버 `~/kiri-setup-backup-20261118/`에 있다. 전부 되돌리려면 `kiri setup --uninstall`.
- 업데이트: kiri 창(UI)이 백그라운드에서 받아 설치하는 구조다. 서버에서는 창을 열지 않으므로 `kiri update`를 직접 부를 때만 바뀐다.
- VM 크기: 기본값은 CPU 2개, 메모리 8 GB였다. 2026-11-18에 CPU 8개, 12 GB로 늘렸다(macOS와 나눠 쓰고, 컨테이너가 바쁠 때만 쓴다).
  kiri 창의 설정과 같은 것을 엔진 API로 바꿀 수 있다. 새 값은 VM이 다시 뜰 때 적용된다(`running_cpus`가 지금 값).
  ```bash
  curl -s --unix-socket ~/.kiri/run/docker.sock http://kiri/kiri/resources                       # 보기
  curl -s -X POST --unix-socket ~/.kiri/run/docker.sock -H 'content-type: application/json' \
       -d '{"cpus":8,"memory_mib":12288}' http://kiri/kiri/resources                              # 바꾸기
  ```
  데몬 환경 변수 `KIRI_CPUS`, `KIRI_MEMORY_MIB`가 있으면 그것이 이긴다. VM은 60 s 동안 할 일이 없으면 잠든다.

kiri로 docker를 쓸 때는 기본 context를 바꾸지 않고 환경 변수로 고른다. compose는 kiri에 든 v5.6.1을 쓰도록 kiri 전용 docker 설정(`~/.kiri/docker-cli/config.json`, `cliPluginsExtraDirs`만 있음)을 따로 둔다.

```bash
export DOCKER_HOST=unix://$HOME/.kiri/run/docker.sock DOCKER_CONFIG=$HOME/.kiri/docker-cli
docker compose version   # v5.6.1
```

#### compose 호환 시험 (kiri, 2026-11-18)

spoofguard compose가 쓰는 기능만 모은 작은 프로젝트로 시험했고 모두 기대대로 동작했다.

| 기능 | 결과 |
|---|---|
| `depends_on: condition: service_healthy` | nginx가 healthy가 된 뒤에 앱이 시작됐다 |
| `internal: true` 네트워크 | 같은 네트워크의 nginx에는 이름으로 닿고(200), 인터넷(1.1.1.1:443)은 막혔다 |
| `read_only`, `tmpfs`, named volume | 루트는 읽기 전용, `/tmp`는 쓰기 가능, 볼륨은 붙었다 |
| `user: 10001`, `cap_drop: [ALL]`, `no-new-privileges` | uid 10001, CapEff 0, NoNewPrivs 1 |
| `ports: !reset []` (override 파일) | 공개 포트 없음 |
| `127.0.0.1:18080:80` | 서버에서 `curl 127.0.0.1:18080`이 200 |

이미지: 고정한 Portal 이미지 digest(`portal-tunnel:2.7.0@sha256:9198…`)는 linux/amd64와 linux/arm64를 함께 가진 멀티 아키텍처 인덱스라 kiri에서 arm64로 돈다. 쓰는 nginx·python 이미지도 arm64가 있다.

아직 확인하지 않은 것: Portal 컨테이너가 kiri에서 릴레이로 나가는 연결, `docker compose build`(kiri의 BuildKit 빌더), 재부팅 뒤 자동 시작.

#### spoofguard를 kiri로 옮기는 순서 (0단계)

1. Portal identity 볼륨(`spoofguard_portal-identity`)을 colima에서 tar로 떠서 kiri의 같은 이름 볼륨에 푼다. 이것을 빠뜨리면 긴 주소가 바뀌고 지금까지 발급한 서명 링크가 모두 무효가 된다.
2. colima의 spoofguard를 내리고(`docker compose … down`, 볼륨은 지우지 않음), kiri에서 같은 compose로 빌드하고 띄운다.
3. 주소와 서명 링크가 그대로인지, [deploy.md](deploy.md) "확인" 절의 검사가 같은 결과인지 본다.
4. 문제가 있으면 kiri 쪽을 내리고 colima에서 다시 띄운다. colima의 identity 볼륨은 그대로 남겨 둔다.
5. [deploy.md](deploy.md)의 배포 명령을 kiri용 환경 변수로 바꾼다.

### 남은 일

- 사람별 subject 발급과 `--auth-allow` 목록 정리(8장). 지금 허용 subject는 `lee` 하나이고 링크는 2026-11-27에 끝난다.
- `precompute` 작업(고정 리플레이를 서버에서 다시 만들기)은 만들지 않았다. 고정 리플레이는 지금처럼 명령줄로 만든다.
- 서버 재부팅 뒤 kiri 엔진과 컨테이너가 스스로 뜨는지 확인(LaunchAgent, `restart: unless-stopped`).

## 12. 구현 기록 (2026-11-18)

| 항목 | 설계 | 구현 |
|---|---|---|
| `code_version` | git 커밋, `-dirty`면 캐시 안 함 | 시뮬레이터 파일 내용 해시(4장 "캐시 키") |
| 실행 수 한도 | 20,000 | 200,000(4장 "한도") |
| heartbeat | 30 s, 5분이면 되찾기 | 10 s, 120 s면 되찾기, 3번까지 |
| 마이그레이션 위치 | `db/migrations/` | `python/spoofguard/api/migrations/`(이미지에 같이 들어간다) |
| 작업 종류 | `ml_dataset`, `precompute` 포함 | `experiment`, `compare`, `attacks`, `curve`, `ml_train`(데이터셋을 만들고 학습), `calibrate`. `precompute`는 안 함 |
| 사용 중인 매개변수·모델 | `models.active` | `param_sets.active`도 둔다. 처음 뜰 때 패키지의 `detector_params.json`, `ml_model.json`을 등록하고 활성으로 한다 |
| worker 실행 방식 | 같은 프로세스 | 작업마다 spawn 자식 프로세스. 부모가 heartbeat, 취소, 시간 상한, SIGTERM(대기열로 되돌림)을 맡고 결과 저장과 상태 변경을 한 트랜잭션으로 한다 |
| 버전 바꾸기 권한 | Portal 사용자 누구나 | `SPOOFGUARD_ADMINS`(Portal 배포는 `lee`)만. `/api/meta`의 `canActivate` |
| worker 생존 확인 | 없음 | 반복이 5 s마다 `/tmp/spoofguard-worker.alive`를 갱신하고 compose healthcheck가 본다 |
| 실시간 중계 | api `/ws` | 같음. 중계할 파일은 `./relay/run.ndjson`을 읽기 전용으로 붙인다 |

파일: `python/spoofguard/api/`(app, db, tasks, compute, stats, settings, versions, cli, migrations), `python/spoofguard/worker.py`,
`docker/api.Dockerfile`, `compose.yaml`(frontend, api, worker ×2, db), `compose.portal.yaml`, `src/engine.js`, `src/lab.js`(작업·실험·통계 화면).

시험: `python/tests/test_api.py`(DB 없이), `python/tests/test_api_integration.py`(`SPOOFGUARD_TEST_DB`가 있을 때: 실험 작업의 `runs.csv`·`summary.csv`가
명령줄 결과와 바이트까지 같은지, 재사용, 취소, 고정, `stale_code`), `tests/web/unit/engine.test.mjs`, `tests/web/e2e/api.spec.mjs`(`SPOOFGUARD_E2E_API`가 있을 때).
