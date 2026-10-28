"""GPS 위조 탐지기: 규칙 기반, CUSUM, 결합(규칙 OR CUSUM).

모두 같은 상보 필터를 쓴다. 추측항법(속력계·자이로 적분) 예측과 GPS의 차이(잔차)를 보고,
GPS 쪽으로 추정치를 조금씩 끌어온다. 경보가 나면 GPS를 버리고 추측항법만 쓴다.

- 규칙: 잔차 크기가 임계값을 hold_steps 동안 연속으로 넘으면 경보(크고 빠른 위조).
- CUSUM: 겉보기 조류(= 잔차 × gain)가 느리게 따라오는 기준 조류에서 벗어난 만큼을 누적해,
  누적값이 h를 넘으면 경보(작지만 오래 이어지는 위조).
- 결합: 둘 중 먼저 울린 경보.
- ML: 최근 60 s 창 특징의 로지스틱 회귀 로짓이 z*를 hold_steps 동안 연속으로 넘으면 경보(ml.py, ml_model.json).

임계값은 오경보 예산으로 보정해 detector_params.json에 둔다(calibrate.py). 실행 R개를 한꺼번에 계산한다.
설계: docs/detector-design.md
"""
from __future__ import annotations

import json
import os

import numpy as np

from . import ml as _ml

TYPES = {
    "rule": "규칙 기반",
    "cusum": "CUSUM",
    "fused": "결합 (규칙 OR CUSUM)",
    "ml": "ML (로지스틱 회귀)",
}
_CODES = {name: k for k, name in enumerate(TYPES)}

# 보정하지 않는 구조 값
BASE = {
    "gain": 0.02,       # 정상일 때 GPS 쪽으로 추정치를 끌어오는 비율(1스텝당)
    "hold_steps": 5,    # 규칙: 연속 초과 스텝 수
    "warmup": 60,       # CUSUM: 처음 이만큼(스텝)은 기준 조류만 잡는다
    "tau_slow": 300.0,  # CUSUM: 기준 조류가 따라오는 시간상수(s)
    "delta": 0.05,      # CUSUM: 무시할 만한 조류 변화(m/s)
}
LEGACY_THRESHOLD = 35.0  # v2까지 쓰던 규칙 임계값(오경보 보정 전)

# 보정 파일이 없을 때 쓰는 값
_FALLBACK = {
    "budget": None,
    "rule": {"threshold": LEGACY_THRESHOLD},
    "cusum": {"h": 32.0},
    "fused": {"threshold": 18.0, "h": 32.0},
    "ml": {"z": 3.0},
}
PARAMS_FILE = os.path.join(os.path.dirname(__file__), "detector_params.json")


def load_params(path=PARAMS_FILE):
    params = json.loads(json.dumps(_FALLBACK))
    try:
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return params
    for key in ("budget", "seeds", "profile", "validation"):
        if key in saved:
            params[key] = saved[key]
    for kind in TYPES:
        params[kind].update(saved.get(kind, {}))
    return params


PARAMS = load_params()


def thresholds_for(kind, rule_threshold=None, cusum_h=None, params=None):
    """탐지기 종류별 (규칙 임계값, CUSUM h). 직접 준 값이 있으면 그것을 쓴다."""
    p = (params or PARAMS)[kind if kind in ("rule", "cusum", "fused") else "fused"]
    thr = p.get("threshold", (params or PARAMS)["rule"]["threshold"])
    h = p.get("h", (params or PARAMS)["cusum"]["h"])
    return (thr if rule_threshold is None else rule_threshold), (h if cusum_h is None else cusum_h)


class Detector:
    """실행 R개의 탐지기. kind, detector_on, rule_threshold, cusum_h는 실행마다 값 하나(또는 스칼라).

    rule_threshold·cusum_h가 nan이면 그 실행의 종류에 맞는 보정값을 쓴다.
    features=True면 모든 실행의 ML 특징을 매 스텝 계산해 x에 둔다(아니면 ML 실행의 행만 계산한다).
    """

    def __init__(self, n_runs, kind="fused", detector_on=True, rule_threshold=None, cusum_h=None,
                 params=None, dt=1.0, features=False):
        r = n_runs
        kinds = np.broadcast_to(np.asarray(kind), (r,))
        self.kind = np.array([_CODES[str(k)] for k in kinds])
        self.on = np.broadcast_to(np.asarray(detector_on, dtype=bool), (r,))
        p = params or PARAMS
        thr_default = np.array([thresholds_for(str(k), params=p)[0] for k in kinds], dtype=float)
        h_default = np.array([thresholds_for(str(k), params=p)[1] for k in kinds], dtype=float)
        thr = np.broadcast_to(np.asarray(np.nan if rule_threshold is None else rule_threshold, dtype=float), (r,))
        h = np.broadcast_to(np.asarray(np.nan if cusum_h is None else cusum_h, dtype=float), (r,))
        self.rule_threshold = np.where(np.isnan(thr), thr_default, thr)
        self.cusum_h = np.where(np.isnan(h), h_default, h)
        self.dt = dt
        self.est = None
        self.step = 0
        self.over = np.zeros(r, dtype=int)
        self.recent = np.full((r, BASE["hold_steps"]), np.inf)   # 최근 잔차(규칙 통계용)
        self.c_slow = np.zeros((r, 2))
        self.g = np.zeros(r)
        self.alarm_t = np.full(r, np.nan)
        self.exceed_t = np.full(r, np.nan)
        # 보정용 통계: 경보가 안 나려면 임계값이 이보다 커야 한다
        self.rule_stat_max = np.zeros(r)     # max_t (최근 hold_steps개 잔차의 최솟값)
        self.cusum_stat_max = np.zeros(r)    # max_t g_t
        self.residual = np.zeros(r)
        self.rule_score = np.zeros(r)
        self.cusum_score = np.zeros(r)
        self.score = np.zeros(r)
        # ML
        self.model = None
        if (self.kind == _CODES["ml"]).any():
            self.model = _ml.load_model()
            if self.model is None:
                raise ValueError("ML 모델(ml_model.json)이 없습니다: python -m spoofguard ml dataset → ml train → calibrate")
        self.feat_rows = np.arange(r) if features else np.nonzero(self.kind == _CODES["ml"])[0]
        self.feat = _ml.Features(self.feat_rows.size) if self.feat_rows.size else None
        self.x = np.zeros((r, len(_ml.NAMES)))
        self.ml_z = float(p["ml"]["z"])
        self.recent_z = np.full((r, _ml.HOLD), -np.inf)
        self.ml_stat_max = np.full(r, -np.inf)   # max_t (최근 hold개 로짓의 최솟값)
        self.ml_score = np.zeros(r)

    @property
    def alarmed(self):
        return self.on & ~np.isnan(self.alarm_t)

    def update(self, t, gps, vel_meas):
        """한 스텝 진행. 갱신된 추측항법 추정 위치(est)를 돌려준다."""
        if self.est is None:
            self.est = gps.copy()
            self.step += 1
            return self.est
        pred = self.est + vel_meas * self.dt
        rvec = gps - pred
        self.residual = np.hypot(rvec[:, 0], rvec[:, 1])

        # 규칙
        self.over = np.where(self.residual > self.rule_threshold, self.over + 1, 0)
        rule_trig = self.over >= BASE["hold_steps"]
        self.recent = np.roll(self.recent, 1, axis=1)
        self.recent[:, 0] = self.residual
        self.rule_stat_max = np.maximum(self.rule_stat_max, np.where(np.isinf(self.recent).any(axis=1), 0.0,
                                                                     self.recent.min(axis=1)))

        # CUSUM: 겉보기 조류의 변화 누적
        c_fast = BASE["gain"] * rvec / self.dt
        if self.step < BASE["warmup"]:
            self.c_slow = c_fast if self.step == 1 else self.c_slow + (c_fast - self.c_slow) / 10.0
        else:
            self.c_slow = self.c_slow + (c_fast - self.c_slow) * self.dt / BASE["tau_slow"]
            d = np.hypot(*(c_fast - self.c_slow).T)
            self.g = np.maximum(0.0, self.g + d - BASE["delta"])
            self.cusum_stat_max = np.maximum(self.cusum_stat_max, self.g)
        cusum_trig = self.g > self.cusum_h

        ml_trig = np.zeros_like(cusum_trig)
        rows = self.feat_rows
        if self.feat is not None:
            self.x[rows] = self.feat.update(rvec[rows], (c_fast - self.c_slow)[rows], self.g[rows], vel_meas[rows], self.dt)
        if self.model is not None:
            z = np.full(self.residual.shape, -np.inf)
            if self.step >= _ml.WARMUP:
                z[rows] = _ml.logit(self.model, self.x[rows])
            self.recent_z = np.roll(self.recent_z, 1, axis=1)
            self.recent_z[:, 0] = z
            zmin = self.recent_z.min(axis=1)
            ml_trig = zmin > self.ml_z
            self.ml_stat_max = np.maximum(self.ml_stat_max, zmin)
            self.ml_score = _ml.sigmoid(z) / _ml.sigmoid(self.ml_z)

        is_rule, is_cusum, is_ml = self.kind == 0, self.kind == 1, self.kind == 3
        trig = np.select([is_rule, is_cusum, is_ml], [rule_trig, cusum_trig, ml_trig], rule_trig | cusum_trig)
        self.exceed_t = np.where(np.isnan(self.exceed_t) & trig, t, self.exceed_t)
        self.alarm_t = np.where(np.isnan(self.alarm_t) & trig & self.on, t, self.alarm_t)

        self.rule_score = self.residual / self.rule_threshold
        self.cusum_score = self.g / self.cusum_h
        self.score = np.select([is_rule, is_cusum, is_ml], [self.rule_score, self.cusum_score, self.ml_score],
                               np.maximum(self.rule_score, self.cusum_score))

        trust_gps = ~self.alarmed
        self.est = np.where(trust_gps[:, None], pred + BASE["gain"] * rvec, pred)
        self.step += 1
        return self.est
