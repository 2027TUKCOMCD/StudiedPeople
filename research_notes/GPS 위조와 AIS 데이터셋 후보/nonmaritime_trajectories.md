# 해양 밖 영역의 GPS 위조 라벨 궤적 데이터

접근일: 2026-11-02. 대상: UAV, 도로 차량, 항공기에서 위치 조작 라벨이 붙은 궤적. 쓰임: 잔차 기반 탐지기의 보조 검증.

표기: **확인됨**은 1차 출처(데이터셋 페이지, 저장소 README, 데이터 설명서, 논문)를 열어 본 항목으로 링크를 붙였다. **확인 못함**은 찾지 못했거나 열지 못한 항목이다. **추정**은 내 판단이며 근거를 함께 적었다. 제3자 저장소나 검색 요약에서만 본 내용은 그렇게 따로 적었다.

요약: 해양 데이터는 하나도 없다. 실측이면서 구간 라벨, 1 Hz 안팎의 궤적, 드리프트 속도 명시, 라이선스 명시를 모두 갖춘 후보도 없다. 그래도 조건부로 쓸 만한 후보는 네 개다. V1 Renault Zoe 데이터는 평균 속력과 길이, 수신 주기가 우리 시뮬레이터와 가장 가깝지만 라벨이 있는지 아직 모른다. V2 AV-GPS-Dataset은 실측에 행별 라벨이 있지만 라이선스가 없다. U1 UAV-GPS-Spoofing-Dataset은 유일하게 분명한 서서히 밀기지만 시뮬레이션이고 라이선스가 없다. U2 UAV Attack Dataset은 실제 비행이지만 접근 조건이 페이지 안에서 서로 다르다. ADS-B 쪽에서는 시각별 라벨이 붙은 공개 궤적을 찾지 못했다.

## 1. PX4·ArduPilot 비행 로그 중 GPS 위조 라벨과 오프셋이 적힌 데이터셋은 무엇인가

### Takeaway
위조 구간 라벨이 있는 공개 UAV 로그는 U1(시뮬레이션, 서서히 밀기)과 U2(실비행 포함, 비행 단위 구분)이고, HiFi-NAV-38M(U3)은 합성이다. 셋 다 페이지에 위조 속도나 오프셋 수치가 없고, U1의 수치는 논문에 있다고 하나 논문을 열지 못했다.

### Cited Findings

#### U1. UAV-GPS-Spoofing-Dataset
- 이름·링크: [GitHub 저장소](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset)
- 제공자: 저장소 소유자 anthony-finn. README에는 논문 제목만 있고 서지 칸은 자리표시자다 — [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset). IEEE INFOCOM 2024 Workshops 논문이라는 표기는 제3자 메모에서만 봤다 — [Femad-6 메모](https://raw.githubusercontent.com/Femad-6/uav-gps-spoofing-detector/main/docs/dataset-notes.md).
- 데이터 형태: 위치 궤적과 센서 시계열. PX4-SITL Gazebo-Classic 쿼드콥터 시뮬레이션이고 raw, merged, preprocessed 세 가지다. raw에는 실제 위치(groundtruth)와 위조 전 GPS가 들어 있다 — 확인됨 [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset).
- 정상·위조 라벨: `Attack Enabled` 0/1이 시각별로 있다 — 확인됨 [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset). 이 플래그는 스크립트 스위치라 실제 편차가 시작되는 순간과 다를 수 있다는 제3자 지적이 있다 — [Femad-6 보고서](https://raw.githubusercontent.com/Femad-6/uav-gps-spoofing-detector/main/report/report.md).
- 시계열·측정 간격: Latitude, Longitude, Velocity가 약 250 Hz다 — 확인됨 [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset). merged의 시각 열 `time_usec`은 제3자 메모 기준이다 — [Femad-6 메모](https://raw.githubusercontent.com/Femad-6/uav-gps-spoofing-detector/main/docs/dataset-notes.md).
- 위조 유형: 서서히 밀기. GPS 스텝마다 일정량씩 오프셋을 더하고 공격은 비행 시작 후 60~120 s 사이 임의 시점에 시작한다 — 확인됨 [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset). 증분 크기는 확인 못함(README가 논문으로 미루고 논문을 열지 못했다).
- 해양 여부: 아니다. 항공(쿼드콥터) 시뮬레이션이다.
- 크기: 1차 출처에 없다. 제3자 저장소가 2.58 GB, merged 로그 360개라고 적었다 — [Femad-6 README](https://github.com/Femad-6/uav-gps-spoofing-detector). README는 비행 계획마다 기준 비행 1개와 공격 비행 2개라고 적어 규모가 맞지 않는다. 제3자 안에서도 경로·조건별 60개와 공격 포함 216개로 갈린다. 총 비행 수는 확인 못함.
- 라이선스: 명시 없음 — 확인됨 (GitHub 저장소 메타데이터에 license 없음).
- 접근 조건: Google Drive 공유 링크 — 확인됨 [README](https://github.com/anthony-finn/UAV-GPS-Spoofing-Dataset). 로그인 필요 여부는 확인 못함.
- 활용: **보조 탐지기 검증(조건부)**. 서서히 밀기가 분명한 유일한 후보이고 전환 시점이 궤적 안에 있다. 조건은 라이선스 문의와 증분 크기 확인이다.

#### U2. UAV Attack Dataset (Whelan 외)
- 이름·링크: [IEEE DataPort](https://ieee-dataport.org/open-access/uav-attack-dataset), DOI 10.21227/00dg-0d12. DataCite에서는 같은 DOI의 제목이 "HITL UAV DoS GPS Spoofing Attacks (MAVLink)"이고, [해당 주소](https://ieee-dataport.org/open-access/hitl-uav-dos-gps-spoofing-attacks-mavlink)를 열면 같은 UAV Attack Dataset 내용이 나온다. 한 항목으로 본다.
- 제공자: Whelan, Sangarapillai, Minawi, Almehmadi, El-Khatib — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset).
- 데이터 형태: PX4 ULOG와 ulog2csv로 바꾼 CSV. 시뮬레이션(SITL·HITL)과 실비행이 섞여 있다. 실비행은 PX4 v1.11.3, Pixhawk 4, Holybro S500이다 — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset).
- 정상·위조 라벨: 세트마다 정상 비행 1개와 공격 비행 1개로 구분된다 — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset). 시각별 라벨 열은 확인 못함.
- 시계열·측정 간격: 필드 목록이 페이지에 없어 확인 못함. ULOG이므로 GPS 위경도가 있을 것이다(추정).
- 위조 유형: 실비행은 HackRF와 GPS-SDR-SIM으로 좌표 30.286502, 120.032669를 송출했다. 시뮬레이션은 Gazebo 훅으로 거짓 GPS를 넣었다 — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset). 고정 좌표 송출이라 점프형으로 보인다(추정). 오프셋과 드리프트 속도는 페이지에 없다.
- 해양 여부: 아니다. 항공(쿼드콥터, 비행기 기체도 시뮬레이션에 포함). 실비행은 RF 차단 연구 시설에서 했다 — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset).
- 크기: UAVAttackData.zip 683.88 MB — 확인됨 [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset).
- 라이선스: 페이지에 명시 없음.
- 접근 조건: 페이지 안에서 충돌한다. "Open Access, 로그인 사용자 누구나"와 "IEEE DataPort Subscription 필요"가 함께 있다 — [페이지](https://ieee-dataport.org/open-access/uav-attack-dataset). 로그인하지 않아 어느 쪽이 맞는지 확인 못함. 팀 문서에 학교 구독 지원이 없다고 되어 있으므로 무료 계정으로 받히는지가 관건이다.
- 활용: **보조 탐지기 검증(조건부)**. 실제 SDR 위조가 들어간 몇 안 되는 궤적이다. 저자들도 시뮬레이션보다 실비행 데이터를 권한다.

#### U3. HiFi-NAV-38M
- 이름·링크: [Hugging Face](https://huggingface.co/datasets/davidfoss/hifi-nav-38m). 제공자: davidfoss(개인 공개).
- 데이터 형태: 저자 자체 엔진으로 만든 합성 UAV IMU·GPS 시계열, JSONL.gz — 확인됨 [데이터 카드](https://huggingface.co/datasets/davidfoss/hifi-nav-38m).
- 라벨: 샘플별 `threat_active`, `threat_type`. 전체 2,549개 시나리오 중 spoofing 495개, drfm 259개 — 확인됨 [데이터 카드](https://huggingface.co/datasets/davidfoss/hifi-nav-38m).
- 시계열·측정 간격: GPS 10 Hz, IMU 100 Hz, 시각 `timestamp_s`. 위경도가 아니라 시작점 기준 NED 미터다 — 확인됨 [데이터 카드](https://huggingface.co/datasets/davidfoss/hifi-nav-38m).
- 위조 유형: "거짓 GPS로 위치 해를 조작"이라고만 적혀 있다. 드리프트와 점프 구분, 크기는 데이터 카드에 없다.
- 해양 여부: 아니다. 항공 합성(미리보기는 약 12.5 m/s 순항).
- 크기: 카드는 3,789만 샘플, 압축 6.4 GB. 뷰어 행 수는 약 5,040만으로 맞지 않는다.
- 라이선스: CC BY 4.0. 접근 조건: 공개 — 확인됨 [데이터 카드](https://huggingface.co/datasets/davidfoss/hifi-nav-38m).
- 활용: **사용 불가**. 합성 위에 합성을 쌓는 셈이라 실제성 근거가 되지 못한다. 탐지기 코드가 도는지 시험하는 정도로만 쓸 수 있다.

#### U4. Drone Sensor Fusion Dataset
- 이름·링크: [IEEE DataPort](https://ieee-dataport.org/documents/drone-sensor-fusion-dataset), DOI 10.21227/fdfq-s458. 제공자: Shadi Sadeghpour(The Citadel).
- 데이터 형태: CSV 텔레메트리. 필드에 GPS 위경도·고도, IMU, 자기계, 자세가 있다 — 확인됨 [페이지](https://ieee-dataport.org/documents/drone-sensor-fusion-dataset).
- 라벨: 정상 파일과 공격 파일로 나뉜다. 시각별 라벨은 확인 못함. 측정 간격: 확인 못함.
- 위조 유형: GPS와 IMU를 함께 조작해 항법을 표류시키는 CSMA 모델. 매개변수는 없다 — 확인됨 [페이지](https://ieee-dataport.org/documents/drone-sensor-fusion-dataset).
- 해양 여부: 아니다. 크기: 108.65 MB + 64.33 MB. 라이선스: 명시 없음.
- 접근 조건: **유료(구독 필요)** — 확인됨 [페이지](https://ieee-dataport.org/documents/drone-sensor-fusion-dataset).
- 활용: **사용 불가**. 학교 구독 지원이 없고, IMU까지 함께 조작해 GPS 위치만 다루는 우리 범위 밖이다.

#### U5. DUDE-IDS 데이터셋 (미공개)
- 링크: [논문](https://arxiv.org/pdf/2609.19021). 제공자: Tufekci, Tunc.
- 형태·라벨: MAVLink 로그와 동기화 센서 스트림, 시나리오 구간 라벨. 시나리오 5종 × 10회, 총 약 100~120분. 위조 도구는 HackRF와 GPS-SDR-SIM — 확인됨 [논문](https://arxiv.org/pdf/2609.19021).
- 측정 간격, 위조 크기, 크기, 라이선스: 확인 못함. 해양 여부: 아니다(드론).
- 접근 조건: 논문은 "연구실 웹사이트에 공유할 예정"이라고만 적었다 — [논문](https://arxiv.org/pdf/2609.19021). 실제 공개 여부는 확인 못함(사이트 인증서 오류, 검색 기록 참고).
- 활용: **지금은 사용 불가**. 공개되면 다시 볼 가치가 있다.

#### U6. uav-gnss-triage (데이터가 아니라 생성기)
- [GitHub](https://github.com/anasbiswas1/uav-gnss-triage). PX4 SIH의 `sensor_gps_sim`에 매개변수형 위조 주입기를 패치해 정상, 위조, GNSS 저하, 비GNSS 고장 비행을 만든다. `data/`는 커밋되어 있지 않다 — 확인됨 [README](https://github.com/anasbiswas1/uav-gnss-triage).
- 라이선스: 페이지에 없음. 위조 유형·크기, 측정 간격: 확인 못함. 해양 여부: 아니다.
- 활용: **위조 프로필 참고 정도**. 데이터는 직접 생성해야 하고, 그러면 우리 시뮬레이터 대비 독립 근거가 되지 않는다.

#### U7. UAV 군집 340회 에뮬레이션
- [Zenodo](https://zenodo.org/records/23271637). Python 에뮬레이션이며 실비행이 아니라고 명시. 29.3 MB, CC BY 4.0, 공개. 위치 시계열, 간격, 위조 매개변수, 라벨은 페이지에 없다 — 확인 못함. 해양 여부: 아니다.
- 활용: **사용 불가**. 검증 근거로 쓸 만한 실측이 없다.

#### U8. UAV-SEAD (위조 없음, 자연 GPS 이상 비교용)
- [논문](https://arxiv.org/html/2602.13900), [Hugging Face](https://huggingface.co/datasets/aykutkabaoglu/uav-flight-anomaly-dataset). 실제 PX4 로그 1,396개, 52시간 이상이고 주입 이상이 없다. "global position" 범주는 41개 비행, 이상 구간 36분 23초로 GPS 글리치·다중경로·간섭 등을 포함한다. 위조가 실제로 들어 있다고는 말하지 않는다 — 확인됨 [논문](https://arxiv.org/html/2602.13900).
- 라이선스: Hugging Face 태그 CC BY 4.0. 측정 간격: 논문에 없음. 해양 여부: 아니다.
- 활용: **위조 데이터로는 사용 불가**. 자연 위치 이상에서의 오경보를 보는 참고로만 쓸 수 있다(추정).

#### U9. 궤적이 아닌 표 형식 후보
- Aissou [Mendeley](https://data.mendeley.com/datasets/z7dj3yyzt8/3): 8채널 수신기 신호에서 뽑은 13개 특징, CC BY 4.0, 공개. 진짜 신호는 0~60 mph 차량과 옥상 3곳에서 받았고 위조 3종은 시뮬레이션이다. 위치 궤적은 페이지에 없다. 측정 간격, 크기 확인 못함. **사용 불가**: 잔차를 계산할 위치열이 없다.
- ASC-Net [Zenodo](https://zenodo.org/records/19201734): BeiDou 의사거리·도플러·C/N0, IMU, 군집 지표 xlsx 663.6 kB, CC BY 4.0. 드래그오프·미코닝·다중 송신기가 언급되지만 궤적과 라벨은 페이지에 없다. **사용 불가**.
- Khalid [DataPort](https://ieee-dataport.org/documents/optimized-cyber-physical-dataset-attack-detection-internet-drones): 6.18 MB CSV, 구독 필요. 원본에 GPS 위조가 있다고 적었으나, 원본인 Hassler [DataPort](https://ieee-dataport.org/documents/cyber-physical-dataset-uavs-under-normal-operations-and-cyber-attacks)는 공격 목록에 GPS 위조가 없다. 충돌하며 해소하지 못했다. **사용 불가**.

### Inferences
- 키 질문의 "stated offsets" 기준으로 답하면, 페이지에서 위조 오프셋이나 속도를 수치로 밝힌 공개 UAV 궤적 데이터는 이번 조사에서 없었다.
- 잔차 탐지기에 가장 뜻있는 UAV 후보는 U1이다. 실제 위치(groundtruth)가 raw에 있으므로, 거기에 잡음을 얹어 속력계를 흉내 내면 독립 DR 입력을 만들 수 있다.

### Gaps
- U1 논문의 증분 크기: [par.nsf.gov 사본](https://par.nsf.gov/servlets/purl/10541394)에 연결하지 못했다.
- ArduPilot 전용 위조 라벨 비행 로그는 찾지 못했다. ArduPilot 로그는 V2의 로버가 유일하다. Zenodo를 겨냥한 검색도 논문과 학위 논문만 돌려줬다.
- U2의 실제 접근 조건과 시각별 라벨 유무.

## 2. 차량 데이터셋 중 위치 위조 라벨이 있는 것은 무엇이고 공격 매개변수를 밝히는가

### Takeaway
위조 위치가 실제 RF나 GNSS 에뮬레이터에서 나온 차량 데이터는 V2(RC 로버, 실제 RF 위조)와 V1(Renault Zoe 3대, 공개 라이선스, 에뮬레이터로 만든 위조 위치)이다. V1은 주행 중 위조가 들어갔는지 아직 모른다. VeReMi 계열은 V2X 메시지 내용을 바꾼 시뮬레이션이라 GPS 위조와 다르지만 매개변수는 가장 잘 공개되어 있다. 다만 전부 일정 오프셋이나 무작위 오프셋이고 서서히 밀기는 없다.

### Cited Findings

#### V1. Multi-vehicles dataset with Spoofing of GNSS position (Renault Zoe)
- 이름·링크: [DOI 10.57745/3C63J0](https://doi.org/10.57745/3C63J0), Recherche Data Gouv. 페이지가 봇 차단으로 열리지 않아 공개 메타데이터 API([메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0), [Readme.md](https://entrepot.recherche.data.gouv.fr/api/access/datafile/398515))로 읽었다.
- 제공자: Univ. Lille, CNRS, CRIStAL(Dherbomez 외) — 확인됨 [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0).
- 데이터 형태: ROS1/ROS2 bag(GNSS NavSatFix, IMU, LiDAR, CAN), Septentrio SBF 2개, `UbloxSpoofedCar1.mat` 1개. 수신기 출력과 위치 궤적에 해당한다 — 확인됨 [Readme](https://entrepot.recherche.data.gouv.fr/api/access/datafile/398515).
- 정상·위조 라벨: 확인 못함. Readme에 라벨이나 위조 시작·종료 시각이 없다. 설명에는 "CAR1의 위조 위치를 Safran Skydel 에뮬레이터로 생성"이라고 적혀 있다 — [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0). 그 위치가 `UbloxSpoofedCar1.mat`에 있을 것이다(추정: 파일 이름 기준, 파일은 열지 않았다).
- 시계열·측정 간격: `/m8t/fix`가 501 s에 501건(CAR1), 522.5 s에 504건(CAR2), 530.2 s에 517건(CAR3)이다 — 확인됨 [Readme](https://entrepot.recherche.data.gouv.fr/api/access/datafile/398515). 계산하면 약 1 Hz다. `/novatel/oem7/fix`는 약 30, 50, 7.6 Hz다(건수÷시간, 계산값). CAR1에는 `/can/speed`, `/can/odom`, `/can/steering`, IMU가 있다.
- 위조 유형: 확인 못함. 서서히 밀기인지 점프인지, 크기가 얼마인지 Readme와 초록에 없다. 논문은 Skydel SDX와 로봇화 차량으로 군집의 정확도·가용성·무결성 영향을 쟀다고만 초록에 적었다 — [ION 초록](https://www.ion.org/publications/abstract.cfm?articleID=19678).
- 해양 여부: 아니다. 도로(자동차) 실측이다. 차량 3대, 주행 약 500 s, 거리 3.7, 3.5, 2.5 km — 확인됨 [Readme](https://entrepot.recherche.data.gouv.fr/api/access/datafile/398515).
- 크기: Blue 23.6 GB, White 7.9 GB, Grey 2.1 GB(zip), SBF 7.3 MB·4.5 MB, mat 43.8 kB — 확인됨 [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0). 수집일은 메타데이터 2024-07-04, Readme 2024-07-05로 하루 다르다.
- 라이선스: etalab 2.0(프랑스 공개 라이선스) — 확인됨 [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0).
- 접근 조건: 파일별 restricted 값이 false다 — 확인됨 [메타데이터](https://entrepot.recherche.data.gouv.fr/api/datasets/:persistentId/?persistentId=doi:10.57745/3C63J0). 사람이 브라우저로 받을 때 약관 동의가 있는지는 확인 못함.
- 활용: **보조 탐지기 검증 1순위(조건부)**. CAN 속력이라는 독립 입력, 약 1 Hz, 약 500 s, 평균 속력이 모두 우리와 가깝다. 위조 구간을 알아낼 수 있어야 쓸 수 있다.

#### V2. AV-GPS-Dataset
- 이름·링크: [GitHub](https://github.com/mehrab-abrar/AV-GPS-Dataset), 논문 [GPS-IDS](https://arxiv.org/html/2405.08359v2). 제공자: Mehrab Abrar(University of Arizona ACL-Rover).
- 데이터 형태: CSV 표이자 위치 궤적. 44개 열에 GPS Latitude, Longitude, Velocity, Heading, Yaw Rate, Clock Time 등이 있다 — 확인됨 [README](https://github.com/mehrab-abrar/AV-GPS-Dataset).
- 정상·위조 라벨: `Data Type` 0 정상, 1 위조. 행별이다 — 확인됨 [README](https://github.com/mehrab-abrar/AV-GPS-Dataset).
- 시계열·측정 간격: 실측은 ArduPilot 기본 1 Hz, 위경도 있음 — 확인됨 [논문](https://arxiv.org/html/2405.08359v2).
- 위조 유형: 실제 RF 위조(GPS-SDR-SIM, L1), 라운드당 300 s. 오프셋과 드리프트 수치는 없다. 관측 결과로 cross-track 오차가 740 m를 넘고 보고 속도가 80 m/s까지 튀었다 — 확인됨 [논문](https://arxiv.org/html/2405.08359v2). 점프형에 가깝다(추정).
- 해양 여부: 아니다. 지상(1/10 RC 트럭, Pixhawk, ArduPilot). 공칭 1 m/s, 0~2.5 m/s — 확인됨 [논문](https://arxiv.org/html/2405.08359v2).
- 크기: Dataset-1 62,042행, Dataset-2 6,890행, Dataset-3 636행 — [논문](https://arxiv.org/html/2405.08359v2). 저장소의 CSV 4개 합계는 약 27 MB다(GitHub API). 논문의 CARLA 부분집합 4~6은 저장소에서 보이지 않는다. 정상·위조 수가 후속 논문과 다르다: Dataset-1은 46,787/15,255 대 [46,287/15,755](https://arxiv.org/pdf/2609.26231), Dataset-3은 241/395 대 231/405.
- 라이선스: 명시 없음 — 확인됨(저장소에 LICENSE 파일 없음, README에도 없음). 접근 조건: GitHub 공개.
- 활용: **보조 탐지기 검증(조건부)**. 바로 읽을 수 있고 행별 라벨이 있다. 후속 프리프린트가 같은 데이터에서 GNSS 변위와 비GNSS 운동 변위의 잔차로 탐지했다는 선례가 있다 — [arXiv 2609.26231](https://arxiv.org/pdf/2609.26231). 라이선스 문의가 먼저다.

#### V3. VeReMi (2018)
- 이름·링크: [Zenodo](https://zenodo.org/records/20081895), [공식 사이트](https://veremi-dataset.github.io/). 논문 [arXiv 1804.06701](https://arxiv.org/pdf/1804.06701). 제공자: Ulm 대학(van der Heijden 외).
- 데이터 형태: V2X 메시지 로그 시뮬레이션(VEINS, SUMO, LuST). GPS 신호 위조가 아니라 메시지 내용 위조다.
- 라벨: 메시지별 정답 파일. 전송 시각, 송신자, 공격 유형, 메시지 ID, 실제 위치·속도, 0이면 정상 — 확인됨 [논문](https://arxiv.org/pdf/1804.06701).
- 시계열·측정 간격: 비콘 1 Hz, 위치 갱신 10 Hz, 실행 100 s. 위경도가 아닌 시뮬레이션 지역 좌표다(공격 표의 x=5560, y=5820 기준 추정) — 확인됨 [논문](https://arxiv.org/pdf/1804.06701).
- 위조 유형: 고정 위치(x=5560, y=5820), 고정 오프셋(Δx=250, Δy=−150), 무작위 위치, 무작위 오프셋(±300), 멈춤(갱신마다 확률 +0.025). 서서히 밀기 없음 — 확인됨 [논문 표 2](https://arxiv.org/pdf/1804.06701).
- 해양 여부: 아니다. 도로 시뮬레이션. 크기: 3.6 GB — [Zenodo](https://zenodo.org/records/20081895). 라이선스: CC BY 4.0, 공개.
- 활용: **위조 프로필 참고**. 점프 크기와 라벨 구조는 볼 만하나 실행 100 s, 평균 24 m/s로 맞지 않는다.

#### V4. VeReMi Extension (2020)
- 이름·링크: [Zenodo](https://zenodo.org/records/20090854), [소개 페이지](https://veremi-dataset.github.io/veremi-extension), 생성기 [veins-f2md](https://github.com/josephkamel/veins-f2md). 제공자: Kamel 외.
- 데이터 형태: F2MD로 만든 V2X 메시지 로그 시뮬레이션. 지역 1.61 km², 공격자 30% — 확인됨 [소개 페이지](https://veremi-dataset.github.io/veremi-extension).
- 라벨, 필드 구조: 페이지와 README에 없음, 확인 못함. 시간대 묶음은 07–09시, 14–16시, 전체 혼합이다.
- 측정 간격: F2MD LuST 설정의 비콘 1 s — [omnetpp.ini](https://github.com/josephkamel/veins-f2md/blob/master/f2md-networks/LuSTScenario/omnetpp.ini). 데이터셋 생성에 같은 설정을 썼는지는 확인 못함.
- 위조 유형: ConstPos, ConstPosOffset, RandomPos, RandomPosOffset 등. 페이지에 수치는 없다. 생성기 기본값은 parVar 0.55, RandomPosOffset 70이다 — [F2MDParameters.h](https://github.com/josephkamel/veins-f2md/blob/master/src/veins/modules/application/f2md/F2MDParameters.h). [MDAttack.cc](https://github.com/josephkamel/veins-f2md/blob/master/src/veins/modules/application/f2md/mdAttacks/MDAttack.cc) 식을 계산하면 고정 오프셋은 축마다 31.5~108.5 m, 무작위 오프셋은 메시지마다 축별 ±35 m다. 데이터셋에 그대로 쓰였다는 것은 추정이다.
- 해양 여부: 아니다. 크기: 19.9 GB. 라이선스: CC BY 4.0, 공개 — 확인됨 [Zenodo](https://zenodo.org/records/20090854).
- 파생본: [Mendeley k62n4z9gdz](https://data.mendeley.com/datasets/k62n4z9gdz/1)는 다른 저자가 39개 묶음을 CSV 하나(3,194,808행)로 합친 것으로 CC BY 4.0이다. 시계열 유지 여부는 확인 못함.
- 활용: **위조 프로필 참고**. 점프 크기 범위를 시나리오 설계에 참고할 수 있다.

#### V5. VeReMi NextGen (2026)
- 이름·링크: [Zenodo](https://zenodo.org/records/19665762), [공격 생성기 문서](https://github.com/VeReMi-dataset/VeReMi-NextGen/tree/main/Documentation/Post-Processing/Attack%20Generator). 제공자: Ulm 대학(Hermann 외). 2026-06-08 공개.
- 데이터 형태: CAM 메시지 JSON 시뮬레이션(Eclipse MOSAIC, SUMO, OMNeT++, InTAS). 송신·수신자 위치, 속력, 가속도, 헤딩과 불확실성 — 확인됨 [README](https://zenodo.org/records/19665762/files/README.md).
- 라벨: 메시지별 `attacker` 0/1 — 확인됨 [README](https://zenodo.org/records/19665762/files/README.md). 위치 공격은 공격자의 메시지 전부가 1이다 — [문서](https://github.com/VeReMi-dataset/VeReMi-NextGen/tree/main/Documentation/Post-Processing/Attack%20Generator).
- 측정 간격, 실행 시간: 확인 못함.
- 위조 유형: constantPositionOffset ±20~±70 m(공격자별 고정), randomPositionOffset ±20~±70 m(메시지별), positionMirroring(도로 끝까지 거리의 2배). 공격자 기본 20% — 확인됨 [문서](https://github.com/VeReMi-dataset/VeReMi-NextGen/tree/main/Documentation/Post-Processing/Attack%20Generator). 서서히 밀기 없음.
- 해양 여부: 아니다. 크기: 36.2 GB. 라이선스: CC BY 4.0, 공개 — 확인됨 [Zenodo](https://zenodo.org/records/19665762).
- 활용: **위조 프로필 참고**. 위치 공격 매개변수가 저장소 문서에 표로 정리되어 있다.

#### V6. CARLA-V2X-MBD (2026-11-01 공개)
- 이름·링크: [Zenodo](https://zenodo.org/records/23856409), [DATASHEET](https://zenodo.org/records/23856409/files/DATASHEET.md). 제공자: Şahin, Mert(Istanbul Topkapi University).
- 데이터 형태: CARLA 0.9.16 시뮬레이션의 CAM 수신 이벤트 JSONL·Parquet. 주장 위치, 속력, 헤딩과 라벨 쪽 실제 자세가 있다 — 확인됨 [DATASHEET](https://zenodo.org/records/23856409/files/DATASHEET.md).
- 라벨: 공격자 차량 단위로 실행 전체에 붙는다. 진실한 메시지도 공격으로 표시되는 경우가 있다고 명시 — 확인됨 [DATASHEET](https://zenodo.org/records/23856409/files/DATASHEET.md).
- 측정 간격: 틱 20 Hz, CAM 최대 10 Hz, 실행 60 s.
- 위조 유형: ConstPosOffset 5~100 m, RandomPosOffset 반폭 20~100 m. 스텔스 Sybil의 유령 위치에만 진폭 0.75 m 사인파 드리프트 — 확인됨 [DATASHEET](https://zenodo.org/records/23856409/files/DATASHEET.md).
- 해양 여부: 아니다. 크기: 현재 레코드 2.4 GB(캠페인 v1·v2 본 데이터는 파일 목록에 없음). 라이선스: 데이터 CC BY 4.0, 코드 MIT, 공개.
- 활용: **위조 프로필 참고**. CAM에 GNSS 잡음이 없다고 명시되어 있고 60 s로 짧아 오경보 시험에 맞지 않는다.

#### V7. 구독 필요 V2X·차량 표 데이터
- MisbehaviorX [DataPort](https://ieee-dataport.org/documents/misbehaviorx-comprehensive-v2x-misbehavior-detection-dataset-enabled-v2x-application): **유료(구독)**, 991.82 MB CSV, 공격 68종, `attack_type` 라벨. 공격 매개변수와 BSM 주기는 페이지에 없음. 라이선스 없음. 해양 아님. **사용 불가**.
- V2X-PAD [DataPort](https://ieee-dataport.org/documents/v2x-pad-physical-aware-spatio-temporal-dataset-v2x-misbehavior-detection): **유료(구독)**, NS-3, BSM 10 Hz, 830,706행, 다중 라벨. 매개변수 없음. 라이선스 없음. 해양 아님. **사용 불가**.
- A DATASET for GPS Spoofing Detection on Autonomous Vehicles [DataPort](https://ieee-dataport.org/documents/dataset-gps-spoofing-detection-autonomous-vehicles): **유료(구독)**, 158,170개 샘플, 13개 수신기 특징, MATLAB 위조 3종. 위경도 시계열은 페이지에 없음. 라이선스 없음. 해양 아님. **사용 불가**.

#### V8. GATEMAN D8.2 야외 실험 원자료
- [Zenodo](https://zenodo.org/records/3532660), [D8.2 문서](https://zenodo.org/records/3532660/files/GMV-GATEMAN-RAW-1_D8.2_v1.0.pdf). GMV 등 SESAR 항공 탐색 연구 과제의 산출물이다.
- 형태: 위조 시험은 Septentrio AsteRx4의 SBF(Master/Slave)이고 raw 신호에 가깝다. 정적·동적 시험이 있고 위조 시험 길이는 242~721 s다. 문서에 "Vehicle and antennas layout" 그림이 있다 — 확인됨 [D8.2](https://zenodo.org/records/3532660/files/GMV-GATEMAN-RAW-1_D8.2_v1.0.pdf). 어떤 차량인지와 주행 속력은 확인 못함. 위치 해가 SBF에 있는지도 확인 못함.
- 라벨: 없음(시험 파일 단위 구분). 위조 유형: Skydel 생성 신호를 USRP나 Spirent로 송출. 드리프트·점프와 크기는 확인 못함. 해양 여부: 아니다.
- 크기: RawData.zip 15.6 GB. 라이선스: CC BY 4.0, 공개.
- 활용: **사용 불가**. 방향 탐지 실험용이고 구간 라벨이 없다.

#### V9. Jammertest 계열과 기타 도로 항목
- Jammertest 2025 [Zenodo](https://zenodo.org/records/21332689) (Fraunhofer IIS): 8비트 raw IQ HDF5, 위조·미코닝 분류 라벨. 위치 궤적이 아니다. 고정·이동 여부 미상. 라이선스 표기가 CC BY-SA 4.0과 README의 CC BY-NC-SA 4.0으로 충돌한다. 약 1.9 GB. **사용 불가**.
- Jammertest 2024: 차량 탑재 수신기, 0~90 km/h 실측이 논문에 언급된다 — [PADS 논문](https://arxiv.org/pdf/2506.12580). 공개본은 찾지 못했고 공개 조건은 확인 못함.
- H2-LogSec-MTL [Zenodo](https://zenodo.org/records/18933867): 라벨 이름에 GPS spoofing이 있으나 방법, 좌표 열, 측정 간격, 합성 여부가 모두 페이지에 없다. 92.1 MB, CC BY 4.0. **사용 불가**.

### Inferences
- VeReMi 계열이 위조하는 것은 V2X 메시지 속 주장 값이다. 수신기를 속이는 GPS 위조가 아니므로 "위치 조작의 대리 자료"로만 부를 수 있다.
- 키 질문에 답하면, 공격 매개변수를 밝힌 쪽은 VeReMi(논문 표)와 NextGen(문서), CARLA-V2X-MBD(DATASHEET)다. Extension은 데이터셋 페이지에는 없고 생성기 코드에만 있다.

### Gaps
- V1의 위조 시작 시각, 유형, 크기. 논문 전문은 ION 크레딧이나 로그인이 필요하고 저자 공개본은 봇 차단으로 열지 못했다.
- VeReMi Extension 논문 본문의 공격 표: HAL이 봇 검사를 걸어 열지 못했다.

## 3. ADS-B 기반으로 항공기 GNSS 위조 사건을 비행별·시간별로 라벨링한 공개 데이터셋이 있는가

### Takeaway
검증된 라벨이 시각별로 붙은 공개 항공기 궤적은 찾지 못했다. 가장 가까운 것은 Stanford RFI의 사건별 JSON(비행마다 위조 전후 위치 쌍)과 Pik의 "possible spoofing" 사건표이며, 둘 다 알고리즘 판정이고 궤적 전체가 아니다.

### Cited Findings

#### A1. Stanford GNSS Interference Map 내려받기 자료
- 이름·링크: [사이트](https://rfi.stanford.edu/), [자료 안내](https://rfi.stanford.edu/resources), [내려받기 도구 설명](https://gist.github.com/liu1322/a2ef320432990ed4383f576e2a228615). 제공자: Stanford GPS Lab, FAA 지원.
- 데이터 형태: 사건·요약 JSON. `event.json`은 사건 중심 좌표와 시작·종료 시각, `beforeAndDuringSpoofing.json`은 영향받은 비행별 마지막 정상 위치와 첫 위조 위치, `duringAndAfterSpoofing.json`은 마지막 위조 위치와 복구 후 첫 위치, `heatmap.json`은 H3 셀별 수다 — 확인됨 [도구 설명](https://gist.github.com/liu1322/a2ef320432990ed4383f576e2a228615).
- 라벨: 알고리즘 판정. 칼만 필터로 위치 점프를 찾고 묶는다 — 확인됨 [Liu 2024](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Liu_ION_GNSS_2024_ADSB_Spoof_Detection.pdf). 비행 식별자는 예시에 보이지 않는다.
- 시계열·측정 간격: 궤적은 없고 비행당 두 점 쌍뿐이다. 원본 ADS-B는 0.4~0.6 s마다 방송된다 — 확인됨 [Liu 2024](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Liu_ION_GNSS_2024_ADSB_Spoof_Detection.pdf).
- 위조 유형: 점프와 원형 궤적이 관측됐다. 크기는 사건마다 다르고 두 점 쌍에서 계산할 수 있다(추정).
- 해양 여부: 아니다. 항공. 크기: 확인 못함.
- 라이선스: CC BY-NC 4.0, 상업 이용은 별도 — 확인됨 [자료 안내](https://rfi.stanford.edu/resources).
- 접근 조건: 공개, `pip` 도구로 받는다. 도구 설명에 HTTPS 경고가 인증서 검사를 건너뛰어서 생긴다고 적혀 있다 — [도구 설명](https://gist.github.com/liu1322/a2ef320432990ed4383f576e2a228615). 이번 조사에서는 설치도 실행도 하지 않았다.
- 활용: **위조 프로필 참고(점프)**. 탐지기 검증에는 궤적이 없어 쓸 수 없다.

#### A2. Dataset: 2023 GPS Anomalies, NOTAMs, and Aircraft Traffic (Pik)
- 이름·링크: [Zenodo](https://zenodo.org/records/11411991). 제공자: Eugene Pik, Embry-Riddle.
- 데이터 형태: 사건 표(CSV·GPKG). `GPS_Jumps_from_Routes-2023`은 icao24, 호출부호와 연속 점 사이 거리·속도·시간을 담는다 — 확인됨 [Zenodo](https://zenodo.org/records/11411991).
- 라벨: "possible spoofing"과 "possible jamming"이라는 이름뿐이며 정답 검증은 없다 — 확인됨 [Zenodo](https://zenodo.org/records/11411991). 기준값은 페이지에 없다.
- 시계열: 궤적이 아니라 사건 단위. 격자 파일은 시간별.
- 위조 유형: 점프. 해양 여부: 아니다. 크기: 4.8 GB. 라이선스: CC BY 4.0, 공개.
- 활용: **위조 프로필 참고(점프 크기 분포)**.

#### A3. 격자·집계 항목
- Geospatial Dataset of GNSS Anomalies and Political Violence Events [Zenodo](https://zenodo.org/records/15665065): 0.5° 격자, 일·월 집계, 2023년, 897.5 MB, CC BY 4.0. 비행 단위 궤적 없음. **사용 불가**.
- GET-25 [Zenodo](https://zenodo.org/records/19557474): OpenSky 2025년 메시지에서 뽑은 이상 사건, 107.7 GB, 데이터 CC BY 4.0. 위조 등 원인 판정을 하지 않는다고 명시. **사용 불가**: 라벨이 없다.
- GPSJam [FAQ](https://gpsjam.org/faq): 24시간 집계 육각 지도로 재밍과 위조를 구분하지 않는다. 내려받기 언급 없음. **사용 불가**.
- GPSwise [사이트](https://gpswise.aero/): 실시간 탐지 서비스. API 언급은 있으나 공개 조건, 가격 없음. **사용 불가**.

#### A4. ADS-B Multi-Attack Intrusion Detection Dataset
- [Zenodo](https://zenodo.org/records/19427125). 제공자: Waqas Ahmed(Air University Islamabad). OpenSky 실측과 OpenScope 시뮬레이션 공격의 결합, 위경도·속력·헤딩 포함, 공격 9종, 1.0 GB, CC BY 4.0.
- 접근 조건: 파일이 제한되어 있고 로그인해야 접근 여부를 알 수 있다 — 확인됨 [Zenodo](https://zenodo.org/records/19427125).
- 라벨 구조, 측정 간격, 매개변수: 확인 못함. 공격이 ADS-B 메시지 주입인지 GNSS 위조인지 페이지가 구분하지 않는다.
- 해양 여부: 아니다. 활용: **사용 불가**. GPS 위치 조작 범위인지도 불분명하다.

#### A5. 데이터 없이 수치만 주는 논문
- Lo 2025: Smolensk 사례에서 위조 원형 궤적이 약 40분 이어진 뒤 3분 사이에 약 550마일 떨어진 위치로 넘어갔다. 분석 자료는 ADSBExchange다 — 확인됨 [논문](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Lo_ION_ITM_2025_Russia_Spoofing.pdf).
- Liu 2024: Belbek 공항 쪽 위조에서 마하 2를 넘는 비물리적 속도가 나왔다 — 확인됨 [논문](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Liu_ION_GNSS_2024_ADSB_Spoof_Detection.pdf).
- Baege 2023: OpenSky의 8개월 자료에서 뚜렷한 대규모 위조 증거를 찾지 못했고, 걸러진 이상 중 다수는 센서·트랜스폰더 문제였다. GNSS 위조는 경로에서 20° 벗어나게 유도하는 방식으로 시뮬레이션했다. 전체 자료는 OpenSky에 있다고만 적었다 — 확인됨 [논문](https://journals.open.tudelft.nl/joas/article/download/7205/5909).
- Zelinka 2025: 위조 의사거리 합성 프레임워크. 표적형은 궤적 중앙에서 300~1000 m까지 부드럽게 벌어지고 공격 길이는 100~568 s, 진입 속도 62 m/s다. 지역형은 한 스텝에 바뀐다 — 확인됨 [논문](https://arxiv.org/pdf/2510.19890). 논문에 공개 링크는 보이지 않았다. 입력이 위치가 아닌 의사거리다.

### Inferences
- 알고리즘이 고른 "위조" 사건은 라벨이라기보다 다른 탐지기의 출력이다. Baege처럼 이상의 다수가 센서·트랜스폰더 문제일 수 있으므로, 이를 정답으로 놓고 우리 탐지기를 평가하면 다른 탐지기와의 일치도를 재는 것이 된다.
- Zelinka의 표적형 시나리오를 직선 증가로 가정하면 편차 속도는 약 1~20 m/s다(300 m/284 s, 1000 m/50 s). 우리 0.3~1.5 m/s의 상단과 겹치는 정도다. 가정에 따른 추정이다.

### Gaps
- OpenSky 데이터셋 페이지는 403으로 열지 못했다. 항공 위조 라벨 데이터가 거기에 없다는 뜻은 아니다.
- Stanford `spoofing` JSON의 수집 기간과 전체 크기, 비행 식별자 유무.

## 4. 각 후보의 운동 모델은 6 m/s 선박과 얼마나 다르고 탐지기가 옮겨 갈 수 있는가

### Takeaway
규칙값(미터 임계값)은 어느 후보로도 옮길 수 없고, 옮겨 갈 수 있는 것은 탐지 방식의 동작 확인까지다. V1이 운동 조건상 가장 가깝고, V2와 U1은 각각 실측 점프와 서서히 밀기 쪽을 부분적으로 시험할 수 있다.

### Cited Findings
- 우리 탐지기의 입력은 GPS 위치와 속력계·자이로로 적분한 추측항법이고, GPS − DR 차이가 조류와 위조 모두에서 "겉보기 조류"로 나타난다 — [docs/detector-design.md](../../docs/detector-design.md).
- VeReMi 저밀도 평균 속력은 24.36 m/s, 표준편차 13.73 m/s, 중앙값 30 m/s다 — [논문](https://arxiv.org/pdf/1804.06701).
- V2의 로버는 공칭 1 m/s이고 위조 때 보고 속도가 80 m/s까지 튀었다 — [GPS-IDS](https://arxiv.org/html/2405.08359v2).
- 제3자 학생 프로젝트가 U1을 20 Hz로 재표집해 3σ 규칙을 돌린 결과 AUROC 0.406이었고, 위조 드리프트가 정상 순항보다 매끄러워 점프 특징(AUC 0.371)이 반대로 동작했다고 보고했다. 심사를 거친 결과는 아니다 — [Femad-6 보고서](https://raw.githubusercontent.com/Femad-6/uav-gps-spoofing-detector/main/report/report.md).
- UAV 위조 벤치마크의 전이 근거를 감사한 계산 자료는 실비행, RF, 수신기, 탑재 성능을 입증하지 않는다고 명시했다. 구체 결과는 페이지에 없다 — [Zenodo](https://zenodo.org/records/22911020).

아래 표에서 평균 속력과 주기는 인용값 또는 그 값으로 계산한 값이고, 나머지 판단은 추정이다.

| 후보 | 운동 | 평균 속력 | 길이 | 1 Hz 맞춤 | 독립 DR 입력 | 전환 시점 | 옮겨 갈 수 있는 것(추정) |
|---|---|---|---|---|---|---|---|
| V1 Zoe | 도로 실측 | 7.4, 6.7, 4.7 m/s (거리÷시간) | 약 500 s | 약 1 Hz 그대로 | CAR1은 CAN 속력·조향과 IMU | 확인 못함 | 가장 가깝다. 다만 도로 정지·회전이 있고 조류 같은 지속 편차가 없다 |
| V2 AV-GPS | 소형 로버 실측 | 약 1 m/s | 라운드 300 s | 1 Hz 그대로 | 기록된 속도가 위조에 오염된 것으로 보임 | 있음(행별) | 점프 탐지와 정상 구간 오경보. 속도가 달라 잔차 크기는 재보정 필요 |
| U1 Finn | 쿼드콥터 시뮬 | 확인 못함 | 공격 60~120 s 후 시작 | 250 Hz 재표집 | raw의 실제 위치로 합성 가능 | 있음(플래그) | 서서히 밀기에서 잔차 증가 모양, CUSUM 동작 |
| U2 Whelan | 쿼드콥터 실비행 | 확인 못함 | 확인 못함 | ULOG 재표집 필요 | IMU뿐(추정) | 비행 단위만 확인 | 실제 SDR 점프에서 동작 확인. 시설 내 비행이라 이동이 짧을 수 있다 |
| V3~V5 VeReMi 계열 | 도로 시뮬 | 24 m/s(저밀도) | 100 s(V3) | 비콘 1 Hz | 위치만 조작하면 주장 속도가 진실일 수 있다 | 공격자 메시지 전부 라벨 | 일정 오프셋 잔차. 시작부터 위조면 전환이 없다 |
| V6 CARLA | 도로 시뮬 | 확인 못함 | 60 s | 최대 10 Hz | 주장 속도 | 실행 전체 라벨 | 거의 없다. GNSS 잡음이 없고 짧다 |
| A1~A2 ADS-B | 항공기 실측 | 62 m/s(진입 예시, Zelinka) 이상 | 궤적 없음 | 궤적 없음 | 없음 | 비행당 두 점 쌍 | 없다. 점프 크기 참고만 가능 |

### Inferences
- 옮겨 가는지 판단하려면 네 조건을 봐야 한다. (1) 속력·방향이 위조된 GPS에서 나오지 않을 것, (2) 1 s 간격으로 맞출 수 있을 것, (3) 같은 궤적 안에 정상에서 위조로 넘어가는 시점이 있을 것, (4) 라벨이 그 시점을 가리킬 것. 네 조건을 모두 충족한다고 확인된 후보는 없다.
- 절대 임계값은 옮길 수 없다. 로버와 드론, 자동차의 잡음과 조종 특성이 선박과 다르므로 후보마다 정상 구간에서 다시 보정해야 한다. 검증할 수 있는 것은 임계값이 아니라 탐지 방식이 실제 위조 전환에서 기대대로 반응하는지다.
- V2의 속도 열이 80 m/s까지 튄 것은 속도가 GPS나 그 융합값에서 나왔다는 신호로 보인다. 그 열로 DR을 하면 잔차가 줄어 탐지기가 불리해진다. 어떤 열을 DR 입력으로 쓸지 먼저 정해야 한다.
- 조류는 어느 후보에도 없다. 조류와 위조를 구분하는 팀의 핵심 문제는 이 데이터들로 검증되지 않는다. 결과를 보고할 때 "위조 전환 탐지의 보조 확인"으로 범위를 좁혀 적어야 한다.
- 권장 순서: V1의 Readme 밖 정보(`UbloxSpoofedCar1.mat`, ION 논문)로 라벨 가능 여부를 먼저 판정하고, 안 되면 V2와 U1을 라이선스 문의 후 쓴다. U2는 무료 계정으로 받히는지 팀원이 확인한다. 파일을 받는 일은 팀 결정이라 이번에는 하지 않았다.

### Gaps
- V1의 정지·회전 비율과 위조가 실제 주행 중 들어갔는지, 후처리로 만든 위치인지.
- U1, U2의 비행 속력.
- 저자가 데이터 재배포·연구 이용을 허락하는지(U1, V2).

## 기존 후보 보충

- **MARSIM**: Notion의 빈칸 "위조 유형, 시나리오 수"를 일부 채운다. 2026-10-13에 나온 파생 레코드에 MARSIM이 pcap 43,320개이고 시나리오가 A1, A2, A3로 구분되며, 공격 매개변수 이름과 값이 메타데이터 열로 들어 있다고 적혀 있다 — 확인됨 [Zenodo 22133265](https://zenodo.org/records/22133265). 각 시나리오의 위조 유형 이름은 그 페이지에 없어 확인 못함.
- **IEEE DataPort 위조 데이터셋**: Notion 표에는 데이터셋 이름이 없다. [Synthetic GPS Dataset for AI-Based Spoofing Detection on Maritime Autonomous Surface Ships](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships)(DOI 10.21227/9zcb-qb02)가 구독 필요, 칼럼 공개, 생성 방식 미기재라는 점에서 일치한다. 같은 항목일 것이다(추정, 칼럼 대조는 못 했다). 그렇다면 위 UAV·차량 DataPort 후보와는 겹치지 않는다. 칼럼에 LAT_pred, LON_pred, prediction_error가 있어 예측 잔차를 쓴 구성이다 — 확인됨 [페이지](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships).

## 검색 기록

**기준 확인**
- Notion 졸업작품 주제 정리(팀 내부 문서)를 내장 브라우저로 열어 데이터 절을 직접 읽었다. 계산된 과제 목록과 일치했다. 위 후보 중 Notion 후보와 겹치는 것은 없다. DataPort 항목은 이름이 없어 위 보충처럼 추정으로 남겼다.

**웹 검색(결과 요약은 후보를 찾는 데만 쓰고 사실은 1차 출처에서 다시 확인했다)**
- `UAV GPS spoofing dataset PX4 flight logs labeled`: U1 계열, U2, U4, U6, U8 발견.
- `VeReMi Extension dataset position falsification attack parameters`: 수치 없음, 공식 사이트 발견.
- `ADS-B GNSS spoofing dataset OpenSky per-flight labels public`: 공개 라벨 없음, Stanford 논문 발견.
- `ArduPilot GPS spoofing attack dataset zenodo drone trajectory`: 논문과 학위 논문만. ArduPilot 전용 공개 데이터 없음.
- `autonomous vehicle GPS spoofing dataset drift attack trajectory CARLA labeled`: V2, Aissou 발견.
- `VeReMi Extension Kamel Wolf van der Heijden arXiv 2008 dataset zenodo Github`: arXiv본 없음, 소개 페이지와 Mendeley 파생본 발견.
- `Finn Jia "Detecting Stealthy GPS Spoofing Attack..." dataset github`: 올바른 저장소 주소 발견.
- `Jammertest dataset spoofing GNSS Andøya open data vehicle receivers`: Jammertest 2025, FGI 자료(raw IQ) 발견.
- `SkAI GNSS spoofing map ADS-B aircraft spoofing events dataset Figuet`: 상용 추적 서비스만. 공개 사건 데이터 없음.
- `zenodo dataset aircraft GNSS spoofing trajectories ADS-B Black Sea Baltic labelled`: A3와 Tuni2025 발견.
- `Kaggle UAV GPS spoofing dataset labeled telemetry`, `gps spoofing dataset drone trajectory kaggle.com`(kaggle.com 한정): Kaggle에 위조 궤적 데이터 없음. Drone Communication Dataset만 나왔는데 페이지 본문이 읽히지 않아 후보로 올리지 않았다.
- `Mendeley Data drone GPS spoofing dataset MAVLink real flights`: Aissou, DUDE-IDS 발견.
- `F2MD MDAttack ConstPosOffset RandomPosOffset ...`: 수치 없음. 그래서 소스 코드를 직접 읽었다.
- `MisbehaviorX V2X ...`, `HiFi-NAV-38M GNSS spoofing UAV dataset Foss`(결과 없음, Hugging Face API로 찾음), `OpenSky Symposium GNSS spoofing aircraft trajectories ...`(Baege, Zelinka, arXiv 2609.26231 발견), `"An Optimized Cyber-Physical Dataset..."`, `"Assessing GNSS Spoofing Impact..."`(논문 본문 없음).

**목록 조회(메타데이터만, 데이터 파일 아님)**
- DataCite 데이터셋 검색: `"GPS spoofing"` 78건, `"GNSS spoofing"` 61건, `"position falsification"` 0건, `"misbehavior detection" V2X` 14건, `ADS-B spoofing` 15건, `drone spoofing flight logs` 0건. V1, V6, A2, A4, GET-25, U7, GATEMAN을 여기서 찾았다. 쿼리당 상위 60건만 봤다.
- GitHub 저장소 검색: `gps spoofing dataset` 2건, `gnss spoofing dataset` 2건, `veremi` 15건. `uav spoofing dataset`, `ads-b spoofing dataset`, `gps spoofing px4 logs`는 0건.
- Hugging Face 데이터셋 API: `HiFi-NAV` 1건, `gps spoofing` 0건, `gnss spoofing` 2건(합성, 미열람).
- Zenodo 검색 API: 복합 쿼리 응답을 해석하지 못했다. 한 번 시도 후 DataCite로 대체했다.

**막힌 곳**
- [par.nsf.gov](https://par.nsf.gov/servlets/purl/10541394)(U1 논문): WebFetch 연결 거부, curl 실패, 내장 브라우저 접속 실패. 여기서 멈췄고 논문 본문은 못 봤다.
- hal.archives-ouvertes.fr, hal.science(VeReMi Extension 논문): WebFetch는 Anubis 접근 거부, 내장 브라우저는 봇 검사 화면이었다. 통과를 시도하지 않고 탭을 닫았다.
- entrepot.recherche.data.gouv.fr 데이터셋 페이지(V1): Anubis 접근 거부. 같은 사이트의 공개 Dataverse API로 메타데이터와 8.4 kB Readme를 읽었고, 데이터 파일은 받지 않았다.
- ION: [paperID 13780 초록](https://www.ion.org/gnss/abstracts.cfm?paperID=13780)은 "Abstract not found". 출판 페이지 초록만 읽었고 전문은 크레딧·로그인이 필요해 멈췄다.
- phd.cristal.univ-lille.fr PDF(V1 관련): HTTP 500.
- [github.com/antthony-finn/...](https://github.com/antthony-finn/UAV-GPS-Spoofing-Dataset): 404. 제3자 메모의 철자 오류이고, 올바른 주소는 anthony-finn이다.
- [OpenSky datasets](https://opensky-network.org/data/datasets): HTTP 403.
- [Kaggle Drone Communication Dataset](https://www.kaggle.com/datasets/datasetengineer/drone-communication-dataset): 제목만 읽혔다.
- [Science Data Bank Multi-Constellation GNSS Spoofing Dataset](https://www.scidb.cn/detail?dataSetId=86d8dd5f6b5348cd928c65d25898a845): 제목만 읽혔다.
- [ZHAW Live GPS Spoofing Tracker](https://www.zhaw.ch/en/engineering/institutes-centres/zav/news/news/event-news/live-gps-spoofing-tracker): 내비게이션 문구만 읽혔다.
- scs.engineering.unt.edu(DUDE-IDS 공개처): 인증서 오류로 열지 못했다.
- 논문·문서 PDF는 임시 폴더에 받아 텍스트만 읽었다(Liu 2024, Lo 2025, VeReMi, JOAS Baege, Zelinka, PADS, DUDE-IDS, arXiv 2609.26231, GATEMAN D8.2). Liu 2024는 WebFetch 크기 제한을 넘었다. 데이터 파일은 하나도 받지 않았다.
- 죽은 링크로 확인한 것은 위 404 하나다. VeReMi의 옛 배포 경로(MEGA, GitHub releases)는 열어 보지 않았고 현재 공식 안내는 Zenodo다.

**제목만 보고 열지 않아 후보에서 뺀 항목(필드 판단 없음)**
- Tuni2025 Zenodo 묶음은 두 레코드([15470143](https://zenodo.org/records/15470143), [15623217](https://zenodo.org/records/15623217))만 열어 정지 raw IQ임을 확인했고 나머지 판은 열지 않았다.
- FGI-SpoofRepo, GPS-SpoofIQ, SatGrid, TEXBAT(Science Data Bank), GNSS Spoofing-Source AoA Estimation, GNSSLogger traces, Data Collection & Requirements, Propagation Risk Index, HackRF ADS-B spoofing, Hourly Global ADS-B Kinematic Sensitivity, Baege 보충 자료 Zenodo, UAVIDS-2025, Drone Sovereignty Layer, Synthetic Collective Perception Message Dataset, UAV Communication Malware Dataset, S7AM1NA의 두 번째 저장소, Hugging Face의 합성 `gnss-jamming-spoofing-detection`. [S7AM1NA/GNSS-Spoofing-Dataset](https://github.com/S7AM1NA/GNSS-Spoofing-Dataset)은 열어 보았으나 스마트폰 raw 측정이라 궤적 후보에서 뺐다.

**멈춘 지점**: 후보를 찾는 검색은 새 궤적 후보가 더 나오지 않을 때까지 했고 도구 사용 권장량을 넘겼다. 빠진 것이 없다는 보장은 아니다. 특히 OpenSky 자체 데이터셋 목록, Kaggle 내부 검색, 구독이 필요한 IEEE DataPort 파일 내용은 보지 못했다.
