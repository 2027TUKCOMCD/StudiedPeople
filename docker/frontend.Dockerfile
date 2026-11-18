# Frontend: 뷰어 정적 파일을 nginx로 서빙하고, /api·/ws를 api(FastAPI)로 리버스 프록시한다.
# 브라우저는 계산하지 않으므로 시뮬레이터 코드(python/)는 이 이미지에 넣지 않는다.
FROM nginx:1.27.3-alpine

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf

WORKDIR /usr/share/nginx/html
COPY index.html ./
COPY src ./src
COPY data ./data
# api 주소(같은 출처의 /api)와 실시간 연결 주소(/ws)(개발 서버용 config.json을 덮어씀)
COPY docker/config.json ./config.json

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1/healthz"]
