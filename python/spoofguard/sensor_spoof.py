"""자이로와 속력계 위조: 설정 검사와 계산. 설명은 attacks.SENSOR_TYPES에 있다.

GPS 위조(sim.SPOOF_TYPES)와 따로 켤 수도 있고 함께 켤 수도 있다. 설정은 센서마다 하나씩이고, 적지 않은 센서는
위조하지 않는다. run_batch, simulate, 실험 설정(JSON), API가 같은 형식을 쓴다.

    {"gyro":  {"mode": "drift", "start": 120, "offset": 10, "rate": 0.05},
     "speed": {"mode": "jump", "start": 120, "scale": 0.1}}

- gyro.offset: 방향에 더하는 값(도). gyro.rate: 커지는 속도(도/s).
- speed.scale: 속력에 곱하는 눈금 오차(비율, 0.1이면 10% 크게 읽는다). speed.rate: 커지는 속도(1/s).
- mode: "jump"는 시작 시각에 한 번에, "drift"는 rate의 속도로 서서히 커져 정한 크기에서 멈춘다.
- start: 시작 시각(s). 적지 않으면 그 실행의 GPS 위조 시작 시각을 쓴다(GPS 위조가 없어도 그 시각이다).

측정값만 바꾼다. 실제 방향(ship.hdg)과 실제 속력(ship.u)은 그대로다. sim과 attacks가 함께 쓰므로 numpy 말고는
아무것도 불러오지 않는다(attacks는 sim을 불러오므로 이 계산을 attacks에 두면 서로 맞물린다).
"""
from __future__ import annotations

import math

import numpy as np

SENSORS = {
    "gyro": {"label": "자이로", "size": "offset", "max": 180.0, "unit": "도"},
    "speed": {"label": "속력계", "size": "scale", "max": 1.0, "unit": "비율"},
}
MODES = {"drift": "서서히", "jump": "한 번에"}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def normalize(spec, duration=None):
    """설정을 검사해 정리한 사본을 돌려준다. 꺼져 있으면(None) None. 잘못되면 ValueError(한국어).

    duration(s)을 주면 시작 시각이 실행 길이 안인지도 본다.
    """
    if spec is None:
        return None
    if not isinstance(spec, dict) or not spec:
        raise ValueError(f"sensor_spoof는 {', '.join(SENSORS)} 중 하나 이상을 적은 객체여야 합니다 (받은 값: {spec!r})")
    unknown = [str(k) for k in spec if k not in SENSORS]
    if unknown:
        raise ValueError(f"sensor_spoof에 알 수 없는 센서가 있습니다: {', '.join(unknown)} (가능: {', '.join(SENSORS)})")
    return {k: _normalize_one(k, spec[k], duration) for k in SENSORS if k in spec}


def _normalize_one(sensor, one, duration):
    info = SENSORS[sensor]
    size, where = info["size"], f"sensor_spoof.{sensor}"
    if not isinstance(one, dict):
        raise ValueError(f"{where}는 객체여야 합니다 (받은 값: {one!r})")
    allowed = ("mode", "start", size, "rate")
    unknown = [str(k) for k in one if k not in allowed]
    if unknown:
        raise ValueError(f"{where}에 알 수 없는 키가 있습니다: {', '.join(unknown)} (가능: {', '.join(allowed)})")
    mode = one.get("mode")
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError(f"{where}.mode는 {', '.join(MODES)} 중 하나여야 합니다 (받은 값: {mode!r})")
    v = one.get(size)
    if not _is_num(v) or v == 0 or abs(v) > info["max"]:
        raise ValueError(f"{where}.{size}은(는) 0이 아니고 크기가 {info['max']:g} 이하인 숫자({info['unit']})여야 합니다 "
                         f"(받은 값: {v!r})")
    out = {"mode": mode, "start": None, size: float(v)}
    start = one.get("start")
    if start is not None:
        if not _is_num(start) or start < 0:
            raise ValueError(f"{where}.start는 0 이상의 숫자(s)여야 합니다 (받은 값: {start!r})")
        if duration is not None and start >= duration:
            raise ValueError(f"{where}.start는 실행 길이 {duration:g} s보다 작아야 합니다 (받은 값: {start!r})")
        out["start"] = float(start)
    rate = one.get("rate")
    if mode == "drift":
        if not _is_num(rate) or rate <= 0:
            raise ValueError(f"{where}.rate는 0보다 큰 숫자({info['unit']}/s)여야 합니다 (받은 값: {rate!r})")
        out["rate"] = float(rate)
    elif rate is not None:
        raise ValueError(f"{where}.rate는 mode가 drift일 때만 씁니다")
    return out


def _start(one, default):
    return np.asarray(default if one["start"] is None else one["start"], dtype=float)


def amount(sensor, one, t, default_start):
    """시각 t(s)의 위조 크기. 시작 전에는 0이다. default_start는 start를 적지 않았을 때의 시작 시각(실행마다 하나)."""
    size = one[SENSORS[sensor]["size"]]
    dt = t - _start(one, default_start)
    if one["mode"] == "jump":
        return np.where(dt >= 0, size, 0.0)
    return math.copysign(1.0, size) * np.clip(one["rate"] * dt, 0.0, abs(size))


def apply(spec, t, default_start, hdg, spd):
    """시각 t에 쓰일 자이로 방향(도)과 속력계 속력(m/s)에 위조를 넣어 돌려준다. spec은 normalize의 결과다."""
    if "gyro" in spec:
        hdg = hdg + amount("gyro", spec["gyro"], t, default_start)
    if "speed" in spec:
        spd = spd * (1.0 + amount("speed", spec["speed"], t, default_start))
    return hdg, spd


def first_start(spec, default_start):
    """실행마다 센서 위조가 처음 시작하는 시각. default_start와 모양이 같다."""
    default = np.asarray(default_start, dtype=float)
    return np.min([np.broadcast_to(_start(one, default), default.shape) for one in spec.values()], axis=0)


def resolved(spec, default_start):
    """로그 meta에 남길 설정. 비워 둔 시작 시각을 실제 값으로 채운다."""
    return {k: {**one, "start": float(_start(one, default_start))} for k, one in spec.items()}


def describe(spec):
    """보고서에 쓸 한 줄 설명."""
    parts = []
    for k, one in spec.items():
        size = f"{one['offset']:+g}도" if k == "gyro" else f"{100 * one['scale']:+g}%"
        grow = (f", {one['rate']:g}도/s로" if k == "gyro" else f", {100 * one['rate']:g}%/s로") if one["mode"] == "drift" else ""
        start = "GPS 위조와 같은 때" if one["start"] is None else f"{one['start']:g} s"
        parts.append(f"{SENSORS[k]['label']} {size}({start}부터{grow} {MODES[one['mode']]})")
    return ", ".join(parts)
