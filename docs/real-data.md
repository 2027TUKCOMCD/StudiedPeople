# 실제 해도·실제 AIS 시나리오

공개된 AIS 기록과 전자해도(ENC)를 조사하고, 그중 바로 쓸 수 있는 미국 NOAA 자료로 실제 해역 시나리오 두 개를 만들었다(2026-10-28).
가상 해도 시나리오 다섯 개(`CORE`)는 그대로 두고, 실제 해역 시나리오는 탐지기 보정·ML 학습에 쓰지 않는 **시험용**으로 둔다.

## 1. 공개 AIS 자료

| 자료 | 범위 | 형식·크기 | 이용 조건 | 이번에 쓴 것 |
|---|---|---|---|---|
| NOAA MarineCadastre AIS | 미국 연안, 2009~ | 일별 zip(CSV, 선박마다 1분 간격). 2023-06-01 파일 344 MB(직접 확인). 2024년은 GeoParquet(실험판), 2025년은 zst | 퍼블릭 도메인(CC0) | **씀**: 2023-06-01 |
| 덴마크 해사청(DMA) AIS | 덴마크 해역 | 일별 zip(CSV). 2024-06-01 파일 803 MB(직접 확인) | 무료. 개인을 알아볼 수 있게 결합하는 것은 별도 허가 필요 | 안 씀 |
| 공공데이터포털 「해양수산부_선박 AIS 동적정보」(15129186) | 한국 연안 사각 구역 | 파일 데이터. MMSI는 가려서 제공 | 이용 허락 범위 제한 없음(포털 표기). 내려받기에 로그인 필요 | 안 씀(로그인·기간 확인 필요) |
| 노르웨이 연안청(Kystverket) AIS | 노르웨이 12해리 안 | 내려받기(data.norge.no) | 공개 | 안 씀 |
| Piraeus AIS Dataset(Zenodo) | 그리스 피레우스 | 연구용 데이터셋 | 연구 이용 | 안 씀 |

한국 자료는 MMSI가 가려져 있고, 로그인과 기간 확인이 필요해 이번에는 쓰지 않았다. 가려진 MMSI라도 선박별 항적만 이어지면 `ais.read_ais_csv`로 읽을 수 있다(열 이름만 맞추면 된다).

## 2. 공개 전자해도

| 자료 | 범위 | 받는 법 | 이용 조건 |
|---|---|---|---|
| NOAA ENC (ENC Direct to GIS) | 미국 | ArcGIS REST(MapServer `query`, GeoJSON). 축척별 서비스(`enc_harbour`, `enc_approach` 등) | 미국 정부 저작물, **항해용 아님** |

수심 구역(DEPARE: DRVAL1·DRVAL2), 준설 구역, 육지, 암초·침몰선·장애물(VALSOU), 부표, 이름 붙은 해역을 받아 쓴다.
이번 조사에서는 한국 국립해양조사원 전자해도를 자유롭게 내려받을 수 있는 경로를 찾지 못했다.

## 3. 만든 시나리오

| 시나리오 | 해역·시각 | 자선 항로 | 실제 선박 | 위조가 노리는 것 |
|---|---|---|---|---|
| `nyc` 뉴욕항 (실제) | Upper New York Bay, 2023-06-01 18:02Z(현지 14:02) | 베라자노 해협 북쪽에서 앵커리지 수로를 따라 북북동 4.7 km | 9척: 출항하는 DOBRIN, 예인선 4척에 이끌려 북상하는 364 m 컨테이너선 ONE BLUE JAY, 스태튼아일랜드 페리 SPIRIT OF AMERICA 등 | 정면으로 오는 DOBRIN 쪽(좌현)으로 끌어감 |
| `sf` 금문교 (실제) | Golden Gate, 2023-06-01 12:56Z(현지 05:56) | 바다 쪽에서 금문 해협 가운데를 지나 만 안으로 동북동 5.3 km(입항 항로대) | 3척: 출항하는 335 m 컨테이너선 ONE OLYMPUS·249 m PARAMOUNT HYDRA, 입항하는 연구선 REUBEN LASKER | 출항하는 ONE OLYMPUS 쪽(좌현)으로 끌어감 |

시연 결과(서서히 틀기 1.5 m/s, seed 3, 결합 탐지기):

| 시나리오 | 회피 | 탐지기 OFF | 탐지기 ON |
|---|---|---|---|
| 뉴욕항 | 켬 | T+478 s 페리 SPIRIT OF AMERICA와 충돌(항로 이탈 511 m) | T+93 s 경보, 충돌 없음(최소 거리 82 m) |
| 금문교 | 끔 | T+283 s ONE OLYMPUS와 충돌 | T+110 s 경보, 충돌 없음(최소 거리 212 m) |
| 금문교 | 켬 | 충돌 없음(회피가 크게 돌아감, 최소 거리 475 m) | 같음 |

타선은 기록된 항적을 재생할 뿐 자선에 반응하지 않는다. 그래서 실제라면 서로 피했을 상황도 충돌로 남을 수 있다.

## 4. 만드는 법(재현)

```bash
cd python
../.venv/bin/python tools/enc_chart.py --all                 # NOAA ENC 받기(results/enc-cache 캐시) → spoofguard/charts/*.json
../.venv/bin/python tools/ais_sample.py nyc_upper_bay        # NOAA 일별 파일을 받으며 해도 범위만 남김 → samples/nyc_upper_bay.csv
../.venv/bin/python tools/ais_sample.py sf_golden_gate
../.venv/bin/python -m spoofguard precompute ../data         # 뷰어 기본 데이터
```

- 해도 파일: 25 m 격자의 수심(DRVAL1, 가장 얕은 값)·위험물 거리·위험물 번호를 zlib+base64로 담는다(약 100 KB). 뷰어용 육지 다각형(단순화), 암초·침몰선(해안에서 떨어진 것 15개), 부표도 담는다.
- AIS 샘플: 자선이 계획 항로를 6 m/s로 갈 때 가장 가까이 오는 거리(CPA)가 기준 안인 선박을 가까운 순으로 고르고, 그 선박의 보고만 NOAA 열 그대로 남긴다.
- 원점: 해도와 AIS 샘플이 같은 위경도 원점의 접평면(ENU) 좌표를 쓴다(`test_realdata.py`가 확인).

## 5. 한계

- **조류는 실측이 아니다.** 해도마다 한 방향의 근사 조류(뉴욕항 창조류 0.45 m/s, 금문교 썰물 0.9 m/s)를 두고, 수심 2 m에서 0, 10 m 이상에서 최대가 되게 키웠다. 실제 금문 해협의 조류는 이보다 세고 시간마다 바뀐다.
- 수심은 수심 구역의 DRVAL1(그 구역에서 가장 얕은 값)이라 보수적이다. 흘수 3 m인 자선에 맞춰 3 m보다 얕은 곳을 위험물로 본다.
- NOAA AIS 일별 파일은 선박마다 1분 간격이라, 그 사이는 직선으로 보간한다. 선회 중인 배는 실제보다 각지게 움직인다.
- 바람·GPS 잡음·센서 오차는 가상 시나리오와 같은 모델이다.

## 6. 탐지기 시험(학습·보정에 쓰지 않은 해역)

가상 해도 다섯 시나리오로 보정·학습한 탐지기를 두 실제 해역에서 같은 방식으로 비교했다
(`python -m spoofguard compare --scenarios nyc sf --seeds 200`, 실행 35,200개). 보고서: [detector-comparison-real.md](detector-comparison-real.md).

| 탐지기 | 오경보 뉴욕항 | 오경보 금문교 | 사각지대 0.3~0.8 m/s 탐지 | 지연 중앙값 0.5 m/s |
|---|---|---|---|---|
| 규칙 (보정) | 7.5% | 44.5% | 28% | 98 s |
| CUSUM | 5.0% | 37.0% | 82% | 200 s |
| 결합 | 5.5% | 40.0% | 66% | 227 s |
| ML | 6.0% | 19.0% | 78% | 87 s |

1. **조류가 약한 뉴욕항에서는 보정이 그대로 통했다.** 오경보가 예산(5%) 근처다.
2. **조류가 센 금문교에서는 오경보가 크게 늘었다.** 일정한 조류 c 아래에서 규칙 탐지기의 잔차는 c / 0.02(보정 비율)로 커진다. 조류 1 m/s면 50 m라 임계값 49.6 m를 넘는다. CUSUM·결합도 37~40%다. ML이 19%로 가장 덜 나빠졌지만 예산의 네 배다. **해역(조류 세기)마다 다시 보정해야 한다.**
3. 느린 위조 탐지는 이 해역들에서 CUSUM이 ML보다 조금 높다(82% vs 78%, McNemar p < 0.001). 대신 ML은 오경보가 적고(Holm p < 0.001) 2배 이상 빨리 울린다.
4. **탐지기를 켜도 충돌은 줄지 않았다**(탐지기 OFF 11.4%, ON 14.6~18.1%). 경보 뒤에는 조류를 모르는 추측항법으로 가므로, 센 조류와 붐비는 교통 속에서 위치 오차가 빠르게 커진다. 오경보로 일찍 추측항법에 들어가는 경우도 많다. 경보 뒤 항법(레이더·AIS 상대 위치로 보정)이 다음 과제다.

## 출처

- NOAA MarineCadastre AIS: https://marinecadastre.gov/ais , 일별 파일 https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2023/ , 2024 GeoParquet 안내 https://github.com/ocm-marinecadastre/ais-vessel-traffic
- 덴마크 해사청 AIS: https://www.dma.dk/safety-at-sea/navigational-information/ais-data (내려받기 http://aisdata.ais.dk/)
- 공공데이터포털 해양수산부_선박 AIS 동적정보: https://www.data.go.kr/data/15129186/fileData.do
- 노르웨이 연안청 AIS: https://data.norge.no/en/datasets/d570ae36-69ff-3b8b-9e94-0d805beb5663
- Piraeus AIS Dataset: https://zenodo.org/records/6323416
- NOAA ENC Direct to GIS: https://encdirect.noaa.gov/arcgis/rest/services/encdirect (설명 https://www.fisheries.noaa.gov/inport/item/39973)
