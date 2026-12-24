"""기준 탐지기(문헌의 표준 방법): 칼만 필터 혁신 검정.

GNSS 위치와 속력계와 자이로(대수 속도)로 GNSS 위조를 찾는 문헌에서 가장 흔한 방법은 항법 필터의 혁신(innovation,
새 측정 − 예측)을 카이제곱 검정으로 보는 것이다. 이 모듈은 그 방법을 플러그인(docs/plugins.md)으로 만든다.
내장 탐지기와 같은 시드, 같은 오경보 예산, 같은 경보 뒤 항법으로 비교하려고 쓴다(docs/detector-design.md §13).

필터(축마다 같은 2상태, 동과 북은 서로 독립):

    위치 p, 조류 c.   p ← p + (v + c) × dt,  c ← c (무작위 걸음)
    측정 z = p + GNSS 오차.   혁신 ν = z − p_pred,  S = P_pp + r,  NIS = |ν|² / S (자유도 2)

점수는 최근 window 스텝의 NIS 합(자유도 2 × window의 카이제곱 통계)이다. 다중 경로처럼 짧게 튀는 측정이 임계값을 정하지
않도록, NIS가 gate(자유도 2의 99.9% 분위수)를 넘는 측정은 필터에 반영하지 않고 점수에는 gate만큼만 더한다(혁신 게이팅).
위조가 계속 밀면 gate를 넘는 측정이 이어져 합이 커진다. 임계값은 이론 분포가 아니라 내장 탐지기와 같은 방식(위조 없는
실행의 95% 분위수)으로 보정한다. 시뮬레이터의 GNSS 오차에는 천천히 움직이는 편향이 있어 NIS가 이론 분포를 따르지 않는다.

q_cur가 작으면 조류를 거의 상수로 보아 느린 위조를 잘 잡는다. 대신 조류가 바뀌면 필터가 게이트 밖으로 밀려나 측정을
계속 버린다(잠김). 잠긴 실행의 점수는 상한(창 × gate)에 붙는다. 위조 없는 실행의 5% 넘게 잠기면 임계값이 상한이 되어
아무것도 잡지 못한다.

설계값(q_cur, window)은 튜닝 시드(200001~)로 골랐다. 가상 시나리오 5개, 뉴욕항, 금문교마다 시드 150개다. 세 묶음 각각의
5% 임계값에서 0.3, 0.5, 0.8 m/s 위조의 평균 탐지율을 구하고, 그 평균이 가장 높은 값을 골랐다. 어느 묶음이든 임계값이
상한의 95%를 넘는 설계(잠김에 가까운 설계)는 뺐다. 교란 프로필마다 따로 골랐다(docs/detector-design.md §13).

- KalmanNis(kfnis): random 프로필에 맞춘 값(q_cur 1e-6, 창 120 s).
- KalmanNisChannel(kfnis_ch): channel 프로필(좁은 수로)에 맞춘 값(q_cur 3e-5, 창 30 s).

    python -m spoofguard bench --plugin spoofguard.baselines:KalmanNis --seeds 200 -o ../results/bench-kfnis
"""
from __future__ import annotations

import numpy as np

from . import plugins

GATE_CHI2_2 = 13.8155   # 자유도 2 카이제곱의 99.9% 분위수


@plugins.register
class KalmanNis(plugins.DetectorPlugin):
    name = "kfnis"
    label = "칼만 필터 혁신 검정"
    hold_steps = 1
    window = 120         # NIS를 더하는 창(스텝)
    r = 9.0              # GNSS 위치 오차 분산(m², 축마다). 시뮬레이터 GPS 잡음 1.5~4 m의 가운데
    q_pos = 0.01         # 위치 과정 잡음(m²/s): 속력계와 자이로 속도의 흰 잡음(약 0.1 m/s)
    q_cur = 1e-6         # 조류 무작위 걸음(m²/s³): 클수록 조류를 빨리 따라가 느린 위조를 흡수한다
    cur0 = 0.5           # 처음 조류의 표준편차(m/s)
    gate = GATE_CHI2_2   # 이보다 큰 NIS의 측정은 반영하지 않는다(None이면 게이팅 없음)
    warmup = 60          # 내장 탐지기와 같은 워밍업(스텝). 그동안은 판단하지 않는다

    def reset(self, n_runs, dt, scenario):
        self.dt = float(dt)
        self.pos = np.zeros((n_runs, 2))
        self.cur = np.zeros((n_runs, 2))
        self.p00 = np.zeros(n_runs)          # 공분산(축마다 같다): 위치, 위치-조류, 조류
        self.p01 = np.zeros(n_runs)
        self.p11 = np.zeros(n_runs)
        self.init = np.zeros(n_runs, dtype=bool)
        self.ring = np.zeros((n_runs, int(self.window)))
        self.k = 0

    def step(self, obs):
        dt = self.dt
        ok = np.asarray(obs.gps_ok, dtype=bool)
        z = np.where(ok[:, None], obs.gps, 0.0)
        # 예측(처음 측정 전인 실행은 건너뛴다)
        live = self.init.copy()          # 첫 측정은 초기화만 한다(갱신하지 않는다)
        self.pos = np.where(live[:, None], self.pos + (obs.vel_meas + self.cur) * dt, self.pos)
        p00 = self.p00 + 2.0 * dt * self.p01 + dt * dt * self.p11 + self.q_pos * dt
        p01 = self.p01 + dt * self.p11
        p11 = self.p11 + self.q_cur * dt
        # 첫 측정: 위치를 측정으로, 조류는 0에서 시작한다
        first = ok & ~self.init
        self.pos = np.where(first[:, None], z, self.pos)
        p00 = np.where(first, self.r, p00)
        p01 = np.where(first, 0.0, p01)
        p11 = np.where(first, self.cur0 ** 2, p11)
        self.init |= first
        # 갱신
        upd = ok & live
        s = p00 + self.r
        nu = np.where(upd[:, None], z - self.pos, 0.0)
        nis = np.where(upd, (nu ** 2).sum(axis=1) / s, 0.0)
        accept = upd if self.gate is None else upd & (nis <= self.gate)
        k0, k1 = p00 / s, p01 / s
        self.pos = np.where(accept[:, None], self.pos + k0[:, None] * nu, self.pos)
        self.cur = np.where(accept[:, None], self.cur + k1[:, None] * nu, self.cur)
        self.p00 = np.where(accept, p00 * (1.0 - k0), p00)
        self.p01 = np.where(accept, p01 * (1.0 - k0), p01)
        self.p11 = np.where(accept, p11 - k1 * p01, p11)
        contrib = nis if self.gate is None else np.minimum(nis, self.gate)
        self.ring[:, self.k % self.ring.shape[1]] = contrib
        self.k += 1
        score = self.ring.sum(axis=1)
        ready = upd & (obs.step_index >= self.warmup)
        return np.where(ready, score, -np.inf)


@plugins.register
class KalmanNisChannel(KalmanNis):
    name = "kfnis_ch"
    label = "칼만 필터 혁신 검정(좁은 수로 설정)"
    window = 30
    q_cur = 3e-5

