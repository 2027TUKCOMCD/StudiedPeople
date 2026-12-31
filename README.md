# StudiedPeople
배운사람들

# SpoofGuard Sim

한국어 | [English](README.en.md)

무인선박 GPS 스푸핑 내성 검증 시뮬레이터와 Three.js 뷰어.

처음 본다면 [핵심 파일과 흐름](docs/overview.md)부터 읽는다. 코드를 고치기 전에는 [모듈 지도](docs/module-map.md)를 읽는다.

- **리플레이**: 같은 위조 GPS 신호를 받은 무인선박 두 척(탐지기 OFF/ON)을 나란히 재생한다. 타선 여러 척(AIS), 충돌 회피, COLREG 판정, 충돌·좌초 후 처리, 가상 해도(수심·육지·암초·장애물·부표·조류·바람)까지 함께 보여 준다.
- **탐지 한계 곡선**: 위조 속도와 잡음 시드를 바꿔 수천 번 돌려 탐지기별 탐지율·오경보, 탐지기 유무별 근접 위험 비율을 낸다.
- **탐지기 5종 비교**: 규칙(보정 전·보정), CUSUM, 결합, ML(로지스틱 회귀)을 같은 오경보 예산·같은 시드로 비교하고 McNemar 짝 비교로 판정한다. 결과는 [docs/detector-comparison.md](docs/detector-comparison.md).
- **탐지기 플러그인**: 다른 연구자가 자기 탐지기를 클래스 하나로 끼워 내장 탐지기와 같은 시나리오, 시드, 오경보 예산, 경보 뒤 항법, 사고 지표로 비교한다(`python -m spoofguard bench`). 만드는 법과 예제는 [docs/plugins.md](docs/plugins.md).
- **기준 탐지기**: 문헌의 표준 방법인 칼만 필터 혁신 검정을 플러그인으로 넣어 같은 조건으로 비교했다(`spoofguard.baselines`). 결과는 [docs/detector-design.md §13](docs/detector-design.md).
- **민감도 분석**: 속력계, 자이로, GPS 잡음과 조류 설정을 하나씩 바꿔, 결과가 시뮬레이터의 가정에 얼마나 기대는지 쟀다(`tools/sensitivity.py`). 결과는 [docs/detector-design.md §14](docs/detector-design.md).
- **위협 모델**: 공격자의 목표, 능력, 아는 것(네 단계)을 정했다. 이 입력(GNSS, 자이로, 속력계)만 쓰는 어떤 탐지기도 넘을 수 없는 탐지 한계(흉내 한계)와 CUSUM의 닫힌 식을 세우고, 시뮬레이터와 실측 항해로 맞춰 보았다(`tools/threat_bounds.py`). 결과는 [docs/threat-model.md](docs/threat-model.md).
- **가상 공격자**: GPS 위조(서서히·점프·가속·흔들기·탐지 회피), GPS 재밍, 재밍 후 위조, AIS 유령 선박 여덟 가지 공격 방식과, 공격 의도를 담은 공격 시나리오 아홉 개. 공격 방식마다 탐지기 5종을 비교했다([docs/attacks.md](docs/attacks.md)).
- **실제 해역**: NOAA 전자해도(ENC)와 NOAA AIS 실제 기록으로 만든 뉴욕항·금문교 시나리오(시험용, 보정·학습에 쓰지 않음). 덴마크 AIS로 만든 외레순 횡단(`oresund`)은 표본을 다시 배포하지 않아 뷰어에 없고, 표본을 직접 만들어야 로컬에서 돈다. 공개 자료 조사와 만드는 법은 [docs/real-data.md](docs/real-data.md).
- **실측 항해 기록 검증**: NOAA 조사선 오스카 다이슨호의 52시간 기록(GNSS, 자이로, 속력계)으로 탐지기를 검증했다. 좁은 수로의 빠른 조류 변화 때문에 기본 보정값으로는 CUSUM과 ML의 오경보가 19~22%였다. 그래서 그 변화를 넣은 좁은 수로 교란 프로필(`channel`)과 보정값을 따로 둔다. 결과와 대가(느린 위조 탐지가 줄어듦)는 [docs/real-data.md §7](docs/real-data.md)과 [docs/detector-design.md §12](docs/detector-design.md). NOAA 선박 네 척의 항해를 더 보니, 넓은 바다에서는 기본 보정값으로 오경보가 0.0~0.7%였고 항만 접근에서는 CUSUM과 ML의 오경보가 10.0%로 예산 5%를 넘었다. 그래서 넓은 바다에는 `random`, 항만 접근과 좁은 수로에는 `channel`을 쓴다([docs/real-data.md §8](docs/real-data.md)).
- **실험 자동화**: 설정 파일 하나로 시나리오 × 위조 방식 × 속도 × 시드 × 임계값 × 회피 × 탐지기 조합을 돌리고 CSV·JSON·보고서를 쓴다.
- **로그**: v2 로그(JSON·NDJSON·CSV) 내보내기·검증·변환. 선택 사항으로, 브라우저 밖 프로그램이 쓰는 NDJSON 파일을 WebSocket으로 생중계하는 중계 서버.

시뮬레이터는 Python(numpy) 하나다. 같은 코드를 명령줄에서도, 서버 api·worker에서도 실행한다. 브라우저는 계산하지 않고 결과를 그린다.
구조는 frontend(nginx) · api(FastAPI) · worker · db(PostgreSQL) 세 계층이다([docs/design-3tier.md](docs/design-3tier.md)).
설계 계약(로그 스키마 v2, 메시지 형식, 모듈 인터페이스)은 [docs/design-v2.md](docs/design-v2.md)에 있다.

## 소프트웨어 구조

```mermaid
flowchart TB
    user(["사용자 브라우저<br/>Three.js 뷰어, 차트"])

    subgraph docker["Docker Compose"]
        fe["frontend<br/>nginx: 화면, /api와 /ws 전달"]
        api["api<br/>FastAPI: 바로 계산, 작업 접수, 실시간 전송"]
        worker["worker 2개<br/>실험, 탐지기 비교, ML 학습, 보정"]
        db[("db<br/>PostgreSQL 16")]
    end

    subgraph core["시뮬레이터 핵심 (Python, numpy)"]
        sim["시뮬레이터 sim.py<br/>배 운동, 센서 값, GPS 위조"]
        det["탐지기 detectors.py, ml.py<br/>규칙, CUSUM, 결합, ML, 잔차별 CUSUM"]
    end

    user -->|"HTTP, WebSocket"| fe
    fe --> api
    api -->|"작업 등록, 결과 조회"| db
    worker -->|"작업 꺼내기, 결과 저장"| db
    api --> sim
    worker --> sim
    sim -->|"매 초 센서 값"| det
    det -->|"추정 위치, 경보"| sim
```

- 계산은 모두 Python이 하고, 브라우저는 결과를 그린다.
- 짧은 계산은 api가 바로 하고, 오래 걸리는 실험은 db에 작업으로 등록해 worker가 꺼내 계산한다.
- 탐지기의 추정 위치와 경보가 다음 1초의 항해를 바꾸므로 시뮬레이터와 탐지기는 매 초 값을 주고받는다.
- 자세한 구조는 [세 계층 설계](docs/design-3tier.md), 파일 사이의 관계는 [모듈 지도](docs/module-map.md)에 있다.

## 개발, 실행, 데모 환경

| 환경 | 쓰는 곳 | 구성 |
|---|---|---|
| 개발 환경 | 팀원 컴퓨터 | Python 3.12, numpy, FastAPI, PostgreSQL 14 이상, Node.js 20 이상, Three.js. 시험은 pytest, Node 단위 시험, Playwright. 협업은 GitHub 이슈, PR, Projects |
| 실행 환경 | Docker가 있는 컴퓨터 | Docker Compose로 frontend(nginx), api, worker 2개, db(PostgreSQL 16)를 띄운다. 접속 주소는 `http://localhost:8080` |
| 데모 환경 | 시연용 서버 | 실행 환경과 같은 구성에 Portal 터널을 더해 인터넷에 공개한다. 서버가 안 될 때는 `data/`에 미리 계산한 결과를 보여 준다 |

실행 방법은 아래 [실행](#실행)과 [Docker](#docker), 공개 방법은 [공개 배포](#공개-배포-portal-터널)에 있다.

## 실행

가장 간단한 것은 Docker다(아래). Docker 없이 개발할 때는 PostgreSQL과 api·worker를 직접 띄운다.

```bash
python3 -m venv .venv && .venv/bin/pip install -r python/requirements.txt -r python/requirements-api.txt pytest httpx
createdb spoofguard                                                  # PostgreSQL 14 이상
export SPOOFGUARD_DB="dbname=spoofguard" SPOOFGUARD_DEV_USER=local SPOOFGUARD_STORE=$PWD/results/store PYTHONPATH=$PWD/python
.venv/bin/python -m spoofguard api --port 8791 --static .            # 화면 + api: http://127.0.0.1:8791
.venv/bin/python -m spoofguard worker                                # 다른 터미널: 실험·비교·학습 작업
```

api가 없으면(정적 서버 `python3 -m http.server`, 오프라인, Claude 아티팩트) 화면은 `data/`의 미리 계산한 결과만 보여 준다.
`SPOOFGUARD_DEV_USER`는 Portal 신원 헤더 없이 띄울 때만 쓴다.

## Docker

```bash
mkdir -p secrets && openssl rand -hex 24 > secrets/db-password.txt && chmod 600 secrets/db-password.txt   # 처음 한 번
docker compose up -d --build        # http://localhost:8080 (이 컴퓨터에서만. SPOOFGUARD_PORT·SPOOFGUARD_BIND로 변경)
docker compose down                 # 볼륨(DB·store)은 남는다. 지우려면 down -v
```

| 서비스 | 이미지 | 하는 일 | 포트 |
|---|---|---|---|
| frontend | `docker/frontend.Dockerfile` (nginx 1.30.7 alpine) | 화면·미리 계산한 데이터, `/api`·`/ws` → `api:8000` | 호스트 127.0.0.1:8080 → 80 (Portal 배포에서는 열지 않음) |
| api | `docker/api.Dockerfile` (Python 3.12 slim) | 바로 계산(`simulate`, 시드 100개 이하 곡선)과 캐시, 작업 접수, 실험·통계 조회, `/ws` 실시간 중계·작업 진행률 | **호스트에 열지 않음** |
| worker ×2 | api와 같은 이미지 | 대기열 작업: 실험, 탐지기 비교, 공격 평가, 큰 곡선, ML 학습, 보정 | 없음 |
| db | `postgres:16.6-alpine` | 작업, 실험, 실행 결과, 통계, 모델·매개변수 버전 | **호스트에 열지 않음** |

- api·worker·db는 `internal: true` 네트워크(`backend-net`)에만 붙어 호스트에서 들어오는 길도, 바깥으로 나가는 길도 없다. frontend만 두 네트워크에 붙는다.
- 모든 컨테이너는 읽기 전용 루트 파일 시스템, 모든 capability 제거, `no-new-privileges`로 돈다. api·worker는 uid 10001.
- 실시간 연결: 브라우저 밖 프로그램(외부 시뮬레이터, 기록 장치)이 `./relay/run.ndjson`(바꾸려면 `SPOOFGUARD_RELAY_DIR`, `SPOOFGUARD_RELAY_FILE`)에
  덧붙여 쓰면 api가 `/ws`로 생중계한다. 시험: `python -m spoofguard log play data/replay/headon-drift.json -o relay/run.ndjson`.
- 시뮬레이터나 화면을 바꾸면 `docker compose up -d --build`로 이미지를 다시 만든다. 캐시 키에 코드 내용 해시가 들어가므로 옛 결과를 쓰지 않는다.

### 공개 배포 (Portal 터널)

`compose.portal.yaml`을 겹쳐 쓰면 frontend는 호스트 포트를 하나도 열지 않고, gosuda/portal-tunnel로 인터넷에 공개한다.
지금은 시연용 **공개 모드**다. 로그인 없이 주소를 아는 사람은 누구나 들어오고, 릴레이 목록에는 숨긴다(`--hide`).
api는 모든 방문자를 `guest` 하나로 받아 한도를 함께 쓰게 하고 탐지기·모델 활성화를 막는다.
서명 링크 로그인으로 되돌리는 방법과 서버 준비는 [docs/deploy.md](docs/deploy.md).

```bash
docker compose -f compose.yaml -f compose.portal.yaml up -d --build
```

## 명령줄 (Python)

```bash
python3 -m venv .venv && .venv/bin/pip install -r python/requirements.txt -r python/requirements-server.txt pytest
cd python
../.venv/bin/python -m spoofguard export --scenario multi --spoof drift -o ../log.json        # 리플레이 로그 하나(v2)
../.venv/bin/python -m spoofguard sweep --scenario headon --seeds 100 -o ../curve.json        # 탐지 한계 곡선
../.venv/bin/python -m spoofguard experiment experiments/quick.json -o ../results/quick       # 실험 자동화
../.venv/bin/python -m spoofguard log convert ../log.json --to ndjson -o ../log.ndjson        # 로그 변환(json·ndjson·csv)
../.venv/bin/python -m spoofguard log validate ../log.json                                    # 로그 검증
../.venv/bin/python -m spoofguard serve --follow ../relay/run.ndjson                         # 중계 서버만(선택). api의 /ws가 같은 일을 한다
../.venv/bin/python -m spoofguard db migrate                                                 # DB 스키마 적용(api·worker도 뜰 때 한다)
../.venv/bin/python -m spoofguard db import ../results/quick                                 # 명령줄 실험 결과를 DB에 넣기
../.venv/bin/python -m spoofguard log play ../data/replay/headon-drift.json -o ../relay/run.ndjson   # 시험용: 로그를 실시간처럼 덧붙여 쓰기
../.venv/bin/python -m spoofguard ml dataset -o ../results/ml/dataset.npz                     # ML 학습 데이터(탐지기 OFF 실행의 창 특징·라벨)
../.venv/bin/python -m spoofguard ml train ../results/ml/dataset.npz                         # 시나리오 빼기 교차 검증 + 학습 → ml_model.json
../.venv/bin/python -m spoofguard calibrate --budget 0.05 --seeds 1000                      # 탐지기 임계값을 오경보 예산으로 보정(ML 포함, 해역 nyc, sf는 따로)
../.venv/bin/python -m spoofguard calibrate --regions-only                                  # 가상 시나리오 값은 두고 해역별 값만 다시 보정
../.venv/bin/python -m spoofguard compare --seeds 200 -o ../results/compare                  # 탐지기 5종 비교(McNemar) → report.md
../.venv/bin/python -m spoofguard compare --scenarios nyc sf -o ../results/compare-real       # 실제 해역에서 시험
../.venv/bin/python -m spoofguard calibrate --profile channel --seeds 1000                    # 좁은 수로 교란 프로필의 임계값을 따로 보정(profiles.channel)
../.venv/bin/python -m spoofguard compare --profile channel -o ../results/compare-channel     # 좁은 수로 교란에서 비교
../.venv/bin/python -m spoofguard attacks --seeds 100 -o ../results/attacks                  # 공격 방식 × 탐지기 평가 → report.md
../.venv/bin/python -m spoofguard bench --plugin examples/plugins/velocity_consistency.py:VelocityConsistency -o ../results/bench   # 탐지기 플러그인 보정과 비교
../.venv/bin/python -m spoofguard bench --plugin spoofguard.baselines:KalmanNis --seeds 200 -o ../results/bench-kf/random   # 기준 탐지기(칼만 필터 혁신 검정)와 비교
../.venv/bin/python tools/sensitivity.py run --profile random -o ../results/sensitivity        # 민감도 분석(설정 묶음마다 JSON)
../.venv/bin/python tools/sensitivity.py report ../results/sensitivity                         # 묶음 JSON → report.md, summary.csv
../.venv/bin/python -I tools/threat_bounds.py bound                                          # 위협 모델의 흉내 한계 확인(cusum, ramp, report도 있다)
../.venv/bin/python tools/enc_chart.py --all                                                 # NOAA ENC → 실제 해도(charts/*.json)
../.venv/bin/python tools/ais_sample.py nyc_upper_bay                                        # NOAA AIS 일별 파일 → AIS 샘플(samples/*.csv)
../.venv/bin/python tools/dma_sample.py oresund_helsingor aisdk-2025-03-12.csv               # 덴마크 AIS 일별 파일 → 로컬 샘플(git·이미지에 넣지 않음)
../.venv/bin/python -m spoofguard precompute ../data                                          # 뷰어 기본 데이터 다시 만들기
```

시뮬레이터를 고쳤으면 `precompute`로 `data/`를 다시 만들어야 api 없이 열 때도 같은 결과가 나온다.
교란 모델이나 특징을 바꿨다면 `ml dataset` → `ml train` → `calibrate` → `precompute` → `compare` 순서로 다시 만든다.

### 잔차별 CUSUM 3종 비교

`python/`에서 실행한다. `--residuals`를 주면 아래 세 구성만 비교한다. 기본 비교, 공격 평가, 탐지 한계 곡선은 기존 5종을 쓴다.

| 실험 설정의 `detector_type` | 잔차별 임계값 h | 보정 오경보 | 검증 오경보 | 시드 단위 95% 구간 |
|---|---|---:|---:|---:|
| `position_cusum` | 위치 16.51 | 248/5,000 (4.96%) | 31/1,000 (3.1%) | 1.0~5.7% |
| `position_turn_cusum` | 위치 21.96, 선회율 52.60 | 250/5,000 (5.00%) | 51/1,000 (5.1%) | 2.3~8.3% |
| `multi_cusum` | 위치 27.81, 선회율 53.22, 속도 114.41 | 247/5,000 (4.94%) | 51/1,000 (5.1%) | 2.2~8.5% |

위조 없이 가상 시나리오 5개를 `random` 교란, 회피 켬으로 돌렸다. 보정 시드는 1~1000이다.
잔차마다 단위가 달라 실행별 CUSUM 최댓값을 잔차별로 내림차순 정렬하고 같은 순위에서 기준을 고른다.
여러 잔차가 함께 울릴 수 있으므로 소수 둘째 자리까지 올린 기준을 하나라도 **초과**한 실행을 한 번만 센다.
구성마다 오경보가 5% 이내인 마지막 순위를 쓴다. 올림과 동점 때문에 250건보다 적을 수 있다. 방식별 성능 비교는 #85에서 다룬다.

검증 시드 50001~50200에서는 임계값을 고정했다. 같은 시드의 다섯 시나리오가 교란을 공유하므로
[시드 단위로 2,000번 재표집](docs/resampling.md)한 구간을 표시했다. 세 구간 모두 5%를 포함한다.
`spoofguard/detector_params.json`의 `residualCalibration`에는 실행별 Wilson 구간(`ci95`)과 시드 단위 구간(`seedCi95`)이 있다.
패키지의 세 구성은 실제 해역과 `channel`에서도 표의 기준을 쓴다. 이때 오경보율은 표와 다를 수 있다.

```bash
# 패키지에 저장된 임계값을 다시 만들 때만 실행한다.
../.venv/bin/python -m spoofguard calibrate --budget 0.05 --seeds 1000
# 빠른 확인은 정면 조우에서 시드 1001~1010을 쓴다.
../.venv/bin/python -m spoofguard compare --residuals --scenarios headon --seeds 10 --save-runs -o ../results/cusum-quick
# 전체 비교는 가상 시나리오 5개에서 각각 시드 1001~1200을 쓴다.
../.venv/bin/python -m spoofguard compare --residuals --seeds 200 --save-runs -o ../results/cusum-full
```

출력 폴더의 `report.md`에서 비교표를 본다. `summary.csv`에는 속도별 탐지율과 지연, `compare.json`에는 오경보율과 임계값, `runs.npz`에는 시드별 결과가 있다.
회피를 켜고 같은 시드의 무작위 교란을 공유한다. 서서히 틀기는 속도 13개마다 OFF를 한 번, ON을 구성별로 한 번씩 돌린다. 점프와 위조 없음은 속도와 관계없이 구성별 ON만 돌린다.

같은 조건의 개별 실행을 CSV로 보려면 구성별 설정을 쓴다. 예를 들어 아래 명령은 빠른 확인에서 위치와 선회율을 쓴 실행 150개의 `runs.csv`를 만든다.

```bash
../.venv/bin/python -m spoofguard experiment experiments/quick_position_turn_cusum.json -o ../results/quick_position_turn_cusum
```

설정 파일명은 `quick_<detector_type>.json` 또는 `full_<detector_type>.json`이다. 공통 OFF를 중복하지 않도록 여섯 파일 모두 ON만 돌린다.
`threshold` 열은 규칙 탐지기용 거리다. 잔차별 CUSUM의 기준은 `summary.json`의 `definitions.residual_thresholds`에 있다.

## 테스트

```bash
npm run test:py                                   # 시뮬레이터·COLREG·회피·AIS·실험·로그·서버·api(DB 없이)
node --test tests/web/unit/                       # 브라우저 모듈 단위 테스트(로그 형식, 실시간 수신, 내보내기, api 창구)
npm install && npm run test:e2e                   # 화면 E2E(Playwright, 설치된 Chrome 사용, api는 끊고 미리 계산한 데이터로)
npm test                                          # 셋 다
SPOOFGUARD_TEST_DB="dbname=postgres" npm run test:py                  # + PostgreSQL 통합 시험(임시 DB를 만들고 지운다)
SPOOFGUARD_E2E_API=http://127.0.0.1:8791 npx playwright test api.spec   # + 떠 있는 api로 화면 시험
```

자세한 구성은 [tests/web/README.md](tests/web/README.md).

## 구성

| 경로 | 역할 |
|---|---|
| `python/spoofguard/sim.py` | 시뮬레이터 핵심. 실행 여러 개를 numpy 배열로 한꺼번에 계산하고 v2 로그를 만든다 |
| `python/spoofguard/scenarios.py` | 시나리오(가상: 정면 조우·횡단·추월·다중 선박·암초 유도, 실제: 뉴욕항·금문교, 로컬: 외레순 횡단)와 타선 항적. `CORE`는 보정·학습에 쓰는 가상 시나리오 |
| `python/spoofguard/dynamics.py` | 자선 운동(Nomoto 1차 선회, 타기 한계, 자동조타기, 속력 지연, 바람 압류) |
| `python/spoofguard/environment.py` | 해도: 가상 해도(육지·암초·침몰선·양식장·부표)와 실제 해도 격자(RasterChart), 수심, 위험물 거리, 조류장, 바람 돌풍 |
| `python/spoofguard/charts/`, `samples/` | 실제 해도(NOAA ENC를 구운 격자), 지형 없는 격자 `oresund_flat`, AIS 샘플(가상 부산항, NOAA 실제 기록 뉴욕항·금문교). 외레순 표본은 저장소에 없다 |
| `python/tools/` | 실제 자료 만드는 도구: `enc_chart.py`(ENC → 해도), `ais_sample.py`(NOAA AIS → 샘플), `dma_sample.py`(덴마크 AIS → 로컬 샘플), 측정 도구 `long_runs.py`(실행 길이별 사고율). 패키지에는 들어가지 않는다 |
| `python/spoofguard/colreg.py` | 조우 유형 판정(제13~17조)과 자선의 규칙 위반 감시(참 위치 기준) |
| `python/spoofguard/avoidance.py` | COLREG를 따르는 규칙 기반 회피(자선이 믿는 위치 기준) |
| `python/spoofguard/ais.py`, `samples/` | AIS CSV 읽기(NOAA 형식), 위경도↔ENU, 항적 보간, 가상 AIS 샘플 |
| `python/spoofguard/detectors.py`, `calibrate.py` | 탐지기(규칙·CUSUM·결합·ML)와 오경보 예산 보정(`detector_params.json`) |
| `python/spoofguard/plugins.py`, `python/examples/plugins/` | 탐지기 플러그인 인터페이스(관측, 등록, 보정, `bench` 명령)와 예제 플러그인 |
| `python/spoofguard/baselines.py`, `python/tools/tune_baseline.py` | 기준 탐지기(칼만 필터 혁신 검정) 플러그인과 그 설계값을 고르는 도구 |
| `python/tools/sensitivity.py` | 민감도 분석: 센서와 조류 설정을 하나씩 바꿔 고정 임계값과 재보정 임계값으로 탐지기를 비교 |
| `python/tools/threat_bounds.py`, `long_block.py` | 위협 모델의 탐지 한계 식 확인: CUSUM 닫힌 식과 탐지기 코드, 흉내 한계와 잰 탐지 한계, 실측 넓은 바다의 가속 위조 시험. `long_block.py`는 긴 구간 지표를 초마다 셈하고 다른 항해로 임계값을 정해 경보 시각을 잰다 |
| `python/tools/onboard_cal.py` | 배 위에서 임계값을 맞추는 규칙을 실측 열두 항해로 잰다: 고정 임계값, 같은 항해의 지난 6시간으로 정한 임계값, 경보에 따라 수준을 옮기는 규칙, 적응 임계값과 고정 임계값을 함께 쓰는 조합, 해도의 항만 구역에서 임계값을 미리 올리는 규칙의 오경보와 탐지, 임계값을 미리 올려 두는 공격(길들이기) |
| `python/tools/post_alarm.py` | 경보 뒤 대응을 실측 열두 항해로 잰다: 추측항법으로 넘어간 뒤의 위치 오차(시작점 여섯 가지), 오경보 뒤와 위조를 잡은 뒤의 차이, 기준점의 나이, GNSS로 돌아가는 검사 |
| `python/tools/frame_split.py` | 변침과 변속 때의 오경보를 실측 열두 항해로 잰다: 겉보기 조류가 땅의 좌표와 배의 좌표 가운데 어디에서 유지되는지, 배의 좌표로 본 CUSUM, 두 좌표가 함께 넘을 때만 경보하는 규칙, 배에 붙은 오차를 지난 자료로 맞춰 빼는 보정 |
| `python/tools/manoeuvre_gate.py` | 변침과 변속 구간을 따로 다루는 규칙을 실측 열두 항해로 잰다: 자이로와 속력계로 만든 변침 표시, 그동안 누적을 멈추거나 끝날 때 탐지기를 다시 시작하는 규칙, 오경보 수를 맞춘 비교와 다른 항해로 고른 임계값, 변침에 맞춰 시작하는 위조 |
| `python/tools/gate_check.py` | 변침 구간에서 탐지기가 쉬는 동안의 위치 검사를 실측 열두 항해로 잰다: 표시가 켜진 동안 GNSS 이동을 추측항법과 견주는 검사, 재획득 검사의 허용값과 다른 항해로 고른 허용 속도, 변침에 맞춰 시작하는 위조 |
| `python/tools/spoof_replay.py` | 실제로 송신된 느린 위조(Jammertest 2025)를 받은 수신기의 위치 기록을 실측 열두 항해에 얹어 직선 드리프트 모형과 견준다: 기록의 속도와 잡음, 굽은 궤적과 수신기 거동의 효과, 위조가 시작되는 순간, 탐지기 넷 |
| `python/tools/takeover_replay.py` | 실제 위조 시험(JammerTest 2024)에서 서 있는 수신기가 뜀 없이 끌려간 구간 셋을 재고 실측 열두 항해에 얹는다: 끌린 길이와 속도, 끝점이 같은 직선과 떨림을 뺀 꺾은선과의 비교, 끌려가는 동안의 탐지율, 탐지기 넷 |
| `python/tools/roc_curves.py` | 같은 오경보율에서 탐지기를 견준다(실측 열두 항해): 해역마다 오경보율 1%, 5%, 10%에 맞춘 임계값의 탐지율과 90% 탐지 속도, 다른 항해로 잡은 임계값, 모형 선택에 쓰지 않은 항해로 본 ML |
| `python/tools/ground_speed.py` | 속력계 VBW 문장의 대지 속도 칸을 네 항해로 검증한다: GNSS와 독립인지 보는 표지, 대지 속도로 추측 항법을 했을 때의 오경보와 탐지 |
| `python/tools/tide_forecast.py` | 조류 모형(NOAA SSCOFS 현황 분석장)의 유속을 추측 항법에 더한다: 받을 파일 계획, 내려받기, 같은 오경보율에서 본 탐지 비교 |
| `python/tools/steer_replay.py` | 조타 되먹임이 있는 실측 재생: 시뮬레이터의 선체 모형과 자동조타가 위조된 위치를 따라가게 하고, 경보 시각과 배가 항적에서 벗어난 거리를 잰다 |
| `python/tools/clock_check.py` | 실측 트랙의 시계 어긋남 점검: 선수 방위 변화와 GNSS 침로 변화가 가장 잘 맞는 시간 차를 잰다 |
| `python/tools/paper_figures.py` | 원고의 그림 네 개를 결과 파일에서 만든다: 모의 탐지율 곡선, 해역별 실측 탐지율, 항해별 오경보율, 기록된 위조 궤적. pgfplots 소스를 `paper/figures/`에 쓰고 tectonic으로 PDF를 만든다 |
| `python/tools/scs_nav.py`, `real_validate.py`, `real_pool.py` | 실측 항해 기록: NOAA SCS 원자료를 1 Hz 트랙으로 바꾸고(기록 장치의 시계 오차를 바로잡는다), 실측 창의 오경보와 합성 위조 탐지율을 재고, 해역 종류별로 모은다 |
| `python/spoofguard/ml.py`, `ml_model.json` | ML 탐지기: 60 s 창 특징, 데이터셋, numpy 로지스틱 회귀 학습·추론, 가중치 JSON(서버 DB에 버전으로 등록) |
| `python/spoofguard/sweep.py` | 탐지 한계 곡선(같은 오경보 예산에서 탐지기별 비교) |
| `python/spoofguard/attacks.py` | 가상 공격자: 공격 방식 설명, 공격 시나리오(의도를 담은 조합), 공격 방식 × 탐지기 평가. 뷰어 카탈로그 `data/attacks.json` |
| `python/spoofguard/sensor_spoof.py` | 자이로와 속력계 위조: 설정 검사와 계산. 설정 형식은 [docs/attacks.md](docs/attacks.md) |
| `python/spoofguard/compare.py` | 탐지기 5종 비교 실험: Wilson 구간, 정확 McNemar(Holm 보정), 보고서 |
| `python/spoofguard/experiments.py`, `python/experiments/` | 실험 자동화와 설정 예시 |
| `python/spoofguard/logio.py` | 로그 v1→v2 변환, 검증, JSON·NDJSON·CSV |
| `python/spoofguard/server.py` | WebSocket 중계(외부 프로그램이 쓰는 NDJSON 파일을 생중계). api의 `/ws`가 이것을 쓴다 |
| `python/spoofguard/api/`, `worker.py` | 서버: FastAPI api(계산·캐시·작업·통계·Portal 신원), DB 스키마(`api/migrations/`), 작업 worker |
| `src/engine.js`, `src/lab.js` | 서버 api 창구, 서버 작업·실험·통계 화면 |
| `src/main.js`, `src/scene.js`, `src/chart3d.js`, `src/charts.js`, `src/log.js` | 화면, Three.js 장면, 3D 해도, 차트, 로그 정규화 |
| `src/logfmt.js`, `src/live.js`, `src/export.js` | 로그 형식 변환, 실시간 수신, 내보내기 |
| `data/` | `precompute`로 만든 기본 리플레이(시나리오 7 × 기본 위조 3 × 회피 켬/끔), 공격 시나리오 리플레이, 곡선 7개, 공격 카탈로그 |
| `tests/web/` | 브라우저 단위 테스트와 E2E |
| `docker/`, `compose.yaml`, `compose.portal.yaml`, `scripts/` | frontend·api 이미지, compose 구성(로컬·Portal 공개), 배포·링크 발급 스크립트 |

## 시뮬레이션 가정

- 자선 40 m, 흘수 3 m, 명령 속력 6 m/s(11.7 kn), 계획 항로는 정북 직선. 위치는 GPS(경보 후에는 추측항법)를 믿고 항로를 따라간다.
- 선박 운동: 자동조타기(PD) → 타(±35°, 초당 2.3°) → Nomoto 1차 선회(K 0.12, T 13 s). 선회·맞바람에 속력이 줄고, 바람 옆 성분만큼 압류된다. 전타 선회 지름 약 120 m.
- 해도: 가상 항만 접근 수로(서쪽 해안, 동쪽 섬, 암초 3곳, 침몰선, 양식장, IALA B 부표). 흘수보다 얕거나 장애물 안이면 좌초하고 4 s 시간상수로 멈춘다.
- 조류: 수로 방향 창조류(가운데 0.35 m/s, 가장자리로 갈수록 약함) + 곶 뒤 소용돌이 + 0.2 m/s 배경 조류와 느린 변동 + 10~50 s 구간 조류 변화(자연 교란). 바람: 평균 9 m/s(300°에서) + 돌풍. 추측항법은 조류와 압류를 모른다. 경보 뒤에는 GPS를 믿던 동안 추정한 겉보기 조류(조류 + 압류)를 더한다.
- 공격자는 지정한 타선(또는 암초 유도에서는 암초) 반대쪽으로 GPS 위치를 틀어서, 자동항법이 자선을 그쪽으로 끌고 가게 만든다.
- 탐지기: 규칙(잔차가 임계값을 5초 연속 넘음), CUSUM(겉보기 조류 변화 누적), 결합(둘 중 먼저). 기본은 결합. 임계값은 위조 없는 실행의 오경보 5% 예산으로 보정한다([docs/detector-design.md](docs/detector-design.md)). 실제 해역 뉴욕항, 금문교는 그 해역의 평가 길이로 따로 보정한 값을 쓴다. 경보 후에는 GPS를 버리고, 위조가 시작되기 전으로 추정한 시점의 위치와 겉보기 조류에서 추측항법으로 항해한다([detector-design.md §10](docs/detector-design.md)). 경보 없이 GPS가 끊기면 탐지 필터의 조류 지연을 뺀 위치에서 추측항법을 시작한다(§11.6).
- 교란 프로필: 시연용 고정(`fixed`)과 평가용 무작위(`random`: 조류·변화 구간·GPS 튐·센서 오차·위조 시작과 방향을 시드마다 뽑음). 탐지 한계 곡선과 보정은 무작위 프로필을 쓴다.
- 충돌 회피: 안전 거리 220 m, 300 s 안의 위험만 본다. 자선의 위치와 대지침로·속력(30 s 위치 변화)은 **자선이 믿는 값**을 쓰므로 위조되면 회피도 속는다. 타선은 피하지 않고, 타선의 이동 방향은 AIS COG를 쓴다.
  GPS 잡음만으로 움직이지 않도록, 위협이 TCPA에 비례한 여유(0.2 m/s × TCPA)를 둬도 남거나 항로 침로로 예측해도 남고 그 상태가 10 s 이어질 때만 시작한다. TCPA 120 s 안에서는 DCPA 150 m 안일 때만 새로 시작한다(늦은 변침은 타선 선수로 파고든다).
  대가: 이 여유 안의 위협(TCPA 180 s면 DCPA 184~220 m)은 일부러 넘기므로 COLREG 감시기의 제16조 위반이 는다(위조 없는 100회당 횡단 0건 → 25건, 추월 2건 → 24건). 횡단 충돌은 늘지 않지만 최소 거리가 246 m에서 188 m로 준다. 마지막 순간 동작도 10 s 확인을 거쳐, 가까이서 갑자기 나타난 타선에는 늦다.
  한계: 시작한 회피는 대상이 지나간 뒤에도 항로 침로가 안전해질 때까지 이어지고, 그동안 다른 타선은 재계획으로만 다룬다. 복귀 중 두 번째 타선을 만나면 침로 명령이 떨릴 수 있고, 드물게 회피가 없던 충돌을 만든다(위조 없는 18,000 실행에서 2건, 게이트 전 6건). 또 마지막 순간 동작은 확인된 위협 안에서 DCPA 순간값으로 정하므로, 믿는 DCPA가 한 스텝만 150 m 밑으로 내려가도 큰 변침이 시작될 수 있다(회피가 없던 충돌을 만들기 쉬운 격자 3칸, 36,000 실행에서 9건). 이 순간값에 지속 조건을 걸면 좌현 횡단이 크게 나빠져(2건 → 74건) 그대로 뒀다.
  위험물 회피도 믿는 위치 기준이다(250 m 앞을 보고 180 m 여유로 우현 먼저 15~60° 변침). 그래서 위조되면 암초를 못 보고 지나치다 좌초한다.
- COLREG 판정은 참 위치로 한다. 조우 유형은 위험이 사라질 때까지 고정하고, 제13~17조 위반을 (실행, 타선, 조항)마다 한 번 센다.
- 충돌은 거리 50 m 이내. 충돌한 두 선박은 15 s 시간상수로 감속하며 조류에 떠밀린다. 근접 위험은 200 m 이내(탐지 한계 곡선의 근접 위험 비율에는 좌초도 넣는다).
- 다중 선박 시나리오는 가상 AIS 샘플(부산항 접근, 5척)을 쓴다. 실제 AIS 기록은 뉴욕항·금문교 시나리오(NOAA, 2023-06-01)와 로컬 외레순 시나리오(DMA, 2025-03-12)에 있다.

## 로그 형식

v2 로그(`spoofguard.log/2`)는 [docs/design-v2.md](docs/design-v2.md) §2, NDJSON·WebSocket 메시지는 §3에 있다.
v1 로그(타선 한 척)도 그대로 읽는다. `python -m spoofguard log convert`로 형식을 바꾸고 `log validate`로 검사한다.

## 라이선스와 인용

코드는 MIT 라이선스다([LICENSE](LICENSE), 저작권자 StudiedPeople). 저장소에 든 해도와 AIS 자료의 출처와 조건, 실행할 때 받는 라이브러리의 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에 있다.
연구에 쓰면 [CITATION.cff](CITATION.cff)의 정보로 인용한다.
