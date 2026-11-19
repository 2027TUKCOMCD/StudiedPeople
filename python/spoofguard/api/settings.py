"""api·worker 설정. 모두 환경 변수로 받는다(비밀은 파일 경로로)."""
from __future__ import annotations

import dataclasses
import os

DEFAULT_DB = "host=db port=5432 dbname=spoofguard user=spoofguard"
DEFAULT_PASSWORD_FILE = "/run/secrets/db_password"
DEFAULT_PROOF_FILE = "/run/secrets/portal_identity_proof"
MIN_PROOF_LEN = 16


class SettingsError(RuntimeError):
    """설정이 잘못돼 시작할 수 없을 때(한국어 메시지)."""


def _int(name, default):
    v = os.environ.get(name, "").strip()
    if not v:
        return default
    try:
        return int(v)
    except ValueError:
        raise SettingsError(f"{name}은(는) 정수여야 합니다 (받은 값: {v!r})") from None


def _float(name, default):
    v = os.environ.get(name, "").strip()
    if not v:
        return default
    try:
        return float(v)
    except ValueError:
        raise SettingsError(f"{name}은(는) 수여야 합니다 (받은 값: {v!r})") from None


def _flag(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _read_secret(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return None


@dataclasses.dataclass(frozen=True)
class Settings:
    db: str                       # psycopg 연결 문자열(비밀번호 포함)
    store: str                    # 프레임·데이터셋·보고서 폴더
    dev_user: str | None          # 있으면 X-Portal-User 없는 요청을 이 이름으로 받는다(로컬 전용)
    proof: str | None             # 있으면 X-Portal-Proof가 이 값과 같아야 한다
    relay_file: str | None        # /ws로 중계할 NDJSON 파일
    static_dir: str | None        # 개발용: 이 폴더를 / 에 정적 파일로 붙인다
    allow_local: bool             # 재배포 불가 데이터로 만든 로컬 시나리오(oresund)를 허용
    cache_max_bytes: int          # sim_cache 합계 상한
    cache_max_age_days: int       # 이 기간 동안 안 열린 캐시는 지운다
    storage_warn_bytes: int       # DB + store가 이보다 크면 /api/health가 경고
    max_runs: int                 # 작업 하나의 실행 수 상한
    curve_sync_seeds: int         # 곡선을 바로 계산하는 시드 수 상한(넘으면 작업으로)
    simulate_per_s: float         # 사람마다 초당 계산 요청(캐시에 없는 simulate·curve) 수
    max_active_per_subject: int   # 사람마다 대기·실행 중인 작업 수
    max_queue: int                # 대기열 전체
    job_timeout_s: int            # 작업 하나의 최대 시간
    heartbeat_s: int              # worker가 살아 있음을 알리는 간격
    stale_s: int                  # 이 시간 넘게 heartbeat가 없으면 다른 worker가 되찾는다
    max_attempts: int             # 되찾아 다시 도는 횟수 상한(처음 포함)
    pool_size: int                # api의 계산 프로세스 수
    poll_s: float                 # worker가 대기열을 보는 간격
    admins: frozenset = frozenset()   # 탐지기 매개변수·ML 모델을 바꿀 수 있는 subject(비면 누구나)
    public_user: str | None = None    # 공개 모드: 모든 요청을 이 subject 하나로 받고 X-Portal-* 헤더는 믿지 않는다

    @property
    def max_body(self) -> int:
        return 64 * 1024


def load(require_db=True) -> Settings:
    db = os.environ.get("SPOOFGUARD_DB", DEFAULT_DB).strip()
    pw_file = os.environ.get("SPOOFGUARD_DB_PASSWORD_FILE", DEFAULT_PASSWORD_FILE)
    password = _read_secret(pw_file)
    if password:
        from psycopg.conninfo import make_conninfo

        db = make_conninfo(db, password=password)
    proof_file = os.environ.get("SPOOFGUARD_IDENTITY_PROOF_FILE", DEFAULT_PROOF_FILE)
    proof = _read_secret(proof_file) if proof_file else None
    if proof is not None and len(proof) < MIN_PROOF_LEN:
        raise SettingsError(f"Portal identity proof({proof_file})는 {MIN_PROOF_LEN}자 이상이어야 합니다")
    dev_user = os.environ.get("SPOOFGUARD_DEV_USER", "").strip() or None
    public_user = os.environ.get("SPOOFGUARD_PUBLIC_USER", "").strip() or None
    if public_user is not None:
        if proof:
            raise SettingsError("SPOOFGUARD_PUBLIC_USER(공개 모드)와 Portal identity proof는 함께 쓸 수 없습니다. 하나만 정하세요")
        if len(public_user) > 64 or any(ord(c) < 33 for c in public_user):
            raise SettingsError("SPOOFGUARD_PUBLIC_USER는 공백 없는 64자 이하여야 합니다")
    if require_db and not db:
        raise SettingsError("SPOOFGUARD_DB가 비어 있습니다")
    return Settings(
        db=db,
        store=os.environ.get("SPOOFGUARD_STORE", "/store"),
        dev_user=dev_user,
        proof=proof or None,
        relay_file=os.environ.get("SPOOFGUARD_RELAY_FILE", "").strip() or None,
        static_dir=os.environ.get("SPOOFGUARD_STATIC_DIR", "").strip() or None,
        allow_local=_flag("SPOOFGUARD_ALLOW_LOCAL_SCENARIOS"),
        cache_max_bytes=_int("SPOOFGUARD_CACHE_MAX_BYTES", 1 << 30),
        cache_max_age_days=_int("SPOOFGUARD_CACHE_MAX_AGE_DAYS", 30),
        storage_warn_bytes=_int("SPOOFGUARD_STORAGE_WARN_BYTES", 5 << 30),
        max_runs=_int("SPOOFGUARD_MAX_RUNS", 200_000),
        curve_sync_seeds=_int("SPOOFGUARD_CURVE_SYNC_SEEDS", 100),
        simulate_per_s=_float("SPOOFGUARD_SIMULATE_PER_S", 2.0),
        max_active_per_subject=_int("SPOOFGUARD_MAX_ACTIVE_JOBS", 2),
        max_queue=_int("SPOOFGUARD_MAX_QUEUE", 20),
        job_timeout_s=_int("SPOOFGUARD_JOB_TIMEOUT_S", 3600),
        heartbeat_s=_int("SPOOFGUARD_HEARTBEAT_S", 10),
        stale_s=_int("SPOOFGUARD_STALE_S", 120),
        max_attempts=_int("SPOOFGUARD_MAX_ATTEMPTS", 3),
        pool_size=_int("SPOOFGUARD_POOL", 2),
        poll_s=_float("SPOOFGUARD_POLL_S", 1.0),
        admins=frozenset(a.strip() for a in os.environ.get("SPOOFGUARD_ADMINS", "").split(",") if a.strip()),
        public_user=public_user,
    )
