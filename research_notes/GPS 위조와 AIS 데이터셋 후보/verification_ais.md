# AIS 후보 독립 검증 (verification_ais)

접근일: 2026-11-02. 모든 페이지는 이날 읽었다. 검증 대상 노트는 `gov_open_ais.md`, `research_ais.md`, `encounter_data.md`다.

표기 규칙:
- **확인됨**: 1차 출처(데이터 페이지, 저장소 README, 공개 메타데이터 API, 데이터 기술 논문)를 직접 열어 본 값이다.
- **확인 못함**: 열었지만 적혀 있지 않거나, 열지 못했거나, 데이터 파일을 열어야만 알 수 있는 값이다.
- **추정**: 내 판단이다. 근거를 함께 적었다.
- **검색 요약만**: 원문을 열지 못했고 검색 결과 요약으로만 본 값이다. 확인됨으로 세지 않는다.
- 판정 열: **확인**은 노트가 맞다는 뜻, **수정**은 노트가 틀렸거나 빠뜨렸다는 뜻, **확인 못함**은 노트도 나도 원본으로 정하지 못했다는 뜻이다.

지킨 범위: 데이터 파일은 내려받지 않았고, 로그인·계정 생성·약관 동의·데이터 실행을 하지 않았다. 읽은 것은 웹 페이지, 공개 메타데이터 API, 논문, 그리고 문서 파일이다. 문서 파일은 MMDEC README.pdf, Antwerp README·data_dictionary, CORA Readme.txt, DMA `!_README`, EnvShip의 md·`summary.json`이다. 코드는 읽기만 했고 실행하지 않았다. CSV·parquet·rar 안의 값은 하나도 보지 않았으므로, 파일 안에서만 알 수 있는 항목은 모두 확인 못함이다.

## 요약

**세 조건을 모두 갖춘 후보는 여전히 없다.** "실측 AIS, 공개, 정면·횡단이 있음, 540~800 s 이상 연속, 시간 간격 확인"을 전부 만족한다고 원본으로 확인한 세트는 찾지 못했다. 가장 가까운 란타우도 창 길이와 간격이 파일을 열기 전까지 비어 있다.

노트의 결론이 바뀌는 곳은 아래와 같다.

1. **울산 API는 노트보다 낫다.** 노트는 선수방위와 측정 시각이 없다고 적었으나, 같은 페이지의 Swagger 정의에 `hdgAng`(선수방위각도), `updtTm`(갱신시각), `mmsiNo`, `imoNo`가 있다. 다만 과거 조회 파라미터는 없다.
2. **MMDEC도 원본 유지가 문서에 명시돼 있다.** 논문 4.2절이 AIS를 그대로 뒀다고 적고, 윤리 절이 MMSI 원값 포함을 밝힌다. research_ais의 "원본 그대로임이 문서에 명시된 것은 HIDMISR뿐"은 틀렸다.
3. **EnvShip은 타선 재생 후보에서 내려야 한다.** 필드는 노트보다 풍부하고(MMSI, SOG, COG, heading) 필요한 부분은 1 GB 미만이지만, 이웃 정보는 관측 구간뿐이고 미래 구간 이웃은 표에 없다. DMA 시험 표본의 79.5%는 3 km 안에 이웃이 없다. "시간 조건에 가장 근접"이라는 평가는 선박 한 척 기준이다.
4. **11개 항만 세트(부산)도 내려야 한다.** 논문 표 기준 부산은 한 달 195,627건이다. 항만 전체를 합쳐 분당 약 4.4건이다(계산). 논문 목적은 정박지 위치 추정이고 주 전처리는 화물·탱커와 3 kn 미만이다. 배포 파일이 필터 전인지는 확인 못함.
5. **Antwerp와 11개 항만은 원천이 AISStream.io다.** research_ais의 Antwerp 카드에 빠져 있다. gov_open_ais가 지적한 aisstream 약관 공백이 두 세트의 CC BY 4.0 선언에도 걸린다(추정).
6. **Digitraffic은 Class A이고 어선이 빠진다.** G1 카드에 없는 제약이다.
7. **완전성 점검에서 노트의 "찾지 못함" 두 개가 뒤집혔다.** 독일 BSH가 측정소 AIS 수신 로그를 일별 파일로 공개한다(N1). 사고와 AIS 항적을 묶은 공개 코퍼스가 있다(N3, Zenodo 21743546).
8. **DMA 접속 실패는 재현되지 않았다.** `aisdata.ais.dk`는 HTTP로 200을 돌려줬고, 색인 기준 2006-03부터 2026-10-30까지 있다.

위조 데이터: 이번 10개 후보에는 위조 라벨이나 위조 유형·크기가 없다. 모두 AIS 주변선 데이터라 해당 항목이 없다. 그래서 표에서는 그 항목을 뺐다.

## 고른 10개

세 노트가 먼저 보라고 한 후보를 골랐다. 노트 안의 번호는 `research_ais`의 A·B, `gov_open_ais`의 G·K, `encounter_data`의 후보 번호다.

| 약칭 | 후보 | 고른 이유 |
|---|---|---|
| C1 | 란타우 조우 궤적(A1, 후보 2) | 실측 + 정면·횡단 라벨이 있는 첫 후보 |
| C2 | COLREGs Encounter Benchmark(후보 1) | 규모가 가장 크고 추출 코드가 공개됨 |
| C3 | NTNU collision_avoidance_identifier 예제(후보 3) | 실측 + 라벨 + 공개 위치 확인 |
| C4 | MMDEC(A2) | 고밀도, 원본형 |
| C5 | HIDMISR(A3) | 원본 유지가 문서로 확인됐다는 후보 |
| C6 | Port of Antwerp(A4) | 항만형, 양방향 교통 |
| C7 | EnvShip / MARIS-Forecast(A5) | 시간 조건에 가장 근접하다고 평가됨 |
| C8 | 11개 항만 AIS(B3) | 부산이 들어 있는 유일한 공개 후보 |
| C9 | Digitraffic(G1) | 약관이 가장 분명한 직접 기록 후보 |
| C10 | 울산항만공사 선박위치 API(K1) | 한국 항만 실제 위치 |

뺀 후보: Ushant(A7), 핀란드(A6), CommonOcean(후보 4), aisstream(S1), 융합 항적도(K2)는 10개 한도로 재검증하지 않았다. aisstream은 C6·C8과 N 후보에서 나온 사실만 적었다.

## 검증표

표의 "원본에서 확인한 내용"에 출처를 적었다. 약칭: Fig=[figshare API](https://api.figshare.com/v2/articles/29412875), HG=[HanGeJ 저장소](https://github.com/HanGeJ/colregs-encounter-benchmark), CAI=[NTNU 저장소](https://github.com/ntnu-itk-autonomous-ship-lab/collision_avoidance_identifier), MM=[MMDEC 논문](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf), MMR=[MMDEC README.pdf](https://zenodo.org/records/17491518/files/README.pdf), HI=[HIDMISR 논문](https://www.vliz.be/imisdocs/publications/338850.pdf), EC=[EnvShip 카드](https://huggingface.co/datasets/mark000071/envship_v2_datasets), EP=[EnvShip 논문](https://arxiv.org/html/2606.15240), BP=[11개 항만 논문 arXiv판](https://arxiv.org/html/2505.12046), DT=[Digitraffic OpenAPI](https://meri.digitraffic.fi/swagger/openapi.json), UP=[울산 API 페이지](https://www.data.go.kr/data/15156631/openapi.do).

| 후보 | 항목 | 노트의 주장 | 원본에서 확인한 내용 | 판정 |
|---|---|---|---|---|
| C1 란타우 | 링크 | 랜딩 403, API로 읽음 | DOI가 랜딩으로 이어지나 응답이 202이고 본문을 못 읽었다. 봇 확인으로 보인다(추정). API는 정상(Fig) | 확인 |
| C1 란타우 | 제공자 | Qi Liu, 소속 확인 못함, 관련 논문 없음 | API에 ORCID 0009-0006-7224-628X, `references`·`related_materials` 빈 값. [ORCID 공개 기록](https://pub.orcid.org/v3.0/0009-0006-7224-628X/works)에 논문 0건, 소속 없음. 검색 1회도 논문 못 찾음 | 확인 |
| C1 란타우 | 원천 | 실측 | "collected from ship encounters"로만 적힘. 원 수신처·제공 기관은 없다. 재배포 권리 근거도 없다(추정) | 확인 못함 |
| C1 란타우 | 항적·식별자 | 두 선박 동기화, 식별자 확인 못함 | "synchronized records for both encountering ships". 식별자·마스킹 언급 없음(Fig) | 확인 |
| C1 란타우 | 필드 | 위치·SOG·COG·heading | 설명에 모두 있음. 열 이름은 없음(Fig) | 확인 |
| C1 란타우 | 간격 | 원본·처리 후 확인 못함 | "preprocessed"뿐, 간격 숫자 없음(Fig) | 확인 못함 |
| C1 란타우 | 창 길이 | 확인 못함 | "consistent encounter windows"뿐, 길이 없음(Fig) | 확인 못함 |
| C1 란타우 | 정면·횡단 | 정면 310, 횡단 279, 추월 269 | 같은 값, 합 858(Fig). 파일 안의 라벨 구조는 확인 못함 | 확인 |
| C1 란타우 | 해역·기간 | 란타우 해협, 2018년 8월 | "near the Lantau Strait, Hong Kong, during August 2018"(Fig) | 확인 |
| C1 란타우 | 형식·크기 | train.rar 23,217,053 B | 같은 값(Fig). 내부 형식 확인 못함 | 확인 |
| C1 란타우 | 라이선스 | CC BY 4.0 | 같은 값(Fig) | 확인 |
| C1 란타우 | 접근 | 공개 | `is_embargoed`·`is_confidential` 거짓(Fig). 실제 내려받기는 규칙상 시험 안 함 | 확인 |
| C2 벤치마크 | 링크 | 저장소 공개 | HTTP 200. 커밋 4개, 별 1개, 2026-08-27 생성(HG, `gh api`) | 확인 |
| C2 벤치마크 | 제공자 | 계정 HanGeJ, 논문 못 찾음 | 표시 이름 Hange, 소속 없음, 공개 저장소 3개. 논문 제목 검색 1회 추가도 결과 없음 | 확인 |
| C2 벤치마크 | 완성본 위치 | DATA.md 0바이트 | 트리에서 크기 0, 마지막 커밋 "Create DATA.md"(1c4d5e6). `.gitattributes`에 LFS 없음. DataCite·Zenodo·Hugging Face 검색에도 안 나옴 | 확인 |
| C2 벤치마크 | 규모 | 146,246건, 자기 기재 | README 값 그대로. 독립 검증 불가 | 확인 |
| C2 벤치마크 | 항적 | `enc_id`로 잇는 동기화 궤적 | 코드와 README 일치(`src/mine_encounters.py`) | 확인 |
| C2 벤치마크 | 식별자 | 컬럼 있음, 마스킹 확인 못함 | 코드가 DMA `mmsi`를 그대로 `mmsi_a/b`에 넣는다. 마스킹 단계가 코드에 없다. 완성본 자체는 볼 수 없다 | 수정 |
| C2 벤치마크 | 필드 | x, y, sog, cog, heading 없음 | 맞음. `load_raw`는 Heading을 읽지만 재표본 출력에서 빠진다(`src/preprocess.py`) | 확인 |
| C2 벤치마크 | 간격 | 원시 DMA, 가공 10 s | 맞음. `np.interp` 선형, COG는 원형 보간. 300 s 이하 공백은 그대로 잇는다. 그래서 최대 5분을 직선으로 메운 구간이 있을 수 있다(코드, 영향은 추정) | 수정 |
| C2 벤치마크 | 조우 창 | "900 s 창은 540~800 s 실행과 맞고" | 코드는 `max(t_cpa-600, 시작)`, `min(t_cpa+300, 끝)`이고 최소 300 s다. 창 길이는 300~900 s로 변한다. 540 s 미만 비율은 확인 못함 | 수정 |
| C2 벤치마크 | 정면·횡단 | 정면 15°/15°, 추월 112.5°, 나머지 횡단 | `config.yaml`, `src/classify.py` 일치. 휴리스틱이고 전문가 미검증이라고 README가 밝힘 | 확인 |
| C2 벤치마크 | 필터 | Class A, SOG 2~40 kn | `config.yaml` 일치. 소형선과 저속선이 빠진다 | 확인 |
| C2 벤치마크 | 해역·기간 | Great Belt, Øresund, 2025년 1~3월 | README·설정 일치 | 확인 |
| C2 벤치마크 | 형식·크기 | parquet, 재현 55 GB | README 일치. 완성본 크기는 어디에도 없음 | 확인 |
| C2 벤치마크 | 라이선스 | README MIT·CC BY 4.0, 루트 LICENSE 없음 | GitHub API `license` null, `results/LICENSE`만 있음 | 확인 |
| C2 벤치마크 | 접근 | 코드로 재현 가능 | 재현에 DMA 원본이 필요하다. DMA 접속은 "기존 후보 보충" 참고 | 확인 |
| C3 NTNU | 링크·제공자 | NTNU ITK, Staurnes 2025 | HTTP 200, 2025-11-25 생성, 별 5개, README 인용 일치 | 확인 |
| C3 NTNU | 항적·식별자 | 시계열 CSV, `own_mmsi`, `obst_mmsi` | `scripts/extract_timeseries.py`의 `case_df`에 동일 열 | 확인 |
| C3 NTNU | 필드 | lon·lat·sog·cog 확인, heading 확인 못함 | `usecols`가 mmsi, 시각, lon, lat, sog, cog뿐이다. 출력에 heading이 없다. 입력 파일의 heading 유무는 확인 못함 | 수정 |
| C3 NTNU | 간격 | 출력 60 s, CPA 전 15분 | `params.yaml` 일치. 점은 16개다(0~900 s). 재표본은 nearest 후 선형 보간이고, 끝 구간은 마지막 3점 기울기로 외삽한다(코드). 노트에 외삽이 없다 | 수정 |
| C3 NTNU | 원시 주기 | 입력 원시 주기 없음 | 저장소에 `Data/AIS_data/.../2022-08-0X.csv`(13~14 MB)와 `hais_*.snappy.parquet`(3.4~3.8 MB) 3일치가 있다. 노트가 언급하지 않았다. 파일을 열면 실제 간격을 잴 수 있다. 값은 확인 못함 | 수정 |
| C3 NTNU | 정면·횡단 | HO, CRGW, CRSO, OTGW, OTSO | 파일 5종과 코드 일치. 임계값도 `params.yaml` 일치 | 확인 |
| C3 NTNU | 건수·크기 | 건수 없음, HO 34,643 B 등 | 트리 크기 일치. OTGW 시계열 9,199 B, OTSO 시계열 13,836 B를 추가 확인. 건수는 파일을 열어야 함 | 확인 못함 |
| C3 NTNU | 해역·기간 | 모스–호르텐, 2022-08-01~03 | `example_guide.md`와 파일명 일치 | 확인 |
| C3 NTNU | 라이선스 | 코드 MIT, 자료는 Kystverket로 추정 | `LICENSE` MIT. 자료 출처를 적은 문장은 없고, 파일명 `hais_`와 README 절차가 근거다 | 확인 |
| C3 NTNU | 접근 | 공개, 로그인 불필요 | 일치 | 확인 |
| C4 MMDEC | 링크 | Zenodo 17491518 | `records` 페이지와 API 정상. curl 직접 호출은 일부 403, 도구 조회는 정상 | 확인 |
| C4 MMDEC | 제공자 | Averty 외 4인, MUSIT 과제 | MM, Zenodo API 일치. 상위 AIS 공급자는 논문에 없고, 전 세계 2023년 DB를 갖고 있었다고만 적힘. README는 출처를 French Naval Academy로 표기 | 확인 |
| C4 MMDEC | 식별자 | 마스킹 언급 없음(확인 못함) | 논문 윤리 절이 "MMSI numbers included in our dataset"을 공개 식별자라고 적는다. 원값 유지로 볼 수 있다(MM) | 수정 |
| C4 MMDEC | 필드 | 위치·SOG·COG·TrueHeading 등 | MMR 표 일치. `Source`는 `eee-land`, `eee-sat`. 메시지형 1, 2, 3, 18, 19, 27이라 Class A·B가 섞임 | 확인 |
| C4 MMDEC | 간격 | 재표본 언급 없음, 원본 유지는 추정, 앞 8쪽만 읽음 | 4.2절: 두 열 추가 외에 AIS를 그대로 뒀고 "raw" 처리를 사용자에게 맡긴다. 처리는 영역 필터와 열 선택뿐(MM). 실제 간격은 파일을 봐야 안다 | 수정 |
| C4 MMDEC | 결측값 | COG 결측 511 | MM Table 2, MMR 모두 511로 표기. 파일 실제 값은 확인 못함 | 확인 |
| C4 MMDEC | 규모 | 19,014,229건, MMSI 25,130 | MM, MMR 일치. SPEC은 13,558,007건, MMSI 23,958 | 확인 |
| C4 MMDEC | 레저선 비율 | 상태 메시지 기준 59.4% 레저·요트 | 추출한 본문 텍스트에 이 숫자가 없다. 그림 안의 값으로 보이며 그림은 보지 않았다 | 확인 못함 |
| C4 MMDEC | 정면·횡단 | 라벨 없음, 추출 가능은 추정 | 라벨 없음. 빈도 수치 없음 | 확인 |
| C4 MMDEC | 해역·기간 | 논문 09-30, Zenodo 10-01 불일치 | 논문 초록은 7월 1일~9월 30일, Zenodo와 MMR은 2023-10-01까지 | 확인 |
| C4 MMDEC | 형식·크기 | POS 450.9 MB, SPEC 210.0 MB, 전체 11.6 GB | Zenodo 파일 목록 일치 | 확인 |
| C4 MMDEC | 라이선스·접근 | CC BY-NC-SA 4.0, 공개 | Zenodo API `cc-by-nc-sa-4.0`, `open` | 확인 |
| C5 HIDMISR | 링크·버전 | Zenodo 1167595 | 정상, 버전 0.1 단일 | 확인 |
| C5 HIDMISR | 제공자 | 5인 | Zenodo 표기는 4인, 논문은 Iphar를 더해 5인(HI) | 확인 |
| C5 HIDMISR | 식별자 | 마스킹 언급 없음 | 논문이 MMSI를 고유 식별자 필드로 설명할 뿐 마스킹을 말하지 않음. 원값은 추정 | 확인 못함 |
| C5 HIDMISR | 필드 | 좌표·SOG·true heading·COG·ROT·상태 | HI 일치. 메시지형 1, 2, 3, 18, 19 | 확인 |
| C5 HIDMISR | 간격 | 고정 주기 없이 수신 그대로, 중복 포함 | "provided as received, including duplicates". 오류 125,202건(0.5%)만 제거. 수신국이 수신 시각을 찍는다(HI) | 확인 |
| C5 HIDMISR | 수치 불일치 | 19,152,196과 18,648,556의 정의 차이 확인 못함 | 표의 동적 18,648,556 + 항로표지 499,194 + 수색구조 4,446 = 19,152,196으로 정확히 맞는다(HI 표 1, 계산). synopses 페이지의 19,035,630은 설명 못함 | 수정 |
| C5 HIDMISR | 조우 근거 | 70.5%가 10 km 안, 병목과 Ushant 통과 교통 | HI 2.5절 일치. 라벨 없음 | 확인 |
| C5 HIDMISR | 해역·기간 | 경도 -10~0, 위도 45~51, 2015-10-01~2016-03-31 | HI, Zenodo 일치. 표의 2105는 오타로 보임 | 확인 |
| C5 HIDMISR | 형식·크기 | AIS 약 201 MB, 전체 1.8 GB | `[P1] AIS Data.zip` 201.4 MB | 확인 |
| C5 HIDMISR | 라이선스·접근 | CC BY-NC-SA 4.0, 공개 | Zenodo API 일치 | 확인 |
| C6 Antwerp | 링크 | Mendeley v1 | DOI가 v1 페이지로 연결, 정상 | 확인 |
| C6 Antwerp | 제공자·원천 | CMMI 저자 4인, 원천 언급 없음 | 원천이 AISStream.io다([공개 API](https://data.mendeley.com/public-api/datasets/smb56stcdx), 페이지). 노트 카드에 빠짐. aisstream 약관 공백이 함께 걸린다(추정) | 수정 |
| C6 Antwerp | 식별자 | 가명 ID, 재식별 금지 | 일치. `vessel_id`, `trip_id`, `subtrajectory_id`, `sequence_index`, `timestamp_utc`가 사전에 있음(data_dictionary) | 확인 |
| C6 Antwerp | 필드 | 위치·SOG·COG·reported true heading·상태 | 일치. `calculated_heading_deg`도 있음. 시각은 수신 시각 | 확인 |
| C6 Antwerp | 처리 | 546만→95.7만, 기준 확인 못함 | 기준이 적혀 있다. SOG 1 kn 미만 관측 제외, 3점 미만 이동 구간 제거, 6시간 공백으로 항차 분리(API, README). 정박 선박은 빠진다 | 수정 |
| C6 Antwerp | 간격 | 고정 주기 미기재 | README도 주기를 적지 않음. 최대 공백 3일 20시간 41분 추가 확인. 재표본 언급 없음 | 확인 못함 |
| C6 Antwerp | 정면·횡단 | 라벨 없음, 추출 가능은 추정 | 라벨 없음. 학습·시험이 항차 단위로 갈려 있어 조우를 보려면 합쳐야 한다(추정) | 확인 |
| C6 Antwerp | 해역·기간 | 2023-12-31~2024-01-24, 5일 빠짐 | 일치. 페이지는 "no or fewer", README는 없음으로 표현이 다름 | 확인 |
| C6 Antwerp | 크기 | 바이트 크기 미기재 | 공개 API에 있음. 200,836,088 / 14,363,369 / 3,154,559 B. README 2,040 B, 사전 898 B | 수정 |
| C6 Antwerp | 라이선스·접근 | CC BY 4.0, 공개, 2026-08-17 | API 일치 | 확인 |
| C7 EnvShip | 링크 | Hugging Face | 정상. `gated: False`. DataCite에 Zenodo 사본(10.5281/zenodo.22133156)도 있음. 노트에 없음 | 수정 |
| C7 EnvShip | 제공자 | Kun Ma 외 | arXiv 6인 일치 | 확인 |
| C7 EnvShip | 식별자 | MMSI 유지 여부 확인 못함 | 행에 `mmsi`, `segment_id`, `hist_end_ts`가 있다([DATA_CARD](https://huggingface.co/datasets/mark000071/envship_v2_datasets/blob/main/DATA_CARD.md)) | 수정 |
| C7 EnvShip | 필드 | 위치만 확인, SOG·heading 확인 못함 | `hist_sog_json`, `hist_cog_sin/cos_json`, `hist_heading_sin/cos_json`이 있다. 미래 구간은 x, y뿐(DATA_CARD) | 수정 |
| C7 EnvShip | 간격 | 20 s, Track A 10+10분 | 일치. 120 s 이하 공백만 보간, 600 s 초과는 분할(EP). `hist_interp_json` 표시 있음 | 확인 |
| C7 EnvShip | 이웃·조우 | 이웃 전체 궤적 유무 확인 못함, 시간 조건에 가장 근접 | EP 표 10: 이웃 상대 위치는 관측 구간(T_h)뿐이고 미래 구간은 표에 없다. DMA 시험 표본 79.5%는 3 km 안 이웃 없음. DMA 학습의 이웃 2척 이상은 4.1%. 카드는 "clean straight-line cruise" 위주라고 적는다. 선박당 55창 상한이라 두 배가 모두 표본에 있다는 보장이 없다(추정). 정면·횡단 라벨 없음 | 수정 |
| C7 EnvShip | 스냅숏 | 언급 없음 | `_snapshot_buckets`가 DMA Track A에 128개(각 약 6.5 MB) 있다. 시각별 AIS 스냅숏이라고 적힘. 이걸로 이웃 궤적을 되살릴 수 있는지는 확인 못함(열 미확인) | 확인 못함 |
| C7 EnvShip | 해역·기간 | 덴마크 2025-09 등 | 카드 일치. 경계 상자도 DATA_CARD에 있음 | 확인 |
| C7 EnvShip | 크기 | gzip CSV 49.1 GB | 49.07 GB는 저장소 전체다. 래스터 32.96, 벡터 11.45, 스냅숏 1.67, 증강 CSV 0.70, OSM 캐시 0.69, 본 CSV 0.64 GB([API](https://huggingface.co/api/datasets/mark000071/envship_v2_datasets?blobs=true) 합산). DMA Track A 학습은 106 MB | 수정 |
| C7 EnvShip | 라이선스 | 구성요소별 복합 | `LICENSE-DATA.md` 일치. DMA는 CC가 아니라 PSI법이라고 적힘. 환경층은 ODbL | 확인 |
| C7 EnvShip | 접근 | 게이트 표시 없음 | API `gated: False`, `private: False`, 뷰어 꺼짐 | 확인 |
| C8 11개 항만 | 링크 | Mendeley v1 | v1 정상. v2(2026-08-12)가 있고 API는 v2를 준다. 노트에 없음 | 수정 |
| C8 11개 항만 | 제공자·원천 | 3인, AISStream.io | 페이지, API, BP 일치 | 확인 |
| C8 11개 항만 | 식별자 | MMSI 익명화 | 페이지 일치. 선박별 일관성 확인 못함 | 확인 |
| C8 11개 항만 | 필드 | 페이지에 없음 | 페이지에는 여전히 없음. 논문이 쓴 필드는 선종, 속력, heading, MMSI, 시각, 위경도, 치수(BP). 배포 파일 열과 같은지는 확인 못함 | 확인 못함 |
| C8 11개 항만 | 간격 | 확인 못함 | 논문 모델 입력은 선박당 시간 1건으로 줄였다(BP). 배포 파일이 그 전 단계인지 확인 못함 | 확인 못함 |
| C8 11개 항만 | 조우 | 항만 밀도로 추출 가능(추정) | 논문 목적은 정박지 찾기이고 주 전처리는 화물·탱커, 3 kn 미만. 표 1은 부산 195,627건, 앤트워프 394,162건, 싱가포르 612,406건. 표 A.1의 부산 원시값 120,752건과 어긋남. 부산은 분당 약 4.4건(계산). 같은 원천의 Antwerp 세트는 분당 약 190건(546만 건, 20일 기준 계산)이라 표가 필터 후 값일 수 있다(추정). 어느 쪽이든 조우 근거로 약하다(추정) | 수정 |
| C8 11개 항만 | 크기 | 확인 못함 | `AIS_Data_Ports.zip` 80,844,560 B([공개 API](https://data.mendeley.com/public-api/datasets/r37vwd493d)) | 수정 |
| C8 11개 항만 | 해역·기간 | 11개 항만, 2023-10 | 페이지 일치 | 확인 |
| C8 11개 항만 | 라이선스·접근 | CC BY 4.0, 공개로 보임 | API 일치, 다운로드 URL 있음. [Zenodo 22028092](https://zenodo.org/records/22028092)에 같은 파일명·같은 크기 사본이 있으나 설명이 비어 있고 올린 이가 다르다 | 확인 |
| C9 Digitraffic | 링크·제공자 | Fintraffic | 페이지·OpenAPI 정상 | 확인 |
| C9 Digitraffic | 선박 범위 | 언급 없음 | [AIS 페이지](https://www.digitraffic.fi/en/marine-traffic/ais/): "A class" 메시지 제공, 어선(type 30) 전부 제외. Class B는 언급 없음 | 수정 |
| C9 Digitraffic | 식별자 | MMSI 그대로 | 일치(DT) | 확인 |
| C9 Digitraffic | 필드 | 위치·SOG·COG·heading 등 | 일치. SOG 노트(102.3 미상), COG 도(360 미상), heading 511 미상, `timestamp`는 EPFS 초(DT) | 확인 |
| C9 Digitraffic | 간격 | 원시 간격 확인 못함, REST 약 1분 캐시 확인됨 | 원시 간격 문서 없음. "1분 캐시"는 [안내 페이지](https://www.digitraffic.fi/en/support/instructions/)의 일반 문장("Most of the caches")이고 AIS 전용 값이 아니다 | 수정 |
| C9 Digitraffic | 과거 | 깊이 확인 못함 | `/api/ais/v1/locations`는 최신 위치 조회, `from` 기본 24시간 전(DT). 최대 깊이 없음 | 확인 못함 |
| C9 Digitraffic | 정면·횡단 | 라벨 없음, 추출 가능은 추정 | 라벨 없음 | 확인 |
| C9 Digitraffic | 해역 | 공식 문서에 없음 | 내가 읽은 문서에도 없음 | 확인 못함 |
| C9 Digitraffic | 라이선스 | CC BY 4.0 | 약관 페이지는 AIS를 따로 말하지 않지만, Marine API 명세 `info.license`가 CC 4.0 BY다(DT) | 확인 |
| C9 Digitraffic | 접근 | 등록 불필요, 분당 60, MQTT 5 | 일치. gzip 필수 조건 추가 확인. MQTT 토픽 표기는 `locations`와 `location`이 페이지 안에서 엇갈린다 | 확인 |
| C10 울산 | 링크·제공자 | 15156631, AI정보실 | 페이지 일치 | 확인 |
| C10 울산 | 식별자 | 호출부호·입항연도·항차·선박명 | 응답 정의에 `mmsiNo`, `imoNo`도 있다(UP의 Swagger). 두 항목은 옵션. 실제 값은 인증키가 있어야 안다 | 수정 |
| C10 울산 | 측정 시각 | 목록에 없어 시간순 구성 확인 못함 | `updtTm`(갱신시각, 필수)이 있다(UP). 측정 시각인지 시스템 갱신 시각인지는 확인 못함 | 수정 |
| C10 울산 | 필드 | 선수방위는 목록에 없음(확인됨) | `hdgAng`(선수방위각도, 옵션)이 있다. `lot`, `lat`은 필수, `sog`, `cog`, `rot`, `hdgAng`은 옵션(UP) | 수정 |
| C10 울산 | 간격 | 일간과 실시간이 엇갈림 | 설명은 일간, 기본정보는 실시간. 그대로 엇갈림 | 확인 못함 |
| C10 울산 | 과거 조회 | 날짜 파라미터 없음 | 일치. 파라미터는 `callsgn`, `ptentYr`, `vyg`뿐. 주기 호출로 쌓아야 항적이 된다(추정) | 확인 |
| C10 울산 | 해역·기간 | 항내, 경계 확인 못함 | 일치 | 확인 못함 |
| C10 울산 | 라이선스·접근 | 제한 없음, 인증키 필요 | 일치. 호출 한도 미기재 | 확인 |

### 후보별 활용 판단 변화

모두 추정이다.

| 후보 | 노트의 위치 | 검증 뒤 판단 |
|---|---|---|
| C1 란타우 | 첫 후보 | 유지. 파일을 여는 것이 가장 싸다. 원 제공자가 불명이라 보고서에 밝혀야 한다 |
| C2 벤치마크 | 재현용 | 유지. 창 길이 필터를 540 s 이상으로 바꿔 돌려야 한다. DMA 접속이 되므로 재현이 현실적이다 |
| C3 NTNU | 형식 맞춤용 | 유지. 저장소의 원시 파일로 간격을 먼저 잰다 |
| C4 MMDEC | 원본형 고밀도 | 상향. 원본 유지와 MMSI 원값이 문서로 확인됐다 |
| C5 HIDMISR | 원본형 | 유지. 비교 대상이 하나 늘었다 |
| C6 Antwerp | 항만형 조우 | 유지. 정박선은 빠진다는 점과 aisstream 원천을 명시해야 한다 |
| C7 EnvShip | 시간 조건 최선 | 하향. 쌍 재생에는 맞지 않는다. 단일 선박 움직임 참고로 쓴다 |
| C8 11개 항만 | 부산 유일 후보 | 하향. 부산 형식 확인용이다 |
| C9 Digitraffic | 직접 기록 | 유지. 어선·Class B 없는 교통이라는 한계를 적는다 |
| C10 울산 | 시험용 | 상향. 필드는 충분하다. 인증키 뒤 `updtTm` 의미 확인이 첫 과제다 |

## 제외 목록 겹침

노션 "졸업작품 주제 정리"의 데이터 절을 내장 브라우저에서 열어 대조했다. 본문이 DOM 텍스트로 나오지 않아 화면 캡처로 읽었다. 표에 DMA, NOAA, DTU, Zenodo 합성 근접 사건, MARSIM, IEEE DataPort가 있고, 본문에 15084033과 MaSTr1325가, 근거 절에 SeaSpoofFinder가 있다. 15129186, Kystverket, Piraeus는 노션에 없고 작업 지시에만 있다.

| 후보 | 겹침 | 처리 |
|---|---|---|
| C2 벤치마크 | 원천이 DMA | 새 데이터가 아니라 DMA 파생이다. 파생 조우 정보만 새롭다 |
| C3 NTNU | 원천이 Kystverket HAIS(파일명 기준 추정) | 새 데이터가 아니라 파생 예제다 |
| C7 EnvShip | 네 원천 전부 DMA, NOAA, Piraeus, Kystverket | 전부 제외 목록 파생이다 |
| G2 BarentsWatch | 원천이 Kystverket | 노트가 이미 표시함 |
| HAIS | Kystverket 서비스 | 노트가 기존 후보 보충으로 처리함 |
| 15129186 | 제외 목록 자체 | 노트가 기존 후보 보충으로 처리함 |
| B4 Maritime-Monitoring, B5 NaviAIS, Mao 200척 | 원천이 NOAA | 노트가 이미 표시함 |
| ct_dma | 원천이 DMA | 노트가 이미 표시함 |
| CommonOcean, HawaiiCoast_GT | 원천이 MarineCadastre | 노트가 이미 표시함 |
| Zenodo 21972159 | NOAA 2019 기반 | 노트가 이미 표시함 |
| N3, N7, N8, N10(아래) | MarineCadastre 또는 BSH 파생 | 아래 표에 표시 |
| N4(아래) | Piraeus 근처 수신국이지만 Zenodo 6323416과 다른 기록 | 겹침 표시를 달고 올림 |

노션 표나 지시문 목록을 그대로 반복한 새 후보는 세 노트에 없었다. C1, C4, C5, C6, C8, C9, C10은 제외 목록과 겹치지 않는다.

## 완전성 점검

세 노트가 다루지 않은 방향 다섯 개를 시도했다.

| 방향 | 왜 빠졌나 | 결과 |
|---|---|---|
| D1. 저장소 자체 API와 DOI 색인 | research_ais가 "자체 검색창은 쓰지 않았다"고 적음 | 새 후보 다수. N3, N4, N2가 여기서 나옴 |
| D2. 유럽 통합 포털과 미열람 국가 포털 | gov_open_ais가 독일·아일랜드·네덜란드·뉴질랜드를 안 열었다고 적음 | **N1(BSH)** 발견. 프랑스는 내부 자료, 아일랜드·네덜란드는 없음, 뉴질랜드·캐나다·미국 API는 실패 |
| D3. 경진대회·챌린지 배포 데이터 | 세 노트에 없음 | 빈 결과. DEBS 2018은 노트의 MarineTraffic 2015와 같은 세트로 보임(검색 요약만). DACON 등 한국 대회 데이터 못 찾음 |
| D4. 클라우드 공개 레지스트리와 UN | 세 노트에 없음 | 빈 결과. AWS·Source Coop에서 AIS 위치 항목 못 찾음. UN Global Platform은 공식 통계 목적 조건이라 학생 팀 경로로 보이지 않음(검색 요약만, 추정) |
| D5. 아시아 연구 저장소와 data.go.kr 목록 직접 조회 | 포털 검색 화면을 직접 보지 않음 | N5(국립공원공단) 발견, 다만 표본 10행. 일본 CKAN 2곳은 AIS 0건. ScienceDB 2건은 내용 확인 못함. 중국 항만 세트는 이번에도 못 찾음 |

### 정면·횡단 라벨이 있는 새 실측 세트

**찾지 못했다.** DataCite 제목 검색 `encounter AND (ship OR vessel)`과 `near miss AND (ship OR vessel)`의 데이터셋 결과가 0건이었다. Zenodo `COLREGs encounter`, figshare `ship encounter`도 조우 궤적을 주지 않았다. 란타우가 figshare 검색에 다시 나왔을 뿐이다.

### 새 후보 카드

#### N1. BSH 측정소 AIS 수신 로그 (독일)

- 이름·링크: "AIS-Daten zur Schiffsabgasmessung an der Messstation Wedel / Bremerhaven / Kiel". GovData [CKAN 검색](https://ckan.govdata.de/api/3/action/package_search?q=AIS-Daten%20Schiffsabgasmessung)으로 찾았다. 예시 파일 주소 형식: `https://gdi.bsh.de/de/data/AIS-data-for-ship-emission-measurement-on-the-mesurementsite-Wedel-2025-10_03.log`. 연도 피드와 Mobilithek 제안 페이지는 메타데이터에 주소가 있으나 열지 않았다.
- 제공자: Bundesamt für Seeschifffahrt und Hydrographie(BSH) — 확인됨(메타데이터).
- 연속 항적·마스킹: 일별 로그, 수신기 기록이라는 설명 — 확인됨. 필드 0이 MMSI이고 필드 9가 `yymmdd HHMMSS` 시각이라는 것은 제3자 파서 기준이다 — 추정([01_extract.py](https://github.com/kawihss/Data-based-vessel-motion-modelling-Thesis/blob/main/01_extract.py)). 그 논문이 전처리에서 MMSI를 해시했다고 적으므로 원본은 원값으로 본다 — 추정.
- 위치·SOG·COG·heading: 파서가 lat, lon, sog, cog, heading, true_heading, 항해 상태, 메시지형을 읽는다 — 추정. 공식 필드 문서는 확인 못함.
- 간격: 원시 간격 확인 못함. 재표본 언급 없음. 파일명과 설명상 수신 로그이므로 메시지 단위 — 추정.
- 정면·횡단: 라벨 없음. 추출 가능 — 추정. 근거는 Wedel 범위가 엘베강 구간(9.6~9.8E, 53.55~53.59N)이고 항로가 좁다는 점뿐이다. 빈도는 재지 않았다.
- 해역: Wedel 폴리곤 확인됨. Bremerhaven, Kiel 범위는 확인 못함.
- 기간: 제목 기준 Wedel 2014-09~2026-10, Bremerhaven 2017-09~2026-10, Kiel 2018-03~2026-10 — 확인됨. 월별 결측은 확인 못함.
- 형식·크기: 일별 `.log`. 2025-10-03 Wedel 파일 8,130,657 B — 확인됨(HEAD, 본문 미수신). 세미콜론 구분은 제3자 코드 기준이고, 그 주석은 Kiel·Bremerhaven만 말한다.
- 라이선스: `dl-by-de/2.0` — 확인됨(자원 메타데이터).
- 접근: 공개. 로그인 없이 파일이 200을 돌려줌 — 확인됨. 폴더 목록은 403.
- 활용: 정부 기관이 올린 원본 수신 로그다. 하루 8 MB라 조우 추출기 시험에 맞는다. 강·항만 수로 교통이라 외해 결과로 일반화하면 안 된다 — 추정.

#### N2. FNB-UPC 바르셀로나 AIS (스페인)

- 이름·링크: [AIS maritime traffic data from FNB-UPC](https://doi.org/10.34810/data2026). 실시간 조회 사이트는 `https://ais.fnb.upc.edu`이며 열지 않았다.
- 제공자: Polytechnic University of Catalonia, Mujal-Colilles 외 — 확인됨.
- 연속 항적·마스킹: `mmsi`, `imo`, `shipname`, `receiver_timestamp`, 연월일시분초 열 — 확인됨(Readme). 마스킹 언급 없음, 원값으로 설명.
- 위치·SOG·COG·heading: `lat`, `lon`, `speed`, `course`, `heading`, `turn`, `status`, `device`, `msg_type` — 확인됨.
- 간격: 재표본 언급 없음. 디코딩 후 잘못된 값을 비움. 고정 간격 없음 — 추정(수신 기록). 수신 시각은 **바르셀로나 현지 시각**이고 서머타임이 들어간다 — 확인됨.
- 정면·횡단: 라벨 없음. 추출 가능 — 추정. 근거는 예시 이틀이 744,953행이라는 양과 항만 접근 해역이라는 점이다.
- 해역: 안테나 41.38N, 2.18E. 값 검증 범위 34.98~44.60N, -3.51~11.07E — 확인됨.
- 기간: 2020-10부터, Readme는 진행 중으로 적음. 공개판 폴더는 2020~2024. 정전 공백 4구간(2021-07-24~09-02 등) — 확인됨.
- 형식·크기: 월별 zip 약 41~213 MB, 32열 CSV — 확인됨(DataCite, Readme).
- 라이선스: CC BY 4.0 — 확인됨.
- 접근: 공개 Dataverse. 내려받기는 시험 안 함.
- 활용: 월 단위로 잘라 받을 수 있는 원본형 세트다. 시각 변환을 먼저 처리해야 한다.

#### N3. USCG 해양사고 + AIS 연결 코퍼스 (제외 목록 파생 표시)

- 이름·링크: [Zenodo 21743546](https://zenodo.org/records/21743546), "A deterministically linked corpus of U.S. Coast Guard marine casualty investigations, public AIS vessel tracks, and vessel regulatory history, 2024-2025".
- 제공자: Andrew Hendel(개인). 원천은 USCG CGMIX, MarineCadastre, PSIX — 확인됨.
- 연속 항적·마스킹: "incident-vessel AIS tracks" 포함 — 확인됨. 식별자 규칙으로 매칭했다고 적혀 있어 식별자 유지 — 추정.
- 위치·SOG·COG·heading: 확인 못함.
- 간격: 확인 못함. 원천 MarineCadastre는 1분이라는 제3자 주석이 있다.
- 정면·횡단: 라벨 확인 못함. 충돌 사건의 양쪽 선박 항적이 다 있는지 확인 못함.
- 규모: 사고 사례 2,680건, 조사 2,542건, 선박 2,046척, 약 55.7억 메시지 스캔 — 확인됨.
- 해역·기간: 미국 전국, 2024~2025 — 확인됨.
- 형식·크기: tar.gz 9개. core 775,145,708 B, 정상 교통 분기별 8개 각 1.36~1.89 GB — 확인됨.
- 라이선스: 데이터 CC0, 코드 MIT — 확인됨.
- 접근: 공개 — 확인됨.
- 활용: encounter_data의 "사고와 AIS 궤적을 묶은 데이터셋 찾지 못함"을 뒤집는다. 좌초 사례가 들어 있다면 좌초 시나리오 참고가 된다 — 추정. 사고 유형 구성은 확인 못함.

#### N4. Single Ground Based AIS Receiver Vessel Tracking Dataset (Piraeus 인접 표시)

- 이름·링크: [Zenodo 3754481](https://zenodo.org/records/3754481). 저자 Kontopoulos 외 — 확인됨.
- 연속 항적·마스킹: `shipid`가 익명 ID, `t`가 수신 UTC — 확인됨. 선박별 일관성은 설명상 ID이므로 유지 — 추정.
- 위치·SOG·COG·heading: `lon`, `lat`, `speed`, `course`, `heading` — 확인됨.
- 간격: "no down-sampling procedure, filtering or cleaning" — 확인됨. 실제 분포는 확인 못함.
- 정면·횡단: 라벨 없음. 피레우스 인근이라 교차 교통 — 추정.
- 해역·기간: 피레우스항 인근 단일 수신기, 2020-02-29 22:00 UTC부터 24시간 — 확인됨.
- 형식·크기: `INFORE_AIS_dataset.zip` 8,174,664 B — 확인됨.
- 라이선스: CC BY-NC-ND 4.0 — 확인됨.
- 접근: 공개 — 확인됨.
- 활용: 가장 작은 무가공 표본이다. 원시 간격 분포를 재는 첫 파일로 맞는다. 변경 금지 조건이라 가공물 공개는 조건을 봐야 한다 — 추정.

#### N5. 국립공원공단 선박자동식별장치(AIS) 정보 (한국, 표본만 공개)

- 이름·링크: [data.go.kr 15138446](https://www.data.go.kr/data/15138446/fileData.do). 제공자 국립공원공단 AI데이터팀 — 확인됨.
- 연속 항적·마스킹: 선박ID, 수신일자 열 — 확인됨. 마스킹 여부 확인 못함.
- 위치·SOG·COG·heading: 경도, 위도, 대지속력, 대지침로, 선수방위, 분당선회율 — 확인됨(열 목록).
- 간격: 확인 못함.
- 정면·횡단: 라벨 없음. 표본 10행으로는 불가.
- 해역: 메타데이터에 없음. 국립공원 해상으로 보임 — 추정.
- 기간: 공단은 2021-01~2022-12 보유. 공개 파일은 **전체 10행** — 확인됨.
- 형식: CSV. 라이선스: 이용허락범위 제한 없음 — 확인됨.
- 접근: 표본은 로그인 없이 내려받기. 전체는 정보융합실 033-769-9425 전화 문의로 안내 — 확인됨.
- 활용: gov_open_ais가 찾은 경로 외의 한국 해역 문의처다. 필드가 모두 있어 문의할 가치가 있다 — 추정.

#### 나머지 새 항목

| 약칭 | 항목 | 내용 | 판단 |
|---|---|---|---|
| N6 | [Jakarta·Batam AIS, IEEE DataPort](https://ieee-dataport.org/documents/jakarta-and-batam-ais-dataset) | BRIN 제공, Jakarta 4,000행 초과, Batam 10,000행 초과, Ship.7z 137.19 KB. **구독 필요**. DataCite는 CC BY 4.0, 페이지는 라이선스 미기재. 제외 목록의 위조 세트와 다른 기록 | 양이 적고 구독제다. 낮음 |
| N7 | [AIS Inland Vessel Trajectories](https://huggingface.co/datasets/kawihss/ais-inland-vessel-trajectories) | N1 파생. 30 s 재표본, 5분+5분 창, CC BY 4.0, 공개. MMSI 해시, 중앙값 기준 상대 좌표 | 재표본 코드 참고. 두 배 동기화는 어려울 수 있다(추정) |
| N8 | [Tampa Bay·New York 처리 궤적](https://api.figshare.com/v2/articles/33615109) | 2024 AIS, npz 8개, 약 86 MB, 20분·60분 예측용. 라이선스가 figshare CC0, [ScienceDB](https://doi.org/10.57760/sciencedb.011zm) ODC-BY로 엇갈림. 원천 미기재, NOAA로 보임(추정). 간격 확인 못함 | npz라 조우 쌍 없음. 낮음 |
| N9 | [프랑스 OFB/CEREMA AIS 위치 2021~2025](https://data.ofb.fr/catalogue/Donnees-geographiques-OFB/api/records/792d0159-79d1-4b7d-ae25-dd2cd4b6dda6) | 메타데이터만 공개. "Diffusion interne". 외부 사용자는 DGAMPA에 요청. MMSI·IMO 익명화 | 내부 자료. 낮음 |
| N10 | [SA-CVAE Houston](https://zenodo.org/records/19727823) | NOAA Port of Houston 2022-11 일별 json(각 약 0.4~0.7 MB), CC BY 4.0. 필드·간격 확인 못함 | NOAA 파생. 작아서 시험용 |
| N11 | [MAGI 파나마 운하](https://zenodo.org/records/17298800) | 2025년 4월 10일간, 약 50만 건, 500척, 12.4 MB, CC BY 4.0. SOG, 침로·선수방위 언급. 간격 확인 못함 | 혼잡 수로 표본. 검토 가능 |
| N12 | [INFORE22 sea trial](https://zenodo.org/records/6372728) | 라스페치아만 2일, AIS.zip 33.9 MB(NMEA 로그), CC BY 4.0, 로봇 실험 | 소규모 원시 로그 |
| N13 | [Automatic Identification System Data](https://api.figshare.com/v2/articles/26488948) | 20척 3개월, TIME, LAT, LON, SPEED, HEADING. COG 없음, 해역 미기재, CC BY 4.0 | 낮음 |
| N14 | [Vessel Trajectroy AIS Dataset](https://doi.org/10.57760/sciencedb.space.00539) | ScienceDB, CC0, 95 MB, 2개 파일. 페이지가 제목만 읽혀 내용 확인 못함 | 확인 필요 |
| N15 | [AIS Vessel Tracking Dataset](https://zenodo.org/records/18885545) | csv 27.6 MB, CC BY 4.0. 해역·간격 미기재 | 낮음 |
| N16 | [EnvShip-Voyage](https://huggingface.co/datasets/mark000071/Ship_trajectory_interpolation) | DMA 2026-01~06, 5분 격자 | 제외 파생이고 간격이 맞지 않음 |
| N17 | [Strait of Hormuz AIS](https://huggingface.co/datasets/yasumorishima/hormuz-ais) | aisstream 수집. 카드가 2026-09 측정에서 해협 수신이 없었다고 적음. 표본 간격이 2분 또는 15분마다 180초 창 | 항적 부적합. aisstream 수신 공백 근거로만 쓴다 |

### 빈 결과

- Zenodo 3342090은 restricted, 17914723은 restricted이고 파일이 안 보인다.
- 영국 MCA "[Automatic Identification System (AIS)](https://ckan.publishing.service.gov.uk/api/3/action/package_show?id=automatic-identification-system-ais)"는 메타데이터뿐이고 자원이 없다.
- data.go.kr: 15103142는 항로 정보 설명뿐이고, 15144481은 경보 이력이며, 15088357은 연도별 집계, 15006353은 입출항 정보다. 위치 항적이 아니다. 부산·인천·여수광양 항만공사의 선박위치 API는 키워드별 1·2쪽에 나오지 않았다.
- Zenodo 21216423(충저우 해협)은 시간별 교통량 행렬뿐이다.
- 일본: G空間情報センター CKAN `AIS`·`船舶` 0건, BODIK `AIS` 0건, `船舶`은 입항 통계 43건.
- 중국: ScienceDB 외에 중국 항만 공개 궤적 세트를 찾지 못했다.

### 노트 사이의 연결

- aisstream 한국 수신(gov_open_ais의 공백): 11개 항만 세트가 2023-10 부산을 AISStream으로 받았으므로 그때 수신이 있었다 — 추정이 아니라 논문 표 값이다. 지금 수신은 확인 못함. 같은 논문은 Ambarli가 한 달 13건이라 제외했고 수신망 밀도가 지역마다 다르다고 적는다. N17 카드도 공백을 적는다. 그래서 수신은 지역별로 크게 다르다고 봐야 한다 — 추정.
- 원시 송신 간격(gov_open_ais의 공백): NAVCEN은 403, ITU PDF는 내려받기 실패로 원문을 못 읽었다. M.1371-4에서 정박 3분, 23 kn 초과 변침 시 2초라는 것은 **검색 요약만**이다. 0~14 kn 구간 값은 판본마다 달라 확정하지 못했다. 다만 Digitraffic 등 어느 후보도 1초가 아니라는 노트 결론은 유지된다.

## 기존 후보 보충

새 후보가 아니라 노션의 "확인 못한 것"을 채우는 사실이다.

- **DMA 과거 AIS**
  - 기간: 버킷 색인 기준 2006-03부터 2026-10-30까지 zip 1,189개. 초기에는 월별, 최근은 일별 파일이다. 2025~2026 파일 중앙값 약 639 MB — 확인됨(이름·크기 색인만 읽음).
  - 접속: `http://aisdata.ais.dk/`가 200을 돌려줬다. encounter_data의 ECONNRESET은 재현되지 않았다. `web.ais.dk`는 인증서 오류가 재현됐고, HanGeJ 코드 주석도 2026년에 죽은 주소로 적는다.
  - 필드: `!_README_information_CSV_files.txt`에 26개 열. Timestamp, Type of mobile, MMSI, 위경도, ROT, SOG, COG, Heading, 치수 등이 있다. 시각은 기지국 시각으로 설명된다 — 확인됨.
  - 이용 조건: [공식 페이지](https://www.dma.dk/safety-at-sea/navigational-information/ais-data)에 라이선스 문구가 없다 — 확인됨. EnvShip `LICENSE-DATA.md`가 PSI법과 면책 문구를 그 페이지 출처로 인용하지만, 내가 읽은 현재 페이지에는 없다. 그래서 이용 조건은 여전히 확인 못함이다. README 파일에도 조건이 없다.
  - 페이지가 덴마크 육상 AIS 관할이 Danish Emergency Management Agency로 옮겨졌다고 적는다 — 확인됨.
- **NOAA MarineCadastre**
  - 2024 목록: `AIS_2024_MM_DD.zip` 366일, 전체 116.7 GB — 확인됨([목록](https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2024/index.html)). 평균 약 0.32 GB(계산).
  - 2025 목록 주소는 404다. EnvShip은 2025-03 자료를 쓰므로 위치가 바뀌었을 수 있다 — 추정.
  - `marinecadastre.gov/ais/`는 `hub.marinecadastre.gov/pages/vesseltraffic`로 301. 새 페이지는 제목만 읽혀 연도·조건은 확인 못함.
- **덴마크 AIS 항적(DTU)**: 라이선스는 CC BY 4.0 — 확인됨([DataCite](https://api.datacite.org/dois/10.11583/dtu.c.6287841), 학습 DOI 10.11583/dtu.21511842, 평가 DOI 10.11583/dtu.21511815). 노션의 빈칸을 채운다.
- **Kystverket HAIS**: 파일명은 `hais_YYYY-MM-DD.snappy.parquet`, 열은 `speed_over_ground`, `longitude`, `latitude`, `course_over_ground`, `status`, `date_time_utc`, `mmsi` 등, `geometry`, `hex_7`, `hex_14`, `x`, `y`도 있다는 것이 NTNU 코드로 드러난다 — 추정(제3자 코드). NTNU README는 내려받기에 Microsoft Edge를 권한다.
- **Piraeus**: [Zenodo 6323416](https://zenodo.org/records/6323416)은 API 기준 `open`, CC BY 4.0, 파일 8개다. 검색 요약의 "Restricted"는 맞지 않는다 — 확인됨.
- **합성 근접 사건, MARSIM, IEEE DataPort 위조 세트, 15084033, 15129186, MaSTr1325, SeaSpoofFinder**: 보탤 사실이 없다.

## 검색 기록

접근일 2026-11-02. 도구는 WebFetch, WebSearch, curl로 읽은 공개 메타데이터 API, `gh api`, 내장 브라우저(노션 1건)다.

### 1차 출처 확인

| 후보 | 연 곳 | 결과 |
|---|---|---|
| C1 | figshare API, DOI, 랜딩, ORCID API, 웹 검색 1회 | API 정상. 랜딩 202로 본문 못 읽음. ORCID 작품 0건 |
| C2 | `gh api`로 저장소 정보, 트리, 커밋, README, 설정 3개, `results/README.md`, `src/mine_encounters.py`, `src/preprocess.py`, `src/classify.py`, `src/download_dma.py`, 사용자 정보 | 전부 읽음. 데이터 없음 |
| C3 | `gh api`로 트리, README, `example_guide.md`, `params.yaml`, `extract_timeseries.py`, `parquet_to_csv.py`, `formatting_and_resampling.py`, LICENSE | 전부 읽음. CSV·parquet은 열지 않음 |
| C4 | Zenodo 페이지·API, 논문 PDF, README.pdf | PDF는 WebFetch가 저장한 사본을 `pdftotext`로 읽음. 그림 안 숫자는 못 읽음 |
| C5 | Zenodo 페이지·API, VLIZ 논문 사본 | 같은 방식으로 읽음 |
| C6 | Mendeley 페이지, 공개 API, README, data_dictionary | README·사전은 S3로 리디렉션돼 그 주소로 읽음. 파이썬 기본 요청은 403이었음 |
| C7 | HF 카드, API, DATA_CARD, LICENSE-DATA, 트랙 README, context README, `summary.json` 2개, SUMMARY_v2, CHANGELOG, arXiv 초록·HTML | HTML은 앞 10만 자까지 읽음. 끝 8,050자 미열람 |
| C8 | Mendeley v1·v2 페이지, 공개 API, arXiv 2505.12046 초록·HTML, 웹 검색 1회 | MDPI 본 논문 403. arXiv판으로 대체. 표는 도구 요약값 |
| C9 | 해양 페이지, AIS 페이지, 약관, 안내, OpenAPI | 정상. REST 자체는 호출하지 않음 |
| C10 | 페이지, 메타데이터 JSON, 페이지 안 Swagger 문자열 | 정상. API는 인증키가 필요해 호출하지 않음 |

### 완전성 검색

| # | 대상 | 질의 | 결과 |
|---|---|---|---|
| 1 | Zenodo API | 파이썬 요청 10건 | 전부 403 |
| 2 | Zenodo API(curl) | `AIS vessel trajectories`, `ship encounter AIS`, `COLREGs encounter`, `vessel near miss AIS`, `collision AIS casualty`, `AIS Korea`, `AIS Yellow Sea`, `AIS Tokyo Bay`, `AIS East China Sea`, `AIS raw NMEA` | 각 25건 확인. 3754481, 22028092, 7611498, 3342090, 21994503, 6372728 발견. `AIS` 단어가 남극 빙상과 뇌졸중 문헌을 끌어와 잡음이 많음 |
| 3 | figshare 검색 API | `item_type` 넣은 요청 6건 | 400 오류 |
| 4 | figshare 검색 API | `AIS vessel`, `ship encounter`, `vessel trajectory`, `ship collision AIS` | 대부분 무관. 33615109, 29412875 재확인, 33173081("AIS")은 열지 않음 |
| 5 | DataCite | 제목 `AIS AND (vessel OR ship OR maritime)` 데이터셋 | 115건 중 100건 표시. 21743546, 17298800, 18885545, 19727823, ncqm-6x63, data2026, sciencedb 등 발견 |
| 6 | DataCite | 제목 `"automatic identification system"` 데이터셋 | 29건 |
| 7 | DataCite | 제목 `encounter AND (ship OR vessel)` | 0건 |
| 8 | DataCite | 제목 `near miss AND (ship OR vessel)` | 0건 |
| 9 | DataCite | `AIS AND trajectories AND Danish` | DTU 6건, CC BY 4.0 |
| 10 | Hugging Face API | `AIS`, `vessel`, `ship trajectory`, `maritime`, `marine traffic` | kawihss, hormuz-ais, Ship_trajectory_interpolation, maritime-us 발견. maritime-us는 README 없음 |
| 11 | Harvard Dataverse API | `AIS vessel`, `automatic identification system ship`, `ship encounter` | 관련 없음. `AIS`가 AI로 매칭됨 |
| 12 | Dryad API | `AIS vessel` | 11건, 항적 데이터 없음 |
| 13 | data.europa.eu | `AIS vessel positions`, `automatic identification system`, `ship tracks AIS`, `vessel traffic AIS` | 프랑스 OFB, BSH, HELCOM, UK 항목 발견 |
| 14 | data.gov.ie CKAN | `AIS vessel` 2건, 인용구 0건 | 선박 밀도 2건뿐 |
| 15 | data.overheid.nl CKAN | 같은 질의 | 무관 1건, 0건 |
| 16 | GovData CKAN | 같은 질의 | `AIS vessel` 0건, 인용구 417건. 이후 `AIS-Daten Schiffsabgasmessung` 1,162건에서 측정소 3곳 확인 |
| 17 | UK CKAN | 같은 질의 | 19건, 5건. MCA 항목은 자원 없음. 나머지는 노트의 MMO 자료 |
| 18 | 뉴질랜드, 캐나다 CKAN | 같은 질의 | JSON이 아닌 응답. 실패 |
| 19 | 미국 catalog.data.gov | 같은 질의 | 404. 실패 |
| 20 | G空間情報センター, BODIK | `AIS`, `船舶` | 0건, 0건, 0건, 입항 통계 43건 |
| 21 | data.go.kr 목록 | `선박위치정보`, `항내 선박`, `AIS`, `선박 위치`, `입출항 AIS` | 첫 파서가 제목을 못 뽑아 고침. `선박위치정보` 10건 확인 |
| 22 | data.go.kr 목록 | `선박자동식별장치`, `AIS`, `항적`, `선박 통항`, `해상교통`, `VTS`, `선박 궤적`, `V-PASS`, 각 1·2쪽 | 15138446 발견. `V-PASS`는 무관 결과, `선박 궤적` 0건 |
| 23 | 웹 검색 | `DEBS 2018 Grand Challenge AIS dataset ...` | MarineTraffic 페이지, Piraeus. 지브롤터 없음 |
| 24 | 웹 검색 | `AIS 선박 항적 데이터 경진대회 데이콘 ...` | 논문뿐. 대회 없음 |
| 25 | 웹 검색 | `Registry of Open Data on AWS AIS ...` | AIS 항목 없음. 레지스트리 자체를 직접 뒤지지는 않음 |
| 26 | 웹 검색 | `UN Global Platform AIS data access ...` | UN 발표 자료 요약. 공식 통계 조건 |
| 27 | 웹 검색 | `船舶 AIS 轨迹 数据集 公开 下载 ...` | 핀란드, Piraeus, IEEE. 중국 세트 없음 |
| 28 | 웹 검색 | `Hadjipieris Dimitriou Arandjelovic ...` | arXiv 2505.12046 발견 |
| 29 | 웹 검색 | `"Do Better Trajectory Predictions Make Safer Ships" ...` | 논문 없음 |
| 30 | 웹 검색 | `Lantau Strait AIS ship encounter ... Qi Liu` | 논문 없음 |
| 31 | 웹 검색 | `AIS Class A reporting interval table ...` | ITU 판본별 표 요약 |

### 열지 못했거나 내용이 없던 곳

| 대상 | 상태 | 처리 |
|---|---|---|
| figshare 랜딩 | 202, 본문 없음 | API로 대체 |
| MDPI 1424-8220/25/22/6845 | 403 | arXiv판으로 대체 |
| navcen.uscg.gov AIS 페이지 | 403 | 중단 |
| itu.int M.1371-5 PDF | curl은 245바이트 응답, WebFetch는 404 | 중단. 검색 요약만 남김 |
| hub.marinecadastre.gov | 제목만 읽힘 | 2024 목록으로 대체 |
| NOAA 2025 목록 | 404 | 중단 |
| scidb.cn 상세 페이지 | 제목만 읽힘 | DataCite 메타데이터로 대체 |
| gdi.bsh.de 폴더 | 403 | 메타데이터 주소만 사용 |
| web.ais.dk | 인증서 오류 | 우회하지 않음 |
| doi.org의 Zenodo 경유 curl | 403 | `records` 주소와 API로 대체 |
| Zenodo 18885545 등 짧은 기록 | 설명이 한두 문장 | 필드는 확인 못함으로 둠 |
| 노션 페이지 | DOM에 본문 없음 | 화면 캡처로 데이터 절만 읽음 |
| IEEE DataPort Jakarta·Batam | 구독 필요 | 페이지 설명까지만 읽음 |

### 어디서 멈췄나

- 10개 후보는 공개 문서로 알 수 있는 데까지 보고 멈췄다. C1의 창 길이와 간격, C8의 열과 간격, C3의 건수는 파일을 열어야 한다.
- BSH 로그 형식은 제3자 코드로만 봤다. 파일 1개의 헤더만 확인했고 본문은 받지 않았다.
- 완전성 다섯 방향은 한 차례씩 훑었다. Zenodo는 질의별 상위 25건, DataCite는 첫 100건, data.go.kr은 키워드별 2쪽까지만 봤다. 뒤쪽에 후보가 더 있을 수 있다. 특히 DataCite 결과는 끝까지 넘기지 않았다.
- 재검증하지 않은 후보: A6, A7, A8, A9, CommonOcean, aisstream, K2~K6, G2~G6. 노트의 값을 그대로 믿으라는 뜻이 아니다.
- 시도하지 않은 곳: Source Coop과 AWS 레지스트리 직접 조회, 뉴질랜드·캐나다·미국 포털 웹 화면, 중국 해사국과 국가 해양 데이터 센터, 일본 data.go.jp, DataCite 첫 100건 뒤쪽, N14 ScienceDB 내용, figshare 33173081.
