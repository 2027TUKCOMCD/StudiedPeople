## 탐지기 한 스텝의 흐름 (`Detector.update`)

`Detector.update(t, gps, vel_meas)`는 1초마다 한 번 불리고 실행 R개를 한꺼번에 계산한다. 입력은 GPS 위치(`gps`)와 속력계·자이로로 구한 속도(`vel_meas`)이고, 출력은 항법 위치다. 아래 번호는 코드에 나오는 순서와 같다.

| 번호 | 하는 일 | 코드의 변수 |
|---|---|---|
| 1 | 첫 스텝이면 위치를 GPS로 잡고 끝낸다 | `est`, `nav_pos`, `anchor` |
| 2 | 워밍업이 끝나는 스텝(60)에 기준 조류와 추정 위치를 정상 상태로 맞춘다 | `c_slow`, `est` |
| 3 | 추측항법으로 다음 위치를 예측한다. GPS가 끊긴 스텝은 기준 조류를 더한다 | `pred = est + (vel_meas + gap_cur) × dt` |
| 4 | 오래 끊겼다가 돌아온 첫 측정은 예측과 너무 멀면 곧바로 경보하고, 아니면 위치를 다시 맞춘다 | `reacq_trig`, `resync` |
| 5 | 잔차를 구한다. 규칙은 기준 조류 몫을 뺀 크기를 본다 | `rvec = gps − pred`, `rule_vec = rvec − cur_res`, `residual` |
| 6 | 규칙: 잔차가 임계값을 `hold_steps`(5)번 연속 넘으면 경보 | `over`, `rule_trig` |
| 7 | CUSUM: 겉보기 조류가 기준 조류에서 벗어난 만큼을 누적한다. 누적이 `h`를 넘으면 경보 | `c_fast = gain × rvec / dt`, `c_slow`, `g`, `cusum_trig` |
| 8 | 플러그인 탐지기를 한 스텝 돌린다 | `_plugin_step`, `plugin_trig` |
| 9 | ML: 특징 10개를 만들고 로짓을 계산한다. 최근 5개 로짓이 모두 `z*`를 넘으면 경보 | `Features.update`, `x`, `recent_z`, `ml_trig` |
| 10 | 탐지기 종류에 맞는 경보를 고른다(결합은 규칙 OR CUSUM). 재획득 경보를 더하고 최초 경보 시각을 기록한다 | `np.select`, `alarm_t`, `exceed_t` |
| 11 | 점수를 계산한다 | `rule_score`, `cusum_score`, `ml_score`, `score` |
| 12 | 추정 위치를 갱신한다. 경보 전에는 GPS 쪽으로 끌어오고, 경보 후에는 예측만 쓴다 | `est = pred + gain × rvec` 또는 `pred` |
| 13 | 경보 뒤 항법용 필터를 갱신한다 | `_nav_update`, `nav_pos`, `anchor` |
| 14 | 위치를 돌려준다. 경보 전에는 `believed()`, 경보 후에는 `anchor` | `believed()`, `anchor` |

## 새 잔차(선회율, 속도)를 넣을 위치

`docs/module-map.md`의 "새 잔차, 잔차별 CUSUM"을 단계별로 풀어 쓴 것이다.

| 할 일 | 넣는 곳 |
|---|---|
| 새 잔차 계산 | `update`에서 `rvec`, `rule_vec`을 만든 바로 뒤(표의 5번 옆) |
| 새 상태 배열 | `Detector.__init__`에서 `self.g`, `self.over`를 만드는 곳 |
| 잔차별 CUSUM | 표의 7번, `g`를 계산하는 줄 옆 |
| 경보 조건 | 표의 10번, 첫 번째 `np.select` |
| 점수 | 표의 11번, 두 번째 `np.select` |
| 탐지기 이름과 기본 임계값 | `TYPES`, `_FALLBACK`, `thresholds_for` |
| 보정 | `calibrate.py`의 `_clean_stats`, `_pick`, `_validate`, 결과는 `detector_params.json` |
| ML 입력으로 쓸 때 | `ml.py`의 `FEATURES`, `Features.update`, 그 뒤 재학습과 재보정 |

지킬 것은 `module-map.md`의 "바꿀 때 지킬 것"을 따른다. 새 난수는 따로 난수 흐름(rng stream)을 쓰고, 새 기능은 기본으로 꺼 두며 "끄면 이전과 같다"를 확인하는 테스트를 붙인다.

## ML 특징과 보정이 탐지기에 이어지는 과정

1. ML 특징은 `ml.py`의 `FEATURES` 10개다(`res_mean`, `res_min5`, `res_max`, `res_slope`, `d_now`, `d_mean`, `along_mean`, `cross_mean`, `cusum_g`, `hrate_std`). 최근 60초 창에서 1초마다 계산한다(`WINDOW = 60`).
2. 로지스틱 회귀 가중치는 `ml_model.json`에 있다. `ml dataset`으로 탐지기를 끈 실행에서 특징과 정답을 모으고, `ml train`으로 학습한다.
3. 임계값은 `calibrate.py`가 정한다. 위조가 없는 실행에서 규칙, CUSUM, ML 통계의 최댓값을 모으고(`_clean_stats`), 오경보 예산 5%에 맞는 값을 고른다(`_pick`). 따로 둔 검증 시드에서 오경보를 확인하고(`_validate`), 결과를 `detector_params.json`에 저장한다.
4. 탐지기는 시작할 때 이 파일을 읽어(`load_params`) `thresholds_for`로 규칙 임계값과 CUSUM `h`, ML `z`를 받는다. 예: 결합 탐지기 규칙 34.37 m, CUSUM h 22.83.
5. 교란 모델이나 특징을 바꾸면 `ml dataset → ml train → calibrate → precompute → compare` 순서로 다시 만든다.

## 직접 실행한 결과

`python/` 폴더에서 실행했다(Windows, Python 3.11).

- 시나리오 한 번: `python -m spoofguard export --scenario headon --spoof drift --rate 1.5 --seed 3 -o results/replay.json`
  위조는 100초에 시작한다. 탐지기를 끈 배는 343초에 충돌하고(최소 거리 49.25 m), 켠 배는 147초에 경보가 나서 충돌하지 않는다(최소 거리 318.9 m).
- 테스트: `python -m pytest tests -q -k "detector or calibrate or ml"` → 56 passed, 2 skipped, 532 deselected (195.58초)