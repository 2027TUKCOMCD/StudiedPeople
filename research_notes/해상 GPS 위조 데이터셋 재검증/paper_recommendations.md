# 해상 GPS 위치 위조 탐지 캡스톤(SpoofGuard Sim) 추천 논문 목록

작성 2026-12-01. 새 추천 40편(R1-R40)과 이미 인용한 문헌 9건(C1-C9)을 나눠 적었다. ★는 먼저 읽을 논문이다.

검증 방법: DOI가 있는 항목은 모두 Crossref 메타데이터(제목, 저자, 권호, 쪽)를 받고, doi.org가 출판사 페이지로 연결되는지(HTTP 302)를 직접 확인했다. DOI가 없는 항목(USENIX, arXiv, KoreaScience, IMO, JSTOR)은 해당 페이지를 직접 열었다. 인용 수와 오픈 액세스는 OpenAlex(2026-12-01 조회) 기준이다. 오픈 액세스 "확인됨"은 OpenAlex가 무료 전문 위치를 보고했거나 PDF가 HTTP 200으로 열린 경우다. "확인 못함"은 유료이거나 무료 전문을 찾지 못한 경우다. Crossref의 정정, 철회 알림(updated-by)은 DOI가 있는 모든 항목에서 없었다.

## 1. 먼저 읽을 논문 8편과 그 이유

### Takeaway
프로젝트의 핵심 질문에 바로 답하는 8편을 골랐다. 질문은 세 가지다: 느린 위조를 GPS와 추측항법만으로 얼마나 빨리 잡나, 조류와 어떻게 가르나, 비교 통계가 타당한가. R13, R14, R15는 관성 센서 기반 탐지의 이론이다. R9는 공격자가 융합 필터를 넘겨받는 방식이다. R18은 선박 센서만 쓰는 해상 탐지, R34는 조류 독립 추정이다. R1은 개관, R36은 시뮬레이션 평가 설계다.

### Cited Findings
- **R1 ★ Psiaki and Humphreys (2016)**: 위조 공격과 탐지 기법 전체 지도를 먼저 잡는다. 팀의 "GPS 대 추측항법" 방식이 탐지 기법 분류 가운데 어디에 있고 무엇을 못 잡는지 설명할 때 기준이 된다. [doi:10.1109/JPROC.2016.2526658](https://doi.org/10.1109/JPROC.2016.2526658)
- **R13 ★ Tanil et al. (2018)**: 차량 위치를 추적하는 최악의 위조기를 가정하고, INS 혁신(innovation) 감시로 남는 무결성 위험을 수식으로 낸다. 팀의 "탐지 회피(stealthy)" 공격 프로필을 이론적으로 정의하는 데 쓴다. [doi:10.1109/TAES.2017.2739924](https://doi.org/10.1109/TAES.2017.2739924)
- **R14 ★ Kujur et al. (2024)**: 칼만 필터 혁신을 누적하는 감시기와, 원하는 미탐지 확률에 맞춰 창 길이를 정하는 방법을 준다. CUSUM의 h, δ를 오경보 예산과 미탐지 목표로 정하는 근거와 바로 이어진다. 무료 전문. [doi:10.33012/navi.629](https://doi.org/10.33012/navi.629)
- **R15 ★ Liu et al. (2019)**: 램프(ramp)형, 곧 서서히 커지는 위조에 대해 혁신 평균과 측정값 평균을 비교하고 몬테카를로로 확인한다. 0.3~0.8 m/s 사각지대 문제와 가장 가까운 분석이다. [doi:10.1109/JSEN.2019.2902178](https://doi.org/10.1109/JSEN.2019.2902178)
- **R9 ★ Shen et al. (2020)**: 다중 센서 융합 측위의 불확실성이 커지는 순간 위조가 융합 결과를 넘겨받는 "인계(take-over)" 취약점을 보인다. 팀 탐지기의 워밍업 60 s나 재밍 뒤 재획득 구간이 같은 약점인지 점검하게 해 준다. 무료 전문. [USENIX 페이지](https://www.usenix.org/conference/usenixsecurity20/presentation/shen)
- **R18 ★ Spravil et al. (2023)**: 새 하드웨어 없이 선박에 이미 있는 센서의 NMEA 문장만으로 위조를 잡는 해상 프레임워크(MANA)다. 팀과 같은 "기존 선박 센서" 전제를 쓰는 동료 심사 논문이라 비교 대상으로 가장 알맞다. 무료 전문. [doi:10.3390/jmse11050928](https://doi.org/10.3390/jmse11050928)
- **R34 ★ Le Goff et al. (2021)**: 많은 선박의 AIS 궤적에서 해류를 추정하고 표류 부이와 비교한다. 조류와 느린 위조를 가르는 데 필요한 "자선 밖의 조류 기준"을 어디서 얻을지 보여 준다. 무료 전문. [doi:10.1029/2021JC017228](https://doi.org/10.1029/2021JC017228)
- **R36 ★ Morris et al. (2019)**: 시뮬레이션 연구의 목표, 자료 생성, 추정 대상, 방법, 성능 지표를 정하는 틀과 몬테카를로 표준오차 계산법을 준다. 다섯 시나리오가 같은 잡음을 공유해 실효 표본이 줄어든 문제(detector-design.md §9)를 정리하는 데 쓴다. 무료 전문. [doi:10.1002/sim.8086](https://doi.org/10.1002/sim.8086)

### Inferences
- 읽는 순서는 다음이 자연스럽다. 먼저 R1로 전체 지도를 잡는다. 다음에 관성 기반 탐지 이론을 쉬운 것부터 R15, R14, R13 순서로 읽는다. 그다음 R9(공격자 관점), R18(해상 비교 대상), R34(조류 문제), R36(평가 설계)을 읽는다.
- 결합 탐지기의 예산 나누기 문제(detector-design.md §9-3)를 다시 다룰 때는 R17을 R14 다음에 읽는 것이 좋다.

### Gaps
- 8편 가운데 해상 실험 자료로 탐지기를 검증한 논문은 R18뿐이다. 나머지는 항공, 자동차, 수중 분야에서 옮겨 와야 한다.

## 2. 개관과 해상 PNT 취약성, 복원력(e-Navigation, R-Mode, eLoran)

### Takeaway
위조 탐지 전체 분류는 R1, R2로, 해상 선교 계층별 위협은 R3로, 해상 PNT 백업(eLoran, R-Mode)은 R4-R7로 잡는다. 백업 위치원은 GPS-추측항법만으로는 0.2 m/s 이하 위조를 조류와 구분할 수 없다는 팀의 한계(detector-design.md §0-5)를 넘는 독립 기준이다.

### Cited Findings
- **R1 ★** Psiaki, M., & Humphreys, T. (2016). GNSS Spoofing and Detection. *Proceedings of the IEEE*, 104(6), 1258-1270. [doi:10.1109/JPROC.2016.2526658](https://doi.org/10.1109/JPROC.2016.2526658). 오픈 액세스: 확인 못함. 인용 972회(OpenAlex).
  배울 점: 위조 방식과 탐지 방어를 체계적으로 분류한 대표 개관이다. 팀 탐지기의 위치(항법 수준 일관성 검사)와 그 한계를 보고서에서 설명할 때 인용하기 좋다.
- **R2** Radoš, K., Brkić, M., & Begušić, D. (2024). Recent Advances on Jamming and Spoofing Detection in GNSS. *Sensors*, 24(13), 4210. [doi:10.3390/s24134210](https://doi.org/10.3390/s24134210). 오픈 액세스: 확인됨([MDPI](https://www.mdpi.com/1424-8220/24/13/4210)). 인용 237회.
  배울 점: 2024년 시점의 재밍, 위조 탐지 연구를 정리한 리뷰라 R1(2016) 뒤에 나온 방법(기계 학습 포함)을 따라잡는 데 쓴다. ML 탐지기 관련 연구를 찾을 때 출발점이 된다.
- **R3** Piromalis, D., Tserepas, E., & Papageorgas, P. (2026). Maritime GNSS Threats and Resilience: A Layered Review of Vulnerabilities and Defences. *Applied System Innovation*, 9(9), 197. [doi:10.3390/asi9090197](https://doi.org/10.3390/asi9090197). 오픈 액세스: 확인됨. 인용 0회(최신).
  배울 점: 2026년 해상 특화 리뷰다([초록](https://www.mdpi.com/2571-5577/9/9/197)). 해상 GNSS 위협을 네 계층으로 나눈다: RF 전단, 획득과 추적, 항법 추정, 통합 선교. 팀 탐지기는 "항법 추정 계층"에 속한다고 위치를 잡을 수 있다. 이 리뷰는 선박 운동과 다중 경로를 넣은 실선 검증이 부족하다고 지적하므로, 팀의 시뮬레이션 근거를 설명할 때 쓸 수 있다.
- **R4** Grant, A., Williams, P., Ward, N., & Basker, S. (2009). GPS Jamming and the Impact on Maritime Navigation. *Journal of Navigation*, 62(2), 173-187. [doi:10.1017/S0373463308005213](https://doi.org/10.1017/S0373463308005213). 오픈 액세스: 확인 못함. 인용 234회.
  배울 점: 영국과 아일랜드 등대청(GLA) 연구진이 해상 GPS 재밍이 선교 장비와 e-Navigation에 주는 영향을 정리한 해상 PNT 취약성의 고전이다. 팀의 "재밍 후 위조" 프로필에서 재밍 구간이 선교에 어떤 증상을 내는지 설명할 근거가 된다.
- **R5** Grundhöfer, L., Rizzi, F., Gewies, S., Hoppe, M., Bäckstedt, J., Dziewicki, M., & Del Galdo, G. (2021). Positioning with medium frequency R-Mode. *NAVIGATION*, 68(4), 829-841. [doi:10.1002/navi.450](https://doi.org/10.1002/navi.450). 오픈 액세스: 확인됨([PDF](https://navi.ion.org/content/navi/68/4/829.full.pdf)). 인용 28회.
  배울 점: 발트해에서 중파 R-Mode로 선박 위치를 처음 실시간 측정했고, 송신국 세 곳 가운데에서 95% 수평 정확도 12 m보다 좋았다(초록). GNSS와 독립된 절대 위치원이 어느 정도 정확도로 가능한지 보여 주므로, 팀 보고서에서 "범위 밖 해결책"을 수치로 말할 수 있다.
- **R6** Son, P., Park, S., Han, Y., & Seo, K. (2020). eLoran: Resilient Positioning, Navigation, and Timing Infrastructure in Maritime Areas. *IEEE Access*, 8, 193708-193716. [doi:10.1109/ACCESS.2020.3033215](https://doi.org/10.1109/ACCESS.2020.3033215). 오픈 액세스: 확인됨. 인용 65회. (한국 연구진)
  배울 점: 한국 eLoran 테스트베드의 목표가 차분 Loran 기준국 30 km 안에서 20 m 위치 정확도이고, 초기 실험 결과를 보고한다(초록). 국내 연안에서 GPS 백업이 어느 수준인지 말할 때 쓰는 국내 근거다.
- **R7** Fang, T. H., Han, Y., Kim, Y., & Seo, K. (2025). VDES R-Mode Experimental Test and Analysis in Daesan Port Testbed. *Journal of Positioning, Navigation, and Timing*, 14(4), 445쪽부터. [doi:10.11003/JPNT.2025.14.4.445](https://doi.org/10.11003/JPNT.2025.14.4.445), [KoreaScience](https://www.koreascience.kr/article/JAKO202535136031129.page). 오픈 액세스: 확인됨(KoreaScience PDF 열림). (한국 학술지, KCI)
  배울 점: 대산항 테스트베드에서 VDES 기반 R-Mode를 시험한 국내 최신 논문이다. R6과 함께 "국내 연안에서 GNSS 밖의 위치 기준을 얻을 수 있는가"라는 질문에 답하는 국내 자료다.

### Inferences
- R5-R7의 지상 위치원은 레이더가 아니므로, 아이디어 문서가 레이더를 범위에서 뺀 결정과 충돌하지 않는다. 독립 기준을 범위에 넣을지(detector-design.md §8-3) 정할 때 R-Mode나 eLoran을 "레이더 아닌 독립 기준" 선택지로 제시할 수 있다.
- R-Mode 정확도(약 10 m대)는 팀 시나리오의 위조 속도 0.3 m/s를 약 30~40 s 안에 넘어서는 오차 규모다. 시뮬레이터에 "잡음 10 m짜리 독립 위치원"을 넣으면 사각지대가 얼마나 줄어드는지 실험할 수 있다(추론, 미검증).

### Gaps
- 한국항해항만학회지에서 선박 GPS 위조 탐지를 직접 다룬 논문은 찾지 못했다(KoreaScience, 웹 검색). 국내 논문은 JPNT(한국항법학회 계열)에 주로 있었다.

## 3. 공격 모델링: 성공, 은밀 위조의 조건과 탐지를 피해 끌고 가는 공격

### Takeaway
다섯 편이 팀 공격 프로필을 넓히는 근거다. R8은 공격자가 피해 수신기를 넘겨받는 조건, R9는 융합 필터를 넘겨받는 방식이다. R10과 R12는 관성 감시를 통과하는 궤적을 고른다. R11은 피해 기체의 대응(fail-safe)을 거꾸로 이용한다. 특히 R11은 "경보 뒤 추측항법으로 전환"이라는 팀 설계 자체가 공격 대상이 될 수 있음을 시사한다.

### Cited Findings
- **R8** Tippenhauer, N., Pöpper, C., Rasmussen, K., & Capkun, S. (2011). On the requirements for successful GPS spoofing attacks. In *Proceedings of the 18th ACM Conference on Computer and Communications Security (CCS '11)*, 75-86. [doi:10.1145/2046707.2046719](https://doi.org/10.1145/2046707.2046719). 오픈 액세스: 확인됨([Oxford ORA](https://ora.ox.ac.uk/objects/uuid:32ceadd4-cade-4f62-b75f-30d394f4bfc8)). 인용 641회.
  배울 점: 공격자가 원하는 위치와 시간을 피해 수신기에 심으려면 어떤 물리 조건이 필요한지 정식화하고, 서로 떨어진 여러 수신기를 동시에 속이기 어렵다는 점을 보인다. "점프" 프로필이 왜 쉽게 잡히고 "서서히 틀기"가 왜 현실적인지 설명하는 근거다.
- **R9 ★** Shen, J., Won, J. Y., Chen, Z., & Chen, Q. A. (2020). Drift with Devil: Security of Multi-Sensor Fusion based Localization in High-Level Autonomous Driving under GPS Spoofing. In *29th USENIX Security Symposium*, 931쪽부터. [USENIX 페이지](https://www.usenix.org/conference/usenixsecurity20/presentation/shen). 오픈 액세스: 확인됨([PDF](https://files.usenix.org/s3fs-public/cdn/sec20-shen.pdf)).
  배울 점: 자율주행 다중 센서 융합 측위에서 융합 출력의 불확실성이 일시적으로 커질 때 위조 GPS가 융합 결과를 서서히 넘겨받는 "인계" 취약점과 이를 노리는 공격(FusionRipper)을 보인다. 팀의 상보 필터(k = 0.02)도 GPS 쪽으로 계속 끌려가는 구조라, 같은 논리로 "탐지기가 가장 약한 순간"을 찾는 공격 프로필을 만들 수 있다.
- **R10** Narain, S., Ranganathan, A., & Noubir, G. (2019). Security of GPS/INS Based On-road Location Tracking Systems. In *2019 IEEE Symposium on Security and Privacy (SP)*, 587-601. [doi:10.1109/SP.2019.00068](https://doi.org/10.1109/SP.2019.00068). 오픈 액세스: 확인됨(OpenAlex bronze, IEEE 무료 PDF). 인용 108회.
  배울 점: INS로 감시되는 GPS 추적을 받으면서도 감시에 걸리지 않고 다른 곳으로 가는 경로를 찾는 알고리즘을 보인다(초록). 공격자가 추측항법과 모순되지 않는 가짜 궤적을 고르는 문제로 바꿔 생각하면, 팀의 "탐지 회피" 공격을 체계적으로 설계하는 틀이 된다.
- **R11** Noh, J., Kwon, Y., Son, Y., Shin, H., Kim, D., Choi, J., & Kim, Y. (2019). Tractor Beam: Safe-hijacking of Consumer Drones with Adaptive GPS Spoofing. *ACM Transactions on Privacy and Security*, 22(2), 1-26. [doi:10.1145/3309735](https://doi.org/10.1145/3309735). 오픈 액세스: 확인 못함. 인용 133회. (KAIST 연구진)
  배울 점: 드론이 GPS 이상을 감지했을 때 하는 대응(fail-safe) 방식을 먼저 알아낸 뒤 그에 맞춰 위조를 바꿔 기체를 원하는 쪽으로 데려가는 공격이다. 팀의 "경보 뒤 추측항법 전환"도 일종의 fail-safe이므로, 공격자가 일부러 경보를 울린 뒤 추측항법 오차를 이용하는 시나리오를 검토할 근거가 된다.
- **R12** Guo, Y., Wu, M., Tang, K., Tie, J., & Li, X. (2019). Covert Spoofing Algorithm of UAV Based on GPS/INS-Integrated Navigation. *IEEE Transactions on Vehicular Technology*, 68(7), 6557-6564. [doi:10.1109/TVT.2019.2914477](https://doi.org/10.1109/TVT.2019.2914477). 오픈 액세스: 확인 못함. 인용 162회.
  배울 점: GPS/INS 결합 항법을 쓰는 UAV를 대상으로, 결합 필터의 이상 검사에 걸리지 않게 위조 위치를 조금씩 바꿔 경로를 끌고 가는 은밀 위조 알고리즘이다. 팀의 "탐지 회피" 프로필(attacks.md에서 ML 18%, CUSUM 97% 탐지)을 문헌의 은밀 위조 정의와 맞춰 설명할 때 쓴다.

### Inferences
- R9, R11을 합치면 두 가지 새 공격 프로필이 나온다. (1) 탐지기 워밍업이나 재밍 뒤 재획득 직후를 노리는 인계 공격, (2) 일부러 경보를 울린 뒤 추측항법만 쓰는 동안 조류 오차가 쌓이게 두는 공격. 둘 다 지금 attacks.md에 없다(추론).
- R10, R12는 관성 감시를 "통과하는" 궤적을 설계하지만 선박의 추측항법은 조류 때문에 오차가 커서, 같은 공격이 선박에서는 더 쉬울 가능성이 있다(추론).

### Gaps
- 선박(느린 동역학, Nomoto 조타)을 대상으로 탐지기 인지형 은밀 위조를 설계한 동료 심사 논문은 찾지 못했다. Bhatti and Humphreys(C1)의 요트 실험이 가장 가깝다.

## 4. 독립 센서 일관성 탐지: INS, 추측항법, 혁신 검사, CUSUM과 GLRT

### Takeaway
관성 센서와 GNSS를 비교하는 탐지의 핵심 문헌은 Pervan 연구실 계열(R13, R14)과 램프형 고장 분석(R15), GLRT(R16), 여러 지표를 오경보 상한 아래 결합하는 틀(R17)이다. 이들은 팀 탐지기(규칙, CUSUM, 결합, ML)를 이론적으로 정당화하거나 개선하는 데 바로 쓸 수 있다.

### Cited Findings
- **R13 ★** Tanil, C., Khanafseh, S., Joerger, M., & Pervan, B. (2018). An INS Monitor to Detect GNSS Spoofers Capable of Tracking Vehicle Position. *IEEE Transactions on Aerospace and Electronic Systems*, 54(1), 131-143. [doi:10.1109/TAES.2017.2739924](https://doi.org/10.1109/TAES.2017.2739924). 오픈 액세스: 확인 못함. 인용 164회.
  배울 점: 강결합 INS/GNSS의 칼만 필터 혁신을 감시하고, 위조 뒤 남는 무결성 위험을 계산하는 틀과 최악의 위조 신호 열을 해석식으로 낸다(초록). 위조기의 위치 추적이 비현실적으로 정밀하지 않으면 쉽게 잡힌다는 결론은, 팀이 "위조기가 자선 위치를 얼마나 아는가"를 공격 가정에 명시해야 함을 보여 준다.
- **R14 ★** Kujur, B., Khanafseh, S., & Pervan, B. (2024). Optimal INS Monitor for GNSS Spoofer Tracking Error Detection. *NAVIGATION*, 71(1), navi.629. [doi:10.33012/navi.629](https://doi.org/10.33012/navi.629). 오픈 액세스: 확인됨([PDF](https://navi.ion.org/content/navi/71/1/navi.629.full.pdf)). 인용 20회.
  배울 점: 위치 영역으로 투영한 칼만 필터 혁신을 누적하는 최적 감시기를 유도하고, 요구 미탐지 확률에 맞춰 창 길이를 정하는 방법을 보이며, 백색과 유색 추적 오차를 모두 평가한다(초록). 팀 CUSUM의 누적 구조와 거의 같아, h와 δ를 "오경보 예산 + 미탐지 목표"로 정하는 근거와 비교 기준이 된다.
- **R15 ★** Liu, Y., Li, S., Fu, Q., Liu, Z., & Zhou, Q. (2019). Analysis of Kalman Filter Innovation-Based GNSS Spoofing Detection Method for INS/GNSS Integrated Navigation System. *IEEE Sensors Journal*, 19(13), 5167-5178. [doi:10.1109/JSEN.2019.2902178](https://doi.org/10.1109/JSEN.2019.2902178). 오픈 액세스: 확인 못함. 인용 134회.
  배울 점: 혁신 기반 탐지를 램프형 고장에 대해 분석하고, 측정값 평균과 혁신 평균(AIME 방식)을 비교해 측정값 평균의 장점을 몬테카를로로 보인다(초록). 팀의 "서서히 틀기"는 램프형 고장 그 자체라, 규칙 탐지기의 잔차 창 처리를 바꿀 때 직접 참고할 수 있다.
- **R16** Ceccato, M., Formaggio, F., Laurenti, N., & Tomasin, S. (2021). Generalized Likelihood Ratio Test for GNSS Spoofing Detection in Devices With IMU. *IEEE Transactions on Information Forensics and Security*, 16, 3496-3509. [doi:10.1109/TIFS.2021.3083414](https://doi.org/10.1109/TIFS.2021.3083414). 오픈 액세스: 확인 못함. 인용 72회.
  배울 점: GNSS와 IMU 측정을 GLRT로 비교하는 탐지기를 만들고 칼만 필터 기반 방식과 성능을 비교한다(초록). CUSUM 다음 단계로 "위조 시작 시각과 속도를 모르는 채로 최대우도로 추정해 검정하는" GLRT를 시도할 때의 설계 예다.
- **R17** Rothmaier, F., Chen, Y.-H., Lo, S., & Walter, T. (2021). A Framework for GNSS Spoofing Detection Through Combinations of Metrics. *IEEE Transactions on Aerospace and Electronic Systems*, 57(6), 3633-3647. [doi:10.1109/TAES.2021.3082673](https://doi.org/10.1109/TAES.2021.3082673). 오픈 액세스: 확인 못함. 인용 45회.
  배울 점: 여러 탐지 지표를 결합하면서도 최대 오경보 확률을 보장하는 틀이고, 기존 결합 방식보다 최악 미탐지 확률을 70% 넘게 줄였다(초록). 팀의 결합 탐지기가 예산을 반씩 나눠 CUSUM 단독보다 나빠진 문제(detector-design.md §9-3)를 고칠 직접적인 방법론이다.

### Inferences
- R14의 "창 길이와 미탐지 확률" 관계와 R15의 램프형 분석을 합치면, 위조 속도별 탐지 지연의 이론 곡선을 그려 팀의 실측 곡선(detector-design.md §2 표)과 비교할 수 있다(추론).
- R13, R14는 항공기용이라 선박 추측항법(속력계, 자이로)은 IMU보다 오차 구조가 다르다. 특히 조류가 관성 센서에는 안 보이지만 속력계 추측항법에는 체계 오차로 들어간다는 점이 다르다(추론).

### Gaps
- CUSUM이나 GLRT를 선박의 속력계와 자이로 추측항법에 직접 적용하고 조류를 함께 모델링한 동료 심사 논문은 찾지 못했다.
- Basseville and Nikiforov(1993)의 변화 탐지 교과서는 CUSUM, GLR의 표준 참고서지만 무료 배포 페이지(IRISA)가 자동 확인에서 403을 돌려 목록에서 뺐다.

## 5. 해상 특화 탐지: 선박 센서, 다중 안테나, AIS 교차 확인, 육상 감시

### Takeaway
선박 센서 기반 탐지(R18, R19), 신호 기하(다중 안테나) 탐지(R20), AIS 기반 은밀 이탈 검정(R21), 군중 수집 교차 확인(R22)이 해상 특화 축이다. R21과 R22는 "다른 선박이나 다른 수신기의 보고로 내 배를 검증한다"는 팀의 범위 밖 선택지를 구체화한다.

### Cited Findings
- **R18 ★** Spravil, J., Hemminghaus, C., von Rechenberg, M., Padilla, E., & Bauer, J. (2023). Detecting Maritime GPS Spoofing Attacks Based on NMEA Sentence Integrity Monitoring. *Journal of Marine Science and Engineering*, 11(5), 928. [doi:10.3390/jmse11050928](https://doi.org/10.3390/jmse11050928). 오픈 액세스: 확인됨. 인용 65회.
  배울 점: 고가 하드웨어 교체 없이 선박의 NMEA 문장으로 이상을 탐지하는 저비용 프레임워크(MANA)다(초록). 팀 탐지기와 입력 전제가 같으므로 보고서의 관련 연구 비교표 첫 줄에 둘 만하다.
- **R19** Jiang, Y., Cheng, H., Liu, Y., & Wang, K. (2026). A shipborne GNSS spoofing detection algorithm based on temporally constrained prior-association. *Measurement Science and Technology*, 37(45), 456302. [doi:10.1088/1361-6501/aebca3](https://doi.org/10.1088/1361-6501/aebca3). 오픈 액세스: 확인됨(IOP hybrid). 인용 0회(최신).
  배울 점: IMU와 자이로컴퍼스를 융합해 자세를 추정하고, 위조로 생기는 운동 불일치의 시간적 연관 변화를 시간 제약 사전 연관 가중치를 넣은 다중 헤드 주의(attention)로 잡는다(초록). 서론이 기존 방법(직접 운동 비교, 필터 혁신, 검정 통계)을 정리하는데, 팀 탐지기 분류와 그대로 겹친다. 실선 항해 자료에 위조를 주입해 시험한 방식은 팀의 ML 탐지기 평가 설계에 참고가 된다.
- **R20** Rothmaier, F., Chen, Y.-H., Lo, S., & Walter, T. (2021). GNSS spoofing detection through spatial processing. *NAVIGATION*, 68(2), 243-258. [doi:10.1002/navi.420](https://doi.org/10.1002/navi.420). 오픈 액세스: 확인됨(Wiley PDF). 인용 57회.
  배울 점: 신호 기하(다중 안테나, 이중 편파 안테나) 기반 위조 탐지를 단순 대 단순 가설 검정으로 정식화하고 약한 다중 경로에도 견딤을 비행 자료로 보인다(초록). 많은 선박이 쓰는 위성 컴퍼스(이중 안테나)를 위조 탐지에 쓰는 방향의 이론적 배경이 된다.
- **R21** d'Afflisio, E., Braca, P., & Willett, P. (2021). Malicious AIS Spoofing and Abnormal Stealth Deviations: A Comprehensive Statistical Framework for Maritime Anomaly Detection. *IEEE Transactions on Aerospace and Electronic Systems*, 57(4), 2093-2108. [doi:10.1109/TAES.2021.3083466](https://doi.org/10.1109/TAES.2021.3083466). 오픈 액세스: 확인 못함. 인용 79회.
  배울 점: 선박 궤적을 구간별 평균 회귀(mean-reverting) 과정으로 보고, AIS 위치 조작과 항로에서의 은밀한 이탈을 GLRT 기반 다중 가설 검정으로 잡는다(초록). "정상 궤적 모형 + 느린 이탈 검정"이라는 구조가 팀 문제와 같아, 조류를 평균 회귀 과정으로 모델링하는 아이디어를 얻을 수 있다. 다만 연안 레이더와 위성 센서를 기준으로 쓰므로 레이더 부분은 팀 범위 밖이다.
- **R22** Jansen, K., Schäfer, M., Moser, D., Lenders, V., Pöpper, C., & Schmitt, J. (2018). Crowd-GPS-Sec: Leveraging Crowdsourcing to Detect and Localize GPS Spoofing Attacks. In *2018 IEEE Symposium on Security and Privacy (SP)*, 1018-1031. [doi:10.1109/SP.2018.00012](https://doi.org/10.1109/SP.2018.00012). 오픈 액세스: 확인됨(OpenAlex bronze). 인용 178회.
  배울 점: 항공기가 방송하는 ADS-B 위치 보고를 지상에서 모아 GPS 위조를 탐지하고 위조기 위치까지 추정한다. AIS 기반 육상 감시(C2 Park et al.)의 항공판 원형이라, AIS 교차 확인을 팀 범위로 넣을지 논의할 때 설계 기준이 된다.

### Inferences
- R20의 이중 안테나 방식은 위조기가 한 방향에서 신호를 보낸다는 가정에 기대므로, 팀의 "GPS 위치만 조작" 위협 모델과 직교하는 탐지 축이다. 시뮬레이터에 넣으려면 신호 수준 모델이 필요해 범위가 커진다(추론).
- R21, R22, C2는 모두 "여러 선박이 같은 이상을 보이는가"를 단서로 쓴다. 자선 하나만 위조되는 팀 시나리오와 지역 전체가 위조되는 실제 사건(발트해, 흑해)은 탐지 단서가 다르다(추론).

### Gaps
- 선박끼리 AIS로 거리, 방위를 교차 확인해 자선 위조를 잡는 협력 탐지 논문은 찾지 못했다. AIS 위치 자체가 GNSS에서 오므로 같은 해역의 위조에 함께 오염된다는 한계가 C1(Bhatti and Humphreys)에 지적돼 있다([저자 PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf)).

## 6. 실측 사건과 해상 측정(흑해, 발트해, 동지중해 등)

### Takeaway
동료 심사를 거친 실측 근거는 발트해(R23), 러시아와 흑해(R24), 발트, 흑해, 동지중해 항공 자료(R25), 엘바섬 AIS 사례(R26)다. 해상 위조를 직접 잰 동료 심사 연구는 아직 적고, 상당 부분이 항공 ADS-B 자료에서 나온다.

### Cited Findings
- **R23** Gattis, B., Cydejko, J., & Akos, D. (2026). Baltic sea GNSS jamming and spoofing emitter detection and localization in real-time using a time difference of arrival (TDOA) system. *GPS Solutions*, 30(2), 96. [doi:10.1007/s10291-026-02061-5](https://doi.org/10.1007/s10291-026-02061-5). 오픈 액세스: 확인됨([PDF](https://link.springer.com/content/pdf/10.1007/s10291-026-02061-5.pdf)). 인용 12회.
  배울 점: 폴란드 그디니아에 둔 저가 GNSS 감시기로 그단스크만의 간섭을 확인하고, 이어 TDOA 시스템으로 재밍, 위조 송신원을 실시간 탐지하고 위치를 추정했다(초록). 발트해 위조가 재밍과 함께 온다는 점은 팀의 "재밍 후 위조" 프로필이 현실적이라는 근거이고, 육상 감시 방식의 예이기도 하다.
- **R24** Lo, S., Liu, Z., Ibrahim, L., Chen, Y.-H., & Walter, T. (2025). Observations of GNSS Spoofing in Russia in 2023-2024. In *Proceedings of the 2025 International Technical Meeting of The Institute of Navigation (ITM)*, 425-442. [doi:10.33012/2025.19985](https://doi.org/10.33012/2025.19985). 오픈 액세스: 확인됨([저자 PDF](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Lo_ION_ITM_2025_Russia_Spoofing.pdf), OpenAlex는 closed로 표시). 인용 13회.
  배울 점: 항공기 ADS-B의 GPS 기반 자료로 2023-2024년 러시아 주변 위조를 분석하며, 분쟁 지역의 간섭이 항공기와 선박 수백 대에 영향을 준다고 적는다(초록). 흑해가 위조가 자주 관측된 지역으로 나온다. 흑해 위조 프로필(넓은 지역, 장시간)을 정할 때의 동료 심사 근거다.
- **R25** Felux, M., Fol, P., Figuet, B., Waltert, M., & Olive, X. (2024). Impacts of Global Navigation Satellite System Jamming on Aviation. *NAVIGATION*, 71(3), navi.657. [doi:10.33012/navi.657](https://doi.org/10.33012/navi.657). 오픈 액세스: 확인됨. 인용 56회.
  배울 점: 2022년 2~12월 군중 수집 감시 자료로 발트 3국, 흑해 인접 동유럽, 동지중해의 간섭 사건을 찾아, 단발성부터 정기적 대규모 반복까지 성격이 다름을 보였다(초록). 재밍 중심이지만, 팀이 "지역마다 공격 지속 시간과 빈도가 다르다"를 시나리오에 반영할 때 쓰는 수치 근거다.
- **R26** Androjna, A., Perkovič, M., Pavic, I., & Mišković, J. (2021). AIS Data Vulnerability Indicated by a Spoofing Case-Study. *Applied Sciences*, 11(11), 5015. [doi:10.3390/app11115015](https://doi.org/10.3390/app11115015). 오픈 액세스: 확인됨. 인용 157회.
  배울 점: 체계적 문헌 검토와 함께 2019년 12월 엘바섬 근처 위조 사건을 사례로 분석해, 일반 해상 AIS가 쉽게 위조되고 틀린 위치를 낸다는 것을 확인했다(초록). 지중해의 실제 사례를 한 건 들 때 쓴다.

### Inferences
- 실제 사건(R23-R26, C3)은 대부분 지역 전체 위조(여러 선박이 같은 가짜 위치)이고, 팀 시나리오는 자선 한 척을 노린 표적 위조다. 보고서에서 "팀이 다루는 위협은 Bhatti and Humphreys(C1)형 표적 위조"라고 범위를 분명히 해야 한다(추론).

### Gaps
- 상하이 원형 위조(2019)를 분석한 동료 심사 논문은 찾지 못했다. 원형 패턴은 업체 백서와 언론, 그리고 이미 인용한 Raymaker et al.(C3)에 있다.
- 2017년 흑해 사건과 페르시아만, 호르무즈 위조를 해상 측정으로 다룬 동료 심사 논문도 찾지 못했다. 업계 보고(Windward, GPSPATRON 등)는 상업적 이해가 걸려 있어 목록에 넣지 않았다.

## 7. 항해 안전과 충돌 회피에 주는 영향

### Takeaway
위치 위조가 경로 계획과 충돌 회피 판단을 어떻게 틀어지게 하는지 다룬 연구는 아직 적다. 이 절은 시뮬레이션 영향 분석(R29, R30), 항해사 인지(R27), 선교 시스템 취약성(R28)을 묶었다. 이들과 비교하면 팀의 "탐지기 OFF/ON × 회피 ON/OFF" 실험은 이 빈칸을 채우는 기여가 된다.

### Cited Findings
- **R27** Hareide, O. S., Jøsok, Ø., Lund, M. S., Ostnes, R., & Helkala, K. (2018). Enhancing Navigator Competence by Demonstrating Maritime Cyber Security. *Journal of Navigation*, 71(5), 1025-1039. [doi:10.1017/S0373463318000164](https://doi.org/10.1017/S0373463318000164). 오픈 액세스: 확인됨([NTNU Open](https://hdl.handle.net/11250/2723055)). 인용 87회.
  배울 점: 선박에 대한 사이버 공격 경로와 그 그럴듯함, 결과를 논의하고 항해사의 시스템 인식을 높이는 실제 예시를 보인다(초록). 경보 뒤 사람이 무엇을 해야 하는지(팀의 경보 뒤 대응 단계)를 논할 때 사람 쪽 근거가 된다.
- **R28** Androjna, A., & Perkovič, M. (2021). Impact of Spoofing of Navigation Systems on Maritime Situational Awareness. *Transactions on Maritime Science*, 10(2), 361-373. [doi:10.7225/toms.v10.n02.w08](https://doi.org/10.7225/toms.v10.n02.w08). 오픈 액세스: 확인됨(diamond). 인용 70회.
  배울 점: GNSS, ECDIS, AIS가 공개 방송, 암호화와 인증 부재 때문에 사이버 공격에 약하다고 분석한다(초록). 위조된 자선 위치가 AIS를 통해 주변 선박의 상황 인식까지 번지는 경로를 설명할 때 쓴다.
- **R29** Wang, J., Xiao, Y., Li, T., & Chen, C. (2022). Impacts of GPS Spoofing on Path Planning of Unmanned Surface Ships. *Electronics*, 11(5), 801. [doi:10.3390/electronics11050801](https://doi.org/10.3390/electronics11050801). 오픈 액세스: 확인됨. 인용 25회.
  배울 점: 인공 포텐셜장(APF) 경로 계획을 쓰는 무인선에 저가 SDR 위조를 가정하고, 위조가 충돌, 좌초, 항로 이탈로 이어질 수 있음을 시뮬레이션으로 보인다(초록). 팀과 가장 비슷한 "위조 → 무인선 경로 판단" 시뮬레이션 연구라 비교 대상이다. 탐지기는 다루지 않는다.
- **R30** Ding, Y., Meng, W., He, S., & Li, W. (2025). A Deep Reinforcement Learning Framework for Robust Maritime Collision Avoidance Under GPS Spoofing. In *Provable and Practical Security* (Lecture Notes in Computer Science), 235-254. Springer. [doi:10.1007/978-981-95-2961-2_13](https://doi.org/10.1007/978-981-95-2961-2_13). 오픈 액세스: 확인 못함. 인용 2회.
  배울 점: GPS 위조 아래에서도 COLREG를 따르는 충돌 회피를 심층 강화학습으로 학습하는 최신 연구다(Crossref 서지 확인, 내용 요약은 검색 엔진 초록 기준). 팀의 "탐지 후 대체 항법" 접근과 "탐지 없이 강건한 회피" 접근을 대비해 보고서에서 위치를 잡는 데 쓴다.

### Inferences
- R29, R30은 탐지기 없이 영향이나 강건성만 보고, R13-R17은 탐지만 본다. 팀은 둘을 묶어 "탐지기가 근접 위험을 21.5%에서 7.0%로 줄인다"(detector-design.md §9-2)처럼 안전 지표로 말하므로, 이 조합 자체가 기여점이다(추론).

### Gaps
- 자선 위치가 틀린 상태에서 COLREG 조우 판정(정면, 횡단, 추월)이 어떻게 바뀌는지 정량 분석한 동료 심사 논문은 찾지 못했다. Ocean Engineering, Journal of Navigation 검색에서도 나오지 않았다.
- R30은 출판사 페이지가 자동 접속을 막아 초록 원문을 확인하지 못했다.

## 8. 해류 추정과 해상 추측항법 오차(조류 대 위조 구분)

### Takeaway
조류는 선박 운동 모델과 관측기에서 "느리게 변하는 외란"으로 추정하는 것이 표준이다(R31-R33). 그런데 이 관측기는 GPS를 기준으로 조류를 추정하므로 느린 위조도 조류로 흡수한다. 자선 밖의 조류 기준(R34의 AIS 기반 해류 추정)과 경보 뒤 다른 센서로 버티는 방법(R35)이 열린 문제의 두 갈래다.

### Cited Findings
- **R31** Fossen, T. I. (2021). *Handbook of Marine Craft Hydrodynamics and Motion Control* (2nd ed.). Wiley. [doi:10.1002/9781119575016](https://doi.org/10.1002/9781119575016). 오픈 액세스: 확인 못함. 인용 803회.
  배울 점: Nomoto 모델, 해류와 바람 외란 모델, 상태 관측기와 칼만 필터, LOS 유도까지 팀 시뮬레이터의 선박 모델 전반의 표준 참고서다. 조류를 "상대 속도와 대지 속도의 차"로 모델링하는 방식을 여기에 맞추면 보고서의 모델 설명이 단단해진다.
- **R32** Fossen, T. I., & Lekkas, A. M. (2017). Direct and indirect adaptive integral line-of-sight path-following controllers for marine craft exposed to ocean currents. *International Journal of Adaptive Control and Signal Processing*, 31(4), 445-463(온라인 2015). [doi:10.1002/acs.2550](https://doi.org/10.1002/acs.2550). 오픈 액세스: 확인 못함. 인용 274회.
  배울 점: 상대 속도 측정과 외란 관측기로 해류를 추정하고, 추정된 표류 항이 참값으로 지수적으로 수렴함을 증명한다(초록). 이 관측기에 위조된 GPS가 들어가면 위조 속도도 "해류"로 수렴한다. 팀 CUSUM의 기준 조류(τ_slow = 300 s)가 느린 위조를 흡수하는 현상(detector-design.md §3)과 같은 관측 가능성 한계다.
- **R33** Hegrenæs, Ø., & Hallingstad, O. (2011). Model-Aided INS With Sea Current Estimation for Robust Underwater Navigation. *IEEE Journal of Oceanic Engineering*, 36(2), 316-337. [doi:10.1109/JOE.2010.2100470](https://doi.org/10.1109/JOE.2010.2100470). 오픈 액세스: 확인 못함. 인용 209회.
  배울 점: 운동 모델 출력과 실시간 해류 추정을 INS에 넣어, 음향 위치(USBL)나 DVL이 끊겨도 정밀도를 유지하는 수중 항법을 실측 AUV 자료로 보인다(초록). 경보 뒤 GPS 없이 추측항법만 쓸 때 조류를 상태로 같이 추정해 오차를 줄이는 설계(팀의 남은 과제 "경보 뒤 대응")에 바로 쓸 수 있다.
- **R34 ★** Le Goff, C., Boussidi, B., Mironov, A., Guichoux, Y., Zhen, Y., Tandeo, P., Gueguen, S., & Chapron, B. (2021). Monitoring the Greater Agulhas Current With AIS Data Information. *Journal of Geophysical Research: Oceans*, 126(5), e2021JC017228. [doi:10.1029/2021JC017228](https://doi.org/10.1029/2021JC017228). 오픈 액세스: 확인됨([PDF](https://onlinelibrary.wiley.com/doi/pdfdirect/10.1029/2021JC017228)). 인용 19회.
  배울 점: 일정 시공간 구간의 선박 집단 거동으로 해류 첫 추정을 하고, 개별 궤적을 다시 분석해 해류장을 만들며 표류 부이와 비교한다(초록). 주변 선박 AIS로 "그 해역의 조류"를 따로 얻으면 자선의 겉보기 조류와 비교해 위조를 가를 수 있다는 아이디어의 근거다.
- **R35** Ziebold, R., Romanovas, M., Medina, D., Lass, C., & Gewies, S. (2019). Bridging Maritime GNSS Jamming Attacks by GNSS-IMU-DVL Multi-Sensor-Fusion. In *Proceedings of ION GNSS+ 2019*, 1524-1544. [doi:10.33012/2019.16947](https://doi.org/10.33012/2019.16947). 오픈 액세스: 확인 못함.
  배울 점: 상선에서 개인용 재머가 있을 때 PVT를 계속 제공하는 방법으로 지상 백업, 재밍 내성 수신기, 다중 센서 융합을 비교하고 GNSS-IMU-DVL 융합을 다룬다(초록). 경보 뒤 추측항법의 질이 속력계(대수 속력)냐 DVL(대지 속력)이냐에 따라 크게 달라진다는 점을 설계에 넣을 근거다.

### Inferences
- R32가 보여 주듯 GPS를 기준으로 쓰는 어떤 조류 관측기도 일정 속도 위조와 일정 조류를 구분할 수 없다. 그래서 조류 대 위조 구분은 "더 좋은 필터"가 아니라 "독립 기준"(R34의 주변 선박 AIS, R5-R7의 지상 위치원, R35의 DVL 대지 속력, 조석 조류 예보) 문제다. detector-design.md §0-5의 결론과 일치한다(추론).
- R34 방식은 자선만 노린 표적 위조에는 유효하지만, 지역 전체 위조(R23, R24)에서는 주변 선박 AIS도 오염되므로 쓸 수 없다(추론).
- DVL 바닥 추적은 얕은 항만에서 대지 속력을 직접 주므로, 이를 시뮬레이터 센서 선택지로 넣으면 "속력계 대 DVL"의 탐지 한계 차이를 실험할 수 있다(추론, 미검증).

### Gaps
- 선박 속력계와 자이로 추측항법의 오차를 실측으로 정리한 최근 동료 심사 논문은 찾지 못했다. 항해 교과서(Bowditch, American Practical Navigator)의 추측항법 장이 대안이다.
- 조석 조류 예보(예: 국립해양조사원 조류 예보)를 위조 탐지의 사전 정보로 쓴 연구는 찾지 못했다.

## 9. 탐지기 평가 방법: 오경보 예산, 탐지 지연, 몬테카를로 설계, 짝 비교

### Takeaway
팀의 평가 틀(오경보 예산 보정, Wilson 구간, 정확 McNemar, Holm)은 표준과 맞지만, 세 군데를 보강할 수 있다. 몬테카를로 표준오차와 실효 표본(R36), 정확 McNemar 대신 mid-p(R37), 탐지 지연을 Lorden의 최악 지연 기준으로 정의(R40)다.

### Cited Findings
- **R36 ★** Morris, T. P., White, I. R., & Crowther, M. J. (2019). Using simulation studies to evaluate statistical methods. *Statistics in Medicine*, 38(11), 2074-2102. [doi:10.1002/sim.8086](https://doi.org/10.1002/sim.8086). 오픈 액세스: 확인됨. 인용 2,182회.
  배울 점: 시뮬레이션 연구를 목표, 자료 생성, 추정 대상, 방법, 성능 지표(ADEMP)로 설계하고 반복 수와 몬테카를로 표준오차를 보고하는 지침이다. 시드 수 결정과 "시나리오 다섯 개가 같은 잡음을 써서 사실상 시드 200개짜리"라는 문제를 정리하는 틀이다.
- **R37 ★(차순위)** Fagerland, M. W., Lydersen, S., & Laake, P. (2013). The McNemar test for binary matched-pairs data: mid-p and asymptotic are better than exact conditional. *BMC Medical Research Methodology*, 13, 91. [doi:10.1186/1471-2288-13-91](https://doi.org/10.1186/1471-2288-13-91). 오픈 액세스: 확인됨. 인용 547회.
  배울 점: 정확 조건부 McNemar 검정은 보수적이라 검정력이 떨어지고, mid-p 버전이 더 낫다는 비교 연구다(제목과 결론). 팀 compare.py는 정확 McNemar를 쓰므로, mid-p를 함께 보고하면 "유의하지 않음" 판정(예: ML 대 CUSUM 오경보, Holm p = 1.0)을 더 공정하게 해석할 수 있다.
- **R38** Brown, L. D., Cai, T. T., & DasGupta, A. (2001). Interval Estimation for a Binomial Proportion. *Statistical Science*, 16(2), 101-133. [doi:10.1214/ss/1009213286](https://doi.org/10.1214/ss/1009213286). 오픈 액세스: 확인 못함. 인용 4,420회.
  배울 점: 흔히 쓰는 Wald 구간이 비율이 0이나 1에 가까울 때 크게 틀린다는 것을 보이고 Wilson 구간 등을 권한다. 팀이 오경보율(약 3~7%)처럼 작은 비율에 Wilson 구간을 쓴 이유를 보고서에서 정당화하는 인용이다.
- **R39** Dietterich, T. G. (1998). Approximate Statistical Tests for Comparing Supervised Classification Learning Algorithms. *Neural Computation*, 10(7), 1895-1923. [doi:10.1162/089976698300017197](https://doi.org/10.1162/089976698300017197). 오픈 액세스: 확인 못함. 인용 4,933회.
  배울 점: 두 분류기를 같은 시험 자료로 비교할 때 McNemar 검정이 제1종 오류를 잘 지킨다는 것을 보인 고전이다. ML 탐지기와 규칙 기반 탐지기를 같은 시드로 비교하는 팀 방식이 기계 학습 쪽 표준과도 맞는다는 근거다.
- **R40** Lorden, G. (1971). Procedures for Reacting to a Change in Distribution. *The Annals of Mathematical Statistics*, 42(6), 1897-1908. [doi:10.1214/aoms/1177693055](https://doi.org/10.1214/aoms/1177693055). 오픈 액세스: 확인됨(Project Euclid). 인용 1,584회.
  배울 점: 오경보까지의 평균 실행 길이(ARL) 제약 아래 최악 탐지 지연을 최소화하는 기준을 정의하고 CUSUM(C6 Page)이 그 기준에서 점근적으로 최적임을 보인다. 팀의 "실행당 오경보 5%"를 "시간당 오경보"나 ARL로 바꿔 말할 때(detector-design.md §8-1) 이론 근거가 된다.

### Inferences
- 팀의 오경보 예산은 "540초 실행당 5%"라 실행 길이에 묶여 있다. R40의 ARL 기준으로 바꾸면 실제 해역(뉴욕항, 금문교)처럼 실행 길이가 다른 시험에도 같은 기준을 쓸 수 있다(추론).
- R37을 따라 mid-p를 쓰면 예산 근처에서 McNemar 판정이 바뀔 수 있는 짝(예: 오경보 비교)이 있으니 재계산이 필요하다(추론, 미검증).

### Gaps
- GNSS 위조 탐지 분야에서 여러 탐지기를 같은 시드 짝 비교와 다중 비교 보정으로 평가한 선례 논문은 찾지 못했다. 대부분 ROC 곡선이나 단일 탐지율만 보고한다.

## 이미 인용한 문헌

### Takeaway
팀이 인용하는 9건 모두 서지 정보와 링크가 확인됐다. 바꿔야 할 것은 세 가지다. (1) Holm(1979)은 OpenAlex에 DOI 10.2307/4615733이 적혀 있지만 doi.org에서 404가 나므로 DOI로 인용하지 말고 JSTOR 고정 URL을 쓴다. (2) Park et al.은 v2(2026-08-13)가 최신이다. (3) Raymaker et al.은 v2(2026-10-12)가 최신이고 IEEE S&P 2027 게재 예정이므로, reports의 `arxiv.org/html/2609.37676v1` 링크를 버전 없는 abs 링크나 v2로 바꾼다. 정정이나 철회 알림은 하나도 없었다.

### Cited Findings
- **C1** Bhatti, J., & Humphreys, T. E. (2017). Hostile Control of Ships via False GPS Signals: Demonstration and Detection. *NAVIGATION*, 64(1), 51-66. [doi:10.1002/navi.183](https://doi.org/10.1002/navi.183) (팀 링크 그대로 유효, Wiley로 연결). 오픈 액세스: 확인됨(Wiley 무료 PDF, [저자 PDF](https://radionavlab.ae.utexas.edu/images/stories/files/papers/yacht.pdf) HTTP 200). 인용 338회. 정정, 철회: 없음(Crossref).
  프로젝트에 주는 것: 실제 선박(요트)을 위조 GPS로 은밀하게 항로 밖으로 끌어낸 시연과, 추측항법과 GNSS 비교 기반 탐지 분석이다. 쓰는 곳: 공격 프로필("서서히 틀기")과 탐지 원리의 근거, reports/TU-PBL 문제 시나리오와 재정의.md의 요트 실험 인용.
- **C2** Park, S., Cho, D., & Son, P.-W. (2026). AIS-Based Maritime GNSS RFI Monitoring With Multi-Vessel Coherence and Communication-Integrity Artifact Mitigation. arXiv:2603.11055. [arXiv](https://arxiv.org/abs/2603.11055) (팀 링크 유효, 최신판으로 연결). 오픈 액세스: 확인됨. 버전: v1 2026-02-27, **v2 2026-08-13**. 학술지 게재 정보 없음(arXiv 기준).
  프로젝트에 주는 것: AIS 시공간 자료로 넓은 지역의 GNSS 간섭을 여러 선박의 일관성으로 찾고, 통신 오류로 생긴 AIS 이상을 걸러 내는 방법이다. 쓰는 곳: reports의 한국 연안 AIS 근거(약 200 m 규모 사건)와 "AIS 이상이 곧 위조는 아니다"라는 주의점. 인용할 때 v2로 적는다.
- **C3** Raymaker, A., Von Brock, R., Pickren, R., Chhotaray, A., Li, F., Zonouz, S., & Beyah, R. (2026). She Spoofed Sea Ships by the Sea Shore: Measuring Large-Scale GPS Spoofing in Global Maritime Traffic. arXiv:2609.37676. [arXiv](https://arxiv.org/abs/2609.37676) (팀 링크 유효). 오픈 액세스: 확인됨. 버전: v1 2026-09-29, **v2 2026-10-12**, arXiv 주석 "To appear in IEEE Symposium on Security and Privacy 2027".
  프로젝트에 주는 것: 전 세계 AIS에서 위조 의심 구간을 측정한 대규모 연구로, 위조 형태(원형, 직선, 수렴, 점프)와 지역 분포의 근거다. 쓰는 곳: reports의 실제 사건 규모(2,663척, 17,936 구간) 인용. 학회 판이 나오면 IEEE S&P 2027로 바꿔 인용한다.
- **C4** International Maritime Organization. (1972). *Convention on the International Regulations for Preventing Collisions at Sea, 1972 (COLREGs)*. [IMO 페이지](https://www.imo.org/en/About/Conventions/Pages/COLREG.aspx) (팀 링크 유효, HTTP 200). 오픈 액세스: 개요 페이지는 무료, 협약 본문 전문의 무료 공식 판은 확인 못함.
  프로젝트에 주는 것: 1972-10-20 채택, 1977-07-15 발효이고, IMO 페이지가 제13조(추월), 제14조(정면), 제15조(횡단), 제16조(피항선), 제17조(유지선)를 설명한다. 쓰는 곳: python/spoofguard/colreg.py(조우 판정, 위반 감시), avoidance.py(규칙 기반 회피, 제17조(b) 마지막 순간 동작). 개정: IMO 페이지는 1981, 1987, 1989 개정을 적는데 모두 제10조와 제8조 관련이라 팀이 쓰는 제13~17조는 바뀌지 않았다. 그 뒤 개정은 이 페이지에서 확인하지 못했다.
- **C5** Nomoto, K., Taguchi, T., Honda, K., & Hirano, S. (1957). On the steering qualities of ships. *International Shipbuilding Progress*, 4(35), 354-370. [doi:10.3233/ISP-1957-43504](https://doi.org/10.3233/ISP-1957-43504) (팀 링크 유효, 지금은 SAGE로 연결). 오픈 액세스: 확인 못함. 인용 450회. 정정, 철회: 없음.
  프로젝트에 주는 것: 타각에서 선회율로 가는 1차(및 2차) 조타 응답 모델의 원전이다. 쓰는 곳: python/spoofguard/dynamics.py의 "Nomoto 1차" 선회 모델과 PD 자동조타기.
- **C6** Page, E. S. (1954). Continuous Inspection Schemes. *Biometrika*, 41(1-2), 100-115. [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100) (팀 링크 유효, OUP로 연결). 오픈 액세스: 확인 못함. 인용 7,246회. 정정, 철회: 없음.
  프로젝트에 주는 것: CUSUM 누적합 검사의 원전이다. 쓰는 곳: python/spoofguard/detectors.py의 "겉보기 조류 CUSUM"(`g_t = max(0, g_{t-1} + d_t - δ)`)과 결합 탐지기. 최적성 근거는 R40(Lorden 1971)으로 보완한다.
- **C7** Wilson, E. B. (1927). Probable Inference, the Law of Succession, and Statistical Inference. *Journal of the American Statistical Association*, 22(158), 209-212. [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953) (팀 링크 유효, Taylor & Francis로 연결). 오픈 액세스: 확인 못함. 인용 6,515회. 정정, 철회: 없음.
  프로젝트에 주는 것: 이항 비율의 Wilson 점수 신뢰구간 원전이다. 쓰는 곳: python/spoofguard/calibrate.py의 wilson()(오경보율 구간), compare.py와 attacks.py의 탐지율 구간. 작은 비율에서 왜 Wilson인지는 R38로 보완한다.
- **C8** McNemar, Q. (1947). Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages. *Psychometrika*, 12(2), 153-157. [doi:10.1007/BF02295996](https://doi.org/10.1007/BF02295996) (팀 링크 유효, 지금은 Cambridge Core로 연결). 오픈 액세스: 확인 못함. 인용 6,919회. 정정, 철회: 없음.
  프로젝트에 주는 것: 짝지은 이진 결과의 차이 검정 원전이다. 쓰는 곳: python/spoofguard/compare.py의 mcnemar()(같은 시드에서 두 탐지기의 탐지, 오경보 비교, 정확 검정). mid-p 대안은 R37 참고.
- **C9** Holm, S. (1979). A Simple Sequentially Rejective Multiple Test Procedure. *Scandinavian Journal of Statistics*, 6, 65-70. [JSTOR 4615733](https://www.jstor.org/stable/4615733) (팀 링크 유효: 브라우저 요청에 HTTP 200, 다만 자동 읽기는 봇 확인 화면에 막힘). 서지 확인 경로: Crossref에는 기록이 없고, [OpenAlex W2121044470](https://api.openalex.org/works/W2121044470)에서 권 6, 쪽 65-70, 저자 Sture Holm을 확인했다. 오픈 액세스: 확인 못함. 인용 32,352회.
  프로젝트에 주는 것: 다중 비교에서 가족 오류율을 지키는 단계 하강 보정의 원전이다. 쓰는 곳: python/spoofguard/compare.py의 holm()(탐지기 짝 10개 비교). 주의: OpenAlex가 적은 DOI 10.2307/4615733은 doi.org에서 404이므로 DOI로 인용하지 않는다. 호수(흔히 6(2)로 적음)는 자동 확인하지 못했다.

### Inferences
- C6, C7, C8, C9는 원전만 인용하고 있어, 심사자가 "왜 이 방법인가"를 물으면 답할 현대 근거가 없다. R40(CUSUM 최적성), R38(Wilson 선택), R37과 R39(McNemar 변형과 ML 비교), R36(시뮬레이션 설계)을 짝으로 붙이면 보완된다(추론).
- C2, C3은 아직 동료 심사 전이거나 게재 예정이라, 보고서에서 수치를 인용할 때 버전 번호를 함께 적는 것이 안전하다(추론).

### Gaps
- SeaSpoofFinder(arXiv:2602.16257)는 지시대로 추천하지 않았다. arXiv에는 v2(2026-02-20)가 있고 주석에 논문이 말한 사이트가 더는 없다고 적혀 있다.
- Holm(1979)의 호수와 COLREG 1989년 이후 개정 이력은 자동 확인하지 못했다.

## 부록: 검증했지만 40편에서 뺀 후보

### Takeaway
모두 Crossref 또는 원문 페이지로 존재를 확인했지만, 위 40편과 내용이 겹치거나 관련이 약해 뺐다. 필요하면 바로 넣을 수 있다.

### Cited Findings
- Schmidt et al. (2016), A Survey and Analysis of the GNSS Spoofing Threat and Countermeasures, *ACM Computing Surveys* 48(4) ([doi:10.1145/2897166](https://doi.org/10.1145/2897166)): R1과 겹치는 개관.
- Williams, Basker, & Ward (2008), e-Navigation and the Case for eLoran, *Journal of Navigation* 61(3) ([doi:10.1017/S0373463308004748](https://doi.org/10.1017/S0373463308004748)): eLoran 정책 근거가 더 필요할 때.
- Kerns et al. (2014), Unmanned Aircraft Capture and Control Via GPS Spoofing, *Journal of Field Robotics* 31(4) ([doi:10.1002/rob.21513](https://doi.org/10.1002/rob.21513)): C1의 UAV판.
- Su et al. (2016), A Stealthy GPS Spoofing Strategy for Manipulating the Trajectory of an Unmanned Aerial Vehicle, *IFAC-PapersOnLine* 49(22) ([doi:10.1016/j.ifacol.2016.10.412](https://doi.org/10.1016/j.ifacol.2016.10.412)) 과 Ma et al. (2024), *IEEE TVT* 73(10) ([doi:10.1109/TVT.2024.3401856](https://doi.org/10.1109/TVT.2024.3401856)): R12와 같은 은밀 위조 계열.
- Khanafseh et al. (2014), GPS spoofing detection using RAIM with INS coupling, PLANS 2014 ([doi:10.1109/PLANS.2014.6851498](https://doi.org/10.1109/PLANS.2014.6851498)) 과 Mehra & Peschon (1971), *Automatica* 7(5) ([doi:10.1016/0005-1098(71)90028-8](https://doi.org/10.1016/0005-1098(71)90028-8)): R13-R15의 선행 연구.
- Liu, Lo, Blanch, & Walter (2024), GNSS Spoofing Detection and Localization Using ADS-B Data, ION GNSS+ 2024 ([doi:10.33012/2024.19749](https://doi.org/10.33012/2024.19749)): R22와 같은 군중 수집 방식의 최신판.
- Mekrache et al. (2026), GNSS Jamming and Spoofing Detection Using NMEA Data, ICL-GNSS 2026 ([doi:10.1109/ICL-GNSS70771.2026.11767838](https://doi.org/10.1109/ICL-GNSS70771.2026.11767838)): Jammertest 실측 자료로 NMEA 기반 ML 분류, R18 다음에 볼 최신 연구.
- Lee et al. (2021). A Novel GNSS Spoofing Detection Technique with Array Antenna-Based Multi-PRN Diversity. *Journal of Positioning, Navigation, and Timing* 10(3), 169쪽부터. [doi:10.11003/JPNT.2021.10.3.169](https://doi.org/10.11003/JPNT.2021.10.3.169). [KoreaScience](https://koreascience.or.kr/article/JAKO202125956285624.page). 국내 학술지의 배열 안테나 탐지다. 수신기 신호 수준이라 범위 밖이다.
- Thombre et al. (2022), Sensors and AI Techniques for Situational Awareness in Autonomous Ships: A Review, *IEEE T-ITS* 23(1) ([doi:10.1109/TITS.2020.3023957](https://doi.org/10.1109/TITS.2020.3023957)): 자율운항선 센서 개관.
- Benaïchouche et al. (2021), Unsupervised Reconstruction of Sea Surface Currents from AIS Maritime Traffic Data Using Trainable Variational Models, *Remote Sensing* 13(16) ([doi:10.3390/rs13163162](https://doi.org/10.3390/rs13163162)): R34의 후속, 무료 전문.
- Lai (1995), Sequential Changepoint Detection in Quality Control and Dynamical Systems, *JRSS B* 57(4) ([doi:10.1111/j.2517-6161.1995.tb02052.x](https://doi.org/10.1111/j.2517-6161.1995.tb02052.x)): R40을 넘는 순차 탐지 이론.
- Johansen, Perez, & Cristofaro (2016). Ship Collision Avoidance and COLREGS Compliance Using Simulation-Based Control Behavior Selection With Predictive Hazard Assessment. *IEEE T-ITS* 17(12). [doi:10.1109/TITS.2016.2551780](https://doi.org/10.1109/TITS.2016.2551780). 팀 회피기를 MPC형으로 바꿀 때 본다.
- Liu & Papadimitratos (2025), GNSS Spoofing Detection Based on Opportunistic Position Information, arXiv:2506.12580 ([arXiv](https://arxiv.org/abs/2506.12580)): 기회 신호와 관성 센서 결합 탐지, 동료 심사 전.

### Inferences
- 범위를 "독립 기준 추가"로 넓히기로 하면 Benaïchouche et al.과 Liu & Papadimitratos를, ML 탐지기를 키우기로 하면 Mekrache et al.을 먼저 올리면 된다(추론).

### Gaps
- 인용 수는 OpenAlex 기준이라 Google Scholar 값보다 작게 나온다. 이번 조사에서 Google Scholar는 쓰지 않았다.
