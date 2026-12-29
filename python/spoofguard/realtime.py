"""한 척의 GPS, 자이로와 속력계 측정값을 탐지기에 한 번에 한 샘플씩 보낸다."""
from __future__ import annotations

from decimal import Decimal

import numpy as np

from . import ais, detectors, sim

MAX_STEPS = 300  # 한 메시지에서 따라잡을 수 있는 1초 스텝 수
_INTERVAL = Decimal(str(sim.DT))


def _number(name, value, low, high):
    # float로 바꾸기 전에 검사해야 아주 큰 JSON 정수도 오버플로 없이 거절한다.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{name} 값은 {low} 이상 {high} 이하의 숫자여야 합니다")
    return float(value)


class RealtimeSession:
    """첫 GPS 시각부터 1초 격자에 맞춰 한 척을 추적한다. 한 연결에서 순서대로 호출한다."""

    def __init__(self, *, params=None):
        self._detector = detectors.Detector(1, kind=sim.DEFAULT_DETECTOR, dt=sim.DT, params=params)
        self._last_t = None
        self._start = None
        self._est = None
        self._origin = None
        self._gyro = None
        self._speed = None

    def _position(self, gps):
        if gps is None:
            return np.full((1, 2), np.nan), self._origin
        if isinstance(gps, dict) and gps.keys() == {"x", "y"}:
            x = _number("gps.x", gps["x"], -10_000_000, 10_000_000)
            y = _number("gps.y", gps["y"], -10_000_000, 10_000_000)
            origin = None
        elif isinstance(gps, dict) and gps.keys() == {"lat", "lon"}:
            lat = _number("gps.lat", gps["lat"], -90, 90)
            lon = _number("gps.lon", gps["lon"], -180, 180)
            origin = self._origin or (lat, lon)
            x, y = ais.latlon_to_enu(lat, lon, *origin)
        else:
            raise ValueError("gps에는 x와 y 또는 lat와 lon을 한 쌍으로 보내세요")
        if self._detector.step and self._origin != origin:
            raise ValueError("한 연결에서 GPS 좌표 형식을 바꿀 수 없습니다")
        return np.array([[x, y]]), origin

    def _velocity(self):
        if self._gyro is None or self._speed is None:
            return np.zeros((1, 2))
        return self._speed * sim._unit(np.array([self._gyro]))

    def _steps(self, t):
        if self._last_t is not None and t <= self._last_t:
            raise ValueError("시각 t는 직전 샘플의 시각보다 커야 합니다")
        if self._start is None:
            return 1
        tick = int((t - self._start) // _INTERVAL)
        # 0.36 + 1은 1.3599999999999999다. 다음 경계의 십진 계산 결과나 발신 측의
        # float 덧셈 결과와 정확히 같을 때만 올린다. 순서 검사는 입력 시각 그대로 한다.
        next_tick = tick + 1
        if float(t) in (self._time(next_tick), float(self._start) + next_tick * sim.DT):
            tick = next_tick
        steps = tick + 1 - self._detector.step
        # t += 1을 반복하면 3.36 + 1처럼 같은 구간에 남을 수 있다. 직전 정상 입력을 기준으로만 보정한다.
        if steps == 0 and float(t) == float(self._last_t) + sim.DT:
            steps = 1
        if steps > MAX_STEPS:
            raise ValueError(f"한 번에 {MAX_STEPS}초까지만 진행할 수 있습니다. 새 연결로 시작하세요")
        return steps

    def _time(self, tick):
        return float(self._start + tick * _INTERVAL)

    def update(self, sample):
        """한 샘플을 검사한 뒤 최신 결과와 이번에 진행한 스텝 수를 돌려준다."""
        if not isinstance(sample, dict) or sample.keys() - {"t", "gps", "gyro", "speed"}:
            raise ValueError("샘플은 t, gps, gyro, speed만 담은 객체여야 합니다")
        # 0.14 + 1이 1.14보다 커지는 이진 부동소수점 오차를 피하려고 시간 격자만 십진수로 계산한다.
        t = Decimal(str(_number("t", sample.get("t"), 0, 10_000_000_000)))
        steps = self._steps(t)
        # 시뮬레이터의 자이로 잡음이 0도나 360도를 넘어도 원래 값으로 속도를 계산한다.
        gyro = self._gyro if sample.get("gyro") is None else _number("gyro", sample["gyro"], -720, 720)
        speed = self._speed if sample.get("speed") is None else _number("speed", sample["speed"], 0, 100)
        pos, origin = self._position(sample.get("gps"))

        # 여기부터 상태를 바꾼다. 비어 있던 초에는 직전까지 알던 속도만 쓰고 GPS는 끊김으로 둔다.
        det = self._detector
        if steps > 1:
            missing, velocity = np.full((1, 2), np.nan), self._velocity()
            for _ in range(steps - 1):
                det.update(self._time(det.step), missing, velocity)
        self._last_t, self._gyro, self._speed = t, gyro, speed
        if self._start is None:
            if sample.get("gps") is None:
                return {"t": float(t), "steps": 0, "est": None, "score": None, "alarm": False, "alarmT": None}
            self._start, self._origin = t, origin
        if steps:
            self._est = det.update(self._time(det.step), pos, self._velocity())[0]
        x, y = self._est
        now = self._time(det.step - 1)
        alarm = bool(det.alarmed[0])
        return {"t": now, "steps": steps, "est": {"x": float(x), "y": float(y)}, "score": float(det.score[0]),
                "alarm": alarm, "alarmT": float(det.alarm_t[0]) if alarm else None}
