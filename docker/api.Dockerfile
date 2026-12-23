# api·worker 공용 이미지: 시뮬레이터(python/spoofguard) + FastAPI api + 작업 worker.
#   api:    python -m spoofguard api --host 0.0.0.0 --port 8000   (기본 CMD)
#   worker: python -m spoofguard worker
#   DB:     python -m spoofguard db migrate | import <outdir>
# 호스트로 포트를 열지 않는다. frontend(nginx)가 내부 네트워크(backend-net)에서 /api, /ws를 이어 준다.
FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY python/requirements.txt python/requirements-api.txt ./
RUN pip install -r requirements.txt -r requirements-api.txt

# 시뮬레이터 코드·AIS 샘플(재배포 불가 oresund_*는 .dockerignore로 뺀다)·DB 마이그레이션
COPY python/spoofguard ./spoofguard
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin spoofguard \
 && mkdir -p /store \
 && chown 10001:10001 /store

# 화면에 보이는 커밋(표시용). 계산 결과의 버전은 코드 파일 내용의 해시(code_version)로 따로 매긴다.
ARG GIT_COMMIT=unknown
ENV SPOOFGUARD_GIT_COMMIT=${GIT_COMMIT} \
    SPOOFGUARD_STORE=/store

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=6 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"]
CMD ["python", "-m", "spoofguard", "api", "--host", "0.0.0.0", "--port", "8000"]
