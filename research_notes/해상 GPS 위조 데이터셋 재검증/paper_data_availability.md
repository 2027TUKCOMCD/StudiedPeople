# 해상 GNSS 위조 탐지 논문별 데이터 공개 상태 (2019~2026, 접속일 2026-12-01)

표기: 확인됨(원문이나 저장소에서 직접 봄), 확인 못함(찾지 못했거나 열지 못함), 추정(판단), 계산(본 값으로 셈). 공개 범주는 네 가지로 나눴다. 공개(연락 없이 파일을 받을 수 있음), 요청 시(저자 문의 필요. 팀 결정상 쓰지 않음), 없음(공개 문구나 링크가 없음, "새 데이터 없음", "해당 없음", 또는 공개 원자료만 쓰고 가공본을 내지 않음), 비공개(상용이나 기관 자료라 명시적으로 보류).

데이터 공개 문구는 저작권 인용 한도를 지키려고 원문을 옮기지 않고 한국어로 가깝게 풀어 적었다. 원문 인용은 1번 표의 한 곳뿐이다.

## 1. 선박 GNSS 위조 탐지를 평가한 논문과 각 논문이 쓴 데이터

### Takeaway
2019~2026년 범위에서 선박 자기 위치 위조를 탐지하거나 평가한 논문 32편(기간 밖 참고 1편 포함)과 경계 또는 범위 밖 16편을 확인했다. 실선 데이터를 쓴 탐지 논문(다롄해사대 계열, DTU, 스탠퍼드)은 모두 원자료를 내지 않았다. 데이터를 공개한 것은 세 가지뿐이다. 시뮬레이션(MARSIM), 공개 AIS에 합성 위조를 넣은 것(GASP-MASS), 공개 AIS에 알고리즘 라벨을 붙인 것(SpoofCloudFinder)이다.

### Cited Findings

#### 데이터 유형별 묶음

| 데이터 유형 | 논문 |
|---|---|
| 자체 해상 시험(실선 기록에 위조를 사후 주입) | Jiang 등 2026 MST, 姜毅 등 2024 海洋测绘, Dagdilelis 등 2022 Ocean Engineering |
| 실제 RF 위조를 배에서 기록 | Kriezis 등 2025 ION ITM(동지중해 실제 사건 수신), Bhatti and Humphreys 2017(기간 밖) |
| 시뮬레이터 | Spravil 등 2023(MARSIM), Wang 등 2025 JMSE(USV 가상기계), Amro 등 2022(BridgeCommand), Ma 등 2026 |
| 공개 AIS에 합성 위조 주입 | Agrebi 등 2025(NOAA AIS), Singh 등 2022(MarineCadastre 9항차) |
| 공개 AIS에서 사건을 추정 | Czapski and Abbas 2026(SpoofCloudFinder), Raymaker 등 2026의 NOAA와 DMA 재현, Evans-Lee and Lamb 2024 |
| 비공개 산업이나 기관 AIS | Raymaker 등 2026(Spire), Park 등 2026(KRISO 아카이브), Androjna 등 2021(MARE∑) |
| 해상이 아니면서 검색에 걸린 것 | 袁克非, 李云飞 2024(차량 시험), Song 등 2021(차량), Sensors 26(17) 5491(GINav 차량), Lee 등 ENC 2020(스마트폰), Gattis 등 2026(육상) |

#### 새로 찾은 범위 안 논문의 데이터 내용

- Jiang 등, "A shipborne GNSS spoofing detection algorithm based on temporally constrained prior-association", Measurement Science and Technology, 2026-11-12, 다롄해사대. 톈진항에서 차오페이뎬항까지 약 6시간 항해한 작업선의 정상 기록을 쓰고, GNSS 1 Hz, 자이로컴퍼스 10 Hz, IMU 100 Hz다. 위조 없는 원자료의 GNSS 위치에 편향을 주입해 유형과 강도별 시나리오를 만들었다(확인됨). 출처: [IOP 본문](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3)
- 같은 논문은 관련 선상 연구로 Bhatti and Humphreys(해류로 위장한 위조), Spravil 등(NMEA 무결성), Agrebi 등, Singh 등을 인용한다(확인됨). 출처: [OpenAlex 참고문헌](https://api.openalex.org/works/doi:10.1088/1361-6501/aebca3)
- 姜毅, 宫起正, 向进, 「用于船舶欺骗检测的非周期特征CRED算法」, 海洋测绘 44(6) 54-59, 2024, 다롄해사대. GNSS, 罗经(자이로컴퍼스), 计程仪(속력계) 데이터의 공분산 행렬로 점프 공격과 느린 공격을 탐지한다(확인됨). 데이터 출처와 공개 여부는 초록 페이지에 없다(확인 못함). 출처: [国家学术搜索](https://search.napstic.cn/literature/periodical/010hych202406013)
- Wang, Xiao, Li, Chen, "Position Spoofing Attacks on Unmanned Surface Vehicles", JMSE 13(12) 2269, 2025-11-28. 분산 GNC 구조의 USV를 시뮬레이션했고, 위치 탈취와 지연 재전송 공격을 다룬다(확인됨). 출처: [MDPI](https://www.mdpi.com/2077-1312/13/12/2269/htm)
- Agrebi, Popli, Mamun, "Synthetic GPS Data Generation and AI Detection Response for Spoofing on Maritime Autonomous Surface Ships", IEEE Access 2025. 유령 선박, 점진 드리프트, 위치 점프, 재전송, 미코닝 5종을 시뮬레이션해 950개가 넘는 위조 AIS 점을 정상 자료와 합쳤다고 초록이 적는다(확인됨). 출처: [OpenAlex 초록](https://api.openalex.org/works/doi:10.1109/access.2025.3637541)
- Dagdilelis, Blanke, Andersen, Galeazzi, Ocean Engineering 2022(112605), DTU. 해상 시험에서 기록한 실제 데이터에 모의 위조를 결합했고, 레이더 해안선과 부표 특징을 해도와 맞춰 위치를 검증한다(확인됨). 출처: [arXiv 2202.03268](https://arxiv.org/abs/2202.03268)
- Singh 등, Mathematics 10(21) 4097, 2022. MarineCadastre AIS에서 9개 항차를 골라 MATLAB과 NS3로 시뮬레이션했다(확인됨). 출처: [MDPI](https://www.mdpi.com/2227-7390/10/21/4097/htm)
- Wang, Xiao, Li, Chen, "Impacts of GPS Spoofing on Path Planning of Unmanned Surface Ships", Electronics 11(5) 801, 2022. HackRF One과 GitHub의 GPS 시뮬레이터 코드로 위조 신호를 만든 실습 시험과 APF 경로 계획 시뮬레이션이다(확인됨). 출처: [MDPI](https://www.mdpi.com/2079-9292/11/5/801/htm)
- Amro, Oruç, Gkioulos, Katsikas, "Navigation Data Anomaly Analysis and Detection", Information 13(3) 104, 2022, NTNU. BridgeCommand와 NMEA 시뮬레이터로 정상과 변조 NMEA 합성 데이터를 만들었다(확인됨). 이 중 GPS 위치 위조가 들어 있는지는 확인 못함. 출처: [MDPI](https://www.mdpi.com/2078-2489/13/3/104/htm)
- Kuusniemi, Vemuri, "AIS-GNSS Fusion for Maritime Fairway Integrity Under Jamming and Spoofing", ION GNSS+ 2026. AIS 추측항법 일관성과 RAIM을 HMM과 DQN으로 융합한다(확인됨). 데이터 출처는 ION 페이지가 403이라 확인 못함. 출처: [OpenAlex 초록](https://api.openalex.org/works/doi:10.33012/2026.20874)
- Kobayashi, Kubo, "Spoofing Detection on Ships Using Multipath Monitoring and Moving-baseline Analysis", ION GNSS+ 2020. 이중 편파 안테나와 SDR 수신기로 해면 반사 다중경로를 본다(확인됨). 해상 시험 여부와 데이터는 확인 못함. 출처: [OpenAlex 초록](https://api.openalex.org/works/doi:10.33012/2020.17563)
- Taheri, Nematollahi, Khorasani, INERTIAL 2023, Concordia. 함정 IMU와 IMM-UKF로 위조 유형과 심각도를 식별한다(확인됨). 데이터는 확인 못함(시뮬레이션으로 추정). 출처: [OpenAlex 초록](https://api.openalex.org/works/doi:10.1109/inertial56358.2023.10104008)
- Gülmez, Springer 2025 챕터, TalTech. 자이로, 프로펠러 회전수와 피치, 기상, 흘수, 엔진 부하로 위치를 추정하는 신경망이다(확인됨). 데이터 출처는 Springer 페이지 시간 초과로 확인 못함. 출처: [OpenAlex 초록](https://api.openalex.org/works/doi:10.1007/978-3-031-87290-7_9)
- Kanumuri 등, "VessiGuard", ICCWS 2026, UNC Wilmington. 통제 시뮬레이션과 공개 해상 데이터로 GPS 위조, 센서 드리프트를 탐지했다고 적는다(확인됨). 어느 공개 데이터인지는 확인 못함. 출처: [ICCWS 초록](https://papers.academic-conferences.org/index.php/iccws/article/view/4429)
- Czapski, Abbas(University of Leeds), "Tracking GNSS Deception at Sea: SpoofCloudFinder...", LNCS 2026-11-24. 2026년 4~5월 DMA, Digitraffic, AISStream, AISHub 자료를 모았다(확인됨, 저장소 README). 출처: [OpenAlex](https://api.openalex.org/works/doi:10.1007/978-3-032-45236-8_35), [GitHub](https://github.com/digital-freelancing/SpoofCloudFinder)
- Kriezis, Chen, Akos, Lo, Walter, arXiv 2509.13600 v2(NAVIGATION 투고). ION ITM 2025의 동지중해 선박 실측을 이어받아 노르웨이 통제 시험과 폴란드, 동지중해 배치로 검증한다(확인됨). 출처: [arXiv](https://arxiv.org/abs/2509.13600)

### Inferences
- 실선 기록에 위조를 사후 주입하는 설계(Jiang 2026, 姜毅 2024, Dagdilelis 2022)는 팀이 이전 보고서에서 고른 "실제 선박 로그 + 드리프트 주입"과 같은 방향이다(추정). 그래서 이 논문들은 데이터가 아니라 방법 비교 대상으로 쓸 수 있다.
- 다롄해사대 그룹은 2022, 2024, 2025, 2026년에 걸쳐 같은 주제를 내지만 한 번도 원자료를 공개하지 않았다(확인됨, 개별 논문 문구). 앞으로도 공개 가능성은 낮다(추정).

### Gaps
- ION GNSS+ 2020, 2026, IEEE INERTIAL 2023, Springer 챕터 2편, Ocean Engineering 2편은 본문을 열지 못해 데이터 출처를 초록 수준에서만 적었다.
- 「海洋测绘」 논문의 실험 데이터가 MST 논문과 같은 작업선 기록인지는 확인 못함.
- CNKI 전문은 열지 않았다. 중국어 논문은 국가학술검색 초록까지만 봤다.

## 2. 논문별 데이터 공개 문구, 링크, 코드 저장소, 링크 작동 여부

### Takeaway
라벨이 붙은 해상 위조 데이터가 공개되어 있다는 반례는 셋 있다. MARSIM(시뮬레이션, 네 조건 모두 충족), GASP-MASS CSV(공개 AIS에 합성 위조, 조건 3 미충족), SpoofCloudFinder Parquet(실제 AIS, 알고리즘 라벨로 추정, 조건 3 미충족)이다. 그래서 "라벨이 있는 공개 해상 위조 데이터셋이 없다"는 가설은 글자 그대로는 틀렸다. 가설을 "실제 선박의 자기 GNSS 위조를 정답 라벨과 위조 크기까지 담아 공개한 데이터는 없다"로 좁히면, 이번 조사 범위에서 반례가 없다.

### Cited Findings

#### 논문별 표

공개 범주 칸의 판정은 확인됨이 기본이고, 다른 경우만 따로 적었다. 링크 작동은 2026-12-01에 직접 열어 본 결과다.

| # | 논문 | 연도 | 데이터 출처 | 공개 범주 | 공개 문구 요지와 링크 상태 | 링크 |
|---|---|---|---|---|---|---|
| 1 | Jiang 등, MST | 2026-11 | 자체 실선(작업선 6 h) + 주입 | 요청 시 | 선박 궤적이 사생활에 민감하다는 이유를 들고 "available upon reasonable request from the authors"라고 적는다 | [IOP](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3) |
| 2 | Czapski, Abbas, SpoofCloudFinder, LNCS | 2026-11 | DMA, Digitraffic, AISStream, AISHub | 공개 | 라벨 붙은 Parquet이 GitHub에 있고 저장소가 열린다. 라이선스 파일은 없다. 논문 본문의 문구는 Springer 시간 초과로 확인 못함 | [GitHub](https://github.com/digital-freelancing/SpoofCloudFinder), [DOI](https://doi.org/10.1007/978-3-032-45236-8_35) |
| 3 | Raymaker 등 v2 | 2026-10 | Spire(상용) + NOAA, DMA 재현 | 비공개(데이터), 코드는 열람 가능 | v2 부록 A가 공개 저장소를 인용한다. LICENSE는 여전히 심사 목적 외 사용, 재배포, 파생을 금지한다. Spire 자료는 재배포 불가라고 README가 적는다 | [arXiv](https://arxiv.org/abs/2609.37676), [GitHub](https://github.com/annaraymaker/maritime_spoofing_measurement) |
| 4 | Kuusniemi, Vemuri, ION GNSS+ | 2026-10 | 확인 못함 | 확인 못함 | ION 페이지 403 | [DOI](https://doi.org/10.33012/2026.20874) |
| 5 | Park, Cho, Son v2 | 2026-08 | KRISO 국가 AIS 아카이브 | 없음 | v2 본문에 공개 문구가 없고, 사건별 정답 라벨은 대체로 없다고 적는다 | [arXiv](https://arxiv.org/abs/2603.11055) |
| 6 | Ma, Chin, Sun, J. Phys. Conf. Ser. | 2026-08 | 시뮬레이션(추정) | 확인 못함 | 초록 페이지만 열림. 위조 대응 위치 결정 연구이고 탐지 데이터셋이 아니다 | [DOI](https://doi.org/10.1088/1742-6596/3299/1/012019) |
| 7 | Srivastava 등, ECCWS | 2026-06 | NOAA AIS, NOAA CORS | 없음(이전 조사) | 공개 원자료만 사용, 가공본 공유 문구 확인 못함 | [ECCWS](https://papers.academic-conferences.org/index.php/eccws/article/view/4916) |
| 8 | Oliva, Mazzà, Setola, CEP | 2026-04 | 확인 못함(시뮬레이션 추정) | 없음 | arXiv HTML에 데이터 문구와 저장소 링크가 없다 | [arXiv](https://arxiv.org/abs/2604.17572) |
| 9 | Latt 등, Ocean Engineering | 2026-03 | 확인 못함 | 확인 못함 | ScienceDirect 본문을 열지 못함 | [DOI](https://doi.org/10.1016/j.oceaneng.2026.125054) |
| 10 | Kanumuri 등, VessiGuard, ICCWS | 2026-02 | 통제 시뮬레이션 + 공개 해상 데이터 | 없음 | 초록 페이지에 데이터나 코드 링크가 없다 | [ICCWS](https://papers.academic-conferences.org/index.php/iccws/article/view/4429) |
| 11 | Arnaoot, IJT | 2026-02 | 확인 못함 | 확인 못함 | 초록만 봄. GPS/INS 교차 검증 이중 제어기 | [DOI](https://doi.org/10.21608/ijt.2026.457291.1150) |
| 12 | Winkel 등, SeaSpoofFinder | 2026-02 | aisstream.io | 없음(철회) | v2가 2026-02-20 철회 상태 그대로이고, 사이트는 없어졌다고 적혀 있다 | [arXiv](https://arxiv.org/abs/2602.16257) |
| 13 | Wang, Xiao, Li, Chen, JMSE 13(12) | 2025-11 | USV 시뮬레이션 | 없음 | 새 데이터를 만들거나 분석하지 않았다는 문구 | [MDPI](https://www.mdpi.com/2077-1312/13/12/2269/htm) |
| 14 | Agrebi, Popli, Mamun, IEEE Access (GASP-MASS) | 2025 | NOAA AIS + 합성 위조 | 공개 | GitHub README가 논문에 쓴 코드와 데이터라고 적는다. 라이선스 없음. 저장소와 CSV가 열린다. IEEE 본문의 공개 문구는 확인 못함 | [GitHub](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS), [DOI](https://doi.org/10.1109/access.2025.3637541) |
| 15 | Ding 등, LNCS | 2025-10 | 확인 못함 | 확인 못함 | 초록 없음, Springer 미열람 | [DOI](https://doi.org/10.1007/978-981-95-2961-2_13) |
| 16 | Kriezis 등, arXiv 2509.13600 v2 | 2025-09 | F9P 수신기(노르웨이, 폴란드, 동지중해) | 없음 | HTML 본문에 공개 문구와 저장소 링크가 없다 | [arXiv](https://arxiv.org/abs/2509.13600) |
| 17 | Gülmez, Springer 챕터 | 2025-06 | 선박 센서(출처 확인 못함) | 확인 못함 | Springer 시간 초과 | [DOI](https://doi.org/10.1007/978-3-031-87290-7_9) |
| 18 | Alamleh, Hays, Radioelektronika | 2025-05 | 위성 도플러 관측 | 확인 못함 | 초록만 봄 | [DOI](https://doi.org/10.1109/radioelektronika65656.2025.11008398) |
| 19 | Raj, Kumar, Defence Science Journal | 2025-03 | 실 AIS(출처 확인 못함) | 확인 못함 | DSJ 서버가 DNS 오류(직접 접속과 WebFetch 모두) | [DOI](https://doi.org/10.14429/dsj.20464) |
| 20 | Kriezis 등, ION ITM | 2025 | 하이파 항로 선박 F9P 2대 | 없음(이전 조사) | 상태 변화 없음. 후속 arXiv(16번)에도 공개 문구 없음 | [PDF](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Kreizis_ION_ITM_2025_Real_World_Spoofing_Detection.pdf) |
| 21 | 姜毅, 宫起正, 向进, 海洋测绘 | 2024 | 선박 GNSS, 자이로컴퍼스, 속력계 | 확인 못함 | 초록 페이지에 공개 정보 없음 | [国家学术搜索](https://search.napstic.cn/literature/periodical/010hych202406013) |
| 22 | 袁克非, 李云飞, 光学与光电技术 | 2024 | 동적 차량 시험(해상 아님) | 확인 못함 | 선박 관성항법용 방법이지만 검증은 차량 | [国家学术搜索](https://search.napstic.cn/literature/periodical/010gxygdjs202404011) |
| 23 | Evans-Lee, Lamb, arXiv | 2024 | MarineCadastre 2019, 2020 | 없음 | 공개 원자료만 인용, 저장소 링크 없음 | [arXiv](https://arxiv.org/abs/2410.03889) |
| 24 | Vasconcelos 등(DLR, BSH, 연방경찰), IHR | 2024 | 선박 측정 2021~2023 | 없음(이전 조사) | DLR Navitec 2024 관련 PDF는 이번에 404 | [IHR](https://journals.lib.unb.ca/index.php/ihr/article/download/34768/1882530430/1882542947), [DLR PDF(404)](https://elib.dlr.de/213897/1/Uyanik_BalticJamming_Navitec2024.pdf) |
| 25 | Spravil 등, JMSE 11(5) 928 (MARSIM) | 2023 | 시뮬레이션, 위치 잡음은 실측에서 가져옴 | 공개 | MARSIM(pcap, csv)과 MANA 코드를 GitHub에서 받을 수 있다는 문구. 실제 파일은 Zenodo v2, 560.4 MB, CC BY 4.0, Open | [MDPI](https://www.mdpi.com/2077-1312/11/5/928/htm), [Zenodo](https://zenodo.org/records/8202936), [GitHub](https://github.com/fkie-cad/mana) |
| 26 | Taheri, Nematollahi, Khorasani, INERTIAL | 2023 | 확인 못함 | 확인 못함 | IEEE 본문 미열람 | [DOI](https://doi.org/10.1109/inertial56358.2023.10104008) |
| 27 | Dagdilelis 등, Ocean Engineering | 2022 | DTU 해상 시험 기록 + 모의 위조 | 확인 못함 | ScienceDirect 차단. arXiv판에 링크 없음(이전 조사) | [DOI](https://doi.org/10.1016/j.oceaneng.2022.112605), [arXiv](https://arxiv.org/abs/2202.03268) |
| 28 | Singh 등, Mathematics | 2022 | MarineCadastre AIS 9항차 + MATLAB, NS3 | 없음 | 데이터 공개 항목이 "해당 없음" | [MDPI](https://www.mdpi.com/2227-7390/10/21/4097/htm) |
| 29 | Wang, Xiao, Li, Chen, Electronics | 2022 | HackRF 실습 + 시뮬레이션 | 없음 | 페이지에 데이터 공개 항목 자체가 없다 | [MDPI](https://www.mdpi.com/2079-9292/11/5/801/htm) |
| 30 | Amro 등, Information | 2022 | BridgeCommand 합성 NMEA | 요청 시 | 생성 데이터는 요청하면 공유할 수 있다는 문구 | [MDPI](https://www.mdpi.com/2078-2489/13/3/104/htm) |
| 31 | Kobayashi, Kubo, ION GNSS+ | 2020 | 확인 못함 | 확인 못함 | ION 본문 미열람 | [DOI](https://doi.org/10.33012/2020.17563) |
| 32 | Bhatti, Humphreys, NAVIGATION 64(1) (기간 밖 참고) | 2017 | 65 m 요트 실험 | 없음(이전 조사) | 이번에 다시 열지 않음 | [PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) |

범주 집계(계산): 공개 3(2, 14, 25), 요청 시 2(1, 30), 비공개 1(3), 없음 13, 확인 못함 13.

#### 경계 또는 범위 밖(한 줄씩)

| 논문 | 판정 |
|---|---|
| Lv 등, JMSE 13(4) 660, 2025 | AIS 신호의 의도적 변조. 데이터는 논문 안에 있다는 문구. [MDPI](https://www.mdpi.com/2077-1312/13/4/660/htm) |
| Androjna 등, Applied Sciences 11(11) 5015, 2021 | 엘바섬 AIS 위조 사례. 슬로베니아 해사청 MARE∑ 자료 재분석이라는 문구. [MDPI](https://www.mdpi.com/2076-3417/11/11/5015/htm) |
| Androjna, Perkovič, ToMS 2021 | 문헌 검토. [DOI](https://doi.org/10.7225/toms.v10.n02.w08) |
| Pohontu 등, RRIA 2025 | 흑해 AIS와 가짜 항적 구분. AIS 위조. [DOI](https://doi.org/10.33436/v35i1y202503) |
| Fan 등, DDCLS 2026 | AIS 위조 탐지의 적대적 강건성. [DOI](https://doi.org/10.1109/ddcls71227.2026.11610454) |
| Rahmani, Khoukhi, Globecom 2025 | AIS 메시지 변조. [DOI](https://doi.org/10.1109/globecom59602.2025.11432066) |
| Leite Junior 등, Sensors 21(9) 3195, 2021 | 레이더와 AIS 가짜 표적. 요청 시. [MDPI](https://www.mdpi.com/1424-8220/21/9/3195/htm) |
| Zenodo 19687694(Jeong-Jaeyun) | AIS와 블록체인 소프트웨어, MIT, 3.2 MB zip. [Zenodo](https://zenodo.org/records/19687694) |
| Longo 등, arXiv 2610.25411 | 해상 RF 증거의 포렌식 수집 방법. 데이터 링크 없음. [arXiv](https://arxiv.org/abs/2610.25411) |
| Song 등, Applied Sciences 11(14) 6321, 2021 | 차량(QJ-Racecar). 검색 오탐. [MDPI](https://www.mdpi.com/2076-3417/11/14/6321/htm) |
| Sensors 26(17) 5491, 2026 | GINav 차량 데이터. 검색 오탐. [MDPI](https://www.mdpi.com/1424-8220/26/17/5491/htm) |
| Lee 등, ENC 2020 | 스마트폰과 u-blox, 해상 아님. [DOI](https://doi.org/10.23919/enc48637.2020.9317470) |
| Rizzi 등, ENC 2026 | R-Mode 한 국으로 GNSS 해 검증. 데이터 확인 못함. [DOI](https://doi.org/10.3390/engproc2026126019) |
| Xu 등, ASR 2026(페르시아만) | 수신기 자료 분석. 해상 여부와 데이터 확인 못함. [DOI](https://doi.org/10.1016/j.asr.2026.03.075) |
| Oruç, Computers and Security 2026, EEG 연구 2026 | 대응 훈련과 인적 요인. [DOI](https://doi.org/10.1016/j.cose.2026.105184) |
| Zmysłowski, Kelner, TransNav 2026 | 재밍과 위조 상황 인식 지도. [DOI](https://doi.org/10.12716/1001.20.02.09) |

#### 공개 데이터 반례의 네 조건 판정

조건은 (1) 위조 표본 라벨이나 시작과 끝 시각, (2) 위치 시계열, (3) 위조 유형과 크기나 속도, (4) 해상이다.

| 자료 | (1) 라벨 | (2) 시계열 | (3) 유형과 크기 | (4) 해상 | 비고 |
|---|---|---|---|---|---|
| MARSIM (Spravil 2023) | 충족. 파일 단위 spoofed와 unspoofed, 위조는 60 s부터(확인됨) | 충족. 수신기 2대 NMEA 1 Hz, 파일당 120 s(확인됨) | 충족. 공격자 유형 A1~A3와 dataset.json의 파라미터, 시뮬레이터 공격은 shift speed m/s(확인됨) | 시뮬레이션. 20 kn, 선회 0.5 deg/s(확인됨) | 43,320 pcap. GitHub 라이선스 표시는 NOASSERTION(확인됨). 이전 보고서가 지적한 m/s와 kn 단위 불일치는 이번에 다시 풀지 않았다. 출처: [README_MARSIM](https://github.com/fkie-cad/mana/blob/main/README_MARSIM.md) |
| GASP-MASS CSV (Agrebi 2025) | 충족. 행마다 Normal 5,401, Spoofed 950(계산, 파일을 받아 셈) | 부분. 6,351행에 MMSI 4,892개라 대부분 선박은 점 1~2개다(계산). 유령 선박 MMSI 999000~999002 등은 50점씩이다. 여러 점이 있는 선박의 간격 중앙값 10 s(계산). 기간은 2020-01-01 00:00~05:02(확인됨) | 미충족. 공격 유형이나 크기 열이 없다. 열은 MMSI, 시각, 위경도, SOG, COG, 파생 특징, 예측 위치, 오차, Label(확인됨) | 충족. NOAA AIS 기반에 합성 위조(확인됨, 노트북 이름과 좌표) | 라이선스 없음(확인됨). 저장소 생성 2025-09-10, 마지막 갱신 2025-11-18. 출처: [GitHub](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS) |
| SpoofCloudFinder Parquet (Czapski 2026) | 충족. 행마다 y_true, 양성 261,627건(8.99%)(확인됨, README). 라벨을 만든 방법은 README와 노트북에 없다(확인 못함). 탐지 파이프라인이 붙인 라벨로 추정 | 충족. timestamp, mmsi, lat, lon, sog, cog(확인됨). 보고 간격은 확인 못함 | 미충족. 유형이나 크기 열이 없다(확인됨, 스키마) | 충족. 실제 AIS, 2026-04-01~05-31, MMSI 14,373개, 2,909,832행(확인됨) | 67.8 MB라 내려받지 않았다. 라이선스 파일 없음. 커밋 작성자가 논문 1저자와 같다(확인됨). AISStream, AISHub 재배포 조건은 확인 못함. 출처: [GitHub](https://github.com/digital-freelancing/SpoofCloudFinder) |
| Raymaker 저장소의 사건 CSV | 부분. `baltic_episodes.csv`는 MMSI별 시작과 끝 97건(확인됨) | 미충족. 사건 표는 집계값만 있다(확인됨). `baltic_synchronization.csv`(470 KB)는 열지 않음 | 미충족 | 충족 | LICENSE가 사용과 재배포를 금지한다(확인됨). DMA README는 개발 환경에서 DMA 파일을 받지 못했다고 적어, 결과 CSV가 실제 DMA로 돌린 것인지 확인 못함. NOAA 예시 결과의 MMSI 200000000, 300000000은 합성 값으로 보인다(추정). 출처: [GitHub](https://github.com/annaraymaker/maritime_spoofing_measurement) |

#### 이전 목록의 상태 변화(2026-11-02 대비)

- Raymaker 등: arXiv v2가 2026-10-12에 올라왔고 IEEE S&P 2027 게재 예정이라고 적는다(확인됨). 대상 선박 수가 367,000척 이상으로 적혀 이전 노트의 379,416척과 다르다(확인됨). 출처: [arXiv API](http://export.arxiv.org/api/query?id_list=2609.37676)
- 같은 논문 v2가 실명 공개 저장소 `annaraymaker/maritime_spoofing_measurement`를 참고문헌 [101]과 부록 A로 인용한다(확인됨, v2 PDF 본문). 저장소는 2026-01-29 생성, 2026-05-21 마지막 갱신이고 LICENSE는 익명 저장소와 같은 심사용 문구다(확인됨). 출처: [GitHub](https://github.com/annaraymaker/maritime_spoofing_measurement)
- Park 등: v2가 2026-08-13에 갱신됐지만 데이터 공개 문구는 여전히 없다(확인됨, v2 PDF 본문 검색). 출처: [arXiv](https://arxiv.org/abs/2603.11055)
- SeaSpoofFinder: 철회 상태 그대로다(확인됨). 이름이 비슷한 SpoofCloudFinder는 저자가 다른 별개 연구다(확인됨). 출처: [arXiv](https://arxiv.org/abs/2602.16257)
- Kriezis 등: ION ITM 2025 논문 자체 변화는 없고, 확장판이 arXiv 2509.13600으로 나왔다(확인됨). 공개 문구는 없다.
- MARSIM: Zenodo v2가 여전히 Open, CC BY 4.0이다(확인됨). 출처: [Zenodo](https://zenodo.org/records/8202936)
- Bhatti and Humphreys, DLR와 BSH 기사: 이번에 다시 열지 않았다. DLR의 관련 Navitec 2024 PDF는 404다(확인됨).

### Inferences
- 세 반례는 모두 팀의 핵심 검증(실제 위조와 실제 조류 구분)을 대신하지 못한다. MARSIM은 시뮬레이션이고, GASP-MASS는 시계열이 짧고 크기 열이 없으며, SpoofCloudFinder는 라벨이 정답이 아니라 탐지기 출력일 가능성이 크다(추정).
- 다만 SpoofCloudFinder는 실제 AIS에 행 단위 라벨이 붙은 자료라, 팀의 탐지기를 돌려 "다른 연구의 라벨과 얼마나 겹치는가"를 보는 비교 시험에는 쓸 수 있다(추정). 라이선스 파일이 없으므로 재배포는 하지 말고 내부 비교로만 쓰는 편이 안전하다(추정).
- 팀 문서의 문장은 "실제 선박 자기 GNSS 위조를 정답 라벨과 위조 크기까지 담아 공개한 데이터는 찾지 못했다"로 바꾸는 편이 정확하다(추정).

### Gaps
- IEEE Access 본문(GASP-MASS)의 데이터 공개 문구와 GitHub 링크 표기 여부는 확인 못함.
- SpoofCloudFinder 논문 본문(Springer)을 열지 못해 라벨 생성 방법과 공개 문구는 확인 못함.
- Ocean Engineering(Dagdilelis 2022, Latt 2026), ION 3편, Springer 2편, DSJ는 본문을 못 열었다.
- Raymaker v2 PDF(18.7 MB)는 이 세션의 scratchpad 폴더에 이미 있던 파일을 pdftotext로 읽었다. 크기가 arXiv 응답 헤더의 18,699,298 바이트와 같아 같은 파일로 봤다(계산). 직접 받은 파일은 GASP-MASS CSV 하나(854 KB)다.

## 3. 한국어와 중국어 논문의 데이터 공개

### Takeaway
한국어 쪽에서는 선박 GNSS 위조 탐지를 실험한 논문 자체를 찾지 못했고, 공공데이터포털에도 위조 데이터가 없다. 중국어 쪽은 다롄해사대의 선박 위조 탐지 논문이 있지만 공개 경로를 찾지 못했다.

### Cited Findings
- KoreaScience에서 "GPS 스푸핑"을 검색하면 상위 결과가 드론 논문이고, "선박 기만"은 제목에 기만이나 스푸핑이 든 결과가 없다(확인됨, 상위 10~20건). 출처: [KoreaScience 검색](https://www.koreascience.kr/search.page?keywords=GPS%20%EC%8A%A4%ED%91%B8%ED%95%91)
- 찾은 한국 논문은 해상 위조 탐지 데이터가 아니다. JPNT 2020(국방과학연구소)은 지상 이중 안테나 도래각 추정이다(확인됨). 출처: [KoreaScience](https://www.koreascience.kr/article/JAKO202026252144624.page?&lang=en)
- 해양환경안전학회지 2026 논문은 YOLO로 GPS 위치를 보조하는 연구다(확인됨, 제목). 위조 탐지와 데이터 공개는 확인 못함. 출처: [DOI](https://doi.org/10.7837/kosomes.2026.32.1.106)
- 한국전자파학회지 2025의 선박용 저가 GPS 대응 연구는 재밍 대응이라 범위 밖이다(확인됨, 제목). 출처: [DOI](https://doi.org/10.5515/kjkiees.2025.36.2.128)
- 한국 기관이 참여한 해상 위조 연구는 Park 등(충북대, KRISO)뿐이고, 공개 문구가 없다(확인됨). 출처: [arXiv](https://arxiv.org/abs/2603.11055)
- 공공데이터포털 검색 결과는 "스푸핑" 0건, "GPS 재밍" 0건, "GPS 교란" 1건(태양 흑점 관측 이미지)이다. "GNSS" 33건은 버스 위치와 측량 기준점 자료다(확인됨). 출처: [data.go.kr](https://www.data.go.kr/tcs/dss/selectDataSetList.do?keyword=GNSS)
- 중국어 논문: 姜毅 등 2024(다롄해사대, 선박 위조 탐지)와 袁克非 등 2024(선박 관성항법이지만 차량 시험)를 찾았다. 둘 다 초록 페이지에 데이터 공개 정보가 없다(확인됨). 출처: [姜毅 등](https://search.napstic.cn/literature/periodical/010hych202406013), [袁克非 등](https://search.napstic.cn/literature/periodical/010gxygdjs202404011)
- 다롄해사대의 영문 논문 3편은 요청 시(Jiang 2026), 새 데이터 없음(Wang 2025), 항목 없음(Wang 2022)이다(확인됨, 2번 표 1, 13, 29번).
- 「沈阳航空航天大学学报」 2025의 RNN 위조 탐지는 항공 쪽이라 제외했다(확인됨). 출처: [国家科技期刊平台](https://opaj.napstic.cn/periodicalArticle/0120250702638743)

### Inferences
- 한국어권에서 공개 경로가 나올 가능성이 가장 큰 곳은 KRISO 아카이브인데, 논문 v2도 공개 문구를 넣지 않았다(확인됨). 기관 문의는 팀 결정의 저자 문의 금지와 별개이지만, 공개 데이터로 볼 수는 없다(추정).

### Gaps
- KCI, DBpia, ScienceON은 이번에 결과 목록을 읽지 못했다. KoreaScience는 검색어당 상위 결과만 봤다. 그래서 "없다"가 아니라 "이 범위에서 못 찾았다"이다.
- AI Hub 검색 결과는 스크립트로 그려져 HTML에서 목록을 읽지 못했다. KDX는 시도하지 않았다.
- CNKI, 万方, 中国航海, 大连海事大学学报는 직접 검색하지 못했다. scidb.cn도 이번에는 검색하지 않았다(이전 조사는 IQ 자료 1건만 찾음).
- Crossref에서 한국항해항만학회지, 한국항행학회논문지, JPNT 접두어로 걸러 영문 질의를 했지만 0건이었다. 접두어나 영문 메타데이터 문제일 수 있어 결과를 근거로 쓰지 않았다.
