"""COLREG를 따르는 규칙 기반 충돌 회피.

자선이 '믿는' 위치(GPS 또는 추측항법)로 타선과의 DCPA·TCPA를 계산해 회피 침로를 정한다.
GPS가 위조되면 이 판단도 함께 틀린다. 실제 위치는 여기서 절대 쓰지 않는다.

- 위협: DCPA < d_safe 이고 0 < TCPA < t_horizon. 그중 가장 급한(TCPA 최소) 타선을 고른다.
- 시작 게이트: 믿는 대지침로의 오차는 TCPA에 비례해 DCPA를 흔든다. 그래서 위협이 그 여유를 둬도 남거나 항로
  침로로 예측해도 남고, 그 상태가 confirm_s 이어질 때만 시작한다. 이미 시작한 회피는 그대로 유지한다.
- 정면 조우·횡단 피항선·추월: 우현 변침(추월·피추월은 더 넓게 비킬 수 있는 쪽).
- 유지선: 침로 유지. DCPA < d_critical 이고 TCPA < t_critical 이면 제17조(b) 마지막 순간 동작(우현).
  피항선도 TCPA < t_critical 안에서는 이 조건일 때만 새로 시작한다(늦은 변침은 타선 선수로 파고든다).
- 변침량: turn_step 간격 후보 중 모든 타선에 대해 예측 DCPA ≥ d_safe 인 가장 작은 값(min_turn 이상).
- 고른 침로는 대상 타선이 지나가고(TCPA < 0) d_safe 밖으로 멀어질 때까지 유지한다. 그 뒤에는 안전한
  침로 중 항로 침로에 가장 가까운 쪽으로 돌아가다가, 항로 침로 자체가 안전해지면 항로 침로를 돌려준다.

모든 배열은 실행 축 R, 타선 축 N으로 벡터화한다. 타선 배열은 (N, ...)이면 모든 실행이 공유한다.
"""
from __future__ import annotations

import numpy as np

from .colreg import (NONE, OVERTAKEN, OVERTAKING, STANDON, _bearing_xy, _cpa_xy,
                     _encounter_geom)
from .colreg import _params as _colreg_params

DEFAULT_PARAMS = {"d_safe": 300.0, "t_horizon": 600.0, "d_critical": 150.0, "t_critical": 120.0,
                  "turn_step": 5.0, "max_turn": 90.0,
                  # 추가 조정값
                  "min_turn": 20.0,        # 제8조: 눈에 띄는 변침(이보다 작은 후보는 쓰지 않음)
                  "turn_delay": 10.0,      # s, 선회가 늦는 만큼 지금 침로로 더 간다고 보고 예측
                  "replan_frac": 0.9,      # 유지 침로의 예측 DCPA가 d_safe × 이 값보다 작아지면 다시 계획
                  "release_factor": 1.0,   # 해제 거리 = d_safe × 이 값
                  "release_margin": 1.2,   # 복귀 침로는 예측 DCPA ≥ d_safe × 이 값이어야 한다
                  "still_speed": 0.3,      # m/s, 이보다 느린 타선은 멈춘 배로 본다
                  # 시작 게이트(기본은 끔). 믿는 대지속도 오차는 DCPA를 motion_sigma × TCPA만큼 흔든다
                  "motion_sigma": 0.0,     # m/s, DCPA에 더하는 TCPA 비례 여유
                  "confirm_s": 1}          # 스텝, 위협이 이만큼 이어져야 시작한다

_SIDES = np.array([1.0, -1.0])  # 우현, 좌현


def _wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


def _min_dcpa(rx, ry, tvx, tvy, v0x, v0y, valid, hdg_c, speed, tau, t_horizon):
    """후보 침로마다 모든 타선에 대한 예측 최소 DCPA.

    rx, ry, tvx, tvy, valid: (M, N), v0x, v0y, speed: (M,), hdg_c: (M, C) → (M, C).
    지금 침로로 tau초 더 간 뒤 후보 침로로 바뀐다고 본다. 그 뒤 TCPA가 (0, t_horizon - tau) 밖인
    타선은 제약이 아니다(inf).
    """
    qx = rx + (tvx - v0x[:, None]) * tau
    qy = ry + (tvy - v0y[:, None]) * tau
    hc = np.radians(hdg_c)
    relx = tvx[:, None, :] - (speed[:, None] * np.sin(hc))[:, :, None]   # (M, C, N)
    rely = tvy[:, None, :] - (speed[:, None] * np.cos(hc))[:, :, None]
    a = np.maximum(relx * relx + rely * rely, 1e-9)
    b = qx[:, None, :] * relx + qy[:, None, :] * rely
    tc = -b / a
    d2 = (qx * qx + qy * qy)[:, None, :] - b * b / a
    d = np.sqrt(np.maximum(d2, 0.0))
    cons = valid[:, None, :] & (tc > 0.0) & (tc < t_horizon - tau)
    return np.where(cons, d, np.inf).min(axis=2)


class Avoidance:
    def __init__(self, n_runs, n_targets, params=None):
        self.n_runs, self.n_targets = int(n_runs), int(n_targets)
        p = dict(DEFAULT_PARAMS)
        if params:
            p.update(params)
        self.params = p
        self._cparams = _colreg_params({k: p[k] for k in ("headon_bearing", "headon_course", "stern_sector")
                                        if k in p})
        k = int(round(p["max_turn"] / p["turn_step"]))
        self._deltas = p["turn_step"] * np.arange(1, k + 1)
        self._back = p["turn_step"] * np.arange(int(np.ceil(180.0 / p["turn_step"])) + 1)  # 복귀 후보 간격
        r = self.n_runs
        self.active = np.zeros(r, dtype=bool)
        self.target_idx = np.full(r, -1, dtype=int)
        self.encounter = np.zeros(r, dtype=int)
        self.ref_hdg = np.zeros(r)    # 회피 시작 때 침로
        self.side = np.ones(r)        # +1 우현, -1 좌현
        self.delta = np.zeros(r)      # 변침량(도)
        self.hold_hdg = np.zeros(r)   # 유지하는 회피 침로
        self.confirm = np.zeros((r, self.n_targets), dtype=int)  # 타선별 위협 연속 시간(스텝)

    def _plan(self, rx, ry, tvx, tvy, v0x, v0y, valid, speed, ref, min_delta, side_mask):
        """가장 작은 안전 변침량과 방향. side_mask: (M, 2) [우현 허용, 좌현 허용]."""
        p = self.params
        m, deltas = ref.size, self._deltas
        s = 2 if side_mask[:, 1].any() else 1
        kk = deltas.size
        hdg_c = ref[:, None, None] + _SIDES[None, None, :s] * deltas[None, :, None]   # (M, K, S)
        cost = _min_dcpa(rx, ry, tvx, tvy, v0x, v0y, valid, hdg_c.reshape(m, kk * s), speed,
                         p["turn_delay"], p["t_horizon"]).reshape(m, kk, s)
        allowed = (deltas[None, :, None] >= min_delta[:, None, None] - 1e-9) & side_mask[:, None, :s]
        allowed[:, -1, :] |= side_mask[:, :s]   # 최대 변침은 언제나 후보
        feas = allowed & (cost >= p["d_safe"])
        any_k = feas.any(axis=2)
        has = any_k.any(axis=1)
        rows = np.arange(m)
        k1 = np.argmax(any_k, axis=1)
        s1 = np.argmax(np.where(feas[rows, k1], cost[rows, k1], -np.inf), axis=1)  # 같은 변침량이면 더 넓은 쪽
        j = np.argmax(np.where(allowed, cost, -np.inf).reshape(m, kk * s), axis=1)  # 없으면 가장 넓은 후보
        k = np.where(has, k1, j // s)
        si = np.where(has, s1, j % s)
        return deltas[k], _SIDES[si]

    def command(self, t, nav_pos, own_hdg, own_speed, route_hdg_cmd, tgt_pos, tgt_vel, tgt_valid, enabled):
        """한 스텝의 침로 명령. 반환: hdg_cmd (R,), active (R,), target_idx (R,, -1=없음), encounter (R,)."""
        p = self.params
        r, n = self.n_runs, self.n_targets
        route = np.broadcast_to(np.asarray(route_hdg_cmd, float), (r,))
        en = np.broadcast_to(np.asarray(enabled, bool), (r,))
        if n == 0 or not en.any():
            self.confirm[:] = 0
            self.active[:] = False
            self.target_idx[:] = -1
            self.encounter[:] = NONE
            return route.copy(), self.active.copy(), self.target_idx.copy(), self.encounter.copy()

        nav = np.broadcast_to(np.asarray(nav_pos, float), (r, 2))
        hdg = np.broadcast_to(np.asarray(own_hdg, float), (r,))
        spd = np.broadcast_to(np.asarray(own_speed, float), (r,))
        tp = np.broadcast_to(np.asarray(tgt_pos, float), (r, n, 2))
        tv = np.broadcast_to(np.asarray(tgt_vel, float), (r, n, 2))
        valid = np.broadcast_to(np.asarray(tgt_valid, bool), (r, n))
        d_safe, tau, t_h = p["d_safe"], p["turn_delay"], p["t_horizon"]

        rx, ry = tp[..., 0] - nav[:, 0:1], tp[..., 1] - nav[:, 1:2]
        tvx, tvy = tv[..., 0], tv[..., 1]
        h = np.radians(hdg)
        v0x, v0y = spd * np.sin(h), spd * np.cos(h)
        dcpa, tcpa = _cpa_xy(rx, ry, tvx - v0x[:, None], tvy - v0y[:, None])
        rng = np.hypot(rx, ry)
        threat = valid & (dcpa < d_safe) & (tcpa > 0.0) & (tcpa < t_h)
        # 위협이 TCPA에 비례한 여유를 둬도 남거나, 항로 침로로 예측해도 남아야 믿는다(COG 오차와 무관한 두 번째 의견)
        rr = np.radians(route)
        d_route, t_route = _cpa_xy(rx, ry, tvx - (spd * np.sin(rr))[:, None], tvy - (spd * np.cos(rr))[:, None])
        firm = (dcpa + p["motion_sigma"] * tcpa < d_safe) | ((d_route < d_safe) & (t_route > 0.0) & (t_route < t_h))
        threat = threat & firm & en[:, None]
        self.confirm = np.where(threat, self.confirm + 1, 0)
        threat = threat & (self.confirm >= p["confirm_s"])

        # 믿는 위치로 본 조우 유형. 거의 멈춘 타선은 자선과 같은 침로로 본다(추월처럼 넓은 쪽으로 비킴).
        tspd = np.hypot(tvx, tvy)
        thdg = np.where(tspd > p["still_speed"], np.degrees(np.arctan2(tvx, tvy)), hdg[:, None])
        enc = _encounter_geom(_bearing_xy(rx, ry, hdg[:, None]), _bearing_xy(-rx, -ry, thdg),
                              thdg - hdg[:, None], self._cparams)
        standon = (enc == STANDON) | (enc == OVERTAKEN)
        critical = (dcpa < p["d_critical"]) & (tcpa < p["t_critical"])
        # TCPA가 t_critical 안이면 피항선도 마지막 순간 동작만 한다(늦은 변침은 타선 선수로 파고든다)
        actionable = threat & ((~standon & (tcpa > p["t_critical"])) | critical)

        rows = np.arange(r)
        act = self.active & en
        k = np.maximum(self.target_idx, 0)
        k_valid = valid[rows, k]
        # 복귀·해제: 대상이 지나갔고(TCPA < 0) 멀어졌으면, 유지 침로와 항로 침로 사이에서 모든 타선에
        # 대해 안전한 침로 중 항로 침로에 가장 가까운 것을 고른다. 항로 침로 자체가 안전하면 해제.
        release = act & ~k_valid
        cand = act & k_valid & (tcpa[rows, k] < 0.0) & (rng[rows, k] > d_safe * p["release_factor"])
        if cand.any():
            ii = np.nonzero(cand)[0]
            diff = _wrap180(self.hold_hdg[ii] - route[ii])
            back = self._back[:int(np.ceil(np.abs(diff).max() / p["turn_step"])) + 1]
            hc = route[ii][:, None] + np.sign(diff)[:, None] * np.minimum(back[None, :], np.abs(diff)[:, None])
            ok = _min_dcpa(rx[ii], ry[ii], tvx[ii], tvy[ii], v0x[ii], v0y[ii], valid[ii], hc, spd[ii],
                           tau, t_h) >= d_safe * p["release_margin"]
            ok[:, -1] = True   # 마지막 후보 = 지금 유지 침로
            j = np.argmax(ok, axis=1)
            release[ii] = j == 0
            self.hold_hdg[ii] = hc[np.arange(ii.size), j] % 360.0
        act &= ~release

        # 새 회피: 조치가 필요한 위협 중 가장 급한 타선
        tc_act = np.where(actionable, tcpa, np.inf)
        urgent = np.argmin(tc_act, axis=1)
        start = en & ~act & np.isfinite(tc_act[rows, urgent])
        self.target_idx = np.where(act, self.target_idx, np.where(start, urgent, -1))
        self.encounter = np.where(act, self.encounter, np.where(start, enc[rows, urgent], NONE))
        self.ref_hdg = np.where(start, hdg, self.ref_hdg)

        # 진행 중인 회피: 유지 침로가 아직 안전한지 본다. 아니면 같은 방향으로 더 크게 다시 계획
        replan = np.zeros(r, dtype=bool)
        if act.any():
            ii = np.nonzero(act)[0]
            d_hold = _min_dcpa(rx[ii], ry[ii], tvx[ii], tvy[ii], v0x[ii], v0y[ii], valid[ii],
                               self.hold_hdg[ii][:, None], spd[ii], tau, t_h)[:, 0]
            replan[ii] = d_hold < d_safe * p["replan_frac"]

        need = start | replan
        if need.any():
            ii = np.nonzero(need)[0]
            st = start[ii]
            e = self.encounter[ii]
            both = (e == OVERTAKING) | (e == OVERTAKEN)
            side_mask = np.stack([np.where(st, True, self.side[ii] > 0),
                                  np.where(st, both, self.side[ii] < 0)], axis=1)
            min_delta = np.where(st, max(p["min_turn"], p["turn_step"]), self.delta[ii])
            delta, side = self._plan(rx[ii], ry[ii], tvx[ii], tvy[ii], v0x[ii], v0y[ii], valid[ii],
                                     spd[ii], self.ref_hdg[ii], min_delta, side_mask)
            self.delta[ii] = delta
            self.side[ii] = side
            self.hold_hdg[ii] = (self.ref_hdg[ii] + side * delta) % 360.0

        self.active = act | start
        hdg_cmd = np.where(self.active, self.hold_hdg, route)
        return hdg_cmd, self.active.copy(), self.target_idx.copy(), self.encounter.copy()


__all__ = ["DEFAULT_PARAMS", "Avoidance"]
