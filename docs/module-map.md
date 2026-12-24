# 모듈 지도

어느 파일이 무엇을 만들어 어디로 넘기는지, 새 기능은 어디에 넣는지 정리한 한 장짜리 지도다. 처음 본다면 [핵심 파일과 흐름](overview.md)을 먼저 읽는다.

## 데이터 흐름

```mermaid
flowchart TD
  ENV["시나리오와 해도<br/>scenarios.py, environment.py"] --> SIM
  SIM["시뮬레이터<br/>sim.py run_batch"] -->|"실제 위치, 방향, 속력"| SEN["센서 값과 GPS 위조<br/>sim.py run_batch 안"]
  SEN -->|"gps, vel_meas"| DET["탐지기<br/>detectors.py, ml.py"]
  DET -->|"추정 위치, 점수, 경보"| SIM
  SIM -->|"위조 없는 실행의 통계"| CAL["보정<br/>calibrate.py"]
  CAL -->|"임계값<br/>detector_params.json"| DET
  SIM -->|"같은 시드의 실행 결과"| CMP["비교<br/>sweep.py, compare.py"]
  SIM -->|"리플레이 로그 v2"| VIEW["뷰어<br/>src/"]
  CMP -->|"곡선, 비교표"| VIEW
```

- 한 줄로 끝나는 흐름이 아니다. 탐지기의 추정 위치와 경보가 다음 1초의 항해를 바꾸므로 시뮬레이터와 탐지기는 매 초 값을 주고받는다.
- 보정은 비교보다 먼저 한다. 위조 없는 실행의 5%에서만 경보가 나도록 탐지기마다 임계값을 정해야 비교가 공정하다.
- 뷰어는 계산하지 않는다. API 서버(`api/app.py`)나 `data/`에서 받은 결과를 그린다. 오래 걸리는 비교와 실험은 `worker.py`가 계산한다.

## 모듈과 의존 관계

"가져다 쓰는 모듈"은 코드의 `import`를 그대로 옮긴 것이다. Python 파일은 모두 `python/spoofguard/`에 있다.

| 모듈 | 받는 것 | 내놓는 것 | 가져다 쓰는 모듈 |
|---|---|---|---|
| `scenarios.py`, `environment.py` | AIS 표본, 해도 파일 | 항로, 타선 항적, 수심, 조류 | `ais.py` |
| `sim.py` | 시나리오, 위조 방식, 시드, 탐지기 이름 | `run_batch`: 실행별 결과, `simulate`: 리플레이 로그 | `detectors`, `ml`, `scenarios`, `environment`, `dynamics`, `avoidance`, `colreg`, `sensor_spoof` |
| `sensor_spoof.py` | 자이로와 속력계 위조 설정 | 검사한 설정, 위조된 방향과 속력 | 없음 |
| `detectors.py` | 매 초 `gps`, `vel_meas`(자이로와 속력계로 만든 속도) | 추정 위치, 점수, 경보 시각 | `ml`, `plugins` |
| `ml.py` | 잔차, 겉보기 조류, `vel_meas` | 특징 10개, 경보 확률, `ml_model.json` | 학습할 때만 `sim`, `scenarios` |
| `calibrate.py` | 위조 없는 실행의 통계 최댓값 | `detector_params.json` | `sim`, `detectors`, `ml`, `scenarios` |
| `sweep.py` | 탐지기 변형 목록 `VARIANTS`, 위조 속도 | 탐지 한계 곡선 | `sim`, `detectors`, `calibrate` |
| `compare.py` | `VARIANTS`, 시드 수 | 비교표, 짝 비교, `report.md` | `sweep`, `sim`, `detectors`, `calibrate`, `ml`, `scenarios`, `numfmt` |
| `experiments.py` | `python/experiments/*.json` 설정 | 실험 결과 CSV, JSON, 보고서 | `sim`, `detectors`, `scenarios`, `sensor_spoof` |
| `api/`, `worker.py` | 화면의 요청 | 로그와 결과(JSON), DB 기록 | 위의 계산 모듈 |
| `src/main.js` | 로그, 곡선, 비교 결과 | 리플레이 화면, 실험 화면 | `scene.js`, `charts.js`, `engine.js`, `log.js`, 필요할 때 `lab.js`(실험 화면) |

## 새 기능을 넣는 곳

| 넣을 것 | 넣는 곳 | 함께 바꿀 곳 |
|---|---|---|
| 센서 위조의 새 방식(자이로, 속력계 위조는 이미 있다) | `sensor_spoof.py`의 `MODES`, `amount` | `attacks.py`의 `SENSOR_TYPES`, [attacks.md](attacks.md)의 설정 형식 |
| 자이로 편향의 시간 변화 | `sim.py`의 `_make_noise_random`, `hdg` 배열 | `RANDOM_PROFILE` |
| 새 센서(레이더, 측심기) | `sim.py`의 `run_batch`, `gps`를 만드는 줄 옆 | `Detector.update`의 인자, `plugins.py`의 `Observation` |
| 새 잔차, 잔차별 CUSUM | `detectors.py`의 `Detector.update` | `TYPES`, `_FALLBACK`, `thresholds_for`, `update`의 두 `np.select` |
| ML 입력 | `ml.py`의 `FEATURES`와 `Features.update` | 재학습(`ml dataset`, `ml train`)과 재보정 |
| 탐지기 변형 | `sweep.py`의 `VARIANTS`(`compare.py`는 가져다 쓴다) | `experiments.py`의 `detector_type` |
| 새 임계값 | `calibrate.py`의 `_clean_stats`, `_pick`, `_validate` | `detector_params.json` |
| 화면의 잔차 그래프, 경보 원인 | `sim.py`의 `simulate` 안 `parts`, `src/charts.js`의 `TimeChart.setData` | [design-v2.md](design-v2.md)(로그 형식), `logio.py` |
| DB 테이블 | `api/migrations/`에 다음 번호의 SQL 파일 | `api/tasks.py`, `api/app.py` |

탐지기 하나를 시험만 할 때는 내장 코드를 고치지 않고 [플러그인](plugins.md)으로 넣는 편이 빠르다. 지금 플러그인은 명령줄에서만 쓰고, API와 화면에서는 고를 수 없다.

## 바꿀 때 지킬 것

- 난수를 새로 뽑을 때는 난수열을 따로 만든다(예: `default_rng([seed, 8])`). 이미 쓰는 난수열에서 더 뽑으면 기존 결과가 모두 달라진다. 지금 쓰는 번호는 2, 5, 6, 7이다.
- 새 기능은 끈 상태를 기본값으로 둔다. 껐을 때 결과가 전과 같은지 보는 테스트를 함께 넣는다.
- 새 탐지기 이름을 `TYPES`와 `_FALLBACK`에만 더하면 오류는 없지만 결합 탐지기와 똑같이 움직인다. `thresholds_for`와 두 `np.select`에도 넣고, 결합 탐지기와 결과가 다른지 테스트한다.
- 보정, 비교, 학습에 쓰는 시드는 서로 겹치지 않는다. 구간은 `calibrate.py` 위쪽 주석에 있다.
