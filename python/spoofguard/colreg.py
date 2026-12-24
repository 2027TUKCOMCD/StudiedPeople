"""COLREG 조우 판정과 위반 감시.

모든 함수는 실행 축 R, 타선 축 N으로 벡터화한다. 자선 배열의 앞쪽 축은 타선 배열의
앞쪽 축에 맞춘다: 자선 (R,) / (R, 2)와 타선 (R, N) / (R, N, 2)를 그대로 넣으면 된다.
좌표: x = 동(m), y = 북(m). 침로·방위는 북쪽(또는 선수) 기준 시계 방향(도).

ColregMonitor는 자선만 판정하고 실제(참) 위치를 쓴다. 위조된 GPS로 회피 판단이 틀려도
감시는 실제로 어떤 규칙을 어겼는지 본다.
"""
from __future__ import annotations

import numpy as np

ENCOUNTERS = ("none", "headon", "crossing_giveway", "crossing_standon", "overtaking", "overtaken")
ENCOUNTER_LABELS = {
    "none": "없음",
    "headon": "정면 조우",
    "crossing_giveway": "횡단(피항선)",
    "crossing_standon": "횡단(유지선)",
    "overtaking": "추월",
    "overtaken": "피추월",
}
NONE, HEADON, GIVEWAY, STANDON, OVERTAKING, OVERTAKEN = range(6)
RULES = ("13", "14", "15", "16", "17")

DEFAULT_PARAMS = {
    # 충돌 위험(조우 판정 조건)
    "risk_dcpa": 500.0,        # m
    "risk_tcpa": 900.0,        # s
    "clear_factor": 2.0,       # 위험 해제는 지나치거나 DCPA·TCPA가 risk_* × 이 값을 넘을 때
    # 조우 유형
    "headon_bearing": 10.0,    # 정면: 타선이 선수 ±이 각도 안
    "headon_course": 15.0,     # 정면: 침로 차이 180° ± 이 각도
    "stern_sector": 112.5,     # 선미 구역: 정횡 뒤 22.5°부터(112.5°~247.5°)
    # 위반 판정
    "d_safe": 300.0,           # m, 회피의 안전 거리와 같게
    "port_turn": 10.0,         # 제14조: 정면 조우에서 좌현 변침 한계(도)
    "giveway_tcpa": 180.0,     # 제16조: 이 시간 안인데도
    "action_turn": 15.0,       #   변침이 이보다 작고
    "action_speed": 0.3,       #   감속도 이 비율보다 작으면 '동작 없음'
    "standon_turn": 15.0,      # 제17조: 유지선이 이보다 크게 변침했는데 변침 직전
    "t_critical": 120.0,       #   TCPA가 이보다 크고(아직 이르고)
    "d_critical": 150.0,       #   DCPA도 이보다 컸으면(피항선 동작으로 비켜 감) '너무 이른 동작'
    "onset_turn": 1.0,         #   "변침 직전" = 침로 변화가 이 각도 안이던 마지막 스텝
    "overtake_frac": 0.5,      # 제13조: 추월 중 거리가 d_safe × 이 값보다 가까우면
    "cross_ahead_range": 1000.0,  # 제15조: 타선 선수 앞 이 거리 안에서 타선 침로선을 가로지르면
}


def _params(params):
    p = dict(DEFAULT_PARAMS)
    if params:
        p.update(params)
    return p


def _wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


def _align(own, own_bdim, tgt_bdim, vector):
    """자선 배열의 앞쪽 축을 타선 배열에 맞춘다((R,) → (R, 1))."""
    k = tgt_bdim - own_bdim
    if k <= 0 or own.ndim == 0:
        return own
    if vector:
        return own.reshape(own.shape[:-1] + (1,) * k + own.shape[-1:])
    return own.reshape(own.shape + (1,) * k)


def _cpa_xy(rx, ry, vx, vy):
    """상대 위치 r(타선-자선), 상대 속도 v(타선-자선) 성분으로 DCPA·TCPA."""
    a = vx * vx + vy * vy
    moving = a > 1e-9
    a_safe = np.where(moving, a, 1.0)
    tcpa = np.where(moving, -(rx * vx + ry * vy) / a_safe, 0.0)
    dcpa = np.hypot(rx + vx * tcpa, ry + vy * tcpa)
    return dcpa, tcpa


def _bearing_xy(dx, dy, hdg):
    return (np.degrees(np.arctan2(dx, dy)) - hdg) % 360.0


def _encounter_geom(brg, brg_from_tgt, hdg_diff, p):
    """위험 여부를 빼고 기하만으로 조우 유형. brg: 자선 선수 기준 타선 방위,
    brg_from_tgt: 타선 선수 기준 자선 방위, hdg_diff: 타선 침로 - 자선 침로."""
    lo, hi = p["stern_sector"], 360.0 - p["stern_sector"]
    headon = (np.abs(_wrap180(brg)) <= p["headon_bearing"]) & \
             (np.abs(np.abs(_wrap180(hdg_diff)) - 180.0) <= p["headon_course"])
    overtaking = (brg_from_tgt >= lo) & (brg_from_tgt <= hi)
    overtaken = (brg >= lo) & (brg <= hi)
    starboard = brg < 180.0
    return np.select([headon, overtaking, overtaken, starboard],
                     [HEADON, OVERTAKING, OVERTAKEN, GIVEWAY], STANDON)


def cpa_tcpa(own_pos, own_vel, tgt_pos, tgt_vel):
    """최근접점 거리 DCPA(m)와 그때까지 시간 TCPA(s). TCPA < 0이면 이미 지나쳤다.

    상대 속도가 0이면 TCPA = 0, DCPA = 현재 거리.
    """
    own_pos, own_vel = np.asarray(own_pos, float), np.asarray(own_vel, float)
    tgt_pos, tgt_vel = np.asarray(tgt_pos, float), np.asarray(tgt_vel, float)
    tb = max(tgt_pos.ndim, tgt_vel.ndim) - 1
    own_pos = _align(own_pos, own_pos.ndim - 1, tb, True)
    own_vel = _align(own_vel, own_vel.ndim - 1, tb, True)
    r = tgt_pos - own_pos
    v = tgt_vel - own_vel
    return _cpa_xy(r[..., 0], r[..., 1], v[..., 0], v[..., 1])


def relative_bearing(own_pos, own_hdg, tgt_pos):
    """자선 선수 기준 타선의 상대 방위(0~360, 시계 방향)."""
    own_pos, tgt_pos = np.asarray(own_pos, float), np.asarray(tgt_pos, float)
    own_hdg = np.asarray(own_hdg, float)
    tb = tgt_pos.ndim - 1
    own_hdg = _align(np.broadcast_to(own_hdg, own_pos.shape[:-1]), own_pos.ndim - 1, tb, False)
    own_pos = _align(own_pos, own_pos.ndim - 1, tb, True)
    d = tgt_pos - own_pos
    return _bearing_xy(d[..., 0], d[..., 1], own_hdg)


def classify(own_pos, own_hdg, own_vel, tgt_pos, tgt_hdg, tgt_vel, *, params=None):
    """자선 입장에서 본 조우 유형(ENCOUNTERS 인덱스). 충돌 위험이 없으면 0("none").

    위험: DCPA < risk_dcpa 이고 0 < TCPA < risk_tcpa.
    우선순위: 정면 조우 → 추월(자선이 타선 선미 구역에서 다가감) → 피추월 → 횡단(우현이면 피항선).
    """
    p = _params(params)
    own_pos, own_vel = np.asarray(own_pos, float), np.asarray(own_vel, float)
    tgt_pos, tgt_vel = np.asarray(tgt_pos, float), np.asarray(tgt_vel, float)
    tgt_hdg = np.asarray(tgt_hdg, float)
    tb = max(tgt_pos.ndim, tgt_vel.ndim) - 1
    ob = own_pos.ndim - 1
    own_hdg = _align(np.broadcast_to(np.asarray(own_hdg, float), own_pos.shape[:-1]), ob, tb, False)
    own_pos = _align(own_pos, ob, tb, True)
    own_vel = _align(own_vel, own_vel.ndim - 1, tb, True)
    r = tgt_pos - own_pos
    v = tgt_vel - own_vel
    rx, ry = r[..., 0], r[..., 1]
    dcpa, tcpa = _cpa_xy(rx, ry, v[..., 0], v[..., 1])
    risk = (dcpa < p["risk_dcpa"]) & (tcpa > 0.0) & (tcpa < p["risk_tcpa"])
    enc = _encounter_geom(_bearing_xy(rx, ry, own_hdg), _bearing_xy(-rx, -ry, tgt_hdg),
                          tgt_hdg - own_hdg, p)
    return np.where(risk, enc, NONE).astype(int)


class ColregMonitor:
    """자선의 COLREG 제13~17조 위반을 실제 위치로 감시한다.

    조우는 (실행, 타선)마다 처음 판정된 유형으로 고정(latch)하고, 위험이 풀릴 때까지 유지한다.
    같은 (실행, 타선, 조항) 위반은 한 번만 센다.
    """

    def __init__(self, n_runs, n_targets, params=None, record_events=False):
        self.n_runs, self.n_targets = int(n_runs), int(n_targets)
        self.params = _params(params)
        self.record_events = bool(record_events)
        r, n = self.n_runs, self.n_targets
        self.encounter = np.zeros((r, n), dtype=int)
        self.violations = np.zeros(r, dtype=int)
        self.first_violation_t = np.full(r, np.nan)
        self.events = [[] for _ in range(r)]
        self._hdg0 = np.zeros((r, n))              # 조우 시작 때 자선 침로
        self._spd0 = np.zeros((r, n))              # 조우 시작 때 자선 속력
        self._lat_prev = np.full((r, n), np.nan)   # 타선 침로선 기준 자선의 옆 위치(제15조)
        self._pre_tcpa = np.full((r, n), np.nan)   # 변침 직전 TCPA·DCPA(제17조)
        self._pre_dcpa = np.full((r, n), np.nan)
        self._flagged = np.zeros((r, n, len(RULES)), dtype=bool)

    def update(self, t, own_pos, own_hdg, own_vel, tgt_pos, tgt_hdg, tgt_vel, tgt_valid):
        p = self.params
        r, n = self.n_runs, self.n_targets
        own_pos = np.broadcast_to(np.asarray(own_pos, float), (r, 2))
        own_hdg = np.broadcast_to(np.asarray(own_hdg, float), (r,))
        own_vel = np.broadcast_to(np.asarray(own_vel, float), (r, 2))
        tgt_pos = np.broadcast_to(np.asarray(tgt_pos, float), (r, n, 2))
        tgt_hdg = np.broadcast_to(np.asarray(tgt_hdg, float), (r, n))
        tgt_vel = np.broadcast_to(np.asarray(tgt_vel, float), (r, n, 2))
        valid = np.broadcast_to(np.asarray(tgt_valid, bool), (r, n))

        rx = tgt_pos[..., 0] - own_pos[:, 0:1]
        ry = tgt_pos[..., 1] - own_pos[:, 1:2]
        dcpa, tcpa = _cpa_xy(rx, ry, tgt_vel[..., 0] - own_vel[:, 0:1], tgt_vel[..., 1] - own_vel[:, 1:2])
        rng = np.hypot(rx, ry)
        hdg = own_hdg[:, None]
        spd = np.hypot(own_vel[:, 0], own_vel[:, 1])[:, None]
        risk = valid & (dcpa < p["risk_dcpa"]) & (tcpa > 0.0) & (tcpa < p["risk_tcpa"])

        # 새 조우 고정
        enc = self.encounter
        new = risk & (enc == NONE)
        if new.any():
            geom = _encounter_geom(_bearing_xy(rx, ry, hdg), _bearing_xy(-rx, -ry, tgt_hdg), tgt_hdg - hdg, p)
            enc = np.where(new, geom, enc)
            self._hdg0 = np.where(new, hdg, self._hdg0)
            self._spd0 = np.where(new, spd, self._spd0)
        latched = valid & (enc != NONE)

        # 타선 침로선 기준 자선 위치(제15조): lat 부호가 바뀌면 침로선을 가로지른 것
        th = np.radians(tgt_hdg)
        ux, uy = np.sin(th), np.cos(th)
        lat = ux * (-ry) - uy * (-rx)
        along = ux * (-rx) + uy * (-ry)

        giveway = (enc == GIVEWAY) | (enc == OVERTAKING) | (enc == HEADON)
        standon = (enc == STANDON) | (enc == OVERTAKEN)
        # 다른 타선에 피항 의무가 있는 동안의 변침은 정당하다: 유지선 조우의 기준 침로·속력을 지금 값으로 옮긴다
        duty = (latched & giveway).any(axis=1, keepdims=True)
        rebase = latched & standon & duty
        if rebase.any():
            self._hdg0 = np.where(rebase, hdg, self._hdg0)
            self._spd0 = np.where(rebase, spd, self._spd0)
        dh = _wrap180(hdg - self._hdg0)
        steady = latched & (np.abs(dh) <= p["onset_turn"])
        self._pre_tcpa = np.where(steady, tcpa, self._pre_tcpa)
        self._pre_dcpa = np.where(steady, dcpa, self._pre_dcpa)
        slowed = spd < self._spd0 * (1.0 - p["action_speed"])
        checks = (
            # 13: 추월선이 충분히 비켜 가지 않음
            latched & (enc == OVERTAKING) & (rng < p["d_safe"] * p["overtake_frac"]),
            # 14: 정면 조우에서 좌현 변침
            latched & (enc == HEADON) & (dh < -p["port_turn"]),
            # 15: 피항선이 타선 선수 앞을 가로지름
            latched & (enc == GIVEWAY) & (lat * self._lat_prev <= 0.0) & (lat != self._lat_prev)
            & (along > 0.0) & (along < p["cross_ahead_range"]),
            # 16: 피항선의 동작 없음
            latched & giveway & (tcpa > 0.0) & (tcpa < p["giveway_tcpa"]) & (dcpa < p["d_safe"])
            & (np.abs(dh) < p["action_turn"]) & ~slowed,
            # 17: 유지선의 너무 이른 동작. 변침 직전에 위험은 있었지만(DCPA < risk_dcpa) 시간 여유가 있고
            #     (TCPA > t_critical) 피항선 동작으로 비켜 가는 중(DCPA > d_critical)이었으면 위반.
            #     DCPA < d_critical 이면 피항선이 동작하지 않는 것이므로 제17조(a)(ii)로 허용.
            #     다른 타선에 피항 의무가 있는 동안은 제외
            latched & standon & ~duty & (np.abs(dh) > p["standon_turn"])
            & (self._pre_tcpa > p["t_critical"]) & (self._pre_tcpa < p["risk_tcpa"])
            & (self._pre_dcpa > p["d_critical"]) & (self._pre_dcpa < p["risk_dcpa"]),
        )
        hits = np.stack(checks, axis=-1) & ~self._flagged
        self._lat_prev = np.where(latched, lat, np.nan)

        if hits.any():
            self._flagged |= hits
            per_run = hits.sum(axis=(1, 2))
            self.violations += per_run
            self.first_violation_t = np.where(np.isnan(self.first_violation_t) & (per_run > 0), t,
                                              self.first_violation_t)
            if self.record_events:
                for ri, k, ci in np.argwhere(hits):
                    self.events[ri].append({
                        "t": float(t), "type": "colreg_violation", "targetIndex": int(k),
                        "rule": RULES[ci],
                        "detail": self._detail(ci, enc[ri, k], dh[ri, k], spd[ri, 0], self._spd0[ri, k],
                                               self._pre_dcpa[ri, k] if ci == 4 else dcpa[ri, k],
                                               self._pre_tcpa[ri, k] if ci == 4 else tcpa[ri, k], rng[ri, k]),
                    })

        # 위험 해제(히스테리시스): 지나쳤거나, 멀어졌거나, 타선 정보가 없어짐
        cf = p["clear_factor"]
        clear = (enc != NONE) & (~valid | (tcpa <= 0.0) | (dcpa > p["risk_dcpa"] * cf)
                                 | (tcpa > p["risk_tcpa"] * cf))
        self.encounter = np.where(clear, NONE, enc)
        self._lat_prev = np.where(clear, np.nan, self._lat_prev)
        self._pre_tcpa = np.where(clear, np.nan, self._pre_tcpa)
        self._pre_dcpa = np.where(clear, np.nan, self._pre_dcpa)

    @staticmethod
    def _detail(ci, enc, dh, spd, spd0, dcpa, tcpa, rng):
        rule = RULES[ci]
        label = ENCOUNTER_LABELS[ENCOUNTERS[enc]]
        if rule == "13":
            return f"추월선이 충분히 비켜 가지 않음 (거리 {rng:.0f} m)"
        if rule == "14":
            return f"정면 조우에서 좌현으로 변침 ({dh:+.0f}°)"
        if rule == "15":
            return f"피항선이 타선 선수 앞을 가로지름 (거리 {rng:.0f} m)"
        if rule == "16":
            cut = 0.0 if spd0 <= 0 else max(0.0, 1.0 - spd / spd0) * 100.0
            return (f"{label}: 피항선이 충분한 피항 동작을 하지 않음 "
                    f"(변침 {dh:+.0f}°, 감속 {cut:.0f}%, DCPA {dcpa:.0f} m, TCPA {tcpa:.0f} s)")
        return f"{label}: 유지선이 너무 이르게 변침 ({dh:+.0f}°, 변침 전 DCPA {dcpa:.0f} m, TCPA {tcpa:.0f} s)"


__all__ = ["ENCOUNTERS", "ENCOUNTER_LABELS", "RULES", "DEFAULT_PARAMS", "NONE", "HEADON", "GIVEWAY",
           "STANDON", "OVERTAKING", "OVERTAKEN", "cpa_tcpa", "relative_bearing", "classify", "ColregMonitor"]

