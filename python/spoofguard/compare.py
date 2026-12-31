"""탐지기 5종 비교 실험: 같은 오경보 예산에서 규칙(보정 전·보정), CUSUM, 결합, ML을 같은 시드로 비교한다.

모든 탐지기가 시나리오·시드·위조 속도마다 같은 교란을 겪으므로, 두 탐지기의 차이는 짝지은 결과로 판정한다
(정확 McNemar 검정, 짝 10개는 Holm 보정). 비율에는 Wilson 95% 구간을 붙인다.

    python -m spoofguard compare --seeds 200 -o results/compare

출력: compare.json(전체 결과), summary.csv(탐지기 × 속도), mcnemar.csv(짝 비교), report.md(한국어 보고서)
설계: docs/detector-design.md §6
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import sys
import time

import numpy as np

from . import detectors, ml, numfmt
from .calibrate import CAL_SEED0, REGION_SEED0, wilson
from .scenarios import CORE, scenario_targets
from .sim import DANGER_M, DT, SCENARIOS, run_batch, run_steps
from .sweep import CURVE_SEED0, RATES, RESIDUAL_VARIANTS, TARGET_DETECT, VARIANTS, variant_runs

SCHEMA = "spoofguard.compare/1"
BLIND = (0.3, 0.8)          # 규칙 탐지기의 사각지대로 본 속도 구간(m/s, 양 끝 포함)
REPORT_RATES = (0.5, 1.0)   # 지연·위치 오차를 표에 적을 속도


def mcnemar(a, b):
    """짝지은 성공 여부 a, b(같은 모양의 bool 배열)의 정확 McNemar 검정(양측)."""
    a, b = np.asarray(a, dtype=bool).ravel(), np.asarray(b, dtype=bool).ravel()
    only_a, only_b = int((a & ~b).sum()), int((~a & b).sum())
    n = only_a + only_b
    if n == 0:
        return {"onlyA": 0, "onlyB": 0, "p": 1.0}
    k = min(only_a, only_b)
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) - n * math.log(2.0) for i in range(k + 1)]
    top = max(logs)
    tail = math.exp(top) * sum(math.exp(v - top) for v in logs)
    return {"onlyA": only_a, "onlyB": only_b, "p": min(1.0, 2.0 * tail)}


def holm(pvals):
    """Holm 단계 하강 보정."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    out = [1.0] * len(pvals)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvals) - rank) * pvals[i]))
        out[i] = running
    return out


def _prop(hits):
    hits = np.asarray(hits, dtype=bool).ravel()
    k, n = int(hits.sum()), int(hits.size)
    lo, hi = wilson(k, n)
    # 반올림하지 않는다. 보고서가 한 번만 반올림한다(numfmt).
    return {"rate": None if n == 0 else k / n, "k": k, "n": n, "ci95": [float(lo), float(hi)]}


def _median(v):
    v = np.asarray(v, dtype=float).ravel()
    v = v[~np.isnan(v)]
    return None if v.size == 0 else round(float(np.median(v)), 1)


def _min_rate(detect, rates):
    """이 속도 이상이면 항상 TARGET_DETECT 이상 탐지되는 가장 느린 속도."""
    found = None
    for i in range(len(rates) - 1, -1, -1):
        if detect[i] >= TARGET_DETECT:
            found = rates[i]
        else:
            break
    return found


def _per_hour(p, run_s):
    """실행(평균 run_s초)당 오경보 비율 → 시간당 오경보 횟수(포아송 근사)."""
    return None if p is None or p >= 1.0 else round(-math.log(1.0 - p) / (run_s / 3600.0), 2) + 0.0   # -0 → 0


def run_compare(seeds=200, scenarios=None, rates=RATES, variants=VARIANTS, avoidance=True, profile="random",
                quiet=False, on_progress=None, keep_runs=False):
    """on_progress(done, total, label)를 주면 시나리오 하나가 끝날 때마다 부른다(api worker의 진행률).

    keep_runs가 참이면 실행별 결과 배열을 "_runs"에 담는다. JSON으로 쓸 수 없으므로 write_outputs가 runs.npz로 따로 쓴다.
    시드 단위 재표집(tools/resample.py)이 쓴다.
    """
    scenarios = list(scenarios or CORE)
    rates = [float(r) for r in rates]
    variants = [dict(v) for v in variants]
    residual_only = all(v["detector"] in detectors.RESIDUAL_CUSUMS for v in variants)
    nv, s = len(variants), int(seeds)
    v_det = np.array([v["detector"] for v in variants])
    v_thr = np.array([v.get("threshold", np.nan) for v in variants], dtype=float)
    acc = {k: [] for k in ("det", "delay", "err", "coll", "near", "ground", "coll_off", "near_off", "ground_off",
                           "fa", "run_s", "jump_det", "jump_delay")}
    t0 = time.perf_counter()
    for scn in scenarios:
        vr = variant_runs(scn, s, rates, variants, avoidance, profile)
        on, off, clean = vr["on"], vr["off"], vr["clean"]
        steps = run_steps(scn)
        cap = scenario_targets(scn, DT, steps * DT)["aim"]["cap"]
        det = on["alarm_t"] >= on["spoof_start"]
        delay = np.where(det, on["alarm_t"] - on["spoof_start"], np.nan)
        acc["det"].append(det)
        acc["delay"].append(delay)
        acc["err"].append(np.minimum(cap, np.asarray(rates)[:, None, None] * delay))   # 경보 때 GPS가 끌려간 거리
        acc["coll"].append(~np.isnan(on["collision_t"]))
        acc["near"].append((on["min_range"] < DANGER_M) | ~np.isnan(on["ground_t"]))
        acc["ground"].append(~np.isnan(on["ground_t"]))
        acc["coll_off"].append(~np.isnan(off["collision_t"]))
        acc["near_off"].append((off["min_range"] < DANGER_M) | ~np.isnan(off["ground_t"]))
        acc["ground_off"].append(~np.isnan(off["ground_t"]))
        acc["fa"].append(~np.isnan(clean["alarm_t"]))
        acc["run_s"].append(np.where(np.isnan(clean["arrive_t"]), steps * DT, clean["arrive_t"]))
        jv = np.repeat(np.arange(nv), s)
        jump = run_batch(scn, "jump", 0.0, np.tile(np.arange(s), nv), True, vr["noise"], threshold=v_thr[jv],
                         detector=v_det[jv], avoidance=avoidance)
        jdet = (jump["alarm_t"] >= jump["spoof_start"]).reshape(nv, s)
        acc["jump_det"].append(jdet)
        acc["jump_delay"].append(np.where(jdet, (jump["alarm_t"] - jump["spoof_start"]).reshape(nv, s), np.nan))
        for j, v in enumerate(variants):
            if detectors.plugins_is(v["detector"]):   # 플러그인: 그 플러그인의 임계값만
                used = {"threshold": float(vr["rule_threshold"][j])}
                v.setdefault("byScenario", {})[scn] = used
                continue
            if v["detector"] in detectors.RESIDUAL_CUSUMS:
                used = detectors.residual_limits(v["detector"], detectors.params_for(scn, profile=profile))
            else:
                used = {"threshold": round(float(vr["rule_threshold"][j]), 2), "h": round(float(vr["cusum_h"][j]), 2)}
            if v["detector"] == "ml":
                used["z"] = round(float(detectors.params_for(scn, profile=profile)["ml"]["z"]), 3)
            v.setdefault("byScenario", {})[scn] = used
        if not quiet:
            print(f"  {scn} 완료 ({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
        if on_progress is not None:
            on_progress(scenarios.index(scn) + 1, len(scenarios), SCENARIOS[scn]["label"])
    a = {k: np.stack(v) for k, v in acc.items()}   # 앞 축 = 시나리오
    # det 등: [시나리오, 속도, 변형, 시드] → 변형을 앞으로
    on_v = lambda x: np.moveaxis(x, 2, 0)          # [변형, 시나리오, 속도, 시드]
    det, delay, err = on_v(a["det"]), on_v(a["delay"]), on_v(a["err"])
    coll, near, ground = on_v(a["coll"]), on_v(a["near"]), on_v(a["ground"])
    fa = np.moveaxis(a["fa"], 1, 0)               # [변형, 시나리오, 시드]
    jump_det, jump_delay = np.moveaxis(a["jump_det"], 1, 0), np.moveaxis(a["jump_delay"], 1, 0)
    blind = np.array([BLIND[0] <= r <= BLIND[1] for r in rates])
    ridx = {r: rates.index(r) for r in REPORT_RATES if r in rates}

    # 실제로 쓴 임계값. 해역별 보정으로 시나리오마다 다르면 한 값으로 적지 않는다(None, thresholdsByScenario에 있음).
    for v in variants:
        for key in ("threshold", "h", "z", "h_turn", "h_speed"):
            vals = {u[key] for u in v["byScenario"].values() if key in u}
            v[key] = vals.pop() if len(vals) == 1 else None

    validation = {} if residual_only else dict(detectors.PARAMS.get("validation") or {})
    by_kind = {}
    if not residual_only:
        default = detectors.PARAMS.get("budget"), _cal_seeds(scenarios, profile)
        by_kind = {v["detector"]: default for v in variants}
    for v in variants:
        kind = v["detector"]
        if kind in detectors.RESIDUAL_CUSUMS:
            meta = _residual_record(kind, v["byScenario"], profile)
            by_kind[kind] = meta.get("budget"), _residual_seeds(meta)
            if meta:
                validation[kind] = meta["validation"][kind]
    # 머리말은 모든 구성에 공통인 경우만 쓴다. 다르면 각 행에 따로 남긴다.
    common = set(by_kind.values())
    budget, cal_seeds = next(iter(common)) if len(common) == 1 else (None, "공통 기록 없음")

    rows = []
    for j, v in enumerate(variants):
        detect = [float(det[j, :, i].mean()) for i in range(len(rates))]
        fa_p = _prop(fa[j])
        row_budget, row_seeds = by_kind[v["detector"]]
        rows.append({
            "id": v["id"], "label": v["label"], "detector": v["detector"],
            "threshold": v.get("threshold"), "h": v.get("h"), "z": v.get("z"),
            **{k: v[k] for k in detectors.RESIDUAL_CUSUMS.get(v["detector"], ())},
            "thresholdsByScenario": [v["byScenario"][scn] for scn in scenarios],
            "falseAlarm": fa_p,
            **({"budget": row_budget, "calibrationSeeds": row_seeds} if len(common) > 1 else {}),
            "overBudget": bool(row_budget is not None and fa_p["ci95"][0] > row_budget),
            "falseAlarmPerHour": _per_hour(fa_p["rate"], float(a["run_s"][:, j].mean())),
            "falseAlarmByScenario": [_prop(fa[j, k])["rate"] for k in range(len(scenarios))],
            "detect": [_prop(det[j, :, i]) for i in range(len(rates))],
            "minRate": _min_rate(detect, rates),
            "minRateByScenario": [_min_rate([float(det[j, k, i].mean()) for i in range(len(rates))], rates)
                                  for k in range(len(scenarios))],
            "blindDetect": _prop(det[j][:, blind]),
            "delayMedian": [_median(delay[j, :, i]) for i in range(len(rates))],
            "errorMedian": [_median(err[j, :, i]) for i in range(len(rates))],
            "jumpDetect": _prop(jump_det[j]),
            "jumpDelayMedian": _median(jump_delay[j]),
            "collision": _prop(coll[j]),
            "near": _prop(near[j]),
            "grounding": _prop(ground[j]),
            "blindNear": _prop(near[j][:, blind]),
        })

    pairs = []
    for i in range(nv):
        for j in range(i + 1, nv):
            pairs.append({
                "a": variants[i]["id"], "b": variants[j]["id"],
                "blind": mcnemar(det[i][:, blind], det[j][:, blind]),
                "byRate": [mcnemar(det[i, :, r], det[j, :, r]) for r in range(len(rates))],
                "falseAlarm": mcnemar(fa[i], fa[j]),
            })
    for key in ("blind", "falseAlarm"):
        for pr, ph in zip(pairs, holm([pr[key]["p"] for pr in pairs])):
            pr[key]["pHolm"] = ph

    model = None if residual_only else ml.load_model()
    out = {
        "schema": SCHEMA,
        "meta": {
            "createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
            "seconds": round(time.perf_counter() - t0, 1),
            "scenarios": scenarios,
            "scenarioLabels": [SCENARIOS[k]["label"] for k in scenarios],
            "seeds": s, "seed0": CURVE_SEED0, "rates": rates, "profile": profile, "avoidance": bool(avoidance),
            "budget": budget, "targetDetect": TARGET_DETECT, "blind": list(BLIND),
            "reportRates": list(ridx), "danger": DANGER_M,
            "runs": int(det.size + fa.size + jump_det.size + a["coll_off"].size),
            "validation": validation or None,
            "calibrationSeeds": cal_seeds,
            "numpy": np.__version__,
        },
        "variants": rows,
        "off": {"collision": _prop(a["coll_off"]), "near": _prop(a["near_off"]), "grounding": _prop(a["ground_off"]),
                "blindNear": _prop(a["near_off"][:, blind])},
        "pairs": pairs,
        "mlCv": model.get("cv") if model else None,
        "mlTraining": model.get("training") if model else None,
    }
    if keep_runs:   # 축: 변형, 시나리오, (속도), 시드. off는 변형 축이 없다
        out["_runs"] = {"variants": np.array([v["id"] for v in variants]), "scenarios": np.array(scenarios),
                        "rates": np.asarray(rates), "seed0": np.int64(CURVE_SEED0),
                        "det": det, "delay": delay, "near": near, "coll": coll, "ground": ground, "fa": fa,
                        "jumpDet": jump_det, "nearOff": a["near_off"], "collOff": a["coll_off"],
                        "groundOff": a["ground_off"]}
    return out


# --- 출력 -----------------------------------------------------------------------------------------------

def _pct(p, nd=1):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율로 쓴다."""
    if p is None or (isinstance(p, dict) and p.get("rate") is None):
        return "–"
    return numfmt.prop(p, nd) + "%"


def _ci(pr):
    return f"{_pct(pr)} ({_pct(pr['ci95'][0])}~{_pct(pr['ci95'][1])})"


def _num(v, unit=""):
    return "–" if v is None else f"{v:g}{unit}"


def _pval(p):
    return numfmt.pvalue(p, 3, below="<")


def _cfg(detector, u):
    if detector in detectors.RESIDUAL_CUSUMS:
        return detectors.residual_label(detector, u)
    if detector == "ml":
        return f"로짓 {u.get('z')}"
    if detector == "cusum":
        return f"h {u['h']}"
    if detector == "fused":
        return f"{u['threshold']} m · h {u['h']}"
    if detectors.plugins_is(detector):          # 플러그인 점수는 거리가 아니다. 유효숫자 넷으로 쓴다
        return f"임계값 {u['threshold']:.4g}"
    return f"{u['threshold']} m"


PROFILE_TEXT = {"random": "평가용 무작위", "fixed": "시연용 고정", "channel": "좁은 수로(평가용 무작위 + 수로 조류 바뀜)"}


def _residual_record(kind, by_scenario, profile):
    """활성 임계값과 공통 정보, 해당 구성의 보정 및 검증 기록이 모두 같을 때만 합산 결과에 표시한다."""
    first = next(iter(by_scenario.values()))
    if any(limits != first for limits in by_scenario.values()):
        return {}

    def relevant(record):
        common = {k: v for k, v in record.items() if k not in ("calibration", "validation")}
        return common, (record.get("calibration") or {}).get(kind), (record.get("validation") or {}).get(kind)

    records = [detectors.residual_calibration(kind, first, sc, profile) for sc in by_scenario]
    expected = relevant(records[0])
    return records[0] if all(relevant(r) == expected for r in records[1:]) else {}


def _residual_seeds(meta):
    if not all(k in meta for k in ("seed0", "seeds", "profile")):
        return "구성별 기록 없음"
    first = meta["seed0"]
    return f"가상 시나리오 {first}~{first + meta['seeds'] - 1} ({meta['profile']})"


def _cal_seeds(scenarios, profile=None):
    """보고서 머리말에 적을 보정 시드 범위(가상 시나리오 값과 해역별 값이 다르다)."""
    p = detectors.params_for(None, profile=profile)
    out = []
    if any(detectors.params_for(sc, profile=profile).get("region") is None for sc in scenarios):
        n = p.get("seeds")
        out.append(f"가상 시나리오 {CAL_SEED0}~{CAL_SEED0 + n - 1}" if n else "가상 시나리오")
    spans = sorted({f"{REGION_SEED0}~{REGION_SEED0 + p['regions'][sc]['seeds'] - 1}"
                    for sc in scenarios if p.get("regions", {}).get(sc, {}).get("seeds")})
    if spans:
        out.append(f"해역마다 {', '.join(spans)}")
    return ", ".join(out) or "기록 없음"


def report_md(res):
    m, vs = res["meta"], res["variants"]
    rates = m["rates"]
    lab = {v["id"]: v["label"] for v in vs}
    over = {v["id"]: v.get("overBudget", False) for v in vs}
    has_residuals = any(v["detector"] in detectors.RESIDUAL_CUSUMS for v in vs)
    L = []
    L.append(f"# 탐지기 {len(vs)}종 비교 보고서\n")
    L.append(f"- 생성: {m['createdAt']} · 소요 {m['seconds']}초 · 실행 {m['runs']:,}개")
    L.append(f"- 시나리오: {', '.join(m['scenarioLabels'])} · 시나리오마다 시드 {m['seeds']}개({m['seed0']}~)")
    L.append(f"- 교란: {PROFILE_TEXT.get(m['profile'], m['profile'])} · 회피 {'켬' if m['avoidance'] else '끔'}"
             f" · 오경보 예산 {_pct(m['budget'], 0)}(보정 시드 {m.get('calibrationSeeds') or '1~400'})"
             f" · 탐지 기준 {_pct(m['targetDetect'], 0)}")
    L.append(f"- 같은 시나리오·시드·속도는 모든 탐지기에서 같은 교란을 쓴다. 짝 비교는 정확 McNemar 검정(Holm 보정)이다. 이 검정과 Wilson 구간은 실행을 서로 독립으로 본다. 같은 시드의 의존을 반영한 구간과 검정은 `tools/resample.py`로 잰다(docs/resampling.md).\n")

    if has_residuals:
        L.append("- 잔차별 CUSUM은 켠 잔차 중 하나라도 자기 h를 넘으면 경보한다. "
                 "오경보 예산은 구성마다 따로 적용한다. 보정과 비교의 시드나 교란이 다르면 오경보율도 달라질 수 있다.")
        if m.get("budget") is None:
            for v in vs:
                info = (f"오경보 예산 {_pct(v['budget'])}, 보정 시드 {v['calibrationSeeds']}"
                        if v.get("budget") is not None else "오경보 예산과 보정 시드 미기록")
                L.append(f"- {v['label']} {info}")
        L.append("")
    L.append("## 1. 요약표\n")
    r0, r1 = (m["reportRates"] + [None, None])[:2]
    L.append(f"| 탐지기 | 설정 | 오경보 (95% 구간) | 시간당 오경보 | 90% 탐지 하한 | 사각지대 {m['blind'][0]}~{m['blind'][1]} m/s 탐지 "
             f"| 지연 중앙값 {r0} / {r1} m/s | 탐지 때 GPS 끌림 {r0} / {r1} m/s | 점프 탐지 · 지연 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    mixed = False
    keys = {"ml": ("z",), "cusum": ("h",), "fused": ("threshold", "h"), **detectors.RESIDUAL_CUSUMS}
    for v in vs:
        if any(v.get(k) is None for k in keys.get(v["detector"], ("threshold",))):
            cfg = "시나리오마다 다름(아래)"
            mixed = True
        else:
            cfg = _cfg(v["detector"], v)
        i0 = rates.index(r0) if r0 in rates else None
        i1 = rates.index(r1) if r1 in rates else None
        dl = f"{_num(v['delayMedian'][i0] if i0 is not None else None, ' s')} / {_num(v['delayMedian'][i1] if i1 is not None else None, ' s')}"
        er = f"{_num(v['errorMedian'][i0] if i0 is not None else None, ' m')} / {_num(v['errorMedian'][i1] if i1 is not None else None, ' m')}"
        L.append(f"| {v['label']}{' ※' if v.get('overBudget') else ''} | {cfg} | {_ci(v['falseAlarm'])} | {_num(v['falseAlarmPerHour'])} "
                 f"| {_num(v['minRate'], ' m/s')} | {_ci(v['blindDetect'])} | {dl} | {er} "
                 f"| {_pct(v['jumpDetect'])} · {_num(v['jumpDelayMedian'], ' s')} |")
    L.append("")
    if mixed:
        intro = ("시나리오마다 다른 임계값은 detector_params.json의 regions에서 읽었다." if has_residuals else
                 "설정이 시나리오마다 다른 탐지기는 해역별로 다시 보정한 임계값을 썼다(detector_params.json의 regions).")
        L.append(f"- {intro} 시나리오별 값: " + "; ".join(
                     f"{m['scenarioLabels'][k]} " + ", ".join(
                         f"{v['label']} {_cfg(v['detector'], v['thresholdsByScenario'][k])}" for v in vs)
                     for k in range(len(m['scenarioLabels']))) + ".")
    if any(over.values()):
        L.append("- ※ 오경보율의 95% 구간 하한이 예산을 넘는 탐지기. 탐지율을 다른 탐지기와 같은 조건에서 비교할 수 없다.")
    L.append("- 90% 탐지 하한: 이 속도 이상의 모든 서서히 틀기를 90% 이상 잡는 가장 느린 속도(이 보고서의 시나리오를 합친 탐지율 기준).")
    L.append("- 탐지 때 GPS 끌림: 경보 순간 위조가 GPS 위치를 끌어간 거리 = min(상한, 속도 × 지연).\n")

    L.append("## 2. 위조 속도별 탐지율 (시나리오 합침)\n")
    L.append("| 속도 (m/s) | " + " | ".join(v["label"] for v in vs) + " |")
    L.append("|---|" + "---|" * len(vs))
    digits = 1 if has_residuals else 0
    for i, r in enumerate(rates):
        L.append(f"| {r:g} | " + " | ".join(_pct(v["detect"][i], digits) for v in vs) + " |")
    L.append("")

    L.append("## 3. 시나리오별 90% 탐지 하한과 오경보\n")
    L.append("| 탐지기 | " + " | ".join(m["scenarioLabels"]) + " |")
    L.append("|---|" + "---|" * len(m["scenarios"]))
    for v in vs:
        L.append(f"| {v['label']} | " + " | ".join(
            f"{_num(a, ' m/s')} (오경보 {_pct(b)})" if has_residuals else
            f"{_num(a, ' m/s')} · {_pct(b, 0)}" for a, b in zip(v["minRateByScenario"], v["falseAlarmByScenario"])) + " |")
    L.append("\n칸마다 \"90% 탐지 하한 · 오경보율\". 시나리오 하나에 시드가 적어 오경보율의 구간은 넓다.\n")

    L.append(f"## 4. 짝 비교 (정확 McNemar, 사각지대 {m['blind'][0]}~{m['blind'][1]} m/s 실행을 모두 합침)\n")
    L.append("| A | B | A만 탐지 | B만 탐지 | p | Holm p | 판정 (α=0.05) | 오경보 A만 · B만 · Holm p |")
    L.append("|---|---|---|---|---|---|---|---|")
    for pr in res["pairs"]:
        b, f = pr["blind"], pr["falseAlarm"]
        if b["pHolm"] < 0.05:
            verdict = f"{lab[pr['a']] if b['onlyA'] > b['onlyB'] else lab[pr['b']]} 우세"
        else:
            verdict = "차이 없음"
        flagged = [lab[k] for k in (pr["a"], pr["b"]) if over[k]]
        if flagged:
            verdict += f" (※ {', '.join(flagged)}는 오경보 예산 초과)"
        L.append(f"| {lab[pr['a']]} | {lab[pr['b']]} | {b['onlyA']} | {b['onlyB']} | {_pval(b['p'])} | {_pval(b['pHolm'])} "
                 f"| {verdict} | {f['onlyA']} · {f['onlyB']} · {_pval(f['pHolm'])} |")
    L.append("")
    L.append("판정은 탐지율만 본다. 오경보 열의 Holm p가 0.05보다 작으면 두 탐지기의 오경보율도 다르다는 뜻이다.\n")

    L.append("## 5. 회피를 켰을 때의 위험 (모든 속도 합침)\n")
    L.append("| 탐지기 | 충돌 | 근접 위험(200 m 이내 또는 좌초) | 좌초 | 사각지대에서 근접 위험 |")
    L.append("|---|---|---|---|---|")
    off = res["off"]
    L.append(f"| 탐지기 OFF | {_pct(off['collision'])} | {_pct(off['near'])} | {_pct(off['grounding'])} "
             f"| {_pct(off['blindNear'])} |")
    for v in vs:
        L.append(f"| {v['label']} | {_pct(v['collision'])} | {_pct(v['near'])} | {_pct(v['grounding'])} "
                 f"| {_pct(v['blindNear'])} |")
    L.append("")

    if res.get("mlCv"):
        cv, tr = res["mlCv"], res["mlTraining"]
        L.append("## 6. ML 탐지기 일반화 (시나리오 하나 빼기 교차 검증)\n")
        L.append(f"학습: 실행 {tr['runs']}개(스텝 {tr['rows']:,}개, 양성 {_pct(tr['positiveShare'])}), 시드 {tr['seed0']}~, "
                 f"서서히 틀기 속도 {tr['rateRange'][0]}~{tr['rateRange'][1]} m/s 로그 균등, 학습 AUC {tr['trainAuc']}. "
                 f"뺀 시나리오의 경보 기준은 나머지 시나리오의 위조 없는 실행으로 예산 {_pct(cv['budget'], 0)}에 맞췄다.\n")
        bins = cv["folds"][0]["detect_by_rate"]
        L.append("| 뺀 시나리오 | AUC | 오경보 | " + " | ".join(f"{b['rate'][0]}~{b['rate'][1]} m/s" for b in bins) + " | 점프 |")
        L.append("|---|---|---|" + "---|" * len(bins) + "---|")
        for f in cv["folds"]:
            L.append(f"| {f['heldOut']} | {f['auc']} | {_pct(f['false_alarm'])} | "
                     + " | ".join(_pct(b["detect"], 0) for b in f["detect_by_rate"]) + f" | {_pct(f['detect_jump'], 0)} |")
        L.append("")

    L.append(f"## {7 if res.get('mlCv') else 6}. 해석할 때 주의할 점\n")
    L.append("- 모든 수치는 시뮬레이터 안의 결과다. 교란 모델(조류·바람·GPS 튐·센서 오차)이 실제 해역과 다르면 순위가 바뀔 수 있다.")
    if not has_residuals:
        L.append("- 오경보 예산은 보정 시드에서 맞췄고, 여기 시드에서는 표본 오차만큼 예산을 넘거나 밑돈다. 짝 비교의 오경보 열로 확인한다.")
    L.append("- 위조 모양은 일정 속도 서서히 틀기와 점프뿐이다. 가속·사인파 같은 다른 모양은 아직 평가하지 않았다.")
    L.append("- 0.2 m/s 이하의 느린 위조는 조류와 물리적으로 같은 신호라 GPS·추측항법만으로는 어느 탐지기도 잘 잡지 못한다.")
    return "\n".join(L) + "\n"


def write_outputs(res, outdir):
    os.makedirs(outdir, exist_ok=True)
    runs = res.get("_runs")
    if runs is not None:
        np.savez_compressed(os.path.join(outdir, "runs.npz"), **runs)
    with open(os.path.join(outdir, "compare.json"), "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in res.items() if k != "_runs"}, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    rates = res["meta"]["rates"]
    with open(os.path.join(outdir, "summary.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["detector", "rate", "detect", "detect_lo", "detect_hi", "n", "delay_median_s", "error_median_m"])
        for v in res["variants"]:
            for i, r in enumerate(rates):
                d = v["detect"][i]
                w.writerow([v["id"], r, d["rate"], d["ci95"][0], d["ci95"][1], d["n"], v["delayMedian"][i], v["errorMedian"][i]])
    with open(os.path.join(outdir, "mcnemar.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["a", "b", "scope", "only_a", "only_b", "p", "p_holm"])
        for pr in res["pairs"]:
            w.writerow([pr["a"], pr["b"], "blind", pr["blind"]["onlyA"], pr["blind"]["onlyB"], pr["blind"]["p"], pr["blind"]["pHolm"]])
            w.writerow([pr["a"], pr["b"], "false_alarm", pr["falseAlarm"]["onlyA"], pr["falseAlarm"]["onlyB"],
                        pr["falseAlarm"]["p"], pr["falseAlarm"]["pHolm"]])
            for r, mm in zip(rates, pr["byRate"]):
                w.writerow([pr["a"], pr["b"], f"rate={r:g}", mm["onlyA"], mm["onlyB"], mm["p"], ""])
    with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report_md(res))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard compare", description="탐지기들을 같은 시드로 비교한다 (기본 5종)")
    ap.add_argument("--residuals", action="store_true", help="잔차별 CUSUM 세 구성만 비교한다")
    ap.add_argument("--seeds", type=int, default=200, help="시나리오마다 쓸 시드 수")
    ap.add_argument("--scenarios", nargs="+", choices=list(SCENARIOS), default=None,
                    help=f"비교할 시나리오(기본: 보정·학습에 쓴 {', '.join(CORE)})")
    ap.add_argument("--no-avoid", action="store_true", help="충돌 회피를 끈다")
    ap.add_argument("--profile", choices=["random", "channel"], default="random",
                    help="교란 프로필. channel은 수로 조류 바뀜을 넣는다. 따로 보정하지 않은 구성은 기본값을 쓴다")
    ap.add_argument("-o", "--out", help="출력 폴더 (기본 results/compare, --residuals이면 results/compare-residuals)")
    ap.add_argument("--save-runs", action="store_true", help="실행별 결과를 runs.npz로도 쓴다(tools/resample.py가 읽는다)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if a.out is None:
        a.out = "results/compare-residuals" if a.residuals else "results/compare"
    if a.residuals:
        variants = RESIDUAL_VARIANTS
    elif ml.load_model() is None:
        print("ML 모델(ml_model.json)이 없어 ML을 빼고 비교합니다", file=sys.stderr)
        variants = [v for v in VARIANTS if v["detector"] != "ml"]
    else:
        variants = VARIANTS
    res = run_compare(a.seeds, a.scenarios, variants=variants, avoidance=not a.no_avoid, profile=a.profile, quiet=a.quiet,
                      keep_runs=a.save_runs)
    write_outputs(res, a.out)
    if not a.quiet:
        for v in res["variants"]:
            print(f"  {v['label']:<16} 오경보 {_pct(v['falseAlarm'])} · 90% 하한 {_num(v['minRate'], ' m/s')} · "
                  f"사각지대 탐지 {_pct(v['blindDetect'])}", file=sys.stderr)
        print(f"{a.out}에 compare.json · summary.csv · mcnemar.csv · report.md를 썼습니다 ({res['meta']['seconds']}초)",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
