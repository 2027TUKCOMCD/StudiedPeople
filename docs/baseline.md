# 기존 탐지기 5종의 기준선

새 탐지기가 기존보다 나아졌는지 말하려면 같은 조건에서 잰 기존 결과가 있어야 한다. 그 결과를 `baseline/`에 고정했다.

## 결과

가상 시나리오 5개, 시나리오마다 시드 200개, 실행 88,000개다. 전체 표는 [baseline/report.md](../baseline/report.md)에 있다.

| 탐지기 | 오경보 | 90% 탐지 하한 | 0.3~0.8 m/s 위조 탐지 |
|---|---|---|---|
| 규칙 35 m (보정 전) | 2.0% | 1.2 m/s | 10.2% |
| 규칙 (보정) | 5.6% | 1.2 m/s | 16.8% |
| CUSUM (보정) | 2.2% | 0.4 m/s | 89.4% |
| 결합 (보정) | 3.1% | 0.5 m/s | 84.6% |
| ML (보정) | 3.5% | 0.5 m/s | 78.8% |

- 오경보: 위조가 없는데 경보한 실행의 비율. 낮을수록 좋다.
- 90% 탐지 하한: 이 속도 이상의 위조를 모두 90% 이상 잡는 가장 느린 속도. 낮을수록 좋다.

## 조건

| 항목 | 값 | 정하는 곳 |
|---|---|---|
| 비교 시드 | 1001~1200 | 시작은 `sweep.CURVE_SEED0`, 개수는 `--seeds` |
| 시나리오 | headon, crossing, overtaking, reef, multi | `--scenarios` |
| 교란 | `random`(평가용 무작위) | `--profile` |
| 충돌 회피 | 켬 | `--no-avoid`를 주지 않음 |
| 위조 속도 | 0.1~3.0 m/s, 13개 | `sweep.RATES` |
| 오경보 예산 | 5% | `detector_params.json` |

실제 해역(`nyc`, `sf`)과 좁은 수로 교란(`channel`)은 이 기준선에 없다.

## 파일

| 파일 | 내용 |
|---|---|
| `baseline/config.json` | 실행 조건 |
| `baseline/manifest.json` | 만든 명령, 코드 커밋, 임계값과 ML 모델 파일의 해시, Python과 numpy 버전 |
| `baseline/compare.json` | 전체 결과 |
| `baseline/summary.csv` | 탐지기와 위조 속도별 탐지율, 지연 |
| `baseline/mcnemar.csv` | 탐지기 짝 비교 |
| `baseline/report.md` | 사람이 읽는 보고서 |

`results/`는 `.gitignore`에 있어 커밋되지 않는다. 그래서 기준선은 `baseline/`에 둔다.

## 다시 확인하기

준비는 한 번만 한다(저장소 맨 위 폴더에서).

```bash
python3 -m venv .venv
.venv/bin/pip install -r python/requirements.txt
```

확인은 `python/` 폴더에서 한다. CPU 코어 2개인 컴퓨터에서 약 3분 걸렸다.

```bash
cd python
../.venv/bin/python tools/baseline.py check
```

Windows에서는 `python -m venv .venv`로 만들고 `.venv/bin/` 대신 `.venv\Scripts\`를 쓴다.

"기준선과 같습니다"가 나오면 된다. 다르면 달라진 항목이 나온다. 횟수는 정확히 같아야 하고, 실수는 상대 오차 1e-9까지 같다고 본다. 생성 시각, 걸린 시간, numpy 버전은 비교하지 않는다.

## 기준선을 바꿀 때

시뮬레이터, 임계값(`detector_params.json`), ML 모델(`ml_model.json`)을 바꾸면 결과도 달라질 수 있다. 팀에서 바꾸기로 정했을 때만 코드를 커밋한 뒤 `tools/baseline.py make --force`를 실행하고, PR에 이유를 적는다.

## 기존 보고서와 다른 점

[detector-comparison.md](detector-comparison.md)는 2026-12-10에 같은 조건으로 만든 보고서다. 짝 비교의 횟수는 모두 같고, 백분율 일곱 칸의 끝자리만 1씩 다르다. 그 뒤 커밋 `8f14f3f`에서 반올림 방식을 고쳤기 때문이다. 예를 들어 25/1000(2.5%)을 예전에는 2%, 지금은 3%로 쓴다. 인용할 때는 `baseline/`의 값을 쓴다.
