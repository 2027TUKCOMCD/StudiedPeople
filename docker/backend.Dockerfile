# Backend(선택, compose의 relay 프로필): 브라우저 밖 프로그램이 쓰는 NDJSON 파일을 WebSocket으로 생중계하는 서버
# (python -m spoofguard serve --follow). 호스트로 포트를 열지 않는다. Frontend(nginx)가 같은 내부 네트워크에서 /ws로 이어 준다.
FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY python/requirements.txt python/requirements-server.txt ./
RUN pip install -r requirements.txt -r requirements-server.txt

COPY python/spoofguard ./spoofguard
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin spoofguard
USER 10001

# 문서용. 실제로 호스트에 묶지는 않는다(compose.yaml 참고).
EXPOSE 8766
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8766), 2).close()"]
# 컨테이너 안에서는 0.0.0.0에 묶어야 내부 네트워크의 nginx가 닿는다. 인증이 없으므로 이 포트를 publish하지 않는다.
# 중계할 파일은 /relay에 읽기 전용으로 붙인다(compose.yaml).
CMD ["python", "-m", "spoofguard", "serve", "--host", "0.0.0.0", "--port", "8766", "--follow", "/relay/run.ndjson"]
