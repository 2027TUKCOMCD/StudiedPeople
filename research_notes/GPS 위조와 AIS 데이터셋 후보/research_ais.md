# 연구용 AIS 궤적 데이터셋 조사 (research_ais)

접근일: 2026-11-02. 표기 규칙: `확인됨`은 1차 출처를 직접 연 경우이며 출처 링크를 붙였다. `확인 못함`은 열어 봤지만 적혀 있지 않거나 열지 못한 경우다. `추정`은 내 판단이다. 데이터 파일은 내려받거나 열지 않았으므로, 파일 안에서만 알 수 있는 항목은 모두 `확인 못함`이다.

겹침 점검: 노션 기준 문서(팀 내부 문서)의 데이터 표를 직접 읽어 대조했다. 아래 후보는 표와 겹치지 않는다. 다만 일부 전처리 세트는 표에 있는 DMA·NOAA나, 작업 지시의 제외 목록에 있는 Piraeus·Kystverket를 원천으로 쓰며, 해당 후보에 그 사실을 적었다.

## 1. Zenodo·figshare·Mendeley Data·Kaggle·GitHub에 어떤 정제 데이터셋이 있는가

### Takeaway

새 후보는 넓게 있다. 다만 **"실측 AIS, 정면·횡단 라벨, 800 s 이상 연속, 시간 간격 확인"을 모두 만족한다고 확인된 세트는 없다.** 가장 가까운 것은 정면·횡단 라벨이 있는 실측 세트 하나(란타우, §5 A1)인데 시간 간격과 창 길이를 확인하지 못했다. 나머지 실측 세트는 라벨이 없어 조우를 직접 뽑아야 한다.

### Cited Findings

해역별로 정리했다. 항목별 세부 내용은 §5에 있다.

- **브레스트·우샹**: HIDMISR 통합 세트([Zenodo](https://zenodo.org/records/1167595))와 Ushant 세트([figshare API](https://api.figshare.com/v2/articles/8966273))가 있다. 파생물로 항적 요약([Zenodo](https://zenodo.org/record/2563256)), 항로·짧은 궤적([Zenodo](https://zenodo.org/record/6402160)), 복합 사건([Zenodo](https://zenodo.org/records/2557290))이 있다.
- **영불해협**: MMDEC(AIS와 Sentinel-1 SAR)가 2025년에 공개됐다([Zenodo](https://zenodo.org/records/17491518)).
- **에게해**: Piraeus 외에 AegeaNET Syros가 있다([Zenodo](https://zenodo.org/records/18926663)).
- **발트해**: 핀란드 해역 세트([Zenodo](https://zenodo.org/records/8112336)), Hakola 세트([IEEE DataPort](https://ieee-dataport.org/open-access/vessel-tracking-ais-vessel-metadata-and-dirway-datasets), 로그인 필요)가 있다.
- **중국권**: 정제된 항만 AIS 공개 세트는 찾지 못했다. 찾은 것은 란타우([figshare API](https://api.figshare.com/v2/articles/29412875)), 우한 양쯔강 구간 영상·AIS([FVessel](https://github.com/gy65896/FVessel)), 동중국해 어선 궤적([Kaggle](https://www.kaggle.com/datasets/yccwcc/aisdata))뿐이다.
- **항만**: 안트베르펜([Mendeley](https://data.mendeley.com/datasets/smb56stcdx/1)), 부산을 포함한 11개 항만([Mendeley](https://data.mendeley.com/datasets/r37vwd493d/1))이 있다.
- **노르웨이 연안**: 올레순 세트가 있다([Zenodo](https://zenodo.org/records/8064564)).
- **궤적 예측 논문의 전처리 세트**: EnvShip([Hugging Face](https://huggingface.co/datasets/mark000071/envship_v2_datasets)), NaviAIS 샘플([Hugging Face](https://huggingface.co/datasets/Guiyuanal/NaviAIS)), Maritime-Monitoring([GitHub](https://github.com/eyesofworld/Maritime-Monitoring)), TrAISformer ct_dma([GitHub](https://github.com/CIA-Oceanix/TrAISformer))가 있다.
- **Nature Scientific Data**: 데이터 기술 논문을 찾지 못했다(검색 범위 한정). 찾은 데이터 기술 논문은 대부분 Data in Brief에 실렸다([HIDMISR](https://www.vliz.be/imisdocs/publications/338850.pdf), [MMDEC](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)).
- **한국 해역**: 부산을 포함한 11개 항만 세트가 유일하게 찾은 공개 후보다([Mendeley](https://data.mendeley.com/datasets/r37vwd493d/1)). 2023년 10월 한 달, MMSI 익명화 세트다.

### Inferences

- 추정: 공개 세트를 고를 때 해역보다 시간 간격이 먼저 걸러진다. 실행 한 번이 540~800 s라서 10분 이상 간격의 세트는 실행 안에 점이 거의 들어가지 않는다(§2).
- 추정: 2025~2026년에 공개된 세트(MMDEC, Antwerp, EnvShip, 핀란드 논문)가 많아서, 2022년 이전 목록에 기대면 좋은 후보를 놓친다.

### Gaps

- 각 저장소의 자체 검색창은 쓰지 않았고 도메인을 제한한 웹 검색으로 찾았다. 저장소에 있지만 이번 검색에 잡히지 않은 세트가 있을 수 있다.
- 중국 항만(톈진, 닝보·저우산, 상하이)의 공개 궤적 세트는 찾지 못했다. 없다는 뜻이 아니라 검색 범위에서 못 찾았다는 뜻이다.

## 2. 어떤 것이 원본 갱신 간격을 유지하고 어떤 것이 재표본했으며, COG와 heading은 남아 있는가

### Takeaway

COG와 heading이 **둘 다 있다고 확인된** 실측 세트는 란타우, MMDEC, HIDMISR, Antwerp, 핀란드, 올레순, Hakola, FVessel, Maritime-Monitoring이다. 이 중 **원본 그대로임이 문서에 명시된 것은 HIDMISR뿐이고**, 올레순은 불규칙 표본이라고 적혀 있다. 재표본이 명시된 것은 EnvShip(20 s)이다. OMTAD는 60분 이상 간격이고 heading이 없어 타선 구동에 맞지 않는다.

### Cited Findings

| 후보 | 원본 주기 | 처리 후 간격 | COG | heading |
|---|---|---|---|---|
| HIDMISR | 확인됨: 오류 제거 외에는 수신 그대로이고 중복도 남김, 고정 주기 없음([논문 14쪽](https://www.vliz.be/imisdocs/publications/338850.pdf)) | 없음 | 확인됨 | 확인됨(true heading) |
| 올레순 | 확인됨: 불규칙 표본([Zenodo](https://zenodo.org/records/8064564)) | 없음 | 확인됨 | 확인됨 |
| Ushant | 확인됨: 점 사이 5초~15시간, 95%가 3분 미만([figshare API](https://api.figshare.com/v2/articles/8966273)) | 재표본 언급 없음 | 확인 못함 | 확인 못함 |
| MMDEC | 추정: 메시지 단위. 지리·시간 필터만 설명([논문 6쪽](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)) | 재표본 언급 없음(1~8쪽만 읽음) | 확인됨 | 확인됨 |
| 핀란드 | 추정: MQTT 수신 스트림. 간격 미기재([Zenodo](https://zenodo.org/records/8112336), [논문](https://arxiv.org/html/2609.12938)) | 재표본 언급 없음 | 확인됨 | 확인됨 |
| Antwerp | 확인 못함 | 메시지 546만 건을 95.7만 건으로 줄임, 기준 확인 못함([Mendeley](https://data.mendeley.com/datasets/smb56stcdx/1)) | 확인됨 | 확인됨 |
| 란타우 | 확인 못함 | 전처리됨, 간격 확인 못함([figshare API](https://api.figshare.com/v2/articles/29412875)) | 확인됨 | 확인됨 |
| EnvShip | 확인 못함(원천 세트별로 다를 것으로 추정) | 확인됨: 20 s([Hugging Face](https://huggingface.co/datasets/mark000071/envship_v2_datasets)) | 파생 열에만 언급 | 확인 못함 |
| Syros | 확인 못함 | 오류 메시지 제거만 확인([Zenodo](https://zenodo.org/records/18926663)) | 확인 못함 | AIS 일반 설명에만 등장 |
| Hakola | 확인 못함 | 확인 못함 | 확인됨(course) | 확인됨([DataPort](https://ieee-dataport.org/open-access/vessel-tracking-ais-vessel-metadata-and-dirway-datasets)) |
| FVessel | 확인 못함: CSV는 10분 안의 최신값만 유지([GitHub](https://github.com/gy65896/FVessel)) | 확인 못함 | 확인됨(Course) | 확인됨 |
| Maritime-Monitoring | 추정: 미리보기에서 1~2분 불규칙([Hugging Face](https://huggingface.co/datasets/gigigi7/AIS_Dataset)) | 확인 못함 | 확인됨 | 확인됨 |
| OMTAD | 확인됨: 원천(AMSA)이 60분 이상 간격으로 솎아 냄([논문 982쪽](https://mssanz.org.au/modsim2021/papers/M9/masek.pdf)) | 확인됨: 1.5시간 넘는 틈은 선형 보간 | 확인됨 | 없음. 필드표에 없음(확인됨) |
| ct_dma | 확인 못함 | README에 간격 없음. 10분이라는 값은 검색 요약에서만 봄 | 확인됨 | 없음. README 필드 목록에 없음([GitHub](https://github.com/CIA-Oceanix/TrAISformer)) |
| Mao 200척 | 확인됨: MarineCadastre 2009년 2월 자료 | 확인됨: 1분 초과 틈을 선형 보간([논문](https://arxiv.org/pdf/1607.03306v2)) | 확인됨 | 없음. 파일 필드에 없음 |

### Inferences

- 추정(단순 계산): 자선 6 m/s 기준으로 시간 간격이 곧 위치 공백이다. 재생할 때는 전부 1 s로 보간해야 한다.

| 간격 | 6 m/s 이동 거리 | 540~800 s 실행에 들어가는 점 |
|---|---|---|
| 20 s | 120 m | 27~40개 |
| 1분 | 360 m | 9~13개 |
| 3분 | 1,080 m | 3~4개 |
| 10분 | 3,600 m | 0~2개 |
| 60분 | 21,600 m | 0~1개 |

- 추정: 10분과 60분 간격 세트는 CPA 규모의 움직임을 담지 못해 조우 재현에 맞지 않는다.
- 추정: 프로토타입이 AIS 속도와 COG 문제를 겪었으므로 세트별 단위와 결측값을 먼저 봐야 한다. 문서에 적힌 규약이 세트마다 다르다.
  - 핀란드: SOG 0.1노트 단위(1023 미상), COG 0.1도 단위(3600 미상), heading 511 미상, 경위도 1/10000분 단위로 설명됨([Zenodo](https://zenodo.org/records/8112336)). 파일에 실제로 그 단위로 저장됐는지는 확인 못함.
  - Hakola: speed가 m/s([DataPort](https://ieee-dataport.org/open-access/vessel-tracking-ais-vessel-metadata-and-dirway-datasets)).
  - HIDMISR, MMDEC, OMTAD: SOG가 노트.
  - MMDEC: 논문 Table 2가 COG 결측값도 511로 적는다([논문 7쪽](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)). 핀란드 설명(COG 3600)과 달라서 파일에서 확인해야 한다.

### Gaps

- 란타우, Antwerp, Syros, 핀란드, Hakola의 실제 표본 간격은 문서에 없다. 파일을 열어 점 사이 시간 분포를 재야 한다.
- MMDEC는 논문 앞 8쪽만 읽었고, README.pdf는 열지 못했다. 재표본 여부를 단정할 수 없다.

## 3. 영상·레이더 등 다른 센서와 묶이면서 선박별 항적도 주는 것은 무엇인가

### Takeaway

공개 세트 중 **다른 센서와 묶이면서 선박별 항적까지 구성할 수 있다고 볼 근거가 가장 충실한 것은 MMDEC(위성 SAR)다.** FVessel은 영상과 AIS가 묶여 있지만 강 구간의 짧은 영상 단위다. 레이더와 AIS를 묶은 DLR 세트는 접근이 제한되고 1차 출처를 열지 못했다. 레이더는 프로젝트 범위 밖이므로 이 묶음은 보조 정보로만 본다.

### Cited Findings

- **MMDEC**: Sentinel-1 SAR 230개 산출물, AI 선박 탐지 결과, AIS 위치 메시지를 함께 제공한다. AIS 위치 메시지에 SAR 조각 폴더·조각 이름이 연결돼 있다([논문 5~7쪽](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)). 탐지 결과는 모델 출력이며 검증된 정답이 아니라고 논문이 밝힌다.
- **FVessel**: 영상 26개(총 18,540 s, 영상당 2분 40초~24분 05초)와 AIS CSV를 묶었다. 영상 정답은 1초 단위로 처리됐다([GitHub](https://github.com/gy65896/FVessel)).
- **Harmaja**: VTT가 공개한 영상 약 750개에 AIS와 날씨를 함께 기록했으나, AIS 세부 설명이 없고 로그인이 필요하다([research.fi](https://research.fi/en/results/dataset/71932a21-a194-4b47-8521-ddfca93c3f1b)).
- **DLR 레이더**: 1차 출처를 열지 못했다. 검색 요약으로만 봤으며 §5 C표에 적었다.
- 영상·AIS 묶음 중 해양 레이더까지 함께 주는 공개 세트는 찾지 못했다(검색 범위 한정).

### Inferences

- 추정: 프로젝트는 AIS를 타선 구동에만 쓰므로 SAR나 영상은 필요 없다. MMDEC를 고르더라도 AIS 파일 두 개(POS 450.9 MB, SPEC 210.0 MB)만 쓰면 되고, 10.5 GB SAR 조각은 받을 이유가 없다.

### Gaps

- FVessel의 AIS CSV가 어떤 시간 단위로 쌓이는지 문서만으로는 분명하지 않다. 파일 이름은 초 단위인데 설명은 10분 안의 최신값이다.
- Harmaja의 AIS 필드와 간격은 로그인 없이는 확인할 수 없다.

## 4. 짧은 시간창 안에서 선박이 만날 만큼 교통 밀도가 충분한 것은 무엇인가

### Takeaway

**조우가 있다고 확인된 실측 세트는 란타우 하나다**(정면 310, 횡단 279, 추월 269). 나머지는 모두 라벨이 없고, 밀도 근거를 보고 뽑을 수 있다고 추정할 뿐이다.

### Cited Findings

- **란타우**: 조우 궤적 858개, 두 선박의 기록이 동기화돼 있고 CPA 기준으로 잘려 있다([figshare API](https://api.figshare.com/v2/articles/29412875)).
- **MMDEC**: 3개월에 위치 메시지 19,014,229건, MMSI 25,130개. 논문이 세계에서 가장 붐비는 해역의 하나로 설명한다. 다만 상태 메시지 기준 선박의 59.4%가 레저·요트다([논문 1, 6, 8쪽](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)).
- **Antwerp**: 약 25일에 선박 2,377척, 항차 5,488회, 이동 부분 궤적 36,748개가 항만 범위 안에 있다([Mendeley](https://data.mendeley.com/datasets/smb56stcdx/1)).
- **Ushant**: 6개월에 궤적 18,603개, 교통량이 매우 많은 통항 분리 수역이며 두 항로로 구성된다([figshare API](https://api.figshare.com/v2/articles/8966273)).
- **HIDMISR**: 수신국이 브레스트 정박지의 병목을 직접 보고 입출항과 Ushant 통항 분리 수역 통과 교통을 받는다. 다만 선박 위치의 70.5%가 안테나 10 km 안에 있다([논문 14쪽](https://www.vliz.be/imisdocs/publications/338850.pdf)). 같은 해역의 복합 사건 세트는 약 5,000척을 다룬다([Zenodo](https://zenodo.org/records/2557290)).
- **핀란드**: 20개월에 고유 MMSI 약 8,090개(논문 표의 비율로 역산한 값이며 추정). 논문은 계절별 히트맵만 주고 밀도 지표는 없다([논문](https://arxiv.org/html/2609.12938)).
- **OMTAD**: 3년에 19,124개 항적이지만, 동쪽 해안보다 교통이 적어서 고른 해역이라고 논문이 밝힌다([논문 983쪽](https://mssanz.org.au/modsim2021/papers/M9/masek.pdf)).
- **합성 대조군**: 정면·횡단 2종·추월을 라벨한 2,400개 2선 조우 세트가 있으나, 실제 교통이 아니라 합성이다([Mendeley](https://data.mendeley.com/datasets/zbn3b9ppn2/1)).

### Inferences

- 추정: 통항 분리 수역은 반대 방향 교통을 분리하므로([HIDMISR 논문 14쪽 각주](https://www.vliz.be/imisdocs/publications/338850.pdf)), 우샹이나 영불해협 항로 안에서는 **횡단은 많아도 정면은 적을 수 있다.** 확정 시나리오가 정면·횡단이므로, 항만(Antwerp, 란타우)처럼 양방향이 섞인 수역이 정면 표본에 유리할 수 있다.
- 추정: 메시지 수나 선박 수는 면적이 달라 조우 수를 말해 주지 않는다. 비교하려면 후보마다 같은 기준으로 재야 한다. 예를 들어 800 s 창에 두 배가 동시에 있고, 재표본 뒤 CPA가 일정 거리 안이며, 침로 차이로 정면·횡단을 나누는 절차다.

### Gaps

- 어떤 세트에서도 "800 s 창당 조우 수"는 공개돼 있지 않다.
- 란타우의 창 길이를 모른다. 800 s보다 짧으면 현재처럼 실행 뒤쪽에서 타선이 사라진다.

## 5. 후보별 기록

항목 순서: 링크, 제공자, 항적·식별자, 필드, 간격, 정면·횡단, 해역, 기간, 형식·크기, 라이선스, 접근, 활용. 등급은 검토 순서를 뜻할 뿐 최종 선택이 아니다.

### Takeaway

후보 36건을 기록했다. A는 먼저 볼 실측 후보 9건, B는 조건부 또는 보조 후보 10건, C는 맞지 않거나 공개를 확인하지 못한 17건이다. 파일을 열지 않았으므로 어느 후보도 프로젝트 적합성이 확정된 것은 아니다.

### Cited Findings

#### A. 실측이고 COG·heading 또는 조우 정보가 있어 먼저 볼 후보

**A1. AIS Trajectory Dataset for Ship Encounters in Congested Waters (란타우)**

- 링크: [figshare](https://figshare.com/articles/dataset/AIS_Trajectory_Dataset_for_Ship_Encounters_in_Congested_Waters/29412875)(이 페이지는 403이어서 [공개 API 메타데이터](https://api.figshare.com/v2/articles/29412875)로 읽음), DOI 10.6084/m9.figshare.29412875.v1
- 제공자: 확인됨, Qi Liu(개인 저자). 소속 확인 못함. 메타데이터에 관련 논문 표시 없음
- 항적·식별자: 확인됨, 두 선박의 시각 기록이 동기화된 조우 궤적. 선박 식별자와 마스킹은 확인 못함
- 필드: 확인됨, 위치·SOG·COG·heading
- 간격: 원본·처리 후 모두 확인 못함. 전처리와 CPA 기준 분할만 확인됨
- 정면·횡단: **라벨 확인됨.** 정면 310, 횡단 279, 추월 269(합 858)
- 해역: 확인됨, 홍콩 란타우 해협 / 기간: 확인됨, 2018년 8월
- 형식·크기: 확인됨, train.rar 23,217,053바이트. 내부 형식 확인 못함
- 라이선스: 확인됨, CC BY 4.0 / 접근: 메타데이터상 공개. 2025-06-26 공개
- 활용: 정면·횡단 타선 항적을 그대로 재생할 첫 후보다. 추정: CPA 기준 정렬이라 위조 시작 시점을 CPA 기준으로 잡기 쉽다. 먼저 창 길이가 800 s 이상인지, 시간 간격이 얼마인지 봐야 한다. 파일이 train뿐이라 검증·시험 분할이 빠졌을 가능성도 있다(추정).

**A2. MMDEC (Multimodal Maritime Dataset on the English Channel)**

- 링크: [Zenodo](https://zenodo.org/records/17491518), [Data in Brief 65 (2026) 112629](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)
- 제공자: 확인됨, Averty·Nasios·Ray·Piliouras(프랑스 해군사관학교 연구소, Nodalpoint Systems), MUSIT 과제
- 항적·식별자: 확인됨, Mmsi와 Date 필드. 마스킹은 언급 없음(확인 못함). 추정: 메시지 파일이라 MMSI와 시각으로 정렬해 항적을 만들어야 한다
- 필드: 확인됨, 위도·경도·SOG·COG·TrueHeading·RateOfTurn·NavigationStatus·PositionAccuracy·수신 종류(지상/위성)
- 간격: 확인 못함. 재표본 언급 없음(논문 1~8쪽), 원본 유지는 추정
- 정면·횡단: 라벨 없음. 추출 가능은 추정(교통 밀집, Fig. 3 밀도도, 통항 분리 수역 층 제공)
- 해역: 확인됨, 켈트해 서부·영불해협·북해 일부
- 기간: 2023-07-01~09-30([논문](https://tristanaverty.github.io/assets/pdf/averty2026mmdec.pdf)). [Zenodo](https://zenodo.org/records/17491518)는 10-01까지로 적어 불일치
- 형식·크기: 확인됨, Parquet. AIS_POS 450.9 MB, AIS_SPEC 210.0 MB, 전체 11.6 GB
- 라이선스: 확인됨, CC BY-NC-SA 4.0 / 접근: 확인됨, 공개
- 활용: 최신 고밀도 원본형 후보. 추정: 수심·통항 분리 수역 층은 나중에 실제 해도 기반 좌초 시나리오를 만들 때 참고할 수 있다.

**A3. HIDMISR (브레스트 통합 세트)**

- 링크: [Zenodo](https://zenodo.org/records/1167595), [Data in Brief 25 (2019) 104141 공개 사본](https://www.vliz.be/imisdocs/publications/338850.pdf)
- 제공자: 확인됨, Ray·Dréo·Camossi·Jousselme·Iphar(프랑스 해군사관학교 연구소, NATO CMRE)
- 항적·식별자: 확인됨, MMSI와 수신 시각 기반 시계열. 마스킹 언급 없음(확인 못함)
- 필드: 확인됨, 좌표·SOG·true heading·COG·회전율·항해 상태
- 간격: 확인됨, 고정 주기 없이 수신 그대로이고 중복 포함. 단일 지상 수신국
- 정면·횡단: 라벨 없음. 추출 가능은 추정(§4). 위치가 수신국 근처에 쏠림
- 해역: 확인됨, 켈트해·북대서양·영불해협·비스케이만(경도 -10~0, 위도 45~51) / 기간: 확인됨, 2015-10-01~2016-03-31
- 형식·크기: 확인됨, CSV와 Shapefile을 ZIP으로 제공, 전체 1.8 GB, AIS 약 201 MB. 동적 메시지 18,648,556건
- 수치 불일치: 논문 본문은 선택 메시지 19,152,196건, [synopses 페이지](https://zenodo.org/record/2563256)는 nari_dynamic.csv 19,035,630행으로 적는다. 정의 차이는 확인 못함. 논문 표의 시작 연도 2105는 오타로 보인다(추정)
- 라이선스: 확인됨, CC BY-NC-SA 4.0 / 접근: 확인됨, 공개
- 활용: 원본 유지가 문서로 확인된 유일한 세트. 중복과 오류를 직접 정제해야 한다.

**A4. Port of Antwerp AIS Vessel Trajectory Data**

- 링크: [Mendeley Data](https://data.mendeley.com/datasets/smb56stcdx/1), DOI 10.17632/smb56stcdx.1
- 제공자: 확인됨, Rotsides·Zaou·Dimitriou·Arandjelovic(키프로스 CMMI)
- 항적·식별자: 확인됨, 안정적인 가명 ID. 원 MMSI·선명 제거. 재식별 금지 조건 있음
- 필드: 확인됨, 위치·SOG·COG·reported true heading·항해 상태
- 간격: 고정 주기 미기재(확인 못함). 6시간 공백에서 항차를 나눔. 시험용 sparse 파일은 합성 공백 평균 6분
- 정면·횡단: 라벨 없음. 추출 가능은 추정(좁은 항만, §4)
- 해역: 확인됨, 안트베르펜 항만 / 기간: 확인됨, 2023-12-31~2024-01-24, 1월 4·6·7·8·11일은 관측이 거의 없음
- 형식·크기: 확인됨, CSV 3개(학습 884,044, 시험 전체 72,951, 시험 희소 15,189 관측). 바이트 크기 미기재
- 라이선스: 확인됨, CC BY 4.0 / 접근: 공개(2026-08-17 공개)
- 활용: 항만형 조우 후보. 추정: sparse/complete 쌍은 보간 방법 시험에 쓸 수 있다.

**A5. EnvShip / MARIS-Forecast**

- 링크: [Hugging Face](https://huggingface.co/datasets/mark000071/envship_v2_datasets), [arXiv 2606.15240](https://arxiv.org/abs/2606.15240)
- 제공자: 확인됨, Kun Ma 외. 소속 확인 못함. 원천은 DMA·NOAA·Piraeus·Kystverket(기존 후보의 파생물)
- 항적·식별자: 표본 단위 궤적. 확인됨, 국지 좌표 x, y 열. MMSI 유지 여부 확인 못함
- 필드: 위치만 확인됨. COG는 파생 열에 언급. SOG·heading 확인 못함
- 간격: 확인됨, 20 s. Track A는 과거 10분+미래 10분, Track B는 30분+60분
- 정면·횡단: 라벨 없음. 추출 가능은 추정(표본마다 3 km 이웃 정보, 논문이 상호작용 많은 장면을 언급). 이웃의 전체 궤적이 있는지는 확인 못함
- 해역·기간: 확인됨, 덴마크 2025-09, 미국 2025-03, 그리스 2019, 노르웨이 2025-08~09
- 형식·크기: 확인됨, gzip CSV 49.1 GB, Track A 330,000 + Track B 106,857 표본
- 라이선스: 확인됨, 구성요소별 복합(DMA는 덴마크 PSI법, NOAA 공공, Piraeus CC BY 4.0, 노르웨이 NLOD 2.0, OSM은 ODbL) / 접근: 게이트 표시 없음
- 활용: 찾은 것 중 시간 조건에 가장 근접. 추정: Track A의 20분(1,200 s)이 실행 길이를 넘고 20 s 간격이라 보간 부담이 작다. 이웃 항적이 실제로 들어 있는지가 관건이다.

**A6. A Large-Scale AIS Dataset from Finnish Water**

- 링크: [Zenodo](https://zenodo.org/records/8112336), [arXiv 2609.12938](https://arxiv.org/abs/2609.12938)
- 제공자: 확인됨, Åbo Akademi University. 원천은 Digitraffic MQTT
- 항적·식별자: 확인됨, mmsi와 timestamp. 마스킹은 기록과 논문 모두 언급 없음(확인 못함)
- 필드: 확인됨, 위치·SOG·COG·heading·회전율·항해 상태·위치 정확도·RAIM
- 간격: 확인 못함. 원본 스트림은 추정
- 정면·횡단: 라벨 없음. 밀도 근거 약함(히트맵만)
- 해역: 확인됨, 핀란드 해역(호수·강 포함) / 기간: 확인됨, 2021-04~2022-12
- 형식·크기: 확인됨, 일별 CSV 쌍, AIS_Dataset.zip 43.6 GB
- 수치 불일치: 초록은 2억 2,900만 점, [Zenodo](https://zenodo.org/records/8112336)와 논문 3장은 2,293,129,345점
- 라이선스: 확인됨, CC BY 4.0 / 접근: 확인됨, 공개
- 활용: 필드가 가장 풍부하다. 추정: 단일 압축 파일이라 하루치만 받기 어렵고 초기 검토에는 무겁다. 문서가 위치 시각 필드의 의미를 단정하지 않으므로 파일로 확인해야 한다.

**A7. Ushant AIS dataset**

- 링크: [figshare](https://figshare.com/articles/dataset/Ushant_AIS_dataset/8966273)(403, [API](https://api.figshare.com/v2/articles/8966273)로 읽음), [GitHub 안내](https://github.com/rtavenar/ushant_ais)
- 제공자: 확인됨, Gloaguen·Chapel·Friguet·Tavenard·Hajduch·Vadaine. 원자료는 CLS 제공
- 항적·식별자: 확인됨, 궤적 단위(점 30개 초과만 유지). 식별자와 마스킹 확인 못함
- 필드: 확인 못함. API 설명과 README 어디에도 열 목록이 없음
- 간격: 확인됨, 5초~15시간, 95% 3분 미만. 재표본 언급 없음
- 정면·횡단: 라벨 없음. 고밀도로 추출 가능은 추정. 정면은 적을 수 있음(§4)
- 해역: 확인됨, 브르타뉴 앞 우샹 통항 분리 수역 / 기간: 확인됨, 6개월. 날짜 확인 못함
- 형식·크기: 확인됨, ushant_ais.zip 131,498,786바이트. 궤적 18,603개, 점 700만 개 초과
- 라이선스: 확인됨, CC BY 4.0(API). README에는 없음 / 접근: 메타데이터상 공개
- 활용: 가볍고 밀도가 높아 추출 시험용으로 좋다(추정). 절대 시각이 없으면 두 배를 동기화할 수 없으므로 시각 필드를 먼저 확인해야 한다.

**A8. AIS data (올레순)**

- 링크: [Zenodo](https://zenodo.org/records/8064564)
- 제공자: 확인됨, Luka Grgičević, Ottar Laurits Osen(NTNU 올레순)
- 항적·식별자: 확인됨, mmsi·imo·datetime. 마스킹 언급 없음(확인 못함)
- 필드: 확인됨, 위도·경도·sog·cog·true_heading·항해 상태·길이·메시지 번호
- 간격: 확인됨, 불규칙. 처리 없음. 여러 수신국의 **시계가 동기화되지 않았다고 명시**
- 정면·횡단: 라벨 없음. 밀도 판단 근거 없음
- 해역: 확인됨, 노르웨이 올레순 / 기간: 확인됨, 2020년
- 형식·크기: 확인됨, parquets.zip 259.3 MB
- 라이선스: 확인됨, CC BY 4.0 / 접근: 확인됨, 공개
- 활용: 추정: 시계 비동기는 1 s 단위 조우 재현에서 두 배의 상대 시각을 흐트러뜨릴 수 있다. 원자료 품질 문제를 시험하기에는 좋다.

**A9. AegeaNET Syros AIS Dataset**

- 링크: [Zenodo v4](https://zenodo.org/records/18926663). 이전판 [v3](https://zenodo.org/records/18267789), [v2](https://zenodo.org/records/17633792)
- 제공자: 확인됨, Troupiotis-Kapeliaris·Spiliopoulos·Zissis(에게 대학교)
- 항적·식별자: 확인됨, MMSI 마스킹. 방식과 선박별 일관성은 확인 못함
- 필드: 확인 못함. 페이지에 열 목록 없음, 설명 PDF는 열지 않음
- 간격: 확인 못함. 단일 수신국, 시각순 정렬은 확인됨
- 정면·횡단: 라벨 없음. 판단 근거 없음
- 해역: 확인됨, 시로스 수신 범위의 에게해 중부(키클라데스 대부분) / 기간: 확인됨, 2024년 7~9월
- 형식·크기: 확인됨, ais_syros_final.zip 170.9 MB, 설명 PDF 2.1 MB. v2는 23.5 MB로 크기가 크게 다름
- 라이선스: 확인됨, CC BY-NC-ND 4.0 / 접근: 확인됨, 공개
- 활용: 추정: 변경 금지(ND) 조건이라 재표본 결과를 공개 저장소에 올리는 데 제약이 있을 수 있다. 팀이 조건을 확인해야 한다.

#### B. 조건부 또는 보조 후보

**B1. FVessel (영상과 AIS)**

- 링크: [GitHub](https://github.com/gy65896/FVessel), [Hugging Face](https://huggingface.co/datasets/gy65896/FVessel)
- 제공자: 확인됨, Guo 외(IEEE TITS 2023)
- 항적·식별자: 확인됨, MMSI를 난수로 교체. 영상별로 분리
- 필드: 확인됨, Lon·Lat·Speed·Course·Heading·Type·Timestamp
- 간격: 확인 못함. CSV당 10분 안의 최신값만 유지. Class B 수신기
- 정면·횡단: 라벨 없음. 영상별 선박 수 표가 있으나 조우는 추정
- 해역: 확인됨, 양쯔강 우한 구간 / 기간: 파일명 예시 2022년, 전체 기간 확인 못함
- 형식·크기: 확인됨, 영상·CSV 66.5 GB
- 라이선스: 저장소는 MIT, 데이터 자체 라이선스는 Hugging Face에 없음 / 접근: v1.0은 Hugging Face 저장소와 Baidu·OneDrive 링크, v2.0은 기관 메일로 요청
- 활용: 강 구간이라 외해 시나리오와 달라 우선순위가 낮다(추정).

**B2. Composite Maritime Events**

- 링크: [Zenodo](https://zenodo.org/records/2557290)
- 내용: 확인됨, 브레스트 주변 약 5,000척, 6개월간 약 400만 복합 사건. 궤적이 아니라 사건 세트이며 원자료는 HIDMISR
- 필드·간격: 해당 없음. 정박·배회·선박 간 환적이 예로 나오지만 전체 목록과 근접 사건 포함 여부는 확인 못함
- 형식·크기: 확인됨, tar.gz 26.4 MB / 라이선스: CC BY-NC-SA 4.0 / 접근: 공개
- 활용: 추정: HIDMISR에서 두 배가 가까웠던 시간대를 찾는 색인으로 쓸 수 있으나 정면·횡단 구분은 없다.

**B3. 11개 항만 AIS**

- 링크: [Mendeley Data](https://data.mendeley.com/datasets/r37vwd493d/1)
- 제공자: 확인됨, Hadjipieris·Dimitriou·Arandjelovic. 원천은 AISStream.io
- 항적·식별자: 확인됨, MMSI 익명화. 필드·간격·COG·heading은 페이지에 없음(확인 못함)
- 해역: 확인됨, 싱가포르·부산·안트베르펜·로스앤젤레스·사우샘프턴·오클랜드·리보르노·케이프타운·그단스크·리마솔·알헤시라스 / 기간: 확인됨, 2023-10-01~31
- 형식·크기: 확인 못함 / 라이선스: 확인됨, CC BY 4.0 / 접근: 공개로 보이나 파일 목록을 확인 못함
- 정면·횡단: 라벨 없음. 항만 밀도로 추출 가능은 추정
- 활용: 부산 항만이 들어 있는 유일한 공개 후보.

**B4. Maritime-Monitoring AIS_Dataset**

- 링크: [GitHub](https://github.com/eyesofworld/Maritime-Monitoring), [Hugging Face 복제본](https://huggingface.co/datasets/gigigi7/AIS_Dataset), [논문](https://arxiv.org/abs/2505.07374). 원본 [eyesofworld 페이지](https://huggingface.co/datasets/eyesofworld/AIS_Dataset)는 열지 않음
- 제공자: 확인됨, Xie·Tu·Fu·Yuan·Han(IJCNN 2025). 원천은 Marine Cadastre(기존 후보의 파생물)
- 항적·식별자: 확인됨, MMSI·TrackID. 마스킹 없어 보임(추정)
- 필드: 확인됨, LAT·LON·SOG·COG·Heading·VesselType·Status
- 간격: 확인 못함. 미리보기에서 대체로 1~2분 불규칙(추정)
- 정면·횡단: 라벨 없음
- 해역·기간: 확인 못함. 미리보기는 2021-04-08, 멕시코만 부근
- 형식·크기: 복제본 7.34 GB / 약 6.4억 메시지. 선박 수는 README·카드 19,185척, 검색에 보인 논문 문장 19,016척으로 불일치
- 라이선스: 복제본 카드에 Apache-2.0, 원저장소 README에는 없음 / 접근: 공개
- 활용: 이미 TrackID로 잘려 있어 NOAA 원자료보다 다루기 쉽다(추정). 복제본 라이선스를 그대로 믿기는 어렵다.

**B5. NaviAIS**

- 링크: [Hugging Face](https://huggingface.co/datasets/Guiyuanal/NaviAIS), [파일 목록](https://huggingface.co/datasets/Guiyuanal/NaviAIS/tree/main), [논문 PDF](https://arxiv.org/pdf/2607.18887)
- 제공자: 확인됨, Gui 외(동북대). 원천은 USCG AIS Vessel Tracks(기존 후보의 파생물)
- 내용: 확인됨, 2024년 1월의 다선 장면 6,000개(학습 4,000, 검증 1,000, 시험 1,000), 국지 좌표, 물·육지 마스크, 항로 벡터. 시간 창 길이와 간격은 확인 못함
- **공개 상태: 논문은 데이터가 공개됐다고 하지만, 저장소에는 `NaviAIS_example.zip` 384 kB와 33바이트 README만 있다.** 코드 저장소는 논문 채택 뒤 공개한다고 적는다([NaviLane](https://github.com/guiyuanal/NaviLane))
- 라이선스: 확인됨, CC BY-NC 4.0 / 접근: 공개
- 주의: 예제 파일에 pickle이 들어 있다고 표시된다. 실행하지 않았다. 팀이 열 때도 신뢰할 수 없는 코드로 다뤄야 한다.
- 활용: 추정: 정식 공개되면 육지 정보가 있어 좌초 평가와 맞을 수 있다.

**B6. Hakola 발트해 세트**

- 링크: [IEEE DataPort](https://ieee-dataport.org/open-access/vessel-tracking-ais-vessel-metadata-and-dirway-datasets), DOI 10.21227/j3b5-es69
- 제공자: 확인됨, Ville Hakola(Solita)
- 항적·식별자: 확인됨, MMSI 기준 정렬 / 필드: 확인됨, lat·lon·speed(m/s)·course·heading·회전율·제원
- 간격: 확인 못함 / 정면·횡단: 라벨 없음
- 해역: 확인됨, 발트해 / 기간: 확인됨, 2017~2019, 모든 달을 포함하지는 않음
- 형식·크기: 확인됨, zip 275.13 MB / 라이선스: 확인 못함
- 접근: **로그인 필요.** 페이지는 오픈 액세스, 무료 계정, 구독 문구를 함께 적고 있어 조건이 모호하다
- 활용: 로그인 조건 때문에 열지 않았다. speed 단위가 다른 세트와 달라 주의가 필요하다.

**B7. CC-DRI 합성 조우 벤치마크**

- 링크: [Mendeley Data](https://data.mendeley.com/datasets/zbn3b9ppn2/1)
- 내용: 확인됨, **합성**. 2선 조우 2,400개, 1분 간격 AIS 형식 메시지 148,800건, 정면·횡단(좌우)·추월 라벨, 실제 선박 정보 없음
- 라이선스: 확인됨, CC BY 4.0 / 접근: 공개, 2026-06-01 공개
- 주의: 코드와 모델 파일(`.pt`)이 포함돼 있다. 실행하지 않았다
- 활용: 추정: 실측이 아니므로 타선 움직임 근거가 되지는 않지만 조우 시나리오 정의를 비교하는 참고가 된다.

**B8. Caribbean 항만 기항·궤적**

- 링크: [Zenodo](https://zenodo.org/records/10380638)
- 내용: 확인됨, 2019년 카리브해 전역, 의미 궤적 trajectories.csv 포함, 전체 139.7 MB. 궤적 필드·간격·식별자 확인 못함
- 라이선스: CC BY-NC-SA 4.0, UN 파일 3개는 페이지 안에서 표기가 엇갈림 / 접근: 공개
- 활용: 항구 사이 경로 분석 세트로 보이며 조우 재현에는 맞지 않을 것 같다(추정).

**B9. AIS data (Cao Shengshi, figshare)**

- 링크: [figshare API](https://api.figshare.com/v2/articles/21265326)
- 내용: 확인됨, 내륙 수로 선박 경로 계획 논문에 쓴 AIS. CSV 114개 1,442,713,628바이트. 해역·기간·필드 확인 못함. 같은 파일명이 두 벌 있다
- 라이선스: 확인됨, CC BY 4.0 / 접근: 메타데이터상 공개

**B10. 동중국해 어선 궤적 (Kaggle)**

- 링크: [Kaggle](https://www.kaggle.com/datasets/yccwcc/aisdata)
- 내용: 확인됨, 비식별 처리한 어선 ID·위경도·속도·방향·시간·어구 종류, 파일 4,034개, 5년 전 갱신. "방향"이 COG인지 heading인지 확인 못함. 간격·기간·원 출처 확인 못함
- 라이선스: 확인됨, CC BY 4.0 / 접근: 내려받기에 Kaggle 로그인 필요 여부 확인 못함
- 활용: 어선 위주라 상선 조우 재현과는 다르다(추정).

#### C. 현재 조건에 맞지 않거나 공개를 확인하지 못한 것

| 후보 | 왜 맞지 않나 | 근거 |
|---|---|---|
| OMTAD | 간격 60분 이상에 보간, heading 없음, 호주 서해안 19,124항적(2018~2020), 익명 ID. 원천 CC BY-NC 3.0 호주 | [논문](https://mssanz.org.au/modsim2021/papers/M9/masek.pdf), [GitHub](https://github.com/EdithCowan/OMTAD) |
| TrAISformer ct_dma | DMA 파생. lat·lon·sog·cog·시각·mmsi뿐이고 heading 없음. 간격은 README에 없고 10분은 검색 요약에서만 봄 | [GitHub](https://github.com/CIA-Oceanix/TrAISformer) |
| Mao 외 200척 | 2009년 2월 MarineCadastre 파생, 궤적 200개·403,599행, heading 없음. 논문은 UCI에 올리겠다고 했으나 공개 위치를 찾지 못함 | [논문](https://arxiv.org/pdf/1607.03306v2) |
| Brest 항적 요약 | 궤적 압축 산출물, 2.0 GB, CC BY 4.0. SOG·COG·heading 언급 없음 | [Zenodo](https://zenodo.org/record/2563256) |
| Brest 항로·궤적 조각 | 항로 17개, 연속 접촉 5개짜리 조각뿐, 367 kB, CC BY 4.0 | [Zenodo](https://zenodo.org/record/6402160) |
| GFW 학습 데이터 | 어업 탐지 라벨용 익명 AIS, numpy, CC BY 4.0. 필드·간격 미기재 | [GitHub](https://github.com/GlobalFishingWatch/training-data), [GFW](https://globalfishingwatch.org/?p=7795) |
| Kattegat AIS (Kaggle) | 표시된 10개 열에 **위경도와 시각이 없음**(mmsi, sog, cog, heading 등). 설명에는 있다고 적혀 있음. 2022년 자료인데 5년 전 갱신으로 표시. 라이선스는 설명 참조 | [Kaggle](https://www.kaggle.com/datasets/eminserkanerdonmez/ais-dataset) |
| CVAE-TrAISformer | 원천·해역·필드 전부 미기재, CC BY 4.0 | [Mendeley](https://data.mendeley.com/datasets/h2d4bvsvym/1) |
| AgentFormer 묶음 | 842 kB, 설명이 제목 반복뿐, 원천·해역 미기재 | [Zenodo](https://zenodo.org/records/15844657) |
| Statsat 2020 | 파일 제한, 비공개 명시 | [Zenodo](https://zenodo.org/records/7415840) |
| Harmaja | 로그인 필요, AIS 세부 미기재, CC BY 4.0 | [research.fi](https://research.fi/en/results/dataset/71932a21-a194-4b47-8521-ddfca93c3f1b) |
| DLR 레이더 세트 | 1차 출처 전부 열람 실패. 검색 요약 기준으로 신청제이고 EU·NATO 회원국 대상, 그 외 국가는 개별 심사. 레이더는 범위 밖 | [DLR](https://www.dlr.de/en/kn/about-us/departments/nautical-systems/real-world-marine-radar-datasets-for-target-tracking), [MDPI](https://www.mdpi.com/1424-8220/21/14/4641)(둘 다 못 염) |
| 싱가포르 해협 논문 | 코드 링크만 있고 데이터 공개 언급 없음 | [arXiv](https://arxiv.org/abs/2603.28067) |
| HARBOR | SAR 단일 영상 파이프라인, AIS는 내부 보정용, 데이터 링크 없음 | [arXiv](https://arxiv.org/abs/2606.14006) |
| MarineTraffic 2015 | 페이지 403. 핀란드 논문 표에는 요청제로 적힘. 지중해 2015년 4월이라는 내용은 검색 요약뿐 | [핀란드 논문](https://arxiv.org/html/2609.12938) |
| 북해 VLIZ 세트 | 검색 요약상 항적이 아니라 월별 히트맵. 논문 본문은 못 염 | [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10663730/)(못 염) |
| Fishing Trajectories (Kaggle) | 페이지를 읽지 못함. 128개 궤적·CC0는 검색 요약뿐 | [Kaggle](https://www.kaggle.com/datasets/thedevastator/detailed-labelled-fishing-trajectories-from-ais)(못 염) |

죽은 링크: 삭제가 확인된 링크는 없다. 위 표의 "못 염"은 우리 쪽 접근이 거부되거나 오류가 난 경우이며 사라졌다는 뜻이 아니다. 유일하게 약속과 실제가 다른 사례는 Mao 세트(UCI 업로드)와 NaviAIS(전체 공개)다.

### Inferences

- 추정: 실제 검토 순서는 파일이 작고 정보가 큰 순서가 좋다. 란타우(23 MB)로 간격과 창 길이를 보고, 부족하면 Ushant(131 MB)·MMDEC AIS(451 MB)·HIDMISR AIS(201 MB)에서 직접 조우를 뽑는 식이다.
- 추정: 비상업 조건 세트(HIDMISR, MMDEC, Syros, NaviAIS)는 졸업작품 사용 자체는 문제없어 보이나, 결과물 공개와 재배포 방식은 팀이 라이선스 본문을 확인해야 한다.

### Gaps

- 모든 세트에서 "선박별 연속 항적이 800 s 이상 끊기지 않는 비율"은 알 수 없다. 파일을 열어야 한다.
- MMSI 마스킹 여부가 명시되지 않은 세트가 많다(HIDMISR, MMDEC, 핀란드, 올레순). 연구 공개 전에 팀이 확인해야 한다.

## 기존 후보 보충

노션 표의 "확인 못한 것" 일부를 채우는 사실이다. **다만 아래는 모두 제3자 데이터셋 카드의 기재이며, 원 제공처에서 확인한 것이 아니다.**

- DMA 이용 조건: [EnvShip 카드](https://huggingface.co/datasets/mark000071/envship_v2_datasets)가 DMA 항적 열을 덴마크 PSI법 적용으로 적고, CC BY가 아니라고 표시한다.
- NOAA 이용 조건: 같은 카드가 미국 공공 저작물로 적는다.
- Kystverket: 같은 카드가 NLOD 2.0으로 적는다.
- Piraeus: 같은 카드가 CC BY 4.0으로 적는다.
- DMA와 MarineCadastre 비용: [핀란드 논문 표](https://arxiv.org/html/2609.12938)가 둘 다 무료로 분류한다.
- DTU, 합성 근접 사건, MARSIM, IEEE DataPort 위조 세트, 해수부 자료, MaSTr1325, SeaSpoofFinder: 새로 찾은 사실이 없다.

## 검색 기록

작업 기준: 내려받기, 로그인, 계정 생성, 약관 동의, 데이터 실행은 하지 않았다. 웹 페이지와 논문 PDF만 읽었다.

### 대조

- 노션 기준 문서 데이터 표를 내장 브라우저에서 읽었다. 작업 지시의 제외 목록은 표보다 많다(Kystverket, Piraeus, 15129186 추가). 둘 다 제외했다.

### 웹 검색 질의와 결과

1. `Heterogeneous Integrated Dataset for Maritime Intelligence Brest Ray Zenodo AIS`: HIDMISR, MMDEC 논문 발견.
2. `AIS trajectory dataset Zenodo open vessel tracks research`: Syros, 핀란드, Caribbean, Brest 파생물 발견.
3. `vessel trajectory prediction benchmark dataset released AIS preprocessed GitHub`: EnvShip, NaviAIS, TrAISformer, Mendeley 2건 발견.
4. `AIS dataset paired with video radar vessel tracking public dataset FVessel MMSI`: FVessel, Harmaja 발견. Philos는 열지 않음.
5. `Scientific Data AIS dataset data descriptor vessel trajectories Nature`: Scientific Data 논문 없음. 빈 결과로 기록. MarineTraffic, IEEE DataPort 기상 결합 세트가 나옴.
6. `Chinese port AIS dataset figshare Mendeley Data Yangtze Ningbo Zhoushan vessel trajectories`: 중국 항만 세트 없음. 11개 항만 세트 발견.
7. `Ushant AIS dataset figshare`: Ushant 발견.
8. `Global Fishing Watch anonymized AIS training data fishing labels GitHub`: GFW 안내 발견. xView3는 SAR 탐지용이라 열지 않음.
9. `Kaggle AIS vessel trajectory dataset MMSI SOG COG Heading`: Kaggle 결과 없음.
10. `COLREGs encounter dataset real AIS head-on crossing labelled public ship encounters`: 공개된 실측 라벨 세트 없음. 합성 세트만 발견. 논문들은 데이터를 공개하지 않은 것으로 보임.
11. `OMTAD open maritime trajectory dataset AIS`: OMTAD 논문 발견.
12. `Baltic Sea AIS dataset open data research trajectories Zenodo`: Hakola 발견. Zenodo의 발트해 AIS 궤적 세트는 없음.
13. `marine radar AIS dataset open real-world target tracking ground truth AIS repository`: DLR 세트 발견.
14. `kaggle.com datasets AIS ship tracking vessel data`(도메인 제한): Kaggle 6건. satyamrajput7913, gagandeepgautam, BwandoWando 묶음은 열지 않음(재업로드나 소규모 표본으로 보임, 추정).
15. `figshare AIS vessel trajectories dataset`(도메인 제한): **란타우 발견**, Cao 세트 발견. MoCo-AIS는 Marine Cadastre 파생이라 열지 않음.
16. `Dataset of ocean vessel traffic in the North Sea Meyer Kleynhans Data in Brief 2023`: 히트맵 세트로 확인, 본문은 열지 않음.
17. `AIS vessel trajectory dataset ship encounter Mendeley Data`(도메인 제한): **Antwerp 발견.**
18. `AIS vessel trajectory dataset MMSI SOG COG`(huggingface.co 제한): BigRatz/ais-2026-clean 발견, NOAA 파생이고 열지 않음.
19. `Yangtze River AIS ship trajectory open dataset download GitHub Tianjin Zhoushan Shanghai`: 공개 세트 없음. ginlph/AIS_Collision은 열지 않음.
20. `zenodo AIS dataset Singapore Strait OR Saronic OR Mediterranean vessel trajectories 1 minute resampled`(zenodo.org 제한): 올레순 발견. IAATO(4911392)는 남극 관광선이라 열지 않음. 8358665는 기존 합성 후보로 보여 열지 않음(같은 세트인지 미확인).
21. `MMDEC Multimodal Maritime Dataset on the English Channel Zenodo`: 올바른 기록 17491518 확인.
22. `200ShipData AIS database UCI Machine Learning repository Mao Tu Rolls-Royce NTU trajectory download`: 공개 위치 없음.
23. `Scalable clustering of segmented trajectories within a continuous time framework application to maritime traffic data Gloaguen`: Ushant 논문 서지 확인. 논문 본문은 열지 않아 Ushant 열 목록은 끝내 못 찾음.

### 막다른 길

- **PMC(PMC6612624)**: 이전된 주소에서 reCAPTCHA 확인 페이지가 나왔다. 통과하려 하지 않고 [VLIZ 공개 사본](https://www.vliz.be/imisdocs/publications/338850.pdf)으로 대체했다.
- **figshare 일반 페이지**: 403. 공개 API로 메타데이터를 읽었다. 파일은 받지 않았다.
- **MarineTraffic 연구 페이지**: 403. web.archive.org도 가져오기 거부. 여기서 중단.
- **DLR 레이더 세트**: DLR 페이지 인증서 오류, MDPI 403, 괴팅겐 저장소 PDF 403, DOAJ 403. PMC8309669는 앞의 reCAPTCHA 때문에 시도하지 않았다. 여기서 중단했고 전 항목 확인 못함.
- **Kaggle**: WebFetch로는 제목만 나옴. 내장 브라우저로 2건을 읽었고 쿠키 안내는 누르지 않았다.
- **Kaggle Fishing Trajectories**: 페이지를 연 뒤 탭이 요청하지 않은 `hal.science` 주소의 Anubis 봇 확인 페이지로 이동했다. 통과를 기다리거나 시도하지 않고 중단했다. 이후 탭은 사라졌다.
- **GFW 다운로드 포털**: 제목만 나옴.
- **arXiv PDF 일부와 저널 PDF**: 텍스트 추출이 안 되어 페이지 이미지로 읽었다. HIDMISR는 1~10, 13~16쪽, MMDEC는 1~8쪽, OMTAD는 전 쪽, Mao는 1~5쪽, NaviAIS는 전 쪽을 읽었다.
- **MMDEC 첫 번째 DOI**: 논문 이미지에서 읽은 번호(17491458)가 무관한 기록(교육 논문 17491459)으로 연결됐다. 내 판독 오류일 수 있어 인용하지 않았고, 검색으로 찾은 17491518의 제목과 파일을 대조해 썼다.
- **NaviLane GitHub**: 데이터와 코드는 논문 채택 뒤 공개한다고 되어 있다.
- **Hugging Face 뷰어**: gigigi7, FVessel, NaviAIS 모두 미리보기 일부만 나오거나 실패했다.
- **Harmaja, Hakola**: 로그인이 필요해 페이지 설명까지만 읽었다.

### 하지 않은 것과 중단 지점

- Zenodo, figshare, Mendeley, Kaggle의 자체 검색창은 쓰지 않았다.
- 데이터 파일과 설명 PDF(Syros 설명서, MMDEC README 등)는 열지 않았다. 파일에서만 확인 가능한 시간 간격, 열 목록, 창 길이는 팀 확인이 필요하다.
- 스푸핑 데이터, 정부 AIS 포털, 유료 AIS 상품은 이 조사 범위로 다루지 않았다. 유료 항목으로 찾은 것은 핀란드 논문 표의 FleetMon, Vessel Tracker뿐이며 조건은 확인하지 않았다.
- 새 후보가 더 나오지 않는 수준까지는 가지 않았다. 후반 검색에서도 Antwerp와 란타우가 새로 나왔으므로 더 있을 가능성이 있다. 도구 호출 예산을 넘겨 여기서 멈췄다.
