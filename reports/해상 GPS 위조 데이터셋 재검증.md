# 해상 위조 라벨은 나왔고 드리프트 정답은 없다

2026-11-02 조사의 결론 "라벨이 붙은 공개 해상 GNSS 위조 데이터는 없다"는 문장 그대로는 이제 틀렸다. 리즈대 SpoofCloudFinder 팀이 실제 AIS 2,909,832행(선박 14,373척, 2026년 4~5월)에 메시지별 위조 라벨을 붙여 GitHub에 공개했다. 이 파일 하나가 팀 조건 (1) 라벨, (2) 위치 시계열, (4) 해상을 함께 채운다 ([GitHub](https://github.com/digital-freelancing/SpoofCloudFinder)). 저장소가 2026-06-23에 만들어졌으므로 이것은 새로 생긴 자료가 아니라 지난 조사가 놓친 자료다 ([커밋 목록](https://github.com/digital-freelancing/SpoofCloudFinder/commits/main)). 그러나 **네 조건을 실제 선박으로 모두 채운 공개 자료는 이번에도 없다.** 공개된 실제 선박 라벨은 3 km와 50 kn를 넘는 지역형 점프만 후보로 삼기 때문에 (3) 위조 크기와 속도가 없고, 팀이 다루는 0.3~1.5 m/s 드리프트는 구조적으로 라벨에 들어갈 수 없다 ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)). 네 조건을 다 채우는 것은 시뮬레이션 녹화(MARSIM), 코드를 돌려야 나오는 생성기 둘, 저자 문의가 필요한 다롄해사대의 실선 주입 기록뿐이다 ([IOP](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3)). 바다 위 경로로 실제 RF 위조를 보낸 시험의 시각 정답은 Jammertest 2023 시험 17.1.8(16분 4초)이 유일한데, 그 구간의 위치 시계열은 공개되지 않았다 ([2023 로그](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)). 그래서 팀 문서의 문장은 "실제 선박 위치에 독립 검증된 위조 라벨과 위조 크기나 속도를 함께 붙여 재사용 가능하게 공개한 데이터는 찾지 못했다"로 고친다. 검증 근거는 시뮬레이션을 유지하고, SpoofCloudFinder를 점프형 내부 대조로, 두 생성기를 독립 구현 교차 확인으로 덧붙인다. 이미 인용한 9건은 링크가 모두 살아 있고, Holm의 DOI와 Raymaker, Park의 판 번호 세 곳만 고치면 된다.

접속일은 모두 2026-12-01이다. 근거는 조사 노트 6개(실측, AIS 사건, 시뮬레이션과 테스트베드, 논문별 공개 상태, 저장소 전수 검색, 추천 논문)이고, 2026-11-02 보고서와 노트에서 아직 맞는 내용을 함께 썼다. **(추정)** 표시는 판단이고, 표시가 없는 값은 출처에서 직접 본 값이다.

## 실제 선박 위조 기록으로 네 조건을 다 채운 공개 자료는 0건이다

팀 조건은 탐지기 입력에서 나온다. 탐지기는 1 s 간격 GPS 위치를 속력계와 자이로 추측항법과 비교하고, 위조 속도 0.3~1.5 m/s를 540 s(가상 시나리오)에서 최대 1,440 s(금문교)까지 본다(`docs/detector-design.md`, `docs/real-data.md`). 그래서 검증 자료에는 **(1) 어느 표본이 위조인지 또는 시작과 끝 시각, (2) 위치 시계열, (3) 위조 유형과 크기나 속도(m/s 드리프트), (4) 해상**이 함께 있어야 한다. 2026-11-02 보고서 본문은 "해상 실측이면서 구간 라벨과 위치 시계열을 함께 갖춘 공개 데이터는 없다"고 적었고, 라벨이 있는 공개 해상 자료로 MARSIM과 그 파생본만 들었다.

이번 재검증은 반례를 세 종류로 찾았다. 첫째, **실제 AIS에 라벨을 붙인 공개 파일**(SpoofCloudFinder)이 있어 지난 보고서 본문의 문장을 정면으로 깬다. 둘째, **실제 AIS에서 뽑은 선박별 위조 구간표**(Raymaker 등)가 공개 저장소에 있지만 라이선스가 사용을 막는다. 셋째, **합성이지만 네 조건을 다 채우는 자료**(MARSIM, 생성기 둘)와 **실선 기록에 위조를 주입한 비공개 자료**(다롄해사대)가 있다. 어느 반례도 "실제 선박, 독립 검증된 정답, 위조 크기나 속도, 재사용 허가"를 한꺼번에 주지 못한다.

| 자료                                                                                                                                            | 성격                     | (1) 라벨                | (2) 위치열            | (3) 유형, 크기              | (4) 해상          | 공개 상태              |
| --------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------- | --------------------- | ------------------ | ----------------------- | --------------- | ------------------ |
| [SpoofCloudFinder parquet](https://github.com/digital-freelancing/SpoofCloudFinder)                                                           | 실제 AIS, 전문가 검토 알고리즘 라벨 | 충족(메시지별 `y_true`)     | 충족(AIS, 분 단위)      | 없음(3 km, 50 kn 넘는 점프만)  | 충족              | GitHub 공개, 라이선스 없음 |
| [Raymaker 결과 CSV](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results)                             | 실제 AIS, 알고리즘 구간        | 부분(MMSI별 시작, 끝, 분 단위) | 공개 DMA, NOAA에서 재구성 | 부분(최대 점프 km, 기하 축)      | 충족, 항공기 MMSI 섞임 | 열람 가능, 사용 금지       |
| [MARSIM](https://zenodo.org/records/8202936)                                                                                                  | 시뮬레이션 NMEA             | 충족(파일 단위, 60 s부터)     | 충족(1 Hz, 120 s)    | 표기상 충족, 단위 불명           | 모의 해상           | CC BY 4.0          |
| [GASP-MASS](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS)                                                      | 실제 AIS에 합성 위조          | 충족(행 단위)              | 약함(선박당 1~2행)       | 노트북 코드에만(도/행)           | 충족              | GitHub 무료, 라이선스 없음 |
| [Sakkas 생성기](https://github.com/ThemistoklisSakkas/maritime-ais-gnss)                                                                         | 합성                     | 실행 시 생성               | 실행 시 1 Hz          | 충족(0.05~1.0 m/s)        | 모의 선박           | MIT 코드             |
| [maritime-pnt-integrity](https://github.com/aaryanpallath/maritime-pnt-integrity)                                                             | 실제 AIS 경로에 모의 센서       | 실행 시 생성               | 실행 시 1 Hz          | 충족(0.5, 1, 2 m/s)       | 충족              | MIT 코드             |
| [Jiang 등 2026](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3)                                                                   | 실선 기록에 소프트웨어 주입        | 충족                    | 충족(GNSS 1 Hz)      | 충족(램프 0.5~3 m/s)        | 충족              | 요청 시(저자 문의)        |
| [Jammertest 2023 17.1.8](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)                                         | 실제 RF 위조, 위조 경로가 바다    | 충족(초 단위 로그)           | 없음                 | 부분(경로 그림)               | 위조 궤적 모양만       | 사이트 문서, 라이선스 미확인   |
| [Kystverket 2023](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf) | 선박용 수신기, 차량 탑재         | 시험 로그로 맞출 수 있음        | 있으나 비공개            | 시험 카탈로그                 | 아님(육상)          | 비공개                |
| [Kurt 등 2026](https://strathprints.strath.ac.uk/95869/)                                                                                       | 선교 시뮬레이터               | 국면 시각 고정              | 로그 있음              | 램프 약 2.5 m/s 뒤 300 m 유지 | 시뮬레이터           | 비공개(윤리)            |
| [GPSPATRON 2025](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/)             | 실제 선상 측정               | 확인 못함                 | 확인 못함              | 일부                      | 충족              | 원자료는 미팅 협의         |
| [Laura Bassi 2026](https://zenodo.org/records/20344101)                                                                                       | 위조 없는 선박 GNSS          | 없음                    | 충족(2 Hz)           | 없음                      | 충족              | CC BY 4.0          |

반대 입장도 일리가 있다. SpoofCloudFinder 저자는 정답을 만든 방법과 탐지 방법이 같은 가정을 공유해 순환 검증 위험이 있다고 스스로 적는다 ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)). 그 라벨을 "정답"이 아니라 "다른 탐지기의 출력"으로 보면, 지난 결론의 취지는 살아 있다고 말할 수 있다. 그러나 라벨은 점프 필터 후보를 사람이 눈으로 판정해 붙였고, 파일은 실제 선박 위치와 메시지별 라벨을 담는다. 그러므로 정직한 판정은 이렇다. **넓은 문장("라벨 달린 공개 해상 위조 데이터 없음")은 틀렸다. 좁힌 문장("실제 선박에 독립 검증된 정답과 위조 크기나 속도를 붙여 재사용 가능하게 공개한 데이터 없음")은 맞다.** 빠진 것은 라벨 자체가 아니라 독립 정답, 드리프트 속도, 재사용 허가다.

## 바다 위 실제 위조는 시각만 공개되고 위치열은 기관 안에 있다

실측 쪽에서 가장 중요한 새 사실은 Jammertest 2023의 **시험 17.1.8 "Sailing (route 5), ship scenario"**가 실제로 송신되었다는 것이다. 공식 로그는 **2023-09-21 17:30:01~17:46:05 CEST(UTC+2), 위조 출력 25 dBm**을 초 단위로 적는다 ([2023 로그](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)). 시험 계획서는 이 시험을 재밍 없는 GPS L1 C/A, L2C, L5와 Galileo E1, E5 위조로 정의하고, 출발점을 Bleik 항구로 둔다. 실제 위성과 같은 궤도력을 써서 목표 지점에서 실제 신호와 수백 ns 안으로 맞추므로, 목표 지점의 정지 수신기는 처음에 위치 변화가 거의 없다 ([2023 시험 계획서](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf)). 계획서 지도의 route 5는 Bleik 항구에서 서쪽 섬을 한 바퀴 도는 고리이고, 축척 막대로 재면 약 7~8 km다. 16분 4초에 다 돌았다면 평균 약 8 m/s다 **(추정)**. 현재 카탈로그는 같은 시험을 2.3.14, 0.316 W로 다시 번호를 매겼고 "시작 위치에 있는 배가 실제 신호와 맞는 위조를 받는다"고 설명한다 ([tests.tex](https://github.com/NPRA/jammertest-plan/blob/main/Latex/tests.tex)). 같은 날 17:00:03~17:15:03에는 항구 고정 위치에 시각만 +900 s 옮긴 19.1.8도 송신되었다. 다만 두 시험 모두 2023 송신 계획서에는 없어 현장에서 추가된 것으로 보인다 **(추정)** ([2023 송신 계획](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Transmission-plan.pdf)).

문제는 위치열이다. 공개된 2023 녹음인 FGI Jammer Test 2023은 재밍 4.1.5와 위조 16.1.1, 17.1.6만 담고 17.1.8은 없다 ([Etsin](https://etsin.fairdata.fi/dataset/2eee8cfd-db00-4e46-bd62-d7632c09c700)). Jammertest 2023 논문은 일부 데이터를 참가자와 저자에게 문의하라고만 적는다 ([Engineering Proceedings 88(1):15](https://www.mdpi.com/2673-4591/88/1/15)). 배 위 수신기로 위조를 받은 세션은 2022~2025 로그와 2026 송신 계획 어디에도 없고, 2026 계획 JSON 5개에는 2.3.14, 2.5.29, 1.13이 아예 빠졌다 ([2026-09-16 계획](https://github.com/NPRA/jammertest-plan/blob/main/transmission-plan-2026-09-16.json)). 17.1.8을 받은 수신기는 대부분 Bleik 육상에 있었을 것이므로, 녹음이 나와도 "바다 위 경로로 끌려간 육상 수신기"이고 조건 4는 위조 궤적의 모양만 채운다 **(추정)**. 그래도 로그가 초 단위라, 그 시각 Bleik에서 1 Hz 이상 기록한 공개 녹음이 하나만 나와도 바로 라벨을 붙일 수 있다.

같은 해 노르웨이 연안청(Kystverket) 보고서는 **선박용 SOLAS 수신기 Furuno GP-170, SAAB R5 SUPREME NAV MkII, JRC JLR-8600**을 렌터카 지붕 안테나에 연결하고 NMEA를 원문과 해석본으로 기록했다. 위조 시험에서 JRC는 위조 경로를 정확히 따라갔고, SAAB는 침로와 속력만 따라갔으며, Furuno는 떠다녔다. 보고서는 "상당한 양의 데이터"를 저장했다고만 적고 공개나 요청 절차를 적지 않는다 ([Kystverket 보고서](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf)). 선박 수신기의 실제 반응이 수신기마다 갈린다는 이 결과는 팀이 "위조 GPS가 항법 출력에 그대로 들어온다"고 가정할 때 단서로 달 만하다.

네 조건에 가장 가까운 실선 자료는 2026-11-12에 나온 **다롄해사대 Jiang 등(Measurement Science and Technology 37, 456302)**이다. 톈진항에서 차오페이뎬항까지 약 6시간 항해한 작업선의 GNSS 1 Hz, 자이로컴퍼스 10 Hz, IMU 100 Hz 기록에 위조를 항법해 수준에서 주입했다. 30 s 구간마다 5초째에 시작하고, 점프 5~100 m, 선형 램프 0.5~3 m/s, 2차 램프 0.03~0.3 m/s²를 시험 묶음당 2,376건 넣었다 ([IOP](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3)). 램프 0.5~1.5 m/s가 팀 범위와 겹치지만, 실제 RF 위조가 아니고 속력계가 없으며 30 s 구간은 팀 실행 길이보다 훨씬 짧다. 데이터는 선박 궤적이 민감하다는 이유로 "합리적 요청 시 저자 제공"이라, 2026-11-02 팀 결정(저자 문의 안 함)에 따라 쓸 수 없다.

나머지 해상 실측은 접근이 닫혀 있다. GPSPATRON의 남부 발트해 연구선 측정(2025-06-23~10-14)은 위조 누적 4일 5시간 24분을 보고한다. 보고서 PDF(25.4 MB)는 이제 폼 없이 받을 수 있지만, 원자료는 여전히 미팅 협의다 ([GPSPATRON](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/)). Stanford Kriezis 등의 동지중해 선박 F9P 기록은 확장판 arXiv 2509.13600에서도 공개 문구가 없다 ([arXiv](https://arxiv.org/abs/2509.13600)). Gattis 등의 그단스크만 TDOA 연구는 배 위 노드가 없고 "생성하거나 분석한 데이터셋이 없다"고 명시한다 ([GPS Solutions](https://link.springer.com/article/10.1007/s10291-026-02061-5)). 대신 위조 없는 선박 기록으로 **R/V Laura Bassi의 216일(2025-09-26~2026-04-29) u-blox ZED-F9P 기록**이 새로 나왔다. `UBX-NAV-PVT`, `RXM-RAWX`(2 Hz), `MON-SPAN`, RINEX 3.04를 CC BY 4.0으로 공개했지만 zip 하나가 80.29 GB이고 자이로와 속력계 언급은 없다 ([Zenodo 20344101](https://zenodo.org/records/20344101)). 해상 위조 원자료는 Kystverket, GPSPATRON, Stanford, KRISO, 다롄해사대 모두 기관 안에 머물고, 공식 데이터 요청 절차를 공개한 곳은 찾지 못했다.

## AIS 사건 자료가 실제 선박 라벨을 처음 공개했지만 점프형뿐이다

**SpoofCloudFinder 데이터셋**은 리즈대 Czapski와 Abbas의 논문 "Tracking GNSS Deception at Sea"에 딸린 parquet 하나(67,837,770 바이트)다. 2026-04-01~05-31의 **2,909,832행, MMSI 14,373개, 양성 261,627행(8.99%)**이고 열은 `timestamp, mmsi, lat, lon, sog, cog, y_true, original_file`이다 ([README](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/README.md)). 원천은 DMA 일별 파일, Fintraffic(Digitraffic) MQTT, AISStream.io, AISHub 네 곳이고, 저장소 파일은 전체 수집분 중 라벨을 붙인 부분집합이다. 논문은 OpenAlex 기준 2026-11-24 LNCS 장으로 실렸다 ([OpenAlex](https://api.openalex.org/works/doi:10.1007/978-3-032-45236-8_35)). 라벨은 3 km와 50 kn를 넘는 점프 후보를 전문가가 눈으로 보고 정했다. 정상처럼 보이는 항적 3개 넘게가 한 곳으로 튀면 그곳을 위조 목표 지역으로 보고, 그 안의 점만 양성으로 했다. 평가 세트(2026-05)에서 기준 군집 385개 중 180개를 찾았고, 메시지 F1 83.7%, 군집 F1 56.5%였으며 영국해협과 북해의 참양성은 0이었다 ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)). 지역 사례는 칼리닌그라드(2026-04-28~05-05, 45,334건, 141척), 호르무즈(5,103건, 745척), 상트페테르부르크(151,188건, 140척) 등이고 군집 평균 지속은 41~137시간이다.

이 파일을 팀 탐지기에 그대로 넣으면 세 군데에서 틀어진다. 첫째, **원래 항적과 복귀 점은 음성**이라 위조가 시작된 직후 구간이 음성으로 들어 있어, 탐지 지연을 재면 늦게 잡은 것이 정답처럼 보인다 **(추정)**. 둘째, README의 요약표에 위도 최소 -90, 최대 91, SOG 최대 333, COG 최대 409.5 같은 AIS 결측 표지값이 남아 있다 ([README](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/README.md)). 셋째, 노트북 예시 선박의 보고 간격이 3분 45초, 1분 53초라 1 s 입력으로 쓰려면 보간해야 한다 ([dataset_profile.ipynb](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/dataset_profile.ipynb)). 저장소 라이선스는 GitHub API에서 null이므로 재배포는 안 된다고 보는 편이 안전하다 **(추정)**. 같은 팀의 실시간 API는 사건별 지역, 시작 시각, 지속, 영향 선박 수를 주지만 MMSI는 주지 않는다 ([/api/events](https://spoofcloudfinder.digitalfreelancing.co.uk/api/events)). 데이터 요청 폼은 저자 연락이라 팀 규칙상 쓰지 않는다.

**Raymaker 등(조지아공대)의 실명 공개 저장소**는 지난 보고서의 "궤적이 공개되지 않는다"를 고치게 한다. arXiv v2(2026-10-12, IEEE S&P 2027 게재 예정)의 부록 A가 이 저장소를 인용하고, NOAA로 멕시코만 사건을, DMA로 발트 사건을 다시 만드는 파이프라인을 넣었다고 적는다 ([v2 PDF](https://arxiv.org/pdf/2609.37676v2)). `dma_validation/results/`에는 2024-12-03~17의 **구간 97개, MMSI 20개, 구간 길이 30~432분(중앙값 90분)** 표가 있다. NOAA 표본은 2024-12-31 하루의 10척, 12구간이고, 최대 점프는 85.9~3,553.6 km다 ([results](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results), [NOAA README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/noaa_validation/README.md)). 라벨 규칙은 등속 칼만 잔차 5 km, 60 kn 위반이 30분 창에서 70%를 넘으면 시작, 120분 정상이면 끝이다 ([README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/README.md)). 그러나 직접 세어 보면 DMA 20개 MMSI 중 7개가 111로 시작하고 97구간 중 77개를 차지한다. 111 접두어는 수색구조 항공기 형식이라 60 kn 기준에 걸린 오탐일 가능성이 크고 **(추정)**, 이들을 빼면 13척, 20구간만 남는다. NOAA 10척 중 4척은 README가 자리표시 MMSI라고 밝힌다. DMA README는 여전히 개발 환경에서 DMA 파일을 받지 못했다고 적어, 결과 CSV가 실제 파일로 돌린 것인지도 확정할 수 없다 ([dma_validation README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/dma_validation/README.md)). 무엇보다 LICENSE가 "Academic Review License"로 재배포, 파생, 허가 없는 실데이터 실행, 심사 외 사용을 금지하고, 2026-12-01에도 바뀌지 않았다 ([LICENSE](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/LICENSE)).

나머지 AIS 자료는 날짜나 규칙 플래그만 준다. SeaSpoofFinder는 v2가 2026-02-20 철회된 상태 그대로이고, 데이터 사이트는 Wayback에도 404만 남았다. 다만 v1 HTML 본문은 지금도 열리고, 상트페테르부르크 변위가 주로 남북 약 50 km라고 적는다 ([v1 HTML](https://arxiv.org/html/2602.16257v1)). 2026-11-16에 생긴 `maritime-ais-gnss`의 DMA 2025-06-02~06 분석은 9,470만 메시지에서 보른홀름 주변 셀시간 24개를 표시했지만 공개 정답이 없다고 README가 밝힌다 ([GitHub](https://github.com/ThemistoklisSakkas/maritime-ais-gnss)). 페르시아만 원시 AIS(`hormuz-ais`)와 흑해 추적기(`BlackSeaAIS`)는 라벨이 없거나 덤프가 없다 ([hormuz-ais](https://huggingface.co/datasets/yasumorishima/hormuz-ais), [BlackSeaAIS](https://github.com/AlexGP32/BlackSeaAIS)). Windward, Kpler, Lloyd's List 같은 업체는 집계만 발표하고, gpsjam.org와 Stanford 간섭 지도는 항공기 ADS-B 기반이다 ([gpsjam FAQ](https://gpsjam.org/faq), [rfi.stanford.edu](https://rfi.stanford.edu/)).

두 공개 라벨 세트가 같은 한계를 갖는 데는 이유가 있다. 둘 다 "여러 척이 한 목표로 튀는" 지역형 위조를 찾도록 문턱을 3 km와 50 kn(SpoofCloudFinder), 5 km와 60 kn(Raymaker)로 잡았다. **문턱 아래의 느린 드리프트는 정의상 후보가 되지 못한다.** 그래서 AIS에서 뽑은 라벨이 앞으로 아무리 늘어도 팀의 한 척 표적 드리프트(0.3~1.5 m/s)는 공개 라벨에 나타나지 않을 것이다 **(추정)**.

## 시뮬레이션과 테스트베드에서는 생성기만 네 조건을 채운다

**MARSIM**은 그대로다. Zenodo 버전은 v1(8202802)과 최신판(8202936, 마지막 수정 2024-07-11) 둘뿐이다 ([버전 API](https://zenodo.org/api/records/8202802/versions?size=10)). 1 Hz NMEA, 파일당 120 s, 절반은 60 s부터 위조, 20 kn, 43,320 pcap이라는 구조는 네 조건을 표기상 모두 채운다 ([README_MARSIM](https://github.com/fkie-cad/mana/blob/main/README_MARSIM.md)). 그러나 shift speed 단위가 문서는 m/s, [매개변수 그림](https://zenodo.org/records/8202936/files/parameter_space.png)은 kn로 어긋나는 문제는 이번에도 풀리지 않았다. kn가 맞다면 최소 드리프트가 약 2.06 m/s라 팀 범위 밖이다. 2026-11-29에 생긴 재사용 저장소의 진단표는 A3 위조 녹화의 계산 SOG 중앙값을 23.1 kn(정상 20.1 kn)로 적는다. 실제 끌림이 격자 최댓값보다 훨씬 작다는 단서이지만, 단위를 판정하지는 못한다 ([marsim_physical_diagnostic.csv](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate/blob/HEAD/results/marsim_physical_diagnostic.csv)). 보고서에서 MARSIM을 쓸 때는 Fraunhofer 데이터셋인지, 이스탄불공대의 "MARSIM Bridge Simulator"인지 구분해야 한다. 이름만 같고 다른 것이다 ([Kurt 등 PDF](https://strathprints.strath.ac.uk/95869/7/Kurt-etal-CS-2026-Utilising-EEG-and-eye-tracking-in-maritime-GNSS-spoofing-incidents.pdf)).

**GASP-MASS(Agrebi 등, IEEE Access 2025)**는 이번에 파일을 열어 성격이 분명해졌다. 구독형 DataPort 판의 파일 크기(552.12, 589.87, 833.92 KB)가 GitHub `Data/` 파일(559,969, 604,031, 853,930 바이트)과 거의 같아 같은 자료로 보인다 **(추정)**. GitHub에서는 무료로 받을 수 있다 ([DataPort](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships), [GitHub Data](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data)). 최종 CSV는 NOAA AIS 2020-01-01 새벽 다섯 시간의 **6,351행 = Normal 5,401 + Spoofed 950**이고, 선박 3,971척은 1행뿐이다. 위조는 `Simulator_env.ipynb`가 행 번호로 넣는다. "점진 드리프트"는 앞 500행(MMSI 453개에 걸침)의 위경도에 행마다 0.00005도를 더한 것이고, 점프는 100~199행에 +1도(약 111 km)를 더한 것이다. 나머지는 시각을 +5시간 옮긴 재방송, +10 s 메이커닝, 무작위 위치의 유령 선박 3척이다 ([노트북](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/blob/main/Jyputer%20notebook/Simulator_env.ipynb)). 드리프트가 여러 선박에 걸친 누적이라 m/s로 바꿀 수 없고, 위조 행 950개 중 600개는 같은 MMSI, 같은 시각의 정상 행이 따로 남아 있다. 시계열 탐지기에 넣으면 한 선박이 동시에 두 곳에 있게 된다. GitHub 라이선스는 없다 ([GitHub API](https://api.github.com/repos/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS)).

팀 조건에 가장 잘 맞는 것은 **코드로 데이터를 만드는 생성기 둘**이다. 2026-11-16에 생긴 Sakkas의 `maritime-ais-gnss`(MIT)는 수중 속력과 침로, 일정 선회율, 균일 조류로 선박을 움직인다. 공격 창 2,400~3,300 s(900 s)에 **드리프트 0.05, 0.1, 0.2, 0.3, 0.5, 1.0 m/s**와 180 m 점프를 넣는다. GNSS와 속력계(눈금 오차 0.5%)는 1 Hz이고, 조류는 [0.20, 0.10] m/s다 ([GitHub](https://github.com/ThemistoklisSakkas/maritime-ais-gnss), [attacks.py](https://github.com/ThemistoklisSakkas/maritime-ais-gnss/blob/HEAD/src/maritime/nav/attacks.py)). 저자 보고로는 전술급 MEMS 0.3 m/s, 항법급 FOG 0.2 m/s부터 드리프트 탐지율 100%이고, 저자가 "수신기 수준 위조기가 아니라 위치 오프셋"이라는 한계를 밝힌다. 에포크별 시계열 파일은 저장소에 없다. `maritime-pnt-integrity`(MIT)는 2026-10-19 뒤 바뀌지 않았다. 샌디에이고 실제 AIS 20척을 1 Hz로 보간한 진실 궤적에 속력계와 자이로 10 Hz, 최대 0.5 m/s 미지 해류를 얹는다. 위조는 600 s부터 300 s 동안 0.5, 1, 2 m/s로 끌어간다 ([GitHub](https://github.com/aaryanpallath/maritime-pnt-integrity)). 둘 다 팀 시뮬레이터와 같은 합성 등급이라 외부 검증이 아니라 **독립 구현끼리의 교차 확인**에만 쓸 수 있다.

선교 시뮬레이터 실험은 기록이 피험자 자료와 묶여 닫혀 있다. Kurt 등(Computers & Security 166, 104908)은 해기사 61명이 이스탄불 해협 남행 통항 중 ECDIS로 가는 GNSS 입력에 위조를 받게 했다. 7분에 시작해 9분까지 횡방향 오차 약 300 m로 키운 뒤 유지했으므로 램프는 약 2.5 m/s다. 데이터는 피험자 비밀과 윤리 제한으로 공개하지 않는다 ([Strathprints](https://strathprints.strath.ac.uk/95869/)). NTNU 계열 Amro 등(Information 13(3) 104)은 Bridge Command와 OpenCPN 사이에 NMEA 중간자 공격을 넣고 메시지별 Normal/Attack 라벨을 붙였다. 그러나 위치 조작은 45도 이동 같은 큰 점프이고, 데이터는 요청 시 공유다 ([MDPI](https://www.mdpi.com/2078-2489/13/3/104)). 새로 공개된 NMEA 테스트베드 자료 둘에도 위조 구간이 없다. Project Haris는 NAVI-TRAINER 10 s 스냅숏 127,069개와 실습선 NMEA 2000 스냅숏 17,088개(CC BY 4.0)이고, 다른 하나는 한국 스마트선박 SOAR 보충 자료다 ([Zenodo 21994503](https://zenodo.org/records/21994503), [Zenodo 22069255](https://zenodo.org/records/22069255)). USV 쪽은 Wang 등(JMSE 13(12) 2269)이 "새 데이터 없음"을 명시하고, ArduPilot SITL 위조 도구와 로그는 모두 드론용이다 ([MDPI](https://www.mdpi.com/2077-1312/13/12/2269)). Chen 2026의 `case2_ais_spoofing.csv`는 서로 이어지지 않는 300개 사건이고 `alert`가 전부 True라 정상 표본이 없다 ([Zenodo 18634908](https://zenodo.org/records/18634908)).

공개 문서에 수치가 있는 해상 시뮬레이터 위조 속도는 MARSIM 격자 최소 약 2.06 m/s(kn라면), Kurt 램프 약 2.5 m/s다. **팀 범위 0.3~1.5 m/s를 덮는 공개 해상 자료는 두 생성기뿐이다.** 비해상이지만 비슷한 사례로, 2026-11-26 공개된 Webots 차량 자료(CC BY 4.0, 617 MB, 600 s 에피소드 26개)가 느린 GPS 드리프트 공격(SMARTDRIFT)에 라벨을 붙였다 ([Zenodo 24521547](https://zenodo.org/records/24521547)).

## 논문 32편 중 연락 없이 받을 수 있는 데이터는 3편뿐이다

2019~2026년에 선박 자기 위치 위조를 탐지하거나 평가한 논문 32편(기간 밖 Bhatti 2017 포함)을 하나씩 보면 **공개 3, 요청 시 2, 비공개 1, 공개 문구 없음 13, 확인 못함 13**이다. 공개 3편은 SpoofCloudFinder, GASP-MASS, MARSIM이다. 실선 데이터를 쓴 탐지 논문(다롄해사대 계열, DTU, Stanford)은 모두 원자료를 내지 않았다 ([Jiang 등](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3), [Dagdilelis 등](https://arxiv.org/abs/2202.03268), [Kriezis 등](https://arxiv.org/abs/2509.13600)).

| 논문 | 데이터 | 공개 상태 |
|---|---|---|
| [Czapski, Abbas 2026, LNCS](https://doi.org/10.1007/978-3-032-45236-8_35) | DMA, Digitraffic, AISStream, AISHub | 공개(라이선스 없음) |
| [Agrebi 등 2025, IEEE Access](https://doi.org/10.1109/access.2025.3637541) | NOAA AIS에 합성 위조 | 공개(GitHub, 라이선스 없음) |
| [Spravil 등 2023, JMSE](https://www.mdpi.com/2077-1312/11/5/928/htm) | 시뮬레이션(MARSIM) | 공개(CC BY 4.0) |
| [Jiang 등 2026, MST](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3) | 작업선 6시간 + 주입 | 요청 시 |
| [Amro 등 2022, Information](https://www.mdpi.com/2078-2489/13/3/104/htm) | Bridge Command NMEA | 요청 시 |
| [Raymaker 등 2026 v2](https://arxiv.org/abs/2609.37676) | Spire(상용) + NOAA, DMA 재현 | 비공개(코드 열람만) |
| [Park, Cho, Son 2026 v2](https://arxiv.org/abs/2603.11055) | KRISO 국가 AIS 아카이브 | 공개 문구 없음 |
| [Kriezis 등 arXiv 2509.13600](https://arxiv.org/abs/2509.13600) | 노르웨이, 폴란드, 동지중해 F9P | 공개 문구 없음 |
| [Wang 등 2025, JMSE](https://www.mdpi.com/2077-1312/13/12/2269/htm) | USV 시뮬레이션 | 새 데이터 없음 |
| [Singh 등 2022, Mathematics](https://www.mdpi.com/2227-7390/10/21/4097/htm) | MarineCadastre 9항차 + 시뮬레이션 | 해당 없음 |
| [Evans-Lee, Lamb 2024](https://arxiv.org/abs/2410.03889) | MarineCadastre 2019, 2020 | 공개 원자료만 |
| [SeaSpoofFinder 2026](https://arxiv.org/abs/2602.16257) | aisstream.io | 철회 |

방향은 분명하다. 실선 기록에 위조를 사후 주입하는 설계(Jiang 2026, 姜毅 등 2024, Dagdilelis 2022)가 늘고 있다. 지난 보고서가 고른 "실제 선박 로그 + 드리프트 주입" 우회로와 같은 길이다 ([姜毅 등](https://search.napstic.cn/literature/periodical/010hych202406013)). 그러나 다롄해사대 그룹은 2022, 2024, 2025, 2026년 논문에서 한 번도 원자료를 공개하지 않았다. 이 논문들은 데이터가 아니라 **방법 비교 대상**이다. 한국어 쪽은 KoreaScience에서 선박 GNSS 위조 탐지 실험 논문을 찾지 못했고, 공공데이터포털에서 "스푸핑"과 "GPS 재밍"은 0건이었다 ([KoreaScience 검색](https://www.koreascience.kr/search.page?keywords=GPS%20%EC%8A%A4%ED%91%B8%ED%95%91), [data.go.kr](https://www.data.go.kr/tcs/dss/selectDataSetList.do?keyword=GNSS)). 한국 기관이 참여한 해상 위조 연구는 Park 등뿐인데 v2에도 공개 문구가 없다.

저장소 전수 검색도 같은 답을 냈다. 22개 대상 저장소와 덧붙인 Borealis, NVA를 영어, 한국어, 중국어, 노르웨이어로 훑었다. 데이터 전용 저장소(Zenodo, Figshare, Dryad, Dataverse, Mendeley, DataCite, OpenAIRE)에서 해상 위조 자료는 MARSIM 계열 말고 나오지 않았다. Dryad는 모든 위조 질의에서 0건이었고, 같은 API가 "GNSS"에 17건을 돌려주므로 고장은 아니다 ([Dryad API](https://datadryad.org/api/v2/search?q=GNSS)). **새 항목은 거의 모두 GitHub 저장소 안의 CSV나 생성 코드로 나왔다.** IEEE DataPort의 `gps spoofing` 키워드 페이지는 여전히 두 건이다 ([DataPort 키워드](https://ieee-dataport.org/keywords/gps-spoofing)). Papers with Code는 서비스가 끝나 Hugging Face로 넘어가고, KDX와 해양수산 빅데이터 플랫폼은 DNS 해석에 실패해 검색하지 못했다 ([Papers with Code](https://paperswithcode.com/datasets), [KDX](https://kdx.kr)). 상용 Decorum Maritime은 위치해마다 Trust Score와 위조 상태를 붙인 자료를 2027년 1분기 첫 납품으로 예고하지만 표본은 로그인 뒤에 있다. 그 페이지에는 자동 도구를 향한 지시문으로 보이는 글이 있었고, 조사자는 데이터로만 다루고 따르지 않았다 ([Decorum 색인](https://brickroad.network/public-index/decorum-maritime.com/maritime-gnss-integrity-and-spoofing-jamming-event-data-live)).

이번 조사가 보지 못한 곳도 분명하다. CNKI, 万方, KCI, DBpia, ScienceON은 결과 목록을 읽지 못했고, ION 학회 페이지는 403, Ocean Engineering 본문은 차단이었다. SpoofCloudFinder parquet(67.8 MB)과 GPSPATRON 보고서 PDF(25.4 MB)는 20 MB 제한으로 받지 않았다. 그래서 한국과 중국 쪽 판정은 "없다"가 아니라 "이 범위에서 못 찾았다"이다.

## 11-02 이후 새로 나온 것보다 그때 놓친 것이 컸다

판정을 바꾼 것은 새 출판물이 아니라 지난 조사가 놓친 GitHub 자료였다. SpoofCloudFinder 저장소(2026-06-23), Raymaker 실명 저장소의 결과 CSV(2026-05-21 업로드), Jammertest 지난 회차 로그(파일 경로 2026/05)는 모두 11-02 전에 있었다. 11-02 뒤에 새로 나온 것은 판정을 바꾸지 않고 근거를 보탰다.

| 항목 | 날짜 | 구분 | 판정에 준 영향 |
|---|---|---|---|
| [SpoofCloudFinder parquet](https://github.com/digital-freelancing/SpoofCloudFinder) | 저장소 2026-06-23, LNCS 2026-11-24 | 놓침, 이후 게재 | 지난 보고서 본문 문장을 깸 |
| [Raymaker 실명 저장소 결과 CSV](https://github.com/annaraymaker/maritime_spoofing_measurement) | 결과 2026-05-21, v2 2026-10-12 | 놓침(익명 저장소만 봄) | "궤적 비공개"를 "구간표 공개, 사용 금지"로 고침 |
| [Jammertest 지난 회차 로그](https://www.jammertest.no/previous-jammertests/) | 파일 경로 2026/05 | 놓침("결과 페이지 없음"은 틀림) | 바다 경로 실제 위조의 시각 정답 확보 |
| [Kystverket 2023 보고서](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf) | 2023 | 이번에 새로 찾음 | 선박용 수신기 반응 근거, 비공개 |
| [GASP-MASS GitHub 사본](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS) | 2025-09-10 생성 | 지난번 동일 여부 미확인 | DataPort와 같은 자료로 보임(추정), 무료 공개 확인, 시계열 탐지 불가 판정 |
| [SeaSpoofFinder v1 HTML](https://arxiv.org/html/2602.16257v1) | 2026-02 | 상태 확인 | 철회는 그대로, 본문은 읽힘 |
| [Park 등 v2](https://arxiv.org/abs/2603.11055) | 2026-08-13 | 판 갱신 | 공개 문구 여전히 없음 |
| [Jiang 등 MST](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3) | 2026-11-12 | 새로 나옴 | 네 조건에 가장 가까운 실선 자료, 요청 시 |
| [Sakkas maritime-ais-gnss](https://github.com/ThemistoklisSakkas/maritime-ais-gnss) | 2026-11-16 | 새로 나옴 | 팀 범위 드리프트 생성기 |
| [Webots 차량 드리프트](https://zenodo.org/records/24521547) | 2026-11-26 | 새로 나옴 | 비해상 느린 드리프트 라벨 사례 |
| [ZZC-CR7 MARSIM 재사용](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate) | 2026-11-29 | 새로 나옴 | 새 데이터 없음, 단위 단서만 |
| [Jammertest 2026 송신 계획](https://github.com/NPRA/jammertest-plan/blob/main/transmission-plan-2026-09-16.json) | 2026-09 | 이전 빈칸 채움 | 선박 시험 없음 |
| [MARSIM](https://zenodo.org/records/8202936), [maritime-pnt-integrity](https://github.com/aaryanpallath/maritime-pnt-integrity), Raymaker LICENSE | 2024-07-11, 2026-10-19 | 변화 없음 | 그대로 |

이 표가 주는 교훈은 검색 방법에 있다. 데이터 저장소 색인은 이 주제에서 거의 비어 있고, 실제 자료는 논문 부록의 GitHub 링크와 저자 개인 저장소에 있다. 다음 재검증은 arXiv 부록 링크, GitHub 갱신순 검색, Jammertest 사이트를 먼저 보는 편이 맞다 **(추정)**.

## 팀이 바로 쓸 공개 자료는 근거, 대조, 교차 확인 세 갈래다

결론은 지난 보고서의 우회로를 바꾸지 않는다. 실제 위조와 실제 조류가 한 궤적에 같이 있는 공개 자료는 여전히 없으므로, 핵심 검증은 시뮬레이션과 "실제 선박 로그에 드리프트 주입"으로 남는다. 바뀐 것은 그 둘레에 붙일 수 있는 공개 근거가 늘었다는 점이다.

| 용도 | 자료 | 쓰는 법 | 걸리는 조건 |
|---|---|---|---|
| 시나리오 근거 인용 | [Jammertest 2023 17.1.8 로그](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)와 [계획서](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf) | "실제 시험이 실제 신호에 맞춘 바다 위 고리 경로 위조를 16분 4초 송신했다"를 근거로 쓴다. 시각은 CEST(UTC+2)다 | 사이트 문서 라이선스 확인 못함. 위치열 없음. 경로 길이와 속력은 추정값 |
| 점프형 내부 대조 | [SpoofCloudFinder parquet](https://github.com/digital-freelancing/SpoofCloudFinder) | 팀 탐지기를 돌려 라벨과의 겹침, 놓침, 거짓 경보를 본다. 탐지 지연은 재지 않는다 | 67.8 MB 내려받기 승인 먼저. 라이선스 없음이라 저장소, 이미지, 시연에 표본을 넣지 않는다. 결측 표지값 정리, 분 단위 보간 필요 |
| 독립 구현 교차 확인 | [maritime-ais-gnss](https://github.com/ThemistoklisSakkas/maritime-ais-gnss), [maritime-pnt-integrity](https://github.com/aaryanpallath/maritime-pnt-integrity) | 같은 드리프트 속도(0.3~1.0 m/s)에서 탐지율과 지연을 팀 결과와 나란히 놓는다 | 합성 등급이라 외부 검증이라 부르지 않는다. MIT라 코드 재사용은 가능 |
| 정상 구간 GNSS 잡음 | [Laura Bassi](https://zenodo.org/records/20344101) | 위조 없는 216일 F9P 기록으로 GPS 잡음과 오경보 기준선을 본다 | 80.29 GB 한 파일. 자이로, 속력계 확인 못함이라 추측항법 비교는 R2R, Pohang을 유지 |
| 방법 재구현 | [Raymaker v2](https://arxiv.org/pdf/2609.37676v2) 방법 | 공개 NOAA 2024-12-31과 DMA 2024-12-03~17에 팀이 직접 구현해 점프형 사건을 다시 뽑는다 | 저장소 코드와 CSV는 라이선스상 쓰지 않는다. 111 접두어 MMSI를 뺀다 |
| 기관 요청 후보 | [Kystverket 2023 NMEA](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf) | 선박용 수신기 세 종이 위조 경로를 어떻게 따랐는지 시계열로 본다 | 공개 절차 없음. 기관 문의는 저자 문의 금지와 별개라는 팀 결정을 따른다 |

쓰지 않을 것도 정해 두는 편이 낫다. GASP-MASS와 Chen 2026은 시계열이 없어 탐지기에 넣을 수 없고, 인용할 때 "AIS 행에 오프셋을 더한 표본 분류 자료"라고 함께 적어야 한다. Jiang 2026, Amro 2022, SpoofCloudFinder 연락 폼은 저자 문의라 쓰지 않고, Kurt 2026과 GPSPATRON 원자료는 공개 경로가 없다. Raymaker DMA 결과를 사건 목록으로 인용하는 것도 피해야 한다. 항공기 MMSI가 대부분이고 수천 km 점프가 섞여 있다.

지켜볼 것은 넷이다. Jammertest 2026 로그는 2025 로그가 이듬해 5월에 올라온 전례로 보아 2027년 봄쯤 나올 수 있지만 2026 계획에 선박 시험이 없었다 **(추정)**. Raymaker 저장소는 채택 뒤 표준 오픈소스 라이선스로 바꿀 의도라고 적었고, 바뀌면 구간표를 쓸 수 있다. SpoofCloudFinder에 라이선스가 붙으면 표본을 시연에 넣을 수 있다. 상용 Decorum Maritime은 2027년 1분기 납품을 예고했다.

팀 문서의 문장은 다음처럼 고친다. "라벨이 붙은 공개 해상 위조 자료는 있다(MARSIM, GASP-MASS, SpoofCloudFinder). 그러나 실제 선박 위치에 독립 검증된 위조 라벨과 위조 크기나 속도를 함께 붙여 재사용 가능하게 공개한 데이터는 2026-12-01까지 찾지 못했다. 공개된 실제 선박 라벨은 3 km 이상 지역형 점프뿐이라 0.3~1.5 m/s 드리프트를 담지 않는다."

## 먼저 읽을 8편은 느린 위조, 조류, 평가 설계에 답한다

추천 논문 40편은 DOI가 있으면 Crossref 서지와 doi.org 연결을 확인했고, 없으면 원문 페이지를 직접 열었다. 정정이나 철회 알림은 하나도 없었다. 인용 수는 OpenAlex 기준(2026-12-01)이다. 아래 순서로 읽으면 "느린 위조를 GPS와 추측항법만으로 얼마나 빨리 잡나, 조류와 어떻게 가르나, 비교 통계가 타당한가"라는 세 질문에 차례로 답이 쌓인다.

| 순서 | 논문 | 답하는 질문 |
|---|---|---|
| 1 | R1 [Psiaki, Humphreys 2016](https://doi.org/10.1109/JPROC.2016.2526658) | 팀 탐지기(항법 수준 일관성 검사)가 탐지 기법 지도 어디에 있고 무엇을 못 잡나 |
| 2 | R15 [Liu 등 2019](https://doi.org/10.1109/JSEN.2019.2902178) | 램프형 위조에 혁신 기반 탐지가 어떻게 반응하나(0.3~0.8 m/s 사각지대와 가장 가까운 분석) |
| 3 | R14 [Kujur 등 2024](https://doi.org/10.33012/navi.629) | CUSUM의 h, δ를 오경보 예산과 미탐지 목표로 정하는 근거(무료 전문) |
| 4 | R13 [Tanil 등 2018](https://doi.org/10.1109/TAES.2017.2739924) | 위조기가 자선 위치를 얼마나 알아야 하나, 탐지 회피 공격의 이론 |
| 5 | R9 [Shen 등 2020](https://www.usenix.org/conference/usenixsecurity20/presentation/shen) | 워밍업 60 s나 재획득 직후처럼 융합이 약한 순간을 노리는 인계 공격(무료 전문) |
| 6 | R18 [Spravil 등 2023](https://doi.org/10.3390/jmse11050928) | 기존 선박 센서 전제의 해상 비교 대상, MARSIM 원 논문(무료 전문) |
| 7 | R34 [Le Goff 등 2021](https://doi.org/10.1029/2021JC017228) | 자선 밖 조류 기준을 주변 선박 AIS로 얻는 법(무료 전문) |
| 8 | R36 [Morris 등 2019](https://doi.org/10.1002/sim.8086) | 다섯 시나리오가 잡음을 공유해 실효 시드가 200개인 문제와 몬테카를로 표준오차(무료 전문) |

결합 탐지기의 예산 나누기 문제(`docs/detector-design.md` §9)를 다시 다룰 때는 R17을 R14 바로 뒤에 읽고, McNemar 판정을 다시 볼 때는 R37을 차순위로 읽는다. 8편 가운데 해상 실험 자료로 탐지기를 검증한 것은 R18뿐이고, 나머지는 항공, 자동차, 수중 분야에서 옮겨 와야 한다.

### 개관과 해상 PNT 복원력

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R1 ★ | Psiaki, Humphreys (2016). GNSS Spoofing and Detection. *Proc. IEEE* 104(6). [doi](https://doi.org/10.1109/JPROC.2016.2526658) | 위조 방식과 방어의 대표 분류(인용 972회) |
| R2 | Radoš, Brkić, Begušić (2024). Recent Advances on Jamming and Spoofing Detection in GNSS. *Sensors* 24(13) 4210. [doi](https://doi.org/10.3390/s24134210) | 2016년 뒤 ML 탐지 연구를 따라잡는 출발점(무료) |
| R3 | Piromalis 등 (2026). Maritime GNSS Threats and Resilience. *Appl. Syst. Innov.* 9(9) 197. [doi](https://doi.org/10.3390/asi9090197) | 해상 위협 네 계층 중 "항법 추정 계층"으로 팀 위치를 잡고, 실선 검증 부족 지적을 인용(무료) |
| R4 | Grant 등 (2009). GPS Jamming and the Impact on Maritime Navigation. *J. Navigation* 62(2). [doi](https://doi.org/10.1017/S0373463308005213) | 재밍 후 위조 프로필에서 재밍 구간의 선교 증상 근거 |
| R5 | Grundhöfer 등 (2021). Positioning with medium frequency R-Mode. *NAVIGATION* 68(4). [doi](https://doi.org/10.1002/navi.450) | 발트해 R-Mode 95% 수평 정확도 12 m보다 좋음, GNSS 독립 위치원의 수치(무료) |
| R6 | Son 등 (2020). eLoran: Resilient PNT Infrastructure in Maritime Areas. *IEEE Access* 8. [doi](https://doi.org/10.1109/ACCESS.2020.3033215) | 한국 eLoran 테스트베드, 기준국 30 km 안 20 m 목표(무료) |
| R7 | Fang 등 (2025). VDES R-Mode Experimental Test in Daesan Port Testbed. *JPNT* 14(4) 445. [doi](https://doi.org/10.11003/JPNT.2025.14.4.445) | 국내 연안 GNSS 밖 위치 기준의 최신 국내 근거(무료) |

### 공격 모델링

| #    | 논문                                                                                                                                                        | 팀에 주는 것                                                   |
| ---- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| R8   | Tippenhauer 등 (2011). On the requirements for successful GPS spoofing attacks. *CCS '11*. [doi](https://doi.org/10.1145/2046707.2046719)                  | 점프는 쉽게 잡히고 서서히 틀기가 현실적인 이유(무료)                            |
| R9 ★ | Shen 등 (2020). Drift with Devil. *USENIX Security*. [페이지](https://www.usenix.org/conference/usenixsecurity20/presentation/shen)                           | 융합 불확실성이 커지는 순간의 인계 공격, 팀 상보 필터(k = 0.02) 약점 점검           |
| R10  | Narain, Ranganathan, Noubir (2019). Security of GPS/INS Based On-road Location Tracking Systems. *IEEE S&P*. [doi](https://doi.org/10.1109/SP.2019.00068) | INS 감시를 통과하는 가짜 경로 설계 틀(무료)                               |
| R11  | Noh 등 (2019). Tractor Beam. *ACM TOPS* 22(2). [doi](https://doi.org/10.1145/3309735)                                                                      | fail-safe를 거꾸로 이용하는 공격, "경보 뒤 추측항법 전환"도 표적이 될 수 있음(KAIST) |
| R12  | Guo 등 (2019). Covert Spoofing Algorithm of UAV Based on GPS/INS-Integrated Navigation. *IEEE TVT* 68(7). [doi](https://doi.org/10.1109/TVT.2019.2914477)  | 팀 탐지 회피 프로필(ML 18%, CUSUM 97% 탐지)을 문헌 정의와 맞춤              |

R9와 R11을 합치면 지금 `docs/attacks.md`에 없는 공격 둘이 나온다. 워밍업이나 재획득 직후를 노리는 인계 공격과, 일부러 경보를 울린 뒤 추측항법만 쓰는 동안 조류 오차가 쌓이게 두는 공격이다 **(추정)**.

### 독립 센서 일관성 탐지

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R13 ★ | Tanil 등 (2018). An INS Monitor to Detect GNSS Spoofers Capable of Tracking Vehicle Position. *IEEE TAES* 54(1). [doi](https://doi.org/10.1109/TAES.2017.2739924) | 최악 위조 신호열과 남는 무결성 위험의 해석식 |
| R14 ★ | Kujur, Khanafseh, Pervan (2024). Optimal INS Monitor for GNSS Spoofer Tracking Error Detection. *NAVIGATION* 71(1). [doi](https://doi.org/10.33012/navi.629) | 혁신 누적 감시기와 창 길이 결정, 팀 CUSUM과 같은 구조(무료) |
| R15 ★ | Liu 등 (2019). Analysis of Kalman Filter Innovation-Based GNSS Spoofing Detection. *IEEE Sensors J.* 19(13). [doi](https://doi.org/10.1109/JSEN.2019.2902178) | 램프형 고장에서 측정값 평균이 혁신 평균보다 나음 |
| R16 | Ceccato 등 (2021). GLRT for GNSS Spoofing Detection in Devices With IMU. *IEEE TIFS* 16. [doi](https://doi.org/10.1109/TIFS.2021.3083414) | 시작 시각과 속도를 모르는 채 최대우도로 검정하는 다음 단계 설계 |
| R17 | Rothmaier 등 (2021). A Framework for GNSS Spoofing Detection Through Combinations of Metrics. *IEEE TAES* 57(6). [doi](https://doi.org/10.1109/TAES.2021.3082673) | 최대 오경보를 지키며 지표를 결합, 최악 미탐지 70% 넘게 감소. 결합 탐지기 예산 문제의 직접 해법 |

### 해상 특화 탐지

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R18 ★ | Spravil 등 (2023). Detecting Maritime GPS Spoofing Attacks Based on NMEA Sentence Integrity Monitoring. *JMSE* 11(5) 928. [doi](https://doi.org/10.3390/jmse11050928) | 관련 연구 비교표 첫 줄(무료) |
| R19 | Jiang 등 (2026). A shipborne GNSS spoofing detection algorithm based on temporally constrained prior-association. *MST* 37(45) 456302. [doi](https://doi.org/10.1088/1361-6501/aebca3) | 실선 항해 자료 + 위조 주입 평가 설계, 기존 방법 정리가 팀 분류와 겹침(무료) |
| R20 | Rothmaier 등 (2021). GNSS spoofing detection through spatial processing. *NAVIGATION* 68(2). [doi](https://doi.org/10.1002/navi.420) | 위성 컴퍼스(이중 안테나)를 탐지에 쓰는 이론(무료) |
| R21 | d'Afflisio, Braca, Willett (2021). Malicious AIS Spoofing and Abnormal Stealth Deviations. *IEEE TAES* 57(4). [doi](https://doi.org/10.1109/TAES.2021.3083466) | 평균 회귀 궤적 모형 + GLRT로 느린 이탈 검정, 조류 모델링 아이디어(레이더 부분은 범위 밖) |
| R22 | Jansen 등 (2018). Crowd-GPS-Sec. *IEEE S&P*. [doi](https://doi.org/10.1109/SP.2018.00012) | AIS 교차 확인을 범위에 넣을지 논의할 때의 항공판 원형(무료) |

### 실측 사건

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R23 | Gattis, Cydejko, Akos (2026). Baltic sea GNSS jamming and spoofing emitter detection and localization (TDOA). *GPS Solutions* 30(2) 96. [doi](https://doi.org/10.1007/s10291-026-02061-5) | 발트해 위조가 재밍과 함께 온다는 근거(무료) |
| R24 | Lo 등 (2025). Observations of GNSS Spoofing in Russia in 2023-2024. *ION ITM*. [doi](https://doi.org/10.33012/2025.19985) | 흑해 지역형 장시간 위조 프로필의 동료 심사 근거 |
| R25 | Felux 등 (2024). Impacts of GNSS Jamming on Aviation. *NAVIGATION* 71(3). [doi](https://doi.org/10.33012/navi.657) | 지역마다 다른 지속 시간과 빈도(무료) |
| R26 | Androjna 등 (2021). AIS Data Vulnerability Indicated by a Spoofing Case-Study. *Appl. Sci.* 11(11) 5015. [doi](https://doi.org/10.3390/app11115015) | 2019-12 엘바섬 사례(무료) |

이 사건들은 대부분 여러 선박이 같은 가짜 위치를 받는 지역형이고, 팀 시나리오는 Bhatti and Humphreys형 한 척 표적 위조다. 보고서에서 이 구분을 분명히 해야 한다 **(추정)**.

### 항해 안전과 충돌 회피

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R27 | Hareide 등 (2018). Enhancing Navigator Competence by Demonstrating Maritime Cyber Security. *J. Navigation* 71(5). [doi](https://doi.org/10.1017/S0373463318000164) | 경보 뒤 사람이 할 일의 근거(무료) |
| R28 | Androjna, Perkovič (2021). Impact of Spoofing of Navigation Systems on Maritime Situational Awareness. *ToMS* 10(2). [doi](https://doi.org/10.7225/toms.v10.n02.w08) | 위조된 자선 위치가 AIS로 주변 선박까지 번지는 경로(무료) |
| R29 | Wang 등 (2022). Impacts of GPS Spoofing on Path Planning of Unmanned Surface Ships. *Electronics* 11(5) 801. [doi](https://doi.org/10.3390/electronics11050801) | 위조 → 무인선 경로 판단 시뮬레이션, 탐지기 없음(무료) |
| R30 | Ding 등 (2025). DRL Framework for Robust Maritime Collision Avoidance Under GPS Spoofing. *LNCS*. [doi](https://doi.org/10.1007/978-981-95-2961-2_13) | "탐지 없이 강건한 회피"와 팀의 "탐지 후 대체 항법" 대비 |

R29, R30은 영향만, R13~R17은 탐지만 본다. 팀은 둘을 묶어 "탐지기가 근접 위험을 21.5%에서 7.0%로 줄인다"(`docs/detector-design.md` §9)처럼 안전 지표로 말하므로 이 조합 자체가 기여점이다 **(추정)**.

### 조류 추정과 추측항법

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R31 | Fossen (2021). *Handbook of Marine Craft Hydrodynamics and Motion Control*, 2nd ed. Wiley. [doi](https://doi.org/10.1002/9781119575016) | Nomoto, 해류와 바람, 관측기, LOS 유도의 표준 참고서 |
| R32 | Fossen, Lekkas (2017). Adaptive integral LOS path-following for marine craft exposed to ocean currents. *IJACSP* 31(4). [doi](https://doi.org/10.1002/acs.2550) | GPS 기준 해류 관측기는 일정 속도 위조도 "해류"로 수렴시킨다는 한계 |
| R33 | Hegrenæs, Hallingstad (2011). Model-Aided INS With Sea Current Estimation. *IEEE JOE* 36(2). [doi](https://doi.org/10.1109/JOE.2010.2100470) | 경보 뒤 추측항법에서 조류를 상태로 같이 추정하는 설계 |
| R34 ★ | Le Goff 등 (2021). Monitoring the Greater Agulhas Current With AIS Data Information. *JGR Oceans* 126(5). [doi](https://doi.org/10.1029/2021JC017228) | 주변 선박 AIS로 해역 조류를 따로 얻는 근거(무료) |
| R35 | Ziebold 등 (2019). Bridging Maritime GNSS Jamming Attacks by GNSS-IMU-DVL Multi-Sensor-Fusion. *ION GNSS+*. [doi](https://doi.org/10.33012/2019.16947) | 대수 속력계와 DVL 대지 속력의 차이를 설계에 넣는 근거 |

R32가 보여 주듯 GPS를 기준으로 쓰는 조류 관측기는 일정 속도 위조와 일정 조류를 구분할 수 없다. 그래서 조류와 위조 구분은 "더 좋은 필터"가 아니라 독립 기준(R34의 주변 선박 AIS, R5~R7의 지상 위치원, R35의 DVL) 문제다. 이것은 `docs/detector-design.md` §0의 "약 0.2 m/s 이하는 구분 불가" 결론과 맞는다 **(추정)**. 다만 R34 방식은 지역형 위조에서는 주변 선박 AIS도 오염되어 쓸 수 없다.

### 평가 방법

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| R36 ★ | Morris, White, Crowther (2019). Using simulation studies to evaluate statistical methods. *Stat. Med.* 38(11). [doi](https://doi.org/10.1002/sim.8086) | ADEMP 설계와 몬테카를로 표준오차(무료) |
| R37 | Fagerland, Lydersen, Laake (2013). The McNemar test for binary matched-pairs data. *BMC Med. Res. Methodol.* 13, 91. [doi](https://doi.org/10.1186/1471-2288-13-91) | 정확 McNemar보다 mid-p가 낫다, Holm p = 1.0 판정 재해석(무료) |
| R38 | Brown, Cai, DasGupta (2001). Interval Estimation for a Binomial Proportion. *Stat. Sci.* 16(2). [doi](https://doi.org/10.1214/ss/1009213286) | 작은 오경보율에 Wilson 구간을 쓴 이유 |
| R39 | Dietterich (1998). Approximate Statistical Tests for Comparing Supervised Classification Learning Algorithms. *Neural Comput.* 10(7). [doi](https://doi.org/10.1162/089976698300017197) | 같은 시드 짝 비교가 ML 쪽 표준과도 맞는다는 근거 |
| R40 | Lorden (1971). Procedures for Reacting to a Change in Distribution. *Ann. Math. Stat.* 42(6). [doi](https://doi.org/10.1214/aoms/1177693055) | ARL 기준과 CUSUM 점근 최적성, "540 s 실행당 5%"를 실행 길이와 무관한 기준으로 바꿀 근거(무료) |

### 이번 데이터 조사에서 나온 논문

| # | 논문 | 팀에 주는 것 |
|---|---|---|
| D1 | Czapski, Abbas (2026). Tracking GNSS Deception at Sea: SpoofCloudFinder. *LNCS*. [doi](https://doi.org/10.1007/978-3-032-45236-8_35), [PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf) | 실제 AIS 라벨 데이터셋의 라벨 정의와 순환 검증 한계 |
| D2 | Agrebi, Popli, Mamun (2025). Synthetic GPS Data Generation and AI Detection Response for Spoofing on MASS. *IEEE Access*. [doi](https://doi.org/10.1109/ACCESS.2025.3637541) | 합성 위조 5종 정의, 인용 시 시계열 아님을 함께 적음 |
| D3 | Kurt 등 (2026). Utilising EEG and eye-tracking in maritime GNSS spoofing incidents. *Computers & Security* 166, 104908. [doi](https://doi.org/10.1016/j.cose.2026.104908) | 선교 시뮬레이터 위조 프로필(약 2.5 m/s 램프, 300 m 유지)과 사람 반응 |
| D4 | Kriezis 등 (2025). arXiv 2509.13600. [arXiv](https://arxiv.org/abs/2509.13600) | 실제 선박 F9P로 잰 동지중해 위조와 노르웨이 통제 시험 |

검증했지만 40편에서 뺀 후보도 있다. ML 탐지기를 키우기로 하면 Jammertest 실측 NMEA로 분류한 Mekrache 등 2026을 먼저 올린다 ([doi](https://doi.org/10.1109/ICL-GNSS70771.2026.11767838)). 독립 기준을 범위에 넣기로 하면 AIS로 해류를 복원한 Benaïchouche 등 2021과, 기회 신호 결합 탐지인 Liu, Papadimitratos 2025를 올린다 ([doi](https://doi.org/10.3390/rs13163162), [arXiv](https://arxiv.org/abs/2506.12580)). 회피기를 MPC형으로 바꿀 때는 Johansen, Perez, Cristofaro 2016을 본다 ([doi](https://doi.org/10.1109/TITS.2016.2551780)). SeaSpoofFinder는 철회 논문이라 추천하지 않았다.

## 이미 인용한 9건은 링크가 모두 살아 있고 세 곳을 고친다

9건 모두 서지와 링크를 확인했고, DOI가 있는 항목에는 Crossref 정정이나 철회 알림이 없었다. **고쳐야 할 것은 Holm의 DOI, Raymaker와 Park의 판 번호 세 가지다.** 나머지는 그대로 둔다. 다만 원전만 인용한 통계 문헌 네 건(Page, Wilson, McNemar, Holm)에는 "왜 이 방법인가"에 답할 현대 근거를 짝으로 붙이는 편이 심사에 강하다.

| 문헌 | 확인한 서지와 링크 | 고칠 점 | 짝으로 붙일 근거 |
|---|---|---|---|
| Bhatti, Humphreys 2017 | Hostile Control of Ships via False GPS Signals: Demonstration and Detection. *NAVIGATION* 64(1) 51-66. [doi:10.1002/navi.183](https://doi.org/10.1002/navi.183), [저자 PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) | 없음. 인용할 때 약 15 kn는 측정값이 아니라 속력계 고장으로 가정한 값이고, 1단계 드리프트가 0.5 m/s, 0.03 m/s²라는 점을 함께 적는다 | R13, R14(관성 기반 탐지 이론) |
| Park, Cho, Son 2026 | AIS-Based Maritime GNSS RFI Monitoring With Multi-Vessel Coherence and Communication-Integrity Artifact Mitigation. [arXiv:2603.11055](https://arxiv.org/abs/2603.11055) | **v2(2026-08-13)로 적는다.** 학술지 게재 정보와 데이터 공개 문구는 없다. "위조 일치 48건"은 v1 값이고, 검색 요약은 v2를 "스푸핑 군집 17개, 재밍 군집 343개"로 전해 단위가 다를 수 있으니 v2 본문으로 다시 확인한 뒤 인용한다 | R22(군중 수집 교차 확인) |
| Raymaker 등 2026 | She Spoofed Sea Ships by the Sea Shore: Measuring Large-Scale GPS Spoofing in Global Maritime Traffic. [arXiv:2609.37676](https://arxiv.org/abs/2609.37676) | **`arxiv.org/html/2609.37676v1` 링크를 abs 링크나 [v2](https://arxiv.org/pdf/2609.37676v2)로 바꾸고 "IEEE S&P 2027 게재 예정"을 붙인다.** v2는 대상 선박을 367,000척 이상으로 적어 이전 노트의 379,416척과 다르므로 "2,663척, 17,936구간"도 v2로 다시 확인한다. "궤적 비공개"는 "선박별 구간표 공개, 라이선스상 사용 금지"로 고치고 익명 저장소 대신 [실명 저장소](https://github.com/annaraymaker/maritime_spoofing_measurement)를 가리킨다 | 학회판이 나오면 IEEE S&P 2027로 바꾼다 |
| COLREG 1972 | Convention on the International Regulations for Preventing Collisions at Sea, 1972. [IMO 페이지](https://www.imo.org/en/About/Conventions/Pages/COLREG.aspx) | 없음. 1972-10-20 채택, 1977-07-15 발효로 적는다. IMO 페이지가 적는 1981, 1987, 1989 개정은 팀이 쓰는 제13~17조를 바꾸지 않았고, 그 뒤 개정은 이 페이지에서 확인하지 못했다. 무료 공식 전문은 찾지 못했다 | 없음 |
| Nomoto 등 1957 | Nomoto, Taguchi, Honda, Hirano. On the steering qualities of ships. *International Shipbuilding Progress* 4(35) 354-370. [doi:10.3233/ISP-1957-43504](https://doi.org/10.3233/ISP-1957-43504) | 저자 네 명을 모두 적는다. DOI는 지금 SAGE로 연결된다 | R31(Fossen 핸드북) |
| Page 1954 | Continuous Inspection Schemes. *Biometrika* 41(1-2) 100-115. [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100) | 없음 | R40(Lorden, CUSUM 최적성) |
| Wilson 1927 | Probable Inference, the Law of Succession, and Statistical Inference. *JASA* 22(158) 209-212. [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953) | 없음 | R38(Brown, Cai, DasGupta) |
| McNemar 1947 | Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages. *Psychometrika* 12(2) 153-157. [doi:10.1007/BF02295996](https://doi.org/10.1007/BF02295996) | 없음. DOI는 지금 Cambridge Core로 연결된다 | R37(mid-p), R39(분류기 비교) |
| Holm 1979 | A Simple Sequentially Rejective Multiple Test Procedure. *Scandinavian Journal of Statistics* 6, 65-70. [JSTOR 4615733](https://www.jstor.org/stable/4615733) | **DOI 10.2307/4615733으로 인용하지 않는다.** OpenAlex에는 이 DOI가 적혀 있지만 doi.org에서 404다. JSTOR 고정 URL을 쓰고, 서지는 [OpenAlex](https://api.openalex.org/works/W2121044470)로 확인했다. 흔히 6(2)로 적는 호수는 자동 확인하지 못했다 | 없음 |

이 수정이 걸리는 팀 파일은 두 곳이다. Raymaker의 html v1 링크가 `reports/TU-PBL 문제 시나리오와 재정의.md` 31행과 `reports/GPS 위조와 AIS 데이터셋 후보.md` 331행에 있다. Park 링크(`arxiv.org/pdf/2603.11055`)는 판 번호 없이 최신판으로 연결되므로 문구만 v2로 바꾸면 된다. Canva 제안서의 참고문헌은 이번에 열어 보지 않았으므로 같은 세 곳을 따로 대조해야 한다.

## 결론

한 달 사이에 바뀐 것은 데이터의 양이 아니라 빈칸의 위치다. 지난 조사는 "라벨이 없다"를 빈칸으로 보았지만, 실제 선박 라벨은 이미 공개되어 있었고 앞으로 더 늘 것이다. 진짜 빈칸은 **느린 드리프트의 정답**이고, 이것은 시간이 지나도 공개 AIS에서 저절로 채워지지 않는다. 공개 라벨은 모두 탐지 문턱(3~5 km, 50~60 kn)을 넘은 사건에서 출발하므로, 라벨 세트가 커질수록 팀이 다루는 위협과는 오히려 더 멀어지는 선택 편향을 갖는다. 그래서 팀이 "공개 데이터로 검증하지 못했다"고 적는 것은 약점 고백이 아니라 문제의 성격에 대한 정확한 기술이고, 보고서는 이 점을 기여의 근거로 바꿔 쓸 수 있다. 이 분야의 최신 실선 연구(다롄해사대)와 공개 생성기 둘도 모두 "실제 또는 사실적 선박 기록 + 드리프트 주입"으로 수렴하고 있다. 팀의 우회로가 사실상 표준 설계라는 점도 함께 말할 수 있다.

실제 위조와 바다 같은 경로가 만나는 유일한 지점은 Jammertest다. 2023년에 선박 경로 위조가 16분 동안 송신되었지만 아무도 배에서 받지 않았고, 2026년에는 선박 시험 자체가 빠졌다. 해상 위조 실측의 원자료는 연안청, 업체, 대학 연구실 안에 머물고 공개 요청 절차는 어디에도 없다. 그러므로 팀이 실측 쪽에서 기대할 수 있는 최선은 데이터 파일이 아니라 **초 단위로 기록된 시험 일정과 위조 경로라는 "정답의 뼈대"**다. 거기에 살을 붙이는 일은 시뮬레이터가 맡을 수밖에 없다. 기관 경로(Kystverket)는 저자 문의 금지와 별개로 열려 있지만, 그 결과가 오더라도 육상 차량의 선박용 수신기라는 점에서 조류와 위조를 가르는 핵심 검증을 대신하지는 못한다.
