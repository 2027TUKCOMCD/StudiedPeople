"""자선 운동 모델(3자유도 간이): 타 → 선회(Nomoto 1차) → 침로, 전진 속력 지연, 바람 압류.

    T·r' + r = K·δ               (r: 선회율 °/s, δ: 타각 °)
    δ는 ±rudder_max, 초당 rudder_rate 이내로만 움직인다(타기 한계).
    u' = (u_목표 − u) / tau_u     (u: 대수 속력, 선회와 맞바람에 따라 목표가 줄어든다)
    대지 속도 = u·선수 방향 + 압류(바람의 선체 옆 방향 성분 × leeway) + 조류(바깥에서 더함)

자동조타기는 침로 명령에 대한 PD 제어(타각 = Kp·침로 오차 − Kd·선회율)다.
기본값은 길이 40 m, 6 m/s(11.7 kn) 선박: 전타 때 정상 선회율 약 4°/s(선회 지름 약 3배 선장),
선회 지연 T 13 s, Kp 2·Kd 20으로 감쇠비 약 1. 실행 R개를 numpy 배열로 한꺼번에 계산한다.
"""
from __future__ import annotations

import numpy as np

DEFAULT_PARAMS = {
    "length": 40.0,        # m
    "draft": 3.0,          # m
    "K": 0.12,             # 1/s, 타각 1°당 정상 선회율(°/s)
    "T": 13.0,             # s, 선회 지연
    "rudder_max": 35.0,    # °
    "rudder_rate": 2.3,    # °/s (IMO: 35°→30° 28초 이내)
    "kp": 2.0,             # 자동조타기 비례 이득(° 타각 / ° 침로 오차)
    "kd": 20.0,            # 자동조타기 미분 이득(° 타각 / °/s 선회율)
    "u_cmd": 6.0,          # m/s, 명령 속력(대수)
    "tau_u": 40.0,         # s, 속력 지연
    "turn_loss": 0.25,     # 전타 정상 선회 때 속력이 줄어드는 비율
    "leeway": 0.025,       # 바람 옆 성분 1 m/s당 압류 속도(m/s)
    "headwind_loss": 0.01, # 맞바람 1 m/s당 속력 손실(m/s)
    "stop_tau": 15.0,      # s, 충돌 뒤 감속 시간상수
    "aground_tau": 4.0,    # s, 좌초 뒤 감속 시간상수
}


def _unit(hdg_deg):
    h = np.radians(hdg_deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def _wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


class ShipDynamics:
    """실행 R개의 자선. hdg(°), rot(°/s), rudder(°), u(m/s, 대수)를 상태로 가진다."""

    def __init__(self, n_runs, hdg0, params=None):
        self.p = dict(DEFAULT_PARAMS, **(params or {}))
        r = n_runs
        self.hdg = np.broadcast_to(np.asarray(hdg0, dtype=float), (r,)).copy()
        self.rot = np.zeros(r)
        self.rudder = np.zeros(r)
        self.u = np.full(r, self.p["u_cmd"])
        self.rot_max = self.p["K"] * self.p["rudder_max"]
        self.leeway_vel = np.zeros((r, 2))

    def step(self, dt, hdg_cmd, wind, collided=None, aground=None):
        """한 스텝 진행. 바람(불어 가는 쪽 속도 벡터, (R, 2))을 받아 대수 속도 + 압류(조류 제외, (R, 2))를 돌려준다.

        collided인 실행은 조타를 멈추고 감속, aground인 실행은 빨리 멈추고 압류도 없다.
        """
        p, r = self.p, self.hdg.size
        collided = np.zeros(r, dtype=bool) if collided is None else np.asarray(collided, dtype=bool)
        aground = np.zeros(r, dtype=bool) if aground is None else np.asarray(aground, dtype=bool)
        stopped = collided | aground

        # 자동조타기(PD) → 타기(한계·속도 제한) → 선회(Nomoto 1차)
        err = _wrap180(np.asarray(hdg_cmd, dtype=float) - self.hdg)
        cmd = np.clip(p["kp"] * err - p["kd"] * self.rot, -p["rudder_max"], p["rudder_max"])
        cmd = np.where(stopped, 0.0, cmd)
        self.rudder = self.rudder + np.clip(cmd - self.rudder, -p["rudder_rate"] * dt, p["rudder_rate"] * dt)
        gain = np.where(stopped, 0.0, p["K"])
        self.rot = self.rot + (gain * self.rudder - self.rot) / p["T"] * dt
        self.hdg = (self.hdg + self.rot * dt) % 360.0

        # 속력: 선회·맞바람으로 목표가 줄고, 충돌·좌초하면 멈춘다
        e = _unit(self.hdg)
        n = np.stack([e[:, 1], -e[:, 0]], axis=1)            # 우현 쪽 법선
        w = np.asarray(wind, dtype=float)
        headwind = np.maximum(0.0, -(w * e).sum(axis=1))
        target = (p["u_cmd"] - p["headwind_loss"] * headwind) * (1.0 - p["turn_loss"] * (self.rot / self.rot_max) ** 2)
        tau = np.where(aground, p["aground_tau"], np.where(collided, p["stop_tau"], p["tau_u"]))
        target = np.where(stopped, 0.0, target)
        self.u = np.maximum(0.0, self.u + (target - self.u) / tau * dt)

        # 압류: 바람의 옆 성분이 선체를 밀어낸다(멈춘 배도 표류, 좌초한 배는 움직이지 않음)
        side = (w * n).sum(axis=1) * p["leeway"]
        self.leeway_vel = np.where(aground[:, None], 0.0, side[:, None] * n)
        return self.u[:, None] * e + self.leeway_vel
