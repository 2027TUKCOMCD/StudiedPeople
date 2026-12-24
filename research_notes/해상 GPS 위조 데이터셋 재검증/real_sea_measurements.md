# 실제 바다에서 잰 GNSS 위조 데이터 재검증 (2026-12-01)

범위: 배, 보트, 요트, 무인선, 조사선, 해안국에서 자기 GNSS 위치가 위조된 실측 기록. 2026-11-02 조사에서 이미 기각한 후보는 상태가 바뀐 경우만 다시 적었다. 표기: 확인됨(출처에서 직접 봄), 확인 못함(찾지 못함), 추정(내 판단). 내려받은 것은 20 MB 미만 문서(시험 로그, 시험 계획, 보고서 PDF)뿐이고 데이터 녹음은 받지 않았다. 보관 위치는 `<작업 폴더>/` 아래 `jt_logs/`, `jt_plan/`, `kyv/`, `transnav/`, `nkom2022/`이다.

**가설 판정: 뒤집지 못했다.** 라벨이 붙은 공개 해상 위조 실측 데이터는 이번에도 찾지 못했다. 새로 찾은 것은 부분 반례 셋이다. (1) Jammertest 2023에서 위조 경로 자체가 바다 위 항해 경로인 시험 17.1.8이 실제로 송신되었고, 공식 로그가 시작과 끝을 초 단위로 적는다. 다만 그 구간의 위치 시계열은 공개된 것이 없다. (2) 노르웨이 연안청(Kystverket)이 2023년에 선박용 SOLAS 수신기 3대로 위조를 받아 NMEA를 기록했다. 다만 수신기는 육상 차량에 달려 있었고 데이터는 공개되지 않았다. (3) 다롄해사대 2026 논문이 실제 작업선의 GNSS, 자이로, IMU 기록에 소프트웨어로 위조를 넣었다. 실측 위조가 아니고 저자 문의로만 받을 수 있다.

## 1. Jammertest(안도야, 블레이크) 2022~2026에 배를 쓴 위조 세션이 있었고 기록이 공개되었는가

### Takeaway
배 위 수신기로 위조를 받은 세션은 2022~2025 공식 로그와 2026 송신 계획 어디에도 없다(확인됨). 대신 2023-09-21 17:30:01~17:46:05(CEST)에 "Sailing (route 5) - ship scenario" 시험이 실제로 송신되었다(확인됨). 이 시험은 위조 위치가 Bleik 항구에서 출발해 바다를 도는 경로다. 로그가 라벨 역할을 하지만, 이 구간을 담은 공개 위치 시계열은 찾지 못했다(확인 못함).

### Cited Findings
- **사이트가 지난 회차 로그를 올렸다(새 사실).** Jammertest 사이트의 지난 회차 페이지에 2026-05 경로로 아래 파일이 있다. 녹음 파일은 없다(확인됨) ([Previous jammertests](https://www.jammertest.no/previous-jammertests/)). 2026-11-02 노트의 "웹사이트에 결과, 데이터 페이지가 없다"는 이제 맞지 않는다.
  - 2022: 계획, 로그(xlsx)
  - 2023: 시험 계획(PDF, 88쪽), 송신 계획, 로그(xlsx)
  - 2024: 카탈로그, 송신 계획, 로그(xlsx), 로그 부록(PDF)
  - 2025: 카탈로그, 송신 계획, 시험 구역별 로그 CSV 3개
- **2023 로그의 17.1.8 행(확인됨).** 시트 `Site_1`, 값은 `Bleik | 1 | 17.1.8 | 2023-09-21 | 17:30:01 | 17:46:05 | Spoofing power (dBm) 25`이다. 머리글은 시각이 현지 CEST이고 "CEST = UTC+2"라고 적는다. 파일 크기는 41,085 바이트다 ([2023 log](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)).
- **같은 날 항구 시나리오 19.1.8(확인됨).** 2023-09-21 17:00:03~17:15:03, 25 dBm이다 ([2023 log](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx)). 계획서 설명은 "Fixed spoofed position: Bleik harbour", 시각만 +900 s다 ([2023 test plan](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf), 19.1.8).
- **17.1.8 시험 정의(확인됨).** 신호는 GPS L1 C/A, L2C, L5와 Galileo E1, E5이고 재밍은 없다. 시작 위치는 Bleik 항구, 시작 시각은 실제 GPS 신호에 맞춘다 ([2023 test plan](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf), 40쪽). 17절 근거는 이렇다. 실제 위성과 같은 궤도력을 쓰고 목표 지점에서 실제 신호와 수백 ns 이내로 맞춘다. 그래서 목표 지점에 정지한 수신기는 처음에 위치, 시간, 속도 변화가 거의 없다(같은 문서 17.2).
- **현재 카탈로그의 같은 시험(확인됨).** 번호는 2.3.14로 바뀌었고 0.316 W다. 설명에 따르면 시작 위치(피해 위치)에 있는 배가 실제 신호와 맞는 위조 신호를 받는다 ([tests.tex](https://github.com/NPRA/jammertest-plan/blob/main/Latex/tests.tex)).
- **Route 5 경로.** 2023 계획 26.8.5의 지도는 Bleik 항구에서 서쪽 섬을 한 바퀴 돌아오는 고리다(확인됨, 그림). 길이는 약 7~8 km다(추정: 그림의 6,000 m 축척 막대로 잰 값). 2026 저장소의 부록 F에는 "Route 5 TBD"라고만 있다(확인됨) ([Appendix F](https://github.com/NPRA/jammertest-plan/blob/main/Latex/appendices/Appendix%20F%20-%20Overview%20of%20spoofed%20routes.pdf)). 경로 좌표 파일과 위조 속력은 찾지 못했다(확인 못함). 16분 4초 안에 고리를 다 돌았다면 평균 약 8 m/s(약 15 kn)다(추정, 계산).
- **2023 송신 계획에는 17.1.8, 19.1.8이 없다(확인됨).** 송신 계획 PDF의 17군에는 17.1.1, 17.1.3, 17.1.4, 17.1.7만 있다. 19군에는 19.1.1~19.1.3, 19.1.6, 19.1.7만 있다 ([2023 transmission plan](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Transmission-plan.pdf)). 로그에는 두 시험이 있으므로 현장에서 추가했다고 본다(추정).
- **배 위 재밍 시험은 실행 기록이 없다(확인됨).** 2023 계획 23절 "Jamming attacks on ships"와 현재 카탈로그 1.13(페리 차량 갑판, 선교 근처 재머)은 재밍이라 범위 밖이다. 2023 로그와 2024 로그에 해당 번호가 없다 ([2023 test plan](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf), [2024 log](https://www.jammertest.no/content/files/2026/05/Logg_Jammertest_2024_v1.xlsx)).
- **2022에는 해상 시험이 없다(확인됨).** 계획 PDF, 로그(6개 시트), NKOM 영문 보고서를 봤다. 셋 다 선박 관련 단어(ship, boat, vessel, ferry, harbour, maritime)가 없다 ([2022 plan](https://www.jammertest.no/content/files/2026/05/Jammertest-2022---Testplan-and-transmission-plan.pdf), [2022 log](https://www.jammertest.no/content/files/2026/05/Jammertets-2022---log.xlsx), [NKOM report 2022](https://nkom.no/aktiviteter/jammetest/_/attachment/download/a3c3cf20-72ee-4588-b29b-318c4959ae03:efdba06966f61ba698863dfd11b4cc3c1590ce08/Jammertest%20-%20Report%202022%20%E2%80%93%20English.pdf)).
- **2024에도 없다(확인됨).**
  - 로그의 5개 시트에 선박 시험 행이 없다 ([2024 log](https://www.jammertest.no/content/files/2026/05/Logg_Jammertest_2024_v1.xlsx)).
  - 로그 부록의 차량 시험 2.6.3에서는 위조 위치가 바다 위로 나갔다. 수신기는 도로 위 차량이다 ([Annex](https://www.jammertest.no/content/files/2026/05/Annex_Logg_Jammertest_2024_v1.pdf)).
- **2025에도 없다(확인됨).** 시험 구역 1~3 로그 CSV에 해당 시험이나 선박 단어가 없다 ([area 1](https://www.jammertest.no/content/files/2026/05/jammertest_2025_log_test_area_1.csv), [area 2](https://www.jammertest.no/content/files/2026/05/jammertest_2025_log_test_area_2.csv), [area 3](https://www.jammertest.no/content/files/2026/05/jammertest_2025_log_test_area_3.csv)).
- **2026 송신 계획에도 없다(확인됨, 이전 조사의 빈칸).** 2026-09-14~18 송신 계획 JSON 5개에 2.3.14, 2.5.29, 1.13이 없다. 선박 관련 단어도 없다 ([예: 2026-09-16](https://github.com/NPRA/jammertest-plan/blob/main/transmission-plan-2026-09-16.json)). 사이트의 지난 회차 목록은 2022~2025까지만 있고 2026 로그는 아직 없다(확인됨). 2026-09-19 게시글의 Hurtigruten Polarlys는 복귀 교통편이다(확인됨) ([게시글](https://www.jammertest.no/wishing-you-safe-travels/)).
- **공개된 2023 녹음에 17.1.8은 없다(확인됨).** FGI Jammer Test 2023은 LabSat IQ이고 시험 3개만 담는다. 재밍 4.1.5, 위조 16.1.1, 위조 17.1.6이다 ([Etsin](https://etsin.fairdata.fi/dataset/2eee8cfd-db00-4e46-bd62-d7632c09c700)). FGI OSNMA의 Jammertest 장면도 17.1.6이다 ([Etsin](https://etsin.fairdata.fi/dataset/09dc5c1b-933d-4efd-aa66-be2c07fab3b3)).
- **저장소 검색 결과(확인됨).** Zenodo API `jammertest`는 4건이다. Fraunhofer 2025, Sayyaf 2024, STAGER 2026 논문, 그리고 24144264(2024 기록을 다시 돌리는 코드, 녹음 재배포 없음)다. 2023 녹음은 없다. `jammertest2023`, `jammertest2024`, `Bleik`, `spoofing ferry`, `spoofing yacht`에서도 해상 위조 녹음은 나오지 않았다. Hugging Face의 jammertest 데이터셋은 SimulaMet 2025와 `FelixOtt/fraunhoferIIS_jammertest2025`뿐이다 ([Zenodo API](https://zenodo.org/api/records?q=jammertest), [HF API](https://huggingface.co/api/datasets?search=jammer)).
- **Jammertest 2023 논문의 데이터 문구(확인됨).** "Selected data available from test participants and paper authors. Please contact the corresponding author for more information." 그래서 경로는 저자 문의 필요다 ([Engineering Proceedings 88(1):15](https://www.mdpi.com/2673-4591/88/1/15)).
- **Kystverket 2023 보고서(새 부분 반례).** 선박용 SOLAS 수신기 Furuno GP-170, SAAB R5 SUPREME NAV MkII, JRC JLR-8600에 ADQ2와 XR2를 더해 모두 차량에 달았다. 안테나는 지붕에 있었고, NMEA를 원문과 해석본으로 전자 기록했다(확인됨). 주된 시험 장소는 시험 구역 2다. 소개된 위조 예에서 차량은 회관에서 약 800 m 떨어진 묘지에 정지해 있었다. 결과는 수신기마다 달랐다. JRC는 위조 경로를 정확히 따라갔고, SAAB는 경로의 침로와 속력만 따라갔다. Furuno(CRPA)는 떠다녔고, XR2는 먼 곳으로 큰 점프를 했다 돌아오기를 반복했다(확인됨). 보고서는 "betydelig mengde data"(상당한 양의 데이터)를 저장했다고만 적고, 공개나 요청 절차는 적지 않는다(확인됨) ([rapport etter uke 38-23](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf)).
- **이번에 새로 본 비해상 Jammertest 자료(모두 육상, 확인됨).**
  - [FGI Jammertest 2025](https://etsin.fairdata.fi/dataset/095782a8-4e31-456e-8719-7021b4c96362): PolaRx5 SBF와 RINEX, CC BY 4.0, 2026-09-30 공개
  - [Vaasa 2026 석사 코드](https://github.com/topu3051/gnss-spoofing-rl-jammertest): 차량 기록, 2026 녹음은 지도교수 요청 시 제공
  - [STAGER 2026 논문](https://zenodo.org/records/18631373): 모니터링국

### Inferences
- 17.1.8을 받은 수신기는 대부분 육상 Bleik 주변에 있었을 것이다(추정). 그래서 녹음이 나와도 "바다 위 경로로 끌려간 육상 수신기"이고, 조건 4는 위조 궤적의 모양만 충족한다.
- 17.1.8은 실제 신호에 맞춘 경로 위조다. 따라서 시작 순간에는 위치 변화가 거의 없고 경로를 따라 점점 벌어진다(추정, 17.2 근거 문장에서). Jammertest 항목 중 팀의 드리프트 프로파일과 모양이 가장 가깝다.
- 2023 로그는 초 단위 시작과 끝을 주므로, 2023-09-21 17:30 무렵 Bleik에서 1 Hz 이상 위치를 기록한 공개 녹음이 하나라도 나오면 바로 라벨을 붙일 수 있다(추정).

### Gaps
- 2023-09-21 17:30~17:46에 녹음한 참가자와 공개 여부는 확인 못함. Gómez-Casco 등 ION GNSS+ 2023 데이터셋 초록은 ION 페이지가 403이라 열지 못했다.
- 실제 배가 피해 수신기로 참가했는지는 확인 못함. 로그 주석이 비어 있다.
- Route 5의 좌표, 위조 속력, 고리를 몇 번 돌았는지는 확인 못함.
- Kystverket 차량이 17.1.8 동안 어디 있었는지는 보고서에 없다.
- Jammertest 사이트 문서의 라이선스 표기는 확인 못함. 저장소 `NPRA/jammertest-plan`은 MIT다(2026-11-02 노트).

## 2. 다른 해상 시험(GLA, 발트해, 한국, 중국, 미국, Stanford, GPSPATRON)에 받을 수 있는 위조 기록이 있는가

### Takeaway
새 반례는 없다. 상태가 바뀐 것은 GPSPATRON 보고서 PDF의 직접 링크뿐이고, 원자료 접근은 여전히 미팅 협의다. 새로 찾은 가장 가까운 자료는 다롄해사대 2026 논문이다. 실제 작업선 기록(GNSS 1 Hz, 자이로 10 Hz, IMU 100 Hz)에 위조를 소프트웨어로 넣었고, 저자 문의로만 받을 수 있다.

### Cited Findings
- **다롄해사대 2026(새 부분 반례).** Jiang 등, Measurement Science and Technology 37, 456302, 2026-11-12. 톈진항에서 차오페이뎬항까지 약 6시간 항해한 작업선이다. 기록은 CHC CGI-830 단독 측위 1 Hz, TG-8100 자이로컴퍼스 10 Hz, IMU 100 Hz이고 속력계는 없다(확인됨). 실제 공격은 없는 기록이다. 위조는 항법해 수준에서 소프트웨어로 넣었다. 30 s 구간마다 5초째에 시작하고, 시험 묶음 1, 2가 각 2,376건이다(확인됨). 크기는 다음과 같다(확인됨).
  - 점프: 5~100 m
  - 선형 램프: 0.5~3 m/s
  - 2차 램프: 0.03~0.3 m/s²
  - 고정 강도: 5, 10, 15 m / 0.5, 1.0, 1.5 m/s / 0.05, 0.1, 0.15 m/s²

  데이터 문구는 "available upon reasonable request from the authors"이고, 선박 궤적이 민감하다는 이유를 단다(확인됨). 그래서 경로는 저자 문의 필요다. 논문은 "Future work will collect signal-level spoofing data"라고 적는다 ([IOP](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3)).
- **GPSPATRON 남부 발트해(상태 일부 변경).** 페이지 날짜는 2025-11-27이다. 원자료는 여전히 "explore options for granting you access to raw measurement data" 미팅이고, 보고서는 이메일 폼 안내다(확인됨). 다만 같은 경로의 PDF가 폼 없이 HTTP 200, `application/pdf`, 25,388,609 바이트, last-modified 2025-11-27로 응답한다(확인됨). 20 MB를 넘어 내려받지 않았다 ([페이지](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/), [PDF](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/GPSPATRON-Report-Shipborne-Observations-near-the-Kaliningrad-Border-v13)). 위조는 "4 days, 5 hours, and 24 minutes"이고 7월 1~3일에 48시간 중 약 30시간이다(확인됨). 기록 간격, 위치 편차, 배의 자체 위치해를 기록했는지는 페이지에 없다(확인 못함). 검색 요약에는 "보고서와 데이터는 GPSPATRON과 그디니아해사대 공동 소유, 비상업 학술 이용 허용"이라는 문장이 있었지만 원문은 보지 못했다(확인 못함).
- **Gattis, Cydejko, Akos 2026(상태 그대로).** 그단스크만 폴란드 해안의 해사청 RTK 기준국 자리에 노드 4개를 두었다. 배 위 노드는 없다. Gdynia F9T는 참과 거짓 L1 C/A 사이를 오갔고 위조 위치로 점프하지 않았다. 데이터 문구는 "No datasets were generated or analysed during the current study."다. 논문은 CC BY 4.0이다(확인됨) ([GPS Solutions](https://link.springer.com/article/10.1007/s10291-026-02061-5)).
- **Horyzont II 실습선(범위 밖, 재밍).** 2025-03-08과 03-15 그단스크만에서 L1 대역 스펙트럼, SNR, ECDIS 화면으로 재밍을 보고했다. 위조 위치 시계열과 데이터 공개는 없다(확인됨) ([TransNav 19(4), DOI 10.12716/1001.19.04.12](https://doi.org/10.12716/1001.19.04.12)).
- **GLA, Trinity House(상태 그대로).**
  - 북해 위조 시험을 소개한 ESA의 2020 그림 페이지는 이제 404다(확인됨) ([ESA 그림 페이지](https://www.esa.int/ESA_Multimedia/Images/2020/09/Testing_satnav_spoofing_in_North_Sea)).
  - THV Galatea 시험은 검색 요약에만 나온다. 보고서와 데이터는 찾지 못했다(확인 못함).
  - ESA의 Galileo 위조 시험 기사에도 해상 시험은 없다(확인됨) ([ESA 기사](https://www.esa.int/Applications/Satellite_navigation/Galileo_vs._spoofing_ESA_tests_in_real-world_environments)).
- **핀란드, 에스토니아.** 선상 위조 데이터셋은 찾지 못했다(확인 못함). FGI 저장소의 발트 자료 BorderJam은 에스토니아 동부의 재밍 IQ와 SBF 로그로, 육상이고 재밍이다(확인됨) ([FGI-JSDR](https://www.maanmittauslaitos.fi/en/research/research/gnss-specialists/fgi-gnss-jamming-and-spoofing-dataset-repository-fgi-jsdr)).
- **한국.** KRISO 관련 검색은 DP 해상 실증과 R-Mode 뉴스만 나왔다. 해상 위조 시험이나 데이터는 찾지 못했다(확인 못함). Park 등(arXiv 2603.11055)은 상태 그대로다.
- **중국.** 위 다롄해사대 논문 말고 실선 위조 시험 데이터는 찾지 못했다(확인 못함).
- **미국, Stanford.** UT Austin 요트 논문과 Kriezis 등(ION ITM 2025)을 다시 찾았다. 새 공개 문구나 파일은 없었다(확인 못함) ([Kriezis PDF](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Kreizis_ION_ITM_2025_Real_World_Spoofing_Detection.pdf)). NAVCEN은 이번에 다시 보지 않았다.
- **MARSIM 현장 기록.** 논문의 두 현장 실험(정지 수 시간, 이동 약 80분)에는 위조기가 없고 공개 대상도 아니다. 공개된 것은 시뮬레이션 MARSIM뿐이다(확인됨) ([JMSE 11(5):928](https://www.mdpi.com/2077-1312/11/5/928)).
- **위조 없는 새 선박 기록(오탐 기준선 후보).** R/V Laura Bassi는 2025-09-26~2026-04-29, 216일 동안 트리에스테, 파나마 운하, 로스해, 케이프혼을 돌았다. u-blox ZED-F9P로 `UBX-NAV-PVT`, `RXM-RAWX`(2 Hz), `MON-SPAN`(1 Hz), RINEX 3.04를 기록했다. CC BY 4.0이고 zip 하나에 80.29 GB다(확인됨). 설명문에 spoof 단어가 없고 논문은 리틀턴 근처 RFI만 보고한다(확인됨). 자이로와 속력계는 언급이 없다(확인 못함) ([Zenodo 20344101](https://zenodo.org/records/20344101), [ESSD preprint](https://essd.copernicus.org/preprints/essd-2026-432/)).

### Inferences
- 다롄해사대 기록의 램프 0.5~1.5 m/s는 팀 드리프트 범위(0.3~1.5 m/s)와 겹친다. 실선 자이로와 IMU도 있다. 받을 수 있다면 "실선 잡음 + 주입 위조" 검증에는 지금 후보 중 가장 가깝다(추정). 다만 30 s 구간은 팀 실행 길이(540~800 s)보다 훨씬 짧다(추정).
- GPSPATRON PDF 직접 링크는 보고서 수치를 인용할 길을 열 뿐이다. 위치 시계열 접근 조건은 바뀌지 않았다(추정).
- 해상 위조 실측의 원자료는 공통으로 기관이나 회사 안에 머문다. Kystverket, GPSPATRON, Stanford, KRISO, 다롄해사대가 그렇다. 공식 데이터 요청 절차가 공개된 곳은 이번에도 찾지 못했다(추정).

### Gaps
- GPSPATRON PDF 본문(라이선스, 기록 간격, 위치 편차)은 20 MB 제한으로 읽지 못했다.
- 다롄해사대 기록의 항해 날짜와 실제 파일 형식은 확인 못함.
- THV Galatea 시험의 날짜, 위조 크기, 보고서는 확인 못함.
- 한국어와 중국어 검색은 검색 도구가 미국 기준이라 결과가 약했다. 국내 학회(KIGAS, 한국항해항만학회) 원문은 보지 못했다.

## 3. 후보별 상세와 네 조건 판정

### Takeaway
네 조건(라벨, 위치 시계열, 유형과 크기, 해상)을 공개 상태로 모두 갖춘 후보는 없다. 조건을 가장 많이 갖춘 다롄해사대 기록은 실측 위조가 아니고 저자 문의가 필요하다. 실측 위조 라벨이 공개된 유일한 해상형 항목은 Jammertest 2023 17.1.8의 로그와 경로 그림이지만 위치 시계열이 없다.

### Cited Findings

| 후보 | 간격, 길이 | 위조 시작과 끝 | 유형과 크기 | 독립 방위, 속력 | 라이선스, 크기, 접근 | 조건 1/2/3/4 |
|---|---|---|---|---|---|---|
| [Jammertest 2023 17.1.8](https://www.jammertest.no/content/files/2026/05/Jammtertest-2023---log.xlsx) 로그와 경로 그림 | 위치열 없음. 16분 4초(확인됨) | 2023-09-21 17:30:01~17:46:05 CEST(확인됨) | 실제 신호에 맞춘 경로 위조, 항구 출발 고리 약 7~8 km(추정), 속력 확인 못함 | 해당 없음 | 사이트 문서, 라이선스 확인 못함. 로그 41,085 바이트, 바로 받음 | 있음 / 없음 / 일부 / 궤적 모양만 |
| [Jammertest 2023 19.1.8](https://www.jammertest.no/content/files/2026/05/Jammertest-2023---Testplan.pdf) 항구 시간 오프셋 | 위치열 없음. 15분(확인됨) | 17:00:03~17:15:03 CEST(확인됨) | 위치는 Bleik 항구 고정, 시각 +900 s(확인됨) | 해당 없음 | 위와 같음 | 있음 / 없음 / 시간만 / 위치만 항구 |
| [Kystverket 2023 SOLAS](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf) | NMEA 기록 있음, 간격 확인 못함 | Jammertest 2023 로그로 맞출 수 있음(추정) | 시험별(재밍 후 경로 위조 등), 크기는 그림뿐 | 없음(차량) | 공개 문구 없음, 요청 절차 확인 못함 | 로그로 가능 / 기록은 있으나 비공개 / 카탈로그로 가능 / 선박 수신기지만 육상 |
| [다롄해사대 2026](https://iopscience.iop.org/article/10.1088/1361-6501/aebca3) | GNSS 1 Hz, 자이로 10 Hz, IMU 100 Hz. 약 6시간(확인됨) | 30 s 구간의 5초째(확인됨) | 점프 5~100 m, 램프 0.5~3 m/s, 2차 0.03~0.3 m/s²(확인됨) | 자이로와 IMU 있음, 속력계 없음(확인됨) | reasonable request, 저자 문의 필요 | 있음 / 있음 / 있음 / 있음, 단 위조는 소프트웨어 주입 |
| [GPSPATRON 2025](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/) | 확인 못함. 2025-06-23~10-14(확인됨) | 누적 4일 5시간 24분(확인됨), 사건별 시각은 확인 못함 | GPS L1 위조와 다른 GNSS 재밍 동시(확인됨), 위치 편차 확인 못함 | 확인 못함 | 보고서 PDF 25.4 MB 직접 링크, 원자료는 미팅 협의 | 확인 못함 / 확인 못함 / 일부 / 있음 |
| [Kriezis 등 2025](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Kreizis_ION_ITM_2025_Real_World_Spoofing_Detection.pdf) | 확인 못함 | 확인 못함 | 베이루트 공항으로 점프(2026-11-02 노트) | 확인 못함 | 공개 문구 없음, 저자 문의 필요 | 확인 못함 / 비공개 / 일부 / 있음 |
| [Gattis 등 2026](https://link.springer.com/article/10.1007/s10291-026-02061-5) | 해당 없음 | 해당 없음 | ADS-B 원형 위조, 크기 없음 | 해당 없음 | 데이터 없음이라고 명시 | 없음 / 없음 / 없음 / 해안국 |
| [Laura Bassi 2026](https://zenodo.org/records/20344101) | NAV-PVT, RAWX 2 Hz, 216일(확인됨) | 위조 없음 | 해당 없음 | 언급 없음 | CC BY 4.0, 80.29 GB, 바로 받음 | 없음 / 있음 / 없음 / 있음 |

- 범위 밖이라 한 줄로만 적는다: Jammertest 1.13과 2023 23절(배 위 재밍), Horyzont II 2025(재밍), GLA 2008 Flamborough(재밍, 검색 요약), AIS 분석(Park 등, Raymaker 등, SeaSpoofFinder).
- 해상도 실측도 아닌 새 공개 자료:
  - [Zenodo 22289148](https://zenodo.org/records/22289148): 무반향실 안드로이드, 위조 위치는 북쪽 1 km에 정지(확인됨)
  - [Zenodo 24144264](https://zenodo.org/records/24144264): Jammertest 2024 재생 코드, 녹음 없음(확인됨)
  - [HF Omrilevi123/gnss-jamming-spoofing-detection](https://huggingface.co/datasets/Omrilevi123/gnss-jamming-spoofing-detection)과 Demmonics 사본: 합성, MIT(확인됨)
  - [HF alerterra/gnss_interference](https://huggingface.co/datasets/alerterra/gnss_interference): 로그인 필요, 내용 확인 못함

### Inferences
- 팀 가설 "라벨이 붙은 공개 해상 위조 데이터는 없다"는 2026-12-01에도 유지된다(추정). 반례 후보는 모두 라벨, 위치열, 해상 중 적어도 하나를 공개 상태로 잃는다.
- 무료로 바로 쓸 수 있는 조합은 Jammertest 2023 17.1.8의 시각 라벨과 경로 그림 정도다. 이것만으로는 시계열 검증이 안 되고, 시뮬레이터 시나리오를 만들 때 "실제 시험이 이런 해상 경로를 16분 동안 썼다"는 근거로 인용할 수 있다(추정).
- 기관 공식 경로로 시도할 만한 곳은 Kystverket(정부 기관, 2023 NMEA 보유)다. 다만 공개된 데이터 요청 절차는 찾지 못했다(추정).

### Gaps
- Kystverket와 그디니아해사대에 공식 데이터 요청 창구가 있는지는 확인 못함.
- Jammertest 2026 로그 공개 시점은 확인 못함. 2025 로그는 이듬해 5월에 올라왔다(확인됨).

### 검색 기록
- Zenodo API(질의마다 상위 15~50건):
  - `jammertest`, `jammertest boat`, `jammertest2023`, `jammertest2024`
  - `spoofing vessel`, `spoofing ship`, `spoofing boat`, `spoofing maritime`
  - `spoofing yacht`, `spoofing ferry`, `spoofing USV`, `meaconing`
  - `Andoya spoofing`, `Andøya GNSS`, `Bleik`, `"ship scenario" spoofing`
  - `GNSS spoofing sea trial`, `GNSS interference ship measurement`
- Hugging Face API: `spoofing`, `spoof`, `gnss`, `jammer`, `jamming`, `meaconing`, `nmea`.
- GitHub 저장소 검색은 7개 질의를 썼다. `jammertest`만 결과가 있었다.
  - `gnss spoofing ship`, `gps spoofing vessel nmea`, `spoofing boat gnss`
  - `spoofing sea trial`, `maritime gnss spoofing dataset`, `ship gnss interference log`
- NPRA/jammertest-plan에서 읽은 파일:
  - `tests.tex`, `testcatalog.json`, 부록 F와 H
  - 2025 계획 JSON 4개, 2026 계획 JSON 5개
  - 2024와 2025 시점의 송신 계획 tex(커밋 `16fb93f7b5`, `9211dc5a67`)
- 웹 검색 주제:
  - Jammertest 선박 시험, Jammertest 2023 데이터셋, Kystverket와 Kongsberg
  - Trinity House Galatea, 발트해 선상 측정, Gattis 등, 그디니아해사대
  - KRISO와 국내 해상 위조, 중국 선박 위조 실험, 무인선 위조 현장 시험
  - Kriezis, NTNU milliAmpere, 핀란드와 에스토니아 선상 측정
  - research.fi, ION GNSS+ 2025 선상, 해상 시험 데이터 문구
