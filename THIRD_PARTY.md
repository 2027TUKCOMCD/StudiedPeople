# 제3자 구성 요소와 자료

이 저장소의 코드는 MIT 라이선스다([LICENSE](LICENSE)). 아래 구성 요소와 자료는 각자의 조건을 따른다. 저장소에는 아래 자료만 들어 있고, 라이브러리는 설치할 때 받는다.

## 저장소에 든 자료

| 자료 | 위치 | 출처 | 조건 |
|---|---|---|---|
| 실제 해도 격자(뉴욕항 내항, 금문교) | `python/spoofguard/charts/nyc_upper_bay.json`, `sf_golden_gate.json` | NOAA Electronic Navigational Charts(ENC Direct to GIS)를 격자로 구운 것 | 미국 정부 저작물(퍼블릭 도메인). 항해용이 아니다(파일의 `notForNavigation`) |
| AIS 샘플(뉴욕항 내항, 금문교) | `python/spoofguard/samples/nyc_upper_bay.csv`, `sf_golden_gate.csv` | NOAA MarineCadastre AIS, 2023-06-01 일별 파일에서 자른 것 | 미국 정부 자료(퍼블릭 도메인) |
| 가상 AIS 샘플(부산항 접근) | `python/spoofguard/samples/busan_approach.csv` | 이 프로젝트가 만든 가상 자료 | MIT |
| 미리 계산한 리플레이, 곡선, 공격 카탈로그 | `data/` | 이 저장소의 시뮬레이터가 위 자료로 만든 결과 | MIT |

덴마크 해사청(DMA) AIS로 만드는 외레순 표본(`samples/oresund_*.csv`)은 이용 조건을 확인하지 못해 저장소에 넣지 않는다. 직접 받은 일별 파일로 `python/tools/dma_sample.py`를 실행해 만든다.

## 실행할 때 받는 라이브러리

버전은 2026-12-10에 시험한 판이다. 라이선스는 설치한 패키지의 메타데이터에서 옮겼다.

| 구성 요소 | 버전 | 쓰는 곳 | 라이선스 |
|---|---|---|---|
| numpy | 2.4.6 | 시뮬레이터 핵심 | BSD-3-Clause(번들 구성 요소: 0BSD, MIT, Zlib, CC0-1.0) |
| websockets | 17.3 | 실시간 중계 | BSD-3-Clause |
| FastAPI | 0.115.6 | api 서버 | MIT |
| Starlette | 0.41.3 | api 서버(FastAPI가 씀) | BSD-3-Clause |
| Pydantic | 2.14.3 | api 서버(FastAPI가 씀) | MIT |
| Uvicorn | 0.34.0 | api 서버 | BSD-3-Clause |
| psycopg, psycopg-pool | 3.2.3, 3.2.4 | api 서버와 worker의 PostgreSQL 연결 | LGPL-3.0 |
| three.js | 0.170.0 | 화면의 3D 장면(jsDelivr CDN에서 읽음) | MIT |
| Playwright Test | 1.63.0 | 화면 E2E 시험(개발용) | Apache-2.0 |
| pytest | 설치한 판 | Python 시험(개발용) | MIT |

psycopg는 LGPL-3.0이다. 이 프로젝트는 psycopg를 고치지 않고 설치한 패키지를 그대로 불러 쓴다.

## 컨테이너 이미지

`compose.yaml`과 `compose.portal.yaml`은 PostgreSQL, nginx, Python 공식 이미지와 `ghcr.io/gosuda/portal-tunnel`(공개 배포 터널)을 받아 쓴다. 이 이미지들은 저장소에 들어 있지 않고, 각 이미지의 조건을 따른다.
