"""가상 공격자: 공격 방식(GPS 위조·재밍·AIS 위조) 설명, 공격 의도를 담은 시나리오 모음, 공격 방식별 탐지기 평가.

공격 방식의 계산은 sim.run_batch에 있다(SPOOF_TYPES, ATTACK). 자이로와 속력계 위조의 계산은 sensor_spoof.py에 있다. 이 모듈은 그것을 사람이 읽을 수 있게 설명하고,
시나리오(해역·교통) × 공격 방식 × 공격 의도를 묶은 "공격 시나리오"를 정의하고, 탐지기 5종이 각 공격을 얼마나
잡는지 같은 시드로 잰다.

    python -m spoofguard attacks -o results/attacks              # 공격 방식 × 탐지기 평가 + 보고서(report.md)
    python -m spoofguard attacks --catalog ../data/attacks.json  # 뷰어용 카탈로그(공격 방식 설명 + 공격 시나리오)

설계: docs/attacks.md
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

from . import detectors, numfmt
from .calibrate import wilson
from .scenarios import CORE, SCENARIOS
from .sim import (ATTACK, DANGER_M, GPS_SPOOFS, RATE_SPOOFS, SPOOF_TYPES, make_noise, run_batch, run_steps,
                  simulate)
from .sweep import CURVE_SEED0, VARIANTS

SCHEMA = "spoofguard.attacks/1"

# 공격 방식: 수단, 하는 일, 노리는 효과, 방어 쪽에서 보이는 단서
TYPES = {
    "drift": {
        "vector": "GPS 위조",
        "how": "가짜 GPS 신호로 보고 위치를 정한 방향으로 일정한 속도(위조 속도)만큼 민다.",
        "effect": "자동조타가 '항로로 돌아가려고' 반대쪽으로 꺾어, 실제 배가 공격자가 원하는 쪽으로 간다.",
        "clue": "추측항법과 GPS의 차이(잔차)가 꾸준히 커진다. 느리면 조류와 구분이 어렵다.",
    },
    "jump": {
        "vector": "GPS 위조",
        "how": "보고 위치를 한 번에 수백 m 옮긴다.",
        "effect": "항로 이탈을 크게 일으켜 곧바로 큰 변침을 부른다.",
        "clue": "잔차가 한 스텝에 튄다. 규칙 탐지기가 몇 초 만에 잡는다.",
    },
    "accel": {
        "vector": "GPS 위조",
        "how": f"조류보다 느리게 시작해 {ATTACK['accel_ramp']:.0f} s에 걸쳐 끄는 속도를 위조 속도까지 올린다.",
        "effect": "초반에는 조류 변화처럼 보여 경보를 늦춘다.",
        "clue": "겉보기 조류가 점점 빨라진다. 패턴형(ML)은 규칙보다 먼저 보고, 누적형(CUSUM)은 규칙이 놓치는 느린 끌기를 본다.",
    },
    "sine": {
        "vector": "GPS 위조",
        "how": f"보고 위치를 주기 {ATTACK['sine_period']:.0f} s로 밀었다 되돌린다(가장 빠를 때 위조 속도).",
        "effect": "겉보기 조류가 오락가락해 탐지기의 기준 조류를 흐리고, 배를 좌우로 흔들어 회피 판단을 어지럽힌다.",
        "clue": "잔차의 방향이 주기적으로 바뀐다. 평균은 0에 가깝지만 크기는 크다.",
    },
    "stealth": {
        "vector": "GPS 위조",
        "how": f"탐지 점수(1이면 경보)를 보면서 {ATTACK['stealth_score']}보다 낮을 때만 민다. "
               "탐지기 종류와 임계값을 아는 공격자다.",
        "effect": "경보 없이 조금씩 끌어 항로에서 벗어나게 한다.",
        "clue": "점수가 기준 바로 아래에 오래 머문다. 누적형(CUSUM)은 쌓인 값이 천천히 줄어 공격자를 묶어 둔다.",
    },
    "jam": {
        "vector": "GPS 재밍",
        "how": f"강한 잡음 신호로 GPS 수신을 {ATTACK['jam_len']:.0f} s 동안 끊는다. 위치를 옮기지는 않는다.",
        "effect": "추측항법만으로 가게 해 위치 오차를 키우고, 회피가 보는 상황(내 위치·속도)을 흐린다.",
        "clue": "GPS가 끊긴 것 자체가 보인다. 다시 잡힐 때 위치가 추측항법과 맞는지 본다(재획득 검사).",
    },
    "jam_spoof": {
        "vector": "GPS 재밍 + 위조",
        "how": f"{ATTACK['jam_gap']:.0f} s 동안 끊었다가, 다시 잡힐 때 가짜 신호로 그동안 끌었을 만큼 옮겨 놓고 "
               "계속 끈다(수신기 포획).",
        "effect": "재획득을 '정상 복구'로 위장해 큰 이동을 한 번에 받아들이게 한다.",
        "clue": "다시 잡힌 위치가 추측항법 예측에서 허용 거리보다 멀면 재획득 검사가 곧바로 경보한다. "
                "옮긴 거리가 허용 안이면 통과하고, 그 뒤 끄는 것은 다른 탐지기 몫이다.",
    },
    "ais_ghost": {
        "vector": "AIS 위조",
        "how": f"실제로 없는 배를 AIS에 띄워 정면에서 다가오게 한다({ATTACK['ghost_lead']:.0f} s 뒤 마주침, "
               f"좌현 {ATTACK['ghost_offset']:.0f} m). GPS는 건드리지 않는다.",
        "effect": "COLREG 정면 조우 규칙(우현 변침)을 강제해 배를 항로에서 밀어낸다.",
        "clue": "GPS 탐지기로는 보이지 않는다. 레이더 표적과 AIS 보고를 맞춰 봐야 한다.",
    },
    "none": {
        "vector": "없음",
        "how": "공격 없이 조류·바람·GPS 튐 같은 자연 교란만 있다.",
        "effect": "오경보와 회피 동작의 기준선이다.",
        "clue": "탐지기가 울리면 오경보다.",
    },
}

# 자이로와 속력계 위조. 공격 방식(TYPES)과 따로, 또는 함께 켠다(sim.run_batch의 sensor_spoof, 형식과 계산은 sensor_spoof.py).
SENSOR_TYPES = {
    "gyro": {
        "vector": "자이로 위조",
        "how": "자이로가 읽은 방향에 오프셋(도)을 더한다. 한 번에 더하거나(jump) 서서히 키운다(drift).",
        "effect": "추측항법이 옆으로 어긋난다. GPS를 버린 뒤(경보, 재밍)에는 배가 실제로 항로를 벗어난다.",
        "clue": "GPS가 멀쩡해도 잔차가 커진다. 위조된 속도의 방향은 배가 변침하면 함께 돈다.",
    },
    "speed": {
        "vector": "속력계 위조",
        "how": "속력계가 읽은 속력에 눈금 오차(비율)를 곱한다. 한 번에 넣거나(jump) 서서히 키운다(drift).",
        "effect": "추측항법이 앞뒤로 어긋난다. GPS를 버린 뒤에는 배가 실제 위치보다 앞이나 뒤에 있다고 믿는다.",
        "clue": "GPS가 멀쩡해도 잔차가 커진다. 위조된 속도는 선수 방향이라 속력이 바뀌거나 변침하면 함께 바뀐다.",
    },
}

# 공격 시나리오: 해역·교통 + 공격 방식 + 공격자의 의도. 모두 시연용 고정 교란(seed 3), 결합 탐지기.
# 위조 속도는 1.5 m/s이고, "rate"가 있으면 그 값이다.
PRESETS = [
    {"id": "lure-collision", "title": "충돌 유도", "scenario": "headon", "spoof": "drift",
     "intent": "정면에서 오는 배와 부딪히게 한다.",
     "story": "공격자는 자선 GPS를 타선 반대쪽으로 1.5 m/s씩 민다. 자동조타는 항로로 돌아간다고 믿고 타선 쪽으로 꺾는다."},
    {"id": "lure-grounding", "title": "좌초 유도", "scenario": "reef", "spoof": "drift",
     "intent": "항로 옆 암초에 올려 배를 묶는다.",
     "story": "위조는 암초를 지나기 직전에 시작해 배를 동쪽 암초 쪽으로 끈다. 지형 회피도 믿는 위치로 판단하므로 속는다."},
    {"id": "accel-late", "title": "가속 틀기: 늦은 탐지", "scenario": "nyc", "spoof": "accel",
     "intent": "탐지를 늦춰 붐비는 항만에서 충돌을 일으킨다.",
     "story": "끄는 속도는 2분에 걸쳐 오르고 1분이 안 되어 조류를 넘는다. 경보는 서서히 틀기보다 늦지만, 그때 배는 DOBRIN을 비키는 "
              "침로를 지키고 있어 항적은 아직 그대로다. 탐지기가 없으면 정박한 LINCOLN SEA 옆 76 m까지 끌려가지만, 이 시드에서는 "
              "부딪히지 않고 항로 끝에 닿는다."},
    {"id": "jam-capture", "title": "재밍 후 포획", "scenario": "multi", "spoof": "jam_spoof",
     "intent": "GPS를 끊었다가 가짜 신호로 다시 잡게 해 단번에 위치를 옮긴다.",
     "story": "1분 재밍 뒤 수신기가 다시 잡히는 순간 90 m 옮겨 놓고 계속 끈다. 재획득 검사가 이를 잡는지가 관건이다."},
    {"id": "jam-capture-pass", "title": "재획득 검사 통과", "scenario": "overtaking", "spoof": "jam_spoof",
     "intent": "재획득 검사의 허용 거리 안에서 옮겨 놓아 검사를 통과한 뒤 계속 끈다.",
     "story": "추월 중 재밍으로 1분 끊고, 다시 잡힐 때 허용 거리(30 m + 0.25 m/s × 60 s = 45 m) 바로 안쪽인 42 m를 "
              "옮겨 놓는다(0.7 m/s로 1분 끈 만큼). 그 뒤의 끌기는 다른 탐지기가 잡아야 한다.",
     "rate": 0.7},
    {"id": "jam-deny", "title": "재밍: 눈 가리기", "scenario": "headon", "spoof": "jam",
     "intent": "GPS를 3분 끊어 정면 조우 중 상황 인식을 흐린다.",
     "story": "위치는 옮기지 않는다. 배는 추측항법으로 버티고, 조류로 벌어진 위치 오차만큼 항로에서 밀린다."},
    {"id": "stealth-aware", "title": "탐지기를 아는 공격자", "scenario": "overtaking", "spoof": "stealth",
     "intent": "경보를 피하면서 암초 쪽으로 조금씩 끈다.",
     "story": "공격자는 탐지 점수를 보며 기준의 60% 아래에서만 민다. 결합 탐지기의 CUSUM 누적이 얼마나 막아 주는지 본다."},
    {"id": "sine-confuse", "title": "흔들기 교란", "scenario": "multi", "spoof": "sine",
     "intent": "위치를 밀었다 되돌리며 탐지기와 회피 판단을 함께 어지럽힌다.",
     "story": "3분 주기로 보고 위치를 흔든다. 겉보기 조류가 오락가락해 기준이 흐려지고, 믿는 침로가 흔들려 없던 위협을 보고 회피가 움직인다."},
    {"id": "ais-ghost", "title": "유령 선박(AIS 위조)", "scenario": "reef", "spoof": "ais_ghost",
     "intent": "가짜 배로 우현 변침을 강제해 항로에서 밀어낸다.",
     "story": "AIS에만 있는 배가 정면에서 다가온다. 자선은 규칙대로 우현으로 비키며 암초 쪽으로 밀려난다. GPS는 멀쩡하다."},
]
PRESET_RATE = 1.5
PRESET_SEED = 3


def catalog(outcomes=False):
    """뷰어용 카탈로그: 공격 방식 설명과 공격 시나리오. outcomes=True면 시나리오마다 OFF/ON 결과 요약도 붙인다."""
    types = []
    for k, label in SPOOF_TYPES.items():
        types.append({"id": k, "label": label, "usesRate": k in RATE_SPOOFS, "gps": k in GPS_SPOOFS, **TYPES[k]})
    presets = []
    for p in PRESETS:
        item = {**p, "rate": p.get("rate", PRESET_RATE), "seed": PRESET_SEED, "avoidance": True, "detector": "fused",
                "scenarioLabel": SCENARIOS[p["scenario"]]["label"], "spoofLabel": SPOOF_TYPES[p["spoof"]],
                "vector": TYPES[p["spoof"]]["vector"]}
        if outcomes:
            item["outcome"] = preset_outcome(p)
        presets.append(item)
    return {"schema": SCHEMA, "attack": dict(ATTACK), "reacq": {k: detectors.BASE[k] for k in
                                                                   ("reacq_gap", "reacq_tol", "reacq_drift")},
            "types": types, "presets": presets}


def _outcome_text(ev, log, run):
    if ev["collisionT"] is not None:
        names = {t["id"]: t["name"] for t in log["meta"]["targets"]}
        return f"T+{ev['collisionT']:.0f} s 충돌({names.get(ev['collisionTargetId'], ev['collisionTargetId'])})"
    if ev["groundingT"] is not None:
        return f"T+{ev['groundingT']:.0f} s 좌초"
    parts = [f"항로 이탈 {ev['maxXte']:.0f} m"]
    if ev.get("minRange") is not None and ev["minRange"] < 1500:
        parts.append(f"타선까지 {ev['minRange']:.0f} m")
    if ev.get("minHazardDist") is not None and ev["minHazardDist"] < 400:
        parts.append(f"위험물까지 {ev['minHazardDist']:.0f} m")
    return f"안전({', '.join(parts)})"


def preset_outcome(p):
    log = simulate(p["scenario"], p["spoof"], p.get("rate", PRESET_RATE), PRESET_SEED, avoidance=True)
    out = {}
    for run in ("off", "on"):
        ev = log["runs"][run]["events"]
        alarm = next((e for e in log["runs"][run]["eventLog"] if e["type"] == "alarm"), None)
        out[run] = {"text": _outcome_text(ev, log, run), "collisionT": ev["collisionT"], "groundingT": ev["groundingT"],
                    "minRange": ev["minRange"], "maxXte": ev["maxXte"], "alarmT": ev["alarmT"],
                    "alarmReason": alarm.get("reason") if alarm else None}
    return out


# ── 공격 방식 × 탐지기 평가 ─────────────────────────────────────

def _median(v):
    v = np.asarray(v, dtype=float)
    v = v[~np.isnan(v)]
    return None if v.size == 0 else float(np.median(v))


def _rate(hits):
    hits = np.asarray(hits, dtype=bool)
    k, n = int(hits.sum()), int(hits.size)
    lo, hi = wilson(k, n)
    # 반올림하지 않는다. 보고서가 한 번만 반올림한다(numfmt).
    return {"rate": k / n, "k": k, "n": n, "ci95": [float(lo), float(hi)]}


def attack_matrix(seeds=100, scenarios=None, rates=(0.5, 1.0), types=None, variants=VARIANTS, quiet=False,
                  on_progress=None):
    """공격 방식마다 탐지기 변형별 탐지율·지연·피해를 같은 시드로 잰다(평가용 무작위 교란, 회피 켬).

    on_progress(done, total, label)를 주면 시나리오 하나가 끝날 때마다 부른다(api worker의 진행률).

    무작위 교란에서는 위조 방향·시작이 시드마다 달라 공격 의도(타선·암초 쪽)는 없다. 탐지 가능성을 보는 평가다.
    """
    scenarios = list(scenarios or CORE)
    types = list(types or [t for t in SPOOF_TYPES if t in GPS_SPOOFS] + ["jam"])
    variants = [dict(v) for v in variants]
    s, nv = int(seeds), len(variants)
    noises = {}
    v_det = np.array([v["detector"] for v in variants])
    v_thr = np.array([v.get("threshold", np.nan) for v in variants], dtype=float)
    combos = [(t, r) for t in types for r in (rates if t in RATE_SPOOFS else (None,))]
    acc = {c: {k: [] for k in ("alarm", "delay", "reacq", "coll", "ground", "near", "offset",
                               "off_coll", "off_ground", "off_near", "off_offset")} for c in combos}
    t0 = time.perf_counter()
    for scn in scenarios:
        steps = run_steps(scn)
        if steps not in noises:
            noises[steps] = make_noise(range(CURVE_SEED0, CURVE_SEED0 + s), steps, "random")
        noise = noises[steps]
        for typ, rate in combos:
            rr = 0.0 if rate is None else rate
            # 변형마다 ON 실행 s개 + OFF 실행 s개
            res = run_batch(scn, typ, rr, np.tile(np.arange(s), nv + 1),
                            np.r_[np.ones(nv * s, bool), np.zeros(s, bool)], noise,
                            threshold=np.r_[np.repeat(v_thr, s), np.full(s, np.nan)],
                            detector=np.r_[np.repeat(v_det, s), np.full(s, "fused")], avoidance=True)
            on = slice(0, nv * s)
            alarm = ~np.isnan(res["alarm_t"][on]) & (res["alarm_t"][on] >= res["spoof_start"][on])
            a = acc[(typ, rate)]
            a["alarm"].append(alarm.reshape(nv, s))
            a["delay"].append(np.where(alarm, res["alarm_t"][on] - res["spoof_start"][on], np.nan).reshape(nv, s))
            a["reacq"].append(res["reacq_alarm"][on].reshape(nv, s))
            a["coll"].append(~np.isnan(res["collision_t"][on]).reshape(nv, s))
            a["ground"].append(~np.isnan(res["ground_t"][on]).reshape(nv, s))
            a["near"].append(((res["min_range"][on] < DANGER_M) | ~np.isnan(res["ground_t"][on])).reshape(nv, s))
            a["offset"].append(np.asarray(res["spoof_offset"][on], dtype=float).reshape(nv, s))
            off = slice(nv * s, None)
            a["off_coll"].append(~np.isnan(res["collision_t"][off]))
            a["off_ground"].append(~np.isnan(res["ground_t"][off]))
            a["off_near"].append((res["min_range"][off] < DANGER_M) | ~np.isnan(res["ground_t"][off]))
            a["off_offset"].append(np.asarray(res["spoof_offset"][off], dtype=float))
        if not quiet:
            print(f"  {scn} 완료 ({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
        if on_progress is not None:
            on_progress(scenarios.index(scn) + 1, len(scenarios), scn)
    rows = []
    for (typ, rate), a in acc.items():
        cat = lambda k, ax: np.concatenate(a[k], axis=ax)
        alarm, delay, reacq = cat("alarm", 1), cat("delay", 1), cat("reacq", 1)
        coll, ground, near, offset = cat("coll", 1), cat("ground", 1), cat("near", 1), cat("offset", 1)
        rows.append({
            "type": typ, "label": SPOOF_TYPES[typ], "rate": rate,
            "off": {"collision": _rate(cat("off_coll", 0))["rate"], "grounding": _rate(cat("off_ground", 0))["rate"],
                    "near": _rate(cat("off_near", 0))["rate"], "offsetMean": float(cat("off_offset", 0).mean())},
            "variants": [{
                "id": v["id"], "label": v["label"],
                "alarm": _rate(alarm[j]), "delayMedian": _median(delay[j]),
                "reacqShare": float(reacq[j].sum() / max(1, alarm[j].sum())),
                "collision": float(coll[j].mean()), "grounding": float(ground[j].mean()),
                "near": float(near[j].mean()), "offsetMean": float(offset[j].mean()),
            } for j, v in enumerate(variants)],
        })
    return {
        "schema": SCHEMA,
        "meta": {"createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
                 "seconds": round(time.perf_counter() - t0, 1), "seeds": s, "seed0": CURVE_SEED0,
                 "scenarios": scenarios, "rates": list(rates), "profile": "random", "avoidance": True,
                 "budget": detectors.PARAMS.get("budget"), "attack": dict(ATTACK),
                 "reacq": {k: detectors.BASE[k] for k in ("reacq_gap", "reacq_tol", "reacq_drift")},
                 "runs": int(len(scenarios) * len(combos) * (nv + 1) * s)},
        "rows": rows,
    }


def _pct(v):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 정수 백분율로 쓴다."""
    return "–" if v is None else numfmt.prop(v, 0) + "%"


def _m0(v):
    return numfmt.fixed(v, 0)


def report_md(matrix, cat):
    m, rows = matrix["meta"], matrix["rows"]
    vids = [v["id"] for v in rows[0]["variants"]]
    vlabels = [v["label"] for v in rows[0]["variants"]]
    L = ["# 공격 방식별 탐지기 평가\n",
         f"- 생성: {m['createdAt']} · 소요 {m['seconds']}초 · 실행 {m['runs']:,}개",
         f"- 시나리오: {', '.join(m['scenarios'])} · 시나리오마다 시드 {m['seeds']}개({m['seed0']}~) · 평가용 무작위 교란 · 회피 켬",
         "- 무작위 교란에서는 위조 방향·시작이 시드마다 달라 공격 의도(타선·암초 쪽)는 없다. 탐지 가능성과 피해 경향을 본다.",
         f"- 재획득 검사: {m['reacq']['reacq_gap']} s 이상 끊겼다가 돌아온 위치가 추측항법 예측에서 "
         f"{m['reacq']['reacq_tol']:.0f} m + {m['reacq']['reacq_drift']:g} m/s × 끊긴 시간보다 멀면 경보(기준 조류 몫은 뺀다).\n",
         "## 1. 탐지율 (위조 시작 뒤 경보가 난 비율)\n",
         "| 공격 방식 | 위조 속도 | " + " | ".join(vlabels) + " |",
         "|---|---|" + "---|" * len(vids)]
    for r in rows:
        rate = "–" if r["rate"] is None else f"{r['rate']:g} m/s"
        L.append(f"| {r['label']} | {rate} | "
                 + " | ".join(f"{_pct(v['alarm'])}" + (f" · {_m0(v['delayMedian'])} s" if v["delayMedian"] is not None else "")
                              for v in r["variants"]) + " |")
    L.append("\n칸마다 \"탐지율 · 지연 중앙값\". 재밍(위치를 옮기지 않음)의 경보는 오경보다.\n")
    L.append("## 2. 피해: 충돌·좌초 비율 (탐지기 OFF → 결합 → ML)\n")
    L.append("| 공격 방식 | 위조 속도 | OFF 충돌·좌초 | 결합 충돌·좌초 | ML 충돌·좌초 | 끝에 옮겨 놓은 거리 OFF / 결합 / ML |")
    L.append("|---|---|---|---|---|---|")
    jf, jm = vids.index("fused"), vids.index("ml")
    for r in rows:
        f, ml = r["variants"][jf], r["variants"][jm]
        rate = "–" if r["rate"] is None else f"{r['rate']:g} m/s"
        L.append(f"| {r['label']} | {rate} | {_pct(r['off']['collision'])} · {_pct(r['off']['grounding'])} | "
                 f"{_pct(f['collision'])} · {_pct(f['grounding'])} | {_pct(ml['collision'])} · {_pct(ml['grounding'])} | "
                 f"{_m0(r['off']['offsetMean'])} / {_m0(f['offsetMean'])} / {_m0(ml['offsetMean'])} m |")
    L.append("\n공격 방향이 시드마다 무작위라(의도 없음) 충돌·좌초 비율은 낮다. 의도를 담은 경우는 3절의 공격 시나리오를 본다.\n")
    stealth = [r for r in rows if r["type"] == "stealth"]
    if stealth:
        L.append("## 탐지기를 아는 공격자(탐지 회피 틀기)가 끝까지 옮겨 놓은 거리\n")
        L.append("공격자는 그 탐지기의 점수를 보며 기준 아래에서만 민다. 거리가 작을수록 탐지기가 공격자를 묶어 둔 것이다.\n")
        L.append("| 위조 속도 | " + " | ".join(vlabels) + " |")
        L.append("|---|" + "---|" * len(vids))
        for r in stealth:
            L.append(f"| {r['rate']:g} m/s | " + " | ".join(f"{_m0(v['offsetMean'])} m · 탐지 {_pct(v['alarm'])}"
                                                        for v in r["variants"]) + " |")
        L.append("")
    L.append("## 3. 공격 시나리오(시연용 고정 교란, seed 3, 결합 탐지기, 회피 켬)\n")
    L.append("| 공격 시나리오 | 해역 | 공격 방식 | 위조 속도 | 의도 | 탐지기 OFF | 탐지기 ON |")
    L.append("|---|---|---|---|---|---|---|")
    for p in cat["presets"]:
        o = p.get("outcome", {})
        on = o.get("on", {})
        alarm = "" if on.get("alarmT") is None else (f"경보 T+{on['alarmT']:.0f} s"
                                                    + (" (재획득 검사)" if on.get("alarmReason") == "reacq" else "") + " → ")
        rate = f"{p['rate']:g} m/s" if p["spoof"] in RATE_SPOOFS else "–"
        L.append(f"| {p['title']} | {p['scenarioLabel']} | {p['spoofLabel']} | {rate} | {p['intent']} | "
                 f"{o.get('off', {}).get('text', '')} | {alarm}{on.get('text', '')} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard attacks", description="가상 공격자: 공격 방식별 탐지기 평가와 카탈로그")
    ap.add_argument("--seeds", type=int, default=100, help="시나리오마다 쓸 시드 수")
    ap.add_argument("-o", "--out", default="results/attacks")
    ap.add_argument("--catalog", help="뷰어용 카탈로그(JSON)만 이 파일에 쓰고 끝낸다")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if a.catalog:
        with open(a.catalog, "w", encoding="utf-8") as fh:
            json.dump(catalog(outcomes=True), fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print(f"{a.catalog}에 썼습니다", file=sys.stderr)
        return 0
    matrix = attack_matrix(a.seeds, quiet=a.quiet)
    cat = catalog(outcomes=True)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "attacks.json"), "w", encoding="utf-8") as fh:
        json.dump({"matrix": matrix, "catalog": cat}, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report_md(matrix, cat))
    print(f"{a.out}에 attacks.json · report.md를 썼습니다 ({matrix['meta']['seconds']}초)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
