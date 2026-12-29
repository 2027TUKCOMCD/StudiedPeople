"""GPS와 속력계·자이로로 계산한 속도·선회율의 잔차.

GPS 쪽 속도는 GPS 위치에서, 속력계·자이로 쪽 속도는 vel_meas(속력계와 자이로로 잰 속도)를 쌓아 만든 위치에서
같은 방식(gps_motion.GpsMotion)으로 계산한다. 양쪽이 같은 창을 써서 변침 때 창 양 끝을 잇는 직선 거리로 재는 오차도
같이 생겨 서로 상쇄된다(docs/ADR/0002).

GPS 속도는 땅에 대한 속도이고 속력계는 물에 대한 속도라서, 그냥 빼면 조류가 잔차에 그대로 들어온다.
그래서 GPS 속도에서 기준 조류를 먼저 뺀다.

좌표와 부호는 gps_motion.py와 같다. 속도의 단위는 m/s, 선회율은 오른쪽으로 돌 때 양수이고 단위는 도/s다.
"""
from __future__ import annotations

import numpy as np

from .gps_motion import GpsMotion


class SpeedResidual:
    """속도 잔차 = (|GPS 속도 − 기준 조류| − |vel_meas 속도|) 를 정상 구간의 평균과 표준편차로 정규화한 값.

    실행 R개를 한꺼번에 계산한다. update를 스텝마다 부른다. 쓸 수 없는 스텝은 nan이고,
    쓸 수 있는지는 usable로 따로 돌려준다.

    mean, std는 위조 없는 정상 구간에서 같은 잔차로 구한 값이다(구하는 방법은 #18).
    기본값 0, 1이면 정규화하지 않은 잔차(m/s)다. 정상 구간 값을 구할 때 이 기본값으로 쓴다.
    """

    def __init__(self, runs, dt=1.0, window_s=10.0, mean=0.0, std=1.0):
        if not np.all(np.asarray(std) > 0.0):
            raise ValueError("표준편차는 0보다 커야 한다")
        self.dt = dt
        self.mean = mean
        self.std = std
        self.gps = GpsMotion(runs, dt, window_s)     # GPS 위치용
        self.meas = GpsMotion(runs, dt, window_s)    # vel_meas를 쌓은 위치용. 같은 창을 쓴다
        self.window_s = self.gps.window_s
        # vel_meas를 쌓은 위치. 처음 위치는 0이고, 값 자체는 쓰지 않는다. 창 안의 차이만 쓴다.
        self.meas_pos = np.zeros((runs, 2))

    def update(self, gps, vel_meas, c_slow=None, gps_ok=None):
        """gps (R, 2) 동·북 위치(m), vel_meas (R, 2) 속도(m/s), c_slow (R, 2) 기준 조류(m/s, 없으면 0),
        gps_ok (R,) 이 스텝에 GPS가 들어왔는지.

        돌려주는 값: residual (R,), usable (R,) bool.
        속력계·자이로는 GPS처럼 끊기지 않는다. GPS가 끊기면 GPS 쪽이 쓸 수 없어서 잔차도 쓸 수 없다.
        """
        self.meas_pos = self.meas_pos + np.asarray(vel_meas, dtype=float) * self.dt
        _, gps_vel, gps_use = self.gps.update(gps, gps_ok)
        _, meas_vel, meas_use = self.meas.update(self.meas_pos)
        if c_slow is not None:
            gps_vel = gps_vel - np.asarray(c_slow, dtype=float)
        usable = gps_use[:, 0] & meas_use[:, 0]       # [:, 0]이 속도(1은 선회율)
        raw = np.hypot(*gps_vel.T) - np.hypot(*meas_vel.T)
        return np.where(usable, (raw - self.mean) / self.std, np.nan), usable

class TurnRateResidual:
    """선회율 잔차 = (GPS 선회율 − 자이로 선회율) 을 정상 구간의 평균과 표준편차로 정규화한 값. 단위는 정규화 전 도/s.

    GPS 쪽은 GPS 위치에서, 자이로 쪽은 vel_meas를 쌓아 만든 위치에서 같은 창으로 계산한다(docs/ADR/0002).
    실행 R개를 한꺼번에 계산하고, update를 스텝마다 부른다. 쓸 수 없는 스텝은 nan이고 usable로 따로 돌려준다.

    조류: GPS 침로에는 조류가 섞이고 자이로에는 없다. 직진하면 둘의 차이가 일정해서 선회율에는 안 보이지만,
    변침하면 GPS 침로가 도는 속도가 달라져 위조가 없어도 잔차가 생긴다(5도/s로 돌고 조류 1.0, 0.5 m/s면 최대 1.1도/s).
    그래서 GPS 위치에서 기준 조류를 쌓은 값(c_slow × dt의 누적합)을 먼저 뺀다. 속도 잔차(SpeedResidual)가
    GPS 속도에서 기준 조류를 빼는 것과 같은 방식이다.

    mean, std는 위조 없는 정상 구간에서 같은 잔차로 구한 값이다(구하는 방법은 residual_baseline.py).
    기본값 0, 1이면 정규화하지 않은 잔차(도/s)다.
    """

    def __init__(self, runs, dt=1.0, window_s=10.0, mean=0.0, std=1.0):
        if not np.all(np.asarray(std) > 0.0):
            raise ValueError("표준편차는 0보다 커야 한다")
        self.dt = dt
        self.mean = mean
        self.std = std
        self.gps = GpsMotion(runs, dt, window_s)     # GPS 위치용
        self.gyro = GpsMotion(runs, dt, window_s)    # vel_meas를 쌓은 위치용. 같은 창을 쓴다
        self.window_s = self.gps.window_s
        # 쌓은 위치들. 처음 위치는 0이고, 값 자체는 쓰지 않는다. 창 안의 차이만 쓴다.
        self.gyro_pos = np.zeros((runs, 2))      # vel_meas를 쌓은 위치
        self.current_pos = np.zeros((runs, 2))   # 기준 조류를 쌓은 위치

    def update(self, gps, vel_meas, c_slow=None, gps_ok=None):
        """gps (R, 2) 동·북 위치(m), vel_meas (R, 2) 속도(m/s), c_slow (R, 2) 기준 조류(m/s, 없으면 0),
        gps_ok (R,) 이 스텝에 GPS가 들어왔는지.

        돌려주는 값: residual (R,), usable (R,) bool.
        자이로는 GPS처럼 끊기지 않는다. GPS가 끊기면 GPS 쪽이 쓸 수 없어서 잔차도 쓸 수 없다.
        """
        self.gyro_pos = self.gyro_pos + np.asarray(vel_meas, dtype=float) * self.dt
        if c_slow is not None:
            # GPS가 끊긴 스텝에도 조류는 쌓는다. 창은 위치 차이만 쓰므로 끊긴 뒤에도 어긋나지 않는다
            self.current_pos = self.current_pos + np.asarray(c_slow, dtype=float) * self.dt
        gps_rate, _, gps_use = self.gps.update(np.asarray(gps, dtype=float) - self.current_pos, gps_ok)
        gyro_rate, _, gyro_use = self.gyro.update(self.gyro_pos)
        usable = gps_use[:, 1] & gyro_use[:, 1]       # [:, 1]이 선회율(0은 속도)
        raw = gps_rate - gyro_rate
        return np.where(usable, (raw - self.mean) / self.std, np.nan), usable    