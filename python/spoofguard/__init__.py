"""SpoofGuard Sim: 무인선박 GPS 스푸핑 내성 검증 시뮬레이터."""
import json

from .sim import SCENARIOS, SPOOF_TYPES, simulate
from .sweep import limit_curve

DEFAULT_SEED = 3


def to_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def simulate_json(**kwargs):
    """브라우저(Pyodide)에서 부르는 진입점. 결과를 JSON 문자열로 돌려준다."""
    return to_json(simulate(**kwargs))


def limit_curve_json(**kwargs):
    return to_json(limit_curve(**kwargs))


__all__ = ["SCENARIOS", "SPOOF_TYPES", "DEFAULT_SEED", "simulate", "limit_curve",
           "simulate_json", "limit_curve_json", "to_json"]
