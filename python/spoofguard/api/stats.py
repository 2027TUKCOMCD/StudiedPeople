"""통계 조회(docs/design-3tier.md 7장). 공식은 experiments.py·compare.py의 함수를 그대로 부른다.

- 세 조건 비교: 같은 (시나리오, 회피, 시드)로 짝을 지어
  1 위조 없음(탐지기 없음) · 2 위조, 탐지기 없음 · 3 위조, 탐지기 있음을 비교한다.
  위조의 영향 = 2 − 1, 탐지기의 방어 효과 = 2 − 3. 짝 비교는 McNemar(정확 이항).
- 탐지기 비교: 두 실험의 탐지기 ON 실행을 같은 (시나리오, 위조, 속도, 회피, 시드)로 짝지어 McNemar, Holm 보정.
"""
from __future__ import annotations

import math


def _wilson(k, n):
    from ..experiments import wilson_ci

    lo, hi = wilson_ci(k, n)
    return [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)]


def _prop(values):
    vals = [bool(v) for v in values if v is not None]
    n = len(vals)
    k = sum(vals)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": _wilson(k, n)}


def _median(values):
    v = sorted(x for x in values if x is not None and not (isinstance(x, float) and math.isnan(x)))
    if not v:
        return None
    m = len(v) // 2
    return round(v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2.0, 2)


def _mean(values):
    v = [x for x in values if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def _mcnemar(a, b):
    from ..compare import mcnemar
    import numpy as np

    if not a:
        return None
    r = mcnemar(np.asarray(a, dtype=bool), np.asarray(b, dtype=bool))
    return {"onlyA": int(r["onlyA"]), "onlyB": int(r["onlyB"]), "p": float(f"{r['p']:.3g}")}


def _rkey(v):
    return None if v is None else round(float(v), 6)


def three_conditions(runs):
    """runs: 한 실험의 실행 행(dict) 목록. 시나리오 × 위조 × 속도 × 회피 × 임계값마다 한 행."""
    base = {}       # (scenario, avoidance) -> {seed: run}  조건 1
    clean_on = {}   # (scenario, avoidance, threshold) -> [run]  위조 없음 + 탐지기 ON (오경보)
    off = {}        # (scenario, spoof, rate, avoidance) -> {seed: run}  조건 2
    on = {}         # (scenario, spoof, rate, avoidance, threshold) -> {seed: run}  조건 3
    for r in runs:
        sc, av = r["scenario"], r["avoidance"]
        if r["spoof_type"] == "none":
            if r["detector"]:
                clean_on.setdefault((sc, av, _rkey(r["threshold"])), []).append(r)
            else:
                base.setdefault((sc, av), {})[r["seed"]] = r
        elif r["detector"]:
            on.setdefault((sc, r["spoof_type"], _rkey(r["rate"]), av, _rkey(r["threshold"])), {})[r["seed"]] = r
        else:
            off.setdefault((sc, r["spoof_type"], _rkey(r["rate"]), av), {})[r["seed"]] = r

    rows = []
    on_bases = {k[:4] for k in on}
    keys = list(on) + [k + (None,) for k in off if k not in on_bases]
    keys.sort(key=lambda k: (k[0], k[1], -1 if k[2] is None else k[2], k[3], -1 if k[4] is None else k[4]))
    for sc, sp, rate, av, thr in keys:
        c1 = base.get((sc, av), {})
        c2 = off.get((sc, sp, rate, av), {})
        c3 = on.get((sc, sp, rate, av, thr), {})
        seeds = sorted(set(c2) & set(c3)) if c3 else sorted(c2)
        p1 = _prop([c1[s]["collided"] for s in sorted(c1)]) if c1 else None
        p2 = _prop([c2[s]["collided"] for s in sorted(c2)]) if c2 else None
        p3 = _prop([c3[s]["collided"] for s in sorted(c3)]) if c3 else None
        n1 = _prop([c1[s]["near_miss"] for s in sorted(c1)]) if c1 else None
        n2 = _prop([c2[s]["near_miss"] for s in sorted(c2)]) if c2 else None
        n3 = _prop([c3[s]["near_miss"] for s in sorted(c3)]) if c3 else None
        both12 = sorted(set(c1) & set(c2))
        fa = clean_on.get((sc, av, thr), [])
        row = {
            "scenario": sc, "spoofType": sp, "rate": rate, "avoidance": av, "threshold": thr,
            "seeds": len(seeds),
            "collision": {"none": p1, "spoofOff": p2, "spoofOn": p3},
            "nearMiss": {"none": n1, "spoofOff": n2, "spoofOn": n3},
            "minRange": {"none": _mean([r["min_range"] for r in c1.values()]) if c1 else None,
                         "spoofOff": _mean([r["min_range"] for r in c2.values()]) if c2 else None,
                         "spoofOn": _mean([r["min_range"] for r in c3.values()]) if c3 else None},
            "spoofEffect": _diff(p2, p1),              # 위조의 영향: 2 − 1
            "defenseEffect": _diff(p2, p3),            # 방어 효과: 2 − 3
            "nearSpoofEffect": _diff(n2, n1),
            "nearDefenseEffect": _diff(n2, n3),
            # 짝 비교: 같은 시드에서 한쪽만 충돌한 수
            "pairSpoof": _mcnemar([c2[s]["collided"] for s in both12], [c1[s]["collided"] for s in both12])
            if both12 else None,
            "pairDefense": _mcnemar([c2[s]["collided"] for s in seeds], [c3[s]["collided"] for s in seeds])
            if c3 and seeds else None,
            "detection": _prop([c3[s]["detected"] for s in sorted(c3)]) if c3 else None,
            "detectDelayMedian": _median([c3[s]["detect_delay"] for s in sorted(c3)]) if c3 else None,
            "falseAlarm": _prop([r["false_alarm"] for r in fa]) if fa else None,
            "exampleRuns": {"spoofOff": _example(c2), "spoofOn": _example(c3)},
        }
        rows.append(row)
    return rows


def _example(cond):
    """화면에서 재생할 대표 실행: 충돌한 실행이 있으면 그중 첫 시드, 없으면 첫 시드."""
    if not cond:
        return None
    seeds = sorted(cond)
    hit = [s for s in seeds if cond[s]["collided"]]
    return cond[(hit or seeds)[0]]["id"]


def _diff(a, b):
    if not a or not b or a["rate"] is None or b["rate"] is None:
        return None
    return round(a["rate"] - b["rate"], 4)


def compare_detectors(runs_a, runs_b):
    """두 실험의 탐지기 ON 실행 짝 비교. 시나리오마다 임계값이 여러 개면 첫 임계값(가장 작은 값)만 쓴다.

    보정값 실험은 실제 해역(nyc, sf)의 임계값이 가상 시나리오와 달라서 시나리오마다 따로 고른다.
    thresholdA·thresholdB는 모든 시나리오가 같은 값일 때만 그 값이고, 다르면 None(시나리오별 값은 thresholdsA·B).
    """
    from ..compare import holm

    def index(runs):
        per_scn = {}
        for r in runs:
            if r["detector"]:
                per_scn.setdefault(r["scenario"], set()).add(_rkey(r["threshold"]))
        pick = {sc: sorted(v, key=lambda x: (x is None, x))[0] for sc, v in per_scn.items()}
        out = {}
        for r in runs:
            if r["detector"] and _rkey(r["threshold"]) == pick[r["scenario"]]:
                out[(r["scenario"], r["spoof_type"], _rkey(r["rate"]), r["avoidance"], r["seed"])] = r
        return out, pick

    ia, pa = index(runs_a)
    ib, pb = index(runs_b)
    one = lambda pick: next(iter(set(pick.values()))) if len(set(pick.values())) == 1 else None  # noqa: E731
    ta, tb = one(pa), one(pb)
    common = sorted(set(ia) & set(ib), key=lambda k: (k[0], k[1], -1 if k[2] is None else k[2], k[3], k[4]))
    groups = {}
    for k in common:
        groups.setdefault(k[:4], []).append(k)
    rows = []
    for (sc, sp, rate, av), ks in groups.items():
        # 위조 없는 실행은 detected가 비어 있다. 센서 위조를 켠 실험은 spoof_type이 none이어도 탐지를 센다
        clean = sp == "none" and any(x[k].get("detected") is None for x in (ia, ib) for k in ks)
        field = "false_alarm" if clean else "detected"
        a = [ia[k][field] for k in ks]
        b = [ib[k][field] for k in ks]
        rows.append({
            "scenario": sc, "spoofType": sp, "rate": rate, "avoidance": av, "measure": field, "n": len(ks),
            "a": _prop(a), "b": _prop(b),
            "mcnemar": _mcnemar(a, b),
            "collisionA": _prop([ia[k]["collided"] for k in ks]),
            "collisionB": _prop([ib[k]["collided"] for k in ks]),
            "delayMedianA": _median([ia[k]["detect_delay"] for k in ks]) if field == "detected" else None,
            "delayMedianB": _median([ib[k]["detect_delay"] for k in ks]) if field == "detected" else None,
        })
    tested = [r for r in rows if r["mcnemar"] is not None]
    for r, ph in zip(tested, holm([r["mcnemar"]["p"] for r in tested])):
        r["mcnemar"]["pHolm"] = float(f"{ph:.3g}")
    return {"thresholdA": ta, "thresholdB": tb, "thresholdsA": pa, "thresholdsB": pb, "pairs": len(common),
            "rows": rows}
