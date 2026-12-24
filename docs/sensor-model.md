# 센서 생성 흐름 및 오차 모델

## 1. 센서별 오차 모델

분석 파일: [python/spoofguard/sim.py](../python/spoofguard/sim.py).

### 무작위 교란(random, channel)

`make_noise()`는 `random`과 `channel` 프로필을 선택하면 `_make_noise_random()`을 호출한다(202~209줄). 두 프로필의 센서 오차는 같고, `channel`은 수로 조류 변화 확률만 추가로 설정한다(112줄).

| 센서 | 오차 유형 | 설정값 및 단위 | 설정 위치(함수·변수) | 생성 위치 |
| --- | --- | --- | --- | --- |
| GPS | 편향 | 초기 0, 이전 편향 × 0.995 + 표준정규 난수 × 0.15 m | `_make_noise_random()`의 `bias` (328, 334줄) | 334~335줄 |
| GPS | 잡음 | 축별 표준편차 1.5~4.0 m 사이에서 시드마다 선택 | `RANDOM_PROFILE["gps_sigma"]` (89줄), `gps_sigma` (320줄) | 335줄 |
| GPS | 위치 튐 | 540초당 평균 1회, 지속 2~8초, 크기 10~40 m | `RANDOM_PROFILE["glitch_rate"]`, `["glitch_len"]`, `["glitch_mag"]` (90~92줄) | 314~319, 335줄 |
| 자이로 | 편향 | 시드마다 -1~+1° 균등분포 | `RANDOM_PROFILE["gyro_bias"]` (93줄), `gyro_bias` (321줄) | 340줄 |
| 자이로 | 잡음 | 표준편차 0.3° | `RANDOM_PROFILE["gyro_noise"]` (94줄) | 340줄 |
| 속력계 | 눈금(스케일) 오차 | 시드마다 -3~+3%, 기준 속력 6 m/s에 적용(±0.18 m/s) | `RANDOM_PROFILE["log_scale"]` (95줄), `log_err` (322줄), `OWN_SPEED` (34줄) | 341줄 |
| 속력계 | 잡음 | 표준편차 0.05 m/s | `RANDOM_PROFILE["log_noise"]` (96줄) | 341줄 |

GPS 편향은 시간에 따라 변하는 반면 자이로 편향과 속력계 눈금 오차는 실행 시드별로 한 번 정해진다. GPS의 1.5~4.0 m는 오차의 최댓값이 아닌 표준편차 범위이다. 속력계는 현재 속력에 비율을 직접 곱하지 않고 `OWN_SPEED * log_err`로 계산한 가산 오차를 사용한다.

### 고정 교란(fixed)

`make_noise()` 내부에서 다음 오차를 직접 생성한다. 고정 프로필도 난수를 사용하지만 같은 시드에서 재현할 수 있다.

| 센서 | 오차 유형 | 설정값 및 단위 | 설정 및 계산 위치 |
| --- | --- | --- | --- |
| GPS | 편향 | 초기 0, 이전 편향 × 0.995 + 표준정규 난수 × 0.15 m | `make_noise()`의 `bias` (227, 233줄) |
| GPS | 잡음 | 축별 표준편차 2.5 m | `make_noise()`의 `gps[:, i]` (234줄) |
| 자이로 | 잡음 | 표준편차 0.3° | `make_noise()`의 반환값 `"hdg"` (241줄) |
| 속력계 | 잡음 | 표준편차 0.05 m/s | `make_noise()`의 반환값 `"spd"` (242줄) |

고정 프로필에는 별도의 GPS 위치 튐, 자이로 고정 편향, 속력계 눈금 오차를 적용하는 코드가 없다. 고정·무작위 모두 GPS의 시간 변화 편향을 포함한다.

## 2. 오차 생성 및 측정값 계산

`simulate()`는 `make_noise()`를 호출하여 시드별 오차 배열을 만들고, 같은 오차 배열로 탐지기를 끈 실행과 켠 실행을 비교한다(789~794줄). 오차 배열의 첫 축은 시드, 두 번째 축은 시간 스텝이다.

| 생성값 | 의미 | 단위 |
| --- | --- | --- |
| `noise["gps"]` | 동쪽·북쪽 위치 오차 | m |
| `noise["hdg"]` | 자이로 방향 오차 | ° |
| `noise["spd"]` | 속력계 속력 오차 | m/s |

### GPS 측정 위치

`run_batch()`의 GPS 생성 부분(530~531줄):

```python
gps = p + noise["gps"][seed_idx, i] + mag[:, None] * sdir
gps = np.where(gps_ok[:, None], gps, np.nan)
```

실제 위치 `p`에 GPS 오차를 더하고, 위조가 있는 경우 가상의 위조 변위도 반영한다. GPS가 수신되지 않으면 해당 값을 NaN으로 처리한다. 위치는 위·경도가 아닌 동쪽(x)·북쪽(y) 평면 좌표(m)다.

### 자이로·속력계 및 속도 벡터

`run_batch()`의 반복문 마지막(690~695줄):

```python
hm = ship.hdg + noise["hdg"][seed_idx, i]
um = ship.u + np.where(ship.u > 0.05, noise["spd"][seed_idx, i], 0.0)
if sensor_spoof is not None:
    hm, um = _sensor.apply(sensor_spoof, t + DT, start, hm, um)
vel_meas = um[:, None] * _unit(hm)
```

- `ship.hdg`: 실제 방위각(°). 오차를 더한 `hm`은 자이로의 측정값이다.
- `ship.u`: 실제 대수 속력(m/s). 0.05 m/s보다 클 때 자연 오차를 더한 `um`을 만든다.
- `sensor_spoof`: 기본값은 `None`인 별도 위조 설정이다. 자연 오차를 반영한 측정값에 선택적으로 적용되며 실제 방향·속력과 구분된다.
- `_unit(hm)`(145~147줄): 방위각을 라디안으로 변환한 후 동쪽 sin, 북쪽 cos 성분을 계산한다.
- `vel_meas`: 측정 속력에 방향 벡터를 곱한 결과다. 예를 들어 6 m/s, 30°이면 약 (3, 5.20) m/s가 된다. `um[:, None]`은 여러 실행의 속력 배열을 (실행 수, 1)로 바꿔 방향 배열 (실행 수, 2)와 곱할 수 있게 한다.

## 3. 탐지기 전달 흐름

| 순서 | 코드 위치 | 처리 |
| --- | --- | --- |
| 1 | `simulate()`, 789~794줄 | 오차 배열 생성 및 `run_batch()` 호출 |
| 2 | `run_batch()`, 427, 476~477줄 | 측정 속도 벡터를 0으로 초기화하고 1초 간격 반복 |
| 3 | 530~531줄 | 현재 스텝 GPS 측정 위치 생성 |
| 4 | 536줄 | `det.update(t, gps, vel_meas)` 호출 |
| 5 | 682~695줄 | 선박 운동 갱신, 자이로·속력계 측정값 및 다음 스텝 속도 벡터 계산 |

탐지기는 현재 GPS 위치와 이전 스텝 마지막에서 계산한 측정 속도 벡터를 입력받아 추정 위치를 갱신한다. 첫 스텝은 GPS로 추정 위치를 초기화한다. 자이로와 속력계의 측정 속도 벡터는 대수 속도이므로 조류·바람 압류로 인한 대지 이동은 직접 포함하지 않는다.

[detectors.py](../python/spoofguard/detectors.py)의 `Detector.update()`는 해당 속도 벡터를 위치 예측에 사용하고 GPS와 비교한다(305~358줄). 현재 로그의 `det.residual`은 기준 조류 성분을 제외한 위치 잔차(m)의 크기이다. 이후 속도 잔차(m/s)를 구현할 때는 이 값과 구분해야 한다.

## 4. CLI로 로그 만들기 및 v2 형식 확인

### 실행 환경

- 사용자 Windows VS Code PowerShell: Python 3.14.3, NumPy 2.5.5, 프로젝트의 `.venv`를 사용했다.
- 별도 재현 환경: Linux, Python 3.12.16, NumPy 2.3.5, Node.js 24.24.0. GitHub main의 센서 및 탐지 코드를 같은 Blob SHA로 내려받아 CLI를 실행했다.
- 아래 명령은 저장소 루트에서 시작한다. `python/` 폴더를 작업 디렉터리로 삼아야 `spoofguard` 패키지를 찾을 수 있다.

### 4.1 Windows PowerShell 실행 방법

```powershell
# 저장소 루트(StudiedPeople)
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r python/requirements.txt
.\.venv\Scripts\python.exe --version
cd python

# 정면 조우 / drift
..\.venv\Scripts\python.exe -m spoofguard export --scenario headon --spoof drift --rate 1.5 --seed 3 -o ../log.json

# 동일 시나리오 / jump
..\.venv\Scripts\python.exe -m spoofguard export --scenario headon --spoof jump --rate 1.5 --seed 3 -o ../log_jump.json

# 다른 시나리오 / drift
..\.venv\Scripts\python.exe -m spoofguard export --scenario crossing --spoof drift --rate 1.5 --seed 3 -o ../log_crossing.json

# 생성한 각 로그의 v2 형식 검증
..\.venv\Scripts\python.exe -m spoofguard log validate ../log.json
..\.venv\Scripts\python.exe -m spoofguard log validate ../log_jump.json
..\.venv\Scripts\python.exe -m spoofguard log validate ../log_crossing.json
```

- `--scenario`: 선박 배치 및 항해 상황.
- `--spoof`: 위조 방식. drift는 서서히 위치가 틀어지고, jump는 위치가 갑자기 이동한다.
- `--seed 3`: 재현할 난수 시드. 같은 시드·설정·코드·실행 환경을 사용한다.
- `--rate 1.5`: drift의 위조 속도(m/s). jump에서는 CLI 인자가 남아 있어도 실제 위조 속도로 적용되지 않는다(`usesRate=false`).
- `-o`: 로그 저장 경로. 위 명령에서는 저장소 루트에 파일을 생성한다.
- CLI export의 기본 설정은 fixed 프로필, 결합 탐지기(fused), 회피 ON, 1초 간격이다. 무작위 교란 프로필에 설명된 별도 편향·위치 튐과 이번 fixed 실행을 혼동하지 않는다.

### 4.2 실행 결과

작업 화면에서는 로그 3개가 생성되었고 `log.json`의 형식 검사가 통과했다. 별도 Linux 환경에서 세 조건 모두 같은 인자로 다시 실행하여 파일 생성 및 형식 검사를 확인했다.

| 조건 | 파일 | 스키마 검사 | 프레임(OFF/ON 각각) | 타선 | 이벤트(OFF/ON) | 크기(bytes) |
| --- | --- | --- | --- | --- | --- | --- |
| headon / drift | `log.json` | 통과 | 541 | 1척 | 4 / 3 | 702087 |
| headon / jump | `log_jump.json` | 통과 | 541 | 1척 | 6 / 2 | 702827 |
| crossing / drift | `log_crossing.json` | 통과 | 541 | 1척 | 2 / 5 | 704612 |

세 로그 모두 `schema: "spoofguard.log/2"`이다. 실행 시간은 0~540초이며 시작 프레임까지 포함해 541개가 된다. Windows 작업 화면에 표시된 세 파일의 크기와 별도 환경에서 생성한 파일 크기가 일치했다. 다만 Windows 원본 파일 자체를 해시 비교한 것은 아니다.

### 4.3 로그 재현성 확인

같은 명령을 한 번 더 실행하고 두 파일을 SHA-256 또는 바이트 단위로 비교한다. 예를 들어 정면 조우 drift를 다음과 같이 확인한다.

```powershell
# python/ 폴더에서 실행
..\.venv\Scripts\python.exe -m spoofguard export --scenario headon --spoof drift --rate 1.5 --seed 3 -o ../log_repeat.json

Get-FileHash ../log.json -Algorithm SHA256
Get-FileHash ../log_repeat.json -Algorithm SHA256
```

별도 Linux 환경에서는 세 조건을 각각 두 번 실행하고 `cmp`로 비교했으며 세 쌍 모두 바이트 단위로 일치했다. 해시 값은 다음과 같다.

| 조건 | SHA-256 |
| --- | --- |
| headon / drift | `bc08f02c5a6a80362e9db3151e1520be6f28b6d89d39f7071f07260bc35fef06` |
| headon / jump | `d4af6d4efcb5f36c492c6b036088eb01e5aec3ea92233256a58f335dfd0d45c7` |
| crossing / drift | `3f62d628bb69db4591a15c9d180e0bd0501a0e595e07b042998dac1aade3d096` |

다른 버전의 NumPy/Python 또는 변경된 소스에서 대조할 때는 해시 차이가 발생할 수 있으므로, 해당 환경에서 두 번 생성한 파일끼리 비교하는 것이 우선이다.

### 4.4 로그 v2에서 확인한 데이터

[로그 형식 설계 계약](design-v2.md)을 기준으로 로그 구조를 확인했다.

| 항목 | 확인 내용 |
| --- | --- |
| `schema` | 로그 형식 버전: `spoofguard.log/2` |
| `meta` | 시나리오, 시드, 시간 간격, 실행 시간, 스푸핑 설정, 탐지기, 해도, 타선 정보 |
| `runs.off`, `runs.on` | 탐지기 비활성 실행 / 활성 실행. 각각 `frames`, `events`, `eventLog` 포함 |
| `frames[].own` | 선박의 실제 위치, 방위각, 대지 속력, 타각, 선회율 |
| `frames[].gps`, `est` | GPS 측정 위치와 탐지기의 추정 위치 |
| `frames[].targets` | 타선의 위치와 상태 |
| `frames[].det` | 위치 잔차, 점수, 탐지기별 점수, 경보, 항법 방식 |
| `frames[].avoid`, `env`, `m` | 회피 상태, 환경값, 거리 및 경로 이탈값 |
| `events`, `eventLog` | 경보 시각, 충돌 시각, 최소 접근 거리 등의 요약 및 시각별 사건 목록 |

실제 `log.json`의 ON 실행 515초 프레임에는 다음 값이 기록되었다. 별도 생성 로그와 Windows 작업 화면에 표시된 값이 동일했다.

```json
{
  "det": {
    "residual": 212.6,
    "score": 64.31,
    "parts": {
      "rule": 6.19,
      "cusum": 64.31
    },
    "alarm": true,
    "nav": "dr"
  }
}
```

- `residual`은 위치 잔차(m)이며 `score` 및 `parts`와 단위가 다르다. 점수는 탐지 임계값 대비 정규화된 값이다.
- `alarm: true`는 경보 상태, `nav: "dr"`은 GPS 대신 추측항법을 사용하는 상태이다.
- 원래 자이로와 속력계의 개별 측정값 `hm`, `um`과 `vel_meas`는 현재 v2 로그에 그대로 저장되지 않는다. 위 로그 필드로 원시 센서값까지 확인했다고 해석하면 안 된다.

### 4.5 경보와 항해 결과

아래는 재현 로그의 `runs.*.events`에서 읽은 결과다. 모두 시드 3, 단일 실행의 시뮬레이션 값이다.

| 조건 | 위조 시작(s) | ON 경보(s) | 지연(s) | OFF 충돌(s) | ON 충돌 | 최소 접근 거리 OFF / ON(m) |
| --- | --- | --- | --- | --- | --- | --- |
| headon / drift | 100 | 147 | 47 | 343 | 없음 | 49.25 / 318.90 |
| headon / jump | 100 | 104 | 4 | 344 | 없음 | 10.79 / 319.18 |
| crossing / drift | 60 | 98 | 38 | 326 | 없음 | 17.17 / 475.74 |

세 조건에서 ON 실행은 경보 시점에 항법 방식이 `gps`에서 `dr`로 바뀌고 충돌이 발생하지 않았다. OFF 실행은 경보를 활성화하지 않아 GPS 항법을 계속 사용했다. 이 결과는 시나리오별 정상 동작을 확인한 예이며 탐지 성능 전체나 실제 선박의 안전성을 보장하지 않는다.

## 5. 뷰어 실행과 로그 재생 확인

### 5.1 정적 서버 실행(Docker 없이)

저장소 루트에서 새 터미널을 열고 실행한다.

```powershell
# 저장소 루트(StudiedPeople)
.\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1
```

브라우저에서 http://127.0.0.1:8000/ 에 접속한다. 서버를 멈추려면 터미널에서 Ctrl+C를 누른다.

정적 서버는 API·DB 없이 실행되며, 화면에서 새로운 조건을 서버에 계산시키는 대신 사전 계산 결과 또는 직접 가져온 로그를 사용한다. Three.js 등의 CDN 파일을 불러올 수 있어야 한다.

### 5.2 Docker 실행

[README의 Docker 실행 방법](../README.md#docker)에 따라 필요한 설정을 준비한 후 저장소 루트에서 실행한다.

```powershell
docker compose up -d --build
```

브라우저에서 http://localhost:8080/ 에 접속한다.

종료 시에는 다음 명령을 실행한다.

```powershell
docker compose down
```

Docker 없이 API 서버를 직접 실행하는 방법은 [README의 실행 방법](../README.md#실행)을 참고한다.

### 5.3 화면 확인 절차

1. 상단의 로그 불러오기 버튼을 눌러 저장소 루트의 `log.json`을 연다.
2. 데이터 출처에 불러온 로그 `log.json`이 표시되는지 확인한다.
3. 하단 재생을 누르고 시간이 증가하는지, OFF/ON 선박과 궤적이 함께 갱신되는지 확인한다.
4. 시간 슬라이더를 147초로 이동하여 ON의 경보 표시와 추측항법 전환을 확인한다.
5. 343초 부근에서 OFF 충돌 및 ON 비충돌을 확인하고, 540초까지 재생한다.
6. `log_jump.json`과 `log_crossing.json`도 가져와 각각 104초와 98초의 경보 및 결과를 확인한다.

Docker와 정적 서버를 이용한 뷰어 실행 및 로그 재생을 확인했다.

### 5.4 화면 구성

| 파일 | 주요 역할 |
| --- | --- |
| `src/main.js` | 로그 불러오기, 재생 제어, 경보 및 상태 표시 |
| `src/scene.js` | 선박, 해도, 항로 및 궤적 표시 |
| `src/charts.js` | 시간별 항해 지표와 탐지 점수 표시 |

기존 화면 구조를 바탕으로 위조 없음, 위조만, 위조와 탐지기 적용의 3조건 비교 재생과 잔차 그래프를 추가할 수 있다.