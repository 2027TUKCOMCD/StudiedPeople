"""#44 GPS/IMU 가속도 비교. 탐지기 및 항법과 독립적인 기록용 계산."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


WINDOW_CANDIDATES = (10, 15, 20, 25, 30)
DEFAULT_WINDOW_S = 30.0


def window_steps(window_s, dt):
    """10~30초의 전체 위치 관측 창. 실제 샘플 간격의 정수배만 허용."""
    for name, value in (("window_s", window_s), ("dt", dt)):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float)):
            raise ValueError(f"{name}은 유한한 수여야 합니다")
        try:
            finite = np.isfinite(float(value))
        except OverflowError as exc:
            raise ValueError(f"{name}이 너무 큽니다") from exc
        if not finite:
            raise ValueError(f"{name}은 유한한 수여야 합니다")
    if not 10 <= window_s <= 30 or dt <= 0 or dt > window_s / 2:
        raise ValueError("window_s는 10~30초이고 dt는 양수이며 창의 절반 이하여야 합니다")
    ratio = window_s / dt
    if not np.isfinite(ratio) or ratio > 100_000:
        raise ValueError("가속도 창의 샘플 수가 너무 큽니다")
    n = round(ratio)
    if not np.isclose(n, ratio, rtol=0, atol=1e-9):
        raise ValueError("window_s는 dt의 정수배여야 합니다")
    return n


def _rotate(values, heading):
    # 동/북 ↔ 선수/우현. 북쪽 0도, 시계 방향 양수.
    h = np.radians(heading)
    s, c = np.sin(h), np.cos(h)
    return np.stack((values[..., 0] * s + values[..., 1] * c,
                     values[..., 0] * c - values[..., 1] * s), axis=-1)


def _all_valid(mask, length):
    # 창마다 반복해서 검사하지 않고 누적합으로 결측 여부를 계산한다.
    bad = np.concatenate((np.zeros_like(mask[:1], dtype=np.int64),
                          np.cumsum(~mask, axis=0, dtype=np.int64)), axis=0)
    return bad[length:] == bad[:-length]


def acceleration_series(gps, imu, heading, gps_ok=None, *, window_s=DEFAULT_WINDOW_S, dt=1.0):
    """시간×실행×2 배열. 결과 시점은 창의 마지막 GPS 위치 시점(미래값 없음).

    GPS: 이어진 두 구간의 평균 속도 차이를 구간 중심 사이 시간으로 나눈다.
    IMU: 같은 이산 차분과 정확히 대응하는 삼각형 가중치를 동/북에서 적용하고,
    양쪽을 창 분할점의 측정 선수 방향으로 변환한다. 가속도 적분은 하지 않는다.
    GPS 결측이나 센서 결측이 있는 창은 unusable/NaN. IMU[t]는 t에서 끝난
    속도 구간과 그 직전 구간 사이 가속도여야 한다.
    """
    n = window_steps(window_s, dt)
    gps, imu, heading = (np.asarray(x, dtype=float) for x in (gps, imu, heading))
    if (gps.ndim != 3 or gps.shape[-1] != 2 or imu.shape != gps.shape
            or heading.shape != gps.shape[:2]):
        raise ValueError("gps/imu는 (시간, 실행, 2), heading은 (시간, 실행)이어야 합니다")
    valid_gps = np.isfinite(gps).all(axis=-1)
    if gps_ok is not None:
        ok = np.asarray(gps_ok)
        if ok.shape != heading.shape or ok.dtype.kind != "b":
            raise ValueError("gps_ok는 (시간, 실행) 불리언 배열이어야 합니다")
        valid_gps &= ok
    out = {k: np.full(gps.shape, np.nan) for k in ("gps_acc", "imu_acc_smooth", "acc_delta")}
    out["acc_usable"] = np.zeros(heading.shape, dtype=bool)
    steps = len(gps)
    if steps <= n:
        return out

    a, b = n // 2, n - n // 2
    size = steps - n
    with np.errstate(invalid="ignore", over="ignore"):
        prev = (gps[a:a + size] - gps[:size]) / (a * dt)
        curr = (gps[n:] - gps[a:a + size]) / (b * dt)
        gps_world = (curr - prev) / (n * dt / 2)
        world = _rotate(imu, heading)
        smoothed = np.zeros_like(gps_world)
        # 위치 차분의 정확한 이산 가중치. 홀수 창도 합이 1이다.
        for j in range(2, n + 1):
            weight = (j - 1) / a if j <= a + 1 else (n - j + 1) / b
            smoothed += world[j:j + size] * (2 * weight / n)
        mid_heading = heading[a:a + size]
        gps_body = _rotate(gps_world, mid_heading)
        imu_body = _rotate(smoothed, mid_heading)
        delta = gps_body - imu_body
    gps_valid = _all_valid(valid_gps, n + 1) & np.isfinite(gps_body).all(axis=-1)
    imu_valid = _all_valid((np.isfinite(imu).all(axis=-1) & np.isfinite(heading))[2:], n - 1)
    imu_valid &= np.isfinite(imu_body).all(axis=-1)
    usable = gps_valid & imu_valid & np.isfinite(delta).all(axis=-1)
    out["gps_acc"][n:] = np.where(gps_valid[..., None], gps_body, np.nan)
    out["imu_acc_smooth"][n:] = np.where(imu_valid[..., None], imu_body, np.nan)
    out["acc_delta"][n:] = np.where(usable[..., None], delta, np.nan)
    out["acc_usable"][n:] = usable
    return out


@dataclass(frozen=True)
class AccelerationBaseline:
    window_s: float
    dt: float
    mean: tuple
    std: tuple
    count: int


def fit_acceleration_baseline(normal_series, *, window_s=DEFAULT_WINDOW_S, dt=1.0):
    """독립적인 무위조 실행에서 구한 원시 잔차만 전달한다. 평가 데이터로 재보정하지 않는다."""
    window_steps(window_s, dt)
    delta = np.asarray(normal_series["acc_delta"], dtype=float)
    usable = np.asarray(normal_series["acc_usable"], dtype=bool)
    samples = delta[usable & np.isfinite(delta).all(axis=-1)]
    if len(samples) < 2:
        raise ValueError("정상 잔차 표본이 부족합니다")
    mean, std = samples.mean(axis=0), samples.std(axis=0)
    if not np.isfinite(mean).all() or not np.isfinite(std).all() or np.any(std <= 0):
        raise ValueError("정상 기준 표준편차는 유한한 양수여야 합니다")
    return AccelerationBaseline(float(window_s), float(dt), tuple(mean), tuple(std), len(samples))


def normalize_acceleration(series, baseline, *, window_s=DEFAULT_WINDOW_S, dt=1.0):
    """축별 z-score와 두 축의 L2 잔차 크기. 창이 다른 기준값의 재사용은 금지."""
    window_steps(window_s, dt)
    if (not isinstance(baseline, AccelerationBaseline)
            or baseline.window_s != window_s or baseline.dt != dt):
        raise ValueError("동일한 창과 dt의 정상 기준값이 필요합니다")
    mean, std = np.asarray(baseline.mean), np.asarray(baseline.std)
    if mean.shape != (2,) or std.shape != (2,) or not np.isfinite(mean).all() or not np.isfinite(std).all() or np.any(std <= 0):
        raise ValueError("잘못된 정상 기준값입니다")
    with np.errstate(invalid="ignore", over="ignore"):
        z = (series["acc_delta"] - mean) / std
        magnitude = np.hypot(z[..., 0], z[..., 1])
    valid = series["acc_usable"] & np.isfinite(magnitude)
    return {"acc_z": np.where(valid[..., None], z, np.nan),
            "acc_residual": np.where(valid, magnitude, np.nan),
            "acc_usable": valid}
