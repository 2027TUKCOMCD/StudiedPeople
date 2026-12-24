"""예제 플러그인: 창 속도 일치 검사.

내장 상보 필터를 쓰지 않고 GPS와 속력계와 자이로만 쓴다. 최근 window 스텝 동안 GPS가 움직인 속도에서
속력계와 자이로 속도의 평균을 빼면 그 창의 겉보기 조류가 된다. 이것이 느리게 따라오는 기준 조류에서 벗어난 크기(m/s)를
점수로 낸다. 서서히 미는 위조는 겉보기 조류를 위조 속도만큼 바꾼다.

    python -m spoofguard bench --plugin examples/plugins/velocity_consistency.py:VelocityConsistency -o results/bench
"""
import numpy as np

from spoofguard import plugins


@plugins.register
class VelocityConsistency(plugins.DetectorPlugin):
    name = "velcons"
    label = "창 속도 일치(예제)"
    hold_steps = 5
    window = 30        # 창 길이(스텝)
    tau = 300.0        # 기준 조류가 따라오는 시간상수(s)

    def reset(self, n_runs, dt, scenario):
        w = self.window
        self.dt = dt
        self.pos = np.zeros((n_runs, w + 1, 2))   # 최근 GPS 위치(0이 가장 최근)
        self.vel = np.zeros((n_runs, w, 2))       # 최근 속력계와 자이로 속도
        self.n = np.zeros(n_runs, dtype=int)      # 끊기지 않고 이어진 측정 수
        self.base = np.zeros((n_runs, 2))
        self.has_base = np.zeros(n_runs, dtype=bool)

    def step(self, obs):
        ok = obs.gps_ok
        self.pos = np.roll(self.pos, 1, axis=1)
        self.pos[:, 0] = np.where(ok[:, None], obs.gps, 0.0)
        self.vel = np.roll(self.vel, 1, axis=1)
        self.vel[:, 0] = obs.vel_meas
        self.n = np.where(ok, self.n + 1, 0)      # GPS가 끊기면 창을 새로 채운다
        full = self.n > self.window
        apparent = (self.pos[:, 0] - self.pos[:, self.window]) / (self.window * self.dt) - self.vel.mean(axis=1)
        start = full & ~self.has_base
        self.base = np.where(start[:, None], apparent, self.base)
        self.has_base |= start
        upd = full & self.has_base
        self.base = np.where(upd[:, None], self.base + (apparent - self.base) * self.dt / self.tau, self.base)
        score = np.hypot(*(apparent - self.base).T)
        return np.where(upd, score, -np.inf)
