"""두 번째 탐지기(겉보기 조류 CUSUM) 타당성 실험.

같은 오경보율(위조 없는 실행의 5% 이하)에서 지금의 규칙 기반 탐지기와 비교한다.
탐지기는 항법에 영향을 주지 않는 탐지기 OFF 실행의 기록(GPS, 침로, 측정 잡음)으로 사후 계산한다.
임계값은 시드 1~100으로 고르고(보정), 성능은 시드 101~200으로 잰다(평가).

    cd python && ../.venv/bin/python experiments/detector_feasibility.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spoofguard.sim import DT, DURATION, OWN_SPEED, SCENARIOS, _unit, make_noise, run_batch  # noqa: E402

RATES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5]
FA_TARGET = 0.05
GAIN, HOLD = 0.02, 5             # 규칙 기반 탐지기와 같은 상보 필터
WARMUP, TAU_SLOW = 60, 300.0     # CUSUM: 처음 60 s는 기준만 잡고, 기준 조류는 300 s로 천천히 따라간다
BLIND = [0.3, 0.4, 0.5, 0.6, 0.8]


def record(scenario, seeds):
    """OFF 실행을 기록하고 탐지기 입력(GPS, 속력계·자이로 속도)을 꺼낸다."""
    n = int(round(DURATION / DT))
    noise = make_noise(seeds, n)
    s = len(seeds)
    out = {}
    for spoof, rates in (("drift", RATES), ("none", [0.0])):
        rate = np.repeat(rates, s)
        sidx = np.tile(np.arange(s), len(rates))
        res = run_batch(scenario, spoof, rate, sidx, False, noise, avoidance=False, record=True)
        gps, hdg = res["frames"]["gps"], res["frames"]["hdg"]
        nh, ns = noise["hdg"][sidx].T, noise["spd"][sidx].T
        vm = np.zeros_like(gps)
        vm[1:] = (OWN_SPEED + ns[:-1])[..., None] * _unit(hdg[1:] + nh[:-1])
        # 충돌 뒤에는 측정 모델이 달라지므로 그 전까지의 경보만 센다.
        until = np.where(np.isnan(res["collision_t"]), np.inf, res["collision_t"])
        out[spoof] = {"gps": gps, "vm": vm, "rate": rate, "until": until}
    return out


def residuals(gps, vm):
    """상보 필터 잔차 벡터(스텝, 실행, 2). 경보 뒤 추측항법 전환은 첫 경보만 보므로 필요 없다."""
    est = gps[0].copy()
    r = np.zeros_like(gps)
    for i in range(1, gps.shape[0]):
        pred = est + vm[i] * DT
        r[i] = gps[i] - pred
        est = pred + GAIN * r[i]
    return r


def first_alarm(flags):
    """(스텝, 실행) 경보 여부 → 실행별 첫 경보 시각(없으면 inf)."""
    hit = flags.any(axis=0)
    return np.where(hit, flags.argmax(axis=0) * DT, np.inf)


def rule_alarm(r, thr):
    over = np.hypot(r[..., 0], r[..., 1]) > thr
    run = np.zeros(over.shape[1], dtype=int)
    flags = np.zeros_like(over)
    for i in range(over.shape[0]):
        run = np.where(over[i], run + 1, 0)
        flags[i] = run >= HOLD
    return first_alarm(flags)


def cusum_stat(r, delta):
    """겉보기 조류(= 잔차 × GAIN)가 기준 조류에서 벗어난 만큼을 누적한다."""
    c_fast = GAIN * r / DT
    c_slow = c_fast[WARMUP].copy()
    g = np.zeros(r.shape[1])
    out = np.zeros(r.shape[:2])
    for i in range(WARMUP, r.shape[0]):
        c_slow = c_slow + (c_fast[i] - c_slow) * DT / TAU_SLOW
        d = np.hypot(*(c_fast[i] - c_slow).T)
        g = np.maximum(0.0, g + d - delta)
        out[i] = g
    return out


def score(alarm, data, start):
    """위조 실행의 속도별 탐지율·지연 중앙값, 위조 없는 실행의 오경보율."""
    none_alarm, drift_alarm = alarm
    fa = float(np.mean(none_alarm < data["none"]["until"]))
    rate = data["drift"]["rate"]
    ok = (drift_alarm >= start) & (drift_alarm < data["drift"]["until"])
    det, delay = [], []
    for v in RATES:
        m = rate == v
        det.append(float(np.mean(ok[m])))
        d = drift_alarm[m & ok] - start
        delay.append(float(np.median(d)) if d.size else None)
    return fa, det, delay


def calibrate(data, start, make_alarm, grid):
    """오경보율이 목표 이하인 설정 중 사각지대 탐지율 평균이 가장 높은 것을 고른다."""
    best = None
    for params in grid:
        fa, det, _ = score(make_alarm(data, params), data, start)
        if fa > FA_TARGET:
            continue
        blind = np.mean([det[RATES.index(v)] for v in BLIND])
        if best is None or blind > best[0]:
            best = (blind, params)
    return best[1]


def run_rule(data, thr):
    return (rule_alarm(residuals(data["none"]["gps"], data["none"]["vm"]), thr),
            rule_alarm(residuals(data["drift"]["gps"], data["drift"]["vm"]), thr))


_cache = {}


def run_cusum(data, params):
    delta, h = params
    out = []
    for key in ("none", "drift"):
        ck = (id(data), key, delta)
        if ck not in _cache:
            _cache[ck] = cusum_stat(residuals(data[key]["gps"], data[key]["vm"]), delta)
        out.append(first_alarm(_cache[ck] > h))
    return tuple(out)


def run_fused(data, params):
    """규칙(큰 위조를 빨리) OR CUSUM(느린 위조를 끈기 있게). 둘 중 먼저 울린 경보."""
    thr, delta, h = params
    rule = run_rule_cached(data, thr)
    cus = run_cusum(data, (delta, h))
    return tuple(np.minimum(a, b) for a, b in zip(rule, cus))


_rule_cache = {}


def run_rule_cached(data, thr):
    key = (id(data), thr)
    if key not in _rule_cache:
        _rule_cache[key] = run_rule(data, thr)
    return _rule_cache[key]


def main():
    cal_seeds, test_seeds = range(1, 101), range(101, 201)
    rule_grid = [float(v) for v in range(10, 61)]
    cusum_grid = [(d, h) for d in (0.03, 0.05, 0.08, 0.12) for h in np.arange(1.0, 40.0, 0.5)]
    fmt = lambda xs: " ".join(f"{x:4.0%}" for x in xs)
    print(f"속도(m/s)          {' '.join(f'{v:>4}' for v in RATES)}")
    for sc in SCENARIOS:
        start = SCENARIOS[sc]["spoof_start"]
        cal, test = record(sc, cal_seeds), record(sc, test_seeds)
        thr = calibrate(cal, start, run_rule, rule_grid)
        cus = calibrate(cal, start, run_cusum, cusum_grid)
        fa_r, det_r, dl_r = score(run_rule(test, thr), test, start)
        fa_c, det_c, dl_c = score(run_cusum(test, cus), test, start)
        fused_grid = [(t, 0.05, h) for t in range(16, 41, 2) for h in np.arange(20.0, 60.0, 2.0)]
        fus = calibrate(cal, start, run_fused, fused_grid)
        fa_f, det_f, dl_f = score(run_fused(test, fus), test, start)
        print(f"\n[{sc}] 보정: 규칙 임계 {thr:.0f} m · CUSUM δ={cus[0]} h={cus[1]}")
        print(f"  규칙  오경보 {fa_r:4.0%} | 탐지율 {fmt(det_r)}")
        print(f"  CUSUM 오경보 {fa_c:4.0%} | 탐지율 {fmt(det_c)}")
        d = lambda xs: " ".join("   -" if x is None else f"{x:4.0f}" for x in xs)
        print(f"  지연 중앙값(s) 규칙 {d(dl_r)}")
        print(f"  결합  오경보 {fa_f:4.0%} | 탐지율 {fmt(det_f)}   (규칙 {fus[0]} m OR CUSUM h={fus[2]})")
        print(f"  지연 중앙값(s) CUSUM {d(dl_c)}")
        print(f"  지연 중앙값(s) 결합  {d(dl_f)}")
        dev = lambda xs: " ".join("   -" if x is None else f"{x * v:4.0f}" for x, v in zip(xs, RATES))
        print(f"  탐지 때 항로 이탈(m) 규칙 {dev(dl_r)} | CUSUM {dev(dl_c)} | 결합 {dev(dl_f)}")
        _cache.clear()
        _rule_cache.clear()


if __name__ == "__main__":
    main()
