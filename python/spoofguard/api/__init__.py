"""SpoofGuard Sim 세 계층 backend: api(FastAPI)·worker·PostgreSQL (docs/design-3tier.md).

시뮬레이터 핵심(sim.py 등)은 이 패키지에 의존하지 않는다. 이 패키지는 핵심을 감싸서 부르기만 한다.

    python -m spoofguard api --host 0.0.0.0 --port 8000      # HTTP·WebSocket api
    python -m spoofguard worker                              # 작업 큐 worker
    python -m spoofguard db migrate | import <결과 폴더>       # 스키마 적용, 명령줄 실험 결과 가져오기
"""
