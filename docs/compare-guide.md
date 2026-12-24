# 비교·통계 코드 안내

S3에서 새 탐지기를 비교 표와 그래프에 넣을 때 보는 문서다. 보고서가 만들어지는 흐름, 통계의 뜻, 고칠 위치를 정리한다.

`compare.py`를 처음 읽는다면 [코드 설명 3절](code-walkthrough.md#3-comparepy-탐지기를-공정하게-비교한다)을, 다른 모듈과의 관계는 [모듈 지도](module-map.md)를 먼저 본다. 이 문서는 그 두 문서에 없는 자세한 내용을 다룬다.

## 결론

- 새 탐지기는 먼저 **플러그인**으로 만들고 `bench` 명령으로 비교한다. 기존 코드를 고치지 않아도 비교 표에 들어간다.
- 웹의 탐지 한계 곡선에는 플러그인이 자동으로 나오지 않는다. 그래프에는 따로 작업이 필요하다.
- 새 탐지기가 GPS, 자이로, 속력계 말고 다른 센서를 쓰면 플러그인에 넘기는 값(`Observation`)부터 늘려야 한다.

## 보고서가 만들어지는 흐름

```mermaid
flowchart TD
  A["compare 명령<br/>compare.main"] --> B["run_compare"]
  P["bench 명령<br/>plugins.bench"] -->|"보정한 뒤 VARIANTS에 플러그인을 더함"| B
  B -->|"시나리오마다"| C["sweep.variant_runs"]
  C --> D["sim.run_batch"]
  D --> E["detectors.Detector"]
  B --> F["비율과 구간: _prop, wilson"]
  B --> G["짝 비교: mcnemar, holm"]
  F --> H["write_outputs"]
  G --> H
  H --> I["compare.json, summary.csv,<br/>mcnemar.csv, report.md"]
```

1. `main`이 명령줄 옵션을 읽는다. ML 모델 파일이 없으면 ML을 뺀다.
2. `run_compare`가 시나리오마다 `variant_runs`를 불러 드리프트(서서히 틀기)와 위조 없는 실행을 얻는다. 점프 위조는 `run_compare`가 `run_batch`를 직접 불러 돌린다.
3. 실행 결과를 탐지기별 지표(`variants`)와 짝 비교(`pairs`)로 정리한다.
4. `write_outputs`가 파일 네 개를 쓴다. `report.md`의 글은 `report_md`가 만든다.

`compare`는 표만 만들고 그래프는 만들지 않는다.

## sweep.py

| 이름 | 역할 |
|---|---|
| `VARIANTS` | 비교할 탐지기 5종의 목록 |
| `RATES` | 위조 속도 13개 |
| `CURVE_SEED0` | 비교 시드의 시작(1001) |
| `variant_runs` | 모든 탐지기를 같은 시드와 교란으로 돌린다. `compare`와 웹 곡선이 함께 쓴다 |
| `limit_curve` | 시나리오 하나의 탐지 한계 곡선. 웹 그래프의 자료다 |

`variant_runs`는 세 묶음을 돌려준다.

| 묶음 | 내용 | 배열 모양 |
|---|---|---|
| `off` | 위조 있음, 탐지기 끔 | 속도, 시드 |
| `on` | 위조 있음, 탐지기 켬 | 속도, 탐지기, 시드 |
| `clean` | 위조 없음, 탐지기 켬 | 탐지기, 시드 |

위조가 시작된 뒤 난 경보만 탐지로 센다. 오경보율은 `clean`에서 경보가 난 비율이다.

## compare.py의 통계

| 방법 | 함수 | 답하는 질문 |
|---|---|---|
| Wilson 95% 구간 | `calibrate.wilson`(`_prop`이 부름) | 이 탐지율은 얼마나 정확한가 |
| 정확 McNemar 검정 | `mcnemar` | 같은 실행에서 두 탐지기의 차이가 우연인가 |
| Holm 보정 | `holm` | 여러 짝을 한꺼번에 비교해도 차이가 있다고 할 수 있는가 |

**McNemar**는 한쪽만 탐지한 실행만 본다. A만 탐지한 횟수와 B만 탐지한 횟수가 한쪽으로 많이 치우치면 p가 작아진다. 두 탐지기가 같은 시드와 교란을 겪기 때문에 쓸 수 있다.

**Holm**은 사각지대 탐지(0.3~0.8 m/s)와 오경보에 각각 적용한다. 속도별 p값(`mcnemar.csv`의 `rate=...` 행)은 보정하지 않으므로 그 값으로 우세를 판정하지 않는다.

보고서의 "우세"는 사각지대 탐지의 Holm p가 0.05보다 작을 때 붙고, 탐지율만 본다. 오경보도 함께 봐야 한다.

Wilson 구간과 McNemar는 실행을 서로 독립으로 본다. 실제로는 같은 시드를 여러 속도와 시나리오에서 쓴다. 이를 반영한 결과는 `tools/resample.py`로 구한다([resampling.md](resampling.md)).

## 새 탐지기를 넣을 위치

### 방법 1. 플러그인(권장)

1. `python/spoofguard/baselines.py`의 `KalmanNis`를 본보기로 `DetectorPlugin`을 상속한 클래스를 만든다. 새 파일에 둬도 된다.
2. `reset`에서 상태를 만들고, `step`에서 실행마다 점수 하나를 돌려준다. 클수록 위조가 의심된다는 뜻이다.
3. `python/` 폴더에서 비교한다.

```bash
../.venv/bin/python -m spoofguard bench --plugin 모듈:클래스 --seeds 200 -o ../results/bench-new
```

`bench`가 5% 오경보 예산으로 임계값을 맞추고, 내장 5종과 함께 비교 보고서를 쓴다. `--seeds`의 기본값은 40이므로 기준선과 맞추려면 200을 준다. 작성법은 [plugins.md](plugins.md)에 있다.

직접 해 보기(1분 안팎). 이미 있는 칼만 플러그인을 작은 조건으로 돌린다.

```bash
../.venv/bin/python -m spoofguard bench --plugin spoofguard.baselines:KalmanNis --seeds 5 --scenarios headon --calibrate-seeds 100 --regions -o ../results/bench-try
```

`report.md`의 제목이 "탐지기 6종 비교 보고서"로 바뀌고 표에 칼만 필터가 한 줄 늘어난다. 시드가 적어 명령이 도는지만 확인하는 용도다.

플러그인을 `sweep.VARIANTS`에 직접 적지는 않는다. 등록과 보정은 `bench`가 하므로, 다른 명령에서는 "알 수 없는 탐지기" 오류가 난다.

`step`이 받는 센서 값은 GPS 위치와, 자이로와 속력계로 만든 속도뿐이다. 레이더나 AIS 같은 값을 쓰려면 다음 세 곳을 함께 고친다.

- `plugins.Observation`: 필드를 더한다.
- `detectors.Detector.update`, `_plugin_step`: 값을 받아 넘긴다.
- `sim.run_batch`: 센서 값을 만들어 `update`에 준다.

### 방법 2. 내장 탐지기

웹과 API에서도 골라 쓸 탐지기로 정했을 때만 한다.

| 위치 | 할 일 |
|---|---|
| `detectors.py`의 `TYPES`, `_FALLBACK` | 이름과 기본 임계값을 더한다. `TYPES`는 순서가 종류 번호이므로 맨 뒤에 넣는다 |
| `detectors.py`의 `thresholds_for`, `Detector.update` | 임계값을 고르고 경보를 판정한다. `update`의 두 `np.select`에 모두 넣는다. 빠뜨리면 오류 없이 결합 탐지기처럼 움직인다 |
| `plugins.py`의 `BUILTIN` | 플러그인이 같은 이름을 쓰지 못하게 한다 |
| `calibrate.py`의 `_clean_stats`, `_pick`, `_validate` | 오경보 예산에 맞춰 보정한다 |
| `sweep.py`의 `VARIANTS` | 비교 목록에 더한다 |
| `compare.py`의 `_cfg`, `report_md` | 보고서의 "설정" 칸에 임계값을 쓴다 |
| `api/app.py`, `api/tasks.py` | `("rule", "cusum", "fused", "ml")`로 적힌 목록을 늘린다 |
| `index.html`, `src/main.js`, `src/lab.js` | 선택 버튼, 이름, 색을 더한다 |
| `tests/test_compare.py` | 탐지기 5종, 짝 10개로 적힌 값을 고친다 |

`VARIANTS`는 공격 평가(`attacks.py`), 민감도 분석(`tools/sensitivity.py`), 서버의 실행 수 계산(`api/tasks.py`)도 쓴다. 한 줄을 더하면 이 결과들도 바뀐다.

임계값만 다른 변형도 `VARIANTS`로 넣을 수 있지만, `threshold`는 규칙과 결합의 거리 임계값에만 쓰인다. CUSUM의 `h`와 ML의 `z`는 `VARIANTS`에 적어도 무시된다.

## 그래프에 넣기

| 그래프 | 자료 | 새 탐지기를 넣으려면 |
|---|---|---|
| 웹의 탐지 한계 곡선 | `sweep.limit_curve`(서버) 또는 `data/curve/*.json` | 기본 목록이 `VARIANTS`다. `src/main.js`의 `VARIANT_COLORS`에도 색을 더한다. 없으면 결합과 같은 색으로 그려진다 |
| 원고 그림 | `results/resample/sim.json` 등 | `tools/paper_figures.py`를 고친다 |

API 서버는 플러그인을 불러오지 않는다. 플러그인 상태로 그래프가 필요하면 `bench`가 쓴 `summary.csv`로 따로 그리는 것이 가장 간단하다. 탐지기와 속도별 탐지율, 95% 구간이 들어 있다.

## 탐지기를 더하면 바뀌는 값

칼만 플러그인을 더해 확인했다(시나리오 2개, 시드 20개).

| 값 | 결과 |
|---|---|
| 기존 5종의 탐지율, 오경보, 지연 | 바뀌지 않음 |
| 기존 짝의 보정 전 p값 | 바뀌지 않음 |
| 기존 짝의 Holm p값 | 바뀔 수 있음. 짝이 10개에서 15개로 늘기 때문이다 |

그래서 기준선과 견줄 때는 탐지율, 오경보, 보정 전 p값을 맞춰 보고, 판정에는 새 탐지기를 넣은 보고서의 Holm p값을 쓴다.

## S3 전에 정할 것

- 새 탐지기가 쓰는 센서. `Observation`을 늘려야 하는지가 여기서 정해진다.
- 표만 필요한지, 웹 그래프에도 넣을지.
- 성공 기준. 예: CUSUM보다 사각지대 탐지율이 높고, 오경보는 5% 예산 안.
