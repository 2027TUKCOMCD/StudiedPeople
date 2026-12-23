# 시뮬레이션과 테스트베드 해상 GPS 위조 데이터셋 재검증

접속일은 모두 2026-12-01이다. 값마다 확인됨(원문에서 봄), 확인 못함(찾지 못함), 추정(판단), 계산(원문 값으로 셈), 측정(받은 파일을 직접 셈)으로 표시했다. 내려받은 파일은 셋뿐이다: GASP-MASS CSV 2개(약 1.4 MB), Chen 2026 zip(146 kB), Kurt 등 2026 논문 PDF(11 MB, CC BY 4.0). 모두 스크래치 폴더에 두었고 아무것도 실행하지 않았다.

**한 줄 결론.** "라벨이 있는 공개 해상 위조 데이터가 없다"는 가설은 글자 그대로는 이미 틀렸다. 팀이 아는 MARSIM이 있고, 이번에 GASP-MASS(Agrebi 등, GitHub에 무료 공개, 행 단위 라벨)의 파일을 직접 열어 확인했다. 그러나 **선박별 연속 위치 시계열 + 표본 단위 라벨 + m/s 단위 위조 속도 + 해상**을 모두 갖춘 공개 데이터 파일은 이번에도 찾지 못했다. 네 조건을 모두 만족하는 자료는 "코드를 돌려야 나오는 생성기"(Sakkas, maritime-pnt-integrity)뿐이다. 가설 문장을 이 조건으로 좁혀 쓰는 편이 맞다.

## 1. 선교와 ECDIS 테스트베드, NMEA 0183/2000 침입 탐지, 자율운항선 프로젝트에 GPS 위조 라벨 데이터가 있는가

### Takeaway
공개되어 있고 GPS 위조 라벨이 붙은 테스트베드 녹화는 이미 알려진 MARSIM뿐이고, 2024-07 이후 새 판이 없다. 새로 찾은 선교 시뮬레이터 위조 실험 세 건(Kurt 등 2026, Plymouth, Amro 등 2022)은 원자료가 비공개이거나 "요청 시 공유"다. 새로 공개된 NMEA 테스트베드 자료 두 건(Project Haris, 한국 스마트선박 SOAR)에는 위조 구간이 없다.

### Cited Findings

**MARSIM 상태(재확인)**
- Zenodo 버전 목록에는 8202802(v1, 2023-04-27)와 8202936(최신, 마지막 수정 2024-07-11) 두 개뿐이다. 새 판은 없다(확인됨). 출처: [Zenodo versions API](https://zenodo.org/api/records/8202802/versions?size=10), [MARSIM](https://zenodo.org/records/8202936)
- 파생 레코드 22133265도 v1.0.0(2026-10-13) 하나뿐이다(확인됨). 출처: [Zenodo 22133265](https://zenodo.org/records/22133265)
- 새 사용처: ZZC-CR7/gnss-spoofing-monitoring-gate(2026-11-29 생성, MIT)는 MARSIM과 22133265를 재사용하며 "Raw datasets are not mirrored"라고 적는다. 새 해상 데이터는 없다(확인됨). 출처: [GitHub](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate)
- 이 저장소의 `a3_param_grid.csv`는 A3의 speed 열을 0, 4, 8, ... 로 적지만 단위를 적지 않는다. 그래서 이전 조사가 남긴 MARSIM shift speed 단위 문제(m/s인가 kn인가)를 풀지 못한다(확인됨). 같은 저장소의 진단표에는 A3 위조 녹화의 계산 SOG 중앙값이 23.1 kn(정상 20.1 kn)로 나온다(확인됨). 실제 끌림이 격자 최댓값보다 훨씬 작다는 단서일 수 있으나 판단은 보류한다(추정). 출처: [a3_param_grid.csv](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate/blob/HEAD/results/marsim_core/a3_param_grid.csv), [marsim_physical_diagnostic.csv](https://github.com/ZZC-CR7/gnss-spoofing-monitoring-gate/blob/HEAD/results/marsim_physical_diagnostic.csv)

**선교 시뮬레이터 위조 실험(데이터 비공개)**
- Kurt 등, "Utilising EEG and eye-tracking in maritime GNSS spoofing incidents: a human factors perspective", Computers & Security 166 (2026) 104908. 해기사 61명이 이스탄불 해협 남행 통항을 풀미션 선교 시뮬레이터에서 수행했다(확인됨). 출처: [Strathprints](https://strathprints.strath.ac.uk/95869/), [DOI](https://doi.org/10.1016/j.cose.2026.104908)
  - 시뮬레이터는 이스탄불공대의 "MARSIM Bridge Simulator"다. Fraunhofer의 MARSIM 데이터셋과 **이름만 같은 다른 것**이다(확인됨: PDF 3.3절). 출처: [PDF](https://strathprints.strath.ac.uk/95869/7/Kurt-etal-CS-2026-Utilising-EEG-and-eye-tracking-in-maritime-GNSS-spoofing-incidents.pdf)
  - 위조는 ECDIS로 가는 GNSS 입력을 노렸다. 7분에 시작해 9분까지 약 300 m 횡방향 오차로 키운 뒤 끝까지 유지했고, 한 회는 14~19분이다(확인됨). 램프 구간 속도는 약 2.5 m/s다(계산: 300 m / 120 s). 자선은 만재 원유 탱커(LOA 248.964 m), 북에서 남으로 흐르는 약한 표층류가 있다(확인됨). 출처: 같은 PDF 4.3절, 표 1
  - 데이터 공개 문구: "The datasets generated and analysed during the current study are not publicly available due to participant confidentiality and ethical restrictions."(확인됨). 출처: 같은 PDF
- Plymouth 대학의 풀브리지 시뮬레이터 연구가 Land's End 통항분리수역 통과 중 위조를 걸었다고 검색 요약이 전한다. 한 시나리오는 "2분마다 동쪽으로 300 m" 드리프트였다(약 2.5 m/s, 계산). 원문 PDF는 403으로 열지 못해 제목, 저자, 데이터 공개 여부 모두 확인 못함. 출처: [PEARL](https://pearl.plymouth.ac.uk/cgi/viewcontent.cgi?article=2495&context=secam-research)
- Plymouth Cyber-SHIP Lab은 선교 IT/OT 구성을 바꿔 평가하는 시설로 소개되지만, 공개 데이터셋은 찾지 못했다(확인 못함). 출처: [Cyber-SHIP Lab](https://plymouth.ac.uk/research/plymouth-research-festival/2021-cyber-ship-lab)
- Amro, Oruc, Gkioulos, Katsikas, "Navigation Data Anomaly Analysis and Detection", Information 13(3) 104, 2022(NTNU 계열). Bridge Command가 NMEA를 UDP로 OpenCPN에 보내고, NMEA-Manipulator(Ettercap 기반 중간자)가 메시지를 바꿔 넣는다. 메시지마다 Normal/Attack 라벨을 붙였다(확인됨). 위치 조작은 실험 1의 위경도 45도, 30분 이동처럼 큰 점프이고 드리프트는 없다. 기본 송신 간격은 적혀 있지 않다(확인됨). 데이터 공개 문구는 "can be shared upon request"이고 도구 링크도 없다(확인됨). → **저자 문의 필요.** 출처: [MDPI](https://www.mdpi.com/2078-2489/13/3/104)

**새로 공개된 NMEA 테스트베드 자료(위조 없음)**
- Project Haris: Maritime M-SOC Validation Dataset(Zenodo 21994503, 2026-08-18, CC BY 4.0, TalTech 등). 벤치 노드는 NAVI-TRAINER Professional 5000 선교 시뮬레이터가 NMEA 0183으로 보낸 10초 스냅숏 127,069개다(확인됨). 실습선 Sinilind 노드는 NMEA 2000/CAN 백본 스냅숏 17,088개다(확인됨). 원시 NMEA 811,453문장(46 MB)과 CAN 3,623만 프레임(1.8 GB)도 있다(확인됨). 위조, 공격 라벨, 시작과 종료 시각은 기술되어 있지 않다(확인됨). 출처: [Zenodo 21994503](https://zenodo.org/records/21994503)
- 한국 스마트선박 디지털 트윈과 SOAR 테스트베드 보충 자료(Lim 등, IEEE Access 투고, IITP 과제, Zenodo 22069255, 2026-08-23, CC BY 4.0). 시연 영상, 악성코드 해시 111개, 파이프라인, 격리, 플레이북 소요 시간 CSV, Kafka 스키마뿐이다(확인됨). README, 플레이북 의사코드, 변경 기록 어디에도 GPS, GNSS, spoof 단어가 없다(확인됨: 세 파일 검색). 출처: [Zenodo 22069255](https://zenodo.org/records/22069255), [README](https://zenodo.org/records/22069255/files/README.md)
- PHASMIDA(GitHub, 석사 논문용 NMEA SIEM, GPL-3.0, 2026-07-09 생성, 2026-11-16 갱신). `phasmida_events.csv`(7.6 MB)는 탐지기가 낸 경보(UNAUTHORIZED_SOURCE, INVALID_HMAC, INVALID_TIMESTAMP, INVALID_CHECKSUM) 기록이고, 주입된 RMC 문장은 고정 좌표(5100.000N, 00100.000W)다(확인됨). 경보는 탐지기 출력이지 정답 라벨이 아니다(추정). 출처: [GitHub](https://github.com/ABJ-C0d3Hu6/PHASMIDA), [events CSV](https://github.com/ABJ-C0d3Hu6/PHASMIDA/blob/HEAD/scripts/events/phasmida_events.csv)
- naval-cyber-lab("Virtual ship OT security lab: NMEA/AIS ..., GNSS spoofing and OT attack scenarios")은 2026-11-02 생성이지만 저장소가 비어 있다(확인됨: API가 "Git Repository is empty" 반환). 출처: [GitHub](https://github.com/raphael-leonard/naval-cyber-lab)
- 범위 밖 한 줄: RadarPWN(Zenodo 7188636)은 레이더 공격, MaCySTe는 방위값 주입과 레이더 DoS다(이전 조사와 같음). 출처: [RadarPWN](https://zenodo.org/records/7188636)

**자율운항선 프로젝트**
- milliAmpere 쪽 공개 자료는 다중 표적 추적용 센서 융합 데이터셋과 승객 설문뿐이고, 위조 실험 자료는 찾지 못했다(확인 못함). 출처: [autoferry sensor fusion dataset](https://autoferry.github.io/sensor_fusion_dataset)
- Yara Birkeland, MUNIN, AUTOSHIP, Mayflower 이름으로 위조 시험 자료 공개를 찾지 못했다. 검색은 UT Austin 요트 실험, GPSPATRON 발트해 보고서 같은 기존 결과만 돌려줬다(확인 못함). 출처: [GPS World](https://www.gpsworld.com/new-gnss-interference-report-released/)
- Kongsberg K-Sim, Wärtsilä NTPRO 녹화를 위조와 묶은 공개 자료는 검색에서 하나도 나오지 않았다(확인 못함).

### Inferences
- 추정: 선교 시뮬레이터 위조 실험은 "인적 요인" 연구라 기록이 피험자 자료와 묶여 있고, 그래서 윤리 제한으로 비공개가 되는 구조다. Kurt 등의 문구가 그 예다. 같은 유형의 다른 실험(Plymouth, 포르투갈 해군 논문)도 공개될 가능성이 낮다.
- 계산: 공개 문서에 수치가 있는 선교 시뮬레이터 위조 두 건(Kurt, Plymouth)은 모두 약 2.5 m/s로 램프한 뒤 300 m에서 유지한다. 팀 범위(0.3~1.5 m/s)보다 빠르고, "끝없이 커지는 드리프트"가 아니라 "일정 오프셋 유지"형이다.
- 추정: Kurt 등은 공개 경로를 아예 적지 않았으므로, 팀 방침(저자 문의 안 함)에서는 사용할 수 없다. Amro 등은 "요청 시 공유"라 저자 문의가 유일한 경로다.
- 추정: 보고서에서 "MARSIM"을 쓸 때 Fraunhofer 데이터셋(Zenodo 8202936)인지 이스탄불공대 선교 시뮬레이터인지 구분해 적어야 한다.

### Gaps
- Plymouth 시뮬레이터 연구의 원문(PEARL 403)과 데이터 공개 문구를 확인 못함.
- MARESEC 2021 초록(본 대학 사이트 404)과 포르투갈 해군 논문(comum.rcaap.pt)의 시뮬레이터 위조 실험은 열지 않았다. 데이터 공개 여부 확인 못함.
- NMEA 2000 위조 라벨 공개 데이터는 이번에도 찾지 못했다. Project Haris의 CAN 로그는 정상 운항뿐이다.
- DNV, Fraunhofer(데이터셋 외), Wärtsilä, Kongsberg의 비공개 녹화가 있는지는 공개 경로로 알 수 없다.

## 2. USV, ASV, 해양 로봇 데이터(ROS bag, PX4/ArduPilot 보트 로그)에 라벨 있는 위조 구간이 있는가

### Takeaway
찾지 못했다. USV 위치 위조를 직접 다룬 2025년 JMSE 논문은 "새 데이터 없음"이라고 명시하고, ArduPilot/ROS 기반 위조 주입 도구와 로그 자료는 모두 드론이나 지상 차량용이다.

### Cited Findings
- Wang, Xiao, Li, Chen, "Position Spoofing Attacks on Unmanned Surface Vehicles", JMSE 13(12) 2269, 2025-11-28. VMware 가상기계 3대(항법, 유도와 제어, 공격자)에서 ARP 스푸핑 중간자 공격으로 위치 데이터를 막고, 바꾸고, 늦춘다. 항법과 제어는 10 Hz로 동기화했다(확인됨). 위치 편향 δ = 5와 오프셋 c = 5는 단위가 적혀 있지 않고, 위치 탈취에서 최대 편차가 25 m를 넘었다고 한다(확인됨). 데이터 공개 문구는 "No new data were created or analyzed in this study."다(확인됨). 출처: [MDPI](https://www.mdpi.com/2077-1312/13/12/2269), [Crossref](https://api.crossref.org/works/10.3390/jmse13122269)
- DeLorean(DependableSystemsLab)은 ArduPilot SITL의 `SIM_GPS_GLITCH_X/Y` 같은 매개변수로 GPS 위조를 걸고 `/data`에 데이터셋을 둔다. README의 로그 변환 안내가 copter 문서를 가리켜 드론용이다(확인됨: README, 2024-01 이후 갱신 없음). 출처: [GitHub](https://github.com/DependableSystemsLab/DeLorean)
- simple-spoof-and-jam은 ArduPilot SITL에 MAVLink `GPS_INPUT`으로 가짜 좌표를 넣고(정지, 드리프트, 손실, 품질 저하), 실행마다 `injection.csv`, `metadata.json`, `flight.bin`을 남긴다. 대상은 드론이고 공개된 실행 로그 묶음은 확인 못함(확인됨: README). 출처: [GitHub](https://github.com/lukelike1001/simple-spoof-and-jam)
- GNSS-Spoofing-Simulation(ic22b101)은 MATLAB 드리프트 스크립트와 휠 엔코더 기반 탐지라 지상 차량 성격이고, 데이터는 작은 NMEA 표본 하나, 라벨과 라이선스가 없다(확인됨). 출처: [GitHub](https://github.com/ic22b101/GNSS-Spoofing-Simulation)
- 검색 `unmanned surface vehicle GPS spoofing dataset ROS bag labeled`, `WAM-V OR VRX OR BlueBoat OR Heron USV GNSS spoofing attack ROS 2 dataset injection`, `ArduPilot boat rover GPS spoofing SITL dataset surface vessel`은 UAV 자료, ROS2 침입 탐지 자료(ROSPaCe, 지상 차량 RTPS), 위 JMSE 논문만 돌려줬다(확인됨). 출처: [ROSPaCe](https://arxiv.org/pdf/2402.08468), [RTPS Attack Dataset](https://arxiv.org/html/2311.14496v4)
- GitHub 저장소 검색 `usv spoofing`, `usv gps spoofing`, `asv spoofing`, `boat gps spoofing`의 결과는 실시간 AIS 대시보드(Project_NEPTUNE), 음성 위조(ASVspoof), HackRF 위조 GUI(ghostsignal)뿐이었다(확인됨: 각 질의 상위 12건, 최근 갱신순). 출처: [GitHub 검색](https://github.com/search?q=usv+spoofing&type=repositories)

### Inferences
- 추정: USV 위조 연구는 공격 설계나 탐지기 시연이 목적이라 실행 로그를 데이터셋으로 내지 않는 경향이 있다. 공개 SITL 도구를 Rover/Boat 프레임으로 돌려 팀이 직접 만드는 것은 가능하지만, 그것은 팀의 시뮬레이터와 같은 "합성" 등급이라 외부 검증 근거가 되지 않는다.

### Gaps
- PX4/ArduPilot 커뮤니티 로그 저장소(예: ArduPilot 포럼 로그, PX4 Flight Review)에서 보트 프레임 + GPS 글리치 로그를 직접 훑지는 않았다.
- Ocean Engineering, Field Robotics, Journal of Field Robotics의 USV 데이터셋 논문 목차는 훑지 못했다.

## 3. Kaggle, Zenodo, Hugging Face, IEEE DataPort, GitHub에 합성 해상 위조 벤치마크가 있는가

### Takeaway
AIS에 위조를 주입한 공개 라벨 자료는 GASP-MASS(Agrebi 등) 하나를 확인했다. GitHub에서 무료로 받을 수 있고 행마다 Normal/Spoofed 라벨이 있지만, 선박당 1~2행이라 시계열이 아니고 위조 크기가 "도/행" 단위다. 해상 궤적 LLM과 트랜스포머 이상 탐지 벤치마크에는 위조 유형이 없다. 팀 조건에 맞는 데이터를 만들어 주는 것은 공개 생성기 두 개(Sakkas, maritime-pnt-integrity)다.

### Cited Findings

**GASP-MASS(Agrebi, Popli, Mamun): 새로 파일을 열어 확인**
- 논문 제목은 "Synthetic GPS Data Generation and AI Detection Response for Spoofing on Maritime Autonomous Surface Ships"다(확인됨). IEEE Access 2025, DOI 10.1109/ACCESS.2025.3637541, 논문 라이선스 CC BY 4.0이다(확인됨). README는 "GASP-MASS: GPS Attack simulation, Detection, and Spoofing Protection for Maritime Autonomous Surface Ships"라는 다른 제목을 적는다(확인됨). 저자와 연도가 같아 같은 논문으로 본다(추정). 출처: [Crossref](https://api.crossref.org/works/10.1109/access.2025.3637541), [README](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS)
- DataPort 판은 여전히 구독형이고 CC BY 4.0, 2025-10-06 생성, 2026-04-01 갱신, 파일 3개(552.12 KB, 589.87 KB, 833.92 KB)다(확인됨). GitHub `Data/` 폴더 파일 크기(559,969, 604,031, 853,930 바이트)와 거의 같아 같은 파일로 본다(추정). 출처: [DataPort](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships), [GitHub Data](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data)
- GitHub 저장소는 라이선스 표시가 없다(확인됨: API `license: null`, 2025-09-10 생성, 2025-11-18 마지막 push). 출처: [API](https://api.github.com/repos/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS)
- 상세 값은 4절 카드에 적었다.

**코드로 만드는 해상 위조 생성기(데이터 파일은 요약표뿐)**
- ThemistoklisSakkas/maritime-ais-gnss(2026-11-16 생성, MIT). 선박 참값을 100 Hz로 만들고 IMU 오차(전술급 MEMS, 항법급 FOG), 백색 오차와 상관 GNSS 오차, 대수 속도계(speed log)를 모의한다(확인됨). 점프, 느린 드리프트, 재밍 공격과 무결성 감시기를 평가한다(확인됨). 출처: [README](https://github.com/ThemistoklisSakkas/maritime-ais-gnss)
- aaryanpallath/maritime-pnt-integrity는 2026-10-19 이후 바뀌지 않았다(확인됨: API pushed_at 2026-10-19). 상세는 이전 조사(C16)와 같다. 출처: [GitHub](https://github.com/aaryanpallath/maritime-pnt-integrity)

**위조가 없거나 형식이 맞지 않는 합성 자료**
- Chen 2026 Cross-Layer Maritime Anomaly(Zenodo 18634908, 이전 조사 C18). zip을 열어 보니 `case2_ais_spoofing.csv`는 300행이고, 각 행이 북위 23.0~25.5, 동경 119.0~122.5(대만 해협 부근)의 무작위 SAR 위치와 AIS 위치 쌍인 독립 사건이다(측정). 시각은 11~29 s 간격이지만 행끼리 이어진 궤적이 아니다(측정). delta_s는 10.4~364.7 km, 중앙값 173.7 km다(측정). `alert` 열은 가중 점수 P_spoof의 임계 판정이라 정답 라벨이 아니고(확인됨: parameters.json의 가중치 0.5/0.3/0.2, 임계 0.9), 300행 모두 True라 정상 표본이 없다(측정). 생성 스크립트는 지연 계산 일부만 담은 조각이다(확인됨). 출처: [Zenodo 18634908](https://zenodo.org/records/18634908)
- Domain-Agnostic TrajRAG(해상판, rubensass)는 NOAA AIS 휴스턴과 LA 항로 각 125항해를 5분 격자로 맞추고, 각 국면의 뒤 절반을 "위조로 인한 위치 공백"으로 가린다. 위치를 거짓으로 바꾸지 않으므로 위조 크기가 없다(확인됨: README). 자이로 침로를 신뢰 신호로 쓴다(확인됨). 라이선스 NOASSERTION(확인됨: API). 출처: [GitHub](https://github.com/rubensass/Domain-Agnostic-TrajRAG)
- Hwang 등 2026(KDD, arXiv 2606.29721)의 해상 이상 분류는 A1 비정상 AIS 활동, A2 항로 이탈, A3 근접뿐이고 GNSS 위조 유형은 초록에 없다(확인됨). 코드는 github.com/snudial/open-maritime-anomaly-detection에 있다고 한다(확인됨, 저장소는 열지 않음). 출처: [arXiv 2606.29721](https://arxiv.org/abs/2606.29721)
- Kim 등 2025(arXiv 2512.20086)는 OMTAD를 그래프 벤치마크로 늘리는 계획이고 위조, 라벨 크기, 공개 링크가 초록에 없다(확인됨). 출처: [arXiv 2512.20086](https://arxiv.org/abs/2512.20086)
- CLAISA(jjul482)의 합성 생성기는 격자 위 A* 경로를 만드는 노트북이고 위조 주입이 아니다(확인됨). 라이선스 표시 없음(확인됨). 출처: [GitHub](https://github.com/jjul482/CLAISA)
- Pohontu 등 2025("Detection of spoofed AIS: Simulated tracks vs. real maritime data", Revista Română de Informatică și Automatică)는 흑해 실제 항적과 시뮬레이션 항적을 구분한다고 검색 요약이 전한다. 페이지가 403이라 데이터 공개 여부 확인 못함. AIS 항적 위조 쪽이라 범위 경계다. 출처: [DOAJ](https://doaj.org/article/3b1d85275a8942449f8aa7c67abf3d9b)

**저장소 직접 검색 결과(해상 위조 없음)**
- Kaggle 익명 목록 API에서 `maritime spoofing`, `vessel spoofing`, `ais spoofing`은 Vessel Waypoint Routes 하나만 돌려줬다(확인됨). `ship spoofing`, `usv spoofing`, `nmea spoofing`은 0건이었다(확인됨). Vessel Waypoint Routes의 lastUpdated는 2026-05-21로 이전 조사 뒤 바뀌지 않았다(확인됨). 출처: [Kaggle API 예](https://www.kaggle.com/api/v1/datasets/list?search=maritime%20spoofing)
- Kaggle `gps spoofing`의 새 항목 diixueni/gps-spoofing-dataset(2026-07-20, 111.5 MB, 업로더 표시 Apache 2.0)은 hover, line, square, triangle 비행과 IMU 파일로 된 UAV 자료다(확인됨: 파일 목록). 출처: [Kaggle](https://www.kaggle.com/datasets/diixueni/gps-spoofing-dataset)
- Hugging Face의 GNSS 위조 자료 Omrilevi123/gnss-jamming-spoofing-detection(복제본 Demmonics/...)과 gnss-guardian은 스마트폰 신호 특징(C/N0, AGC)의 합성 표이고 해상이 아니다(확인됨: 카드). Neo111x/ais-anomaly-v1은 1000×2 경로 배열, 이미지, normal/anomaly 라벨 1만 개이고 이상 유형 설명이 카드에 없다(확인됨). alerterra/gnss_interference는 게이트가 걸려 열지 못했다. 출처: [gnss-jamming-spoofing-detection](https://huggingface.co/datasets/Omrilevi123/gnss-jamming-spoofing-detection), [ais-anomaly-v1](https://huggingface.co/datasets/Neo111x/ais-anomaly-v1)
- Zenodo 데이터셋 검색의 새 위조 자료는 HSCD-Net(2026-11-03, UAV 군집 BeiDou), Android GNSS Raw Measurements in Spoofing Environments(2026-09-27)이고 해상이 아니다(확인됨). SHIELD Demonstrations Dataset은 드론 NMEA에 위조가 없다(확인됨). 출처: [HSCD-Net](https://zenodo.org/records/23911241), [Android 위조](https://zenodo.org/records/22289148), [SHIELD](https://zenodo.org/records/13146217)
- IEEE DataPort의 `gps spoofing` 키워드 페이지는 지금도 두 건(MASS 합성 GPS, UAV Attack)뿐이다(확인됨). 출처: [DataPort 키워드](https://ieee-dataport.org/keywords/gps-spoofing)

### Inferences
- 추정: 공개 합성 해상 위조 자료는 "AIS 행에 오프셋을 더한 표"(GASP-MASS, C18)와 "모의 NMEA 녹화"(MARSIM)로 나뉜다. 앞쪽은 선박별 시계열을 보존하지 않아 팀 탐지기(1 s 연속 추적)에 넣을 수 없다.
- 추정: LLM과 트랜스포머 해상 이상 벤치마크는 항로 이탈, 근접, AIS 끊김을 다루고 GNSS 위조는 다루지 않는다. 위조는 "공백"(TrajRAG)이나 "AIS 신원"으로 바꿔 다루는 경우가 많다.

### Gaps
- open-maritime-anomaly-detection 저장소의 실제 이상 주입 코드는 열지 않았다. 초록 기준으로만 위조 없음이다.
- Mendeley Data 사이트 자체 검색은 하지 않았다(웹 검색만). 웹 검색에서 Mendeley의 해상 위조 항목은 나오지 않았다.
- Kaggle과 Hugging Face는 목록 API 상위 결과만 봤다(Kaggle 질의당 최대 25건, HF 질의당 60건).

## 4. 후보별 상세와 네 조건 판정

### Takeaway
네 조건(라벨, 위치 시계열, 위조 유형과 크기 또는 속도, 해상)을 공개 파일로 모두 채우는 자료는 없다. 공개 파일 중 가장 가까운 것은 여전히 MARSIM이다(1 Hz 모의 NMEA, 120 s, 드리프트 격자가 팀 범위 밖일 가능성). GASP-MASS는 라벨과 해상만 채운다. 팀 조건(6 m/s, 1 s, 0.3~1.5 m/s)에 가장 잘 맞는 것은 Sakkas 생성기다. 드리프트 0.05~1.0 m/s, 900 s 공격 창, 대수 속도계를 갖췄지만 데이터셋이 아니라 코드다.

### Cited Findings

#### 네 조건 판정표

| 후보 | (1) 라벨 | (2) 위치 시계열 | (3) 위조 유형과 크기 | (4) 해상 | 공개 | 판정 |
|---|---|---|---|---|---|---|
| GASP-MASS (Agrebi 2025) | 행 단위 Normal/Spoofed (확인됨) | **아니다.** 선박당 1~2행 (측정) | 5종, 크기는 도/행, 도, 시간 (확인됨). m/s 없음 | 합성, 실제 AIS 기반 (확인됨) | GitHub 무료(라이선스 없음), DataPort 구독 | 문자 그대로의 가설 반례. 팀 검증에는 사용 불가 |
| MARSIM (Fraunhofer, 재확인) | 녹화 단위, 60 s부터 위조 (이전 조사) | 1 Hz, 120 s (이전 조사) | 3종, 드리프트 격자 단위 불명 | 모의 해상 | Zenodo CC BY 4.0 | 변화 없음. 여전히 가장 가까운 공개 파일 |
| Sakkas maritime-ais-gnss | 공격 창이 설정값 (확인됨) | 코드 실행 시 생성 | 점프, 드리프트 0.05~1.0 m/s (확인됨) | 모의 선박 | MIT 코드, 시계열 파일 없음 | 생성기. 팀 조건과 가장 근접 |
| maritime-pnt-integrity (재확인) | 시나리오 단위 (이전 조사) | 코드 실행 시 1 Hz | 드리프트 0.5, 1, 2 m/s (이전 조사) | 실제 AIS 궤적 + 모의 센서 | MIT 코드 | 변화 없음 |
| Kurt 등 2026 | 국면 시각 고정(7분, 9분) (확인됨) | 시뮬레이터 로그 있음 (확인됨) | 램프 약 2.5 m/s 뒤 300 m 유지 (계산) | 선교 시뮬레이터 | **비공개**(윤리) | 사용 불가 |
| Amro 등 2022 | 메시지 단위 Normal/Attack (확인됨) | NMEA 녹화 (확인됨) | 45도 위치 이동 등 큰 점프 (확인됨) | Bridge Command | 요청 시 공유 | 저자 문의 필요 |
| Wang 등 2025 (USV) | 해당 없음 | 10 Hz 모의 (확인됨) | 편향 5(단위 없음), 25 m 초과 편차 (확인됨) | 모의 USV | 새 데이터 없음 | 사용 불가 |
| Project Haris | 없음 (확인됨) | 10 s 스냅숏 (확인됨) | 위조 없음 | 시뮬레이터 + 실선 | CC BY 4.0 | 정상 NMEA 참고만 |
| Chen 2026 (C18) | 점수 임계 판정, 전부 True (측정) | **아니다.** 독립 사건 300개 (측정) | 위치 차 10.4~364.7 km (측정) | 합성 | CC BY 4.0 | 사용 불가 |

#### GASP-MASS 카드 (Agrebi, Popli, Mamun; University of Victoria)
- URL: [GitHub Data 폴더](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data), 최종 파일 [gps_spoofing data.csv](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/blob/main/Data/gps_spoofing%20data.csv)(853,930 바이트, 확인됨), [DataPort](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships)(구독)
- 원천: 노트북 이름이 "AIS_dataset_(NOAA_AIS_Data_)"이고 MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading 열을 쓴다(확인됨). 정제 파일은 2020-01-01 하루치 5,401행, MMSI 4,889개, 선박당 최대 2행, 위도 15.9~61.2, 경도 -178.2~-64.3(미국 해역)이다(측정). 출처: [AIS 노트북](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/blob/main/Jyputer%20notebook/AIS_dataset_%28NOAA_AIS_Data_%29.ipynb), [정제 파일](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/blob/main/Data/cleaned%20GPS%20extracted%20from%20AIS%20and%20dataset.csv)
- 위조 생성(확인됨, `Simulator_env.ipynb` 코드). 출처: [노트북](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/blob/main/Jyputer%20notebook/Simulator_env.ipynb)
  - 유령 선박: MMSI 999000~999002 3척, 50점, 10 s 간격, 전 지구 무작위 위치, SOG 5~15 kn 고정
  - 점진 드리프트: 정제 파일 앞 500행의 LAT와 LON에 각각 행 번호 × 0.00005도를 더함. 이 500행은 MMSI 453개, 130 s 구간이다(측정). 한 행당 위도 약 5.6 m, 대각 약 7 m이고, 최대 0.025도(위도 약 2.8 km)다(계산). 여러 선박에 걸친 누적이라 m/s 속도로 바꿀 수 없다(추정)
  - 위치 점프: 100~199행에 위경도 +1도(위도 약 111 km, 계산)
  - 재방송: 앞 100행의 시각 +5시간
  - 메이커닝: 200~299행의 시각 +10 s, 위치는 그대로
  - 위조 행의 SOG, COG, Heading은 원래 AIS 값을 그대로 둔다(확인됨: 위치만 바꿈)
  - `LAT_pred`, `LON_pred`는 실제 예측기가 아니라 LAT, LON에 표준편차 0.0001도 잡음을 더한 값이다(확인됨). 그래서 `prediction_error`는 위조와 무관한 잡음이다(추정)
- 라벨과 규모(측정): 6,351행 = Normal 5,401 + Spoofed 950(유령 150 포함). 위조 행 950개 중 600개는 같은 MMSI, 같은 시각의 Normal 행이 따로 남아 있어 한 시점에 참값과 위조값이 함께 있다. 쌍둥이 행과의 위치 차는 중앙값 약 2.0 km, 최대 약 153.6 km다. IEEE Xplore 검색 요약의 "over 950 labeled spoofed AIS points merged with normal data"와 맞는다(검색 요약만 봄). 출처: [IEEE Xplore](https://ieeexplore.ieee.org/document/11269831/)
- 열(확인됨): MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, speed_calc, acceleration, delta_heading, speed_ma, acceleration_ma, delta_heading_ma, LAT_pred, LON_pred, prediction_error, Label
- 간격(측정): 같은 MMSI의 Normal 연속 두 행 512쌍의 간격 중앙값 69 s(10~90백분위 61~71 s). 선박당 2행이 최대라 시계열 길이는 사실상 0이다
- 독립 센서: Heading은 행의 54%가 511(없음)이다(측정). SOG, COG는 AIS 보고값이라 GNSS에서 나온 값이다(추정). 위조 행(유령 제외)의 46%가 SOG 0이라 정박선이 많다(측정)
- 선박 모델: 없음. 실제 AIS 선박 행을 그대로 씀(확인됨)
- 라이선스: 논문 CC BY 4.0, DataPort CC BY 4.0, GitHub 표시 없음(확인됨)

#### Sakkas maritime-ais-gnss 카드
- URL: [GitHub](https://github.com/ThemistoklisSakkas/maritime-ais-gnss), MIT(확인됨)
- 선박 운동: 수중 속력 u와 침로 ψ, 일정 선회율, 균일 조류를 더한 대지 속도(확인됨). 출처: [trajectory.py](https://github.com/ThemistoklisSakkas/maritime-ais-gnss/blob/HEAD/src/maritime/nav/trajectory.py)
- 공격: `jump`(magnitude_m), `drift`(rate_mps × 경과 시간), `jamming`. 측정값만 바꾸고 참값과 IMU는 그대로다. 공격 창은 start_s, duration_s로 정한다(확인됨). 출처: [attacks.py](https://github.com/ThemistoklisSakkas/maritime-ais-gnss/blob/HEAD/src/maritime/nav/attacks.py)
- 기본 시험: 20회, 공격 창 2400~3300 s(900 s), 드리프트 0.05, 0.1, 0.2, 0.3, 0.5, 1.0 m/s에서 끝 오프셋 45~900 m(확인됨). 출처: [b3_summary.json](https://github.com/ThemistoklisSakkas/maritime-ais-gnss/blob/HEAD/outputs/tables/b3_summary.json), [b3_drift_stealth.csv](https://github.com/ThemistoklisSakkas/maritime-ais-gnss/blob/HEAD/outputs/tables/b3_drift_stealth.csv)
- 자체 보고: 1시간 실행 250회, 20시간 오경보 0(전술급), 드리프트 탐지율 100%가 전술급 MEMS 0.3 m/s, 항법급 FOG 0.2 m/s부터다(확인됨: README)
- 한계(저자): "the attack model is an offset on position, not a receiver-level spoofer"(확인됨: README)
- 공개 파일: 데이터 형식 파일 26개가 요약표, `b5_sweeps.csv`, AIS 대시보드 parquet이고, 에포크별 위치 시계열 파일은 없다(확인됨: 저장소 트리)
- 확인 못함: GNSS 출력 주기, 자선 속력 기본값(설정 파일을 열지 않음)

#### Kurt 등 2026 카드
- 위 1절 참조. 라벨은 국면 경계(0~7분 정상, 7~9분 위조 성장, 9분~경고 유지, 경고 뒤)로 정의된다(확인됨). 조류 있음(확인됨). 원자료 비공개(확인됨)

### Inferences
- 추정: 팀 가설 "라벨이 붙은 공개 해상 위조 데이터가 없다"는 반례(MARSIM, GASP-MASS)에 무너진다. 고친 예: "선박별 1 s급 연속 위치 시계열에 표본 단위 위조 라벨과 m/s 단위 위조 속도가 붙은 공개 해상 데이터 파일은 찾지 못했다".
- 추정: GASP-MASS는 인용할 때 "AIS 행에 오프셋을 더한 표본 분류 자료이며 시계열 탐지 검증에는 쓸 수 없다"고 함께 적어야 한다. 같은 시각에 참값과 위조값이 함께 있어 시계열 탐지기에 넣으면 한 선박이 두 곳에 있게 된다(측정 근거).
- 추정: Sakkas 생성기는 팀 시뮬레이터와 같은 "합성" 등급이라 외부 검증이 아니라 교차 확인에만 쓸 수 있다. 다만 드리프트 0.3~1.0 m/s, 대수 속도계, 조류가 팀 설계와 겹쳐, 탐지 지연과 탐지율을 독립 구현끼리 비교하는 용도로는 이전 후보(CARLA)보다 맞다.
- 계산: 공개 문서에 수치가 나온 해상 시뮬레이터 위조 속도는 MARSIM 격자 최소 약 2.06 m/s(kn 단위라면, 이전 조사), Kurt와 Plymouth 램프 약 2.5 m/s다. 팀 범위 0.3~1.5 m/s를 덮는 공개 해상 자료는 생성기(Sakkas 0.05~1.0, pnt-integrity 0.5~2)뿐이다.

### Gaps

#### 남은 빈칸
- GASP-MASS 논문 본문(IEEE Xplore 본문이 비어 읽히지 않음)의 데이터 설명과 950점 기술은 검색 요약으로만 봤다.
- Sakkas 생성기의 GNSS 주기와 자선 속력 기본값은 설정 파일을 열지 않아 확인 못함.
- MARSIM shift speed 단위는 이번에도 풀지 못했다.
- 이전 조사 목록 중 VeReMi 계열, UAV Attack Dataset의 상태 변화는 다시 보지 않았다. UAV-GPS-Spoofing-Dataset은 2024-04-25 이후 push가 없고(확인됨: [API](https://api.github.com/repos/anthony-finn/UAV-GPS-Spoofing-Dataset)), CARLA 코드 저장소는 2026-10-27 이후 push가 없고(확인됨: [API](https://api.github.com/repos/hussain-azmat/carla-gnss-spoofing)), HiFi-NAV-38M은 2026-01-28 이후 수정이 없다(확인됨: [HF API](https://huggingface.co/api/datasets/davidfoss/hifi-nav-38m)). DUDE-IDS는 이름으로 검색해도 출처가 하나도 나오지 않았다(확인 못함).

#### 검색 범위 기록
- GitHub 저장소 검색(최근 갱신순, 질의당 12건) 중 결과가 있던 질의: `usv spoofing`, `usv gps spoofing`, `asv spoofing`, `boat gps spoofing`, `ship gnss spoofing`, `vessel gps spoofing`, `maritime gnss spoofing`, `nmea spoofing`, `nmea attack`, `bridge command attack`, `maritime cyber testbed`, `ship spoofing simulation`
- 같은 검색에서 0건이던 질의: `maritime spoofing dataset`, `ecdis attack`, `marine gnss attack`, `ais position spoofing synthetic`
- Kaggle 목록 API: `gps spoofing`(11), `gnss spoofing`(14), `maritime spoofing`(1), `ship spoofing`(0), `vessel spoofing`(1), `ais spoofing`(1), `usv spoofing`(0), `nmea spoofing`(0), `maritime cyber`(4, 무관), `nmea`(8, 무관)
- Hugging Face 데이터셋 API: `spoofing`, `spoof`, `gnss`, `maritime gps`(0), `vessel trajectory anomaly`(0), `ais anomaly`(4), `nmea`(2)
- Zenodo API(type=dataset, 질의당 20건): `spoofing vessel`, `spoofing ship`, `GNSS spoofing maritime`, `NMEA attack`, `NMEA intrusion`, `bridge simulator cyber`, `ECDIS attack`, `surface vehicle GNSS spoofing`, `ship digital twin cyber attack`, `maritime cyber testbed`. 불리언 괄호 질의는 오류로 결과가 없어 단순 질의로 바꿨다
- 웹 검색(테스트베드): NMEA 2000 IDS, 선교 시뮬레이터 Zenodo, Cyber-SHIP Lab, 풀미션 선교 시뮬레이터 위조, Land's End 시뮬레이터, K-Sim/NTPRO, 해상 디지털 트윈, milliAmpere, Yara/MUNIN/AUTOSHIP/Mayflower, DUDE-IDS
- 웹 검색(USV): USV ROS bag, JMSE USV 데이터 공개 문구, ArduPilot 보트 SITL, USV IMU 위조, WAM-V/VRX/BlueBoat/Heron
- 웹 검색(합성 자료): DataPort 해상 위조(사이트 한정), Mendeley 해상 위조, AIS 이상 벤치마크, 선박 INS 위조 코드와 데이터, Pohontu 2025
- 열지 못한 곳: Plymouth PEARL(403), DOAJ(403), IEEE Xplore 본문(빈 페이지), 본 대학 MARESEC 초록(404), GHAST 이슈(404), HF alerterra(게이트)
