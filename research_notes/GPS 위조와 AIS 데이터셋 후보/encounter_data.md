# 실제 AIS로 만든 두 선박 조우 데이터·벤치마크·추출 방법 (encounter_data)

접속일은 모든 출처에서 2026-11-02이다. 상태 표기는 **확인됨**(출처를 직접 열어 본 값), **확인 못함**(열었지만 없거나 열지 못함), **추정**(근거에서 끌어낸 판단)을 쓴다. 팀이 이미 찾은 후보는 새 후보로 올리지 않고 `기존 후보 보충`에만 적었다.

핵심 결론을 먼저 적는다.

- **실제 AIS 기반 + 정면/횡단 라벨 + 공개 위치 확인**을 모두 만족한다고 메타데이터로 확인한 것은 두 개다. Figshare 홍콩 란타우 858건, NTNU `collision_avoidance_identifier`에 들어 있는 3일치 예제 출력이다. 둘 다 규모나 주기 정보에 약점이 있다.
- 규모가 가장 큰 COLREGs Encounter Benchmark(146,246건, 덴마크 2개 수로)는 README에 데이터 위치가 `DATA.md`로 적혀 있는데 그 파일이 **0바이트**다. 코드와 설정은 공개되어 있어 DMA 원본에서 다시 만들 수 있지만 완성본은 받을 곳을 확인하지 못했다.
- CommonOcean은 실제 AIS 기반이지만 시나리오 태그에 정면/횡단이 **없다**.
- **전문가가 검증한 실측 근접 사고(near miss) 라벨 공개 데이터는 찾지 못했다.** 논문의 근접 데이터베이스는 모두 비공개이거나 공개 여부 표기가 없고, 공개된 라벨은 규칙 기반 휴리스틱이다.
- **사고 조사기관이 AIS 궤적 원본을 데이터로 공개한 사례는 찾지 못했다.** 보고서에는 그림만 있다. 대신 Scot Carrier–Karin Høj 충돌(2021, 같은 방향 항행 중 변침해 약 50° 각도로 충돌)은 두 선박의 MMSI가 논문에 공개되어 있고 DMA 공개 AIS에서 뽑았다고 적혀 있어 재현 경로가 된다.

---

## 질문 1. 실제 조우 시나리오 세트(CommonOcean 등)에 정면/횡단 라벨이 있는가

### Takeaway
CommonOcean은 AIS에서 뽑은 시나리오를 제공하지만 공개 문서의 태그 목록에 정면·횡단이 없어서 쓰려면 직접 분류해야 한다. 실제 AIS 조우에 정면/횡단 라벨이 붙은 공개물은 질문 2의 후보 1~3이다.

### Cited Findings

#### 후보 4. CommonOcean (TUM)

출처 약칭: A=[TUM 소개 페이지](https://www.ce.cit.tum.de/cps/software/commonocean/), B=[Frey·Kargén·Varró 2025 발표 슬라이드](https://wcc.ep.liu.se/index.php/MODPROD/article/download/1745/755/2468), C=[문서의 scenario 모듈 소스](https://commonocean-documentation.readthedocs.io/en/latest/_modules/commonocean/scenario/scenario.html), D=[Krasowski·Althoff 2024, arXiv 2402.08502v2](https://arxiv.org/html/2402.08502v2), E=[Krasowski 외, Intelligent Sailing Model, arXiv 2501.04988](https://arxiv.org/html/2501.04988v1), F=[PyPI commonocean-io 메타데이터](https://pypi.org/pypi/commonocean-io/json), G=[PyPI commonocean-rules 메타데이터](https://pypi.org/pypi/commonocean-rules/json)

| 항목 | 내용 | 상태 |
|---|---|---|
| 이름·링크 | CommonOcean, 사이트 [commonocean.cps.cit.tum.de](https://commonocean.cps.cit.tum.de/) | 확인됨(A) |
| 제공자 | TUM CPS(Krasowski, Althoff) | 확인됨(A) |
| 규모 | 공개 벤치마크 시나리오 1500개 이상 | 확인됨(A) |
| 실제 AIS 여부 | AIS에서 뽑은 실세계 시나리오, 2척 조우가 약 98%. 표본 수 2척 3,222, 3척 72, 4척 4 | 확인됨(B, 제3자 분석 슬라이드). 1500개와 3,222의 단위 차이는 확인 못함 |
| 해역 | 플로리다 항만, "Middle-east Coast", 미국 북서 해안 | 확인됨(B, 표현은 슬라이드 그대로) |
| AIS 원본 | 위험 시나리오 49개는 Marine Cadastre 2019년 1월 약 30 GB에서 걸러냄. 미국 연안 3개 해역 | 확인됨(D, E) |
| 위험 시나리오 추출 규칙 | 두 선박 거리 5000 m 이하이고 경로가 교차. 한 척을 자선으로 교체, 최근접 약 2000 m 전 상태에서 시작, 약 2000 m 뒤를 목표 구역으로 둠 | 확인됨(D) |
| 정면/횡단 라벨 | `Tag` 값은 open_sea, traffic_sign, narrow_waters, traffic_separation_zone, harbour, comfort, critical, evasive, speed_limit뿐이다. 정면·횡단·추월 태그 없음 | 확인됨(C). 라벨 없음, 추출만 가능(추정: 49개는 경로 교차로 고른 것이라 횡단·정면이 섞였을 것) |
| 49개의 조우 유형 분포 | 논문에 분포 없음 | 확인 못함(D, E) |
| 연속 궤적·식별자 | 시나리오 안의 장애물 상태가 time step별로 저장됨. MMSI 유지 여부는 문서에 없음 | 앞부분 확인됨(C), 식별자 확인 못함 |
| 위치·SOG·COG·heading | 상태 필드 목록을 열지 못함(`XML_commonOcean.pdf`가 gitlab.lrz.de에 있음) | 확인 못함 |
| 주기 | 시나리오는 전역 `dt`를 가짐. 값은 E의 표에 Δt=1.0 s, D의 학습 환경은 Δt=10 s. AIS 세트 전용 값은 없음 | `dt` 존재 확인됨(C), AIS 세트 값 확인 못함 |
| 기간 | 49개는 2019년 1월. 전체 1500개의 기간은 없음 | 부분 확인됨(D, E) |
| 형식·크기 | XML 형식(`XML_commonOcean.pdf`, commonocean-io). 전체 크기 없음 | 형식 확인됨(F), 크기 확인 못함 |
| 라이선스 | 도구는 GPL-3.0. 시나리오 라이선스는 없음 | 도구 확인됨(F, G), 시나리오 확인 못함 |
| 접근 조건 | D의 각주는 "CommonOcean 웹사이트에 공개"라고 적었고 ID는 `ZAM_AAA-1_20240121_T-[0,…,1999]`다. 다만 이 범위는 손으로 만든 2000개와 일치해서 49개 실측분까지 포함하는지 불명확 | 부분 확인됨(D). 로그인 필요 여부와 직접 내려받기 경로는 확인 못함 |
| 활용 | 파일을 그대로 쓰기보다 "한 척을 자선으로 교체하고 CPA 전후 2000 m로 자른다"는 구성법을 참고한다. 6 m/s 자선이면 2000 m는 약 333 s다. COLREG 목표 단계에서는 규칙 모니터 commonocean-rules를 볼 수 있다 | 추정 |

#### 그 밖의 시나리오 벤치마크

- **colav-simulator (NTNU)**: MIT, `scenarios/ais_scenario1.yaml`이라는 AIS 예제가 있다. AIS로 현실적 궤적을 뽑는 일은 로드맵의 향후 과제이고 실측 AIS 벤치마크는 언급이 없다 — [README](https://github.com/NTNU-TTO/colav-simulator)
- **ShipNaviSim**: 코드는 공개(MIT), 저장소의 `raw_data/synthetic_ais_data.csv`는 학습된 정책으로 만든 합성 데이터다. 실측 AIS는 받을 곳이 없고 사용자가 직접 넣어야 한다 — [README](https://github.com/quanganh1999/ShipNaviSim). 원 데이터는 싱가포르 해협 2년, 5,960만 포인트, 이동 선박 기록 간격 1~2분, 10 s로 선형 보간 — [AAMAS 2025 논문](https://aamas.csc.liv.ac.uk/Proceedings/aamas2025/pdfs/p1641.pdf)
- **GAVAE**: 싱가포르 해협 1년 AIS로 경로를 학습한 뒤 **생성 궤적**을 시간 이동으로 짝지어 횡단·정면·추월을 만든다 — [arXiv 2603.28067](https://arxiv.org/pdf/2603.28067). 후보 등급은 질문 2 표 참조.

### Inferences
- 추정: CommonOcean을 "라벨 있는 조우 세트"로 쓰려면 분류기를 직접 돌려야 한다. 그렇다면 같은 원본인 MarineCadastre에서 후보 1·3의 분류 규칙으로 직접 뽑는 편이 수고가 비슷하거나 적다.
- 추정: 위 벤치마크들은 모두 "선박을 조종하는 플래너 평가"용이라 GPS 위조는 포함하지 않는다. 프로젝트는 주변 선박 궤적만 빌려 오면 된다.

### Gaps
- CommonOcean 시나리오 내려받기 페이지, 시나리오별 상태 필드, 시나리오 라이선스. 사이트는 자바스크립트 앱이라 제목만 읽혔고, gitlab.lrz.de는 연결되지 않았으며, 원 논문 PDF(mediaTUM)는 Anubis 접근 차단이었다.
- 1500개(A)와 3,222개(B)의 관계. ISSTA 2025 논문 본문([DOI](https://doi.org/10.1145/3728919))을 열지 못했다.

---

## 질문 2. AIS에서 만든 조우 쌍·근접 사고·충돌 위험 라벨 공개 데이터가 있는가

### Takeaway
라벨 있는 실측 조우 쌍은 있지만 규모·공개 상태가 제각각이다. 전문가가 검증한 근접 사고 라벨을 공개한 실측 데이터는 찾지 못했고, 큰 데이터베이스를 만든 논문들은 데이터 공개를 확인할 수 없었다.

### Cited Findings

#### 후보 1. COLREGs Encounter Benchmark (HanGeJ/colregs-encounter-benchmark)

출처 약칭: A=[README·저장소](https://github.com/HanGeJ/colregs-encounter-benchmark), B=[config.yaml](https://github.com/HanGeJ/colregs-encounter-benchmark/blob/main/config.yaml), C=[DATA.md](https://github.com/HanGeJ/colregs-encounter-benchmark/blob/main/DATA.md), D=[mine_encounters.py](https://github.com/HanGeJ/colregs-encounter-benchmark/blob/main/src/mine_encounters.py)

| 항목 | 내용 | 상태 |
|---|---|---|
| 제공자 | GitHub 계정 HanGeJ, 2026-08-27 생성, 커밋 4개, 별 1개. 논문 *Do Better Trajectory Predictions Make Safer Ships?* 동반 공개물이라고 적힘 | 확인됨(A). 논문 본문과 저자는 검색해도 찾지 못해 확인 못함 |
| 규모 | 주석 조우 146,246건, 2개 수로 | README 자기 기재값으로 확인됨(A). 데이터로 독립 검증은 못함 |
| 연속 궤적 | 조우별 두 선박의 동기화 궤적, `enc_id`로 연결 | 확인됨(A) |
| 식별자 | `mmsi_a`, `mmsi_b` 컬럼. 마스킹 언급 없음 | 컬럼 확인됨(A), 마스킹 여부 확인 못함 |
| 위치·SOG·COG·heading | `x, y`(해역 중심 기준 미터), `sog`(m/s), `cog`(도). 궤적 필드에 heading 없음 | 확인됨(A) |
| 주기 | 원시는 DMA, 가공 10 s로 재표본화. 5분 넘는 공백이면 궤적 분리 | 가공 확인됨(A, B). 원시 주기 기재 없음 |
| 정면/횡단 | `enc_type`이 head_on, crossing, overtaking. 역할(`give_way`, `stand_on`), 기동 탐지, `compliance` 포함. 라벨은 휴리스틱이고 전문가 미검증이라고 명시 | 확인됨(A) |
| 조우 창 | CPA 전 600 s, 후 300 s, 최소 300 s | 확인됨(B) |
| 해역 | Great Belt(위도 54.9~55.9, 경도 10.4~11.6), Øresund(55.3~56.2, 12.2~13.1) | 확인됨(A, B) |
| 기간 | 2025년 1~3월 | 확인됨(A) |
| 형식·크기 | parquet 메타 표 + 궤적 샤드. 완성본 크기 없음. 재현 시 수로 1곳 90일에 몇 시간, 디스크 약 55 GB | 형식·재현 규모 확인됨(A), 완성본 크기 확인 못함 |
| 라이선스 | README상 코드 MIT, 파생 벤치마크 CC BY 4.0, 원시 AIS는 DMA 약관. 저장소 루트에는 LICENSE가 없고 `results/LICENSE`만 MIT | 확인됨(A) |
| 접근 조건 | **완성 데이터 위치를 확인하지 못함.** README가 벤치마크와 체크포인트를 `DATA.md`로 안내하지만 그 파일 크기는 0바이트다(마지막 커밋 "Create DATA.md") | 확인됨(C), 링크 부재 |
| 활용 | ① 코드를 DMA 원본에 돌려 직접 생성한다. 900 s 창은 540~800 s 실행과 맞고, 10 s를 1 s로 보간하면 된다. ② `config_noaa.yaml`이 있어 MarineCadastre에도 적용 가능. ③ `maneuvered_a/b`로 기동 없는 쌍을 따로 고를 수 있다 | 추정 |

주의: 이 저장소를 언급한 곳은 [deviative README](https://github.com/eliyahudahan/deviative)와 [benchmark_explorer 메타데이터](https://github.com/LukaHobor/benchmark_explorer/blob/main/pipeline/data/benchmarks/colregs_encounter_benchmark.json)뿐이고 후자는 자동 수집 항목이다. 동료 심사 논문으로는 확인하지 못했다.

#### 후보 2. AIS Trajectory Dataset for Ship Encounters in Congested Waters (Figshare)

출처: [Figshare 공개 API 메타데이터](https://api.figshare.com/v2/articles/29412875), DOI [10.6084/m9.figshare.29412875.v1](https://doi.org/10.6084/m9.figshare.29412875.v1). 랜딩 페이지는 403이라 API로 읽었다.

| 항목 | 내용 | 상태 |
|---|---|---|
| 제공자 | Qi Liu, 2025-06-26 게시 | 확인됨 |
| 규모 | 조우 궤적 858건: 횡단 279, 정면 310, 추월 269 | 확인됨 |
| 연속 궤적 | 두 선박 기록을 동기화, CPA 주변으로 잘라 창을 맞춤 | 확인됨 |
| 식별자 | 설명에 없음 | 확인 못함 |
| 위치·SOG·COG·heading | 위도, 경도, SOG, COG, heading 모두 포함이라고 기재 | 확인됨 |
| 주기·창 길이 | 원시·가공 주기와 창 길이 모두 없음 | 확인 못함 |
| 정면/횡단 | 라벨 있음(파일 구조 내 라벨 방식은 미확인) | 존재 확인됨, 구조 확인 못함 |
| 해역·기간 | 홍콩 란타우 해협 부근, 2018년 8월 | 확인됨 |
| 형식·크기 | `train.rar` 1개, 23,217,053 B(약 23.2 MB) | 확인됨 |
| 라이선스 | CC BY 4.0 | 확인됨 |
| 접근 조건 | 공개 DOI, 메타데이터에 제한 없음 | 확인됨 |
| 활용 | 정면 310 + 횡단 279 = 589쌍을 바로 시험할 수 있는 가장 작은 입력. 먼저 창 길이가 540 s 이상인지 봐야 한다 | 추정 |

추정: 파일명이 `train`뿐이라 시험 분할은 빠졌을 수 있다. 관련 논문은 메타데이터에 없고 검색으로도 찾지 못했다.

#### 후보 3. collision_avoidance_identifier 예제 출력 (NTNU)

출처 약칭: A=[README](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier), B=[params.yaml](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier/blob/master/params.yaml), C=[example_guide.md](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier/blob/master/example_guide.md), D=[extract_timeseries.py](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier/blob/master/scripts/extract_timeseries.py), E=[Kystverket 주문 페이지](https://hais.kystverket.no/)

| 항목 | 내용 | 상태 |
|---|---|---|
| 제공자 | NTNU ITK autonomous ship lab, Staurnes 2025 석사논문 코드 | 확인됨(A) |
| 연속 궤적 | 조우별 own·obstacle 시계열 CSV | 확인됨(D, 파일 목록) |
| 식별자 | `own_mmsi`, `obst_mmsi`. Kystverket 쪽은 MMSI로 검색·정렬하고 익명화 설명이 없음 | 컬럼 확인됨(D). 마스킹 없음은 추정(E) |
| 위치·SOG·COG·heading | lon, lat, sog, cog 사용. heading 출력 여부는 코드에서 확인하지 못함 | 앞 4개 확인됨(D), heading 확인 못함 |
| 주기 | 출력 60 s, CPA 전 15분. 입력 원시 주기 없음 | 출력 확인됨(B, 파일명) |
| 정면/횡단 | HO, CRGW, CRSO, OTGW, OTSO 파일로 구분 | 확인됨(파일 목록) |
| 건수 | 데이터 파일을 열지 않아 건수 없음 | 확인 못함 |
| 해역·기간 | 모스–호르텐, 2022-08-01~03(3일) | 확인됨(C, 파일명) |
| 형식·크기 | CSV. HO.csv 34,643 B, HO 시계열 246,813 B, CRGW 시계열 298,525 B, CRSO 시계열 302,542 B | 확인됨(GitHub 트리) |
| 라이선스 | 코드 MIT. 예제 파일명이 `hais_`라 Kystverket 자료로 보이며 그쪽은 출처 표기 조건 | 코드 확인됨(저장소), 조건 확인됨(E), 자료 출처는 추정 |
| 접근 조건 | 공개 저장소, 로그인 불필요 | 확인됨 |
| 활용 | 소량 예제로 형식을 맞춘 뒤 다른 해역에 같은 코드를 돌린다. 60 s 주기는 1 s로 보간이 필요하고, CPA 뒤 구간이 없어 CPA 이후를 쓰는 평가에는 설정 변경이 필요하다 | 추정 |

모스–호르텐은 페리 항로가 있는 좁은 해역이라 조우가 페리에 치우칠 수 있다 — 추정. 근거는 [NTNU의 호르텐–모스 페리 구간 연구 소개](https://www.ntnu.edu/mai/ai-can-make-autonomous-ships-safer)다.

#### 후보 5~10. 나머지 후보

| 후보 | 제공자·링크 | 연속·식별자 | 위치·SOG·COG·heading | 주기 | 정면/횡단 | 해역·기간 | 형식·크기 | 라이선스·접근 | 프로젝트 활용 |
|---|---|---|---|---|---|---|---|---|---|
| **5. 50 시나리오 라벨셋** | Wirbel 외, [arXiv 2608.08281](https://arxiv.org/html/2608.08281) | 다선박 시나리오 슬라이스, 식별자 확인 못함 | 확인 못함 | 확인 못함 | 라벨 있음: 횡단 24, 정면 8, 추월 8, 일반 10. GPT-5 초벌을 전문가가 수정(확인됨) | 덴마크 2020, 주로 Storebælt(확인됨) | 확인 못함 | 데이터 공개 여부 표기 없음. CC BY-NC-ND는 논문 페이지 것(확인됨) | 공개되면 라벨 검증용. 지금은 참고 논문 |
| **6. GAVAE 경로 궤적** | Sun 외, [논문](https://arxiv.org/pdf/2603.28067), [저장소](https://github.com/StanleySun233/gavae-scenario-construction) | 경로별 단일 선박 궤적. 식별자 없음(추정, 파일 크기가 경도·위도 2채널 float64와 맞음) | 위치만(추정). 논문에 경도·위도로 기재(확인됨) | 10 s 재표본화(확인됨) | 라벨 없음. 조우는 생성 궤적을 시간 이동해 조합(확인됨). 실측 쌍 아님 | 싱가포르 해협 1년, 103.785~103.837E, 1.180~1.215N(확인됨) | `train.npy` 1,592,992 B, 2,254,688 B(확인됨). 논문의 1,094×91, 2,310×61과 정확히 일치(추정: 처리 전체) | 코드 MIT(확인됨). 원 AIS 권리 확인 못함. 공개 저장소 | 91스텝(900 s)·61스텝(600 s) 반대 방향 흐름. 타선 궤적 재료로 가능하나 실측 조우 쌍은 아님 |
| **7. 핀란드 대규모 AIS** | Bhattacharya 외, [Zenodo](https://zenodo.org/doi/10.5281/zenodo.8112336), [논문](https://arxiv.org/pdf/2609.12938) | MMSI 필드 포함, 마스킹 언급 없음(확인됨), 일별 CSV | 전부 있음, ROT·항해 상태도 있음(확인됨) | 주기 표기 없음. UTC 초와 수신 시각 필드만 있음(확인됨) | 라벨 없음. 추출 가능(추정, 발트해 정기 여객선 항로 밀집을 논문이 언급) | 핀란드 해역·호수, 2021-04~2022-12(확인됨) | CSV 일별 2개, zip 43.6 GB(확인됨) | CC BY 4.0, 공개(확인됨) | 후보 1 코드 재사용 원본. 건수 표기가 초록 2.29억, 본문·Zenodo 22.93억으로 충돌(확인됨, 본문 값이 맞다고 추정) |
| **8. Ålesund AIS** | Grgičević 외, [Zenodo 8064564](https://zenodo.org/records/8064564) | mmsi, imo 포함(확인됨), 마스킹 표기 없음 | 전부 있음(확인됨) | 불규칙, 수신국 시계 비동기(확인됨) | 라벨 없음. 추출 가능(추정, 연안 교통) | 노르웨이 올레순 주변, 2020(확인됨) | parquet zip 259.3 MB(확인됨) | CC BY 4.0, 공개(확인됨) | 작은 규모로 추출 코드 시험. 시계 비동기 때문에 쌍 동기화 주의 |
| **9. HawaiiCoast_GT** | Henriksen(Sandia), [Zenodo 8253611](https://zenodo.org/record/8253611), [생성 코드](https://github.com/sandialabs/HawaiiCoast_GT_Code_Generation) | 2,622척, 8,875만 포인트(확인됨). 식별자 확인 못함 | 확인 못함. 원본은 MarineCadastre(확인됨) | 확인 못함 | 라벨은 조우가 아니라 사건 208궤적·154건. 유형 분포 확인 못함 | 하와이 연안, 2017~2020(확인됨) | zip 3.0 GB(확인됨) | CC BY 4.0, 공개(확인됨) | 실제 사고에 연결된 AIS. 충돌·좌초 포함 여부부터 확인 필요 |
| **10. 다선박 게임 논문 자료** | Wu, [Mendeley xxt5pft89k](https://data.mendeley.com/datasets/xxt5pft89k) | 확인 못함 | 확인 못함 | 확인 못함 | "decoded AIS data"(확인됨). 조우 포함은 제목 기준 추정 | 확인 못함 | [공개 API](https://data.mendeley.com/public-api/datasets/xxt5pft89k) 기준 `experiments data.xlsx` 106,071 B(확인됨) | CC BY 4.0, 공개(확인됨) | 논문 실험 소량 자료. 다선박이라 우선순위 낮음 |

#### 실측이 아니거나 집계뿐이어서 제외한 것

- **Mendeley zbn3b9ppn2**: 두 선박 조우 2,400 에피소드, 148,800개 1분 간격 메시지, 정면·횡단(좌·우)·추월 4종, CC BY 4.0. 그러나 페이지가 "synthetic/AIS-like"라고 명시한다 — [Mendeley](https://data.mendeley.com/datasets/zbn3b9ppn2/1). 실제 AIS 기반이 아니다.
- **Zenodo 21972159**: NOAA 2019 기반 충돌 회피 논문 자료지만 비식별 집계표 24.9 kB뿐이고 궤적이 없다 — [Zenodo](https://zenodo.org/records/21972159).
- **colregs-planner 오슬로피오르 창**: `ais_01.pkl` 등 조우 창은 저장소에 없고 `handover` 폴더로 별도 공유한다고 적혀 있다 — [PyPI 메타데이터](https://pypi.org/pypi/colregs-planner/json).

#### 조우·근접을 다룬 논문(데이터 공개 미확인)

| 논문 | 규모 | 데이터 공개 |
|---|---|---|
| [Vestre 외 2021, J. Navigation](https://www.cambridge.org/core/product/42DBC5CFDB6C67EC8743586350B49ACF/core-reader) | 노르웨이 EEZ 13일, 근접 9,180건, 기선 밖 1,055건 | 읽은 범위에 공개 표기 없음. 본문 끝 일부가 잘려 최종 판단은 못함 |
| [Hagen 외 2023, J. Navigation](https://cambridge.org/core/product/CB3FC95C2D2CBCBD7AC4BB7D61CADCA5/core-reader) | 2,974 케이스, 28,421 조우, 규칙 준수·회피 완결 782건(횡단 110, 추월 230, 정면 442) | 공개 표기 없음 |
| [Zhang 외 2024, Ocean Eng. 301](https://doi.org/10.1016/j.oceaneng.2024.117466) | 회피 행동 포함 근접 추출법 | [Crossref 메타데이터](https://api.crossref.org/works/10.1016/j.oceaneng.2024.117466)만 확인, 본문 미열람 |
| [Cai 외 2026, BRAIN](https://research.a-star.edu.sg/articles/highlights/when-close-shaves-save-ships/) | 싱가포르 해협 2년, 근접 조우 40,653, 근접 사고 84 | 소개 글에 공개 표기 없음 |
| [Hassel 외 2020, ESREL](https://www.sintef.no/en/publications/publication/1892623/) | 베스트피오르 3년, 영역 침범 476, 확인 근접 19 | 페이지에 표기 없음 |
| [Zhong 외 2025, Systems](https://ira.lib.polyu.edu.hk/bitstream/10397/113546/1/systems-13-00338.pdf) | 닝보–저우산 조우 1,000 | 초록·메타데이터만 읽음, 공개 표기 확인 못함 |
| [Gang 외 2025, 舰船科学技术](https://html.rhhz.net/jckxjsgw/html/76736.htm) | 미국 동해안 30일, 약 2.25억 AIS, 회피 표본 326 | 본문에 표기 없음 |
| [van Iperen 2015, TransNav](https://www.transnav.eu/files/Classifying_Ship_Encounters_to_Monitor_Traffic_Safety_on_the_North_Sea_from_AIS_Data,555.pdf) | 북해 2년, 네덜란드 해안경비대 제공 AIS | 공개 데이터 아님(기관 제공으로 기재) |

### Inferences
- 추정: 프로젝트가 필요로 하는 것은 근접 사고 라벨이 아니라 **정면·횡단 기하를 가진 실제 타선 궤적**이다. 위험도는 시뮬레이터가 스스로 잰다. 그래서 "전문가 라벨 없음"은 큰 장애가 아니고, 쌍 선택 편향만 문서화하면 된다.
- 추정: 타선 궤적은 원래 상대선을 피한 기록이다. 자선으로 교체하면 타선은 자선에 반응하지 않는다. 후보 1이 재생형과 반응형 상대를 구분해 둔 이유도 같다. 평가 보고서에 이 한계를 밝혀야 한다.
- 추정: 궤적의 CPA 근처 구간에서 타선의 회피 기동이 들어간 쌍을 고르면, 위조가 자선에 준 영향과 타선의 원래 회피가 섞인다. `maneuvered_a/b` 같은 필드로 무기동 쌍을 따로 보는 편이 해석이 깨끗하다.

### Gaps
- 후보 1 완성본의 실제 위치와 논문 서지 정보. 저장소 소유자에게 문의해야 풀린다.
- 후보 2의 창 길이, 주기, 식별자. 파일을 열어야 하며 이번 조사 규칙상 열지 않았다.
- 후보 9의 사건 유형 분포. Springer 논문은 인증 리디렉션, OSTI는 연결 거부였고 라벨 파일은 데이터 파일이라 열지 않았다.
- 실측 + 전문가 검증 + 공개 근접 사고 라벨: 찾지 못함. deviative README도 항만 단위로 그런 공개 데이터가 없다고 서술한다(이것은 개인 프로젝트의 평가이지 결정적 근거는 아니다) — [deviative](https://github.com/eliyahudahan/deviative).

---

## 질문 3. 사고 조사와 연결된 실제 충돌 전후 AIS 궤적이 공개되어 있는가

### Takeaway
조사기관이 원시 AIS를 파일로 내놓은 사례는 찾지 못했다. 보고서에 궤적 그림과 상황 수치만 있다. 실제로 재현 가능한 경로는 공개 AIS 아카이브와 보고서를 맞추는 방식이며, Scot Carrier–Karin Høj가 가장 근거가 분명하다.

### Cited Findings

#### Scot Carrier – Karin Høj 충돌 (2021-12-13)

출처: [MAIB 보고서 5/2023](https://assets.publishing.service.gov.uk/media/64f9bbec9ee0f2000fb7c054/2023-5-ScotCarrier-KarinHoej-ReportAndAnnex.pdf), [MAIB 사건 페이지](https://www.gov.uk/maib-reports/collision-between-cargo-vessel-scot-carrier-and-split-hopper-barge-karin-hoej-with-loss-of-2-lives), [Jurkus 외 2025, Sensors 25(5):1365](https://pmc.ncbi.nlm.nih.gov/articles/PMC11902398/)

- 위치·시각: Bornholmsgat 통항분리대 옆 예방구역, 0327(보고서 시각은 UTC+1) — 확인됨, MAIB.
- 기하: 같은 남서행 항로에서 Scot Carrier가 앞쪽 우현의 Karin Høj를 뒤따르다 220°에서 270°로 변침했고, 이후 Karin Høj가 일정 방위로 근접해 충돌각 약 50°, 상대속도 8.7 kn로 부딪혔다 — 확인됨, MAIB. 변침 전은 추월, 변침 뒤는 약 50° 교차 기하로 볼 수 있다 — 추정. 교과서적인 횡단 조우는 아니다.
- 속력: Scot Carrier 약 12 kn(약 6.2 m/s, 프로젝트 자선과 유사), Karin Høj 5.5~6 kn — 확인됨, MAIB. 환산은 계산.
- 충돌 약 24분 전 AIS 기준 CPA 0.88 nm, TCPA 19분 41초 — 확인됨, MAIB.
- Karin Høj AIS는 10초 간격 송신 — 확인됨, MAIB 각주.
- 보고서 부록은 COLREG 조문 발췌 등이며 AIS 표는 찾지 못함 — 목록 grep 기준 확인됨. VDR에 AIS가 기록되었지만 원본은 공개되지 않음.
- 궤적 재현: Jurkus 외는 덴마크 공개 AIS에서 이 사건을 뽑았고 MMSI를 Karin Høj 219021240, Scot Carrier 232018267로 적었다. 공개 위치는 `http://web.ais.dk/aisdata/`(2024-06-03 접근). 그림은 02:22~02:30 1분 간격이다 — 확인됨, Jurkus. MAIB 0327(UTC+1)과 약 1시간 차이는 UTC 표기로 설명된다 — 추정.
- 위 논문 코드: [rnn-vessels-trajectory-prediction](https://github.com/RobJur/rnn-vessels-trajectory-prediction). 저장소는 열지 않았다.
- 활용 — 추정: Karin Høj 궤적을 타선으로 재생하면 실제 사고에서 온 약 50° 교차 시나리오 1건이 나온다. 다만 표본 1건이고 자선 변침이 사고의 핵심이라 통계용이 아니라 시연·사례 연구용이다.

#### 그 밖의 사고

| 사건 | 공개물 | 원시 AIS | 판단 |
|---|---|---|---|
| Aris T – 바지선 등 (2016, 미시시피강) | [NTSB MAB1701](https://www.ntsb.gov/investigations/AccidentReports/Reports/MAB1701.pdf)에 AIS 기반 항적 그림 | 보고서는 NTSB ID DCA16FM022로 추가 자료를 찾으라고만 안내. 도킷 미열람 | 강 내 충돌·접촉이라 정면/횡단 시나리오로 부적합(추정). 미국 해역이라 MarineCadastre 재현은 가능할 수 있음(추정) |
| Solong – Stena Immaculate (2025, 북해) | MAIB 중간보고서를 언론 요약으로만 확인 | 확인 못함 | 정박선과 충돌이라 조우 유형이 다름. [보도](https://www.marineinsight.com/maib-releases-interim-report-on-collision-between-tanker-cargo-ship-in-north-sea/) 기준이며 1차 PDF는 미열람 |

#### 한국 자료

- 해양안전심판원 [심판재결정보(data.go.kr 15159456)](https://www.data.go.kr/biz/dcat/metadata/15159456.do)는 10개 컬럼(재결해심, 재결년도, 재결일 등) CSV 2,960건, 2026-05-11 기준이다. AIS·항적 언급이 없다 — 확인됨.
- 재결서 본문의 AIS 항적 포함 여부는 확인하지 못했다. 검색 요약에는 재결요약서 14,049건 데이터(15152753)가 나왔지만 해당 페이지는 시간 초과로 열리지 않아 확인 못함.

### Inferences
- 추정: 같은 방법은 DMA·MarineCadastre 커버리지 안의 다른 사고에도 쓸 수 있다. 사건 시각과 선명을 보고서에서 얻고, 아카이브에서 MMSI로 자르면 된다. 다만 사건마다 공개 아카이브 보존 기간과 좌표 범위를 따로 봐야 한다.
- 추정: 사고 재현은 정의상 위험이 극대화된 기하라 "위조 없음" 기준선에서도 충돌이 난다. 세 조건 비교 표준 세트에 넣기보다 사례 연구로 분리하는 편이 낫다.

### Gaps
- NTSB 도킷 안의 AIS 원본 파일 유무. CAROL·도킷 페이지는 이번에 열지 않았고 공개 파일이 있다는 근거를 찾지 못했다.
- 2021-12-13 DMA 파일의 현재 존재 여부. `web.ais.dk`는 인증서 만료, `aisdata.ais.dk`는 연결 재설정으로 목록을 보지 못했다. 2024-06 접근 기록(Jurkus)이 마지막 근거다.
- 사고와 AIS 궤적을 함께 묶어 배포하는 데이터셋: 찾지 못함. KMST 재결서 본문의 항적 그림 여부도 확인 못함.

---

## 질문 4. 원시 AIS에서 정면·횡단 쌍을 뽑는 공개 코드와 임계값

### Takeaway
쓸 만한 공개 코드가 있다. 후보 1의 파이프라인과 NTNU `collision_avoidance_identifier`가 정면·횡단 추출을 직접 다루며, 둘 다 임계값이 설정 파일로 공개되어 있다.

### Cited Findings

#### 공개 코드

| 코드 | 라이선스·상태 | 입력 AIS | 임계값 | 정면/횡단 분류 | 적합도 |
|---|---|---|---|---|---|
| [HanGeJ/colregs-encounter-benchmark](https://github.com/HanGeJ/colregs-encounter-benchmark) | README MIT, 2026-08 | DMA, `config_noaa.yaml`로 NOAA | Class A만, SOG 2~40 kn, 공백 300 s 분리, 10 s 재표본화, 튐 25 m/s, COG 불일치 45°, DCPA < 1 nm, 0 < TCPA < 1200 s, CPA −600/+300 s, 최소 300 s, 100 m 미만 또는 중앙값 300 m 미만은 동반 운항 라벨로 준수 평가에서 제외 | 정면: 양쪽 상대방위 < 15°이고 침로차와 180°의 차이 < 15°. 추월: 정횡 뒤 112.5° 초과 + 더 빠름. 나머지 횡단 | 높음(프로젝트 실행 길이와 같은 규모) |
| [NTNU collision_avoidance_identifier](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier) | MIT, 2025-11 | Kystverket parquet, 형식 맞춘 CSV | `max_dcpa` 1000 m, `r_colregs_2_max` 5000 m, 최소 지속 3분, 최소 이동 100 m, 부두 제거(DBSCAN, 1000 m) | Woerner 공식 기반. α₁₃=40°, α₁₄=18°, α₁₅=−10°, 추월 상대방위 112.5~247.5°. 5분류(HO, CRGW, CRSO, OTGW, OTSO) | 높음. 지도 도구는 노르웨이 전용 |
| [TUDelft-CITG/ais-shader](https://github.com/TUDelft-CITG/ais-shader) ([방법 문서](https://github.com/TUDelft-CITG/ais-shader/blob/main/docs/encounter_methodology.md)) | 라이선스 확인 못함, 2026-09 활성 | MarineCadastre, 네덜란드 내륙 EURIS | 15분 시간 창, 거리 600 m, 10분 이내 병합 | 항로 중심선 Frenet 좌표로 판정(상행 vs 하행 = 정면). 내륙 수로 전제 | 중간. 곡선 항로 오분류 대응 참고 |
| [ard4b/talay-ais-analytics](https://github.com/ard4b/talay-ais-analytics) | 라이선스 없음, 2026-11 | DMA | 2 kn 이상 두 선박이 같은 분에 1 nm 이내. 항만·서비스선·페리 부두 제외 | 분류 기준 숫자는 README에 없음 | 참고. 아래 밀도 근거 |
| [eliyahudahan/deviative](https://github.com/eliyahudahan/deviative) | 라이선스 없음, 포트폴리오 | MarineCadastre 산페드로만 1일 | DCPA < 0.1982 km, 0 ≤ TCPA < 0.0293 h(약 105 s), 거리 < 1 km | 정면/횡단 구분 없음 | 낮음 |
| [7772227/AIS-Maritime-Collision-Risk](https://github.com/7772227/AIS-Maritime-Collision-Risk) | 라이선스 없음 | `data7.csv`(출처 미기재) | 8 nm, 1 nm, 20분(README가 실험값이라 명시) | 언급 없음 | 낮음 |
| [bmmeijers/ais-shipdomain](https://github.com/bmmeijers/ais-shipdomain) | README MIT, PostGIS 필요 | 미기재 | README에 없음 | 없음 | 낮음 |
| [colregs-planner](https://pypi.org/pypi/colregs-planner/json) | MIT, 0.1.3(2026-10-26) | Kystverket 일별 파일 | 분류기 `DCPA_max` 1500 m | 패키지에 분류기 포함. AIS 스크립트는 저장소에만 있고 안내된 저장소가 404 | 낮음(조회 불가) |

조우라는 이름이지만 **COLREG 조우가 아닌** 도구: [neptune-ais](https://pypi.org/pypi/neptune-ais/json)는 "500 m 안에서 지속"이고 README의 저장소 주소가 `yourorg` 자리표시자다. [vessel-anomaly](https://github.com/benmacp123/vessel-anomaly)는 GFW 규칙(500 m, 1시간 이상, 중앙값 2 kn 미만)이다. 둘 다 오래 붙어 있는 만남을 찾는 정의라 맞지 않는다(추정). [PyTSA](https://github.com/nikpau/pytsa)(GPL-3.0)는 궤적 분할 전처리용으로만 참고할 수 있다.

#### 논문의 임계값 비교

| 출처 | 쌍 후보 조건 | 분류·추가 조건 | 주기 |
|---|---|---|---|
| [Vestre 2021](https://www.cambridge.org/core/product/42DBC5CFDB6C67EC8743586350B49ACF/core-reader) | DCPA ≤ 3×(Lᵢ+Lⱼ), 0 ≤ TCPA ≤ 1200 s | 규칙 13~15 유형. 정면 민감도 φh 5°/10°/15°에서 185/303/364건 | 평균 9.6 s, 20 s 창 |
| [Hagen 2023](https://cambridge.org/core/product/CB3FC95C2D2CBCBD7AC4BB7D61CADCA5/core-reader) | 근사 DCPA < 5 km, 15 km 이내 구간 | Woerner 2019 Alg.3를 heading 대신 COG로. 50 m 미만·5분 미만·이동 100 m 미만 제외 | 1분 보간 |
| [van Iperen 2015](https://www.transnav.eu/files/Classifying_Ship_Encounters_to_Monitor_Traffic_Safety_on_the_North_Sea_from_AIS_Data,555.pdf) | 1 kn 이상, 20분 안에 3 nm 이내 통과 예상 | 침로차 φ: 추월 < 25°, 정면 165~195°, 횡단은 나머지(DCPA 부호로 선수/선미 통과 구분). 초기 선별은 9분 안 기대 DCPA < 0.5 nm | 기재 값 미추출 |
| [Gang 2025](https://html.rhhz.net/jckxjsgw/html/76736.htm) | DCPA 절댓값 ≤ 4 nm, TCPA ≥ 0, 거리 ≤ 4 nm | 위험 시점 DCPA 절댓값 ≤ 1 nm. 정면 [0, 5.7°]∪[354.3°, 360°], 추월 [112.5°, 247.5°] | 미추출 |
| [Krasowski 2024](https://arxiv.org/html/2402.08502v2) | 거리 ≤ 5000 m, 경로 교차 | CPA 전후 약 2000 m로 시나리오 절단 | 미기재 |
| [GAVAE 2026](https://arxiv.org/pdf/2603.28067) | D_min ≤ 0.05 nm, D ≤ 0.50 nm, 0 < TCPA ≤ 600 s, DCPA ≤ 0.50 nm | 생성 궤적 대상. CPA ±100 s, 시간 이동 −300~300 s, 30 s 간격 | 10 s |
| [ShipNaviSim 2025](https://aamas.csc.liv.ac.uk/Proceedings/aamas2025/pdfs/p1641.pdf) | 근접 사고 정의 3 cable(555 m) | 비율 지표 | 10 s 보간 |

#### 밀도 근거

- Øresund 2025-02-22~26 5일, 381척, 1분 위치 136,432건에서 제외 후 1,449건: 정면 692, 횡단 510, 추월 247. 중앙 속력 약 10.2 kn(약 5.2 m/s). 500 m 미만 근접은 정면 208, 횡단 88 — [talay-ais-analytics](https://github.com/ard4b/talay-ais-analytics). 개인 프로젝트 수치이고 분류 숫자가 없어 참고로만 본다.
- 같은 저장소의 근접(500 m 미만) 표본 비교: 횡단 침로각은 중앙값 124°(80% 구간 90~163°)로 90° 직각보다 비스듬하고, 정면은 정확히 0°가 아니라 상대방위 중앙값 10°다.

### Inferences
- 추정: 임계값은 크게 두 무리다. 후보 넓게 잡기(Hagen 5 km, Gang 4 nm, CAI 1 km + 5 km)와 위험 쌍 좁히기(Vestre 길이 비례, 후보 1의 1 nm). 자선 6 m/s만 놓고 보면 1 nm는 약 309 s 거리이므로 540 s 실행 안에 CPA가 들어가게 자르기 쉽다.
- 추정: 정면 판정 폭은 5.7°(Gang)부터 18°(CAI)까지 넓다. 실측 쌍은 정확한 반침로가 아니므로 폭을 보고서에 명시해야 비교가 된다. 후보 1의 15° 조합이 중간값이다.
- 추정: 이 프로젝트의 실행 시나리오를 실측에 맞추려면 위 "횡단 124°, 정면 10° 오프셋" 같은 분포가 참고가 된다.
- 추정: 원시 간격은 자료마다 달라 Vestre는 평균 9.6 s, ShipNaviSim은 1~2분, MarineCadastre는 1분(`config_noaa.yaml` 주석)이다. 1 s 시뮬레이터에서는 어느 쪽이든 보간된 값이다. 타선 궤적 용도로는 충분하지만 타선의 급기동은 뭉개진다.

### Gaps
- 공개 코드 두 개 모두 실행해 보지 않았다(규칙상 실행 금지). 출력 품질은 README 기재까지만 안다.
- ais-shader의 라이선스.
- Woerner 원문의 α 기준 해석. 값은 설정 파일에서 확인했지만 논문 원문은 열지 않았다.

---

## 기존 후보 보충

새 후보가 아니라 이미 찾은 후보의 빈칸을 메우는 사실만 적었다.

- **DMA 과거 AIS**
  - 위 벤치마크가 이 데이터로 만들어졌고, 재현 비용은 수로 1곳 90일에 약 55 GB — [colregs-encounter-benchmark](https://github.com/HanGeJ/colregs-encounter-benchmark).
  - 일별 `aisdk-YYYY-MM-DD.zip`, 약 500~600 MB, CSV 약 3 GB. 5일치 8,450만 행 중 중복 제거로 42.8%가 사라지고 4,226만 행, 3,877척이 남음. 일부 궤적은 MMSI 공유나 긴 공백으로 끊김 — [talay-ais-analytics](https://github.com/ard4b/talay-ais-analytics).
  - 공식 페이지는 여전히 무료 공개, CSV zip, 링크 `http://aisdata.ais.dk/`를 안내한다. 라이선스 문구는 그 페이지에 없음 — [DMA](https://www.dma.dk/safety-at-sea/navigational-information/ais-data).
  - 2026-11-02 기준 `web.ais.dk/aisdata`는 인증서 만료, `aisdata.ais.dk`는 연결 재설정으로 이번 환경에서 목록을 읽지 못했다. 서비스 중단인지 환경 문제인지는 확인 못함.
- **NOAA MarineCadastre**
  - CommonOcean의 위험 시나리오 49개가 2019년 1월 자료에서 나옴 — [arXiv 2501.04988](https://arxiv.org/html/2501.04988v1).
  - 1분 표본이라고 다른 저장소가 명시 — [config_noaa.yaml](https://github.com/HanGeJ/colregs-encounter-benchmark/blob/main/config_noaa.yaml). 조우 분석에서는 이 주기가 약점이다.
  - HawaiiCoast_GT의 원본이기도 하다 — [생성 코드 README](https://github.com/sandialabs/HawaiiCoast_GT_Code_Generation).
- **Kystverket AIS**
  - 주문 페이지 [hais.kystverket.no](https://hais.kystverket.no/) 기준 Parquet·CSV zip을 이메일 링크로 받는다. 최대 1년, 15 m 미만 어선과 45 m 미만 레저선은 제외. 이메일 저장 동의와 Kystverket 출처 표기가 조건이다. 로그인 필수인지는 페이지에 없음.
  - 식별자는 MMSI로 검색·정렬되며 익명화 설명이 없다. 마스킹 없음은 추정.
- **Synthetic AIS near-miss (Zenodo 8358665)**: 4,658 메시지, 213척, 의도하지 않은 근접 237건. 두 선박 타임스탬프를 교차점에서 맞춘 것이라 시간 관계는 만든 것이다. 그래서 실제 조우 기하가 아니다. 페이지의 파일 목록 3.2 MB와 통계 700.1 MB가 어긋남 — [Zenodo](https://zenodo.org/records/8358665).
- **Piraeus, DTU 트랙, MARSIM, IEEE DataPort, data.go.kr 15084033·15129186, MaSTr1325, SeaSpoofFinder**: 이번 주제에서 새로 보탤 사실 없음.

---

## 검색 기록

접속일 2026-11-02. 도구는 WebSearch, WebFetch, 공개 메타데이터 API(curl), `gh api`다. **데이터 파일은 내려받지 않았다.** 논문·보고서 PDF는 WebFetch가 자동 저장한 것을 `pdftotext`로 읽었고, GitHub 데이터 파일은 파일 목록의 이름과 크기만 봤다. 로그인·계정 생성·약관 동의는 하지 않았고 코드는 실행하지 않았다. 저장소 파일 변경은 이 노트뿐이다.

### 웹 검색

| 검색어 | 결과 |
|---|---|
| CommonOcean benchmark scenarios real AIS encounter head-on crossing | TUM 페이지, MODPROD 슬라이드, Mendeley 합성 데이터 |
| ship encounter dataset AIS near miss collision risk labels open data | Zenodo 8358665(기존 후보), Vestre, BRAIN, SINTEF 등 |
| github extract ship encounters AIS DCPA TCPA head-on crossing COLREGs | 저장소는 안 나옴, Gang 2025 등 논문 |
| AIS tracks ship collision accident dataset public investigation report MAIB NTSB | 묶음 데이터 없음, 보고서·언론 위주 |
| vessel encounter dataset github AIS python CPA TCPA encounter detection open source | AIS-Maritime-Collision-Risk, ais-shipdomain, vessel-anomaly, neptune-ais, PyTSA |
| "data availability" real AIS ship encounter scenarios dataset ... | **Figshare 29412875 발견**, 핀란드 데이터 |
| CommonOcean: Composable Benchmarks ... Krasowski Althoff | 문서, mediaTUM PDF |
| Lantau Strait AIS encounter trajectories Hong Kong August 2018 ... Qi Liu | Qi Liu 관련 논문 못 찾음(막다른 길) |
| ShipNaviSim data-driven simulation ... | AAMAS 논문, 프로젝트 페이지 |
| zenodo real AIS ship encounter pairs dataset COLREGs trajectories | Zenodo 21972159, 8064564. 라벨 조우 레코드 없음 |
| github COLREGs encounter classification AIS head-on crossing overtaking python repository | colregs-planner, ais-shader PR, 기타 |
| NTSB docket AIS data vessel collision CAROL marine investigation track download | 보고서 PDF들. 원시 AIS 내려받기 못 찾음 |
| 해양안전심판원 재결서 충돌 AIS 항적 공개 | 재결서 분석 논문뿐. 항적 공개 근거 없음 |
| Scientific Data descriptor AIS vessel encounter collision risk dataset 2025 2026 | 데이터 디스크립터 못 찾음. 논문만 |
| AISdb Dalhousie open source AIS toolkit vessel interaction encounter CPA | 조우·CPA 기능 근거 없음(막다른 길) |
| MAIB interim report Solong Stena Immaculate ... | 언론 요약 위주, AIS 궤적 정보 없음 |
| Scot Carrier Karin Høj collision investigation report ... | MAIB, DMAIB, SHK 중간보고서 |
| CommonOcean scenarios AIS Marine Cadastre recorded USA ... | 문서만, arXiv 2501.04988 발견 |
| colav-simulator NTNU AIS scenario ... | NTNU-TTO 저장소 |
| Mendeley Data ship encounter AIS trajectories near-miss ... | xxt5pft89k, Zhang 2024 |
| Frey Kargén Varró Assessing Scene Generation ... | ISSTA 논문 정보, 본문은 못 찾음 |
| AI Hub 자율운항 선박 AIS 항적 조우 상황 데이터셋 공개 | AI Hub 데이터 근거 없음(막다른 길). aihub.or.kr 직접 조회는 안 함 |
| Frey ISSTA 2025 COLREGS scene generation replication package ... | 재현 패키지 못 찾음(막다른 길) |
| "Ship Collision detection and classification employing AIS data" Genoa encounters | Martelli·Zaccone 저장소 초록만, 원문 없음 |
| 해양안전심판원 재결서 검색 공개 kmst.go.kr 재결정보 | data.go.kr 15159456 등 |
| Krasowski Althoff "Provable Traffic Rule Compliance ..." arXiv | arXiv 2402.08502 |
| COLREGs Encounter Benchmark 146,246 encounters ... | 이름으로는 못 찾음, Hagen 2023 발견 |
| HawaiiCoast_GT AIS ground truth dataset ... | Zenodo 8253611 |
| Staurnes Data-Driven Prediction ... NTNU thesis | 해당 논문 못 찾음(막다른 길) |
| colregs_encounter_benchmark github ... Hugging Face | 저장소 외 공개처 못 찾음, Wirbel 2026 발견 |
| "Do Better Trajectory Predictions Make Safer Ships" ... | 논문 못 찾음(막다른 길), Jurkus 2025 발견 |

### GitHub 검색 API

`AIS DCPA TCPA`, `ship encounter AIS`, `AIS near miss vessel`, `vessel collision risk AIS`, `AIS COLREGs encounter`, `CPA TCPA AIS`, `ship domain AIS`로 조회했다. `gh search repos`는 빈 결과라 공개 REST 검색으로 바꿨다. 여기서 **collision_avoidance_identifier, talay-ais-analytics, deviative**가 나왔고, deviative README에서 COLREGs Encounter Benchmark와 HawaiiCoast_GT를 알게 되었다. `ais-ship-analysis-project`는 README가 한 줄이라 제외, `ais-risk-research`는 NOAA 쌍 위험 지도 연구라 조우 데이터가 아니어서 제외했다. 코드 검색으로 `benchmark_explorer`의 JSON을 찾아 저장소 주소를 얻었다.

### 열지 못한 곳과 멈춘 지점

| 대상 | 결과 | 처리 |
|---|---|---|
| [Figshare 랜딩 페이지](https://figshare.com/articles/dataset/AIS_Trajectory_Dataset_for_Ship_Encounters_in_Congested_Waters/29412875) | 403 | 공식 공개 API의 메타데이터로 대체 |
| [MDPI 2077-1312/10/11/1588](https://www.mdpi.com/2077-1312/10/11/1588) (Zhu 2022, AIS 실조우 무작위 시험) | 403 | 우회하지 않고 중단. 데이터 공개 여부 확인 못함 |
| [mediaTUM CommonOcean 논문 PDF](https://mediatum.ub.tum.de/doc/1687691/1687691.pdf) | Anubis 접근 차단 | 우회하지 않고 중단 |
| [commonocean.cps.cit.tum.de](https://commonocean.cps.cit.tum.de/), `/scenarios` | 제목만 반환(자바스크립트) | 내장 브라우저는 쓰지 않음. 팀이 브라우저로 직접 보면 풀릴 수 있음 |
| gitlab.lrz.de (commonocean-scenarios, API) | 연결 실패 | 프로젝트 이름은 추측이었고 존재 여부도 확인 못함 |
| pypi.org 프로젝트 페이지 | 자바스크립트 오류 | PyPI JSON API로 대체 |
| [github.com/johannesskaro/multi-vessel-prediction](https://github.com/johannesskaro/multi-vessel-prediction) | 404 | PyPI README가 안내하는 저장소인데 열리지 않음. 죽은 링크 또는 비공개 |
| [web.ais.dk/aisdata](https://web.ais.dk/aisdata/) | 인증서 만료 | 무시하지 않고 중단 |
| [aisdata.ais.dk](https://aisdata.ais.dk/) | ECONNRESET | 중단 |
| [kmst.go.kr 재결 목록 추정 주소](https://www.kmst.go.kr/web/verdictList.do?menuKey=24) | 404 | 주소는 추측이었음. 실제 메뉴는 확인 못함 |
| [data.go.kr 15152753](https://www.data.go.kr/dcat/metadata/15152753) | 60초 시간 초과 | 재시도 안 함 |
| [OSTI 2282184](https://www.osti.gov/pages/biblio/2282184-correlating-real-world-incidents-vessel-traffic-off-coast-hawaii) | 연결 거부 | Sandia 페이지로 대체 |
| [Springer 10.1007/s44289-023-00001-6](https://link.springer.com/article/10.1007/s44289-023-00001-6) | 인증 서버로 리디렉션 | 중단 |
| [ScienceDirect S0029801824015427](https://www.sciencedirect.com/science/article/pii/S0029801824015427) | 403 | 중단 |
| [ouci.dntb.gov.ua Pairwise ship encounter ...](https://ouci.dntb.gov.ua/works/45dM2637) | 403 | 중단. 논문 원문 확인 못함 |
| [NTNU 석사논문 11250/2996836](https://ntnuopen.ntnu.no/ntnu-xmlui/handle/11250/2996836) | nva.sikt.no로 리디렉션 2회 | 추적 중단. 검색 요약(약 12만 조우)은 원문 미확인이라 본문에 넣지 않음 |

### 살펴봤지만 넣지 않은 것

- [Bokau 외, Atlantis Press 2025](https://www.atlantis-press.com/article/126028188.pdf): CPA–TCPA 실시간 탐지. 본문 거리 임계값이 "사전 정의"로만 나오고 코드·데이터 공개 언급을 찾지 못함.
- [SceneGEMS](https://conf.researchr.org/profile/ulfkargen): 해양 시나리오 생성·실행 도구 언급. 2026 MODELS 도구 트랙이라는 것 외에는 안 봄.
- 공개 메타데이터 응답에 다운로드 링크가 있었던 Mendeley `experiments data.xlsx`는 내려받지 않음.

### 기타 기록

- Cambridge의 Hagen 2023 페이지를 WebFetch로 읽었을 때 도구 요약이 "페이지 끝에 지시문이 있었지만 내용으로만 취급했다"고 알려 왔다. 원문은 받지 못했고 따르지도 않았다. 본문 추출값은 논문 내용 기준이다.
- 후보 1의 146,246건, talay의 조우 수는 각 README 자기 기재값이다. 저장소 신뢰성은 독립 검증하지 않았다.
- 위 수치 중 km·초·m/s 환산은 내가 계산한 값이고, GAVAE 파일 크기 일치도 계산으로 얻었다.
