# 위조 데이터 후보 독립 검증

접속일: 2026-11-02 (아래 모든 출처 공통).
대상 노트: `maritime_spoofing.md`, `gnss_benchmarks.md`, `nonmaritime_trajectories.md`.

표기: "확인됨"은 적어 둔 출처를 직접 열어 본 값이다. "확인 못함"은 열어 본 출처에 없거나 열지 못한 값이다. "추정"은 내 추론이다. 데이터 파일은 받지 않았고 로그인, 계정 생성, 약관 동의, 폼 제출, 데이터셋 코드 실행을 하지 않았다. 문서를 어떻게 읽었는지는 맨 끝 검색 기록에 적었다.

## 결론

- **해상 실측이면서 구간 라벨과 위치 시계열을 함께 갖춘 공개 데이터는 이번 검증에서도 찾지 못했다.** 세 노트의 큰 결론은 유지된다.
- 10개 후보 중 지금 바로 보조 검증에 쓸 수 있다고 확인된 것은 없다. 후보마다 라이선스, 라벨, 열 구성, 수신기 위치 중 하나 이상이 확인되지 않았다.
- 검증 표 78개 항목의 판정은 확인 37, 수정 22, 확인 못함 19다.
- 노트에서 고쳐야 할 큰 사항은 다섯 가지다.
  1. V2 AV-GPS는 "전환 시점 있음"이 아니다. 데이터셋 1, 2는 정상과 공격을 따로 모아 합친 것이고, 한 세션 안의 전환은 데이터셋 3(636행)뿐이다.
  2. U2 UAV Attack의 실비행 위조 로그는 재배포본 목록 기준 1개이고, "진짜" GPS도 신호 발생기로 만든 상하이 좌표다. 실제 위성 환경의 궤적이 아니다.
  3. U1의 ~250 Hz는 위경도 주기가 아니라 데이터 전체의 수집 속도다. preprocessed 링크는 비어 있다.
  4. SimulaMet의 2.3.17 드리프트 구간은 계획표 항목일 뿐이고, 공개 코드가 쓰는 시간 창 밖이다. 노드가 기록했는지 모른다. 그래서 "1순위" 근거가 약하다.
  5. Kaggle에서 위조 데이터를 못 찾았다는 세 노트의 기록은 일반 검색의 한계였다. 익명 목록 API로 여러 건이 나왔다.
- 새로 찾은 후보 중 쓸모가 큰 것은 둘이다.
  - **CARLA GNSS Spoofing Detection Benchmark**: 도로 시뮬레이션이지만 드리프트 0.2~0.8 m/s, 시간 단계별 라벨, 휠 속도가 한 데이터에 함께 있다. 팀 범위(0.3~1.5 m/s)와 겹치는 속도가 명시된 데이터로서 이 조합은 세 노트에 없었다.
  - **R2R 해양조사선 항법 자료**: 위조는 없지만 실제 선박의 GNSS, 자이로, 속력계가 함께 있다. 노트가 "어느 후보에도 없다"고 적은 실제 조류 효과를 볼 수 있는 후보다(추정).
- 어느 후보도 조류와 위조를 구분하는 팀의 핵심 문제를 실제 위조 데이터로 검증해 주지는 못한다.

## 후보 선정

세 노트가 각각 가장 쓸모 있다고 꼽은 순서를 합쳐 10개를 골랐다. 탐지기 보조 검증 후보 8개(SimulaMet, Sayyaf, VAARA, GNSSLogger, Renault Zoe, AV-GPS, UAV-GPS-Spoofing, UAV Attack)와 프로파일 참고 2개(요트 실험, Park 등 한국 연안 AIS)다.

뺀 것: TEXBAT(노트도 선택 과제로 둠, IQ 처리 비용이 큼), Jammertest 카탈로그(SimulaMet 검증 안에서 함께 읽음), maritime C16 maritime-pnt-integrity(개인 저장소이고 입력이 제외 목록의 NOAA), maritime C6 Raymaker(사건 위치 참고만).

선정한 10개 중 제외 목록과 겹치는 것은 없다. 겹침 점검 결과는 별도 절에 적었다.

## 검증 표

| 후보 | 항목 | 노트의 주장 | 원본에서 확인한 내용 | 판정 |
|---|---|---|---|---|
| SimulaMet gnss-nmea-jammertest25 (gnss C7) | 링크·접근 | 게이트 없음, CC BY 4.0, 262 MB, gps 약 133만 행 | 카드가 열린다. API에 `gated: false`, 태그 cc-by-4.0, 파일은 gps.csv, constellation.csv. [카드](https://huggingface.co/datasets/SimulaMet/gnss-nmea-jammertest25), [API](https://huggingface.co/api/datasets/SimulaMet/gnss-nmea-jammertest25) | 확인 |
| SimulaMet | 형태 | NMEA에서 만든 CSV, 시각·위경도·속력·침로 | 같은 열 확인. 열 `speed_knots`, `course`는 RMC/GGA에서 온 값이다. [카드](https://huggingface.co/datasets/SimulaMet/gnss-nmea-jammertest25) | 확인 |
| SimulaMet | 라벨 방식 | 파일 밖 일정 JSON으로 구간 부여, test_id 첫 숫자가 클래스 | `int(t["test_id"].split(".")[0])`로 라벨을 만든다. 0 정상, 1 재밍, 2 위조. [utils.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/utils.py), [const.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/const.py) | 확인 |
| SimulaMet | 라벨의 성격 | 언급 없음 | 일정은 계획값이다. 모든 항목의 status가 비어 있고 "Actual route not yet decided", "2.3.16 or 2.3.17" 같은 비고가 있다. 실제 수행 시각이라는 보장이 없다. [일정](https://raw.githubusercontent.com/simula/icl-gnss26/main/data/schedule/2025-09-17.json) | 수정 |
| SimulaMet | 시간대 | 일정 시각의 시간대를 먼저 확인해야 함 | 코드가 저장된 `ts`를 UTC로 보고 2시간을 더한 뒤 일정과 맞춘다. 카드의 "local node clock"은 노드 자체 시계라는 뜻으로 읽힌다(추정). [utils.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/utils.py) | 수정 |
| SimulaMet | 측정 간격 | 카드에 주기 없음, 코드는 1초 집계 | `agg_size="1S"`로 평균한다. 원 NMEA 주기는 없다. [preprocess.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/preprocess.py) | 확인 |
| SimulaMet | 기간 | 언급 없음 | 카드는 5일이라고 쓰지만 일정 파일은 9월 15~18일 4개뿐이다. 19일 파일은 404. 다섯째 날은 라벨 근거가 없다. [폴더](https://github.com/simula/icl-gnss26/tree/main/data/schedule) | 수정 |
| SimulaMet | 위조 유형 | 위치 점프 2.2.x, 드리프트 2.3.17, 속도 수치 없음 | 2.2.2, 2.2.5는 small position jump, 2.2.3은 position jump. 2.3.17은 "5 minutes static position, then gradual change in position and time". 속도 수치는 없다. [카탈로그](https://raw.githubusercontent.com/NPRA/jammertest-plan/main/testcatalog2025.json) | 확인 |
| SimulaMet | 드리프트 구간 실재 | C7의 2025-09-17 저녁 구간이 드리프트에 가장 가깝다(추정) | 일정은 Test Area 1, 19:00:01~22:00:00. 그러나 공개 코드의 시간 창은 11~18시라 이 구간을 쓰지 않는다. 노드가 그때 기록했는지는 파일을 열어야 안다. [const.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/const.py) | 확인 못함 |
| SimulaMet | 선박·이동 시나리오 | 카탈로그에 선박 시나리오 있음 | 2.3.14 Sailing은 4일치 일정 어디에도 없다. 이동 위조 2.6.x는 Test Area 3에 있는데 코드 설정은 Area 1, 2만 쓴다. 이 노드로 이동 위조를 볼 수 있다는 근거가 없다(추정). | 수정 |
| SimulaMet | 해상 여부 | 추정상 아님 | 카드는 안도야 섬의 세 시험장과 OpenWrt 노드만 적는다. 정지·차량 여부는 없다. | 확인 못함 |
| SimulaMet | 활용 | 보조 탐지기 검증 1순위 | 점프 구간(2.2.x)의 동작 확인 후보로만 남긴다. 드리프트 구간과 노드 위치가 확인되기 전에는 1순위 근거가 없다. 독립 속력·방위 입력도 없다. | 수정 |
| Sayyaf JammerTest 2024 (gnss C9) | 링크·접근 | Open, v3, 375.3 MB | 레코드가 열린다. v3, Open, 2025-07-15, Université Gustave Eiffel. [Zenodo](https://zenodo.org/records/15911589) | 확인 |
| Sayyaf | 라이선스 | GPL-3.0-or-later | 같은 값. 데이터에 GPL을 붙인 경우라 재배포 조건 검토는 필요하다(추정). [Zenodo](https://zenodo.org/records/15911589) | 확인 |
| Sayyaf | 라벨 | 폴더와 `scenario.json`, 내부 구간 표시는 확인 못함 | 공격 유형·수신기 상태·전력·대역 폴더 구조 확인. 시나리오 안의 시작·종료 표시는 README에 없다. [README](https://zenodo.org/records/15911589/files/README.md) | 확인 못함 |
| Sayyaf | 시계열·간격 | `nav_pvt.csv` 있음, 열·주기 확인 못함, 위경도는 추정 | README는 "Navigation position/velocity/time data"라고만 쓴다. 열과 주기는 없다. 인용 논문도 주기를 적지 않는다. | 확인 못함 |
| Sayyaf | 규모 | 위조 8개(이동 3, 정지 5), 세션 15, 219.5분, 이동 64분, 위조+재밍 4개 | 같은 값. 다만 README 안에서 미코닝이 "all dynamic"과 "이동 2, 정지 3"으로 어긋난다. [README](https://zenodo.org/records/15911589/files/README.md) | 확인 |
| Sayyaf | 세션 길이 | 평균 약 14.6분으로 팀 실행 시간을 덮음 | 14.6분은 정지까지 합친 평균이다. 이동은 5세션 64분이라 평균 12.8분(계산), 약 768초다. 팀 실행 시간(540~800초 이상)에 여유가 없고 세션별 길이는 모른다. | 수정 |
| Sayyaf | 수신기 | u-blox ZED-F9P | 인용 논문이 "survey-grade multi-band u-blox ZED-F9P recordings"라고 쓴다. 시나리오 2.1.1, 3.1.1을 사용. [Baweja](https://arxiv.org/pdf/2606.24210) | 확인 |
| Sayyaf | 위조 유형·크기 | 드리프트·점프 구분과 수치 확인 못함 | README에 없다. 2024년 2.1.1은 다른 후보의 메타데이터에 "Large position and time jump"로 나온다([VAARA](https://raw.githubusercontent.com/UniVaasaDigiEco/VAARA/main/Jammertest_metadata.md)). Scenario_ID가 같은 체계라면 점프다(추정). | 확인 못함 |
| Sayyaf | 해상 여부 | 아님 | README는 "Moving receiver"라고만 쓴다. 이동 플랫폼 종류가 없어 차량이라고도 단정 못 한다. 해상이라는 근거도 없다. | 확인 못함 |
| VAARA (gnss C10) | 링크·형태 | `.ubx.xz`, `.nmea`, `nmea.csv`, `.24o` | 파일 확인. 2024-09-11 폴더에는 `.pos`도 있다. [폴더 API](https://api.github.com/repos/UniVaasaDigiEco/VAARA/contents/2024-09-11/Morning_Motorcade/Test_1/mobile1) | 확인 |
| VAARA | 라이선스 | 표시 없음, 저자 확인 필요 | GitHub API의 license가 null이고 루트에 LICENSE 파일이 없다. README에도 없다. [API](https://api.github.com/repos/UniVaasaDigiEco/VAARA) | 확인 |
| VAARA | 라벨 | 메타데이터의 시험 ID, UTC·CET 시각, 메모 | 확인. 다만 "CET"로 적힌 값은 UTC+2다(같은 파일의 시각 차이로 계산). 폴더 이름은 `Test_1`, `Morning_Motorcade`라 시험 ID가 없어 시각으로만 맞춰야 한다. [메타데이터](https://raw.githubusercontent.com/UniVaasaDigiEco/VAARA/main/Jammertest_metadata.md) | 수정 |
| VAARA | 위조 수치 | 일부 의사거리 오차 9 ns/s 표기 | 빠진 수치가 있다. 2.4.12는 5~15분 구간에 의사거리 오차를 1800 m까지 늘리며 3 m/s, 시간 오차 9 ns/s, 누적 6 µs다. 정지 시험이고 문서는 시간 오차로 설명하므로 위치 드리프트 속도로 쓰면 안 된다(추정). [메타데이터](https://raw.githubusercontent.com/UniVaasaDigiEco/VAARA/main/Jammertest_metadata.md) | 수정 |
| VAARA | 이동 위조 구간 | 고정 위조 위치, 동적 위조 위치, 바다 위치 표시 시험 | 2.6.2 22분 18초, 2.6.3 "Sea Spoofing" 16분 14초, 2.6.1 20분. 주행 약 50 km/h(카탈로그 40 km/h와 다름). 첫 2.6.1은 앰프 고장으로 약 1분만 위조됐다. 2.6.3 시작 때 차량 위치는 이전 시험의 위조가 남아 있었다고 적혀 있어 구간 시각이 수신기 상태와 다를 수 있다. | 수정 |
| VAARA | 시계열·간격 | `nmea.csv` 있음, 열·주기 확인 못함 | 같은 상태. 파일을 열지 않았다. | 확인 못함 |
| VAARA | 해상 여부 | 아님, 차량 | 메타데이터의 주행, 차량, 도로 기록으로 차량 시험임을 확인. | 확인 |
| VAARA | 스마트폰 폴더 | mobile 폴더는 폰 기록(추정) | `gnss_log_*` 이름 확인. 폰 기종 문구는 저장소에 없다. | 확인 못함 |
| Renault Zoe 3대 (nonmaritime V1) | 링크·형태 | 페이지는 봇 차단, 공개 API로 메타데이터와 Readme 열람 | API 두 곳이 열린다. ROS bag과 SBF, `UbloxSpoofedCar1.mat`. 파일별 restricted는 false. [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0), [Readme](https://entrepot.recherche.data.gouv.fr/api/access/datafile/398515) | 확인 |
| Renault Zoe | 라벨 | 확인 못함 | Readme와 설명에 위조 시작·종료 시각이 없다. 설명은 "Spoofed position of CAR1 generated using Safran Skydel GNSS emulator"라고만 쓴다. | 확인 못함 |
| Renault Zoe | 시계열·간격 | `/m8t/fix` 약 1 Hz, CAN 속력 있음 | 501건 501초로 계산상 1 Hz. CAR1의 `/can/speed` 49,513건은 약 99 Hz(계산). CAR2, CAR3은 `/can/options*`만 있어 속력 포함 여부를 모른다. | 확인 |
| Renault Zoe | 위조 유형·크기 | 확인 못함 | ION 초록 전체에도 수치가 없다. Skydel SDX와 로봇화 차량만 언급한다. [ION](https://www.ion.org/publications/abstract.cfm?articleID=19678) | 확인 못함 |
| Renault Zoe | 라이선스·크기 | etalab 2.0, Blue 23.6, White 7.9, Grey 2.1 GB | 같은 값. 파일 크기 23,584 MB, 7,931 MB, 2,149 MB. | 확인 |
| Renault Zoe | 활용 | 보조 검증 1순위(조건부) | 위조 위치가 bag 안의 `/m8t/fix`인지 별도 .mat인지 모른다. 확인하려면 CAR1 기준 7.9 GB를 받고 ROS1 도구가 필요하다. 조건이 맞을 때만 가치가 있어 1순위보다 "먼저 판정할 후보"로 낮춘다. | 수정 |
| AV-GPS-Dataset (nonmaritime V2) | 링크·라이선스 | 공개, 라이선스 없음, CSV 합계 약 27 MB | CSV 4개 합계 27.4 MB(계산). API의 license가 null이고 LICENSE 파일이 없다. [README](https://github.com/mehrab-abrar/AV-GPS-Dataset), [API](https://api.github.com/repos/mehrab-abrar/AV-GPS-Dataset/contents) | 확인 |
| AV-GPS | 라벨 | `Data Type` 0·1, 행별 | README가 열을 확인해 준다. 논문은 정상 0, 공격 1이라고 쓴다. [README](https://github.com/mehrab-abrar/AV-GPS-Dataset) | 확인 |
| AV-GPS | 전환 시점 | 있음(행별) | 데이터셋 1, 2는 "separate sessions"로 모아 합쳤다. 한 세션 전환은 데이터셋 3뿐이고 636행이다. 공격 회차 앞 10초가 어떤 라벨인지는 모른다. [논문](https://arxiv.org/html/2405.08359v2) | 수정 |
| AV-GPS | 데이터셋 3 내부 | 언급 없음 | 논문 그림은 142초에 공격 시작, 표는 정상 241행이다. 1 Hz면 맞지 않아 파일을 열어야 확인된다. [논문](https://arxiv.org/html/2405.08359v2) | 확인 못함 |
| AV-GPS | 측정 간격 | ArduPilot 기본 1 Hz | 논문이 "Ardupilot's default data update rate of 1 Hz"라고 쓴다. | 확인 |
| AV-GPS | 위조 유형·크기 | 실제 RF, 라운드 300 s, cross-track 740 m 초과, 속도 80 m/s | 같은 값. GPS-SDR-SIM, HackRF, 신호 범위 3 m 미만, 공격 65회, 정상 180회. | 확인 |
| AV-GPS | 위조 중 차량 상태 | 언급 없음 | 공격 중 로버는 위성 고정을 모두 잃고 "remained stationary"였다. 그래서 위조 후 궤적은 움직이는 차량의 편차가 아니다. 점프 뒤 자세한 비교에는 쓰기 어렵다(추정). [논문](https://arxiv.org/html/2405.08359v2) | 수정 |
| AV-GPS | 해상 여부 | 아님, 지상 RC 트럭, 1 m/s | 표에 공칭 1 m/s. 장소는 애리조나 대학 캠퍼스와 공원. 해상 아님. | 확인 |
| AV-GPS | 활용 | 보조 검증(조건부) | 유지하되 범위를 좁힌다. 전환 검증은 636행, 정상 구간 오경보는 데이터셋 1, 2로 나눠 쓴다. 라이선스 문의가 먼저다. | 수정 |
| UAV-GPS-Spoofing-Dataset (nonmaritime U1) | 링크·라이선스 | 저장소 열림, 라이선스 없음 | API의 license가 null. 논문 칸은 "Paper reference goes here" 그대로다. [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset) | 확인 |
| U1 | 라벨 | `Attack Enabled` 시각별 | 같은 값. CSV 열 이름은 `Attack`이다. | 확인 |
| U1 | 측정 간격 | Latitude, Longitude, Velocity가 약 250 Hz | README는 데이터 전체를 "~250Hz"라고 쓴다. 위경도 열의 주기로 적은 문장이 아니다. GPS 센서 자체 주기는 확인 못함. raw는 시간 동기화가 안 되어 있다. | 수정 |
| U1 | 접근 | Google Drive 공유 링크 | raw 링크만 있고 preprocessed 링크는 `[here]()`로 비어 있다. 파일 이름은 `PX4_Simulation_Data.zip`이고 그 안에 Merged, Raw가 있다. 로그인 필요 여부는 페이지만으로 판단 못 했다. [Drive](https://drive.google.com/file/d/1jypbdKFP-4vN7HMwbnm4z4i-b0OhoPtS/view?usp=sharing) | 수정 |
| U1 | 위조 유형 | 서서히 밀기, 60~120 s 사이 시작 | 같은 문장 확인. "incrementally offsetting ... for each reported GPS step". | 확인 |
| U1 | 증분 크기 | 확인 못함 | README가 논문으로 미룬다. par.nsf.gov는 이번에도 연결 거부와 시간 초과다. | 확인 못함 |
| U1 | 참 위치 | raw에 groundtruth 있음 | `groundtruth.csv`, `raw_gps.csv` 확인. merged에는 없다. | 확인 |
| U1 | 규모 | 총 비행 수 확인 못함 | README는 비행 계획 3종, 계획마다 기준 1, 공격 2라고 쓴다. 그대로면 9회다(계산). 제3자 숫자와 맞지 않는 상태는 그대로다. | 확인 못함 |
| U1 | 해상 여부 | 아님, 쿼드콥터 시뮬레이션 | PX4-SITL Gazebo-Classic, 2023. 해상 아님. | 확인 |
| UAV Attack Dataset (nonmaritime U2) | 링크·접근 | "Open Access"와 "Subscription 필요"가 충돌 | 두 문장 모두 페이지에 있다. 파일 칸은 "LOGIN TO ACCESS DATASET FILES". 로그인하지 않아 어느 쪽인지 모른다. [DataPort](https://ieee-dataport.org/open-access/uav-attack-dataset) | 확인 못함 |
| U2 | 라이선스 | 명시 없음 | 페이지에 없다. 저자 저장소 MAVIDS의 README와 보이는 파일 목록에도 없다. Kaggle 재배포본의 MIT는 업로더 표시라 근거가 안 된다. [MAVIDS](https://github.com/jasonotu/MAVIDS) | 확인 |
| U2 | 실비행의 GPS 환경 | HackRF로 좌표 송출, 저자도 실비행 권장 | 빠진 사실이 있다. RF 차단 시설에서 Keysight 신호 발생기가 "true coordinates as a location in Shanghai"를 만들고, HackRF가 30.286502, 120.032669를 송출했다. 참 신호도 합성이다. [DataPort](https://ieee-dataport.org/open-access/uav-attack-dataset) | 수정 |
| U2 | 규모 | 총 683.88 MB, 비행 수 확인 못함 | 재배포본 파일 목록의 Live 폴더에 .ulg가 정상 1, 재밍 1, 위조 1개다. 위조 GPS CSV는 22 kB. 원본과 같은지는 확인 못함. [Kaggle 목록](https://www.kaggle.com/datasets/rogernickanaedevha/uavs-network-and-navigation-end-to-end-security-data) | 수정 |
| U2 | 시계열 | 필드 목록 확인 못함, ULOG에 위경도 있을 것(추정) | 재배포본에 `vehicle_gps_position_0.csv`, `vehicle_global_position_0.csv`가 있다. SITL에는 `..._groundtruth_0.csv`도 있다. 주기와 열은 파일을 열지 않아 모른다. | 확인 못함 |
| U2 | 위조 크기 | 점프형으로 보임(추정), 수치 없음 | 상하이 쪽 참 좌표의 정확한 값이 없어 계산 못 함. 항구·연안 규모의 점프 근거로는 쓸 수 없다(추정). | 확인 못함 |
| U2 | 해상 여부 | 아님, 항공 | Pixhawk 4, Holybro S500. 항공. | 확인 |
| U2 | 활용 | 보조 검증(조건부) | "참고 수준"으로 낮춘다. 실비행 위조 표본이 1개로 보이고 참 환경이 합성이며 라이선스가 없다. | 수정 |
| 요트 실험 Bhatti & Humphreys (maritime C1, gnss C20) | 위조 프로파일 | 0.5 m/s·0.03 m/s², 200 m부터 2 m/s·0.1 m/s², 700 m부터 평행 | 세 단계 수치가 그대로 있다. [PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) | 확인 |
| 요트 실험 | 해상 여부 | 65 m 요트, 지중해, 2013년 6월 | 같은 값. | 확인 |
| 요트 실험 | 속력 입력 | 약 15 kn | 측정값이 아니다. Doppler 속력계가 고장이라 스로틀 고정으로 15 kn을 가정했다. 팀의 추측항법 조건과 다른 점이라 인용 때 밝혀야 한다. | 수정 |
| 요트 실험 | 탐지 결과 | 1단계는 탐지되지 않음 | 정확히는 Ts=250 s, 한계 200 m 기준으로 위험 전에 탐지되지 않았다. 2단계는 한 위상을 빼고 위험 전에 탐지됐다. | 확인 |
| 요트 실험 | 1 m/s 기준 | 1 m/s를 넘으면 해류로 설명하기 어렵다 | 저자 문장은 1 m/s를 넘으면 물리적으로 불가능한 set·drift가 되고 Gauss-Markov 모델과 작은 제어 오차 가정을 깬다는 것이다. 의미는 맞다. | 확인 |
| 요트 실험 | 공개 여부 | 공개 안내 없음 | 위치와 방위를 파일로 기록했다는 문장뿐이다. 기록 간격, 크기, 라이선스는 없다. | 확인 못함 |
| Park 등 한국 연안 AIS (maritime C7) | 규모 | 약 9.66억 건, 37,460척, 위조 일치 48건, 424점, 134척, 재밍 일치 98건 | 같은 값. [PDF](https://arxiv.org/pdf/2603.11055) | 확인 |
| Park 등 | 대표 사건 | 2024-12-02 13:23~18:56, 반경 2.1 km, 3척 중 2척, 중앙값 197.3 m, 최대 210.8 m | 같은 값. 다만 이 값은 "largest single-step jumps"의 통계이고, 본문은 정상 궤적과 오프셋 궤적 사이를 반복 왕복했다고 쓴다. 한 번의 점프 프로파일이 아니다. | 수정 |
| Park 등 | 측정 간격 | 연속 보고 간격 약 1 s | 큰 점프가 일어난 보고 쌍의 간격이다. 전체 데이터의 간격이 아니다. | 수정 |
| Park 등 | 라벨 | 사건별 정답 없음 | 같은 내용. 정부 발표에 사건별 시각·위치가 없다고 저자가 쓴다. | 확인 |
| Park 등 | 공개 여부 | 데이터 공개 문구 없음 | 본문 검색에서 data availability 문구가 없다. 데이터는 KRISO 국가 AIS 아카이브. | 확인 |
| Park 등 | 게재 상태 | 학술지 게재 여부 확인 못함 | arXiv v2가 2026-08-13이고 journal reference 칸이 없다. [arXiv](https://arxiv.org/abs/2603.11055) | 확인 못함 |
| GNSSLogger traces (gnss C12) | 링크·라이선스 | 141.4 MB, CC BY 4.0, Open | 같은 값. Universitat Autònoma de Barcelona. [Zenodo](https://zenodo.org/records/14712684) | 확인 |
| GNSSLogger | 라벨 | 없음, 비행 폴더만 불확실 | "no known spoofers ... except perhaps in the FLIGHT folder" 확인. | 확인 |
| GNSSLogger | 형태 | NMEA, 원시 TXT, RINEX, KML, Ferry 포함 | 같은 값. Ferry와 Car 폴더에 sp3, rnx도 있다. | 확인 |
| GNSSLogger | 해상 세부 | 주기 확인 못함 | 페리 노선, 날짜, 폰 기종, NMEA 주기 모두 페이지와 README 요약에 없다. | 확인 못함 |
| GNSSLogger | 활용 | 위조 라벨은 없지만 오탐 기준선으로 유용(추정) | 폰 한 대의 GNSS뿐이라 독립 속력·방위가 없다. 오탐 기준선보다 GNSS 잡음 수준 참고에 가깝다. 아래 R2R, Pohang이 더 맞다(추정). | 수정 |

## 판단이 바뀐 순서

아래는 표를 근거로 한 내 판단이다(추정).

| 용도 | 후보 | 이유 | 먼저 할 일 |
|---|---|---|---|
| 실측 전환 탐지 | V2 데이터셋 3 | 한 세션 전환, 1 Hz, 위경도 | 저자에게 라이선스 문의, 행과 공격 시각 대조 |
| 실측 이동 위조 | Sayyaf 이동 5세션, VAARA 2.6.x | 차량·이동 수신기 위조 구간 | Sayyaf `nav_pvt.csv` 열 확인, VAARA 라이선스 문의 |
| 실측 점프 | SimulaMet 2.2.x | CC BY 4.0, 읽기 쉬움 | 노드 위치와 시험 시각 기록 확인 |
| 조건부 | Renault Zoe | 독립 CAN 속력, 평균 7.4 m/s | .mat의 내용과 위조 구간 판정 |
| 합성 교차 확인 | CARLA 벤치마크, U1 | 드리프트와 라벨이 분명함 | 실증 근거가 아니라고 밝히고 사용 |
| 프로파일 참고 | 요트, Park | 0.5 m/s, 약 200 m 왕복 | 표의 단서를 함께 인용 |

## 제외 목록과 겹침 점검

- 선정한 10개는 제외 목록과 겹치지 않는다.
- `maritime_spoofing.md` C15는 MARSIM 파생본이다. 별도 레코드지만 내용 기반은 제외 목록의 MARSIM이다.
- 같은 노트 C16은 입력이 제외 목록의 NOAA다.
- 같은 노트 4절의 Spravil(MARSIM), Winkel(SeaSpoofFinder)은 제외 목록 항목을 표에 다시 적은 것이다. Agrebi(GASP-MASS)는 노션의 DataPort 항목과 같을 가능성이 높다(노트도 추정으로 적음).
- 노션의 DataPort 항목은 이름이 없다. gnss C8, nonmaritime U2·U4·V7도 DataPort에 있으나 노션의 "칼럼 구성" 설명과 맞지 않아 다른 데이터로 본다(추정).
- Kaggle 신규 검색의 `reem214/gnss-dataset`류는 gnss C13의 Part III 재배포이고, `dhaks13`, `parambratasinha`는 Aissou 데이터 재배포다. 새 후보로 치지 않았다.

## 완전성 검토

노트가 다루지 않은 방향 다섯 가지를 시도했다. 아래 새 후보는 모두 제외 목록에 없다. SatGrid와 Multi-Constellation은 nonmaritime 노트가 제목만 보고 넘긴 항목이고, 나머지 7개는 조사 노트 6개 어디에도 이름이 없다.

| 방향 | 왜 빠졌나 | 결과 |
|---|---|---|
| 1. 실제 선박·무인선의 정상 항법 로그 | 노트는 위조 표기가 있는 자료만 찾음 | 찾음. R2R, Pohang 등 |
| 2. 실선 위조 실험의 1차 자료 | 노트는 UT Austin, Stanford, DLR 위주 | 새 공개 데이터 없음 |
| 3. 저장소 자체 검색 | 노트가 Kaggle, figshare, Mendeley, Dryad 직접 검색을 안 했다고 적음 | 찾음. CARLA 벤치마크 |
| 4. 중국어권 출처 | 노트의 공백으로 명시됨 | 일부 찾음. 전부 IQ, 해상 아님 |
| 5. 한국어권 출처 | 노트의 공백으로 명시됨 | 없음. 사건 보도만 |

### 새 후보

| 후보 | 제공처 | 형태 | 라벨 | 시계열·간격 | 위조 유형·크기 | 해상 여부 | 크기 | 라이선스 | 접근 | 활용 |
|---|---|---|---|---|---|---|---|---|---|---|
| [CARLA GNSS Spoofing Detection Benchmark](https://www.kaggle.com/datasets/hussainazmat/carla-gnss-spoofing-benchmark) | Azmat Hussain, 2026-10-27 v1.1 | 위치 궤적 + IMU·휠·LiDAR 오도메트리, parquet | 시간 단계별 `attacked`, 주입 편차도 있음 | lat/lon 10 Hz, IMU 100 Hz, 휠 50 Hz. 세션 평균 약 9.5분(540분÷57, 계산) | 6종. 끌기 0.2~0.8 m/s, 최대 3~25 m. 점프 2~12 m. 길이 8~40 s. 패키지의 `code/attacks.py`, `code/docs/threat_model.md`에서 확인 | **아니다. 도로 시뮬레이션** | 1.4~1.7 GB(목록과 상세 값이 다름) | 데이터 CC BY 4.0, 코드 [MIT](https://github.com/hussain-azmat/carla-gnss-spoofing) | Kaggle 공개. 내려받기에 계정이 필요한지는 데이터 파일로 시험하지 않음 | **프로파일 참고, 합성 교차 확인.** 공격이 8~40 s로 팀 실행보다 훨씬 짧고 최대 편차 25 m로 작다. 사후 주입이라 실증 근거가 아니다. 논문은 아직 링크 없음 |
| [R2R 해양조사선 항법](https://www.rvdata.us/search/cruise/EN547) (예: EN547) | Rolling Deck to Repository, 조사선 50척, 항차 10,317건(사이트 표시) | 수신기 원자료 + 가공 궤적 GeoCSV | 없음. 위조 없음 | `bestres`는 기록 간격, "usually 1Hz". 시각, 위경도, 품질, 대지 속력·침로. [처리 설명](https://service.rvdata.us/docs/product/r2rnav/R2R_Navigation_DataProcessing_Description.pdf) | 해당 없음 | **해상 실측.** 자이로와 속력계(EN547은 Sperry MK-37, EDO MRQ-4015D)가 별도 파일 | EN547 항법 30 MB, 자이로 40 MB, 속력계 14 MB | 확인 못함. 페이지는 "Products generated by R2R should be used for evaluation only"라고 씀 | 공개 내려받기 링크 표시. 시험하지 않음 | **정상 구간 오탐 기준선(추정).** 실제 조류가 든 GPS−추측항법 차이를 볼 수 있다. 자이로·속력계 파일 형식은 장비별이고 확인 못함 |
| [Pohang Canal Dataset](https://sites.google.com/view/pohang-canal-dataset) | KAIST MORIN, IJRR 2023 | 텍스트 항법 파일 + 영상, LiDAR, 레이더 | 없음. 위조 없음 | GPS 5 Hz, AHRS 100 Hz. 시퀀스 6개, 경로 7.5 km. [논문](https://ar5iv.labs.arxiv.org/html/2303.05555) | 해당 없음 | **해상 실측.** 7.9 m 소형선, 5~10 kn. 한국 포항 | 전체 확인 못함, 샘플 약 3 GB | CC BY-NC 4.0 | 폼 제출 후 URL 또는 AWS CLI. 폼은 내지 않음 | **정상 구간 오탐 기준선(추정).** 속도대가 팀과 가깝다. 독립 속력계가 없고, 사이트가 2023-11-30에 AHRS 시각 문제를 공지했으며 해결 여부는 확인 못함. pohang00, 02는 RTK 없음 |
| [CCGS Amundsen NAV](https://doi.org/10.5884/12447) | Canadian Cryospheric Information Network | 위경도, 방위, 자세, track, speed, GPS 출처 | 없음. 위조 없음 | 초 단위 + 15분. 2003~2017 | 해당 없음 | **해상 실측.** 북극 쇄빙 연구선 | 확인 못함 | DataCite rights "Public" | 확인 못함. polardata.ca 미열람 | **참고.** POS-MV 융합값이라 방위·속력이 위치와 독립인지 불명(추정) |
| [Shipborne Heave Measurement](https://data.mendeley.com/datasets/wv5bwx694m/1) | Shandong Univ. of Science and Technology, 2026-07-08 | RINEX 4안테나, 기지국, IMU | 없음. 위조 없음 | 주기 페이지에 없음 | 해당 없음 | **해상 실측.** 선박 제원 없음 | 확인 못함 | CC BY 4.0 | Mendeley 공개 | **낮음.** 위치를 직접 계산해야 한다 |
| [RIB MITO 31 Sea-Trial](https://data.mendeley.com/datasets/pz37h8vtjt) | FORCE Technology, TalTech, Naples Federico II | 원시 IMU/GNSS, NMEA2000, 처리 시계열 | 없음. 위조 없음 | 주기·길이 페이지에 없음 | 해당 없음 | **해상 실측.** 고속 활주정 | 확인 못함 | CC BY 4.0 | Mendeley 공개 | **낮음.** 고속 활주정이라 운동이 다르다. 정지 표류 기록은 참고 가능(추정) |
| [Multi-Constellation GNSS Spoofing](https://www.scidb.cn/en/detail?dataSetId=86d8dd5f6b5348cd928c65d25898a845) | Chen, Mou, ScienceDB, 2026-08-03 | IQ 원시 신호 | 시나리오 7종 + 맑은 채널 | 위치 시계열 없음. 62.5 MHz | 동기·결합 위치 위조, 시간 위조, 미코닝. 수치 없음 | 표시 없음. 해상 근거 없음 | 530.86 GB, 파일 17개 | CC BY 4.0 | 공개 | **사용 불가에 가깝다.** 용량과 처리 비용이 크다 |
| [SatGrid](https://data.lib.vt.edu/articles/dataset/SatGrid_Dataset_realtime_genuine_and_spoofing_traces_of_GPS_signals_collected_at_different_geographical_locations_times_and_environmental_conditions/14099450) | Virginia Tech, 2021 | 형식 확인 못함. README에 USRP 언급 | 정상·위조 트레이스(제목 기준) | 위치 언급 없음 | 위성 지문 연구용. 수치 없음 | 표시 없음 | 압축 파일 9개, 각 0.4~15 GB | CC BY 3.0 US | 공개 | **사용 불가.** 위치 궤적 근거 없음 |
| [Vessel Waypoint Routes](https://www.kaggle.com/datasets/andpereira/vessel-waypoint-routes-1min-sail-simulation) | André Pereira | 합성 항로 CSV | 위조 라벨 설명 없음 | 5분 | 없음. 용도로 "synthetic GNSS jamming/spoofing baselines"만 언급 | 합성 해상 | 223 MB | MIT | Kaggle 공개 | **사용 불가.** 간격이 길고 잡음과 조류가 없다고 명시 |

### 방향별 결과

**1. 실제 선박·무인선 정상 로그.** 노트의 추정 "어떤 후보에도 독립 속도·방위 입력이 없다"와 "조류는 어느 후보에도 없다"는 위조 데이터 범위에서만 맞다. 위조 없는 선박 기록까지 넓히면 R2R이 두 조건을 다 갖춘다(추정, 파일 미확인). 탐지기의 오경보를 실제 바다에서 보는 용도이고, 위조 검증은 아니다.

USVInland는 [arXiv](https://arxiv.org/abs/2103.05383)로 GPS·IMU와 26 km 이상 궤적을 확인했다. 사이트 안내 페이지가 301로 이동해 접근 조건과 주기는 확인 못함. 내수로 자료다.

NTNU의 Gunnerus, milliAmpere 항법 공개 자료는 찾지 못했다.

**2. 실선 위조 실험.** 공개 데이터는 없었다.
- TUMSAT Kobayashi·Kubo 슬라이드: 선상 실험은 "planned to conduct on ship but impossible by COVID19"였고, 재방사 위조는 육상에서 90초 뒤 150초, 5 Hz로 했다. 선상 6시간 항해는 위조 없는 가용성 평가다. 공개 문구 없음. [PDF](https://www.denshi.e.kaiyodai.ac.jp/wp-content/uploads/pdf/content/ION2020_kobayashi.pdf)
- 같은 그룹의 50 m 훈련선 Shiojimaru 자료: GNSS 5 Hz, IMU 100 Hz, DVL 1 Hz. 위조 없음. "not publicly available"이며 교신 저자에게 요청 가능하다. 실제 선박의 독립 속력 자료를 얻는 문의 경로다. [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC7913909)
- Androjna 등 2021: MDPI 403으로 본문을 못 열었다. 검색 요약상 엘바 인근 사건 분석이고 실험이 아니다. 필드 판정 없음.
- Swaszek 등 2014: 검색 요약상 선박 자이로를 쓰지만 시뮬레이터 자료다. 원문 미열람.

**3. 저장소 자체 검색.** CARLA 벤치마크가 나왔다. maritime C16도 0.5, 1, 2 m/s 드리프트를 쓰지만 노트 기준 시나리오 단위 라벨이고 이번에 검증하지 않았다. Kaggle의 라이선스 표시는 믿기 어렵다. 같은 2.4 GB Part III 재배포본이 계정마다 Apache 2.0, CC0, CC BY-SA, CC BY-NC-SA, Unknown으로 다르게 붙어 있다. 원 출처의 라이선스를 따라야 한다.

`diixueni/gps-spoofing-dataset`은 설명이 없고 앞쪽 파일이 `normal_*`뿐이라 위조 파일과 출처를 확인 못했다. `josephigot` RINEX는 CDDIS 고정국의 정상 자료라 위조가 없다.

**4. 중국어권.** ScienceDB에서 IQ 자료 하나를 확인했다. 같은 페이지 추천 목록의 GPS-SpoofIQ는 제목만 보였고 레코드를 찾지 못했다. 중국어 웹 검색은 실선 공개 데이터 없이 MARSIM만 돌려줬다. CNKI는 접속하지 않았다.

**5. 한국어권.** 실해역 위조 실험 논문이나 공개 데이터를 찾지 못했다. 나온 것은 2024년 서해 GPS 교란 보도, 무인기 위조 연구, SDR 분석이다. RISS는 응답했으나 첫 묶음에서 읽은 제목이 1건이고, KCI와 KoreaScience는 결과가 스크립트로 그려져 목록을 읽지 못했다. 그래서 "없다"가 아니라 "이 범위에서 못 찾았다"이다. 팀이 직접 찾는다면 한국항해항만학회지와 KRISO 저자 논문부터 보는 편이 낫다(추정).

## 기존 후보 보충

- **노션 대조.** 데이터 절을 직접 읽었다. 표의 DMA, NOAA, DTU, 근접 사건, MARSIM, DataPort와 해수부 15084033, MaSTr1325, 근거의 SeaSpoofFinder는 모두 과제의 제외 목록에 있다. Kystverket, Piraeus, 15129186은 노션에 없고 과제 목록에만 있다. 노트끼리 "노션을 못 읽음"과 "읽음"이 갈렸는데, 공개 읽기 경로로 전체 93개 블록을 읽어 해소했다.
- **MARSIM 레코드 번호.** 노트마다 번호가 다르다. [8202936](https://zenodo.org/records/8202936)은 v2 DOI이고, 파생 레코드 [22133265](https://zenodo.org/records/22133265)는 8202802를 참조한다. maritime 노트의 C15 링크는 글자가 22133265인데 주소가 22133264다. 인용할 때 22133265로 통일하는 편이 안전하다. 22133264는 열어 보지 않았다.
- 그 밖의 제외 목록 항목은 새로 보탤 사실을 찾지 못했다.

## 검색 기록

**노션**
- 내장 브라우저로 페이지를 열었으나 패널이 표시되지 않아 제목만 렌더링됐다. 6초 대기 뒤에도 블록 1개였다.
- 같은 페이지가 쓰는 공개 읽기 경로 `loadCachedPageChunk`로 93개 블록을 받아 데이터 절을 읽었다. 내용을 바꾸는 요청이 아니고 로그인도 없었다. 탭은 모두 닫았다.

**후보 원본** (요약 도구가 아니라 원문으로 대조한 것)
- HF 카드 원문과 API, simula/icl-gnss26의 README, const.py, preprocess.py, utils.py, 일정 JSON 4개. 19일 일정은 404.
- NPRA testcatalog2025.json.
- Zenodo 15911589 페이지와 README.
- VAARA README, Jammertest_metadata.md, GitHub API 폴더 목록 일부(2024-09-10/Test_1, 2024-09-11, 2024-09-12).
- data.gouv API 메타데이터와 Readme, ION 초록.
- AV-GPS README, GPS-IDS 논문 HTML v2.
- U1 README, Drive 파일 페이지.
- DataPort UAV Attack 페이지, MAVIDS README, Kaggle 재배포본 파일 목록 5쪽 830개.
- yacht.pdf, arXiv 2603.11055 PDF, arXiv 2606.24210 PDF.
- Zenodo 14712684 페이지와 README 요약.

**웹 검색어와 결과**
- `"GNSS Jamming and Spoofing Detection Using NMEA Data" Mekrache Evang ICL-GNSS 2026`: 논문 못 찾음
- `"Detecting Stealthy GPS Spoofing Attack Against UAVs Using Onboard Sensors" Finn INFOCOM workshops 2024`: 서지 확인, 본문 없음
- `Finn Jia Li Yuan stealthy GPS spoofing UAV PX4 SITL ... increment ...`: 증분 수치 없음. 샘플 수 187,388은 검색 요약에만 있어 쓰지 않음
- `El Mawas Cappelle ... Renault Zoe Skydel spoofed position offset experiment`: b2find 사본, 오프셋 없음
- `Medina Lohan GNSSLogger multi-modal traces dataset ferry ...`: 같은 레코드, 노선 없음
- `Whelan Sangarapillai ... "Novelty-based Intrusion Detection ..."`: 논문 못 찾음, MAVIDS 학위논문 단서. 학위논문 본문은 열지 않음
- `Sayyaf Ortiz Renaudin GNSS jamming spoofing meaconing Jammertest 2024 ...`: 데이터 설명 논문 못 찾음
- `VAARA University of Vaasa Jammertest 2024 dataset paper ...`: PLANS 2025 Yliaho 논문 단서, 본문 막힘
- `multimodal maritime dataset GPS IMU AHRS unmanned surface vehicle ...`: Pohang, USVInland, MODD2, MULTIAQUA. MODD2와 MULTIAQUA는 열지 않음
- `open dataset ship onboard navigation sensor logs GNSS gyrocompass speed log ...`: R2R, Amundsen. Gunnerus, milliAmpere 항법 자료 없음
- `R2R Rolling Deck to Repository navigation standard product 1 Hz ...`: 슬라이드와 NCEI 목록
- `Androjna "AIS Data Vulnerability Indicated by a Spoofing Case-Study" ...`: 서지와 요약
- `GNSS spoofing field experiment on ship training vessel sea trial ... Kubo`: Kobayashi 슬라이드, Shiojimaru 논문
- `GNSS spoofing detection ship inertial navigation sea trial data ... Dalian Maritime University ...`: 기존 항목 반복, 대련해사대 자료 못 찾음
- `북한 GPS 교란 서해 선박 위치 이탈 데이터 해양수산부 AIS 스푸핑 논문 실해역 시험 기만 신호`: 보도뿐
- `site:koreascience.kr GNSS 기만 신호 선박 실해역 실험 해상 스푸핑 위치 오차`: 무인기·SDR 논문뿐
- `船舶 GNSS 欺骗 实船 试验 数据集 AIS 轨迹 公开 欺骗检测 惯导 海上试验`: MARSIM, 사건 보고. 실선 공개 데이터 없음. 한 번만 시도
- `"CARLA" GNSS spoofing detection benchmark wheel odometry KISS-ICP ...`: 해당 논문 못 찾음. README도 프리프린트 링크를 "to be added"로 둠
- `GPS spoofing unmanned surface vehicle ArduPilot Rover boat simulation Gazebo VRX ...`: 무인선 공개 자료 없음
- `"Shipborne Heave Measurement Dataset" ...`: Mendeley 레코드
- `"GPS-SpoofIQ" ...`: 레코드 못 찾음

**저장소 직접 검색** (로그인 없음)
- Kaggle 익명 목록 API: `gps spoofing` 11건, `gnss spoofing` 14건, `ais spoofing` 1건, `vessel spoofing` 1건. 후보로 보이는 8건의 상세와 파일 목록을 읽었다.
- Mendeley API: `search=`는 검색어를 무시해 전체 159,461건을 돌려줬고, 웹 화면도 같았다. `query=`로 바꾸자 작동했다. `GNSS spoofing vessel` 387건, `GPS spoofing maritime` 464건, `GPS spoofing ship` 484건, `shipborne GNSS IMU` 166건, `vessel GNSS spoofing trajectory` 866건. 질의당 상위 10건만 받았고 그 뒤는 보지 않았다.
- figshare API: `GNSS spoofing vessel` 0, `GPS spoofing maritime` 0, `GPS spoofing dataset` 2, `GNSS spoofing dataset` 0.
- Dryad API: `GNSS spoofing`, `GPS spoofing`, `AIS spoofing` 모두 0.
- OpenAIRE API: `GNSS spoofing vessel` 1(MARSIM), `GPS spoofing ship` 0, `GNSS spoofing maritime` 1(MARSIM), `AIS GNSS interference` 0.
- b2find API: 세 질의 모두 0. V1이 b2find에 있는데도 0이라 내 질의 방식이 틀렸을 수 있다. 결과를 "없음"으로 치지 않는다.
- data.gov API: 404. OSF 검색 API: 404. 다른 경로는 시도하지 않았다.

**열지 못했거나 막힌 곳**
- par.nsf.gov(U1 논문): WebFetch 연결 거부, curl 40초 시간 초과. 여기서 멈춤. bohrium 사본은 방화벽 토큰만 보임
- DataPort 파일과 Zenodo 파일 내용: 로그인이 필요하거나 데이터 파일이라 열지 않음
- Zenodo README.txt(14712684): curl은 트래픽 제한 403, WebFetch 요약만 읽음
- data.lib.vt.edu(SatGrid): 403. figshare API로 대체
- osuva.uwasa.fi(VAARA 논문): 봇 확인 화면. 통과를 시도하지 않음
- MDPI(Androjna): 403
- NCEI accession 0210075: 503
- openpolar.no: 인증서 오류. DataCite API로 대체, polardata.ca는 열지 않음
- orca-tech.cn USVInland 안내: 301 뒤 내용을 읽지 않음
- rvdata.us 정책 페이지: 열렸으나 라이선스 문구를 찾지 못함
- KCI, KoreaScience: 응답은 왔으나 결과 목록을 읽지 못함. DBpia는 시도하지 않음
- CNKI: 시도하지 않음

**문서로 읽은 파일** (데이터 파일 아님, 임시 폴더에만 저장)
- 논문·슬라이드 PDF, README, 시험 계획 JSON, 공개 코드 텍스트, SatGrid README.rtf, R2R 처리 설명 PDF.
- CARLA 벤치마크의 README.md, `code/attacks.py`, `code/docs/threat_model.md`는 Kaggle 내려받기 경로로 익명으로 개별 파일만 받았다. 코드는 읽기만 했고 실행하지 않았다.
- Kaggle과 GitHub의 목록 API는 파일 이름과 크기만 읽었다.

**멈춘 지점**
- 후보 10개는 데이터 파일을 열지 않고 확인할 수 있는 데까지 봤다. 남은 "확인 못함"의 대부분은 파일을 열거나 저자에게 물어야 풀린다.
- NAVIGATION, Ocean Engineering, IEEE T-ITS, ION GNSS+ 목차는 이번에도 훑지 못했다. Google Dataset Search는 시도하지 않았다.
- 빠진 것이 없다는 보장은 아니다.
