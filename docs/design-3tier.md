# SpoofGuard Sim 세 계층 설계 (frontend · backend · DB)

상태: **제안, 구현 전** (2026-11-18). 정적 프런트엔드와 브라우저 안 Python(Pyodide)으로 된 지금 구조를 frontend, backend, DB 세 계층으로 바꾸는 계획이다.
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
- 범위 확장. GPS 위치 조작만 다루고, AIS는 주변 선박 움직임 데이터로만 쓰며, 레이더는 제외한다.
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
| portal | 서명 링크 확인, TLS 종료. 지금과 같다 | `ghcr.io/gosuda/portal-tunnel:2.7.0` | edge. 호스트 포트 없음 |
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
- `config.json`에 `apiUrl`(기본 `/api`)을 더한다. 값이 없거나 api가 응답하지 않으면 지금처럼 미리 계산한 데이터로 돌아간다(6단계 전까지).
- 새 화면: 작업 목록(상태·진행률), 실험별 통계(세 조건 비교, 탐지기 비교), 모델 목록.

### 3.2 api

`python/spoofguard/api/` 패키지로 만들고 `python -m spoofguard api`로 띄운다. 시뮬레이터 핵심은 이 패키지에 의존하지 않는다.

- **짧은 계산**: `simulate`, 시드 수가 상한 이하인 `limit_curve`. 먼저 `sim_cache`를 보고, 없으면 계산해 저장한다.
  이벤트 루프를 막지 않도록 프로세스 풀(`ProcessPoolExecutor`, 크기 2)에서 돌린다.
- **작업 접수**: 입력을 검증하고 한도를 확인한 뒤 `jobs`에 `queued`로 넣는다. 같은 캐시 키의 끝난 작업이 있으면 그 결과를 돌려준다.
- **통계 조회**: 실험이 끝날 때 worker가 써 둔 `condition_stats`를 읽고, 짝 비교는 `runs`에서 계산한다.
- **WebSocket**: `/ws`는 지금의 실시간 중계(`server.py`의 `--follow`)를 그대로 옮긴다. 작업 진행률은 `/ws/jobs/{id}`로 따로 보낸다.
  두 경로 모두 지금처럼 서버 → 클라이언트 단방향이다.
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
- 30 s마다 `heartbeat_at`을 갱신한다. 5분 넘게 갱신이 없는 `running` 작업은 다른 worker가 `queued`로 되돌린다(최대 2회, 그 뒤 `failed`).
- 취소 요청이 오면 `cancel_requested`를 보고 다음 진행률 갱신 때 멈춘다.
- 컨테이너 수는 CPU 수에 맞춘다. 지금 서버 VM(6 CPU)이면 api 1, db 1, worker 4로 시작한다.

### 3.4 db

PostgreSQL 16. 데이터는 named volume(`spoofguard_pg`)에 둔다. 지금 서버의 colima는 바인드 마운트가 sshfs라서 DB 파일을 호스트 폴더에 두지 않는다.
스키마는 `db/migrations/NNN_*.sql` 파일로 관리하고 api가 뜰 때 적용한다. 테이블이 적어서 ORM 없이 psycopg 3와 SQL로 쓴다.

### 3.5 store

named volume(`spoofguard_store`)을 `/store`에 붙인다.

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
| `WS /ws/jobs/{id}` | 스트림 | `{ "type": "job", "id", "status", "progress", "message" }`, 끝나면 `{ "type": "job", "status": "done", "result": {...} }` |

작업 상태 값은 `queued`, `running`, `done`, `failed`, `cancelled` 다섯 개다.

### 한도

계산이 사용자 브라우저에서 서버로 오므로 첫 단계부터 한도를 둔다. 값은 서버에서 잰 뒤 조정한다.

| 항목 | 처음 값 |
|---|---|
| 요청 본문 | 64 KB |
| `simulate` | 초당 2회 |
| `curve` 동기 처리 | 시드 100개 이하, 넘으면 작업으로 |
| 작업 하나의 실행 수 | 조건 수 × 시드 수 20,000 이하 |
| 동시 실행 작업 | 사람당 2개, 대기열 전체 20개 |
| 작업 시간 | 60분, 넘으면 `failed` |

사람 단위 한도는 Portal이 subject(예: `lee`)를 nginx로 넘겨 줄 때만 쓸 수 있다. 넘겨 주지 않으면 전체 기준 한도만 둔다(10장).

### 캐시 키

```
cache_key = sha256(kind, 정렬한 매개변수 JSON, code_version, detector_params sha256, 사용 중인 모델 sha256)
```

`code_version`은 이미지를 만들 때 넣는 git 커밋이다(작업 트리가 깨끗하지 않으면 `-dirty`를 붙이고 캐시하지 않는다).
시뮬레이터는 같은 입력이면 같은 결과를 내므로, 키가 같으면 다시 계산하지 않는다. 코드나 매개변수가 바뀌면 키가 달라져 옛 결과를 쓰지 않는다.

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
        text subject "Portal subject, 없으면 null"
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
- **sim_cache**: store 안 파일 합계가 2 GB를 넘으면 `last_hit_at`이 오래된 것부터 지운다.

### 프레임(시계열)을 행으로 풀지 않는 이유

`simulate` 결과 하나가 0.7~2.8 MB다(2026-11-18 측정: 정면·횡단 0.7 MB, 금문교 1.8 MB, 뉴욕항 2.8 MB).
시드 200개에 탐지기 여러 종류와 위조 속도 여러 개를 곱하면 실험 하나에 수천 건, 수 GB가 된다.
그래서 실험 실행은 요약 행만 저장하고, 프레임은 시연용 고정 리플레이와 화면에서 연 실행(`sim_cache`)만 gzip 파일로 둔다. 나머지는 `GET /api/runs/{id}/log`가 같은 입력으로 다시 계산한다.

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

- **접근 통제**: Portal 관문은 `/api`, `/ws`를 포함한 모든 경로에 걸린다. api는 별도 인증을 하지 않고 Portal 뒤에서만 닿게 한다.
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
| Python 단위 | 캐시 키, 입력 검증, 한도, 작업 상태 전이 | `npm run test:py`에 추가. DB 없이 돈다 |
| Python 통합 | 작업 접수 → worker 실행 → `runs`, `condition_stats` 저장 → 통계 조회 | compose `test` 프로필의 PostgreSQL로 돈다. `SKIP LOCKED`, `LISTEN/NOTIFY`는 SQLite로 흉내 낼 수 없다 |
| 같은 결과 확인 | `POST /api/simulate` 응답 = 같은 인자의 `simulate_json`. api로 돌린 실험의 `summary.csv` = 명령줄 실험의 `summary.csv` | Python 통합 테스트 |
| 웹 단위 | `engine.js`의 fetch 경로, api 실패 시 미리 계산한 데이터로 돌아가기 | `npm run test:unit` |
| 웹 e2e | 화면에서 시뮬레이션, 작업 등록, 진행률, 통계 표 | Playwright로 compose 전체를 띄워 돈다 |

## 10. 옮기는 순서

단계마다 기존 테스트(`npm run test:py`, `test:unit`, `test:e2e`)가 계속 통과해야 다음으로 간다.

| 단계 | 할 일 | 끝났다고 보는 기준 |
|---|---|---|
| 0 | 서버 실행 환경 결정 (10장 첫 항목) | worker 이미지에서 `simulate` 1회 시간이 이 문서의 측정과 비슷하다 |
| 1 | api로 `simulate`, `curve` 감싸기. nginx `/api` 프록시. `engine.js`를 fetch로. 한도 적용 | 화면이 Pyodide 없이 같은 결과를 그린다. Pyodide와 미리 계산한 데이터는 대체 경로로 남는다 |
| 2 | PostgreSQL, 마이그레이션, `sim_cache`, `experiments`·`runs`·`condition_stats` 저장 | 명령줄 실험 결과를 DB로 넣고 `summary.csv`와 같은 숫자를 api로 읽는다 |
| 3 | `jobs`와 worker. `experiment`, `compare`, `attacks`부터. `/ws/jobs/{id}` 진행률 | 화면에서 실험을 걸고 진행률과 결과를 본다. worker를 죽였다 살려도 작업이 이어진다 |
| 4 | 통계 API와 화면(세 조건 비교, 탐지기 비교) | 화면의 표가 보고서 숫자와 같다 |
| 5 | `ml_dataset`, `ml_train`, `calibrate` 작업, `models`·`param_sets` 버전 관리 | 모델을 바꾸면 캐시 키가 바뀌고, 결과마다 어떤 모델인지 보인다 |
| 6 | Pyodide와 `data/replay` 정리, `server.py`를 api의 `/ws`로 흡수, `relay` 프로필 정리 | 화면이 api만으로 돈다. 오프라인 시연이 필요하면 미리 계산한 데이터만 남긴다 |

### 바뀌는 파일

| 새로 만들기 | 고치기 |
|---|---|
| `python/spoofguard/api/` (앱, 라우트, DB, 캐시, 작업), `python/spoofguard/worker.py`, `db/migrations/*.sql`, `python/requirements-api.txt`, `docker/api.Dockerfile`, `secrets/db-password.txt`(커밋 안 함) | `compose.yaml`(api, worker, db, 볼륨), `compose.portal.yaml`(필요하면), `docker/nginx.conf`(`/api`), `config.json`, `src/engine.js`, `src/main.js`(작업·통계 화면), `experiments.py`(진행률 콜백, 결과 쓰기 대상), `ml.py`·`calibrate.py`(결과를 DB에도 씀), `docs/deploy.md` |

시뮬레이터 핵심(`sim.py`, `colreg.py`, `avoidance.py`, `ais.py`, `detectors.py`)은 고치지 않는다.
Pyodide를 대체 경로로 남기는 동안에는 지금처럼 Python 3.11/3.12, numpy 1.26/2.x 양쪽에서 돌아야 한다.

## 11. 열린 문제

1. **서버 실행 환경 (먼저 결정)**: 서버는 Apple M4 Max(arm64, 16코어, 64 GB)인데, 지금 Docker는 colima `default` 프로필의 **QEMU x86_64 에뮬레이션** VM(6 CPU, 12 GB)에서 돈다(2026-11-18 확인).
   nginx만 돌 때는 문제가 없었지만, numpy 계산을 에뮬레이션으로 돌리면 이 문서의 측정(이 Mac 네이티브: `simulate` 0.2~0.5 s, 40 시드 곡선 1.6 s)보다 몇 배 느려질 수 있다.
   선택지는 aarch64 VM(예: `vz`)에서 spoofguard만 따로 돌리는 colima 프로필을 새로 만드는 것과, 지금 VM을 그대로 쓰고 한도를 낮추는 것이다. 서버의 다른 프로필은 건드리지 않는다.
2. **Portal subject 전달**: Portal이 확인한 subject를 nginx로 넘겨 주는 헤더가 있는지 확인해야 한다. 없으면 사람 단위 한도와 `jobs.subject`를 쓸 수 없다.
3. **Pyodide를 남길지**: 오프라인 시연(서버 없이 노트북만)이 필요하면 6단계에서도 대체 경로로 남긴다. 남기면 Python 버전 제약도 남는다.
4. **프레임 보관량**: `sim_cache` 2 GB 상한과 고정 리플레이 범위를 서버 디스크(colima VM 60 GB)에 맞춰 정한다.
5. **설계 계약 갱신**: design-v2 §3의 "WebSocket은 중계 전용, 가상 시나리오 계산은 브라우저가 한다"는 문장과 파일 소유권 표를 이 문서에 맞춰 고친다.
