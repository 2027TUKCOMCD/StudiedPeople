# gnss_benchmarks: 신호 수준·수신기 수준 GNSS 스푸핑 벤치마크 조사

접속일: 2026-11-02 (아래 모든 출처 공통). 표기: **확인됨** = 일차 자료를 직접 열어 본 값, **확인 못함** = 일차 자료에서 찾지 못했거나 열지 못함, **추정** = 내가 계산하거나 추론한 값.

한 줄 결론: 해상 + 위도·경도 시계열 + 구간 라벨 + 드리프트 속도 명시를 모두 갖춘 공개 자료는 찾지 못했다. 다만 해상이 아닌 조건을 받아들이면, 보조 검증에 바로 쓸 만한 위치 시계열 공개 자료가 둘 있다(C7 SimulaMet Hugging Face, C9 Sayyaf Zenodo). 단 C9의 열 구성은 파일을 열어 확인해야 한다. 위조 프로파일 참고용으로는 수치가 명시된 C20 Bhatti & Humphreys와 C21 Jammertest 시험 카탈로그가 가장 쓸모 있다.

노션 대조: 「졸업작품 주제 정리」의 데이터 절을 내장 브라우저로 직접 읽었다. 거기에 TEXBAT, OAKBAT, Jammertest, OSNMA, FGI는 없어서 아래 후보와 겹치지 않는다. 겹치는 MARSIM과 IEEE DataPort 항목은 맨 뒤 「기존 후보 보충」에만 적었다. 노션에는 IEEE DataPort 구독을 학교에서 지원하지 않는다고 적혀 있어, 구독형 후보는 이 조건에 맞춰 판단했다.

## TEXBAT, OAKBAT 계열에는 무엇이 들어 있고 위조 유형·드리프트 속도·위치 오프셋이 적혀 있는가

### Takeaway
TEXBAT은 IQ 원시 신호이고 시나리오 표가 공개되어 있으며, 위치 밀기는 2개 시나리오(ds4 정지, ds6 차량)뿐이다. 크기는 600 m로 적혀 있지만 속도는 본문에 없다. OAKBAT은 TEXBAT ds1~ds6과 같은 핵심 변수로 만들었다고 하나, 시나리오 값을 적은 공개 저장소가 현재 비어 있어 수치를 확인하지 못했다.

### Cited Findings
- TEXBAT은 정지·차량 환경에서 녹음한 GPS L1 C/A 위조 신호 6종과 위조 없는 기준 녹음 2종(정지, 차량)으로 이루어진다. 복소 25 Msps, 16비트, 20 MHz 대역이다. — [Humphreys et al., ION GNSS 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)
- 시나리오 요약(같은 논문 Table I): 전력 우위는 dB, 크기는 GB. — [Humphreys et al. 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)

| 시나리오 | 위조 축 | 플랫폼 | 전력 우위 | 크기 |
|---|---|---|---|---|
| 1 Static Switch | 해당 없음 | 정지 | 해당 없음 | 43 |
| 2 Static Overpowered Time Push | 시간 | 정지 | 10 | 42.5 |
| 3 Static Matched-Power Time Push | 시간 | 정지 | 1.3 | 42.6 |
| 4 Static Matched-Power Pos. Push | 위치 | 정지 | 0.4 | 42.6 |
| 5 Dynamic Overpowered Time Push | 시간 | 차량 | 9.9 | 38.9 |
| 6 Dynamic Matched-Power Pos. Push | 위치 | 차량 | 0.8 | 38.9 |

- 위치 밀기는 수신기의 ECEF 위치에 600 m 오프셋을, 시간 밀기는 2 µs(600 m 상당) 오프셋을 서서히 넣는다. 시나리오 4는 Z 좌표로 600 m라고 명시한다. — [Humphreys et al. 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)
- 각 시나리오는 약 7분(420 s)이고 처음 100초에는 위조 신호를 넣지 않았다고 적혀 있다. 그런데 같은 논문의 시나리오 2 설명은 장악이 약 80초에, 시간 끌어내기가 약 115초에 일어났다고 하므로, 시작 시점을 100초로 고정해 라벨을 만들면 안 된다. — [Humphreys et al. 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)
- 논문의 ECEF 위치·시계 그래프는 연구용 수신기(CASES) 출력이다. 저자가 위치 시계열 파일을 함께 제공한다는 언급은 공개 페이지에 없다. — [TEXBAT 페이지](https://radionavlab.ae.utexas.edu/?p=2655)
- TEXBAT 1.1에는 2015년 8월에 추가된 ds7, ds8이 있다. 둘 다 정지 기준 녹음 기반의 전력 정합 시간 밀기이고 ds8은 항법 비트를 실시간 추정한다. 위치 밀기는 아니다. — [TEXBAT 페이지](https://radionavlab.ae.utexas.edu/?p=2655)
- OAKBAT은 ORNL이 만든 RF 녹음 데이터로 GPS, Galileo, 순수 톤 기록 3종의 DOI가 있고, TEXBAT ds1~ds6과 같은 핵심 변수를 쓰며, 메타데이터에 위조 시작 시각·사용 위치·보이는 위성군이 포함된다고 초록이 밝힌다. — [ORNL 논문 기록](https://impact.ornl.gov/en/publications/a-tool-for-furthering-gnss-security-research-the-oak-ridge-spoofi/)
- OAKBAT 조직 페이지는 저장소 하나가 시나리오 파일과 설정을 담는다고 설명하지만, 저장소 자체를 열면 비어 있다고 나온다. — [조직 저장소 목록](https://github.com/orgs/OAKBAT/repositories); [OAKBAT/oakbat](https://github.com/OAKBAT/oakbat)

### Inferences
- 추정: ds4의 Z축 600 m는 오스틴 위도(약 30.3도)에서 위쪽 약 300 m, 북쪽 약 520 m로 나뉜다(내 계산). 위도·경도 평면에서는 약 520 m 움직임으로 보일 것이다.
- 추정: Fig. 20을 읽으면 ds4의 Z 오프셋은 수십 초 사이에 수백 m 늘어나 초당 수 m 수준이다. 팀의 드리프트 0.3~1.5 m/s보다 빠르다. 그림 판독이므로 수치로 인용하면 안 된다.
- 추정: 시나리오 길이 420 s는 팀의 실행 시간 540~800 s보다 짧다.

### Gaps
- TEXBAT의 위치 밀기 속도는 본문에서 찾지 못했다. Fig. 11의 시간 밀기 기울기(약 5 m/s)는 시나리오 2의 그림 값이고 위치 밀기 값이 아니다.
- OAKBAT 시나리오별 오프셋·속도는 확인 못함. ION 논문 본문을 열지 못했고 메타데이터 저장소가 비어 있다.

## Jammertest와 유사 공개 현장 시험에서 무엇이 나왔고 배 위 측정이 있는가

### Takeaway
Jammertest는 주최 측이 시험 계획을 공개하고, 데이터는 참가자들이 각자 낸다. 위치 시계열까지 있는 공개본은 2024년(C9, C10)과 2025년(C7) 것이 있다. 배 위 위조 측정을 공개 데이터로 확인한 사례는 찾지 못했다. 카탈로그에 선박 시나리오 항목은 있지만 2025년 송신 계획에는 없고, 2026년 웹사이트의 Polarlys 언급은 시험이 아니라 복귀 교통편이었다.

### Cited Findings
- 시험 카탈로그는 누적 문서이고 실시하지 않는 시험도 포함한다. 저장소 라이선스는 MIT이며 파일은 2025, 2026년 것이다. — [NPRA jammertest-plan](https://github.com/NPRA/jammertest-plan)
- 2025 카탈로그의 위조 3그룹에 선박 시나리오(Sailing, route 5, Bleik 항구 출발, 시작 지점 선박이 일관된 신호를 보도록 지연 보정)와, 5분 정지 뒤 위치·시간이 서서히 변하는 드리프트 시험 2종이 있다. 두 드리프트 시험 모두 속도 수치가 없다. — [testcatalog2025.json](https://raw.githubusercontent.com/NPRA/jammertest-plan/main/testcatalog2025.json)
- 2025 송신 계획에서 드리프트 시험은 2025-09-17 19:00~22:00에 2.3.17(비고: 2.3.16 또는 2.3.17)로 잡혀 있다. 같은 PDF에서 sail, ship 문자열은 찾지 못했다. — [Transmissionplan-2025.pdf](https://raw.githubusercontent.com/NPRA/jammertest-plan/main/Transmissionplan-2025.pdf)
- 2025 카탈로그의 이동식 위조기 그룹에는 정지 차량에서 위치만 35 km/h로 이동, 시속 35 km로 달리는 중 70N 10E로 갑자기 점프, 위조 위치가 도로에서 서쪽으로 벌어지는 드리프트, 50초 동안 100 km/h로 가속하는 시험이 있다. 다른 그룹에는 3 m/s 원형 위조 경로가 있다. — [testcatalog2025.json](https://raw.githubusercontent.com/NPRA/jammertest-plan/main/testcatalog2025.json)
- Jammertest 웹사이트에는 결과·데이터 페이지가 없고 데이터 쪽 링크는 GitHub 시험 계획뿐이다. — [jammertest.no](https://jammertest.no/)
- 2025 카탈로그의 재밍 13그룹은 페리 같은 배 위에 재머를 둔 시험이다. 위조가 아니라 범위 밖이다. — [testcatalog2025.json](https://raw.githubusercontent.com/NPRA/jammertest-plan/main/testcatalog2025.json)
- 2026년 9월 19일 게시글의 Polarlys는 장비와 인원이 트론헤임으로 돌아가는 운송편이다. 시험이 아니다. — [Jammertest 게시글](https://www.jammertest.no/wishing-you-safe-travels/)
- Jammertest 2024 차량 데이터(VAARA)의 메타데이터에는 Sea Spoofing이라는 시험이 있다. 다만 위조 위치가 바다로 표시된 것이고 수신기는 차량이다. — [VAARA 메타데이터](https://raw.githubusercontent.com/UniVaasaDigiEco/VAARA/main/Jammertest_metadata.md)
- 해상 현장 측정의 일차 기록으로는 Stanford 논문이 있다. 하이파 항로 선박에 u-blox F9P 2대를 달아 2024년 여름 측정했고, 해안 약 10 km에서 위치가 베이루트 공항으로 점프했다. 공개 여부 문구는 본문에서 찾지 못했다. — [Kriezis et al., ION ITM 2025](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Kreizis_ION_ITM_2025_Real_World_Spoofing_Detection.pdf)
- GPSPATRON은 2025년 6~10월 발트해 남부 연구선 측정을 보고했다. 재게재 기사만 읽었고 기사에는 공개 여부가 없다. — [Hellenic Shipping News 재게재](https://www.hellenicshippingnews.com/?p=1115146)

### Inferences
- 추정: IEEE DataPort판(C8)의 Ferry 파일은 안도야를 오가는 일반 페리 이동 기록일 가능성이 있다. 그 안에 위조 구간이 있는지는 알 수 없다.
- 추정: 공개 데이터 중 드리프트 위치 시계열에 가장 가까운 것은 C7의 2025-09-17 저녁 구간이다. 다만 측정 노드가 그 시간에 켜져 있었는지 데이터를 내려받지 않고는 확인할 수 없다.

### Gaps
- Jammertest 2022 논문의 공개 데이터 목록과 문의처는 확인 못함. 본문을 여는 경로가 모두 막혔다(검색 기록 참조).
- 2026년 일정표에 선박 위조 시험이 있었는지, 2026년 데이터가 나왔는지는 확인 못함.
- Fraunhofer의 Jammertest 2025 Innosense·CRPA 데이터는 검색 요약만 봤고 GitLab 접속이 거부되어 열지 못했다.
- PntGuard의 Jammertest 시험 주장은 벤더 보도 요약만 봤고 측정값은 찾지 못했다.

## 스마트폰·저가 수신기 로그나 OSNMA 위조 시험 중 위치 출력이 공개된 것이 있는가

### Takeaway
저가 수신기는 있다(C7, C8, C9, C10). 스마트폰은 VAARA의 mobile 폴더에 NMEA 형식 로그가 공개되어 있다(폰 기록이라는 것은 추정). OSNMA 쪽은 IQ만 공개되어 있어 위치를 직접 받을 수 있는 자료는 찾지 못했다.

### Cited Findings
- VAARA의 `2024-09-10/Test_1/mobile1a`에는 `gnss_log_*.nmea`, `.24o`, `.txt.xz`, `nmea.csv`가 있고, 같은 시험 폴더에 `.ubx.xz`가 있다. — [mobile1a](https://github.com/UniVaasaDigiEco/VAARA/tree/main/2024-09-10/Test_1/mobile1a); [Test_1](https://github.com/UniVaasaDigiEco/VAARA/tree/main/2024-09-10/Test_1)
- Sayyaf 등의 Zenodo 자료는 시나리오마다 `nav_pvt.csv`, `rinex.csv`, `mon_rf.csv`, `.ubx`를 담는다. 위조 시나리오 8개 중 3개가 이동 수신기다. — [README](https://zenodo.org/records/15911589/files/README.md)
- 이 자료가 u-blox ZED-F9P 기록임은 이를 인용한 논문에서 확인했다. — [Baweja, arXiv 2606.24210](https://arxiv.org/pdf/2606.24210)
- KTH의 Jammertest 2024 스마트폰 측정은 주행 궤적 68개, 1 Hz RINEX 기록, ZED-F9P 기준 위치로 구성되지만, 논문과 arXiv 페이지에서 공개 링크를 찾지 못했다. — [Liu & Papadimitratos](https://arxiv.org/pdf/2505.09743); [arXiv 초록](https://arxiv.org/abs/2505.09743)
- FGI OSNMA는 맑은 하늘 460 s와 Jammertest 2023 시험 17.1.6 재생 740 s의 IQ 파일이다. FGI-GSRx로 처리하도록 되어 있다. — [research.fi 기록](https://research.fi/en/results/dataset/09dc5c1b-933d-4efd-aa66-be2c07fab3b3)
- FGI-GSRx는 사후 처리 소프트웨어 수신기이고 PVT와 RINEX 3.04를 출력한다. — [FGI-GSRx](https://github.com/nlsfi/FGI-GSRx)

### Inferences
- 추정: `gnss_log_*` 파일 이름은 Android GNSSLogger 형식이고, 검색 요약에도 폰이 포함된다고 나오므로 mobile 폴더는 스마트폰 기록일 것이다.
- 추정: `nav_pvt.csv`는 u-blox NAV-PVT 메시지를 CSV로 푼 것이므로 시각·위도·경도가 있을 것이다. README에는 열 이름이 없어 확인이 필요하다.
- 추정: OSNMA 인증 유무를 위치 시계열과 짝지으려면 FGI 데이터를 팀이 직접 처리해야 한다.

### Gaps
- OSNMA 위조 시 인증·비인증 위치 편차를 다룬 FGI 논문([MDPI](https://mdpi.com/2673-4591/88/1/58), [Sciforum](https://sciforum.net/paper/view/20530))은 접속이 거부되어 검색 요약만 봤다. 수치 인용 불가.
- Politecnico di Torino와 Android 위조 연구의 데이터 공개 여부는 확인 못함. 저장소 접근이 403이었다.

## 신호 수준 자료에서 위치 시계열을 얻으려면 무엇이 필요하고 학생 팀에 현실적인가

### Takeaway
방법은 소프트웨어 수신기로 IQ를 사후 처리하는 것이고, 공개 도구는 있다. 그러나 팀 목적(보조 검증)에는 비용이 크다. 위치 시계열이 이미 있는 C7, C9를 먼저 쓰고, IQ는 TEXBAT ds4·ds6만 선택 과제로 두는 편이 맞다고 판단한다(추정).

### Cited Findings
- GNSS-SDR의 파일 입력은 16비트 교차 IQ를 `item_type=ishort`로 읽고 표본 주파수 지정이 필수다. — [GNSS-SDR Signal Source](https://gnss-sdr.org/docs/sp-blocks/signal-source/)
- GNSS-SDR PVT 블록은 NMEA, KML, GPX, GeoJSON, RINEX를 출력하고 출력 주기 기본값은 500 ms다. — [GNSS-SDR PVT](https://gnss-sdr.org/docs/sp-blocks/pvt/)
- TEXBAT 파일은 16비트 IQ 이진 표본이고 시나리오별 XML이 재생 변수를 담는다. 논문은 NI PXIe-5673E 벡터 신호 발생기로 재생했다. — [Humphreys et al. 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)
- 전력이 비슷한 시나리오에서는 일부 채널이 진짜 신호에 남아 위치가 설계 오프셋과 다르게 흔들린다. 논문의 시나리오 4가 그 예다. — [Humphreys et al. 2012](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf)
- FGI-GSRx는 MATLAB 기반이고 GPL-3.0이다. Parallel Computing Toolbox는 병렬 추적을 쓸 때만 필요하다고 적혀 있고, 필수 MATLAB 버전은 페이지에 없다. — [FGI-GSRx](https://github.com/nlsfi/FGI-GSRx); [논문 기록](https://researchportal.tuni.fi/en/publications/an-open-gnss-spoofing-data-repository-characterization-and-impact/)

### Inferences
- 추정: TEXBAT은 표본당 4바이트이므로 초당 100 MB, 420 s면 42 GB로 Table I와 맞는다. 6개 시나리오 합계는 248.5 GB, ds4·ds6과 기준 녹음 2개면 약 160 GB다.
- 추정: 필요한 작업은 저장 공간 확보, 수신기 설정 맞추기, NMEA 파싱, 1 s 재표본, 기준 녹음으로 참값 만들기 순서다. 도구 경험이 있는 한 명이 집중하면 가능하지만, 위치 궤적이 수신기 구현에 따라 달라져 결과 해석에 시간이 더 든다.
- 추정: 물리 재생 경로(벡터 신호 발생기 + 실제 수신기)는 장비가 없으면 현실적이지 않다.
- 추정: 본 프로젝트 탐지기는 추측 항법 예측이 필요하다. ds6은 기준 녹음의 위치를 참값으로 쓸 수 있으나 독립 속도·방위 센서가 없어 탐지기를 그대로 검증하지는 못한다. 정지 시나리오는 예측 위치를 고정값으로 두면 된다.

### Gaps
- GNSS-SDR이나 FGI-GSRx로 TEXBAT을 처리하는 공식 절차서는 찾지 못했다. 처리 시간과 성공률은 확인 못함.

## 후보별 기록

### Takeaway
가장 쓸모 있는 순서는 C7, C9, C10(라이선스 확인 조건), C12(정상 기준선), C20·C21(프로파일 참고), C1(선택)이다. 나머지는 위치가 없거나, 위치 변화가 없거나, 접근이 막혀 있다.

### Cited Findings

#### 신호 수준

**C1. TEXBAT** — [페이지](https://radionavlab.ae.utexas.edu/?p=2655), 제공 UT Austin Radionavigation Lab
- 형태: 확인됨, IQ 원시 신호([논문](https://radionavlab.ae.utexas.edu/images/stories/files/papers/tbION_for_distribution.pdf))
- 라벨: 파일 구간 표시 없음. 시나리오 단위와 대응 기준 녹음으로 구분. 시작 시각은 시나리오별로 다름(첫 절 참조)
- 시계열: 없음. 소프트웨어 수신기로 생성해야 함
- 위조 유형·크기: 확인됨, 위치 밀기 600 m, 시간 밀기 2 µs. 속도는 확인 못함
- 해양: 아님. 건물 설치 안테나(정지), 오스틴 주행 차량
- 크기: 확인됨, 시나리오당 38.9~43 GB
- 라이선스: 확인됨, 연구 목적 무료 사용·수정 허용, 재배포 자제 요청, 보증 없음
- 접근: 페이지는 직접 다운로드로 안내. [구 경로](https://radionavlab.ae.utexas.edu/datastore/texbat/)는 rnl-data 호스트로 이동하며, 그 호스트는 내 도구로 열리지 않아 작동 여부 확인 못함
- 쓸모: 프로파일 참고, ds4·ds6은 선택적 보조 검증. 속도가 팀 범위보다 빠르고 처리 비용이 큼

**C2. OAKBAT** — [GPS 기록](https://impact.ornl.gov/en/datasets/oak-ridge-spoofing-and-interference-test-battery-oakbat-gps/), [DOI 기록](https://doi.ccs.ornl.gov/dataset/d21dfe58-3af9-5ed8-9c97-693c12045aee), 제공 ORNL
- 형태: 확인됨, RF 이진 파일
- 라벨: 메타데이터에 위조 시작 시각 포함이라고 초록에 적힘. 실제 파일 확인 못함
- 시계열: 없음. 생성 필요
- 위조 유형·크기: TEXBAT ds1~ds6과 같은 핵심 변수. 수치 확인 못함
- 해양: 확인 못함. 시뮬레이터 시나리오 파일이 언급되어 있어 추정상 실측 해상 아님
- 크기: 확인 못함
- 라이선스: 확인 못함. ORNL 페이지는 사이트 내용 권리 유보만 명시
- 접근: 확인됨, Globus 다운로드. 로그인 필요 여부 확인 못함
- 쓸모: 현재로서는 사용 불가. 시나리오 메타데이터가 비어 있음

**C3. FGI-SpoofRepo** — [research.fi 기록](https://research.fi/en/results/dataset/367379a8-7d78-4b08-91f0-8027ce7a621b), 제공 FGI, DOI 10.23729/7a648509-2ca8-4a7d-8223-0b429182f857
- 형태: 확인됨, 실측 IQ. GPS L1/L5, Galileo E1/E5a. 26 MHz, 8비트(L1/E1 실수, L5/E5a 복소)
- 라벨: 시나리오 폴더 단위(TG_SFMC, TG_DFMC, UT_DFMC, Meaconing_DFMC)
- 시계열: 없음. 저장 파일은 IQ
- 위조 유형·크기: 시간 동기·비동기·미코닝. 시간 동기 위조가 위치 해를 자연스럽게 장악한다고 초록에 적힘([기록](https://researchportal.tuni.fi/en/publications/an-open-gnss-spoofing-data-repository-characterization-and-impact/)). 오프셋 값 확인 못함
- 해양: 아님. 전 시나리오 정지 수신기(좌표 60.18226, 24.82844)
- 길이·크기: 370 s 3개, 470 s 1개. 전체 크기 확인 못함. 추정 370 s DFMC 1개 약 29 GB
- 라이선스: 충돌. 같은 DOI가 [이 기록](https://research.fi/en/results/dataset/367379a8-7d78-4b08-91f0-8027ce7a621b)은 Other, [다른 기록](https://research.fi/en/results/dataset/72849149-10a9-4622-b497-98d4290f9c5f)은 CC BY 4.0
- 접근: Open, Fairdata IDA/Etsin. 인용 논문 지정
- 쓸모: 사용 비권장. 정지 수신기이고 길이가 짧음

**C4. FGI OSNMA** — [research.fi 기록](https://research.fi/en/results/dataset/09dc5c1b-933d-4efd-aa66-be2c07fab3b3), DOI 10.23729/9559efea-22fc-48ac-8de4-c4d1cba367be
- 형태: 확인됨, IQ. 26 MHz, 8비트 실수
- 라벨: 파일 단위(청정 460 s, 위조 740 s)
- 시계열: 없음
- 위조 유형·크기: Jammertest 2023 시험 17.1.6 재생. 위치 변화량 확인 못함
- 해양: 아님. 청정 시나리오는 정지 확인됨, 위조 시나리오는 재생 녹음이고 플랫폼 확인 못함
- 크기: 확인 못함. 추정 12 GB, 19 GB
- 라이선스: 위 기록은 Other로 표시. CC BY 4.0이라는 다른 기록은 내용이 맞지 않아 신뢰 못함
- 접근: Open
- 쓸모: 범위 밖에 가까움. OSNMA 연구용

**C5. FGI Jammer Test 2023** — [research.fi 기록](https://research.fi/en/results/dataset/2eee8cfd-db00-4e46-bd62-d7632c09c700), DOI 10.23729/fd-06d27736-45cb-3ca2-aff8-725d42c6caeb
- 형태: 확인됨, LabSat 3 IQ. 30.69 MHz 복소
- 라벨: 시나리오 폴더 단위
- 시계열: 없음
- 위조 유형·크기: 비일관 896 s(JT23_16.1.1), 일관 1174 s(JT23_17.1.6). 드리프트·점프 여부와 크기 확인 못함
- 해양: 아님. 안도야 현장. 정지·이동 여부 확인 못함
- 크기: 확인 못함
- 라이선스: 확인됨, CC BY 4.0
- 접근: Open
- 쓸모: 길이는 팀 실행 시간을 덮지만 위치 변화 정보가 없어 사용 비권장

**C6. Tuni2025** — [GPS v11](https://zenodo.org/records/17249795), [GPS v10](https://zenodo.org/records/17249727), [GPS v4](https://zenodo.org/records/15623460), [Galileo v7](https://zenodo.org/records/15490403), 제공 Tampere University
- 형태: 확인됨, 시뮬레이터 위조 실험실 IQ. 50 MSps, 32비트 float
- 라벨: 시나리오 파일 단위
- 시계열: 없음
- 위조 유형·크기: 정지, 참위치 공격, 위조기 개수 변화, SS-33 지연 주입. 거짓 위치·동적 위조는 요청 시 제공
- 해양: 아님. 실험실
- 크기: 버전당 파일 하나, 30~40 GB
- 라이선스: 확인됨, CC BY 4.0
- 접근: Open
- 쓸모: 사용 불가. 위치 변화가 없는 시나리오로 보임(추정)

#### 수신기 출력·위치 궤적

**C7. SimulaMet gnss-nmea-jammertest25** — [Hugging Face](https://huggingface.co/datasets/SimulaMet/gnss-nmea-jammertest25), 제공 SimulaMet
- 형태: 확인됨, NMEA에서 만든 CSV(`gps.csv`, `constellation.csv`)
- 라벨: 파일 안에는 없음. [학습 코드 저장소](https://github.com/simula/icl-gnss26)의 `data/schedule/*.json`으로 시간 구간에 부여. 정상·재밍·위조 3분류, test_id 첫 숫자가 클래스([const.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/const.py), [utils.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/utils.py))
- 시계열: 확인됨, `ts`(ms), `latitude`, `longitude`, `altitude`, `speed_knots`, `course`, DOP 등. 카드에는 주기 없음. 코드는 1초로 집계([preprocess.py](https://raw.githubusercontent.com/simula/icl-gnss26/main/preprocess.py))
- 위조 유형·크기: 카드에 없음. [2025-09-17 일정](https://raw.githubusercontent.com/simula/icl-gnss26/main/data/schedule/2025-09-17.json)에 위치 점프 2.2.x, 드리프트 2.3.17이 있음. 속도 수치 없음
- 해양: 추정상 아님. 카드에는 플랫폼 표시 없음
- 크기: 확인됨, 262 MB, gps 약 133만 행
- 라이선스: 확인됨, CC BY 4.0
- 접근: 카드에 게이트 표시 없음. 데이터 뷰어는 오류가 나서 행을 확인 못함
- 쓸모: 보조 탐지기 검증 1순위. 일정 시각의 시간대, 측정 노드의 위치와 동작 시간을 먼저 확인해야 함

**C8. SimulaMet Jammertest 2025 NMEA-derived dataset** — [IEEE DataPort](https://ieee-dataport.org/documents/simulamet-jammertest-2025-nmea-derived-dataset), DOI 10.21227/a7v4-xw11
- 형태: 확인됨, CSV, JSON. Sierra, Quectel, u-blox 수신기
- 라벨: `data_intervals.csv`와 이벤트별 파일 이름(Spoofing, DriveAndSpoofing, Ferry 등)
- 시계열: 열과 주기는 페이지에 없음. 문서 .docx는 공개 링크가 있으나 열지 않음
- 위조 유형·크기: 시간 위조, 미코닝, 재밍. 위치 수치 없음
- 해양: 일부. 차량, 페리, 정지 혼합. 파일별 플랫폼 확인 못함
- 크기: 파일당 약 0.5~242 MB. 합계 확인 못함
- 라이선스: 확인 못함
- 접근: 구독·로그인 필요. 유료 취급
- 쓸모: 현재 사용 불가. 노션 기준 학교 구독 지원이 없음. Ferry 기록이 필요하면 저자 문의 후보

**C9. GNSS dataset under jamming, spoofing, and meaconing conditions (JammerTest 2024)** — [Zenodo](https://zenodo.org/records/15911589), 제공 Université Gustave Eiffel, v3
- 형태: 확인됨, UBX, RINEX, PVT CSV, RF 감시 CSV
- 라벨: 확인됨, 폴더가 공격 유형·수신기 상태·전력·대역 구분. `scenario.json`에 메타데이터. 시나리오 내부 구간 표시는 확인 못함
- 시계열: `nav_pvt.csv` 존재 확인됨. 열과 주기는 확인 못함. 위도·경도 포함은 추정
- 위조 유형·크기: 위조 8개(이동 3, 정지 5), 위조+재밍 4개. 드리프트·점프 구분과 수치 확인 못함
- 해양: 아님. 정지·이동 수신기, 이동 플랫폼 종류 확인 못함
- 길이·크기: 위조 세션 15개 합계 219.5분, 이동 64분. 파일 375.3 MB
- 라이선스: 확인됨, GPL-3.0-or-later. 데이터 재배포 시 조건 검토 필요(추정)
- 접근: Open
- 쓸모: 보조 탐지기 검증 2순위. 추정 평균 세션 약 14.6분으로 팀 실행 시간을 덮음

**C10. VAARA** — [GitHub](https://github.com/UniVaasaDigiEco/VAARA), 제공 University of Vaasa
- 형태: 확인됨, `.ubx.xz`, `.nmea`, `nmea.csv`, RINEX `.24o`
- 라벨: 확인됨, [메타데이터](https://raw.githubusercontent.com/UniVaasaDigiEco/VAARA/main/Jammertest_metadata.md)에 시험 ID, 시작·종료 시각(UTC, CET), 메모. 데이터와는 시각으로 대조
- 시계열: `nmea.csv` 존재 확인됨. 열과 주기 확인 못함
- 위조 유형·크기: 확인됨, 고정 위조 위치, 정지 수신기의 동적 위조 위치, 바다 위 위치 표시 시험. 일부 의사거리 오차 9 ns/s 표기
- 해양: 아님. 차량
- 크기: 확인 못함
- 라이선스: 확인 못함. 저장소 첫 화면에 표시 없음
- 접근: 공개 저장소
- 쓸모: 보조 검증 3순위. 라이선스를 먼저 저자에게 확인해야 함

**C11. NAVITEC 2024 Resilient GNSS Challenge** — [DLR 기록](https://elib.dlr.de/216670), [JRC 기록](https://publications.jrc.ec.europa.eu/repository/handle/JRC143082), 제공 ESA
- 형태: 확인됨, RINEX 관측값만 참가자에게 제공. 100 TB 넘는 IQ는 비공개
- 라벨: 도전과제 문제 단위
- 시계열: 없음. RINEX에서 계산 필요
- 위조 유형·크기: 정지 수신기·드론 동역학 위조, 정지 후 약 40 km/h로 움직이는 이동 위조기
- 해양: 아님
- 크기: 확인 못함
- 라이선스: 확인 못함
- 접근: 공개되었다고 적혀 있으나 다운로드 링크를 찾지 못함
- 쓸모: 현재 사용 불가

**C12. GNSSLogger multi-modal traces** — [Zenodo](https://zenodo.org/records/14712684), [README](https://zenodo.org/records/14712684/files/README.txt), 제공 Medina & Lohan
- 형태: 확인됨, NMEA, 원시 TXT, RINEX, KML
- 라벨: 없음. 위조 없는 자료(비행 폴더만 불확실)
- 시계열: NMEA 있음. 주기 확인 못함
- 위조 유형·크기: 해당 없음. 위조 모델링은 관련 논문에 있고 파일에는 없음
- 해양: 일부. Ferry 폴더 포함, 그 외 차량·보행·비행 등
- 크기: 확인됨, 141.4 MB
- 라이선스: 확인됨, CC BY 4.0
- 접근: Open
- 쓸모: 위조 라벨은 없지만 실제 해상 GPS 잡음을 볼 수 있어 오탐 기준선으로 유용(추정)

**C13. GNSS Dataset (with Interference and Spoofing) Part I~V** — [Part I](https://data.mendeley.com/datasets/ccdgjcfvn5), [Part IV](https://data.mendeley.com/datasets/jxxcyknzwb/1), 제공 Yunnan University
- 형태: 수신기 관측값, 실시간 위치·DOP 포함이라고 적힘. 파일 형식은 확인 못함
- 라벨: 정상·재밍·위조 구분은 언급되나 방식 확인 못함
- 시계열: 위치 포함 확인됨. 주기 확인 못함
- 위조 유형·크기: HackRF One 위조. 위치와 경로 확인 못함
- 해양: 아님. 건물 5층 고정 수신기
- 크기: 확인 못함
- 라이선스: 확인됨, CC BY 4.0(Part I, IV)
- 접근: 공개 페이지. 파일 목록은 페이지에서 보이지 않음. Part II, III, V는 열지 않음
- 쓸모: 정지 수신기 보조 검증 후보. 다만 형식 확인 전에는 우선순위 낮음

**C14. GATEMAN D8.2** — [Zenodo](https://zenodo.org/record/3532660), 제공 GATEMAN 프로젝트(작성자 Alberto de la Fuente de la Fuente 외)
- 형태: 확인됨, 위조 시험은 `.sbf`, 일부 `.iq`, GNU Radio 파일
- 라벨: 시험 번호 단위(1, 5 정지, 2, 4, 6, 29 이동)
- 시계열: 확인 못함. SBF는 PVT 블록 포함 가능(추정)
- 위조 유형·크기: 확인 못함. 보고서 PDF가 zip 안에 있음
- 해양: 페이지 기준 아님. 지상 이동
- 크기: 확인됨, 15.6 GB
- 라이선스: 확인됨, CC BY 4.0
- 접근: Open
- 쓸모: 판단 보류. 15.6 GB zip을 받아야 내용을 알 수 있음

**C15. UAV Attack Dataset** — [IEEE DataPort](https://ieee-dataport.org/open-access/uav-attack-dataset)
- 형태: 확인됨, PX4 ULOG, CSV
- 라벨: 정상 비행과 공격 비행 쌍. 세부 라벨 확인 못함
- 시계열: ULOG 안의 위치 필드는 추정
- 위조 유형·크기: 시뮬레이션 주입과 HackRF 실측. 수치 확인 못함
- 해양: 아님. 항공(드론)
- 크기: 확인됨, 683.88 MB
- 라이선스: 확인 못함
- 접근: 충돌. 무료 계정으로 가능하다는 문구와 구독 필요 문구가 함께 있음
- 쓸모: 참고 수준

**C16. A DATASET for GPS Spoofing Detection on UAS / Autonomous Vehicles** — [Mendeley](https://data.mendeley.com/datasets/z7dj3yyzt8/3), [IEEE DataPort](https://ieee-dataport.org/documents/dataset-gps-spoofing-detection-autonomous-vehicles)
- 형태: 확인됨, 8채널 13개 특징의 표 형식
- 라벨: 공격 유형 3종과 정상
- 시계열: 위도·경도 언급 없음
- 위조 유형·크기: 공격은 시뮬레이션. 위치 수치 없음
- 해양: 아님. 차량·건물에서 수집
- 크기: IEEE판 246.57 MB
- 라이선스: Mendeley판 CC BY 4.0, IEEE판 표시 없음
- 접근: Mendeley 공개, IEEE 구독
- 쓸모: 사용 불가. 위치 기반 탐지기와 입력이 다름

**C17. Liu & Papadimitratos Jammertest 2024 Android traces** — [논문](https://arxiv.org/pdf/2505.09743)
- 형태: 스마트폰 RINEX·원시 로그
- 라벨: 논문상 일부 시점만 위조. 공개 라벨 없음
- 시계열: 1 Hz 기록 확인됨
- 위조 유형·크기: 위치 점프, 모의 주행, 비행 위조 포함
- 해양: 아님. 차량 궤적 68개
- 크기, 라이선스: 확인 못함
- 접근: 공개 링크 찾지 못함
- 쓸모: 현재 사용 불가. 저자 문의 후보

**C18. Stanford 동지중해 선박 측정** — [논문](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Kreizis_ION_ITM_2025_Real_World_Spoofing_Detection.pdf)
- 형태: u-blox F9P 측정. 공개 형식 확인 못함
- 라벨: L5 위치를 기준값으로 사용
- 시계열: 논문에 PVT 위도 그래프 있음. 파일 공개 확인 못함
- 위조 유형·크기: 확인됨, 점프. 수초 안에 수 km 이동, 위치가 베이루트 공항으로 이동. 해안 약 10 km에서 첫 관측
- 해양: 예
- 크기, 라이선스: 확인 못함
- 접근: 공개 문구 없음
- 쓸모: 점프 프로파일 참고. 해상 실제 자료로는 가장 가까워 저자 문의 가치가 있음

**C19. 기타 확인 불가 항목**
- [Mouzai & Riahla 2025](https://dspace.univ-boumerdes.dz/items/b7b026b4-75e0-4c32-a37f-47a65a3db683/full): UAV 시계열 데이터 논문. 저장소에 데이터 파일이 없고 공개 여부 확인 못함.
- [GoJek Fake GPS Detection](https://www.kaggle.com/c/dsbootcamp10/data): Kaggle 페이지가 제목만 읽혔다. 앱 수준 가짜 위치 탐지로 보여 사용 불가(추정).
- [FGI BorderJam](https://www.maanmittauslaitos.fi/en/node/17698): 재밍 전용이라 범위 밖.

#### 위조 프로파일 참고 자료(데이터셋 아님)

**C20. Bhatti & Humphreys, 2017 요트 실험** — [논문](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf)
- 노션이 인용한 2013년 실험의 원 논문이고, 아래 수치는 노션에 없다.
- 확인됨: 65 m 요트, 공칭 15노트. 1단계 교차 항로 속도 0.5 m/s와 최대 가속 0.03 m/s², 2단계는 200 m에서 2 m/s와 0.1 m/s², 3단계는 700 m에서 평행 항로로 전환.
- 확인됨: GPS 위치와 자이로 방위를 파일로 기록해 사후 분석했고, 1단계는 탐지되지 않았다. 논문의 시뮬레이션은 0.1~1 m/s를 최악 공격 범위로 다룬다.
- 저자들은 GNSS와 표준 추측 항법 장비만으로는 해류처럼 보이는 미세 위조를 탐지하기 어렵다고 본다.
- 공개 데이터: 확인 못함.
- 쓸모: 프로파일 참고 1순위. 팀의 0.3~1.5 m/s 범위와 직접 겹친다. 추정: 0.5 m/s로 200 m까지 400 s이므로 팀 실행 시간 안에 들어온다.

**C21. Jammertest 시험 카탈로그와 송신 계획** — [저장소](https://github.com/NPRA/jammertest-plan), MIT
- 확인됨: 점프(대·소), 모의 주행, 선박·드론·헬기 경로, 드리프트, 이동식 위조기 시험의 정의와 좌표. 속도는 일부만 명시(35 km/h, 100 km/h, 3 m/s).
- 쓸모: 프로파일 분류 참고, C7·C9·C10 라벨 대조. 드리프트 속도 수치가 없어 팀 값의 근거로는 쓸 수 없다.

**C22. GPSPATRON 발트해 보고** — [재게재 기사](https://www.hellenicshippingnews.com/?p=1115146)
- 확인됨: 위조와 다른 위성군 재밍이 결합된 사건 기록. 원문 보고서와 데이터는 찾지 못함.
- 쓸모: 실제 해상 사건 맥락 참고만 가능.

### Inferences
- 추정: 어떤 후보에도 독립 속도·방위 입력이 없다. C7의 `speed_knots`, `course`도 같은 GNSS 출력이라 위조 영향을 받는다. 그래서 실제 검증은 정지 수신기(예측 위치 고정), 또는 위조 직전 속도와 방위를 유지해 예측하는 방식으로 축소된다. 이 한계는 결과와 함께 적어야 한다.
- 추정: 공개 데이터에서 드리프트 속도가 필요하면 C7의 해당 구간에서 팀이 직접 기울기를 재야 한다. 이 값은 고정 수신기 기준 측정이고 카탈로그의 명시값이 아니다.
- 추정: 데이터 파일을 받기 전에 C7과 C9의 라이선스 표기를 팀이 다시 확인해야 한다. 나는 파일을 내려받지 않았다.

### Gaps
- C7, C9, C10의 실제 열 구성, 주기, 드리프트 구간 존재 여부는 데이터 파일을 열어야 확정된다.
- 카탈로그 번호 체계가 연도별로 달라 보인다. VAARA의 2.6.x는 2024년 Annex 2.3.x와 연결되므로, 2024년 자료를 2025년 카탈로그로 바로 대조하면 안 된다.
- C9의 Scenario_ID가 Jammertest 시험 ID인지는 [인용 논문](https://arxiv.org/pdf/2606.24210)이 2.1.1, 3.1.1을 쓴다는 점에서 추정만 가능하다.

## 기존 후보 보충

- **MARSIM(Zenodo)**: 노션의 확인 못한 항목 중 시나리오 수와 위조 유형은 여전히 못 찾았다. 새로 확인한 사실: 시나리오는 각 120 s이고 선박 한 척이 고정 지점에서 북쪽으로 등속 항해한다([v1 기록](https://zenodo.org/records/8202802)). 최신 링크에서는 v2, 총 560.4 MB, `dataset.tar.bz2` 560.2 MB, `parameter_space.png`, `README.md`가 보인다([최신판](https://zenodo.org/records/8202802/latest)). 추정: 120 s는 팀 실행 시간 540~800 s보다 훨씬 짧아 탐지 지연 검증에 제한이 크다.
- **IEEE DataPort 구독 데이터셋**: 노션 항목이 [Synthetic GPS Dataset for AI-Based Spoofing Detection on MASS](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships)와 같은 것이라는 전제(추정)로 적는다. DOI 10.21227/9zcb-qb02, 파일은 각각 1 MB 미만이다. 노션의 확인 못한 항목인 위조 생성 방식은 페이지와 [공개 GitHub](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS) README에 없고, README는 Spoofing Generator가 있다고만 말한다. 저장소의 노트북을 읽으면 구독 없이 생성 방식을 알 수 있을 가능성이 있다(추정). 라이선스 표시는 없다.

## 검색 기록

**노션 대조**
- 내장 브라우저로 노션 페이지를 새 탭에서 열었으나 Pane이 숨겨져 있어 제목만 렌더링됐다. 이미 열려 있던 탭에서 본문 5,711자를 읽어 데이터 절을 확인했다. 내가 연 탭은 닫았다.

**검색어와 결과**
- TEXBAT Texas Spoofing Test Battery dataset: UT 페이지와 인용 논문 확인.
- OAKBAT Oak Ridge spoofing and interference test battery: ORNL 기록 확인.
- OAKBAT dataset scenarios ds1 ds6 position push simulator Spirent time push OSTI: 시나리오 값 못 찾음.
- Jammertest dataset open data Norway GNSS spoofing: VAARA, FGI, Fraunhofer 단서.
- Jammertest boat vessel measurements GNSS spoofing maritime receiver sea trial: Jammertest 선박 측정 공개본 못 찾음. 벤더 보도, 발트해 기사, 2016년 DLR 재밍 기록만 나옴. DLR 기록은 재밍이라 열지 않음.
- Jammertest 2024 dataset receiver logs u-blox spoofing public data repository: Baweja 논문으로 C9 발견.
- Evang Jammertest 2025 GNSS time instability NMEA IoT paper dataset: C7, C8 발견.
- "GNSS Jamming and Spoofing Detection Using NMEA Data" Mekrache Evang: 논문 본문 못 찾음.
- smartphone GNSS spoofing dataset raw measurements public: 공개 스푸핑 스마트폰 데이터 못 찾음. Medina & Lohan 발견.
- Android smartphone GNSSLogger spoofed traces dataset GitHub Jammertest: C17 확인, 공개 링크 없음.
- OSNMA spoofing test dataset public: FGI OSNMA 외 없음.
- OSNMAlib Jammertest spoofing Septentrio SBF dataset OSNMA results position: 공개 위치 출력 못 찾음.
- GNSS spoofing dataset Zenodo receiver logs NMEA labelled: Tuni2025, SimulaMet 단서.
- GPS spoofing dataset Kaggle labelled UAV, GPS spoofing dataset Kaggle(kaggle.com 한정): Kaggle에 GNSS 위조 데이터 못 찾음. 얼굴 위조와 GoJek뿐.
- IEEE DataPort GPS spoofing open access dataset receiver, [gps-spoofing 키워드 페이지](https://ieee-dataport.org/keywords/gps-spoofing): 2건 표시. 위조 데이터셋 전체 목록은 아님.
- FGI-SpoofRepo GNSS spoofing dataset Etsin research.fi: 기록 2개 발견, 라이선스 충돌.
- Politecnico di Torino OR DLR OR Chalmers GNSS spoofing recordings open dataset I/Q Galileo: 세 기관의 자료 못 찾음. 이 한 번의 통합 검색만 했으므로 없다는 뜻은 아니다.
- TEXBAT GNSS-SDR position solution processing tutorial spoofing software receiver: 공식 절차서 못 찾음.
- autonomous surface vessel GPS spoofing experiment field data open dataset: 공개 현장 데이터 못 찾음. Stanford 논문 발견.
- Bhatti Humphreys hostile control of ships via false GPS signals demonstration and detection: 논문 원문 확보.
- NAVITEC 2024 Resilient GNSS Challenge dataset download ESA, ESA Resilient GNSS Challenge Jammertest RINEX data download: 다운로드 링크 못 찾음.
- "GNSS Interference and Spoofing Dataset": Yunnan 자료 발견.
- GATEMAN project GNSS spoofing D8.2 field experiments Horizon: 프로젝트 정보만 확인.
- GNSS spoofing IQ dataset vehicle dynamic drone flight open 2026 receiver PVT labelled: 조건을 다 맞는 자료 없음. ResearchGate의 2026년 IEEE Access 논문은 열지 않음.

**열지 못한 출처와 멈춘 지점**
- `rnl-data.ae.utexas.edu`(TEXBAT 데이터 호스트, ds7·ds8 PDF, 디렉터리 목록): WebFetch 인증서 거부, 내장 브라우저 이동 거부 또는 실패. 파일 목록과 크기 재확인을 여기서 멈춤.
- [github.com/OAKBAT/oakbat](https://github.com/OAKBAT/oakbat): 비어 있음. [OSTI 1664429](https://www.osti.gov/dataexplorer/biblio/dataset/1664429): 접속 거부.
- Etsin 페이지: 자바스크립트라 제목만 읽힘. 대신 research.fi 기록을 읽음.
- GPS Solutions 논문(FGI-SpoofRepo): Springer가 로그인 쪽 주소로 이동시켜 중단. [TUNI PDF](https://researchportal.tuni.fi/files/129401346/s10291-024-01719-2.pdf) 403. 초록만 읽음. 도서관 프록시 복사본은 사용하지 않음.
- Jammertest 2022 논문: mdpi.com 403, sintef.brage.unit.no 도메인 없음, 핸들은 nva.sikt.no로 이동했으나 빈 페이지, FFI PDF 링크는 서명된 S3 주소로 이동해 가져오지 못함. 여기서 멈춤.
- [Fraunhofer GitLab](https://gitlab.cc-asp.fraunhofer.de/explore/projects/topics/Jammer): 접속 거부.
- osuva.uwasa.fi(VAARA 논문, 타이밍 논문), trepo.tuni.fi, publica.fraunhofer.de: 봇 차단(Anubis). iris.polito.it, sciforum.net, doaj.org: 403.
- [DLR ION 논문 PDF](https://elib.dlr.de/216670/1/ION_GNSS_2025_paper%20-%20final.pdf): 10 MB 초과로 가져오지 못해 DLR 기록 페이지만 읽음.
- GitHub API 트리: 403이라 VAARA 폴더는 웹 페이지 일부만 열어 봄. 전체 파일 구성과 크기는 확인 못함.
- [simula.no 논문 페이지](https://www.simula.no/research/gnss-time-fragile-large-scale-measurement-study-under-mobility-and-intentional): 404. 끊어진 링크.
- Hugging Face 데이터 뷰어: 서버 오류로 행을 보지 못함. Kaggle 페이지: 제목만 읽힘.
- MARSIM README: 해당 주소 404. MDPI 본문도 열지 못함.

**범위 지키기**
- 데이터 파일은 내려받지 않았고, 로그인, 계정 생성, 약관 동의, 데이터셋 코드 실행을 하지 않았다. 논문 PDF와 계획서 PDF, README, 공개 코드 파일만 읽었다.
- 이 노트 외 저장소 파일은 변경하지 않았다.
