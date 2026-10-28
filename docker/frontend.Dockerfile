# Frontend: 뷰어 정적 파일을 nginx로 서빙하고, /ws를 Backend WebSocket 서버로 리버스 프록시한다.
FROM nginx:1.27.3-alpine

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf

WORKDIR /usr/share/nginx/html
COPY index.html ./
COPY src ./src
COPY data ./data
# 브라우저 안 Python(Pyodide 워커)이 읽는 시뮬레이터 코드와 AIS 샘플, 탐지기 보정값, ML 가중치
COPY python/spoofguard/*.py python/spoofguard/detector_params.json python/spoofguard/ml_model.json ./python/spoofguard/
COPY python/spoofguard/samples ./python/spoofguard/samples
COPY python/spoofguard/charts ./python/spoofguard/charts
# 실시간 연결 기본 주소를 같은 출처의 /ws로 바꾼다(개발 서버용 config.json을 덮어씀).
COPY docker/config.json ./config.json

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1/healthz"]
