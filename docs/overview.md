# 핵심 파일과 흐름

처음 보는 사람을 위한 짧은 안내다. 파일별 전체 목록은 [README의 구성](../README.md#구성)에 있다. 모듈 사이의 관계와 새 기능을 넣는 곳은 [모듈 지도](module-map.md)에 있다.

## 한 줄 요약

무인선박의 GPS 위치를 가짜로 바꿨을 때, 탐지기가 얼마나 빨리 알아채고 배가 사고를 피하는지 재는 시뮬레이터다. 계산은 모두 Python이 하고, 브라우저는 결과를 그린다.

## 전체 흐름

```mermaid
flowchart TD
  V["브라우저<br/>src/main.js, src/lab.js"] --> A["API 서버<br/>api/app.py"]
  A -->|"바로 계산"| S["시뮬레이터<br/>sim.py"]
  A -->|"오래 걸리는 작업 등록"| D[("PostgreSQL")]
  D --> W["작업 처리<br/>worker.py"]
  W --> E["실험, 비교<br/>experiments.py, compare.py"]
  E --> S
  S --> T["탐지기<br/>detectors.py, ml.py"]
```

- 리플레이 한 번과 작은 탐지 한계 곡선은 API 서버가 바로 계산해 돌려준다.
- 큰 곡선, 실험, 탐지기 비교처럼 오래 걸리는 계산은 DB에 작업으로 등록한다. `worker.py`가 하나씩 꺼내 계산하고 결과를 DB에 넣는다.
- API 서버가 없으면 화면은 `data/`에 미리 계산해 둔 결과를 보여 준다.

## 시뮬레이션 1초 동안 일어나는 일

`sim.py`의 `run_batch`가 아래 순서를 1초마다 반복한다.

1. 조류, 바람, 다른 배의 위치를 정한다(`environment.py`, `scenarios.py`).
2. 공격자가 GPS 위치를 밀거나 GPS를 끊는다(공격 방식의 설명과 시나리오는 `attacks.py`).
3. 탐지기가 GPS 위치를 추측항법 위치와 비교한다(`detectors.py`). 추측항법은 자이로의 방향과 속력계의 속력을 더해 가며 위치를 셈하는 방법이다.
4. 경보가 나면 탐지기를 켠 배는 GPS를 버리고 추측항법으로 항해한다. 탐지기를 끈 배는 위조된 GPS를 계속 믿는다.
5. 배가 믿는 위치로 항로를 따라가고 충돌을 피한다(`avoidance.py`). 충돌과 항법 규칙 위반은 실제 위치로 판정한다(`colreg.py`).
6. 배를 움직이고, 다음 1초에 쓸 자이로와 속력계 값을 만든다(`dynamics.py`, `sim.py`).

## 쓰는 센서

| 센서 | 사용 | 쓰는 곳 |
|---|---|---|
| GPS | 사용 | 위조 대상이자 평소의 위치 |
| 자이로(뱃머리 방향) | 사용 | 추측항법, ML 특징 |
| 속력계(물에 대한 속력) | 사용 | 추측항법, ML 특징 |
| AIS | 다른 배의 움직임에만 사용 | 충돌 회피, 유령 선박 공격 |
| 레이더 | 아직 사용하지 않음 | 연구 범위에 포함. 위치 확인, AIS와 대조할 예정 |
| 측심기(수심) | 아직 사용하지 않음 | 연구 범위에 포함. 해도 수심과 맞춰 위치를 확인할 예정 |
| 이웃 선박 정보 | 아직 사용하지 않음 | 연구 범위에 포함. 여러 배가 함께 위조를 확인할 예정 |

시뮬레이터의 자이로와 속력계 값은 오차를 넣어 만든 값이다. 실제 배(NOAA 조사선)의 GPS, 자이로, 속력계 기록으로도 탐지기를 검증했다([real-data.md](real-data.md)). 센서마다 알려 주는 것과 한계는 [센서 근거별 가정과 한계](sensor-assumptions.md)에 있다.

## 먼저 볼 파일

| 순서 | 파일 | 볼 것 |
|---|---|---|
| 1 | [sim.py](../python/spoofguard/sim.py) | `run_batch`: 위의 1초 반복 |
| 2 | [detectors.py](../python/spoofguard/detectors.py) | `Detector.update`: 규칙, CUSUM, 결합, ML의 경보 판정 |
| 3 | [attacks.py](../python/spoofguard/attacks.py) | 공격 방식과 공격 시나리오 |
| 4 | [calibrate.py](../python/spoofguard/calibrate.py), [compare.py](../python/spoofguard/compare.py) | 오경보 비율을 맞춘 뒤 탐지기를 비교하는 방법 |
| 5 | [api/app.py](../python/spoofguard/api/app.py), [worker.py](../python/spoofguard/worker.py) | 요청과 작업 처리 |
| 6 | [src/main.js](../src/main.js), [src/lab.js](../src/lab.js) | 리플레이 화면, 실험 화면 |

`python/tools/`는 실제 항해 기록을 분석하는 도구 모음이다. 시뮬레이터와 웹을 이해하는 데는 필요 없으므로 나중에 봐도 된다.

`sim.py`, `detectors.py`, `compare.py`, `src/`를 읽는 순서와 짚을 점은 [코드 설명](code-walkthrough.md)에 있다.

실행 방법은 [README의 실행](../README.md#실행)에 있다.
