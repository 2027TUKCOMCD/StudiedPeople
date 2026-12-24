# AIS 항적과 GNSS 위조 라벨을 함께 공개한 자료 재검증 (2026-12-01)

표기: **확인됨**은 출처 원문(페이지, PDF, 저장소 파일, API 응답)에서 직접 본 값이다. **검색 요약**은 검색 도구가 요약한 내용이라 원문을 열지 않은 값이다. **확인 못함**은 찾지 못한 값, **추정**은 내 판단이다. 팀 조건은 (1) 어느 표본이 위조인지(또는 시작과 끝 시각) 라벨, (2) 위치 시계열, (3) 위조 유형과 크기 또는 속도(예: m/s 드리프트), (4) 해상이다. 데이터 파일은 20 MB 이하 문서만 받았다(Raymaker v2 PDF 18.7 MB, SpoofCloudFinder 논문 PDF 7.2 MB, Kystverket 보고서 2 MB). 데이터셋 본체(67.8 MB parquet)는 받지 않았다.

## 질문 1. 선박 ID와 시각이 붙은 위조 궤적이나 사건 목록을 공개한 곳이 있는가

### Takeaway
가설 "라벨이 붙은 공개 해상 위조 데이터셋은 없다"는 **그대로는 틀렸다**. 반례가 두 건 있다. (가) 리즈대 SpoofCloudFinder 팀이 2026-06-23 GitHub에 실제 AIS 2,909,832행에 메시지별 위조 라벨(`y_true`)을 붙인 parquet를 공개했다. (나) 조지아공대 Raymaker 등의 공개 저장소가 공개 AIS(NOAA, DMA) 위에서 MMSI별 위조 구간(시작, 끝 분 단위)을 표로 내놓았다. 다만 둘 다 라벨이 알고리즘이나 저자 판단이고 독립 검증이 없다. 위조 유형은 수 km 이상 점프나 목표 지점 수렴뿐이고 드리프트 속도 라벨은 없다. 재사용 라이선스도 없거나(가) 사용을 금지한다(나). 그래서 팀 조건 (3)과 재사용 조건까지 갖춘 자료는 여전히 없다.

### Cited Findings

#### 반례 A. SpoofCloudFinder 라벨 데이터셋 (리즈대, 2026)
- 저장소 `digital-freelancing/SpoofCloudFinder`는 2026-06-23에 만들어졌고 첫 커밋 메시지가 라벨 데이터셋 추가다. 마지막 push는 2026-08-17이고, GitHub API의 license 값은 null이다(확인됨) ([GitHub](https://github.com/digital-freelancing/SpoofCloudFinder), [커밋 목록](https://github.com/digital-freelancing/SpoofCloudFinder/commits/main)).
- 파일은 `Datasets/April-May 2026.parquet` 하나(67,837,770 바이트)와 README, 프로파일 노트북이다(확인됨, 저장소 트리) ([parquet](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/Datasets/April-May%202026.parquet)).
- README 기준: 2,909,832행, MMSI 14,373개, 기간 2026-04-01 00:00 ~ 2026-05-31 23:59, 양성 261,627행(8.99%), 음성 2,648,205행이다. 열은 `timestamp, mmsi, lat, lon, sog, cog, y_true, original_file`이다(확인됨, 노트북 출력과 일치) ([README](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/README.md), [dataset_profile.ipynb](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/dataset_profile.ipynb)).
- 원천은 DMA 일별 zip, Fintraffic(Digitraffic) MQTT 실시간 수집, AISStream.io WebSocket, AISHub `ws.php` 폴링 네 곳이다. 저장소 파일은 전체 수집분의 라벨 부분집합이라고 README가 밝힌다(확인됨) ([README](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/README.md)).
- 논문 제목은 "Tracking GNSS Deception at Sea: SpoofCloudFinder for Detecting Coordinated Multi-Vessel Anomalies in AIS Data"다. 저자는 리즈대 ODL MSc in AI 과정의 Czapski와 Abbas다. 논문은 이 데이터셋이 해당 분류 과제의 첫 라벨 데이터셋이고 GitHub로 공개한다고 적는다(확인됨). PDF 생성일은 2026-06-25이고 게재처는 PDF에서 찾지 못했다(확인 못함) ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)).
- 라벨 방법: 점프 필터가 만든 후보 사건을 도메인 전문가가 눈으로 보고 정했다. 정상처럼 보이는 항적 3개 넘게가 한 곳으로 갑자기 튀면 그곳을 위조 목표 지역으로 보고, 그 안의 점을 양성으로 했다. 원래 항적(source track), 복귀 점, 흩어진 이상점, MMSI 중복은 음성이다(확인됨) ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf) 3.1절).
- 검증: 저자는 정답 구성과 방법이 같은 가정을 공유해 순환 검증 위험이 있다고 스스로 적는다(확인됨, 같은 PDF 5절). 다른 기관 자료와의 대조는 없다(확인 못함).
- 성능과 사건 수(평가 세트 2026-05): 기준 군집 385개 중 180개 검출, 메시지 F1 83.7%(기준선 75.4%), 군집 F1 56.5%(기준선 49.6%). 영국해협과 북해는 참양성 0이었다(확인됨) ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf) 초록, 4절).
- 지역 사례는 논문 Table 4에 있다. 값은 위조 메시지, 선박, 군집 순이다(확인됨, PDF 표 추출) ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)):
  - 칼리닌그라드 2026-04-28~05-05: 45,334건, 141척, 28개
  - 호르무즈 2026-05-06~05-14: 5,103건, 745척, 26개
  - 흑해 2026-04-01~04-08: 4,472건, 80척, 13개
  - 하이파 2026-05-08~05-14: 594건, 60척, 1개
  - 상트페테르부르크 2026-05-15~05-22: 151,188건, 140척, 3개
  - 군집 평균 지속은 41~137시간이다.
- 같은 팀이 운영하는 실시간 사이트의 공개 API `/api/events`는 사건별 지역, 시작 시각, 지속 시간, 영향 선박 수, 메시지 수, 군집 수를 준다. 응답에 MMSI는 없다. 2026-12-01 조회 때 열린 사건은 6건이었다. 그중 핀란드만 사건은 2026-08-09 시작, 918척, 980,192건이다(확인됨) ([/api/events](https://spoofcloudfinder.digitalfreelancing.co.uk/api/events)).
- 지역별 누적 사건은 발트 21건(2026-03-19~10-08), 흑해 12건, 핀란드만 12건, 레반트해 14건, 페르시아만 11건이다(확인됨) ([/api/regions](https://spoofcloudfinder.digitalfreelancing.co.uk/api/regions)).
- 사이트 문구는 사건마다 관련 MMSI와 변위 시간을 보고한다고 한다(확인됨). 그러나 공개 엔드포인트에서 MMSI 목록은 찾지 못했다(확인 못함). 사이트에는 데이터 접근 요청용 연락 폼이 있다(확인됨). 이는 저자 연락이라 팀 규칙상 쓰지 않는다 ([사이트](https://spoofcloudfinder.digitalfreelancing.co.uk/)).

#### 반례 B. Raymaker 등 공개 저장소의 NOAA, DMA 재현 결과
- arXiv 2609.37676은 v1 2026-09-29, v2 2026-10-12이고 설명란에 IEEE S&P 2027 게재 예정이라고 적혀 있다. 철회 표시는 없다(확인됨) ([arXiv](https://arxiv.org/abs/2609.37676)).
- v2 부록 A(Open Science)는 측정과 군집 구현을 저장소로 제공하고, NOAA 공개 AIS로 멕시코만 사건을, DMA로 발트 사건을 다시 만드는 파이프라인을 넣었다고 적는다. 참고문헌 [101]이 `github.com/annaraymaker/maritime_spoofing_measurement`다(확인됨) ([v2 PDF](https://arxiv.org/pdf/2609.37676v2)).
- 같은 v2 윤리 절은 새로 찾은 사건의 불필요한 선박별 중간 자료는 공개하지 않는다고 적는다(확인됨) ([v2 PDF](https://arxiv.org/pdf/2609.37676v2)).
- 저장소는 공개 상태이고 2026-01-29 생성, 마지막 push 2026-05-21이다(확인됨) ([GitHub](https://github.com/annaraymaker/maritime_spoofing_measurement), [커밋](https://github.com/annaraymaker/maritime_spoofing_measurement/commits/main)).
- `dma_validation/results/`에 실제 실행 결과로 보이는 CSV가 있다. `baltic_episodes.csv`는 MMSI, 시작, 끝(분 단위), 지속, 위반 비율 열이고, `baltic_flagged_vessels.csv`는 MMSI별 축(E-W, N-S, cross, diagonal), 직선 적합 R², 최대 점프 km다. 기간은 2024-12-03~12-17이다(확인됨) ([results 폴더](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results)).
- 내가 센 값: 구간 97개, MMSI 20개, 구간 길이 30~432분(중앙값 90분), 육지 비율은 전부 0이다. 일별 확정 선박은 3~9척이다(확인됨, CSV 직접 집계).
- `noaa_validation/sample_results/`에는 2024-12-31 하루의 10척, 12개 구간이 있다. 최대 점프는 85.9~3,553.6 km다(확인됨) ([sample_results](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/noaa_validation/sample_results)).
- 전체 NOAA 파일 기준 결과는 확정 10척, 느슨한 기준 634척이다. 대조일 2025-01-01은 5척, 408척이다(확인됨) ([noaa_validation README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/noaa_validation/README.md)).
- 라이선스는 여전히 "Academic Review License"다. 재배포, 상업 이용, 파생물, 허가 없는 실데이터 실행, 심사 외 목적 사용을 금지하고, 채택되면 표준 오픈소스 라이선스로 공개할 의도라고만 적는다(확인됨, 2026-12-01 조회) ([LICENSE](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/LICENSE)).

#### 사건 날짜는 있지만 선박 ID가 없는 자료
- SeaSpoofFinder(arXiv 2602.16257): v2가 2026-02-20 철회됐고, 설명란은 논문이 말한 사이트가 더는 없다고 적는다. 대체 논문 언급은 없다(확인됨) ([arXiv](https://arxiv.org/abs/2602.16257)).
- 그러나 v1 HTML 본문은 지금도 열린다. 원천은 aisstream.io, 기간은 2025-12 중순~2026-02 중순, 2단계(점프 필터 후 같은 출발 지역 약 10 km에서 같은 목표 약 10 m로 간 선박 2척 이상) 방식이다. 정량 검증은 없다(확인됨) ([v1 HTML](https://arxiv.org/html/2602.16257v1)).
- v1에 날짜가 붙은 사례는 모스크바와 노보로시스크(2025-12-26~27), 발트와 칼리닌그라드, 상트페테르부르크, 무르만스크(2026-01-09~11), 하이파와 칼리닌그라드(01-18~20), 흑해와 암스테르담(01-21~23) 등이다. 선박 수와 MMSI는 없다(확인됨) ([v1 HTML](https://arxiv.org/html/2602.16257v1)).
- 같은 v1에서 상트페테르부르크 변위는 주로 남북 약 50 km, 일부 약 10 km다. 영향 지역은 약 25 km x 50 km다(확인됨) ([v1 HTML](https://arxiv.org/html/2602.16257v1)).
- Wayback 색인에 `seaspooffinder.github.io` 캡처 8개(2026-02-19~20)가 있지만 전부 404다. GitHub 사용자 `seaspooffinder`는 2026-02-16 생성, 공개 저장소 0개다(확인됨) ([Wayback CDX](http://web.archive.org/cdx/search/cdx?url=seaspooffinder.github.io&matchType=prefix), [GitHub 사용자](https://github.com/seaspooffinder)). 대체 판이나 데이터셋은 찾지 못했다(확인 못함). SpoofCloudFinder는 SeaSpoofFinder를 참고문헌 [17]로 인용하는 다른 저자의 작업이다(확인됨) ([SpoofCloudFinder PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf)).

#### 조사 대상 기관과 업체 (선박별 라벨 공개 없음)
- C4ADS는 2019년 "Above Us Only Stars" 뒤의 해상 GNSS 위조 보고서를 2023~2026년 범위에서 찾지 못했다(검색 요약). 2019 보고서는 9,883건, 1,300척 넘게를 다루고 데이터 부록은 없다(이전 조사 노트와 검색 요약 일치) ([C4ADS](https://c4ads.org/reports/above-us-only-stars/)).
- Global Fishing Watch: GNSS 위조, 재밍 전용 자료를 이번에도 찾지 못했다(검색 요약). 찾은 것은 의도적 AIS 끄기 연구뿐이다(범위 밖).
- Windward: 2025-06-15~18 하루 평균 972척, 최고 1,155척이 GPS 재밍을 겪었다는 집계가 있다. 데이터 공개는 없다(검색 요약) ([Windward 블로그](https://windward.ai/blog/middle-east-on-the-precipice-gps-jamming-in-the-arabian-gulf-and-strait-of-hormuz-disrupts-970-ships-daily/)).
- Wood Mackenzie: VesselTracker AIS로 2025-06-19 아살루예 인근에 76척 이상이 내륙 정박처럼 보였다고 적는다. 내려받을 자료는 없다(확인됨) ([Wood Mackenzie](https://www.woodmac.com/news/opinion/faked-signals-real-risks-ais-disruptions-spread-in-the-gulf/)).
- Kpler 백서 "False Positions at Sea"는 제재 선박 910척의 의도적 AIS 위조를 다룬다(범위 밖, 검색 요약) ([백서](https://www.kpler.com/whitepapers/false-positions-at-sea-distinguishing-ais-spoofing-from-gnss-interference)).
- Kpler 계정 이름의 저장소 `ais_spoof_relic_flag`는 수평선, 수직선, 원 패턴을 표시하는 코드뿐이다. 데이터와 라이선스가 없다(확인됨) ([GitHub](https://github.com/cpearce-kpler/ais_spoof_relic_flag)).
- Lloyd's List: 중동 걸프 전쟁 지역 GNSS 간섭 기사가 있다. 본문은 열지 않았다(제목만 확인됨) ([Lloyd's List](https://www.lloydslist.com/LL1156512/War-zone-GNSS-interference-surges-across-the-Middle-East-Gulf)).
- Pole Star: 14개 유럽 연안국 경고 서한 해설 페이지만 찾았다(검색 요약) ([Pole Star](https://www.polestarglobal.com/resources/14-states-russian-maritime-gps-interference/)).
- UT Austin Radionavigation Lab: 2026-03 글은 호르무즈에서 선박이 멈춰 있어도 원을 그리는 것처럼 보인다고 쓴다. 데이터, 선박 목록, 코드는 없다(확인됨) ([RNL](https://radionavlab.ae.utexas.edu/?p=5272)).
- gpsjam.org: 항공기 ADS-B(airplanes.live, ADS-B Exchange)를 24시간 단위 육각형으로 집계한다. AIS와 선박은 다루지 않는다(확인됨) ([FAQ](https://gpsjam.org/faq)).
- Stanford GNSS Interference Map: 여전히 ADS-B 기반이고 데이터 공급자는 AirNav Systems다. 첫 화면에 내려받기 링크가 없다(확인됨, 상태 변화 없음) ([rfi.stanford.edu](https://rfi.stanford.edu/)).
- EMSA: 2025-04-30자 SafeSeaNet 사고 보고 부속서가 GNSS 위조, 재밍을 회원국과 EMSA에 보고하도록 정한다. 공개 통계나 선박 목록은 찾지 못했다(검색 요약) ([EMSA 문서](https://emsa.europa.eu/ssn-main/documents/download/8282/1137/23.html)).
- 미국 MARAD 2026-004는 페르시아만, 호르무즈, 오만만 GNSS 간섭이 계속된다는 해역 단위 경고다(검색 요약) ([MARAD](https://www.maritime.dot.gov/msci/2026-004-persian-gulf-strait-hormuz-and-gulf-oman-iranian-attacks-commercial-vessels)).
- JMIC의 2026-03 초 노트는 24시간에 600건 넘는 GNSS 교란 보고를 적는다(검색 요약). 선박 ID는 없을 것이다(추정) ([JMIC 노트](https://www.steamshipmutual.com/sites/default/files/medialibrary/files/Update%20008%20-%20JMIC%20Advisory%20Note%2008_MAR_2026_FINAL.pdf)).
- NATO MARCOM, NATO Shipping Centre: 관련 공개 보고를 찾지 못했다(검색 요약).
- cybernews.space GNSS 트래커: 뉴스와 당국 발표를 AI 보조로 모은 사건 지도다. 선박 ID가 없고 위치는 대략값이라고 적는다(확인됨) ([트래커](https://www.cybernews.space/gnss-tracker/type/spoofing)).

#### 이전 조사 대상 상태 재확인
- Park 등 arXiv 2603.11055: v2가 2026-08-13에 올라왔다(1,659 KB). 초록 페이지에 게재 정보와 데이터 공개 문구가 없다(확인됨) ([arXiv](https://arxiv.org/abs/2603.11055)). v2 HTML은 404여서 본문 변경은 확인 못함. 검색 요약은 스푸핑 군집 17개, 재밍 군집 343개라고 하는데, 이전 노트의 "위조 일치 48건"과 단위가 다를 수 있다(확인 못함).
- Pik 사건표(Zenodo 11411991): 이번 API 조회가 오류를 돌려줘 상태 변화를 확인 못함. 항공 자료라는 이전 판단은 유지한다.

### Inferences
- 가설은 다음처럼 고쳐 적어야 한다(추정). 라벨이 붙은 공개 해상 GNSS 위조 데이터셋은 있다. 그러나 독립 검증된 정답, 드리프트형 위조, 크기나 속도 라벨, 재사용 라이선스를 함께 갖춘 자료는 없다.
- 두 반례 모두 "여러 척이 한 목표로 튀는" 지역형 위조만 잡는다. SpoofCloudFinder는 3 km 넘게, 50 kn 넘게 점프하는 후보만 보고, Raymaker는 5 km 잔차와 60 kn 기준을 쓴다(확인됨, 각 PDF와 README). 따라서 팀의 한 척 대상 느린 드리프트(0.3~1.5 m/s)는 구조적으로 라벨에 들어갈 수 없다(추정).
- 상용 업체(Windward, Kpler, Lloyd's List, Pole Star)는 수치만 발표하고 선박별 사건 목록은 팔거나 비공개다. 이번 조사에서 바뀐 점이 없다(추정).

### Gaps
- Flightradar24 GPS 재밍 지도는 열지 않았다. 항공 ADS-B 기반일 것으로 보지만 확인 못함.
- Lloyd's List Intelligence, Pole Star의 데이터 상품 조건은 페이지를 열지 않아 확인 못함.
- SpoofCloudFinder 논문의 게재처와 동료 심사 여부를 찾지 못했다.
- Park v2 본문의 데이터 공개 문구는 HTML이 없어 확인 못함.

## 질문 2. 공개 AIS 기록과 사건 목록을 짝지어 라벨을 만들 수 있는가, 이미 공개한 사례가 있는가

### Takeaway
가능하고, 이미 두 팀이 결과를 공개했다. Raymaker 저장소는 NOAA 2024-12-31 멕시코만과 DMA 2024-12-03~17 외레순 구간을 MMSI별 구간표로 냈고, SpoofCloudFinder는 DMA, Digitraffic, AISStream, AISHub의 2026년 4~5월 메시지에 라벨을 붙여 냈다. 그 밖에 DMA 2025-06 덴마크 분석, 페르시아만 원시 AIS(Hugging Face), 흑해 실시간 플래그 같은 부분 사례가 있다. Zenodo, Hugging Face, Kaggle에서는 해상 위조 라벨 데이터가 더 나오지 않았다.

### Cited Findings
- Raymaker 저장소의 짝: NOAA 일별 파일 `AIS_2024_12_31.zip`(사건일)과 `2025-01-01`(대조일), DMA `aisdk-2024-12-03.zip`~`aisdk-2024-12-17.zip` 15개, 범위 북위 54.5~56.5, 동경 11.0~14.0이다(확인됨) ([README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/README.md), [dma_validation README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/dma_validation/README.md)).
- 같은 저장소의 DMA 모듈은 기본으로 선박당 1분에 1점으로 솎는다(`--thin-seconds 60`). README에는 개발 환경에서 DMA 파일을 받지 못했다는 문장이 그대로 있다. 표본 zip이 합성이라는 경고도 있다(확인됨). 그런데 `results/`의 15일 결과는 2026-05-21 업로드로 들어 있다(확인됨, 커밋 목록). 실데이터로 나중에 돌린 결과로 보인다(추정) ([dma_validation README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/dma_validation/README.md)).
- NOAA 표본 zip은 `AIS_2024_12_31_SAMPLE.zip`이고 저장소 blob은 807,881 바이트다. README는 이 표본이 약 5 MB, 70척이고 확정 10척을 그대로 재현한다고 적는다(확인됨). 크기 표기가 다른 것은 압축 전후 차이일 수 있다(추정). DMA 표본과 달리 합성 표시가 없어 실제 NOAA 부분집합으로 보인다(추정) ([noaa_validation README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/noaa_validation/README.md)).
- SpoofCloudFinder의 원천 구성은 아래와 같다(확인됨, PDF 표 추출을 월별 합계 156M과 200M으로 검산) ([논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf), [README](https://github.com/digital-freelancing/SpoofCloudFinder/blob/main/README.md)):
  - 학습 4월: AISStream 04-01~14 70M건, DMA 04-15~21 76M건, Fintraffic 04-22~30 10M건
  - 평가 5월: AISHub 05-08~14 49M건, AISStream 05-01~07 16M건, DMA 05-22~31 121M건, Fintraffic 05-15~21 14M건
  - 논문 본문은 평가 세트를 약 1.98억 건, 18.1만 척으로 적는다. README는 5월을 2억 건, 18만 척으로 적어 약간 다르다.
- DMA 2025-06 덴마크 분석(`ThemistoklisSakkas/maritime-ais-gnss`, 2026-11-16 생성): DMA 2025-06-02~06의 9,470만 메시지에서 0.5도 셀, 1시간 단위로 불가능한 점프를 표시했다. 플래그 셀시간 24개는 모두 보른홀름 주변이고 6월 5일에 최대 16척(9.7%)이다. 공개 정답이 없다고 README가 밝히고, 선박은 키를 쓴 가명으로만 나온다. 원시 AIS는 넣지 않았고 코드는 MIT다(확인됨) ([GitHub](https://github.com/ThemistoklisSakkas/maritime-ais-gnss)).
- 페르시아만 원시 AIS(`yasumorishima/hormuz-ais`): Hugging Face 데이터셋에 2026-10-06부터 일별 parquet가 있고 카드 라이선스는 "other"다(확인됨) ([Hugging Face API](https://huggingface.co/api/datasets/yasumorishima/hormuz-ais)). 수집은 aisstream.io를 15분마다 180초씩 표본한다. README는 2026-03 보관분(4.3만여 점, 384척)에서 수백 척이 한 점을 보고하는 비현실적 위치를 언급하지만 위조 라벨은 없다. 2026-09 측정에서는 해협 안 수신이 0이었다고 적는다(확인됨) ([GitHub](https://github.com/yasumorishima/hormuz-ship-tracker)).
- 흑해 실시간 추적기(`AlexGP32/BlackSeaAIS`): aisstream.io 흑해 메시지를 Postgres(Supabase)에 쌓고 위치마다 `is_plausible` 플래그(Natural Earth 1:50m 육지 판정에 0.002도 여유, 속도 판정)를 붙인다. 저장소에 데이터 덤프는 없다(확인됨) ([GitHub](https://github.com/AlexGP32/BlackSeaAIS)). 라이브 지도가 공개 anon 키로 DB를 읽으므로 기록을 볼 수는 있을 것이다(추정, 접속하지 않음).
- Jammertest 경로: Kystverket의 2023년 38주 보고서는 SOLAS 수신기(Furuno GP-170, SAAB R5 SUPREME NAV MkII, JRC JLR-8600)를 **렌터카**에 달고 NMEA를 원시와 해석본으로 기록했다. 위조 시험에서 JRC가 가짜 경로를 정확히 따라갔다. 이동 중 시험 자료는 분석하지 않았고, 상당한 데이터를 저장해 두었다고만 적는다(확인됨) ([Kystverket 보고서](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf)). AIS가 아니고 바다도 아니며 공개되지 않았다(확인됨).
- FFI의 Jammertest 2022 정리 문서는 데이터를 원하면 연락처를 통해 받으라고 안내한다(검색 요약). 기관 요청 경로로 기록할 수 있다. 선박 AIS가 들어 있는지는 확인 못함 ([FFI](https://ffi.no/publikasjoner/arkiv/jammertest-2022-jamming-and-spoofing-lessons-learned)).
- Barents와 Finnmark: Kystverket의 선박 위치 분석 공개본은 찾지 못했다. 2025-08 Nkom이 해안경비함 KV Barentshav와 키르케네스~보초피오르 사이를 측정했다는 보도만 있다(검색 요약) ([High North News](https://en.highnorthnews.com/business/gps-disruptions-at-lower-altitudes-close-to-norways-border-to-russia/1110164)).
- 에스토니아 EST-GNSS-RFI(Zenodo 20478350): 나르바, 탈린 육상 u-blox F9P 기록 4세트, CC BY 4.0, zip 185 MB다. 해상 아님(확인됨) ([Zenodo](https://zenodo.org/records/20478350)).
- 저장소 검색 결과(2026-12-01):
  - Zenodo API 9개 질의(각 상위 25건): 해상 AIS 위조 라벨 데이터 없음. 새로 본 것은 EST-GNSS-RFI와 데이터 없는 프리프린트 "The Assay Problem"(2026-09-24, PDF 414 KB)이다(확인됨) ([Zenodo 질의](https://zenodo.org/api/records?q=AIS%20spoofing), [23090787](https://zenodo.org/records/23090787)).
  - Hugging Face `spoof` 검색 95건: 해상 0건, GNSS는 합성 2건뿐이다(확인됨) ([HF API](https://huggingface.co/api/datasets?search=spoof&limit=100)).
  - Kaggle 익명 API: `ais spoofing` 1건(이미 아는 Vessel Waypoint Routes), `gps spoofing ship` 0건, `gnss interference` 12건(해상 아님), `gps jamming ais` 0건이다(확인됨) ([Kaggle API](https://www.kaggle.com/api/v1/datasets/list?search=ais%20spoofing)).
  - GitHub `AIS spoofing` 갱신순 43개: 새로 생긴 것은 대부분 실시간 대시보드나 합성 실험이다. 실제 AIS 라벨 파일을 낸 곳은 위 두 반례 말고 찾지 못했다(README 연 곳은 확인됨, 나머지는 설명문 기준) ([GitHub 검색](https://github.com/search?q=AIS+spoofing&type=repositories&s=updated)).
- GPS Solutions 2026 발트 TDOA 논문은 데이터 생성, 분석이 없다고 적는다(검색 요약) ([Springer](https://link.springer.com/article/10.1007/s10291-026-02061-5)).
- Kriezis 등 arXiv 2509.13600은 동지중해 선박 수신기 기록을 포함하지만 데이터 공개는 찾지 못했다(검색 요약) ([arXiv](https://arxiv.org/abs/2509.13600v1)).
- Androjna 등 2021(엘바 섬 2019-12 사례)은 근거 자료가 비공개라 참고문헌에서 뺐다고 심사 기록에 나온다(검색 요약) ([심사 기록](https://mdpi.com/2076-3417/11/11/5015/review_report)).

### Inferences
- 팀이 직접 짝을 만든다면 가장 쉬운 조합은 NOAA 2024-12-31 멕시코만과 DMA 2024-12-03~17이다. 사건일, 대조일, 범위가 이미 공개돼 있다(확인됨). 다만 Raymaker 코드를 돌리는 것은 라이선스가 금지하므로 방법을 논문대로 다시 구현해야 한다(추정).
- DMA 수신 범위가 동경 25도까지라는 SpoofCloudFinder 표의 범위 값([4,51,25,59])이 맞다면 칼리닌그라드 2026-04~05 사건도 DMA만으로 다시 볼 수 있다(추정, PDF 표 추출값).
- AISStream과 AISHub는 실시간 피드라 과거 기간을 다시 받을 수 없다. 그 원천에 걸린 라벨은 재현이 어렵다(추정).
- Jammertest는 시험 시각과 위조 경로가 정해진 유일한 "정답 있는" 경로지만, 지금까지 공개된 자료는 육상 수신기이고 선박 AIS가 아니다(확인됨, 보고서).

### Gaps
- Scientific Data, Data in Brief, IEEE Xplore, Journal of Navigation, Ocean Engineering 목차를 따로 훑지 못했다. 이번 일반 검색에서는 해당 학술지의 해상 위조 데이터 논문이 나오지 않았다.
- CNKI 등 중국어 데이터베이스(상하이 원형 위조)는 이번에도 보지 못했다.
- BlackSeaAIS의 공개 DB 내용, 기간, 라이선스는 접속하지 않아 확인 못함.
- Digitraffic 과거 조회 깊이는 이번에도 확인 못함.

## 질문 3. 후보별 라벨 방식, 검증, 시간 해상도, 위조 크기와 유형, 사건 수, 원시 궤적, 라이선스, 크기, URL

### Takeaway
조건 (1), (2), (4)를 함께 채우는 공개 자료는 SpoofCloudFinder 데이터셋이 유일하다. 조건 (3)(유형과 크기, 드리프트 속도)은 어떤 후보도 열로 주지 않는다. Raymaker 출력은 MMSI별 구간과 점프 크기를 주지만 사용 금지 라이선스이고, DMA 결과는 SAR 항공기로 보이는 MMSI가 섞여 있다.

### Cited Findings

#### SpoofCloudFinder 데이터셋
| 항목 | 값 |
|---|---|
| URL | [GitHub](https://github.com/digital-freelancing/SpoofCloudFinder), [논문 PDF](https://spoofcloudfinder.digitalfreelancing.co.uk/SpoofCloudFinder.pdf), [실시간 API](https://spoofcloudfinder.digitalfreelancing.co.uk/api/events) |
| 라벨 | 메시지별 `y_true`(bool). 양성은 위조 목표 지역 안의 메시지뿐이고 원래 항적과 복귀 점은 음성이다(확인됨, README와 논문 3.1절). 시작, 끝 시각 열은 없다(확인됨) |
| 라벨 방법과 검증 | 점프 후보를 저자 측 전문가가 눈으로 판정. 독립 검증 없음, 순환 검증 위험을 저자가 인정(확인됨, 논문) |
| 시계열 | `timestamp, mmsi, lat, lon, sog, cog`(확인됨). 노트북 예시 한 척의 연속 간격은 3분 45초, 1분 53초다(확인됨, 노트북 출력). 원천별 실제 간격과 부분집합 추출 기준은 확인 못함 |
| 위조 유형, 크기 | 열 없음(확인됨). 논문은 3 km 넘고 50 kn 넘는 점프를 후보로, 1 km와 3시간 ST-DBSCAN, 3척 이상, 10건 이상, 10분 넘는 군집을 위조로 본다(확인됨). 드리프트 속도 정보 없음(확인 못함) |
| 사건 수 | 평가 세트 기준 군집 385개(확인됨). 저장소 파일 안의 사건 수는 확인 못함 |
| 원시 궤적 | 포함. 다만 전체 수집분이 아니라 라벨 부분집합(확인됨, README) |
| 데이터 품질 | lat 최소 -90, 최대 91, sog 최대 333, cog 최대 409.5로 AIS 결측 표지값이 남아 있다(확인됨, README 표). README는 원래 열이 9개라고 하면서 스키마에 8개만 적는다(확인됨) |
| 라이선스 | 저장소 라이선스 없음(GitHub API null, 확인됨). 원천 약관(DMA, AISStream, AISHub)에 따른 재배포 가능 여부는 확인 못함. 라이선스가 없으면 기본 저작권이 적용돼 재배포가 안 된다고 보는 편이 안전하다(추정) |
| 크기 | 67,837,770 바이트 parquet, 2,909,832행, MMSI 14,373(확인됨) |
| 조건 | (1) 충족, 단 목표 지역 정의 / (2) 충족 / (3) 미충족 / (4) 충족 |

#### Raymaker 등 저장소 출력 (NOAA, DMA)
| 항목 | 값 |
|---|---|
| URL | [GitHub](https://github.com/annaraymaker/maritime_spoofing_measurement), [DMA results](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/dma_validation/results), [NOAA sample_results](https://github.com/annaraymaker/maritime_spoofing_measurement/tree/main/noaa_validation/sample_results), [논문 v2](https://arxiv.org/pdf/2609.37676v2) |
| 라벨 | MMSI별 구간 시작, 끝(분 단위)과 위반 비율(확인됨) |
| 라벨 방법 | 등속 칼만 잔차 5 km, 60 kn, 육지(기본 꺼짐) 위반을 30분 창에서 70% 넘으면 시작, 120분 정상이면 끝, 최소 30분(확인됨, [README](https://github.com/annaraymaker/maritime_spoofing_measurement/blob/main/README.md)) |
| 검증 | Spire 결과와 같은 지역, 같은 기하 재현(NOAA 10/634 대 Spire 13/1,196), 대조일 비교(확인됨, NOAA README와 v2 PDF). 사건별 정답 대조는 없음(확인 못함) |
| 시간 해상도 | 분 단위. NOAA 약 1분 간격(이전 조사), DMA는 1분으로 솎음(확인됨) |
| 위조 유형, 크기 | 축 분류와 직선 R², 최대 점프 km. NOAA 표본 85.9~3,553.6 km, DMA 146~8,760 km(확인됨, CSV). 점프형만 있음 |
| 사건 수 | DMA 구간 97개, MMSI 20개. NOAA 표본 구간 12개, 10척(확인됨, 직접 집계) |
| 품질 문제 | NOAA 10척 중 4척이 자리표시 MMSI(200000000 등)라고 README가 밝힌다(확인됨). DMA 20개 중 7개 MMSI가 111로 시작하고 구간 97개 중 77개를 차지한다(확인됨, 집계). 111로 시작하는 9자리 MMSI는 SAR 항공기 형식이라 60 kn 기준에 걸린 오탐일 가능성이 크다(추정, ITU 형식 지식). 8,000 km대 점프도 위조보다 잘못된 위치값으로 보인다(추정) |
| 원시 궤적 | NOAA 표본 zip 70척(실제 부분집합으로 추정), DMA 표본은 합성(확인됨). 전체는 NOAA, DMA 공개 기록에서 다시 받아야 함 |
| 라이선스 | Academic Review License, 재배포, 파생, 심사 외 사용 금지(확인됨). 논문 채택 후에도 2026-12-01 현재 그대로(확인됨) |
| 크기 | 결과 CSV 합계 약 0.5 MB, 저장소 1.6 MB(확인됨, API size) |
| 조건 | (1) 알고리즘 라벨 / (2) 원천 공개 기록으로 가능 / (3) 점프 크기만 / (4) 충족(항공기 혼입 주의). 라이선스 때문에 지금은 사용 불가 |

#### SeaSpoofFinder (철회)
| 항목 | 값 |
|---|---|
| URL | [arXiv](https://arxiv.org/abs/2602.16257), [v1 HTML](https://arxiv.org/html/2602.16257v1) |
| 라벨 | 지역과 날짜 범위만. MMSI, 선박 수 없음(확인됨) |
| 유형, 크기 | 원형 목표 여러 개, 정적 목표 여러 개, 단일 정적 목표(확인됨). 상트페테르부르크 남북 약 50 km(확인됨) |
| 원시 궤적 | 없음. 데이터 사이트 삭제, Wayback도 404만 남음(확인됨) |
| 라이선스 | v2 철회로 라이선스 없음 표시(확인됨) |
| 조건 | (1) 날짜 수준 / (2) 없음 / (3) 패턴만 / (4) 충족. 사용 불가 |

#### 부분 후보 요약
| 자료 | (1) 라벨 | (2) 시계열 | (3) 유형, 크기 | (4) 해상 | 비고 |
|---|---|---|---|---|---|
| [ThemistoklisSakkas DMA 2025-06](https://github.com/ThemistoklisSakkas/maritime-ais-gnss) | 셀시간 단위 규칙 플래그 | 원천 DMA 공개 | 없음 | 예 | 가명 처리, 정답 없음, MIT 코드(확인됨) |
| [hormuz-ais](https://huggingface.co/datasets/yasumorishima/hormuz-ais) | 없음 | 15분마다 180초 표본 | 없음 | 예 | 라이선스 "other"(확인됨) |
| [BlackSeaAIS](https://github.com/AlexGP32/BlackSeaAIS) | `is_plausible` 규칙 플래그 | DB 안에 있음(추정) | 없음 | 예 | 덤프 없음(확인됨) |
| [SpoofCloudFinder 실시간 API](https://spoofcloudfinder.digitalfreelancing.co.uk/api/events) | 사건 단위, MMSI 없음 | 없음 | 없음 | 예 | 2026-03 이후 지역 5곳(확인됨) |
| [Kystverket Jammertest 2023](https://kystverket.no/globalassets/kunnskapsdatabase/sjosikkerhet/rapporter/rapport-etter-uke-38-23-jamming-andoya_kyv.pdf) | 시험 일정(비공개) | NMEA(비공개) | 위조 경로 그림 | 아니오(차량) | 선박용 수신기 반응 참고(확인됨) |
| [Park 등](https://arxiv.org/abs/2603.11055) | 사건 추정만 | 비공개 | 약 200 m 점프(이전 조사) | 예 | v2 2026-08-13(확인됨) |

### Inferences
- 팀 탐지기 시험에 바로 쓸 만한 것은 SpoofCloudFinder parquet 하나다. 쓴다면 "점프형 지역 위조에서 거짓 경보와 놓침" 확인 용도에 그친다. 양성이 목표 지역 메시지뿐이라 위조 시작 직후 구간(원래 항적 끝 부분)은 음성으로 들어 있다(확인됨, 라벨 정의). 이 점을 모르고 쓰면 탐지 지연 평가가 틀어진다(추정).
- 라이선스가 없으므로 팀 저장소, 이미지, 시연에 표본을 넣지 말아야 한다. 이전에 DMA 표본을 넣지 않은 팀 원칙과 같다(추정).
- Raymaker DMA 결과를 사건 목록으로 인용하려면 111로 시작하는 MMSI를 빼고 다시 세야 한다. 빼면 13개 MMSI, 20개 구간이 남는다(계산: 20-7, 97-77). 남은 것도 수천 km 점프가 섞여 있어 위조 확정 목록으로 쓰면 안 된다(추정).
- 드리프트형(팀 범위 0.3~1.5 m/s) 실제 라벨은 여전히 공개 자료에 없다. 이 부분은 시뮬레이션 근거를 유지해야 한다(추정).

### Gaps
- SpoofCloudFinder parquet 안의 원천별 비율(`original_file`), 실제 보고 간격 분포, 사건별 시작과 끝은 파일이 20 MB를 넘어 받지 않았으므로 확인 못함. 팀이 쓰기로 하면 내려받기 승인이 먼저 필요하다.
- SpoofCloudFinder의 원천 약관 중 AISHub와 AISStream의 재배포 조건은 확인 못함.
- Raymaker 저장소의 공개 라이선스 전환 시점은 알 수 없다. 팀 규칙상 저자 문의는 하지 않으므로 "라이선스 갱신 대기"로 둔다.
- Raymaker DMA 결과가 실제 DMA 파일로 돌린 것인지는 커밋 기록과 README가 어긋나 확인 못함(추정만 가능).
