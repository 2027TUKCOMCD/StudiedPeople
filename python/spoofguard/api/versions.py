"""코드 버전과 캐시 키.

code_version은 시뮬레이터 결과를 바꿀 수 있는 파일(python/spoofguard의 *.py, AIS 샘플, 해도)의 내용 해시다.
git 커밋 대신 내용 해시를 쓰면 작업 트리가 깨끗하지 않아도(-dirty) 캐시할 수 있고, 같은 코드면 어디서든 같은 값이 나온다.
탐지기 매개변수(detector_params.json)와 ML 모델(ml_model.json)은 DB의 param_sets·models로 따로 버전을 매기므로 빼고,
api·worker·중계 서버처럼 결과에 영향이 없는 코드도 뺀다.
"""
from __future__ import annotations

import fnmatch
import functools
import hashlib
import json
import os

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SKIP_FILES = {"__main__.py", "server.py", "worker.py", "realtime.py", "detector_params.json", "ml_model.json"}
_DATA_DIRS = {"samples": "*.csv", "charts": "*.json"}
_SKIP_PATTERNS = ("samples/oresund_*",)   # 재배포하지 않는 DMA 표본: 서버에 없으므로 해시에서도 뺀다


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj) -> str:
    return sha256_text(canonical(obj))


def code_files(pkg_dir=PKG_DIR):
    out = []
    for name in sorted(os.listdir(pkg_dir)):
        if name.endswith(".py") and name not in _SKIP_FILES:
            out.append(name)
    for sub, pattern in _DATA_DIRS.items():
        d = os.path.join(pkg_dir, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            rel = f"{sub}/{name}"
            if fnmatch.fnmatch(name, pattern) and not any(fnmatch.fnmatch(rel, p) for p in _SKIP_PATTERNS):
                out.append(rel)
    return out


@functools.lru_cache(maxsize=None)
def code_version(pkg_dir=PKG_DIR) -> str:
    """환경 변수 SPOOFGUARD_CODE_VERSION이 있으면 그 값, 없으면 시뮬레이터 파일 내용의 sha256 앞 16자."""
    forced = os.environ.get("SPOOFGUARD_CODE_VERSION", "").strip()
    if forced:
        return forced
    h = hashlib.sha256()
    for rel in code_files(pkg_dir):
        with open(os.path.join(pkg_dir, rel), "rb") as fh:
            data = fh.read()
        h.update(rel.encode("utf-8") + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()[:16]


def git_commit() -> str | None:
    """이미지를 만들 때 넣은 git 커밋(표시용). 캐시 키에는 쓰지 않는다."""
    return os.environ.get("SPOOFGUARD_GIT_COMMIT", "").strip() or None


def cache_key(kind: str, params: dict, code: str, params_sha: str | None, model_sha: str | None) -> str:
    """sha256(kind, 정렬한 매개변수 JSON, code_version, 탐지기 매개변수 sha256, 모델 sha256)."""
    return sha256_text(canonical([kind, params, code, params_sha or "", model_sha or ""]))
