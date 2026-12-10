# 정부·공개 AIS 출처 조사 (gov_open_ais)

접근일: 2026-11-02. 모든 페이지는 이날 읽었다.

표기 규칙:
- **확인됨**: 해당 출처 페이지를 열어 내용을 확인했다. 웹 조회 도구가 변환한 본문 기준이며, 데이터 파일은 내려받지 않았다.
- **확인 못함**: 찾지 못했거나 페이지가 그 내용을 말하지 않는다.
- **추정**: 내 판단이다. 근거를 함께 적었다.
- **검색 요약만**: 원문을 열지 못해 검색 결과 요약으로만 본 내용이다. 확인됨으로 세지 않는다.

정면·횡단 상황은 어느 후보에도 라벨이 없었다. 카드의 해당 항목은 모두 추출 가능성에 대한 추정이다.

## 어느 국가 기관이 과거 AIS 위치를 공개하는가

### Takeaway
선박별 항적으로 과거 AIS를 내려받을 수 있는 새 국가 출처는 이번 조사 범위에서 찾지 못했다. 가장 가까운 것은 노르웨이 Kystverket의 HAIS(기존 후보 보충 참고)이고, 호주 AMSA는 월별 파일을 공개하지만 선박 식별자를 뺀다. 영국은 항적선을 공개하지만 시각과 속도가 보이지 않는다. 핀란드와 싱가포르는 실시간 중심이고, 나머지는 신청제이거나 격자 통계이거나 공개 자체를 찾지 못했다.

### Cited Findings
- 호주 AMSA: 2026년 9월분까지 월별 Vessel Tracking Data를 내려받을 수 있게 올려 두었다 — [AMSA Digital Data](https://www.operations.amsa.gov.au/spatial/DataServices/DigitalData). 다만 서비스 제공사와의 계약 때문에 선박 식별 정보는 제공하지 않고, 맞춤 추출도 하지 않는다 — [AMSA Spatial](https://www.operations.amsa.gov.au/spatial/). 카드 G3.
- 핀란드 Digitraffic: 실시간 위치 API와 MQTT를 CC BY 4.0으로 공개한다. 공식 과거 보관본은 찾지 못했다 — [Digitraffic 해양 문서](https://www.digitraffic.fi/en/marine-traffic/), [약관](https://www.digitraffic.fi/en/terms-of-service/). 카드 G1.
- BarentsWatch: Historic API라는 이름이지만 최근 14일만 제공한다 — [Historic AIS API](https://developer.barentswatch.no/docs/AIS/historic-ais-api/). 카드 G2.
- 영국 MMO: 익명화한 AIS 항적선을 연도별로 공개한다. 2015년과 2019년 기록을 열어 봤다 — [2015](https://ckan.publishing.service.gov.uk/dataset/anonymised-ais-derived-track-lines-2015), [2019(웨일스 포털)](https://datamap.gov.wales/layergroups/appdata-wg-marine:ais_transit_line_2019/metadata_detail). 카드 G4.
- 포클랜드 제도: 2014-05-27부터 2026-01-31까지의 AIS CSV 묶음이 있으나 접근 등급이 허가 사용자 전용으로 표시된다 — [SAERI 데이터 포털](https://dataportal.saeri.org/it/dataset/8b763d81-abe7-4b2f-b6cc-384ef54884fc/resource/0f54d77d-eec6-48c5-8e0b-eb32892ccf86). 카드 G5.
- 싱가포르 MPA: 2026년 4월 공개한 OCEANS-X의 주요 데이터에 싱가포르 해역 선박 위치가 포함되고, 공개 데이터는 연구 목적으로도 쓸 수 있다고 보도됐다 — [Maritime Gateway(2차 출처)](https://www.maritimegateway.com/singapore-launches-oceans-x-to-digitise-maritime-connectivity/). 카드 G6.
- 스웨덴 Sjöfartsverket: 라이선스 계약과 승인된 연구 목적, 결과 배포 시 별도 허가를 요구한다는 내용이 보인다. 제품 안내서 PDF를 열지 못해 **검색 요약만**이다 — [RAIS 제품 안내서](https://www.sjofartsverket.se/contentassets/64ca58bc12ab456bac6f3a04850ab10c/produktblad_rais.pdf).
- 캐나다: 정부 포털에서 찾은 것은 DFO의 선박 밀도 지도 시리즈뿐이고 항적 공개는 찾지 못했다 — [Open Canada 검색](https://search.open.canada.ca/opendata/?search_text=AIS). 라이선스는 Open Government Licence – Canada로 보이나 **검색 요약만**이다 — [2019년 기록](https://open.canada.ca/data/en/dataset/0af975f1-bb45-40e6-b8d8-9ae4909f1dc6). 캐나다 정부가 Spire에서 AIS를 구매했다는 보도도 있다(**검색 요약만**) — [MarineLink](https://marinelink.com/news/spire-wins-canadian-government-contract-515038).
- 홍콩 해사처: 2026~2028 공개 계획 전문을 읽었다. AIS나 선박 위치 데이터는 공개분에도 계획분에도 없고, 입출항 정보뿐이다 — [Open Data Plan 2026-2028](https://www.mardep.gov.hk/filemanager/en/share/aboutus/pdf/MD-Consolidated-Annual-Open-Data-Plan--Spatial-Data-Plan-included--for-2026-2028-E-v1.0.pdf). VTMS 데이터셋도 입출항 정보다 — [data.gov.hk](https://data.gov.hk/en-data/dataset/hk-md-mardep-vessel-traffic-management-system-report/resource/5aa003d3-4bc1-4b57-b839-8e54e282dd1b).
- 대만: 항만별 입출항 데이터만 찾았다. 화롄항 데이터는 최근 24시간 입출항 시각 XML이고 위치 언급이 없다 — [data.gov.tw 8111](https://data.gov.tw/dataset/8111). 국제 상항 입출항 데이터에 MMSI가 포함된다는 내용은 **검색 요약만**이다 — [data.gov.tw 99641](https://data.gov.tw/dataset/99641).
- HELCOM: 공개 산출물은 1km 격자 밀도와 통과선 횡단 건수다 — [밀도 2016-2020](https://metadata.helcom.fi/geonetwork/srv/api/records/61121048-3848-4ed7-8f96-a67ce8133fe1), [밀도 2011-2015](https://metadata.helcom.fi/geonetwork/srv/api/records/1fd5298f-d3be-4c5f-bb05-3dc66a8eea6b), [통과선 2006-2020](https://metadata.helcom.fi/geonetwork/srv/api/records/4987669b-262e-46ef-8800-3ccfb3b93313). 원시 AIS는 사무국에 신청하고 모든 당사국이 승인해야 한다는 규정이 있다(2007년 개정문, **검색 요약만**) — [HELCOM AIS 협정 개정](https://archive.iwlearn.net/helcom.fi/stc/files/Krakow2007/Amendment%20to%20the%20HELCOM%20AIS%20Agreement.pdf).
- EMODnet: 선박 밀도와 항로 밀도 격자 래스터만 제공한다 — [EMODnet Human Activities](https://emodnet.ec.europa.eu/en/human-activities).

### Inferences
- 추정: 정부 공개의 공통 패턴은 "실시간은 공개, 과거는 격자 통계 또는 신청제"다. AMSA처럼 민간 수신망 계약이 식별자 공개를 막는 경우도 있어, 새 국가 공개를 더 찾아도 선박별 연속 항적이 나올 가능성은 낮아 보인다.
- 추정: 발트해에서 무료로 선박별 항적을 만들려면 Digitraffic을 직접 기록하는 편이 HELCOM 신청보다 현실적이다. 학생 팀이 모든 당사국의 승인을 받기는 어렵다.

### Gaps
- 일본: 해상보안청과 海しる에서 AIS 과거 위치 공개를 찾지 못했다. 공개가 없다는 뜻이 아니라, [海しる](https://www.msil.go.jp/) 페이지가 비어 있게 읽혔고 검색도 관련 공식 문서를 돌려주지 않았다.
- 대만: 항무국 AIS 시스템(mpbais.motcmpb.gov.tw)은 연결이 거부되었고 data.gov.tw 검색 화면도 결과를 표시하지 않았다.
- 에스토니아: 공개 포털이 [andmed.eesti.ee](https://andmed.eesti.ee/datasets?search=AIS)로 옮겨졌는데 검색 결과가 표시되지 않았다. Transpordiamet의 AIS 공개는 찾지 못했다.
- 캐나다: 키워드 "Automatic Identification System"에 14건이 걸린다고 표시됐으나 2건만 볼 수 있었다. 2025년판 밀도 지도는 검색 화면에 제목이 보였으나 상세 페이지를 열지 못했다.
- 아일랜드, 뉴질랜드, 네덜란드, 독일, 중국 해사국, 동남아 국가 포털은 직접 열지 않았다. 묶음 검색 1회와 중국·말라카 검색 1회에서 공식 출처가 나오지 않았을 뿐이다.

## 제외 목록 밖의 한국 출처에 선박 위치가 있는가

### Takeaway
새로 찾은 것은 네 갈래다. 울산항만공사 항내 선박위치 API(위도·경도·SOG·COG), 해양수산부 융합 항적도 2종, AI Hub 제주 어선 항적, GICOMS 승인제 항적 제공이다. 다만 "한국 해역, 식별자 유지, 시간순 항적, 즉시 공개"를 모두 갖춘 출처는 찾지 못했다. 국립해양조사원과 해양환경공단에는 AIS 위치 데이터가 없었다.

### Cited Findings
- 울산항만공사가 2025년 12월 항내 선박위치정보 API를 공개했다. 카드 K1 — [data.go.kr 15156631](https://www.data.go.kr/data/15156631/openapi.do).
- 해양수산부 해양공간정책과가 AIS·V-PASS 기반 융합 선박 항적도를 공개했다. 카드 K2 — [data.go.kr 15126803](https://www.data.go.kr/data/15126803/fileData.do). 어선 항적도는 암호화 ID를 쓴다. 카드 K3 — [data.go.kr 15126806](https://www.data.go.kr/data/15126806/fileData.do).
- 지능형해양수산재난정보체계 AIS 정보는 수신시각·속도·방위는 있으나 열 목록에 위도·경도가 없다. 카드 K4 — [data.go.kr 15141997](https://www.data.go.kr/data/15141997/fileData.do).
- GICOMS는 로그인 후 마이페이지에서 신청하고 관리자가 승인하면 열람하는 선박항적정보제공 서비스를 안내한다. 카드 K5 — [GICOMS](https://www.gicoms.go.kr/).
- AI Hub에 제주 연근해 어선 AIS 항적 데이터가 있다. 카드 K6 — [AI Hub 71754](https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71754).
- 해양경찰청 항만별 해상통행량은 0.5마일 격자의 월별 집계이고, 전체 관할구역 자료는 별도 요청이 필요하다 — [여수 15080530](https://www.data.go.kr/data/15080530/fileData.do).
- 부산항만공사는 2026년 10월 Port-i에 전 세계 AIS 조회와 기간별 항적 조회를 넣었다고 발표했다. 기사에 이용 대상이나 API 언급은 없다 — [파이낸셜뉴스](https://www.fnnews.com/news/202610071046230644).
- 국립해양조사원: 바다누리 소개 페이지의 데이터는 조위·부이·해양과학기지 관측이고 AIS는 없다. 옛 바다누리 Open API 종료 공지(2026-04-01)도 보인다 — [바다누리](https://www.khoa.go.kr/oceangrid/khoa/intro.do).
- 해양환경공단: 선박정보 데이터셋은 선박 제원이고 좌표·시각 열이 없다 — [15149347](https://www.data.go.kr/data/15149347/fileData.do).
- 해양공간 통합정보시스템: 첫 페이지에 AIS나 통항 자료 언급이 없다 — [msp.go.kr](https://www.msp.go.kr/).
- 여수광양항만공사 관제정보는 작업 이력이고 위치 좌표가 없다 — [15158718](https://www.data.go.kr/data/15158718/openapi.do). 울산항 운항정보(입항·접안 등 절차)도 열 목록에 좌표가 없다 — [15156628 메타데이터](https://www.data.go.kr/catalog/15156628/openapi.json).
- 집계뿐이어서 후보에서 뺀 해양수산부 데이터: [AIS선박통계 15142154](https://www.data.go.kr/biz/dcat/metadata/15142154.do)(MMSI·등록일·건수), [AIS 위치정보 통계 15072109](https://www.data.go.kr/catalog/15072109/fileData.json)(해구별 척수), [AIS 정적정보 15120920](https://www.data.go.kr/data/15120920/fileData.do)(국적별 척수).

### Inferences
- 추정: 융합 항적도 2종의 담당 부서 전화번호(051-773-6092)가 해양공간 통합정보시스템 문의 번호와 같다. 해양공간 포털에서 찾던 통항 자료가 data.go.kr로 나온 형태일 수 있다.
- 추정: 공공데이터포털에는 AIS 관련 데이터가 소량씩 흩어져 있어 포털 안 검색어를 바꿀수록 더 나왔다(이번에도 마지막 검색에서 어선 항적도가 나왔다). 찾지 못한 데이터가 더 있을 수 있다.

### Gaps
- 해양교통안전공단 MTIS는 [첫 페이지](https://mtis.komsa.or.kr/)가 제목만 읽혀 데이터 제공 여부를 확인하지 못했다.
- GICOMS 신청 자격, 제공 형식, 심사 기준은 확인 못함. 로그인이 필요해 더 들어가지 않았다.
- 인천항만공사 AIS API는 검색에서 나오지 않았다. 항만공사별 기관 필터로 직접 보지는 못했다.
- 부산 Port-i 이용 조건과 API 여부는 확인 못함.

## 직접 기록할 수 있는 무료 서비스와 약관

### Takeaway
약관까지 분명한 것은 Digitraffic(CC BY 4.0)이다. aisstream.io는 무료이고 도쿄만 91일 연속 기록 사례가 있지만, 저장과 재사용을 다룬 약관을 찾지 못했다. AISHub는 수신기를 직접 운영해야 하고, Global Fishing Watch는 원시 위치를 주지 않는다.

### Cited Findings
- aisstream.io: 카드 S1. 공개 약관 페이지를 찾지 못했고, `/terms`는 404다 — [개인정보 처리방침](https://aisstream.io/privacypolicy). 깃허브 이슈에 장기 저장과 상업 이용 허가를 묻는 글이 여럿 있는데, 열어 본 두 건에는 답변이 없었다 — [#331](https://github.com/aisstream/issues/issues/331), [#334](https://github.com/aisstream/issues/issues/334).
- aisstream.io를 91일 구독해 도쿄만을 분석한 논문이 있다. 초 단위 시각과 소수 6자리 위경도로 저장했다 — [arXiv 2601.20211](https://arxiv.org/html/2601.20211).
- AISHub: 운영 중인 수신기와 원시 NMEA 피드 없이는 가입이 승인되지 않는다. 좋은 스테이션 기준(7일 평균 선박 10척, 가동률 90%, 다운샘플 60초 이하, 지연 10초 이하)을 맞춰야 API 키를 받는다 — [가입 조건](https://www.aishub.net/join-us). 카드 S2.
- AISHub 약관(2026-10-08 갱신)은 파생물 제작과 판매를 허용하지만 위치·항적을 포함한 원시 데이터의 재배포는 금지한다. 기존 회원에게는 2027-01-01부터 적용된다 — [Terms of Use](https://www.aishub.net/terms).
- Global Fishing Watch: 쓰는 원시 AIS가 상용 데이터라 공개할 수 없다고 밝힌다 — [FAQ](https://globalfishingwatch.org/faqs/can-i-download-raw-ais-data/). API는 비상업 전용이고 CC BY-NC 4.0을 따르며 일 5만, 월 150만 요청 제한이 있다 — [License and Rate Limits](https://globalfishingwatch.org/our-apis/documentation/docs/license-rate-limits). 공개 제품 목록에 항적 엔드포인트는 없다 — [API 문서](https://api-doc.globalfishingwatch.org/). 카드 S3는 대신 공개된 학습 표본이다.
- AIS-catcher 커뮤니티: 스테이션 데이터를 공유하는 구조이고 별도 API나 데이터 이용 약관은 찾지 못했다 — [문서](https://docs.aiscatcher.org/community). AIS Friends는 관련 결과가 없었다.

### Inferences
- 추정: 1분 스냅샷(AISHub)은 540~800초 실행에 위치 9~13개만 준다. 3분 스냅샷(싱가포르)은 3~4개다. 주변선 움직임을 재현하려면 메시지 단위 스트림(aisstream, Digitraffic MQTT)이 낫다.
- 추정: aisstream 기록물은 약관이 불명확하므로, 팀 내부 시뮬레이션 입력으로만 쓰고 원시 파일은 공개하지 않는 편이 안전하다. 논문 사례는 관행일 뿐 허가의 근거는 아니다.

### Gaps
- aisstream.io 한국 연안 수신 범위는 확인 못함. 깃허브 이슈 1페이지에 아시아·한국 제목은 없었고, 공개 이슈 231건 중 첫 페이지만 봤다.
- aisstream.io 운영 주체는 확인 못함. 법인명이나 주소가 페이지에 없다.
- AISHub 키로 받은 데이터를 얼마나 보관할 수 있는지는 약관에 명시가 없다.

## 상용 업체의 학생·학술 접근 조건

### Takeaway
학생 할인이나 무료 학술 프로그램을 명시한 상용 업체는 찾지 못했다. Kpler는 대학 연구를 용도로 적지만 가격은 데모 요청으로만 안내하고, VesselFinder는 표본이 있으나 가격은 견적제다. 연구자 무료 경로는 있어도 룩셈부르크·유럽·북미 협력 대상이라 한국 학생 팀에는 맞지 않아 보인다(추정).

### Cited Findings
- Kpler(유료, 가격 비공개): 2010년부터의 과거 AIS, 15년 이상, 1000억 건 이상 메시지. 날짜·해역·MMSI·선종 필터가 있고, 대학 연구 용도를 적어 두었다. 가격은 추출 조건별 맞춤이고 데모 요청 방식이다 — [Kpler Historical AIS](https://www.kpler.com/product/maritime/historical-ais).
- Spire의 과거 AIS 판매 주소는 이제 Kpler 제품 페이지로 넘어간다. 즉 Spire 해양 데이터는 Kpler 경로로 봐야 한다(리다이렉트 확인, 재편 경위는 확인 못함) — [Kpler 제품](https://www.kpler.com/spireMT/product).
- MarineTraffic: 학계가 Academic Relations Team에 연구 지원이나 데이터를 문의할 수 있다는 EU 페이지가 있으나 2007-2017 표기가 있는 오래된 자료다. 현재도 유효한지는 확인 못함 — [EU MSP 플랫폼](https://maritime-spatial-planning.ec.europa.eu/practices/marine-traffic).
- VesselFinder(유료, 견적제): 2009년부터, UTC 시각·위경도·IMO/MMSI·침로·속도·선수방위·항해 상태 등. XLS/CSV. 표본 제공, 학생 조항 없음 — [Historical AIS Data](https://www.vesselfinder.com/historical-ais-data). 크레딧 가격(1만 크레딧 330유로 등)과 지상 위치 1크레딧 과금은 **검색 요약만**이다 — [Vessel Positions API](https://vesselfinder.com/vessel-positions-api).
- Datalastic(유료): Starter 월 2만, Growth 월 8만, Developer Pro 무제한 크레딧. 과거 조회는 평균 약 5크레딧, 14일 시험 사용. 변환 본문에 금액은 나오지 않았고 학생 할인 언급은 없다 — [요금](https://datalastic.com/pricing/).
- Spire 연구자 경로: 룩셈부르크 Data Lake는 룩셈부르크 기반 기관 대상, ESA Earth Online은 유럽 연구기관 대상, NASA CSDAP 목록에는 AIS가 없다. 페이지에 날짜가 없고 Kpler 재편 이전 내용일 수 있다 — [Spire 무료 접근](https://spire.com/?p=1507).
- MERIDIAN(달하우지대): exactAIS 북미 해역, 2013년 1월부터 2020년 12월까지 월별 추가 계획. 비상업 협력자 대상, 12개 라이선스, 제3자 공유 금지. 지금도 받는지는 페이지에 없다 — [MERIDIAN](https://meridian.cs.dal.ca/?p=1908).

### Inferences
- 추정: 학생 팀이 쓸 현실적 유료 경로는 짧은 구간을 VesselFinder에 견적 받는 정도다. 필요한 양이 540~800초 구간 수십 개라면 전 세계 묶음은 과하다.

### Gaps
- Kpler의 무료 표본 여부는 확인 못함. 예전 Spire 페이지의 표본 안내는 검색 요약으로만 봤고, 현재 Kpler 페이지에는 표본 설명이 없다.
- ESA Earth Online의 Spire 페이지는 메뉴만 읽혀 자격 요건을 확인 못함.
- 가격, 최소 주문량, 개인·학생 구매 가능 여부는 어느 업체도 페이지에 밝히지 않았다.

## 후보별 기록

### Takeaway
한 곳이 답은 아니고 용도별로 나뉜다. 항적 재생에는 Digitraffic·aisstream 직접 기록과 HAIS(기존 후보 보충)가, 한국 해역 경로 형상에는 융합 항적도가, 한국 항만 실시간 시험에는 울산 API가 맞다. 정면·횡단 라벨이 있는 후보는 없었다.

### Cited Findings

#### G1. Digitraffic 해양 AIS (핀란드)
- 이름·링크: [Marine traffic API](https://www.digitraffic.fi/en/marine-traffic/). 제공자: Fintraffic.
- 연속 항적·마스킹: MMSI가 MQTT 토픽과 REST 파라미터에 그대로 쓰인다 — 확인됨. MQTT를 기록하면 MMSI별 시간순 항적이 된다 — 추정. REST는 요약문상 최신 위치 조회이고 `from`·`to`를 받는다 — 확인됨 ([OpenAPI](https://meri.digitraffic.fi/swagger/openapi.json)).
- 위치·SOG·COG·선수방위: 전부 있음. rot, navStat, posAcc, raim 포함 — 확인됨.
- 간격: 원시 간격 확인 못함. REST 응답은 약 1분 캐시 — 확인됨 ([API 안내](https://www.digitraffic.fi/en/support/instructions/)).
- 정면·횡단: 라벨 없음. 추정으로 추출 가능. 근거는 HELCOM이 핀란드만을 통과선 14곳 중 하나로 집계한다는 점뿐이고, 실제 빈도는 재지 않았다.
- 해역: 공식 문서에 명시 없음. 제3자가 발트해 전역과 그 너머 위치를 보고했다 — [Mark Litwintschik 블로그](https://tech.marksblogg.com/baltic-ais-maritime-shipping-traffic-open-data-feed.html).
- 기간: 실시간. 조회 가능 과거 깊이는 확인 못함. 같은 블로그는 과거 6년치 시각이 섞여 나왔다고 적었고 이유는 밝히지 않았다.
- 형식·크기: REST, MQTT over WebSocket. 크기는 해당 없음.
- 라이선스: CC BY 4.0, 출처 표기 필요 — 확인됨 ([약관](https://www.digitraffic.fi/en/terms-of-service/)).
- 접근: 공개, 등록 불필요. 헤더 없이 분당 60회, MQTT 5회(IP당) — 확인됨.
- 활용: 약관이 가장 분명한 직접 기록 후보. 수일 기록해 교차 구간을 잘라 주변선 입력으로 쓴다.

#### G2. BarentsWatch AIS (노르웨이, 원천은 Kystverket)
- 이름·링크: [Historic AIS API](https://developer.barentswatch.no/docs/AIS/historic-ais-api/), [Live AIS API](https://developer.barentswatch.no/docs/AIS/live-ais-api/). 제공자: BarentsWatch.
- 연속 항적·마스킹: MMSI별 최근 24시간 항적 예시가 있다 — 확인됨. 마스킹 언급 없음.
- 위치·SOG·COG·선수방위: 확인 못함. OpenAPI 페이지가 렌더링되지 않았다.
- 간격: 확인 못함.
- 정면·횡단: 라벨 없음. 추정으로 일부 가능하나 HAIS가 더 낫다.
- 해역: 노르웨이 EEZ, 스발바르·얀마옌 보호수역. 15m 미만 어선, 45m 미만 레저선 제외 — 확인됨.
- 기간: 최근 14일 — 확인됨.
- 형식·크기: REST API. 크기 해당 없음.
- 라이선스: NLOD — 확인됨 ([BarentsWatch 공개 데이터](https://www.barentswatch.no/en/articles/open-data-via-barentswatch/)).
- 접근: 로그인. 계정 등록, API 클라이언트 생성, 토큰 필요 — 확인됨.
- 활용: 파일 주문 없이 API로 받고 싶을 때의 보조 경로. 데이터 원천은 기존 후보와 같다.

#### G3. AMSA Vessel Tracking Data (호주)
- 이름·링크: [Digital Data](https://www.operations.amsa.gov.au/spatial/DataServices/DigitalData). 제공자: Australian Maritime Safety Authority.
- 연속 항적·마스킹: 선박 식별 정보 미제공 — 확인됨 ([AMSA Spatial](https://www.operations.amsa.gov.au/spatial/)). 익명 ID 유무는 확인 못함. 없다면 선박별 연속 항적을 만들 수 없다 — 추정.
- 위치·SOG·COG·선수방위: 각 점이 위치 보고이고 UTC 시각이 있다는 설명은 파생 기록에서 확인됨 ([IMAS 기록](https://metadata.imas.utas.edu.au/geonetwork/srv/api/records/cfc12edd-dd86-4807-a3d4-6e5a496f15c0)). 속도·침로·선수방위는 확인 못함.
- 간격: 확인 못함.
- 정면·횡단: 라벨 없음. 식별자가 없으면 추출이 어렵다 — 추정.
- 해역: 호주 수색구조구역 전체와 Bass Strait·Great Australian Bight·North West 하위 구역 — 확인됨.
- 기간: 2020~2026년 9월 월별 목록과 2012-2013 일부 확인. 페이지 중간 구간(10만~20만 자)은 읽지 못했다.
- 형식·크기: 월별 압축 shapefile([제3자 설명](https://jordanbell.info/blog/2023/03/17/AMSA-AIS-Vessel-Traffic.html)). AMSA 페이지에는 형식 명시 없음. 크기 확인 못함.
- 라이선스: 무료, 라이선스 계약 적용 — 확인됨. 계약 조문은 확인 못함. 파생 기록의 라이선스는 CC BY 4.0(IMAS)과 CC BY-NC 4.0(검색 요약)으로 엇갈린다.
- 접근: 페이지의 Download 링크. 로그인 필요 여부 확인 못함. 맞춤 추출 불가 — 확인됨.
- 활용: 개별 선박 재생보다는 해역 밀도 참고용. 식별자 문제를 먼저 확인해야 한다.

#### G4. Anonymised AIS Derived Track Lines (영국 MMO)
- 이름·링크: [2015](https://ckan.publishing.service.gov.uk/dataset/anonymised-ais-derived-track-lines-2015), [2019](https://datamap.gov.wales/layergroups/appdata-wg-marine:ais_transit_line_2019/metadata_detail). 제공자: Marine Management Organisation(가공 ABPmer, 원자료 MCA).
- 연속 항적·마스킹: MMSI로 위치를 이어 연속 트랙을 만들었고 공개본은 익명화 — 확인됨. MMSI나 대체 ID가 남았는지는 확인 못함.
- 위치·SOG·COG·선수방위: 선형 형상과 선종 그룹. 속도·침로·시각 언급 없음 — 확인됨(언급 없음).
- 간격: 원시 간격 확인 못함. 항적선으로 단순화했다는 내용은 **검색 요약만**.
- 정면·횡단: 라벨 없음. 시각이 없으면 사건 추출은 불가, 경로 교차 형상만 가능 — 추정.
- 해역: 영국 해역. 2019 웨일스 기록의 범위는 경도 -9.78~-1.51, 위도 49.73~55.00 — 확인됨.
- 기간: 2015와 2019 확인. 2011~2014는 목록만 **검색 요약**.
- 형식·크기: feature class/벡터. 크기 확인 못함.
- 라이선스: Open Government Licence — 확인됨.
- 접근: 공개, 웹 서비스 링크 1개. 링크 동작 여부 확인 못함.
- 활용: 경로 형상 참고. 시간이 없으니 속도는 직접 부여해야 한다.

#### G5. Falkland Islands AIS (SAERI)
- 이름·링크: [AIS Data Files 2014-05-27~2026-01-31](https://dataportal.saeri.org/it/dataset/8b763d81-abe7-4b2f-b6cc-384ef54884fc/resource/0f54d77d-eec6-48c5-8e0b-eb32892ccf86). 제공자: 페이지에 조직명이 잘려 있고 URL에 saeri가 있다.
- 연속 항적·마스킹, 필드, 간격: 확인 못함.
- 정면·횡단: 라벨 없음. 교통이 적은 해역이라 드물다 — 추정.
- 해역·기간: 포클랜드 EEZ, 2014-05-27~2026-01-31 — 확인됨.
- 형식·크기: CSV 묶음 ZIP, 185.9 MiB — 확인됨.
- 라이선스: CC-BY-SA-4.0 — 확인됨.
- 접근: 접근 등급 only_allowed_users. 다운로드 링크는 보이나 허가 절차 설명 없음 — 확인됨.
- 활용: 12년분치고 작아 표본 간격이 성길 수 있다 — 추정. 우선순위 낮음.

#### G6. MPA 선박 위치 (싱가포르)
- 이름·링크: [OCEANS-X](https://oceans-x.mpa.gov.sg/), [Maritime Data Hub 스냅샷 API](https://sg-mdh.mpa.gov.sg/node/472). 제공자: Maritime and Port Authority of Singapore.
- 연속 항적·마스킹, 필드: 확인 못함. 포털은 제목만 읽혔고 Data Hub 호스트는 DNS 실패.
- 간격: 3분 갱신 스냅샷 — **검색 요약만**.
- 정면·횡단: 라벨 없음. 교통 밀도가 높아 존재할 것이나 3분 간격으로는 재현이 거칠다 — 추정.
- 해역·기간: 싱가포르 해역 — 2차 보도로 확인. 과거 조회 여부 확인 못함.
- 형식·크기: 확인 못함.
- 라이선스: 확인 못함.
- 접근: API 키, 승인된 앱 필요 — **검색 요약만**. 공개 데이터는 연구 목적으로 접근 가능하다는 보도 — [Maritime Gateway](https://www.maritimegateway.com/singapore-launches-oceans-x-to-digitise-maritime-connectivity/).
- 활용: 공식 고밀도 해역 위치 후보이나 약관과 간격을 먼저 확인해야 한다.

#### K1. 울산항만공사 항내 선박위치정보
- 이름·링크: [15156631](https://www.data.go.kr/data/15156631/openapi.do), [메타데이터](https://www.data.go.kr/catalog/15156631/openapi.json). 제공자: 울산항만공사 AI정보실.
- 연속 항적·마스킹: 호출부호·입항연도·항차·선박명이 있어 선박 구분은 가능 — 확인됨. 마스킹 언급 없음. 응답 항목 목록에 측정 시각이 없어 시간순 구성은 확인 못함.
- 위치·SOG·COG·선수방위: 경도·위도·대지속력·대지침로·선회율·흘수·운항상태 있음. 선수방위는 목록에 없음 — 확인됨.
- 간격: 설명은 일간, 기본정보는 실시간으로 엇갈린다 — 확인됨.
- 정면·횡단: 라벨 없음. 항만 접근 수로라 마주침은 있을 것이나 항내 범위로 제한된다 — 추정.
- 해역: 울산항 항내 — 확인됨. 정확한 경계 확인 못함.
- 기간: 확인 못함. 등록 2025-12-17, 수정 2025-12-22. 날짜 범위 파라미터 없음.
- 형식·크기: REST, JSON/XML.
- 라이선스: 이용허락범위 제한 없음, 무료 — 확인됨.
- 접근: data.go.kr 인증키 필요(활용 신청) — 확인됨. 호출 한도 언급 없음.
- 활용: 한국 항만의 실제 위치 시험용. 먼저 시각 필드 유무와 갱신 주기를 확인해야 한다.

#### K2. 해양수산부 (융합)선박 항적도
- 이름·링크: [15126803](https://www.data.go.kr/data/15126803/fileData.do), [메타데이터](https://www.data.go.kr/catalog/15126803/fileData.json). 제공자: 해양수산부 해양공간정책과.
- 연속 항적·마스킹: 설명에는 선박 ID가 있으나 열 목록에는 일련번호뿐이다. 항적선 단위 공간정보로 보인다 — 추정. 마스킹 확인 못함.
- 위치·SOG·COG·선수방위: 공간정보 열만 있음. 속도·침로·선수방위·시각 열 없음 — 확인됨(열 목록 기준). 공간정보 내용 형식은 확인 못함.
- 간격: 확인 못함.
- 정면·횡단: 라벨 없음. 시각이 없으면 경로 교차 형상만 가능 — 추정.
- 해역·기간: 메타데이터에 없음.
- 형식·크기: CSV. 크기 확인 못함.
- 라이선스: 이용허락범위 제한 없음, 무료 — 확인됨.
- 접근: 파일 데이터. 수정 2026-03-06, 수시(1회성) — 확인됨.
- 활용: 한국 해역 실제 경로 형상. AIS와 V-PASS를 합쳤으므로 어선 포함 교통 분포를 볼 수 있다.

#### K3. 해양수산부 (융합)어선 항적도
- 이름·링크: [15126806](https://www.data.go.kr/data/15126806/fileData.do). 제공자: 해양공간정책과.
- 연속 항적·마스킹: 암호화된 어선 ID — 확인됨. 같은 ID로 묶을 수 있다 — 추정.
- 필드: 낚시어선 여부, 길이, 너비, 톤수, 공간정보. 시각·속도·침로 없음 — 확인됨(열 목록 기준).
- 간격·해역·기간·크기: 확인 못함.
- 정면·횡단: 라벨 없음. 시각 없이 추출 불가 — 추정.
- 형식: CSV. 라이선스: 이용허락범위 제한 없음, 무료 — 확인됨.
- 활용: 어선 밀집 구역 경로 형상. 주변선 후보군 참고.

#### K4. 해양수산부 지능형해양수산재난정보체계 AIS정보
- 이름·링크: [15141997](https://www.data.go.kr/data/15141997/fileData.do), [메타데이터](https://www.data.go.kr/catalog/15141997/fileData.json). 제공자: 해사안전관리과.
- 연속 항적·마스킹: 선박번호·선박명·IMO·호출부호와 수신시각이 있다 — 확인됨. 마스킹 언급 없음.
- 위치·SOG·COG·선수방위: 위경도 열 없음. 속도·선수방위·헤딩 있음. COG 열 없음 — 확인됨(열 목록 기준).
- 간격·해역·기간·크기: 확인 못함.
- 정면·횡단: 위치가 없어 추출 불가 — 추정.
- 형식: CSV. 라이선스: 제한 없음, 무료 — 확인됨.
- 비고: 이름의 날짜는 20240220, 메타데이터 작성일은 2025-02-20으로 다르다.
- 활용: 위치가 없어 재생은 불가. 실제 속도·방위 분포 참고 정도.

#### K5. GICOMS 선박항적정보제공
- 이름·링크: [GICOMS](https://www.gicoms.go.kr/). 제공자: 해양안전종합정보시스템.
- 연속 항적·마스킹·필드·간격·기간: 확인 못함.
- 해역: 신청 시 지역을 고른다 — 확인됨. 구체 범위 확인 못함.
- 정면·횡단: 확인 못함.
- 형식: 신청 시 자료 형태를 고른다 — 확인됨.
- 라이선스: 확인 못함.
- 접근: 가입, 로그인, 마이페이지 신청, 관리자 승인 — 확인됨.
- 활용: 공식 한국 항적의 가장 직접적인 경로. 지도교수 명의 신청 가능 여부를 팀이 문의할 만하다.

#### K6. AI Hub 어선 조업패턴 항적 데이터
- 이름·링크: [71754](https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71754). 구축: 유에스티21 외.
- 연속 항적·마스킹: 시계열 AIS 행이 있다. MMSI 언급 없음, 표본은 민감 정보 일부 마스킹 — 확인됨.
- 위치·SOG·COG·선수방위: datetime, lat, lon, sog, cog 있음. 선수방위 없음 — 확인됨.
- 간격: 표본 행은 1분 간격 — 확인됨. 전체 간격 명시는 없음.
- 정면·횡단: 라벨 없음. 라벨은 어구 7종과 조업 행동 4종 — 확인됨.
- 해역·기간: 제주도 연근해. 구축 2023년, 표본 날짜 2018. 수집 기간 명시 없음.
- 형식·크기: ASCII, NetCDF, MP4, XLS, GeoJSON 라벨. 10만 건. 파일 크기 확인 못함.
- 라이선스: 페이지에 명시 없음. 이용정책 미열람.
- 접근: 로그인, 내국인만 신청, 승인 후 다운로드 — 확인됨.
- 활용: 한국 연안 소형선의 속도·침로 패턴. 어선 주변선 모델 참고.

#### S1. aisstream.io 직접 기록
- 이름·링크: [문서](https://aisstream.io/documentation). 제공자: AIS Stream(법인 확인 못함).
- 연속 항적·마스킹: 메시지에 MMSI가 있다 — 확인됨. 직접 저장하면 연속 항적이 된다 — 추정.
- 위치·SOG·COG·선수방위: Sog, Cog, TrueHeading, Timestamp와 위경도 — 확인됨.
- 간격: AIS 메시지 단위 수신. 전달 간격 명시는 없음.
- 정면·횡단: 라벨 없음. 도쿄만 같은 혼잡 해역이면 추출 가능 — 추정.
- 해역: 전 세계 수신국 네트워크, 경계 상자로 구독. 수에즈 등 수신 공백 이슈가 있다 — [이슈 목록](https://github.com/aisstream/issues/issues).
- 기간: 실시간. 재생 저장 없음 — 확인됨.
- 형식·크기: WebSocket 메시지.
- 라이선스: 페이지에서 찾지 못함. 저장 허용 여부 확인 못함.
- 접근: 무료, API 키 필요, 계정에 GitHub 신원 사용([개인정보 처리방침](https://aisstream.io/privacypolicy)). 계정당 3연결, IP당 3연결, SLA 없음. 2026년 9월부터 비압축 연결에 사용자별 대역폭 제한 — 확인됨.
- 활용: 한국 연안 수신이 확인되면 가장 값싼 한국·아시아 항적 경로. 약관 공백을 보고서에 밝혀야 한다.

#### S2. AISHub
- 이름·링크: [API](https://www.aishub.net/api), [가입 조건](https://www.aishub.net/join-us). 제공자: AISHub 회원 공유망.
- 연속 항적·마스킹: 원본 MMSI 제공. 응답은 최신 위치 — 확인됨. 과거 조회 문서 없음.
- 위치·SOG·COG·선수방위: 전부 있음(ROT, 상태, 치수 포함) — 확인됨.
- 간격: 요청 분당 1회. 회원 다운샘플 60초 이하 — 확인됨.
- 정면·횡단: 라벨 없음. 1분 스냅샷으로는 거칠다 — 추정.
- 해역: 회원 수신국 범위. 한국 범위 확인 못함.
- 기간: 실시간 스냅샷.
- 형식·크기: JSON, XML, CSV.
- 라이선스: 파생물 허용, 출처 표기, 원시 재배포 금지 — 확인됨.
- 접근: 자체 AIS 수신기와 피드 필수. 스테이션 위치 공개 동의 필요 — 확인됨.
- 활용: 수신기를 살 계획이 있을 때만 해당. 수신기가 있으면 자기 원시 NMEA를 쓰는 편이 간격이 촘촘하다 — 추정.

#### S3. GFW 공개 학습 표본 (training-data)
- 이름·링크: [GitHub](https://github.com/GlobalFishingWatch/training-data). 제공자: Global Fishing Watch.
- 연속 항적·마스킹: 어업 판별용 선박 항적, FAQ는 라벨 달린 익명 표본이라고 설명 — 확인됨([FAQ](https://globalfishingwatch.org/faqs/can-i-download-raw-ais-data/)).
- 필드·간격·해역·기간·선박 수: README에서 확인 못함.
- 정면·횡단: 라벨 없음. 어선 항적이고 만남 정보가 보장되지 않는다 — 추정.
- 형식·크기: NumPy, 일부 Git LFS. 크기 확인 못함.
- 라이선스: CC BY 4.0 — 확인됨.
- 접근: GitHub 공개. 동시에 같은 해역에 있는 선박이 묶여 있는지는 확인 못함.
- 활용: 어선 운동 패턴 참고. 교차 시나리오 원천으로는 약하다 — 추정.

### Inferences
- 추정: 정면·횡단 구간은 어느 출처든 직접 추출해야 한다. 라벨을 기대하기보다 "두 MMSI의 시각 정렬, 최소 접근 거리, 상대 침로" 추출기를 하나 만드는 편이 후보 전체에 재사용된다.
- 추정: 시각이 없는 항적선(G4, K2, K3)은 주변선 "재생"에는 못 쓰고, 경로를 고른 뒤 속도를 직접 부여하는 합성 시나리오에만 쓸 수 있다.
- 추정: 필요한 양이 적다(540~800초 구간 수십 개). 그래서 대용량 기록 파일보다 HAIS처럼 해역·기간을 잘라 받는 방식이나 수일 직접 기록이 맞는다.

### Gaps
- 어느 후보도 1초 간격이 아니며, 원시 송신 간격을 공식 문서로 확인한 후보도 없다. 1초 시뮬레이터에는 보간이 필요하다.
- K1, K2의 실제 열 내용은 파일을 받아야 확정된다. 이번 규칙상 내려받지 않았다.
- 정면·횡단 빈도를 후보별로 잰 자료는 찾지 못했다.

## 기존 후보 보충

- **Kystverket HAIS(팀 목록의 data.norge.no 항목과 별개 서비스)**: 해역·기간·선박·선종으로 골라 주문하면 이메일 링크로 받는 과거 AIS 서비스다. Parquet 또는 CSV이고, 1회 1년, 최대 5개 해역, 선박이나 해역 중 하나는 선택해야 한다. 위치 파일은 시각과 MMSI로 정렬된다. 외부 사용 시 Kystverket 출처 표기가 필요하고 이메일 저장에 동의해야 한다. 로그인 필요 여부는 페이지에 없고, 특정 라이선스 이름도 없다 — [hais.kystverket.no](https://hais.kystverket.no/).
- HAIS 메타데이터는 2005년까지의 전체 해상도 이력, 2010년과 2016년 이후 개선된 범위, 매일 갱신, 공개 데이터, GeoParquet를 적고 있다. 수치 해상도는 없다. 테스트 카탈로그 주소라 정식 기록은 아닐 수 있다 — [Geonorge 기록](https://geonorge.no/geonetworktest/srv/api/records/6a58c9e5-302c-454b-b229-2a317b1ac902).
- HAIS의 제외 대상도 15m 미만 어선과 45m 미만 레저선이다. 소형선이 빠진 교통이라는 점은 주변선 분포 해석에 영향을 준다 — 추정.
- Kystverket 공개 AIS는 NLOD 2.0, 등록 불필요이며 직접 IP/포트 피드가 안내되어 있다. 폐쇄 구성요소는 사유를 적어 신청한다 — [Access to AIS data](https://www.kystverket.no/en/sea-transport-and-ports/ais/access-to-ais-data/).
- **해양수산부 15129186**: 열은 MMSI, 수신시간, 경도, 위도, SOG, COG, HEDING. 기간은 2018-09-01~2023-03-04, 해역은 이름 없는 특정 직사각형, CSV, 1회성, 이용허락범위 제한 없음이다. MMSI가 특수문자로 치환된다. 선박마다 다른 값이 남는지는 확인 못함. 같은 값으로 뭉개진다면 선박별 분리가 불가능하다 — 추정 — [data.go.kr 15129186](https://www.data.go.kr/data/15129186/fileData.do).

## 검색 기록

겹침 대조: 작업 지시문의 제외 목록과 노션 "졸업작품 주제 정리"의 데이터 절을 함께 봤다. 노션은 WebFetch 없이 내장 브라우저로 열었고, 본문이 DOM 텍스트로 나오지 않아 화면을 스크롤하며 읽었다. 노션 표에는 DMA, NOAA, DTU, Zenodo 합성 근접 사건, MARSIM, IEEE DataPort가 있고, 본문에 15084033과 MaSTr1325가, 근거에 SeaSpoofFinder가 있다. 15129186, Kystverket, Piraeus는 노션에는 없고 지시문에만 있어서 지시문대로 제외했다. 이 노트의 새 후보(G1~G6, K1~K6, S1~S3)는 어느 쪽 목록과도 겹치지 않는다.

### 검색어
| # | 검색어 또는 대상 | 결과 |
|---|---|---|
| 1 | AMSA Craft Tracking System digital data AIS monthly download data.gov.au licence | Digital Data 페이지와 파생 카탈로그 발견 |
| 2 | Global Fishing Watch API terms of use non-commercial vessel tracks AIS | 라이선스 페이지 발견, 항적 공개 근거 없음 |
| 3 | Sjöfartsverket AIS historical data open data Sweden download | RAIS 안내서 발견, 공개 다운로드 없음 |
| 4 | Canada open government AIS vessel tracks historical dataset Canadian Coast Guard | 밀도 지도와 Spire 계약 기사, 항적 없음 |
| 5 | 臺灣 航港局 AIS 船舶 歷史資料 開放資料 data.gov.tw | 공개 데이터 없음, 뉴스와 학술 계획만 |
| 6 | 海上保安庁 AIS データ 過去 航跡 オープンデータ 海しる 船舶通航量 | 공식 출처 없음 |
| 7 | 해양교통안전공단 AIS 항적 데이터 제공 MTIS 공공데이터 | 앱 기사와 15142154 |
| 8 | AI Hub 선박 AIS 항적 데이터셋 해양 | AI Hub 페이지 없음, data.go.kr 항목 |
| 9 | MPA Singapore OCEANS-X API vessel positions data | OCEANS-X 보도와 스냅샷 API |
| 10 | Hong Kong Marine Department AIS vessel position open data data.gov.hk | 공개 계획 PDF와 VTMS 데이터 |
| 11 | Transpordiamet AIS andmed avaandmed Estonia vessel traffic data | 공개 데이터 없음 |
| 12 | HELCOM AIS data access Baltic Sea ship tracks request | 신청 규정과 메타데이터 |
| 13 | UK MMO anonymised AIS derived track lines dataset data.gov.uk | 연도별 기록 발견 |
| 14 | 국립해양조사원 AIS 선박 위치 데이터 바다누리 해양정보 API 통항 | 해양조사원 AIS 없음, 15072109 발견 |
| 15 | 해양공간 통합정보시스템 선박 통항 AIS 데이터 다운로드 해양환경공단 | 다운로드 페이지 없음 |
| 16 | Fintraffic Digitraffic AIS history archive download historical vessel locations Finland open data | 공식 과거 보관본 없음, 제3자 블로그 |
| 17 | 船舶自動識別系統 AIS 開放資料 臺灣 海域 船位 海洋委員會 API | 공개 위치 없음 |
| 18 | 海しる AIS 船舶通航量 データ ダウンロード 利用規約 API | 무관한 결과 |
| 19 | Japan AIS data open dataset G空間情報センター 船舶 AIS データ 無償 | 도쿄만 논문 발견, 일본 공식 AIS 없음 |
| 20 | GICOMS 선박항적정보제공 신청 해양안전종합정보시스템 항적 자료 제공 | 절차 문서 없음 |
| 21 | 부산항만공사 AIS 선박 위치 공공데이터 항만 항적 (data.go.kr 한정) | 15141997, 15126803 등 발견 |
| 22 | 해양환경공단 선박 AIS 데이터 공공데이터포털 (data.go.kr 한정) | 공단 AIS 없음, 15120920 발견 |
| 23 | aihub.or.kr 해양 선박 항해 AIS 데이터 구축 인공지능 학습용 (AI Hub 한정) | 71754 발견 |
| 24 | MarineTraffic academic research data discount student AIS historical | 학생 할인 없음, Kpler 페이지 |
| 25 | Spire Maritime AIS academic program university research data free access | 연구자 경로와 MERIDIAN |
| 26 | VesselFinder historical AIS data price per credit Datalastic pricing historical API | 크레딧 가격 요약, 일부 무관 결과 |
| 27 | OCEANS-X developer portal vessel positions snapshot API MPA Singapore Maritime Data Hub registration | 등록 절차 문서 없음 |
| 28 | AIS 船舶 航跡 (data.gov.tw 한정) | 입출항 데이터만 |
| 29 | open AIS dataset China Yangtze Malacca Strait free download trajectory public research | FVessel, IEEE DataPort 항목. 정부 출처 없음. 둘 다 열지 않음 |
| 30 | national AIS open data Ireland data.gov.ie New Zealand Netherlands government historical vessel positions | 세 나라 결과 없음 |
| 31 | AIS Friends free API community AIS-catcher aiscatcher.org data sharing terms | AIS-catcher 문서, 약관 없음 |
| 32 | Global Fishing Watch raw AIS positions not available vessel tracks API v3 license provider (공식·GitHub 한정) | 원시 AIS 불가 FAQ 발견 |
| 33 | 海上保安庁 MICS AIS 船舶動静 公開 東京湾 海しる 船舶通航量 レイヤ | 공식 공개 근거 없음 |
| 34 | Vessel Density Mapping 2025 Automatic Identification System Fisheries and Oceans Canada open.canada.ca Northwest Atlantic | 2024년까지 기록 |
| 35 | Ocean Networks Canada AIS data access download vessel positions Oceans 3.0 | AIS 다운로드 근거 없음 |
| 36 | 항만공사 AIS 실시간 선박위치 오픈API 울산항 인천항 광양항 | 울산 API, 부산 기사 발견. 인천 없음 |
| 37 | Kystverket Historic AIS HAIS service order download Parquet open data hais.kystverket.no | Geonorge 기록 |
| 38 | V-PASS 어선 위치 해양경찰청 선박 통항 밀도 격자 항적 (data.go.kr 한정) | 15126806, 해경 통행량 발견 |

### 열지 못했거나 내용이 없던 곳
| 대상 | 상태 |
|---|---|
| operations.amsa.gov.au/Spatial/DataCentre/SpatialData | Page Not Found, 옛 주소 |
| data.gov.au 퀸즐랜드 AIS 기록 | 403 |
| catalogue.eatlas.org.au 기록 | 400 |
| AMSA Digital Data 중간 구간 | 10만~20만 자 미열람 |
| barentswatch.no/en/about/open-data-via-barentswatch/ | 404, /en/articles/ 주소는 열림 |
| developer.barentswatch.no/docs/AIS/ | 403, 하위 문서는 열림 |
| historic.ais.barentswatch.no | 제목만 읽힘 |
| kartkatalog.geonorge.no HAIS 기록 | 값이 없음 |
| Sjöfartsverket RAIS PDF | 연결 거부 |
| sg-mdh.mpa.gov.sg | DNS 실패 |
| mpa.gov.sg OCEANS-X 보도자료 | 404 |
| oceans-x.mpa.gov.sg | 제목만 읽힘 |
| mpbais.motcmpb.gov.tw | 연결 거부 |
| data.gov.tw 검색 화면 | 결과 표시 안 됨 |
| msil.go.jp | 빈 페이지로 읽힘 |
| andmed.eesti.ee | 제목만 읽힘. avaandmed.eesti.ee에서 이전 |
| mtis.komsa.or.kr | 제목만 읽힘 |
| apps.dtic.mil, cmts.gov의 무료 AIS 개요 보고서 | 403 |
| erdc-library.erdc.dren.mil | 브라우저 확인 화면에서 멈춤 |
| mdpi.com 도쿄만 논문, figshare 데이터 | 403. figshare 내용 미확인 |
| arxiv.org/pdf/2601.20211 | 크기 제한 초과, HTML판은 앞 10만 자까지 읽음 |
| spire.com/?p=7420 | 일반 홍보 페이지로 읽힘 |
| historical.ais.spire.com | spire.com을 거쳐 kpler.com/spireMT/product로 이동 |
| meri.digitraffic.fi/swagger/ | 제목만 읽힘, openapi.json은 열림 |
| globalfishingwatch.org 학습 데이터 다운로드 페이지 | 제목만 읽힘 |
| earth.esa.int Spire 페이지 | 메뉴만 읽힘 |
| aisstream.io/terms | 404 |

### 어디서 멈췄나
- 검색 38회와 페이지 조회로 네 가지 질문을 한 차례씩 훑은 뒤 멈췄다. 로그인, 약관 동의, 계정 생성, 파일 다운로드는 하지 않았고, API도 호출하지 않았다.
- 무료 수신 범위는 실제 접속으로 확인할 수 없어 멈췄다. aisstream의 한국 연안 수신은 키를 발급받아야 알 수 있다.
- 검색 도구가 미국 기준이어서 일본어, 중국어, 에스토니아어 결과가 약했을 수 있다.
- 시도하지 않은 곳: 아일랜드·뉴질랜드·네덜란드·독일 포털 직접 조회, 중국 해사국, 인도·동남아 기관, 인천항만공사 기관 필터 조회, FVessel과 IEEE DataPort 서태평양 컨테이너선 데이터.
