# 해상 GPS 위조 데이터셋: 저장소별 전수 검색과 반례 찾기 (2026-12-01)

표기: 확인됨 = 출처에서 직접 봄, 확인 못함 = 찾지 못함, 추정 = 조사자 판단. 네 조건은 (1) 위조 구간 라벨 또는 시작/끝 시각, (2) 위치 시계열, (3) 위조 종류와 크기 또는 속도, (4) 해상이다. 범위는 선박 자기 GNSS 위치의 위조이고, 레이더 공격, 순수 재밍, AIS 신원 위조는 범위 밖이다.

## 질문 (a): 저장소마다 해상 위조 질의가 무엇을 돌려주는가

### Takeaway
22개 대상 저장소(그리고 Borealis, NVA를 덧붙여)를 하나씩 검색했다. 실측 선박 위치에 사람이 확인한 위조 라벨과 위조 크기/속도가 함께 붙은 공개 데이터셋은 어디에서도 나오지 않았다(확인됨, 이번 검색 범위 안에서). 다만 GitHub와 Zenodo에서 부분 반례가 새로 나왔다: 실측 AIS에 알고리즘이 붙인 위조 구간 목록(Raymaker), 유료였던 GASP-MASS의 무료 사본, 그리고 해상 위조를 만들어 내는 생성기 두 개다.

### Cited Findings

#### 검색 범위 표
| 저장소 | 실행한 질의 | 적중 수 | 해상 적중 | 판정 | 출처 |
|---|---|---|---|---|---|
| Zenodo | 영어 8묶음과 그 조합(약 30회), 한국어 4, 중국어 2, 노르웨이어 2 | 영어 질의별 총수는 기록 안 함 / 한국어 0 / 중국어 224, 247(전부 무관한 스팸) / "GNSS-forstyrrelser" 2,146(GNSS에 걸린 잡음), "GNSS AND forstyrrelser" 0 (확인됨) | MARSIM v1/v2, 파생 22133265, PilotTrace 23462523, 테스트베드 22112079, 23325143, (범위 밖: 21179580, 18634908) | 실측 라벨 해상 위조 없음, 합성/소프트웨어만 | [Source](https://zenodo.org/api/records) |
| DataCite | dataset 유형: 'spoofing AND (ship OR vessel OR maritime ...)', 'GNSS AND spoofing', 'GPS AND spoofing', meaconing / 전체 유형: AIS AND spoofing, jammertest, USV / 한국어, 중국어 | 34, 105, 120, 18 / 68, 22, 5 / 한국어 0 / 중국어 152(스팸) (확인됨) | 34건 안의 MARSIM, 22133265, 21179580, 18634908, Tórshavn AIS, 나머지는 잡음 | 새 해상 위조 데이터 없음 | [Source](https://api.datacite.org/dois) |
| OpenAIRE (graph v2) | dataset: maritime spoofing, NMEA spoofing, meaconing, jammertest, GNSS spoofing, GPS spoofing / software: maritime spoofing, GNSS spoofing / 한국어, 중국어 | dataset 4, 4, 11, 7, 40, 41 / software 3, 12 / 한국어/중국어 대부분 0 (확인됨) | MARSIM, 18634908, Tórshavn AIS / software는 LOKI 등 | 새 해상 위조 데이터 없음 | [Source](https://api.openaire.eu/graph/v2/researchProducts) |
| Figshare | maritime 계열, AIS spoofing, GNSS spoofing, GPS spoofing, meaconing, 다국어 전부 | 해상 질의 0 / 21, 37, 20, 1 / 다국어 0 (확인됨) | 0 (AIS spoofing 21건 중 관련 없음) | 없음 | [Source](https://api.figshare.com/v2/articles/search) |
| Hugging Face | 구문 질의(전부 0), 단어 질의 spoofing, spoof, jammertest, gnss, nmea | 47, 95, 2, 22, 2 (확인됨) | 해상으로 걸러 1건(NKODATALABS, 위조 아님) | 없음 | [Source](https://huggingface.co/api/datasets?search=spoofing) |
| Kaggle | 영어 키워드 전부(익명 API) | 질의별 총수 기록 안 함 | parsaashrafii 해상 이상(합성, 위조 없음), Vessel Waypoint(이미 알려짐) | 없음 | [Source](https://www.kaggle.com/api/v1/datasets/list) |
| Mendeley Data | 영어 키워드(페이지당 상위 10건), meaconing | 해상 위조 0 / meaconing 0 (확인됨) | Persian Gulf AIS-like(범위 밖) | 없음 | [Source](https://data.mendeley.com/api/research-data/search) |
| Harvard Dataverse | 명시 AND 질의 | 0~2(항공 관련 Borealis EZTJJG) (확인됨) | 0 | 없음 | [Source](https://dataverse.harvard.edu/api/search) |
| Dryad | 영어 키워드 전부 | 전부 0 / 점검용 "GNSS" 17, "AIS vessel" 13 (확인됨) | 0 | 없음 | [Source](https://datadryad.org/api/v2/search) |
| DataverseNO (NTNU 포함) | 영어, 노르웨이어 | 0 (확인됨) | 0 | 없음 | [Source](https://dataverse.no/api/search) |
| Borealis (추가) | spoofing 계열 | 1(항공) (확인됨) | 0 | 없음 | [Source](https://borealisdata.ca/api/search) |
| IEEE DataPort | maritime spoofing, GPS spoofing 키워드 페이지 | 해상 위조 1건 (확인됨) | GASP-MASS(이미 알려짐, 구독) / Tórshavn AIS, Dark Ships(범위 밖) | 새 항목 없음 | [Source](https://ieee-dataport.org/search?search_api_fulltext=maritime%20spoofing) |
| data.europa.eu | 영어 키워드, meaconing | OR 의미라 잡음이 많음 / meaconing 0 (확인됨) | 0 (dane.gov.pl "GNSS jammer jamming profiles"는 재밍) | 없음 | [Source](https://data.europa.eu/api/hub/search/search) |
| Papers with Code | 접속 | 서비스 종료, huggingface.co/papers/trending으로 넘어감 (확인됨) | 해당 없음 | 검색 불가 | [Source](https://paperswithcode.com/datasets) |
| GitHub | 영어 10종, 한국어, 중국어, 노르웨이어 | 'gnss spoofing ship' 1, 'gps spoofing vessel' 7, 'maritime spoofing' 27, 'ais spoofing' 43, 'nmea spoofing' 23, meaconing 9, 'usv spoofing' 1, jammertest 12, 'gnss spoofing dataset' 12, 'gps spoofing dataset' 12 / 다국어 0 (확인됨) | Raymaker, GASP-MASS 사본, maritime-pnt-integrity, maritime-ais-gnss, TrajRAG, DSAA, Red Sea 등 | 부분 반례가 나온 유일한 곳 | [Source](https://api.github.com/search/repositories) |
| Google Dataset Search | 영어, 한국어, 중국어, 노르웨이어 | 영어: Decorum Maritime 목록, nauticnexus 그림자 선단 페이지, Vessel Waypoint, GASP-MASS, SimulaMet, 시장 보고서 / USV와 다국어 0 (확인됨) | Decorum(상용, 로그인 필요), GASP-MASS | 새 공개 데이터 없음 | [Source](https://datasetsearch.research.google.com/) |
| scidb.cn | 직접 검색 페이지는 404, DataCite 접두어 10.57760로 대신 검색 | spoofing/欺骗 합쳐 13건, GNSS 관련 5건 (확인됨) | 0 | 없음 | [Source](https://api.datacite.org/dois?prefix=10.57760&query=spoofing) |
| research.fi (Etsin) | DataCite 접두어 10.23729 | spoofing 4 (확인됨) | 0 | 없음 | [Source](https://api.datacite.org/dois?prefix=10.23729&query=spoofing) |
| NTNU Open (NVA로 넘어감) | spoofing, NMEA spoofing | spoofing 약 120건, 대부분 논문 (확인됨) | 데이터셋 0 | 없음 | [Source](https://api.nva.unit.no/search/resources?query=spoofing) |
| AI Hub | GPS, 기만, 교란, 스푸핑, 항법, 선박 | 70, 2, 0, 2(얼굴 위조 판별), 3, 22 (확인됨) | 0 (71754 어선 조업패턴 항적에 위조 없음) | 없음 / 내려받기는 로그인 필요 | [Source](https://www.aihub.or.kr/aihubdata/data/list.do) |
| data.go.kr | GPS 교란, GPS 기만, 위치 기만, 선박 위조 신호, GPS 교란 데이터 | "GPS 교란" 1(우주항공청 태양흑점 영상), 나머지 0 (확인됨) | 0 | 없음 | [Source](https://www.data.go.kr/tcs/dss/selectDataSetList.do) |
| KDX | 접속 | kdx.kr, www.kdx.kr 둘 다 DNS 해석 실패 (확인됨) | 확인 못함 | 검색 불가 | [Source](https://kdx.kr) |
| 해양수산 빅데이터 플랫폼 | 접속 | www.bigdata-sea.kr DNS 해석 실패 (확인됨) | 확인 못함 | 검색 불가 | [Source](https://www.bigdata-sea.kr) |

#### 결과가 없었던 검색 (빈 결과 기록)
- Dryad는 모든 위조 질의에서 0건이었다. 같은 API가 "GNSS"에 17건, "AIS vessel"에 13건을 돌려주므로 API 고장은 아니다 (확인됨) [Source](https://datadryad.org/api/v2/search?q=GNSS).
- 한국어 키워드(GPS 기만 선박, GPS 교란 데이터, 위치 기만, 선박 위조 신호)는 Zenodo, DataCite, Figshare, HF, GitHub, Google Dataset Search에서 모두 0건이었다 (확인됨) [Source](https://zenodo.org/api/records?q=%EC%84%A0%EB%B0%95).
- 노르웨이어 "GNSS-forstyrrelser skip"은 GitHub, Figshare, DataverseNO, Google Dataset Search에서 0건, Zenodo에서는 "GNSS"에만 걸린 무관 2,146건이었다 (확인됨) [Source](https://zenodo.org/api/records?q=GNSS-forstyrrelser).
- 중국어 "船舶 GPS 欺骗 数据集", "北斗 欺骗 船"은 GitHub, Figshare에서 0건, Zenodo와 DataCite에서는 무관한 스팸만 나왔다 (확인됨) [Source](https://api.datacite.org/dois?query=%E6%AC%BA%E9%AA%97).
- "USV spoofing"은 GitHub 1건, DataCite 5건이었고 USV 위조 데이터는 없었다 (확인됨) [Source](https://api.github.com/search/repositories?q=usv+spoofing).
- data.europa.eu에서 meaconing은 0건이었다 (확인됨) [Source](https://data.europa.eu/api/hub/search/search?q=meaconing).

#### 접근 제한
- AI Hub는 목록 검색은 로그인 없이 되지만 내려받기는 로그인이 필요하다 (확인됨) [Source](https://www.aihub.or.kr/aihubdata/data/list.do).
- Decorum Maritime의 표본 데이터는 로그인 뒤에 있다. 로그인하지 않고 넘어갔다 (확인됨) [Source](https://brickroad.network/public-index/decorum-maritime.com/maritime-gnss-integrity-and-spoofing-jamming-event-data-live).
- GASP-MASS의 IEEE DataPort 판은 구독이 필요하다 (확인됨, 이전 조사) [Source](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships).

### Inferences
- 데이터 전용 저장소(Zenodo, Figshare, Dryad, Dataverse, Mendeley)에는 해상 위조 데이터가 MARSIM 계열 말고는 없다. 새 항목은 거의 모두 GitHub 저장소 안의 CSV나 생성 코드로 나왔다 (추정). 그래서 앞으로 새 항목을 찾으려면 GitHub와 arXiv 부록 링크를 보는 편이 맞다 (추정).
- 한국과 중국 저장소에는 이 주제의 공개 데이터가 보이지 않는다 (추정). 국내 기관 자료가 있다면 공개 저장소가 아닌 과제 성과물 형태일 가능성이 크다 (추정).

### Gaps
- KDX와 해양수산 빅데이터 플랫폼은 DNS 실패로 검색하지 못했다. 도메인이 바뀌었는지 확인하지 못했다.
- Zenodo와 Kaggle은 질의마다 총 적중 수를 모두 기록하지 않았다. 해상 관련 적중만 기록했다.
- Mendeley는 질의당 상위 10건만 봤다. 그 아래 결과는 확인 못함.
- scidb.cn의 자체 검색 페이지는 404였다. DataCite에 등록되지 않은 scidb 항목은 놓쳤을 수 있다.
- brickroad.network의 Decorum 페이지에는 자동 도구를 향한 지시문으로 보이는 글이 있었다. 데이터로만 취급했고 따르지 않았다. 내용은 검증하지 않았다.

## 질문 (b): 키워드 묶음별로 무엇이 걸리고, 해상인가

### Takeaway
영어 키워드에서만 해상 적중이 나왔고, 해상 위조에 직접 맞는 것은 "maritime spoofing", "gps spoofing vessel", "gnss spoofing" 계열의 GitHub 결과였다. "AIS spoofing"은 거의 모두 AIS 신원 위조(범위 밖)였고, "jammertest boat"와 "meaconing"은 육상 또는 해안 육상 측정만 돌려주었다. 이미 알려진 24개 항목은 대부분 2026-11-02 뒤로 바뀌지 않았다.

### Cited Findings

#### 영어 키워드별 해상 적중
- "maritime spoofing (dataset)": GitHub 27건에서 Raymaker, maritime-pnt-integrity, maritime-ais-gnss, Red Sea, DSAA가 나왔다. 모두 해상이다 (확인됨) [Source](https://github.com/search?q=maritime+spoofing&type=repositories). OpenAIRE dataset 4건은 MARSIM, 18634908, Tórshavn이다 (확인됨) [Source](https://api.openaire.eu/graph/v2/researchProducts?search=maritime%20spoofing&type=dataset).
- "GPS spoofing vessel": GitHub 7건에 InesAg405(GASP-MASS 사본), Danial-yd, sauletrep 과제가 있다. 해상이다 (확인됨) [Source](https://github.com/search?q=gps+spoofing+vessel&type=repositories).
- "GNSS spoofing ship": GitHub 1건, Zenodo에서 MARSIM과 PilotTrace, 테스트베드 22112079가 나왔다. 해상이다 (확인됨) [Source](https://zenodo.org/records/23462523).
- "AIS spoofing": DataCite 68건, GitHub 43건, Figshare 21건. 대부분 AIS 신원/항적 위조나 SAR 대조이고, 선박 자기 GNSS 위조 데이터는 없다 (확인됨) [Source](https://api.datacite.org/dois?query=AIS%20AND%20spoofing).
- "NMEA spoofing": GitHub 23건, OpenAIRE 4건. SimulaMet Jammertest(육상 차량)와 소비자 기기 도구가 대부분이다. 해상 아님 (확인됨) [Source](https://huggingface.co/datasets/SimulaMet/gnss-nmea-jammertest25).
- "meaconing": DataCite 18, OpenAIRE 11, GitHub 9, Figshare 1. 가장 바다에 가까운 것은 Hel Peninsula 해안 육상 관측소(22092085)다. 선박 탑재 아님 (확인됨) [Source](https://zenodo.org/records/22092085).
- "jammertest boat": Jammertest 2025 계획의 그룹 1.13은 "Jamming attacks with jammers on board a ship"(페리)로 재밍만이다. 일부 위조 시나리오는 바다 위 고도 200 m 시작 위치를 모사하지만 선박 수신기 위조가 아니다 (확인됨) [Source](https://github.com/NPRA/jammertest-plan).
- "USV spoofing": 데이터 없음 (확인됨) [Source](https://api.github.com/search/repositories?q=usv+spoofing).

#### 한국어, 중국어, 노르웨이어 키워드
- 한국어 4종은 AI Hub와 data.go.kr에서만 몇 건이 걸렸고 모두 해상 위조와 무관했다. AI Hub "스푸핑" 2건은 얼굴 위조 판별, data.go.kr "GPS 교란" 1건은 태양흑점 영상이다 (확인됨) [Source](https://www.data.go.kr/tcs/dss/selectDataSetList.do).
- 중국어: scidb에서 GNSS 위조는 GPS-SpoofIQ, Satellite spoofing interference data, Multi-Constellation, TEXBAT 사본, 강화학습 MATLAB 코드다. 선박 관련은 0건이다 (확인됨) [Source](https://api.datacite.org/dois?prefix=10.57760&query=spoofing).
- 노르웨이어: 해상 적중 0건 (확인됨) [Source](https://dataverse.no/api/search?q=forstyrrelser).

#### 해상이 아닌 새 적중 (2026-11-02 이후 새로 보거나 이전 목록에 없던 것)
- Jammertest 2025 Fraunhofer IIS: Zenodo 21332689와 HF FelixOtt/fraunhoferIIS_jammertest2025, Bleik 육상 시험장, HDF5, CC BY-SA 4.0, 5.75 MB zip. 해상 아님 (확인됨) [Source](https://zenodo.org/records/21332689).
- FGI Jammertest 2025 GNSS interference dataset: 874.6 MB, CC BY 4.0, Septentrio PolaRx5, 위조 시나리오 6종, 육상. 해상 아님 (확인됨) [Source](https://etsin.fairdata.fi/dataset/095782a8-4e31-456e-8719-7021b4c96362).
- Closed-loop Webots dataset of GPS and IMU faults, spoofing and slow drift attacks in connected autonomous vehicles: 2026-11-26 생성, CC BY 4.0, 617 MB, 차량 36대, 600 s 에피소드 26개, 느린 GPS drift 공격(SMARTDRIFT) 포함. 해상 아님, 그러나 느린 drift 라벨이 있는 차량 유사 사례다 (확인됨) [Source](https://zenodo.org/records/24521547).
- GPS-SpoofIQ: 측정/모사 GPS L1 C/A IQ, 유선 주입, 모사 끌어가기 속도 6/12/24 m/s, 약 500 GB, 공개 유예. 해상 아님 (확인됨) [Source](https://www.scidb.cn/detail?dataSetId=8529647a398947e5b5072840d9a83eee).
- Satellite spoofing interference data for pseudorange, carrier phase, and Doppler: 해상 아님 (확인됨) [Source](https://www.scidb.cn/detail?dataSetId=94c99e1e9f5e46e0a88d064d2a6d5c52).
- Android GNSS Raw Measurements in Spoofing Environments: 무반향실 측정, 해상 아님 (확인됨) [Source](https://zenodo.org/records/22289148).
- Hel Peninsula 해안 관측소: meaconing 흔적, 22 MB, 육상 고정 (확인됨) [Source](https://zenodo.org/records/22092085).
- 그 밖에 해상 아님 (확인됨): Trust GNSS 24144264(Sayyaf 사용) [Source](https://zenodo.org/records/24144264), 단일 안테나 24122908(제한, TEXBAT) [Source](https://zenodo.org/records/24122908), 지리공간 GNSS 이상과 ACLED 15665065(항공) [Source](https://zenodo.org/records/15665065), AoA 23260460 [Source](https://zenodo.org/records/23260460), HF Omrilevi123와 Demmonics gnss-jamming-spoofing-detection(합성, 휴대폰 수준) [Source](https://huggingface.co/datasets/Demmonics/gnss-jamming-spoofing-detection), Kaggle diixueni/gps-spoofing-dataset(UAV) [Source](https://www.kaggle.com/datasets/diixueni/gps-spoofing-dataset).

#### 범위 밖 (한 줄씩)
- GNSS Jamming Impact on Marine Geophysical Survey(21179580): 선박 재밍, 키프로스 EEZ, CC BY 4.0 [Source](https://zenodo.org/records/21179580).
- 선박 안전 교차계층(18634908): case2_ais_spoofing.csv는 합성 SAR 대 AIS 사건 300건, alert 전부 True, 선박별 시계열 없음 [Source](https://zenodo.org/records/18634908).
- MARSS-2025 Marine IoT Sensor Dataset: 해양 IoT 센서 위조 [Source](https://zenodo.org/doi/10.5281/zenodo.15553597).
- AIS Signal and Channel Dataset, Tórshavn: AIS 신호 [Source](https://ieee-dataport.org/documents/ais-signal-and-channel-dataset-torshavn-harbor-and-surrounding-islands-faroe-islands).
- Kaggle parsaashrafii maritime-vessel-anomaly-ais-dataset: 합성 이상, 위조 없음 [Source](https://www.kaggle.com/datasets/parsaashrafii/maritime-vessel-anomaly-ais-dataset).
- Mendeley Persian Gulf AIS-like Dataset: 합성 3만 건, 위험 라벨, 위조 없음 [Source](https://data.mendeley.com/datasets/dbwfcf3bzm).

#### 이미 알려진 항목: 변화 확인
| 항목 | 이번 확인 | 변화 | 출처 |
|---|---|---|---|
| Sayyaf JammerTest 2024 (15911589) | 3개 판, 마지막 갱신 2025-11-09 | 없음 (확인됨) | [Source](https://zenodo.org/records/15911589) |
| Tuni2025 (17249795) | 13개 판, 마지막 갱신 2025-10-23 | 없음 (확인됨) | [Source](https://zenodo.org/records/17249795) |
| GATEMAN D8.2 (3532660) | 1개 판 | 없음 (확인됨) | [Source](https://zenodo.org/records/3532660) |
| MARSIM (8202802, 8202936) | v1, v2만 있음 | 없음 (확인됨) | [Source](https://zenodo.org/records/8202936) |
| MARSIM 파생 특성표 (22133265) | 단일 판, 2026-10-13 | 없음 (확인됨) | [Source](https://zenodo.org/records/22133265) |
| VeReMi 계열 (20081895, 19665762) | 새 판 없음 | 없음 (확인됨) | [Source](https://zenodo.org/records/20081895) |
| SimulaMet gnss-nmea-jammertest25 (HF) | 수정 2026-08-17 | 없음. 새 맥락: NVA에 논문 "GNSS Jamming and Spoofing Detection Using NMEA Data"(2026)가 올라옴 (확인됨) | [Source](https://api.nva.unit.no/publication/01a1c5c8b709-866b0a94-4bc2-4e92-8158-93b99434f3cc) |
| SimulaMet NMEA 파생 (IEEE DataPort) | 검색 결과에 다시 나옴, NVA에도 등록 | 세부 변화 확인 안 함 | [Source](https://ieee-dataport.org/documents/simulamet-jammertest-2025-nmea-derived-dataset) |
| HiFi-NAV-38M | 2026-01-28 | 없음 (확인됨) | [Source](https://huggingface.co/datasets/davidfoss/hifi-nav-38m) |
| AV-GPS-Dataset | 마지막 push 2024-04-11 | 없음 (확인됨) | [Source](https://github.com/mehrab-abrar/AV-GPS-Dataset) |
| UAV-GPS-Spoofing-Dataset | 2024-04-25 | 없음 (확인됨) | [Source](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset) |
| VAARA | 2026-04-06 | 없음 (확인됨) | [Source](https://github.com/UniVaasaDigiEco/VAARA) |
| CARLA GNSS Spoofing Detection Benchmark | Kaggle과 GitHub 모두 2026-10-27 | 없음 (확인됨) | [Source](https://www.kaggle.com/datasets/hussainazmat/carla-gnss-spoofing-benchmark) |
| Vessel Waypoint Routes | v4, 2026-05-21 / 설명에 "synthetic GNSS jamming/spoofing baselines"가 있으나 라벨 없음 | 없음 (확인됨) | [Source](https://www.kaggle.com/datasets/andpereira/vessel-waypoint-routes-1min-sail-simulation) |
| GNSS Dataset Part I~V (Mendeley ccdgjcfvn5) | 바뀌지 않음 / Kaggle의 reem214 등은 재업로드 | 없음 (확인됨) | [Source](https://data.mendeley.com/datasets/ccdgjcfvn5) |
| FGI-SpoofRepo, FGI Jammer Test 2023 | Etsin 목록에 그대로 있음 | 세부 변화 확인 안 함 | [Source](https://etsin.fairdata.fi/dataset/367379a8-7d78-4b08-91f0-8027ce7a621b) |
| Multi-Constellation GNSS Spoofing Dataset (scidb) | 목록에 그대로 있음 | 세부 변화 확인 안 함 | [Source](https://www.scidb.cn/detail?dataSetId=86d8dd5f6b5348cd928c65d25898a845) |
| GASP-MASS (IEEE DataPort) | 구독 그대로 | 새 사실: GitHub에 무료 사본 있음 (질문 (c) B) | [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS) |

### Inferences
- "AIS spoofing" 키워드는 이 과제에서 잡음이 크다. 결과 대부분이 신원 위조나 SAR 대조라서 범위 밖이다 (추정).
- 이미 알려진 항목이 한 달 사이 거의 그대로라서, 이전 조사의 표는 날짜만 고치면 계속 쓸 수 있다 (추정).

### Gaps
- Renault Zoe(10.57745/3C63J0), UAV Attack Dataset, TEXBAT, OAKBAT, SatGrid, Pik 표(11411991), Aissou 표(z7dj3yyzt8), FGI 두 저장소, Multi-Constellation은 이번에 세부 변화를 확인하지 않았다. 검색 결과에 다시 나타난 것만 확인했다.
- GitHub 'gnss spoofing ship' 1건의 저장소 이름은 기록하지 못했다.
- HF Omrilevi123 데이터셋의 정확한 ID는 Demmonics와 같은 이름 꼴(gnss-jamming-spoofing-detection)로 보이지만 페이지를 열어 확인하지 않았다.

## 질문 (c): 해상 적중 항목의 세부 정보와 네 조건 충족 여부

### Takeaway
실측 선박 위치에 위조 구간이 붙은 공개 자료는 Raymaker의 DMA 재현 결과 하나뿐이다. 이것도 라벨이 알고리즘 판정이고, 위치는 DMA 공개 AIS를 다시 받아야 하며, 위조 크기는 순간 이동 거리(km)뿐이고 drift 속도는 없다. 그 밖의 해상 항목은 합성 라벨(GASP-MASS 사본) 또는 생성기(maritime-pnt-integrity, maritime-ais-gnss)다. 결론: "라벨 달린 공개 해상 위조 데이터셋은 없다"는 가설은 실측과 drift 속도 기준으로는 유지되지만, 부분 반례가 넷 있다.

### Cited Findings

#### 네 조건 요약
| 항목 | (1) 라벨 | (2) 위치 시계열 | (3) 종류와 크기/속도 | (4) 해상 | 실측/합성 |
|---|---|---|---|---|---|
| A. Raymaker DMA 재현 | 부분(알고리즘 시작/끝) | 충족(DMA 재다운로드 필요) | 부분(최대 순간 이동 km, 기하 축) | 충족 | 실측 AIS, 알고리즘 라벨 |
| B. GASP-MASS GitHub 사본 | 충족(행 단위) | 약함(선박당 대부분 1행) | 확인 못함 | 충족 | 실측 AIS에 합성 위조 |
| C. maritime-pnt-integrity | 충족(실행 중 생성) | 충족(1 Hz) | 충족(0.5/1/2 m/s drift) | 충족 | 실측 AIS 진실값, 합성 센서 |
| D. maritime-ais-gnss | 충족(실행 중 생성) | 충족(1 Hz) | 충족(180 m 점프, 0.05~1.0 m/s drift) | 충족 | 합성 |
| E. Domain-Agnostic-TrajRAG | 부분(공백 구간) | 충족 | 불충족 | 충족 | 실측 AIS, 위조 위치 없음 |
| F. DSAA Maritime-AIS-Anomaly | 코드로 주입 | 데이터 없음 | 코드에 drift 속도 | 충족 | 데이터 미포함 |
| PilotTrace (23462523) | 충족 | 충족 | 부분(위조 오프셋) | 충족 | 완전 합성 |
| Red Sea (ashim1600) | 부분(규칙 판정) | 부분 | 불충족 | 충족 | 실측 추정, 출처 불명 |

(각 칸의 근거는 아래 항목별 인용에 있다. 판정 자체는 추정이다.)

#### A. Raymaker: maritime_spoofing_measurement, DMA 재현 결과
- 저장소 생성 2026-01-29, 마지막 push 2026-05-21 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement).
- 라이선스는 "Academic Review License"다. 재배포, 상업 이용, 파생물, 허락 없는 실데이터 실행을 금지한다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement).
- dma_validation 모듈은 덴마크 해사청(DMA) 공개 AIS로 코펜하겐 근처 발트해 "Cluster 12"를 재현한다. 기간은 2024-12-03부터 2024-12-17까지다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation).
- 탐지 규칙: 칼만 잔차 5 km 초과, 속도 60 kn 초과, 선택적 육지 판정, 그리고 다수결로 시작하는 상태 기계(FSM). 육지 판정은 기본으로 꺼져 있다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation).
- results/baltic_episodes.csv: 확정 구간 97개, 선박(MMSI) 20척, 구간 길이 최소 30분, 중앙값 90분, 최대 432분, 첫 시작 2024-12-03 04:17, 마지막 끝 2024-12-17 23:59 (확인됨, 파일에서 직접 계산) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results).
- 열 이름: start, end, duration_min, n_points, n_violations, dev_frac, speed_frac, land_frac, mmsi (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results).
- baltic_per_day.csv: 날마다 확정 선박 3~9척 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results).
- baltic_flagged_vessels.csv: 선박별 max_jump_km가 최대 약 8,760 km, 기하 축은 cross, E-W 등, 직선 적합 R² 포함 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results).
- 함께 들어 있는 aisdk-2024-12-03_SAMPLE.zip은 합성 표본이다. README가 "not real AIS data and is not evidence of spoofing"이라고 적는다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation).
- README에는 개발 환경에서 aisdata.ais.dk에 접근하지 못해 실제 파일을 받지 못했다는 메모가 있다. 실제 일별 파일은 각각 압축 해제 시 2~4 GB이고 저장소에 없다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation).
- README는 표시된 MMSI 일부가 MMSI 재사용이나 송신기 고장일 수 있다고 경고한다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation).
- noaa_validation: 멕시코만 2024-12-31. NOAA로 10/634척, Spire로 13/1,196척을 회수했다(이전 조사에서 확인). 표본 결과에는 MMSI 200000000, 300000000 같은 자리표시자 모양 번호가 있다 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/noaa_validation).
- 연결 논문은 arXiv 2609.37676이다. 이전 조사는 "궤적 공개 안 됨"이라고 적었다 (확인됨) [Source](https://arxiv.org/html/2609.37676v1).
- 표본 간격: DMA AIS 원자료를 그대로 쓰므로 선박과 송신 상태에 따라 다르다 (추정). 크기 1 MB 미만의 CSV 결과 파일 몇 개 (확인됨) [Source](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results).

#### B. GASP-MASS 무료 사본 (GitHub InesAg405)
- 저장소 생성 2025-09-10, 마지막 push 2025-11-18, 라이선스 표시 없음 (확인됨) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS).
- Data/gps_spoofing data.csv, 853,930 바이트. 6,351행, MMSI 4,892개, NOAA AIS 2020-01-01 00:00:00부터 05:02:04까지 (확인됨, 파일에서 직접 계산) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data).
- 라벨: Normal 5,401행, Spoofed 950행. Spoofed가 있는 MMSI 456개 중 453개는 두 라벨을 다 가진다 (확인됨) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data).
- 선박당 행 수: 3,971척은 1행뿐이고, 50행인 선박은 3척이다 (확인됨) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data).
- 열: MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, speed_calc, acceleration, delta_heading, speed_ma, acceleration_ma, delta_heading_ma, LAT_pred, LON_pred, prediction_error, Label (확인됨) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data).
- prediction_error 중앙값: Spoofed 약 1.2e-4, Normal 0 (확인됨). 단위가 도(degree)라면 약 13 m다 (추정) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data).
- 원본 AIS CSV, 정제 CSV, Simulator_env.ipynb 노트북도 들어 있다 (확인됨) [Source](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS).
- 같은 자료의 IEEE DataPort 판은 DOI 10.21227/9zcb-qb02, 구독 필요 (확인됨, 이전 조사) [Source](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships).

#### C. maritime-pnt-integrity (생성기)
- 저장소 생성 2026-10-19, MIT (확인됨) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).
- 진실 궤적: 샌디에이고 2023-06-15 USCG/NOAA AIS 실측 20척, 1 Hz로 보간, data/tracks/san_diego_2023-06-15.json(463,911 바이트)로 커밋됨 (확인됨) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).
- 모사 센서: GNSS 1 Hz, 속도계와 자이로컴퍼스 10 Hz, 실행마다 최대 0.5 m/s의 미지 해류 (확인됨) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).
- 시나리오: nominal, outage, jamming, spoofing. 사건은 600 s에 시작해 300 s 이어진다. 위조는 무작위 방향으로 0.5, 1, 2 m/s 끌어가기(drag-off)이고 sensors.py의 spoof_rate_ms, spoof_dir_rad로 정한다 (확인됨) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).
- 결과: 480회 실행, 위조 공격 120회 중 98.3% 탐지 (확인됨, 저장소 README) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).
- 라벨 파일은 저장되어 있지 않고 실행할 때 만들어진다 (확인됨) [Source](https://github.com/aaryanpallath/maritime-pnt-integrity).

#### D. maritime-ais-gnss (생성기와 DMA 지표)
- 저장소 생성 2026-11-16, MIT (확인됨) [Source](https://github.com/ThemistoklisSakkas/maritime-ais-gnss).
- B부: 1시간 연안 항해 모사. 공격은 2,400 s에 시작해 900 s 이어진다. 점프 180 m 대 drift 0.2 m/s, drift 훑기 0.05, 0.1, 0.2, 0.3, 0.5, 1.0 m/s, 해류 [0.20, 0.10] m/s, GNSS 1 Hz, 속도계 1 Hz(눈금 오차 0.5%) (확인됨) [Source](https://github.com/ThemistoklisSakkas/maritime-ais-gnss).
- A부: DMA 2025-06-02부터 06-06까지 GNSS 간섭 지표(보른홀름 재밍). 재밍이라 범위 밖이다 (확인됨) [Source](https://github.com/ThemistoklisSakkas/maritime-ais-gnss).

#### E. Domain-Agnostic-TrajRAG
- 생성 2026-11-09, 라이선스 NOASSERTION (확인됨) [Source](https://github.com/rubensass/Domain-Agnostic-TrajRAG).
- 해상 "spoofing blackout"은 각 구간 뒤쪽 절반을 가리는 방식으로 모사한다. NOAA AIS 항로 HOU-SHIPCHANNEL과 LA-LONGBEACH, 각 시험 항해 125개, Open-Meteo 기상 포함. 위조된 위치 값은 없고 복원 과제다 (확인됨) [Source](https://github.com/rubensass/Domain-Agnostic-TrajRAG).

#### F. Anonymous-Author-DSAA/Maritime-AIS-Anomaly-Detection
- 생성 2026-05-27, 라이선스 없음. DMA AIS에 위조를 코드로 주입하고 drift 속도별 탐지 누적분포를 낸다. 데이터는 없고 metrics.json만 있다 (확인됨) [Source](https://github.com/Anonymous-Author-DSAA/Maritime-AIS-Anomaly-Detection).

#### G. 그 밖의 해상 모사와 소프트웨어
- PilotTrace Navigation Replay Pack: 2026-10-19, AGPL-3.0, 0.09 MB, GNSS 거부 상황의 완전 합성 해상 재생 자료, 위조 오프셋을 포함한 열화 사건 라벨 (확인됨) [Source](https://zenodo.org/records/23462523).
- A Software Testbed for Coordinated Multi-Sensor Fusion Cyber Attacks on Maritime Navigation Networks: 2026-08-26, CC BY 4.0, 0.053 MB zip, 소프트웨어만, GNSS 장악 시나리오 포함, 데이터 없음 (확인됨) [Source](https://zenodo.org/records/22112079).
- When Low False-Alarm Rates Fail to Generalize: MIT, R 모사, MARSIM 사용 (확인됨) [Source](https://zenodo.org/records/23325143).
- ZZC-CR7/gnss-spoofing-monitoring-gate: 2026-11-29 생성, MIT, MARSIM 위 결과 (확인됨) [Source](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate).
- raphael-leonard/naval-cyber-lab: 2026-11-02 생성, 빈 저장소 (확인됨) [Source](https://github.com/raphael-leonard/naval-cyber-lab).

#### H. 실측은 있으나 데이터가 공개되지 않은 것
- BeJamDetect 보고서(BSH/DLR, 2024 v2.0, 93쪽 PDF): 2018~2023년 BSH와 연방경찰 선박 탑재 시험. 보고서일 뿐 데이터 아님 (확인됨) [Source](https://doi.bsh.de/10.57802/ekj6-1326).
- DLR 2018 "Experimental validation of GNSS repeater detection based on antenna arrays for maritime applications": 선박 두 척 실험 논문, 데이터 없음 (확인됨) [Source](https://doi.org/10.60692/9746q-8hm06).
- LOKI(스페인 해군 SDR 전자전 시스템): 제한 소프트웨어 (확인됨) [Source](https://zenodo.org/records/18785690).
- Decorum Maritime(DIDI GNSS): 출시 전 상용 데이터, 위치 결정마다 Trust Score와 Spoof 상태, 표본은 로그인 필요, 첫 납품 2027년 1분기 (확인됨) [Source](https://brickroad.network/public-index/decorum-maritime.com/maritime-gnss-integrity-and-spoofing-jamming-event-data-live).
- ashim1600/Martime_jamming_spoofing: 2025-11-12, MIT, 홍해. 선박 "meetings" 자료와 AIS 항적에서 비현실 속도 규칙으로 "suspected jamming"을 붙인 CSV(RedSea_GPS_Jamming_Classified_analysis.csv, 33 MB, 받지 않음) (확인됨) [Source](https://github.com/ashim1600/Martime_jamming_spoofing).
- Danial-yd/GPS_Spoofing_Detection_Maritime(2025-03-26, 라이선스 없음)와 sauletrep/GPSspoofing(2025-03-25, DMA 2024-08-25 과제): 수업 과제, 이상 CSV (확인됨) [Source](https://github.com/Danial-yd/GPS_Spoofing_Detection_Maritime), [Source](https://github.com/sauletrep/GPSspoofing).
- HF NKODATALABS maritime-navigation-anomalies-preview: NOAA 통항 집계 미리보기, 위조 라벨 아님 (확인됨) [Source](https://huggingface.co/datasets/NKODATALABS/maritime-navigation-anomalies-preview).

### Inferences
- 가설 판정: "라벨 달린 공개 해상 위조 데이터셋은 없다"는 문장 그대로는 이미 틀렸다. MARSIM과 GASP-MASS 사본이 합성이지만 라벨 달린 공개 해상 자료이기 때문이다 (추정). 팀이 뜻하는 "실측 선박 위치, 사람이 확인한 위조 구간, drift 속도까지" 기준으로는 반례가 없다 (추정).
- 이전 조사의 "Raymaker 궤적 공개 안 됨"은 고쳐야 한다. 구간 목록(MMSI, 시작, 끝)이 공개되어 있고, 위치는 DMA 공개 AIS에서 다시 만들 수 있다 (추정). 다만 라이선스가 재배포와 파생물을 막으므로, 팀은 구간 목록을 참고 자료로만 쓰고 결과물에 그대로 싣지 않는 편이 안전하다 (추정).
- Raymaker 구간은 수천 km 순간 이동 형태라서, 팀이 다루는 느린 drift 위조와 성격이 다르다. 탐지기 평가에서 "명백한 점프" 대조군으로는 쓸 수 있다 (추정).
- 팀의 실험 설계에 가장 가까운 것은 maritime-pnt-integrity다. 실측 AIS 진실값, 1 Hz, 0.5~2 m/s drift, 고정된 시작과 길이를 갖고 MIT라서 재현 비교에 쓸 수 있다 (추정). 그러나 AIS가 대략 분 단위라 1 Hz 진실값은 보간이다 (추정).
- GASP-MASS 사본은 선박 대부분이 1행뿐이라 시계열 탐지기 평가에는 맞지 않는다 (추정).

### Gaps
- Raymaker results 폴더의 결과가 실제 DMA 파일로 돌린 것인지 확인 못함. README의 샌드박스 메모와 결과 파일이 함께 있어 판단이 갈린다. 날짜 범위(15일)와 구간 수로 보면 실제 실행 결과로 보이지만 추정이다. 확인하려면 DMA 파일 15개(압축 해제 30~50 GB)를 받아 다시 돌려야 한다.
- Raymaker 라이선스가 results CSV에도 적용되는지 확인 못함. 라이선스 문구는 "code"를 대상으로 적혀 있다.
- GASP-MASS의 위조 종류와 크기는 파일에 없다. Simulator_env.ipynb를 읽지 않아 주입 방식은 확인 못함.
- Red Sea CSV의 원자료("meetings", Menifot 데이터)가 어디서 왔는지 확인 못함. 33 MB라 받지 않았다.
- Decorum Maritime의 표본은 로그인이 필요해 보지 못했다.
- BeJamDetect와 DLR 2018 시험의 원자료를 얻는 길은 기관 문의 말고는 찾지 못했다. 저자 문의는 팀 결정으로 하지 않는다("author contact needed"로 기록).
