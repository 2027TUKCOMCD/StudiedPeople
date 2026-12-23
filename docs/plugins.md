# 탐지기 플러그인

다른 연구자가 자기 GPS 위조 탐지기를 이 시뮬레이터의 내장 탐지기(규칙, CUSUM, 결합, ML)와 같은 조건으로 비교하는 방법을 정리한다(2026-12-10).

같은 조건은 다음 다섯 가지다.

- 같은 시나리오와 같은 시드. 같은 시드는 조류, 바람, GPS 잡음, 위조 시작과 방향이 모두 같다.
- 같은 오경보 예산과 같은 보정 방식(위조 없는 실행 통계의 95% 분위수).
- 같은 경보 뒤 항법. 경보가 나면 내장 기준점 항법(docs/detector-design.md §10)으로 항해한다.
- 같은 GPS 끊김 처리와 재획득 검사.
- 같은 결과 지표: 탐지율, 탐지 지연, 오경보율, 충돌과 근접, 좌초, McNemar 짝 비교.

플러그인은 탐지 규칙만 정한다. 그래서 결과의 차이는 탐지 규칙의 차이다.

## 빠른 시작

예제 플러그인은 `python/examples/plugins/velocity_consistency.py`에 있다. 이 예제는 내장 필터를 쓰지 않는다. GPS와 속력계와 자이로만으로 30 s 창의 겉보기 조류를 계산하고, 느리게 따라오는 기준 조류에서 벗어난 크기를 점수로 낸다.

`python/` 폴더에서 아래 명령을 실행한다.

```bash
python -m spoofguard bench --plugin examples/plugins/velocity_consistency.py:VelocityConsistency --seeds 40 -o results/bench
```

이 명령은 세 가지를 차례로 한다.

1. 플러그인을 불러와 등록한다.
2. 내장 탐지기와 같은 방식으로 임계값을 보정한다. 가상 시나리오는 시드 1~1,000, 실제 해역(뉴욕항, 금문교)은 시드 400001~402000을 쓴다. 검증 시드 50001~50200의 오경보율도 적는다.
3. 내장 탐지기 5종과 플러그인을 비교 시드 1001~1040으로 함께 돌려 보고서를 쓴다.

`results/bench`에 다섯 파일이 생긴다.

| 파일 | 내용 |
|---|---|
| `plugin_params.json` | 보정한 임계값, 검증 오경보율(Wilson 95% 구간). 다음 실행에서 `--params`로 주면 보정을 건너뛴다 |
| `report.md` | 탐지기별 탐지율, 지연, 오경보, 사고를 표로 정리한 보고서 |
| `summary.csv` | 탐지기 × 위조 속도별 탐지율과 지연 |
| `mcnemar.csv` | 탐지기 쌍마다 같은 실행에서의 탐지 차이(정확 McNemar 검정, Holm 보정) |
| `compare.json` | 위 내용 전체 |

보정은 실행 1만 개 정도를 돌려서 몇 분 걸린다. 빨리 확인만 하려면 `--calibrate-seeds 100 --regions`(해역 보정 생략)를 준다. 이 값은 논문에 쓰면 안 된다. 분위수가 흔들리기 때문이다.

## 플러그인 만들기

플러그인은 `spoofguard.plugins.DetectorPlugin`을 상속한 클래스다. 실행 R개를 한꺼번에 계산하므로 모든 값은 numpy 배열이다.

```python
import numpy as np
from spoofguard import plugins


@plugins.register
class Ewma(plugins.DetectorPlugin):
    name = "ewma"            # 등록 이름. rule, cusum, fused, ml과 겹치면 안 된다
    label = "잔차 EWMA"      # 보고서에 쓰는 이름
    hold_steps = 3           # 점수가 임계값을 이만큼 연속으로 넘으면 경보

    def reset(self, n_runs, dt, scenario):
        self.s = np.zeros(n_runs)

    def step(self, obs):
        r = np.hypot(*(obs.innovation - obs.current_share).T)
        self.s = np.where(obs.gps_ok, 0.9 * self.s + 0.1 * r, self.s)
        return self.s        # (R,) 점수. 클수록 위조가 의심된다
```

클래스 속성은 다섯 개다.

| 속성 | 기본값 | 뜻 |
|---|---|---|
| `name` | 없음 | 등록 이름. `run_batch(detector=...)`, 실험 설정의 `detector_type`에 쓴다 |
| `label` | 빈 값 | 보고서의 이름 |
| `hold_steps` | 1 | 연속 초과 스텝 수 |
| `threshold` | None | 보정하지 않았을 때의 임계값. None이면 보정하거나 직접 주기 전에는 경보하지 않는다 |
| `reacq_check` | True | 내장 재획득 검사(오래 끊겼다가 돌아온 측정이 예측에서 너무 멀면 경보)를 함께 쓸지 |

메서드는 두 개다.

- `reset(n_runs, dt, scenario)`: 배치(`run_batch` 한 번)를 시작할 때 한 번 부른다. 배치마다 새 인스턴스를 만든다.
- `step(obs)`: 매 스텝 한 번 부른다. GPS가 끊긴 스텝에도 부른다. (R,) 실수 배열을 돌려준다. 아직 판단할 수 없으면 `-inf`를 넣는다. `nan`은 `-inf`로 본다.

## 관측(Observation)

좌표는 항로 원점 기준의 동(x), 북(y) 거리(m)다. 속도는 m/s다.

| 필드 | 모양 | 뜻 |
|---|---|---|
| `t`, `dt` | 실수 | 시각, 스텝 간격(s) |
| `gps` | (R, 2) | GPS 측정 위치. 끊긴 실행은 `nan` |
| `gps_ok` | (R,) | GPS 측정이 있는지 |
| `vel_meas` | (R, 2) | 속력계와 자이로로 잰 대수 속도. 조류는 들어 있지 않다 |
| `pred` | (R, 2) | 내장 상보 필터의 추측항법 예측 |
| `innovation` | (R, 2) | `gps − pred`. 끊긴 실행은 0 |
| `current` | (R, 2) | 내장 필터의 기준 조류 추정(직전 스텝 값) |
| `current_share` | (R, 2) | 기준 조류가 만드는 정상 상태 잔차(`current × dt / 0.02`) |
| `gap_steps` | (R,) | 이 측정 직전까지 연속으로 끊긴 스텝 수 |
| `step_index` | 정수 | 실행 시작부터 센 스텝 번호(0부터) |
| `scenario` | 문자열 | 시나리오 이름 |

`gps`, `gps_ok`, `vel_meas`만으로 자기 필터를 만들어도 되고, 내장 필터 값(`pred`부터 `current_share`까지)을 써도 된다. 예제 플러그인은 앞의 세 값만 쓴다.

## 지켜야 할 약속

비교가 공정하려면 플러그인이 다음을 지켜야 한다.

- 관측에 있는 값만 쓴다. 참 위치, 위조 여부, 위조 시작 시각을 시뮬레이터 내부에서 꺼내 쓰지 않는다.
- 실행(배열의 행)끼리 정보를 섞지 않는다. 한 실행의 점수는 그 실행의 관측만으로 정한다.
- 결정적으로 계산한다. 난수를 쓰면 `reset`에서 시드를 고정한다.
- 점수는 클수록 의심스럽다는 뜻으로 낸다. 숨은 공격자(stealth)는 점수 ÷ 임계값이 낮을 때만 위조를 민다.
- 보정 시드(1~1,000, 400001~402000)와 비교 시드(1001~)를 바꾸지 않는다. 설계를 고를 때는 튜닝 시드(200001~)를 쓴다.

## 다른 명령에서 쓰기

플러그인을 등록한 뒤에는 내장 탐지기 이름처럼 쓴다.

```python
from spoofguard import plugins, sim
import numpy as np

plugins.load("examples/plugins/velocity_consistency.py:VelocityConsistency")
plugins.set_params("velcons", {"threshold": 0.4})          # 또는 plugins.calibrate("velcons")
noise = sim.make_noise(range(1001, 1011), sim.run_steps("headon"), "random")
res = sim.run_batch("headon", "drift", 0.5, np.arange(10), True, noise, detector="velcons")
```

- `sim.run_batch`의 결과에는 `plugin_stat_max`(보정용 통계)와 `plugin_threshold`가 더 들어 있다.
- 실험 설정(JSON)의 `"detector_type": "velcons"`도 받는다. 이때 실험 전에 플러그인을 등록해야 한다.
- 같은 배치에서 내장 탐지기와 플러그인을 섞어도 내장 탐지기의 결과는 바뀌지 않는다(`tests/test_plugins.py`).

## 한계

- 플러그인은 명령줄과 파이썬에서만 쓴다. api 서버는 플러그인을 불러오지 않는다. 남이 준 모듈 이름으로 코드를 불러오면 그 코드가 서버에서 실행되기 때문이다.
- 플러그인은 탐지 규칙만 바꾼다. 경보 뒤 항법과 GPS 끊김 중 추측항법은 내장 코드다.
- 스텝 간격은 1 s다. 더 빠른 센서 자료(10 Hz 자이로 등)는 이 관측에 없다.
- ML 플러그인을 학습시키는 데이터셋 도구는 내장 ML 전용이다(`python -m spoofguard ml dataset`). 플러그인은 자기 학습 자료를 따로 만든다. 학습에는 튜닝 시드 구간을 쓴다.

## 기준 탐지기

`spoofguard.baselines`에는 문헌의 표준 방법인 칼만 필터 혁신 검정이 플러그인으로 들어 있다. 두 클래스가 있다.

- `KalmanNis`(`kfnis`): 평가용 무작위 교란(`random`)에 맞춘 설계값.
- `KalmanNisChannel`(`kfnis_ch`): 좁은 수로 교란(`channel`)에 맞춘 설계값.

방법, 설계값을 고른 방식, 결과는 [detector-design.md §13](detector-design.md)에 있다.

```bash
python -m spoofguard bench --plugin spoofguard.baselines:KalmanNis --seeds 200 -o ../results/bench-kf/random
python -m spoofguard bench --plugin spoofguard.baselines:KalmanNisChannel --profile channel --seeds 200 -o ../results/bench-kf/channel
```

`--profile channel`을 주면 플러그인을 `channel` 교란으로 보정하고, 내장 탐지기는 `profiles.channel` 보정값을 쓴다. 기본값은 `random`이다.

## 예제 플러그인의 결과

2026-12-10에 위 명령으로 잰 값이다(보정 1분, 비교 13초).

보정 결과(`plugin_params.json`)는 다음과 같다. 점수 단위는 m/s다.

| 구분 | 임계값 | 검증 오경보 (95% 구간) |
|---|---|---|
| 가상 시나리오 | 1.21 | 5.0% (3.8%~6.5%, 1,000회) |
| 뉴욕항 | 1.27 | 4.0% (2.0%~7.7%, 200회) |
| 금문교 | 1.29 | 3.0% (1.4%~6.4%, 200회) |

비교 시드 1001~1040의 요약은 다음과 같다(가상 시나리오 5개, 회피 켬).

| 탐지기 | 오경보 | 90% 탐지 하한 | 사각지대 0.3~0.8 m/s 탐지 | 지연 중앙값 0.5 / 1.0 m/s |
|---|---|---|---|---|
| CUSUM (보정) | 2.5% | 0.4 m/s | 89.6% | 113 s / 61 s |
| 결합 (보정) | 0.0% | 0.5 m/s | 85.0% | 140 s / 73 s |
| ML (보정) | 0.0% | 0.5 m/s | 80.5% | 90 s / 48 s |
| 창 속도 일치(예제) | 7.5% | 1.5 m/s | 12.4% | 125 s / 46 s |

예제는 일부러 단순하게 만들었다. 30 s 창의 GPS 차분은 잡음이 커서 임계값이 1.2 m/s 근처로 올라가고, 그보다 느린 위조는 거의 놓친다. 비교 시드의 오경보 7.5%는 검증 시드의 5.0%보다 높지만, 실행 200회의 95% 구간(4.6%~12.0%) 안에서 예산 5%와 겹친다. 이 결과는 벤치마크가 탐지기의 약점을 같은 조건에서 드러낸다는 예다.
