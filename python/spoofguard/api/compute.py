"""계산 프로세스(api의 프로세스 풀, worker의 작업 프로세스) 안에서 도는 함수.

탐지기 매개변수와 ML 모델은 DB의 활성 버전(또는 작업에 기록한 버전)을 받아 이 프로세스의 모듈 상태에 넣는다.
detectors.PARAMS는 모두가 속성으로 읽으므로 같은 dict를 제자리에서 바꾸고, ML 모델은 ml.load_model의 캐시를 바꾼다.
"""
from __future__ import annotations

import copy
import gzip
import json

GZIP_LEVEL = 6
_applied = {"params": None, "model": None}


def merge_params(saved: dict) -> dict:
    """detectors.load_params와 같은 규칙으로 저장된 매개변수를 기본값 위에 덮는다."""
    from .. import detectors

    params = json.loads(json.dumps(detectors._FALLBACK))
    for key in ("budget", "seeds", "profile", "validation"):
        if key in saved:
            params[key] = saved[key]
    for kind in detectors.TYPES:
        params[kind].update(saved.get(kind, {}) or {})
    return params


def apply_versions(versions: dict | None) -> None:
    """versions = {"params": {"sha256", "body"} | None, "model": {"sha256", "weights"} | None}."""
    if not versions:
        return
    from .. import detectors, ml

    p = versions.get("params")
    if p and p["sha256"] != _applied["params"]:
        merged = merge_params(p["body"])
        detectors.PARAMS.clear()
        detectors.PARAMS.update(merged)
        _applied["params"] = p["sha256"]
    m = versions.get("model")
    msha = m["sha256"] if m else "none"
    if msha != _applied["model"]:
        ml._cache[ml.MODEL_FILE] = ml._prepare(copy.deepcopy(m["weights"])) if m else None
        _applied["model"] = msha


def gz_json(obj) -> bytes:
    from .. import to_json

    return gzip.compress(to_json(obj).encode("utf-8"), GZIP_LEVEL)


def simulate_gz(params: dict, versions: dict | None) -> bytes:
    """로그 v2(simulate_json과 같은 내용)를 gzip으로 돌려준다(프로세스 사이로 넘기는 양을 줄인다)."""
    from .. import sim

    apply_versions(versions)
    return gz_json(sim.simulate(**params))


def curve_gz(params: dict, versions: dict | None) -> bytes:
    from .. import sweep

    apply_versions(versions)
    return gz_json(sweep.limit_curve(**params))


def warm() -> bool:
    """프로세스를 미리 띄워 numpy·시뮬레이터 모듈을 불러 둔다."""
    from .. import sim  # noqa: F401

    return True
