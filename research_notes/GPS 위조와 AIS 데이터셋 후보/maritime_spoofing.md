# maritime_spoofing: 해상 GNSS 위조 데이터 후보

접속일은 모두 2026-11-02다. 범위는 배나 바다에서 녹화했거나 모의한 GNSS 위조 데이터와, AIS에 드러난 실제 사건이다.

표기: "확인됨"은 그 카드나 문장에 적은 출처를 직접 열어 본 값이다. "확인 못함"은 열어 본 출처에 없거나 열지 못한 값이다. "추정"은 내가 추론한 값이다. 데이터 파일은 받지 않았고, 로그인·계정 생성·약관 동의·폼 제출도 하지 않았다.

**결론부터**
- 해상 실측이면서 정상·위조 구간 라벨이 있고, 위치 시계열이 공개되어 재사용할 수 있는 데이터는 찾지 못했다.
- 라벨이 있는 공개 해상 데이터는 팀이 이미 아는 MARSIM(시뮬레이션)뿐이다. 새로 찾은 공개 데이터는 MARSIM의 파생본과 합성 데이터다.
- 느린 드리프트(0.3~1.5 m/s)의 공개 실측은 없다. 속도가 밝혀진 해상 실측은 UT Austin 요트 실험(0.5 m/s)이 유일하고, 논문 수치만 있다.
- 실제 사건은 대부분 km 단위 점프, 원형 궤적, 공항 좌표로의 이동이다. Raymaker 등의 분석 기준으로 공개 AIS에서 다시 뽑을 수 있다고 확인된 사건은 NOAA의 2024-12-31 멕시코만 건이 사실상 하나다. 간격이 약 1분이라 탐지기 입력으로는 맞지 않는다.

## 1. 선박·무인선의 위조 해상 실험 녹화가 공개되어 있는가

### Takeaway
공개된 것은 찾지 못했다. 실제 선박 실험과 선상 측정은 있지만 원자료는 비공개이거나 협의 대상이다. 무인선(USV) 대상 해상 위조 녹화는 존재 자체를 확인하지 못했다.

### Cited Findings
- 65 m 요트 White Rose of Drachs 실험(2013년 6월, 지중해)은 GPS 보고 위치와 자이로 방위를 파일로 기록했고, 사후에 이 기록을 탐지기에 넣었다. 공개 안내는 논문 본문에 없다. — [Bhatti & Humphreys](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) (후보 C1)
- GPSPATRON은 연구선에서 2025-06-23~10-14 남부 발트해를 측정해 스푸핑 4일 5시간 24분을 보고했다. 원자료 접근은 미팅에서 협의하는 선택지로만 언급된다. — [GPSPATRON](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/) (C2)
- DLR·BSH·독일 연방경찰은 배에서 원시 신호를 모았지만, 사례로 든 스푸핑 표시는 저자들이 강한 재밍이 샌 오탐일 것으로 본다. 데이터 공개 문구는 없다. — [Vasconcelos 등](https://journals.lib.unb.ca/index.php/ihr/article/download/34768/1882530430/1882542947) (C3)
- 실제 해상 시험 기록에 모의 위조를 결합한 연구가 있지만 초록 페이지에 데이터 링크가 없고, 방법이 레이더 기반이다. — [Dagdilelis 등](https://arxiv.org/abs/2202.03268) (C5)
- 해상 보안 감시 문헌을 정리한 리뷰도 과거 연구의 해상 데이터가 대체로 비공개였다고 쓴다. — [리뷰 arXiv 2503.18173](https://arxiv.org/pdf/2503.18173)

### Inferences
- 추정: 요트 실험이 팀의 "예측 위치 대 GPS 위치" 탐지기와 구조가 가장 가깝다. 데이터는 못 얻어도 위조 프로파일과 실패 사례의 근거로 쓸 수 있다.
- 추정: 공격 실험에는 전파 관련 허가가 필요해서 무인선 해상 녹화가 드문 것 같다. 이를 직접 말한 출처는 찾지 못했다.

### Gaps
- USV 해상 위조 실험: 영어·한국어 검색과 DataCite, GitHub에서 나오지 않았다. 없다는 증명은 아니다.
- ION GNSS+ 논문집, NAVIGATION, Ocean Engineering, IEEE T-ITS 목록은 사이트를 직접 훑지 못했고 일반 검색으로만 봤다.
- 요트 실험 원자료를 저자에게 요청할 수 있는지는 확인 못함.

## 2. GPS 위조 라벨이 있는 해상 사이버 공격 테스트베드 데이터(NMEA 0183, 선교 시스템, ROS bag)

### Takeaway
GPS 위조 라벨이 있는 공개 데이터는 MARSIM과 그 파생본뿐이다. ROS bag 형식의 해상 위조 데이터는 찾지 못했고, 다른 테스트베드에는 GPS 위조가 없다.

### Cited Findings
- MARSIM 파생 기록이 2026-10-13에 나왔다. 녹화 하나당 138개 특징값과 기존 탐지기 MANA의 경보값이 들어 있고 CC BY 4.0이다. — [Zenodo 22133265](https://zenodo.org/records/22133264) (C15)
- MaCySTe 문서에 있는 공격은 방위값 주입과 레이더 서비스 거부뿐이고, GPS 위조는 언급되지 않는다. 녹화 pcap 공개도 없다. — [MaCySTe 문서](https://crack-mcr.github.io/MaCySTe/print.html) (C20)
- RadarPWN은 NMEA 0183과 레이더 트래픽을 담지만 페이지에 GPS 위조 언급이 없다. — [Zenodo 7188636](https://zenodo.org/records/7188636) (C19)
- 리뷰가 꼽은 공개 해상 데이터는 MARSIM, SOLIDS, RadarPWN이고, SOLIDS는 수중 IoT 네트워크의 DDoS 데이터다. — [리뷰 arXiv 2503.18173](https://arxiv.org/pdf/2503.18173)
- The Hague 응용과학대의 2025년 프로젝트는 선박 GPS 위조를 모의해 IDS로 탐지하는 시제품이다. 공개 데이터는 표시되어 있지 않다. — [THUAS](https://www.thuas.com/research/centre-expertise/detecting-gps-spoofing-ships)

### Inferences
- 추정: 팀이 NMEA 수준 라벨 데이터가 필요하면 MARSIM 외 선택지가 없다. 다만 아래 "기존 후보 보충"의 조건 차이 때문에 탐지기 보조 검증에는 제약이 크다.

### Gaps
- SOLIDS 원 페이지는 찾지 못했다. GPS 위조와 무관해 더 찾지 않았다.
- NMEA 2000 공격 데이터는 공개본을 찾지 못했다.

## 3. 실제 GNSS 간섭 사건의 공개·재사용 가능 AIS 또는 항적 모음

### Takeaway
사건 목록과 궤적이 함께 공개된 모음은 찾지 못했다. 논문과 보고서는 집계 수치와 지역만 내고, 원 AIS는 상용이거나 재배포되지 않는다. 사건을 쓰려면 공개 AIS에서 팀이 직접 잘라야 하고, 그때 라벨은 사건 단위 추정에 그친다.

### Cited Findings
- 전 세계 AIS를 분석한 조지아공대 논문은 2,663척, 17,936개 사건 구간과 31개 구역을 보고한다. 구역 중심 좌표는 공개했지만 원자료는 상용 Spire이고 선박별 중간 자료는 공개하지 않는다고 밝혔다. — [Raymaker 등](https://arxiv.org/html/2609.37676v1) (C6)
- 지역별 현황(같은 논문): 흑해 902~2,297척, 이스라엘·홍해 58~1,002척. 발트해와 동아시아, 호르무즈는 군집 번호만 있고 지역 합계는 내가 읽은 범위에 없다. — [Raymaker 등](https://arxiv.org/html/2609.37676v1)
- 한국 연안 AIS 약 9.66억 건에서 위조 일치 사건 48건과 재밍 일치 사건 98건을 뽑은 논문이 있다. 사건별 정답이 없어 정밀도를 계산할 수 없다고 저자가 직접 쓴다. — [Park 등](https://arxiv.org/pdf/2603.11055) (C7)
- 흑해: 2025-09~2026-03 분석 코드는 공개되어 있으나 원자료는 재배포하지 않는다. — [ais-spoof-check](https://github.com/darkanalytica1/ais-spoof-check) (C8)
- 홍해: CSV가 든 저장소가 있으나 출처와 기간이 밝혀져 있지 않고 라벨은 규칙 기반이다. — [Martime_jamming_spoofing](https://github.com/ashim1600/Martime_jamming_spoofing) (C9)
- 러시아·크림: 2016-02~2018-11 기간 9,883건, 1,311척. 정의는 민간 공항 좌표를 보고한 경우다. 데이터셋 링크는 없다. — [C4ADS](https://c4ads.org/reports/above-us-only-stars/), [보고서 PDF](https://c4ads.org/wp-content/uploads/2022/05/AboveUsOnlyStars-Report.pdf) (C11)
- 상하이 등 중국 원형 궤적: 6개 도시 최소 20곳, 지름 약 200 m. 목록이나 파일은 공개되지 않았다. — [SkyTruth](https://skytruth.org/insights/systematic-gps-manipulation-occuring-at-chinese-oil-terminals-and-government-installations) (C12)
- 호르무즈: 2026년 8월 통과 기록 642건 중 393건(61.2%)이 재밍으로 인한 허위 통과라고 분석했다. 내려받을 데이터는 없고 데모 요청만 있다. — [Windward](https://windward.ai/knowledge-base/gps-jamming-and-false-transits-in-the-strait-of-hormuz/)
- 홍해 좌초: MSC Antonia(2025-05-10, 제다 인근)는 Pole Star가 GPS 간섭을 원인으로 결론지었다. 편차 거리와 궤적 자료는 기사에 없다. — [gCaptain](https://gcaptain.com/pole-star-confirms-gps-interference-caused-msc-antonia-grounding/) (C14)
- 범위 주의: 2023년 흑해 유조선 4척 사례는 AIS 메시지를 꾸민 것으로 설명되며 GNSS 위조가 아니다. — [SkyTruth](https://skytruth.org/blog/tankers-falsify-ais-tracking-positions-to-hide-entry-into-russian-black-sea-ports)

### Inferences
- 추정: 이 프로젝트에서 실제 사건은 "갑작스러운 점프" 프로파일의 크기 참고로만 쓸 수 있다. 느린 드리프트는 검출 기준에서 빠진다. Raymaker 등의 파이프라인은 5 km 미만 이탈을 구조적으로 잡지 않는다.
- 추정: AIS 속력·침로는 대체로 같은 GNSS에서 나오므로 AIS만으로 독립적인 추측항법 입력을 만들기 어렵다. 다만 Park 등의 대표 사건에서는 점프 동안 보고 속력과 침로가 거의 변하지 않았다.

### Gaps
- 호르무즈·홍해·흑해의 공개 AIS는 찾지 못했다. Kystdatahuset이 흑해를 덮는지는 아래 "기존 후보 보충"에 적었듯 출처끼리 맞지 않는다.
- 발트해 건의 공개 재현은 논문 주장과 저장소 설명이 어긋난다("기존 후보 보충" 참고).
- Global Fishing Watch에서 GNSS 간섭 전용 자료는 찾지 못했다. 찾은 것은 SkyTruth 글의 재게시뿐이다.

## 4. 해상 위조 탐지 논문의 데이터 공개 여부

### Takeaway
데이터를 실제로 공개한 해상 논문은 시뮬레이션 쪽뿐이다. 실제 AIS를 쓴 논문은 설명만 하거나, 공개 AIS 파일명만 알려 준다.

### Cited Findings

| 논문 | 데이터 | 공개 상태 | 근거 |
|---|---|---|---|
| Spravil 등 2023 (MARSIM) | 시뮬레이션 NMEA | 공개, CC BY 4.0 | [Zenodo](https://zenodo.org/records/8202936) |
| Agrebi 등 2025 (GASP-MASS) | CSV. 제목은 합성, 파일명은 AIS 기반 | DataPort는 구독, GitHub에 같은 이름의 폴더 있음 | [DataPort](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships), [GitHub](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS) |
| Raymaker 등 2026 | Spire AIS | 데이터 비공개. 코드는 심사용 익명 저장소, 심사 외 사용 금지 | [논문](https://arxiv.org/html/2609.37676v1), [LICENSE](https://anonymous.4open.science/api/repo/maritime_spoofing_detection_anonymous-EEBB/file/LICENSE) |
| Winkel 등 2026 (SeaSpoofFinder) | aisstream.io | 사이트 404, arXiv v2 철회 | [arXiv](https://arxiv.org/abs/2602.16257) |
| Park 등 2026 | KRISO 국가 AIS 아카이브 | 설명만. 데이터 공개 문구 없음 | [PDF](https://arxiv.org/pdf/2603.11055) |
| Srivastava 등 2026 (ECCWS) | NOAA AIS, CORS | 공개 원자료만 사용. 가공본 공유 문구 확인 못함 | [초록](https://papers.academic-conferences.org/index.php/eccws/article/view/4916) |
| Gattis 등 2026 | 육상 IF 녹음 | 데이터 없다고 명시 | [GPS Solutions](https://link.springer.com/article/10.1007/s10291-026-02061-5) |
| Bhatti & Humphreys 2017 | 요트 기록 | 공개 문구 없음 | [PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) |
| Dagdilelis 등 2022 | 해상 시험 + 모의 위조 | 초록 페이지에 링크 없음, 본문 미확인 | [arXiv](https://arxiv.org/abs/2202.03268) |
| Evans-Lee & Lamb 2024 | AIS 원형 궤적 탐지 | 초록 페이지에 링크 없음, 본문 미확인 | [arXiv](https://arxiv.org/abs/2410.03889) |

### Inferences
- 추정: Park 등과 Raymaker 등이 모두 다선박 일치를 근거로 삼는다. 단일 선박 위조는 AIS만으로 고장과 구분하기 어렵다고 두 논문 모두 인정하므로, 한 척을 공격하는 이 프로젝트의 시나리오를 AIS 사건으로 검증하기는 어렵다.

### Gaps
- Impacts of GPS Spoofing on Path Planning of Unmanned Surface Ships(Electronics 11(5), [MDPI](https://mdpi.com/2079-9292/11/5/801))는 403으로 열지 못해 데이터 공개 여부를 확인 못함.
- GASP-MASS 논문 본문은 찾지 못해 위조 생성 방식을 확인 못함.

## 5. 후보별 기록

### Takeaway
아래 21건 중 탐지기 보조 검증에 곧바로 쓸 수 있는 것은 없다. 위조 프로파일 참고로 쓸 만한 것은 C1, C7, C16이다.

### Cited Findings

달리 적지 않으면 각 카드의 "확인됨" 출처는 카드 첫 줄의 링크다.

#### 실측·선상 측정

**C1. White Rose of Drachs 위조 실험** — [Bhatti & Humphreys, NAVIGATION 사전공개본](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf)
- 제공처: UT Austin (확인됨)
- 형태: GPS 보고 위치, 자이로 방위 기록. 참 위치는 위조 장치가 진짜 신호로 계산 (확인됨)
- 라벨: 실험 단계가 시간으로 구분됨. 파일 형태 라벨은 확인 못함
- 시계열·간격: 기록 존재는 확인됨, 기록 간격은 확인 못함. 탐지 시험 간격은 약 250 s (확인됨)
- 위조: 느린 드리프트와 가속. 1단계 0.5 m/s, 가속 상한 0.03 m/s². 이탈 200 m부터 2 m/s, 0.1 m/s². 700 m부터 평행 이동 (확인됨)
- 해상 여부: 해상. 65 m 요트, 지중해, 2013년 6월, 약 15 kn (확인됨). 무인선 아님
- 크기·라이선스: 확인 못함. 접근: 공개 안내 없음 (본문 전체 텍스트 검색으로 확인됨)
- 활용: **위조 프로파일 참고.** 0.5 m/s가 팀 범위 안이다. 저자들은 1 m/s를 넘으면 해류로 설명하기 어렵다고 보았고, 1단계는 탐지되지 않았다. 실제 데이터 검증은 불가

**C2. GPSPATRON 남부 발트해 선상 측정** — [GPSPATRON](https://gpspatron.com/new-gnss-interference-report-released-shipborne-measurements-near-the-kaliningrad-border/)
- 제공처: GPSPATRON. 자사 센서 판매사다 (확인됨)
- 형태: 선상 간섭 센서 GP-Probe TGE2 기록 (확인됨). 세부 출력 형식은 확인 못함
- 라벨·시계열·간격·크기·라이선스: 확인 못함
- 위조: GPS L1 위조와 다른 위성군 재밍 동시. 위치 편차 크기는 확인 못함. 7월 초 약 30시간 연속 위조는 검색 요약에만 있어 확인 못함
- 해상 여부: 해상, 연구선 (확인됨)
- 접근: 보고서 PDF는 이메일 폼. 원자료는 미팅 협의 (확인됨). 폼은 제출하지 않았다
- 활용: **현재 사용 불가.** 공개 데이터가 없다. 팀이 직접 문의할 수는 있다

**C3. DLR·BSH·BPol See 측정 캠페인** — [Vasconcelos 등, International Hydrographic Review 2024](https://journals.lib.unb.ca/index.php/ihr/article/download/34768/1882530430/1882542947)
- 제공처: DLR, BSH, 독일 연방경찰 해상대 (확인됨)
- 형태: 원시 신호와 수신기 관측값 (확인됨). 위치 시계열 공개 여부는 확인 못함
- 라벨: GALANT 탐지 5,000건 이상 (L1·L5). 공개 라벨은 확인 못함
- 위조: 사례의 위조 표시는 강한 재밍 탓일 것이라 저자가 설명 (확인됨). 위조 사건 수는 확인 못함
- 해상 여부: 해상, BSH와 BPol See 선박, 2021~2023 (확인됨)
- 크기·라이선스·접근: 데이터 공개 문구 없음 (본문 검색으로 확인됨)
- 활용: **사용 불가.** 재밍 중심이고 비공개다

**C4. 발트해 TDOA 위치 추정** — [Gattis 등, GPS Solutions 2026](https://link.springer.com/article/10.1007/s10291-026-02061-5)
- 제공처: 저자 그룹(소속 기관은 확인 못함). 논문 자체는 CC BY 4.0 ([Crossref](https://api.crossref.org/works/10.1007/s10291-026-02061-5))
- 형태: 육상 IF 녹음, 저가 감시기 (확인됨)
- 라벨·시계열: 공개 없음
- 위조: 원형 위치 패턴. 약 4~5분 녹음을 반복 재방송하는 것으로 판단 (확인됨)
- 해상 여부: **해상 아님, 육상 측정** (확인됨)
- 접근: "No datasets were generated or analysed during the current study." (확인됨)
- 활용: **사용 불가.** 위조 신호가 시각 불일치를 보인다는 배경 지식 정도다

**C5. Dagdilelis 등 해상 시험 기반 연구** — [arXiv 2202.03268](https://arxiv.org/abs/2202.03268)
- 형태: 해상 시험 기록과 모의 위조의 결합 (확인됨). 방법은 레이더·해도 특징 정합 (확인됨)
- 그 외 필드: 초록 페이지에 없어 확인 못함. 본문은 열지 않았다
- 활용: **사용 불가.** 레이더는 범위 밖이고 데이터 링크가 없다

#### 실제 사건을 다룬 AIS 분석

**C6. She Spoofed Sea Ships by the Sea Shore** — [Raymaker 등 arXiv 2609.37676](https://arxiv.org/html/2609.37676v1), [저장소 README](https://anonymous.4open.science/r/maritime_spoofing_detection_anonymous-EEBB/README.md)
- 제공처: Georgia Tech. 주 데이터는 Spire 상용 AIS (확인됨)
- 형태: 위치 궤적 분석 결과. 공개물은 코드와 구역 표 (확인됨)
- 라벨: 사건 정답 없음. 구역 신뢰 등급 13/9/9, 군집과 자기 위조 구분 (확인됨)
- 시계열·간격: AIS는 2초~3분, 분석은 1분 단위. 기간 2024-11 말~2025-02 초 (확인됨). 사건 궤적은 비공개
- 위조: 원형(반경 0.2~50 km), 직선 이동(10 km 이상), 한 점 수렴, 불규칙 점프. 드리프트 속도 정보 없음 (확인됨)
- 해상 여부: 해상 위주. 일부 내륙 하천 군집 포함 (확인됨)
- 크기: 379,416척, 사건 구간 17,936개 (확인됨)
- 라이선스·접근: 코드는 심사 목적 외 사용·재배포·파생 금지. 채택 시 공개 예정 (확인됨, [LICENSE](https://anonymous.4open.science/api/repo/maritime_spoofing_detection_anonymous-EEBB/file/LICENSE)). 논문 접수 결과는 확인 못함
- 활용: **사건 날짜·위치 참고.** 부록 표 X의 31개 구역 중심 좌표로 조사 범위를 잡을 수 있다. 코드는 지금 쓰면 안 된다

**C7. 한국 연안 AIS 기반 GNSS 간섭 감시** — [Park, Cho, Son arXiv 2603.11055](https://arxiv.org/pdf/2603.11055)
- 제공처: 충북대, KRISO. 데이터는 KRISO 국가 AIS 아카이브 (확인됨)
- 형태: AIS 위치 궤적(메시지 1·2·3) (확인됨)
- 라벨: 사건 단위 추정만. 저자가 정답 라벨이 없다고 명시 (확인됨)
- 시계열·간격: 시각·위경도·SOG·COG 사용, 부표본 없이 처리 (확인됨). 대표 사건의 연속 보고 간격 약 1 s (확인됨). 기간 2024-11-01~12-30, 북위 32~37도, 동경 123~133도 (확인됨)
- 위조: 점프형. 대표 사건은 2024-12-02 13:23~18:56, 반경 약 2.1 km, 3척 중 2척, 한 번 점프 중앙값 197.3 m, 최대 210.8 m (확인됨)
- 해상 여부: 해상 (확인됨)
- 크기: 약 9.66억 건, 37,460척. 위조 일치 48건은 424점, 134척 (확인됨)
- 라이선스: 데이터 라이선스 확인 못함. 접근: 데이터 공개 문구 없음 (본문 검색으로 확인됨). 학술지 게재 여부 확인 못함
- 활용: **점프 크기 참고.** 약 200 m는 팀 점프 프로파일의 현실 기준값으로 쓸 만하다. 다만 저자도 위조 확정이 아니라 "위조에 부합"으로만 쓴다. MMSI 중복(976,820점)과 지연 재전송(2,442,344점) 같은 가짜 이상 사례는 AIS를 쓸 때 주의점이다

**C8. ais-spoof-check** — [GitHub](https://github.com/darkanalytica1/ais-spoof-check)
- 제공처: Leonard Dumitru, DarkAnalytica (확인됨)
- 형태: 코드만. 입력은 AIS 위치 JSON (확인됨)
- 라벨: 없음. 시계열: 저장소에 없음 (원자료 재배포 안 함, 확인됨). 간격 확인 못함
- 위조: 내륙 좌표 보고. 1,674척, 타만 반도 한 지점을 644척이 보고 (확인됨). 크기·속도 확인 못함
- 해상 여부: 해상, 흑해 2025-09~2026-03 (확인됨)
- 크기: 분석 규모 610만 위치, 5,904척 (확인됨). 라이선스: 코드 MIT (확인됨)
- 활용: **방법 참고.** 데이터는 없다. 선행 조사 *Positions that lie* 원문은 찾지 못했다

**C9. Martime_jamming_spoofing** — [GitHub](https://github.com/ashim1600/Martime_jamming_spoofing)
- 제공처: 개인 저장소 (확인됨)
- 형태: 선박 "만남" 표와 항적에서 뽑은 CSV (확인됨). 열 구조는 확인 못함
- 라벨: 규칙 기반 `is_jamming_meeting` (확인됨). 실제 정답 아님
- 시계열·간격: 확인 못함. 위조 유형: 비현실적 속도와 격자 밀집 규칙, 수치 확인 못함
- 해상 여부: 해상, 홍해 (확인됨). 기간·AIS 출처: 확인 못함
- 크기: 확인 못함. 라이선스: MIT (확인됨). 접근: 공개 저장소
- 활용: **사용 불가에 가깝다.** 출처가 없어 검증 근거로 인용할 수 없다

**C10. Lost at Sea** — [Srivastava 등, ECCWS 2026](https://papers.academic-conferences.org/index.php/eccws/article/view/4916)
- 형태: NOAA AIS를 5분 간격으로 재표본, NOAA CORS 30초 관측 (확인됨, PDF 본문)
- 라벨: 규칙 플래그뿐. 실제 간섭 보고는 확인되지 않았다고 본문이 밝힘 (확인됨)
- 위조: 실제 위조 확인 사건이 아니다. 저자는 항구 인근 이상을 간섭 가능성으로 해석 (확인됨)
- 해상 여부: 해상, 미국 서해안 화물선, 2020-12-20~31 (확인됨)
- 크기: 약 20만 메시지, 100개 이상 MMSI (확인됨). 라이선스·접근: 가공본 공유 확인 못함
- 활용: **사용 불가.** 위조 근거로 인용하면 위험하다

**C11. C4ADS Above Us Only Stars** — [요약](https://c4ads.org/reports/above-us-only-stars/), [PDF](https://c4ads.org/wp-content/uploads/2022/05/AboveUsOnlyStars-Report.pdf)
- 제공처: C4ADS, UT Austin 협력. AIS는 해양 위험 분석사 기술 사용 (확인됨). 회사명은 원문에서 확인 못함
- 형태: 보고서. 데이터 부록이나 내려받기 링크 없음 (본문 검색으로 확인됨)
- 라벨: 민간 공항 좌표를 보고하면 1건 (확인됨)
- 위조: 공항 좌표로 튀는 점프 (확인됨). 크기는 경우별, 확인 못함
- 해상 여부: 해상 AIS 위주, 러시아·크림 (확인됨). 9,883건, 1,311척, 10곳 (확인됨)
- 활용: **배경 참고만.** 저 정의는 내륙 좌표를 쓰는 방식이라 바다 위 회피 시나리오와는 다르다

**C12. SkyTruth 중국 원형 궤적** — [SkyTruth](https://skytruth.org/insights/systematic-gps-manipulation-occuring-at-chinese-oil-terminals-and-government-installations)
- 제공처: SkyTruth. AIS는 Global Fishing Watch, Orbcomm, Spire (확인됨)
- 형태: 분석 글. 파일이나 지점 목록 공개 없음 (확인됨)
- 위조: 지름 약 200 m 원, 보고 속력 31 kn 또는 21 kn (확인됨). 진짜 위치에서 몇 km 밖에서 영향 (확인됨)
- 해상 여부: 해상, 2019년 기준 6개 도시 최소 20곳 (확인됨). 글은 16곳 + 3곳만 내역을 밝혀 합이 맞지 않는다
- 활용: **사용 불가.** 원형은 팀 프로파일 밖이다

**C13. Windward GPS 간섭 분석** — [Windward](https://windward.ai/knowledge-base/gps-jamming-and-false-transits-in-the-strait-of-hormuz/)
- 형태: 분석 글. 내려받을 데이터 없음 (확인됨)
- 접근: 데모 요청. 가격과 조건은 페이지에 없음 (확인됨). 과제 규칙상 접근 조건이 없으므로 **유료 후보로 올리지 않는다**
- 수치: 호르무즈 8월 허위 통과 61.2%, 전 세계 재밍 표시 중 홍해 31.1%, 흑해 30.2% (확인됨)
- 활용: **사용 불가**

**C14. MSC Antonia 좌초(2025-05-10)** — [gCaptain의 Pole Star 분석 보도](https://gcaptain.com/pole-star-confirms-gps-interference-caused-msc-antonia-grounding/)
- 형태: 사건 보도. 공개 궤적 없음 (확인됨)
- 위조: 비정상적인 남쪽 AIS 전송을 간섭으로 판단. 편차와 시작 시각은 기사에 없음 (확인됨)
- 해상 여부: 해상, 제다 인근 Eliza 암초 (확인됨). 운항사 공식 확인 여부는 이 기사에서 확인 못함
- 활용: **좌초 위험의 실제 사례로 인용만.** 팀의 충돌·좌초 주제와 맞닿아 동기 설명에 쓸 수 있다

#### 시뮬레이션·합성·테스트베드

**C15. MARSIM NMEA 특징값과 MANA 예측** — [Zenodo](https://zenodo.org/records/22133264)
- 제공처: Yavuz, Hangün. 2026-10-13 (확인됨)
- 형태: 표 형식 특징값. 녹화 전체 120초를 집계 (확인됨)
- 라벨: label과 scenario, 공격 파라미터 열 (확인됨)
- 시계열: **없음.** 녹화 하나가 한 행이다 (확인됨)
- 위조: MARSIM과 같음
- 해상 여부: 시뮬레이션 해상 (확인됨)
- 크기: 79.8 MB. 라이선스: CC BY 4.0. 접근: 공개 (확인됨)
- 활용: **기준선 비교 참고.** 시계열이 없어 팀 탐지기를 그대로 돌릴 수는 없다. 함께 공개된 [코드](https://github.com/batuhanhangun/Marsim_ML_vs_MANA)의 라이선스는 README에서 확인 못함

**C16. maritime-pnt-integrity** — [GitHub](https://github.com/aaryanpallath/maritime-pnt-integrity)
- 제공처: 개인 저장소. 심사되지 않은 프로젝트다 (확인됨: 별 0개 표시, 논문 언급 없음)
- 형태: NOAA AIS 궤적을 1 Hz로 보간하고 센서는 모의 (확인됨)
- 라벨: 주입 위조라 시나리오 단위로 정답이 있음 (확인됨)
- 시계열·간격: 원 AIS 약 1분 → 1 Hz Hermite 보간 (확인됨)
- 위조: 일정 속도 드리프트 0.5, 1, 2 m/s, 임의 방향. 점프 없음 (확인됨)
- 해상 여부: 궤적만 실제, 샌디에이고 접근로 20척, 2023-06-15 (확인됨)
- 크기: 궤적 약 460 KB (확인됨). 라이선스: 코드 MIT, AIS는 미국 정부 데이터 (확인됨)
- 접근: 공개 저장소. 원 NOAA 파일은 명령으로 받게 되어 있음 (확인됨)
- 활용: **설계 비교 참고.** 팀과 가장 비슷하다. 혁신값 시험 30초 창으로 탐지율 98.3%(118/120), 경보 시간 95백분위 23 s, 오경보 10시간당 0.33을 자체 보고했다. 실제 위조 검증은 아니다

**C17. Detecting-Trajectory-Spoofing-Attacks-on-AIS** — [GitHub](https://github.com/LaroccaA/Detecting-Trajectory-Spoofing-Attacks-on-AIS)
- 형태: 정상 AIS에 공격 4종을 주입하는 수업 프로젝트 성격 (확인됨)
- 위조: Teleport(점프), Silent Drift(선형 드리프트) 포함. 크기와 기울기는 없음 (확인됨)
- 라벨: 주입으로 정답 존재 (확인됨). 데이터 출처, 간격, 크기, 라이선스: 확인 못함
- 활용: **사용 불가에 가깝다.** 수치가 없다

**C18. Cross-Layer Maritime Anomaly 합성 데이터** — [Zenodo 18634907](https://zenodo.org/records/18634907)
- 제공처: Chia-Ling Chen. 2026-02-14 (확인됨)
- 형태: 시나리오 합성 CSV와 생성기. 사례 2가 AIS 스푸핑 (확인됨, 설명문 기준)
- 라벨·시계열·위조 수치: zip을 열지 않아 확인 못함
- 해상 여부: 합성 해상. 크기: 145.6 kB. 라이선스: CC BY 4.0. 접근: 공개 (확인됨)
- 활용: **사용 불가에 가깝다.** 사례 2는 AIS 스푸핑이라 GPS 위치 조작과 다를 수 있다(추정)

**C19. RadarPWN** — [Zenodo 7188636](https://zenodo.org/records/7188636)
- 형태: pcap과 화면 녹화, BridgeCommand 시뮬레이터 (확인됨)
- 라벨: 정상·공격 시나리오 (확인됨). GPS 위조 포함 여부: 페이지에 없음
- 크기: 11.7 GB. 라이선스: CC BY 4.0 (확인됨)
- 활용: **사용 불가.** 레이더 공격이라 범위 밖이다

**C20. MaCySTe** — [문서](https://crack-mcr.github.io/MaCySTe/print.html)
- 형태: 테스트베드 소프트웨어. 공개 녹화 없음 (확인됨)
- 위조: 방위값 주입, 레이더 DoS. GPS 위조 언급 없음 (확인됨)
- 라이선스: AGPL v3 (확인됨)
- 활용: **사용 불가.** 데이터가 아니라 환경이다

**C21. 토르스하운 AIS 신호 데이터** — [IEEE DataPort](https://ieee-dataport.org/documents/ais-signal-and-channel-dataset-torshavn-harbor-and-surrounding-islands-faroe-islands)
- 제공처: 페로 제도 대학 (확인됨)
- 형태: AIS 메시지와 RSSI, 780만 건, 547척, 2025-07-09~09-23 (확인됨)
- 라벨: 위조 라벨 언급 없음 (확인됨)
- 크기: 6.2 GB. 라이선스: 페이지에 없음. 접근: DataPort 구독, 유료 여부는 구독 조건 페이지를 확인 못함
- 활용: **사용 불가.** AIS 메시지 위조용이고 범위 밖이다

#### 제외한 것

| 이름 | 이유 |
|---|---|
| [Jammertest 2024 Zenodo](https://zenodo.org/records/15911359) | 고정·이동 수신기라고만 적혀 있고 선박 언급 없음 |
| [Jammertest 2025](https://zenodo.org/records/21332689) | 안도야 육상 시험, 주차장 설치. 선박 언급 없음 |
| [Marine Geophysical 데이터](https://zenodo.org/records/21179580) | 재밍 중심, 87.7 kB, 측량 자료 영향 분석 |
| [Spoofing-Detection-from-AIS-GPS-Data](https://github.com/sazidshihab/Spoofing-Detection-from-AIS-GPS-Data) | 데이터 출처 불명, 라벨 없음 |
| [GPS_Spoofing_Detection_Maritime](https://github.com/Danial-yd/GPS_Spoofing_Detection_Maritime) | 데이터 설명 없음 |
| [VDES-GPS-SPOOFING-DETECTION](https://github.com/cxrissafernandez/VDES-GPS-SPOOFING-DETECTION) | 표본 NMEA만 있고 라벨 방식 불명 |
| [spoofwatch](https://github.com/cognis-digital/spoofwatch) | 합성 벤치마크, 실제 사건 없음 |
| [nmea-behavior-analysis](https://github.com/kh19440807/nmea-behavior-analysis) | MARSIM 사용 프로젝트, 별도 데이터 아님 |
| [maritime-navigation-cybersecurity-robustness](https://github.com/petersarpong1157-cmyk/maritime-navigation-cybersecurity-robustness) | 합성. MARSIM 가공본은 재배포 검토로 제외 |
| [Digitraffic Marine](https://www.digitraffic.fi/en/marine-traffic/) | 현재 AIS 피드만 있고 페이지에 이력 언급 없음. 라이선스도 이 페이지에 없음 |
| 비해상 GNSS 데이터(DataCite 목록: FGI-SpoofRepo, Tuni2025, GNSS Dataset Part I~V, OAKBAT, TEXBAT 등) | 제목에 해상 표시가 없어 열지 않았다. 해상 여부는 확인 못함. 다른 조사 범위로 본다 |

### Inferences
- 추정: 활용 가능성 순서는 C1(프로파일) > C7(점프 크기) > C16(설계 비교) > C6(사건 위치)이다.

### Gaps
- C2, C3 원자료를 연구 목적으로 받을 수 있는지는 팀이 직접 묻기 전에는 알 수 없다.
- C7의 KRISO 아카이브와 팀이 가진 해수부 AIS의 관계는 확인 못함.

## 기존 후보 보충

**SeaSpoofFinder (arXiv 2602.16257). 팀이 인용 중이므로 우선 확인 필요**
- v2가 2026-02-20에 철회됐다. v1은 그대로 열린다. 철회 사유는 페이지에 없다. — [arXiv](https://arxiv.org/abs/2602.16257v1)
- 프로젝트 사이트는 없어졌다고 arXiv 설명에 적혀 있고, 2026-11-02에 직접 열어도 404였다. v1은 2026년 6월까지 유지 예정이라고 했었다. — [arXiv](https://arxiv.org/abs/2602.16257), [v1 본문](https://arxiv.org/html/2602.16257v1)
- 데이터는 aisstream.io(API 키 필요), 2025-12 중순~2026-02 중순, 지상국 수신이다. 임계값은 수치로 공개되지 않았다. — [v1 본문](https://arxiv.org/html/2602.16257v1)
- 노션 근거 항목은 심사 여부를 모른다고 적었는데, 여기에 철회 사실을 덧붙여야 한다. 인용 시 "v1, 이후 판 철회"로 적는 편이 안전하다(추정).

**MARSIM**: 팀 목록에 없는 조건 정보다.
- 1 Hz, 파일당 120초, 절반은 60초부터 위조, 선속 20 kn(약 10.3 m/s), 선회 0.5 deg/s, 수신기 2대 4 m 간격, 총 43,320개, 560.4 MB. — [README](https://zenodo.org/records/8202936/files/README.md), [Zenodo](https://zenodo.org/records/8202936)
- 위조 3종: 재방송, 메이커닝, 시뮬레이터. 시뮬레이터가 서서히 미는 드리프트다. — [README_MARSIM](https://github.com/fkie-cad/mana/blob/main/README_MARSIM.md)
- **문서끼리 단위가 어긋난다.** README는 shift speed를 m/s로 적고, 파라미터 그림은 {0 kn, 4 kn, …, 72 kn}, 거리 {0 m~36 m}, age·delay는 ms 단위로 적는다. — [parameter_space.png](https://zenodo.org/records/8202936/files/parameter_space.png)
- 그림이 맞다면 0을 뺀 최소 드리프트가 약 2.06 m/s다. 팀의 0.3~1.5 m/s는 격자에 들어가지 않는다(계산). A3가 시뮬레이터 공격이라는 대응은 [파생 코드 README](https://github.com/batuhanhangun/Marsim_ML_vs_MANA)에서 A3에 shift speed가 있다는 점으로 본 추정이다.
- 재방송·메이커닝의 거리 파라미터는 최대 36 m다. 시작 순간의 위치 점프로 작동할 것으로 보이나 추정이다.
- 문장 목록(RMC, GSV, GSA, GGA, GLL, VTG)에 독립 방위나 속력 로그가 없다. 위조 후 공격 지속이 60초뿐이라 팀 실행(540~800초 이상)보다 훨씬 짧다. 탐지 지연 보조 검증은 짧은 구간에 한정된다(추정).

**DMA**
- Raymaker 등은 코펜하겐 인근 군집 12가 DMA 공개 자료에서 재현됐다고 쓴다. 저장소에는 창이 2024-12-03~12-17, 범위 북위 54.5~56.5, 동경 11.0~14.0, 파일 `aisdk-YYYY-MM-DD.zip`으로 적혀 있다. — [논문](https://arxiv.org/html/2609.37676v1), [dma_validation](https://anonymous.4open.science/api/repo/maritime_spoofing_detection_anonymous-EEBB/file/dma_validation/README.md)
- **그러나 같은 README는 개발 환경에서 파일을 받지 못해 결과가 없고, 동봉 표본은 합성이라고 적는다.** 논문의 재현 주장과 맞지 않으므로 그대로 인용하면 안 된다.

**NOAA MarineCadastre**
- 2024-12-31 멕시코만, 범위 북위 26.0~30.5, 서경 88.0~97.5, 파일 `AIS_2024_12_31.csv`에서 확정 사건 10척, 느슨한 기준 634척이다. 대조일 2025-01-01은 5척과 408척이다. — [noaa_validation](https://anonymous.4open.science/api/repo/maritime_spoofing_detection_anonymous-EEBB/file/noaa_validation/README.md)
- 두 날 모두 이상인 3척과 자리표시 MMSI가 섞여 있어 저자도 대조 비교를 더 믿을 만한 신호로 본다. 점프는 수천 km 규모다. — 같은 출처, [논문](https://arxiv.org/html/2609.37676v1)
- 이 파일을 쓰면 NOAA의 약 1분 간격을 1초 시뮬레이터에 맞춰 보간해야 한다. 간격 값은 [maritime-pnt-integrity](https://github.com/aaryanpallath/maritime-pnt-integrity) README 기준이다.

**Kystverket**
- 공개 AIS 범위는 노르웨이 경제수역과 스발바르·얀마옌 보호수역이고, 15 m 미만 어선과 45 m 미만 레저선은 빠지며, NLOD 2.0이다. — [Kystverket](https://www.kystverket.no/en/sea-transport-and-ports/ais/access-to-ais-data/)
- ais-spoof-check는 Kystdatahuset API(NLOD)로 흑해를 분석했다고 적는다. 위 범위 설명과 맞지 않는다. Kystdatahuset 첫 페이지에는 범위가 없어 판단하지 못했다. — [ais-spoof-check](https://github.com/darkanalytica1/ais-spoof-check), [Kystdatahuset](https://kystdatahuset.kystverket.no/en/)

**IEEE DataPort 구독 데이터**
- 팀이 말한 데이터가 Agrebi의 [Synthetic GPS Dataset](https://ieee-dataport.org/documents/synthetic-gps-dataset-ai-based-spoofing-detection-maritime-autonomous-surface-ships)(DOI 10.21227/9zcb-qb02)라면 다음이 보탬이 된다. 같은 사이트의 GPS spoofing 키워드 목록에는 해상 항목이 이것뿐이어서 그렇게 본다(추정).
- 열은 MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, LAT_pred, LON_pred, prediction_error, Label 등이고, CSV 3개는 각각 1 MB 미만이다. 위조 방식과 간격, 라이선스는 페이지에 없다.
- [GitHub Data 폴더](https://github.com/InesAg405/AI-Detection-Response-for-GPS-Spoofing-on-MASS/tree/main/Data)에 거의 같은 이름의 CSV 3개가 있다. 내용이 같은지는 파일을 열지 않아 확인 못함이고, 저장소 라이선스가 표시되지 않아 재사용 권리는 불분명하다.

**노션 근거의 다른 항목**
- UT Austin 요트 시연은 지금 ScienceDaily 기사로 걸려 있다. 원 논문과 수치는 C1에 적었다.
- Shipping Telegraph 글의 근거는 왕립항해학회(RIN) 설문이다. 응답자 271명 중 212명이 간섭을 겪었다고 답했다. 설문 원자료는 링크되어 있지 않다. 글의 79%와 212/271(약 78%)은 살짝 다르다. — [Shipping Telegraph](https://shippingtelegraph.com/shipping-reports/mapping-gnss-interference-on-shipping-from-the-black-sea-to-the-gulf/)

그 밖의 기존 후보(DTU, Zenodo near-miss, 해수부 2건, Piraeus, MaSTr1325)는 새로 보탤 사실을 찾지 못했다.

## 검색 기록

**노션 대조**
- 주제 정리 문서를 내장 브라우저로 열었다. 패널이 숨겨진 상태라 렌더링이 끊겨 하단 28개 블록만 읽었고, "데이터" 섹션은 **읽지 못했다.** 다시 불러오자 페이지가 로딩에서 멈춰 중단했다. 중복 판단은 과제에 적힌 기존 후보 목록과 읽은 하단 근거 항목 기준이다.
- 스크립트가 접힘 토글을 펼치려 시도했다. 공개 읽기 전용 페이지여서 문서 내용은 바뀌지 않았다.

**저장소 메타데이터 검색** (로그인 없음)
- DataCite API, 유형은 dataset·software·text, 쪽당 100건. Zenodo, Mendeley, figshare, IEEE DataPort, Science Data Bank 등이 함께 잡힌다.
  - 제목 `AIS AND spoofing`: 0건
  - 제목 `GNSS AND spoofing`: 데이터 60, 소프트웨어 5, 문서 27. 해상 항목 없음
  - 제목 `GPS AND spoofing`: 데이터 46, 소프트웨어 3, 문서 24. 해상은 MARSIM 3건, 파생 2건, DataPort 1건
  - 제목 `해상 단어 AND GNSS류 AND 위조·간섭류`: 데이터 6. 새 항목은 Marine Geophysical 2건
  - 설명문 `해상 AND "GPS spoofing"`, `해상 AND "GNSS spoofing"`: 데이터 각 3, 모두 기존 항목
  - 설명문 `AIS AND GNSS 간섭류`: 데이터 0
  - 느슨한 전체 질의 `"AIS" AND spoofing`: 3건(C18, C21). `해상 AND GNSS AND spoofing`은 앞부분 3건만 읽었다
- Zenodo API `"GNSS interference" AIS vessel`: 무관한 결과. 앞 4건만 읽고 중단
- GitHub 저장소 검색 API: `AIS spoofing` 37건, `GNSS spoofing vessel` 1, `GPS spoofing ship` 2, `GPS spoofing maritime` 7, `GNSS spoofing maritime` 3, `AIS GNSS interference` 0, `USV GPS spoofing` 1, `NMEA spoofing dataset` 1. 별 수 기준 상위만 봤고, 관련 있어 보이는 10곳을 열었다
- Hugging Face 데이터셋: `AIS spoofing` 0, `GNSS spoofing` 2(해상 아님, 열지 않음), `GPS spoofing maritime` 0, `vessel spoofing` 0
- Harvard Dataverse: 네 질의 모두 상위 15건이 무관한 결과
- Kaggle, figshare, Mendeley Data, Dryad는 사이트 자체 검색을 쓰지 않았다. Kaggle은 일반 검색으로만 봤고 나오지 않았다. 나머지는 DataCite 경유로만 봤다

**웹 검색어**
- `unmanned surface vessel GPS spoofing sea trial dataset`: 요트 논문, DataPort, 공개 USV 녹화 없음
- `maritime GNSS spoofing dataset open data NMEA labeled`: MARSIM, MANA, 비해상 데이터
- `AIS spoofing dataset Black Sea GNSS interference vessel tracks public data github zenodo`: ais-spoof-check, Raymaker, Jammertest
- `maritime cybersecurity testbed dataset NMEA 0183 GPS spoofing attack ROS bag`: MARSIM, ROS bag 없음
- `"Lost at Sea" GPS spoofing threats to maritime shipping paper arXiv`: ECCWS 논문
- `AIS circle spoofing Shanghai SkyTruth dataset Global Fishing Watch GPS interference data`: SkyTruth 글, 데이터 없음
- `C4ADS Above Us Only Stars GNSS spoofing AIS data appendix`: 보고서
- `Baltic Sea GNSS interference ships AIS analysis dataset 2025 data availability`: GPSPATRON, Park 등
- `Persian Gulf Strait of Hormuz GPS spoofing AIS analysis vessels June 2025 Windward data`: Windward 글
- `GNSS spoofing detection vessel AIS trajectories deep learning dataset publicly available github`: DataPort, GASP-MASS
- `autonomous surface vehicle GNSS spoofing field experiment boat recorded data`: 요트 논문, 나머지는 자동차
- `MaCySTe maritime cybersecurity testbed GPS spoofing attack dataset`: MaCySTe
- `Jammertest shipborne vessel GNSS spoofing dataset maritime receiver at sea`: 선상 데이터 없음
- `ferry onboard GNSS spoofing measurement Baltic Sea receiver logs ship dataset`: 공개 페리 기록 없음
- `선박 GPS 기만 스푸핑 해상 실험 데이터 무인선 AIS`: 관련 없음. 검색 도구가 미국 기준이라 한국어 결과가 약했다
- `MSC Antonia grounding GPS interference AIS track analysis Red Sea spoofing`: 사건 보도
- `DarkAnalytica "Positions that lie" Black Sea AIS spoofing investigation`: 원문 못 찾음
- `Kystdatahuset API AIS positions NLOD license coverage documentation`: Kystverket 일반 안내
- `kaggle AIS GPS spoofing vessel dataset`: Kaggle 결과 없음
- `"data availability" GNSS spoofing ship detection AIS Journal of Marine Science and Engineering real vessel experiment`: 기존 항목 반복
- `sea trial GNSS spoofing vessel receiver experiment results dual-antenna ship 2024 2025`: NATO GANDALF 4 시험 언급뿐, 수치 없음(원문 안 열었음)
- `Gulf of Finland AIS GNSS interference spoofing analysis Digitraffic open data vessels positions`: 뉴스뿐
- `NMEA 2000 intrusion detection dataset ship network attack public pcap integrated bridge system`: RadarPWN, MARSIM
- `"Satellite navigation interference monitoring in the Baltic and North Seas" DLR ships GNSS`: C3 원문
- `SOLIDS dataset maritime intrusion detection ship network public`: 찾지 못함
- `GASP-MASS GPS Attack simulation, Detection, and Spoofing Protection for Maritime Autonomous Surface Ships IEEE Access Agrebi`: 논문 못 찾음. THUAS 프로젝트와 MDPI 링크 발견

**열지 못했거나 막힌 곳**
- [GHAST 이슈](https://github.com/Vishmayraj/GHAST/issues/1): 404. 검색 결과에는 나오지만 내용을 확인 못함
- [seaspooffinder.github.io/ais_data](http://seaspooffinder.github.io/ais_data): 404
- MDPI(JMSE 11(5) 928, Electronics 11(5) 801): 403. MARSIM은 Zenodo README로 대신했다. Electronics 논문은 확인 못함
- ResearchGate 논문 페이지들: 시도하지 않았다
- publications.drdo.gov.in(Raj & Kumar Bi-LSTM 논문): 주소를 찾지 못함(DNS 실패)
- Recherche Data Gouv(Multi-vehicles dataset, DOI 10.57745/3c63j0): 봇 차단 페이지. 플랫폼 확인 못함
- [DLR 잡지](https://www.dlr.de/en/media/publications/magazines/all-digital-magazines/dlrmagazine-176/do-not-disturb): 인증서 오류로 못 열었다. 배에서 위조를 잡았다는 내용은 검색 요약에만 있어 쓰지 않았다
- Springer GPS Solutions 논문: 쿠키 경유 주소로 열림
- 익명 저장소: 첫 화면은 빈 페이지였고, 파일 경로(`/api/repo/.../file/...`)로 README, noaa_validation, dma_validation, LICENSE를 읽었다
- ashim1600 저장소 노트북: 셀 내용이 표시되지 않아 CSV 열과 기간을 확인 못함. CSV는 열지 않았다
- NTNU 저장소(Hassani 등 해상 사이버 논문): 리디렉션을 따라가지 않아 내용 확인 못함
- GPSPATRON 보고서 PDF: 이메일 폼 뒤에 있어 받지 않았다
- IEEE DataPort: 로그인이 필요해 파일 목록만 봤다
- Kpler 웨비나(2026-11-18 예정)와 백서: 웨비나 페이지만 봤다. 프레임워크 내용은 없고 등록 폼을 쓰지 않았다. [Kpler](https://www.kpler.com/webinars/false-positions-at-sea-distinguishing-ais-spoofing-from-gnss-interference)

**문서로 내려받아 읽은 것** (데이터 파일 아님, 임시 폴더에만 저장)
- C4ADS 보고서 PDF(WebFetch 10 MB 한도 초과), MARSIM README와 parameter_space.png, 논문 PDF 몇 편

**다루지 못한 범위**
- CNKI, KCI, RISS, DBpia 등 중국어·한국어 학술 데이터베이스는 직접 찾지 못했다. 중국 쪽 해상 위조 연구가 빠졌을 수 있다.
- NAVIGATION, Ocean Engineering, IEEE T-ITS, ION GNSS+는 목차를 훑지 않았다.
- 전체 도구 호출이 지침의 15회를 넘었다. 1차 출처 확인 요건 때문이다. 마지막 몇 차례 검색은 기존 항목만 반복해서 여기서 멈췄다.
