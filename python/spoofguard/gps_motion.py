"""GPS 위치에서 계산한 선회율과 속도.

자이로·속력계 값과 같은 종류의 값(선회율 도/s, 속도 m/s)을 GPS 위치에서 구해 둔다.
선회율 잔차와 속도 잔차가 이 값을 쓴다.

좌표는 sim.py와 같다. x = 동(m), y = 북(m), 침로는 북쪽 기준 시계 방향(도).
그래서 선회율은 오른쪽으로 돌 때 양수다(dynamics.py의 rot와 같은 부호).
"""
from __future__ import annotations

import numpy as np


def _wrap180(d):
    """각도 차이를 -180 ~ 180도로 접는다. 359도에서 0도로 넘어가도 값이 튀지 않게 한다."""
    return (d + 180.0) % 360.0 - 180.0


class GpsMotion:
    """최근 GPS 위치를 모아 두고 한 스텝마다 선회율과 속도를 계산한다.

    속도는 창 길이만큼 떨어진 두 위치의 차이를 걸린 시간으로 나눈다.
    선회율은 이어진 두 창의 침로 차이를 두 창의 가운데 사이의 시간으로 나눈다.
    그래서 속도는 창 하나, 선회율은 창 두 개 분량의 위치가 필요하다.
    """

    def __init__(self, runs, dt=1.0, window_s=10.0):
        if window_s < dt:
            raise ValueError(f"창 길이({window_s} s)는 스텝 간격({dt} s)보다 길어야 한다")
        self.dt = dt
        self.n = int(round(window_s / dt))          # 창 하나가 차지하는 스텝 수
        self.window_s = self.n * dt                 # 스텝 수로 맞춘 실제 창 길이(s)
        # 위치 이력. 맨 오른쪽(-1)이 지금이고, 왼쪽으로 한 칸 갈수록 한 스텝 전이다. 창 두 개 + 1칸.
        self.buf = np.full((runs, 2 * self.n + 1, 2), np.nan)
        # 끊기지 않고 이어서 받은 위치 수. GPS가 끊기면 0으로 돌아간다.
        self.run_len = np.zeros(runs, dtype=int)

    def update(self, gps, gps_ok=None):
        """위치 한 스텝을 넣고 (선회율, 속도, 쓸 수 있는지)를 돌려준다. 첫 축은 모두 실행 번호다.

        gps: (실행 수, 2) 동, 북(m). gps_ok: (실행 수,) 참이면 이 위치를 쓸 수 있다. 없으면 모두 쓴다.
        돌려주는 값
          rate:   (실행 수,) 선회율(도/s). 쓸 수 없으면 nan
          vel:    (실행 수, 2) 속도(동, 북 m/s). 쓸 수 없으면 nan
          usable: (실행 수, 2) 불리언. [:, 0]은 속도, [:, 1]은 선회율을 쓸 수 있는지
        """
        gps = np.asarray(gps, dtype=float)
        ok = np.isfinite(gps).all(axis=1)
        if gps_ok is not None:
            ok &= np.asarray(gps_ok, dtype=bool)

        # 가장 오래된 위치를 밀어내고 새 위치를 맨 끝에 넣는다. 끊긴 위치는 nan으로 넣어 둔다.
        self.buf[:, :-1] = self.buf[:, 1:]
        self.buf[:, -1] = np.where(ok[:, None], gps, np.nan)
        self.run_len = np.where(ok, self.run_len + 1, 0)

        n = self.n
        now, mid, old = self.buf[:, -1], self.buf[:, -1 - n], self.buf[:, 0]
        # 창 안에서 한 번도 끊기지 않았을 때만 쓴다. 속도는 창 하나, 선회율은 창 두 개가 다 차야 한다.
        vel_ok = self.run_len >= n + 1
        rate_ok = self.run_len >= 2 * n + 1

        with np.errstate(invalid="ignore"):
            span = n * self.dt
            vel = (now - mid) / span                                   # 최근 창의 속도
            prev_vel = (mid - old) / span                              # 그 앞 창의 속도
            # 침로 = 북쪽 기준 시계 방향. atan2(동, 북)
            course = np.degrees(np.arctan2(vel[:, 0], vel[:, 1]))
            prev_course = np.degrees(np.arctan2(prev_vel[:, 0], prev_vel[:, 1]))
            # 두 창의 가운데는 창 길이만큼 떨어져 있다
            rate = _wrap180(course - prev_course) / span

        vel = np.where(vel_ok[:, None], vel, np.nan)
        rate = np.where(rate_ok, rate, np.nan)
        return rate, vel, np.stack([vel_ok, rate_ok], axis=1)