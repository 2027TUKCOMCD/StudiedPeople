"""민감도 분석: 센서와 조류 교란 설정을 하나씩 바꿔 탐지기의 오경보와 탐지가 얼마나 바뀌는지 잰다(docs/detector-design.md §14).

설정마다 두 가지를 잰다.
- 고정 임계값: 기준 교란에서 보정한 임계값을 그대로 쓴다. 내장 탐지기는 detector_params.json, 플러그인은 이 도구가
  기준 교란에서 같은 방식으로 보정한 값이다. 실제 센서나 조류가 가정과 다를 때 오경보가 예산 안에 있는지 본다.
- 재보정: 바뀐 교란에서 같은 방식(보정 시드 1~1,000, 예산 5%)으로 임계값을 다시 잡는다.
  센서나 조류가 탐지 능력을 얼마나 정하는지 본다. ML 탐지기는 다시 학습하지 않고 임계값만 다시 잡는다.

한 번에 한 값만 바꾸고 다른 값은 기준 그대로 둔다. 값의 범위만 바꾸므로 같은 시드의 다른 교란(조류 변화, GPS 튐,
위조 시작과 방향)은 설정이 바뀌어도 같다. 비교는 가상 시나리오 5개, 비교 시드 1001~(기본 200개)이고,
지표는 탐지기 비교(compare)와 같다.

설정 묶음마다 JSON 하나를 쓰고, report가 그 JSON을 모아 report.md와 summary.csv를 쓴다.

    cd python
    ../.venv/bin/python tools/sensitivity.py run --profile random --groups nominal log_scale -o ../results/sensitivity
    ../.venv/bin/python tools/sensitivity.py report ../results/sensitivity
"""
import argparse
import csv
import datetime
import glob
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from spoofguard import calibrate as cal  # noqa: E402
from spoofguard import compare, detectors, ml, numfmt, plugins, sim  # noqa: E402
from spoofguard.scenarios import CORE  # noqa: E402
from spoofguard.sweep import VARIANTS  # noqa: E402

SCHEMA = "spoofguard.sensitivity/1"
DEFAULT_PLUGIN = {"random": "spoofguard.baselines:KalmanNis", "channel": "spoofguard.baselines:KalmanNisChannel"}
BUILTIN = [v for v in VARIANTS if v["id"] != "legacy"]
LABELS = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML"}
_R = dict(sim.RANDOM_PROFILE)   # 기준 값(바꾸기 전)


def _scaled(*keys):
    return lambda v: {k: tuple(round(x * v, 6) for x in _R[k]) for k in keys}


IDEAL = {"log_scale": 0.0, "log_noise": 0.01, "gyro_bias": 0.0, "gyro_noise": 0.05}

# 설정 묶음. values는 기준을 뺀 값이고, 기준 값의 결과는 nominal 묶음에서 가져온다.
GROUPS = {
    "nominal": {"label": "기준", "values": [None], "nominal": None, "apply": lambda v: {}, "fmt": lambda v: "기준"},
    "log_scale": {"label": "속력계 눈금 오차", "values": [0.0, 0.01, 0.06, 0.10], "nominal": _R["log_scale"],
                  "apply": lambda v: {"log_scale": v}, "fmt": lambda v: f"±{v * 100:g}%"},
    "log_noise": {"label": "속력계 잡음", "values": [0.02, 0.10, 0.20], "nominal": _R["log_noise"],
                  "apply": lambda v: {"log_noise": v}, "fmt": lambda v: f"{v:g} m/s"},
    "gyro_bias": {"label": "자이로 치우침", "values": [0.0, 0.5, 2.0, 3.0], "nominal": _R["gyro_bias"],
                  "apply": lambda v: {"gyro_bias": v}, "fmt": lambda v: f"±{v:g}도"},
    "gyro_noise": {"label": "자이로 잡음", "values": [0.1, 0.6, 1.0], "nominal": _R["gyro_noise"],
                   "apply": lambda v: {"gyro_noise": v}, "fmt": lambda v: f"{v:g}도"},
    "gps_sigma": {"label": "GPS 잡음 배율", "values": [0.5, 1.5, 2.0], "nominal": 1.0,
                  "apply": _scaled("gps_sigma"), "fmt": lambda v: f"×{v:g}"},
    "current": {"label": "조류 변동 배율", "values": [0.0, 0.5, 1.5, 2.0], "nominal": 1.0,
                "apply": _scaled("ou_sigma", "event_extra"), "fmt": lambda v: f"×{v:g}"},
    "shift_level": {"label": "수로 조류 바뀜 크기", "values": [0.4, 1.2], "nominal": 0.8, "profiles": ("channel",),
                    "apply": lambda v: {"shift_level": v}, "fmt": lambda v: f"최대 {v:g} m/s"},
    "shift_prob": {"label": "수로 조류 바뀜 시드 비율", "values": [0.25, 1.0], "nominal": 0.5, "profiles": ("channel",),
                   "apply": lambda v: {"shift_prob": v}, "fmt": lambda v: f"{v * 100:g}%"},
    "ideal": {"label": "이상적 속력계와 자이로", "values": ["ideal"], "nominal": None, "apply": lambda v: dict(IDEAL),
              "fmt": lambda v: "눈금 0, 잡음 0.01 m/s, 치우침 0, 잡음 0.05도"},
}


def groups_for(profile):
    return [g for g, d in GROUPS.items() if profile in d.get("profiles", (profile,))]


def _plugin_threshold(name, profile, scenarios, seeds, budget):
    """plugins.calibrate와 같은 규칙(위조 없는 실행 통계의 (1 − 예산) 분위수 바로 위)으로 플러그인 임계값을 잡는다."""
    stat = np.concatenate([plugins._stats(name, sc, cal.CAL_SEED0, seeds, profile, True) for sc in scenarios])
    if not np.isfinite(stat).any():
        return None
    return float(np.nextafter(cal._quantile(stat, 1.0 - budget), np.inf))


def _builtin_params(profile, scenarios, seeds, budget):
    """calibrate.calibrate와 같은 규칙으로 내장 탐지기 임계값을 잡는다(검증 시드는 쓰지 않는다)."""
    rule, cusum, ml_stat = cal._clean_stats(cal.CAL_SEED0, seeds, profile, True, tuple(scenarios))
    return cal._pick(rule, cusum, ml_stat, budget)


def _params_with(profile, picked):
    """지금 보정값(detectors.PARAMS)에서 그 프로필의 내장 탐지기 값만 picked로 바꾼 사본."""
    p = json.loads(json.dumps(detectors.PARAMS))
    target = p.setdefault("profiles", {}).setdefault(profile, {}) if profile in cal.SEPARATE_PROFILES else p
    for kind in ("rule", "cusum", "fused", "ml"):
        if kind in picked:
            target[kind] = {**(target.get(kind) or {}), **picked[kind]}
    return p


def summarize(res):
    """compare.run_compare 결과에서 탐지기마다 민감도 표에 쓸 지표만 고른다."""
    rates = res["meta"]["rates"]
    at = lambda row, r: row["delayMedian"][rates.index(r)] if r in rates else None
    out = {}
    for row in res["variants"]:
        out[row["id"]] = {
            "falseAlarm": row["falseAlarm"], "blind": row["blindDetect"], "minRate": row["minRate"],
            "detect": [d["rate"] for d in row["detect"]],
            "delay05": at(row, 0.5), "delay10": at(row, 1.0), "jumpDelay": row["jumpDelayMedian"],
            "near": row["near"]["rate"], "blindNear": row["blindNear"]["rate"],
            "threshold": row["threshold"], "h": row["h"], "z": row["z"],
        }
    out["off"] = {"near": res["off"]["near"]["rate"], "blindNear": res["off"]["blindNear"]["rate"]}
    return out


def run_group(profile, group, seeds=200, cal_seeds=cal.CAL_SEEDS, budget=0.05, plugin=None, scenarios=None,
              quiet=False):
    """설정 묶음 하나를 돈다. 값마다 고정 임계값 비교, 재보정, 재보정 비교를 한다."""
    g = GROUPS[group]
    if profile not in g.get("profiles", (profile,)):
        raise ValueError(f"{group} 묶음은 {', '.join(g['profiles'])} 프로필에서만 돈다")
    scenarios = list(scenarios or CORE)
    spec = None if plugin == "none" else (plugin or DEFAULT_PLUGIN[profile])
    name = plugins.load(spec).name if spec else None
    variants = [dict(v) for v in BUILTIN if v["detector"] != "ml" or ml.load_model() is not None]
    if name:
        variants.append({"id": name, "label": plugins.get(name).label or name, "detector": name})
    t0 = time.perf_counter()
    log = (lambda m: None) if quiet else (lambda m: print(f"[{profile}/{group} {time.perf_counter() - t0:5.0f} s] {m}",
                                                          file=sys.stderr, flush=True))
    nominal_thr = _plugin_threshold(name, profile, scenarios, cal_seeds, budget) if name else None
    log(f"기준 플러그인 임계값 {nominal_thr}")
    settings = []
    for v in g["values"]:
        ov = g["apply"](v)
        with sim.profile_overrides(profile, **ov):
            if name:
                plugins.set_params(name, {"threshold": nominal_thr})
            fixed = compare.run_compare(seeds, scenarios, variants=variants, profile=profile, quiet=True)
            picked = _builtin_params(profile, scenarios, cal_seeds, budget)
            thr = _plugin_threshold(name, profile, scenarios, cal_seeds, budget) if name else None
            if name:
                plugins.set_params(name, {"threshold": thr})
            with detectors.use_params(_params_with(profile, picked)):
                recal = compare.run_compare(seeds, scenarios, variants=variants, profile=profile, quiet=True)
        if name:
            plugins.set_params(name, {"threshold": nominal_thr})
        settings.append({"value": v, "text": g["fmt"](v), "overrides": ov,
                         "calibration": {**picked, **({name: {"threshold": thr}} if name else {})},
                         "fixed": summarize(fixed), "recal": summarize(recal)})
        log(f"{g['fmt'](v)} 완료")
    return {
        "schema": SCHEMA, "profile": profile, "group": group, "label": g["label"],
        "nominal": g["nominal"], "nominalText": g["fmt"](g["nominal"]) if g["nominal"] is not None else None,
        "plugin": name, "pluginNominalThreshold": nominal_thr, "variants": [v["id"] for v in variants],
        "seeds": seeds, "seed0": compare.CURVE_SEED0, "calSeeds": cal_seeds, "budget": budget, "scenarios": scenarios,
        "rates": [float(r) for r in compare.RATES], "blind": list(compare.BLIND),
        "createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "seconds": round(time.perf_counter() - t0, 1), "settings": settings,
    }


# --- 보고서 -----------------------------------------------------------------------------------------------

def load_results(root):
    out = {}
    for path in sorted(glob.glob(os.path.join(root, "**", "*.json"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("schema") == SCHEMA:
            out.setdefault(d["profile"], {})[d["group"]] = d
    # 프로필은 sim.PROFILES 순서, 묶음은 GROUPS 순서로
    order = lambda keys, ref: sorted(keys, key=lambda k: list(ref).index(k) if k in ref else len(ref))
    return {pr: {g: out[pr][g] for g in order(out[pr], GROUPS)} for pr in order(out, sim.PROFILES)}


def table_rows(groups):
    """보고서 행: 기준 한 줄, 그다음 묶음마다 값 순서대로(기준 값 자리에 기준 결과를 넣는다)."""
    nominal = groups.get("nominal")
    base = nominal["settings"][0] if nominal else None
    rows = [("기준", "모든 값 기준", base, True)] if base else []
    for gid, d in groups.items():
        if gid == "nominal":
            continue
        items = [(s["value"], s["text"], s, False) for s in d["settings"]]
        if base and d.get("nominal") is not None:
            items.append((d["nominal"], d["nominalText"], base, True))
        if all(isinstance(it[0], (int, float)) for it in items):
            items.sort(key=lambda it: it[0])
        rows += [(d["label"], text + (" (기준)" if is_base else ""), s, is_base) for _, text, s, is_base in items]
    return rows


def _num(v):
    return "없음" if v is None else numfmt.fixed(v, 2)


def _pct(p):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율로 쓴다."""
    if p is None or (isinstance(p, dict) and p.get("rate") is None):
        return ""
    return numfmt.prop(p) + "%"


def _rate(v):
    return "90% 미만" if v is None else f"{v:g} m/s"


def _cell(s, mode, vid, metric):
    m = s[mode].get(vid)
    if m is None:
        return ""
    if metric == "fa":
        return _pct(m["falseAlarm"])
    if metric == "blind":
        return _pct(m["blind"])
    if metric == "limit":
        return _rate(m["minRate"])
    if metric == "delay05":
        return "" if m["delay05"] is None else f"{m['delay05']:g} s"
    raise ValueError(metric)


TABLES = (
    ("fixed", "fa", "고정 임계값의 오경보율(위조 없는 실행 중 경보가 난 비율, 예산 5%)"),
    ("fixed", "blind", "고정 임계값의 0.3~0.8 m/s 위조 탐지율"),
    ("recal", "blind", "재보정한 임계값의 0.3~0.8 m/s 위조 탐지율"),
    ("recal", "limit", "재보정한 임계값의 90% 탐지 하한(이 속도 이상이면 늘 90% 넘게 탐지)"),
    ("recal", "delay05", "재보정한 임계값의 0.5 m/s 위조 탐지 지연(중앙값)"),
)


def report_md(results):
    L = ["# 민감도 분석 보고서", ""]
    for profile, groups in results.items():
        any_d = next(iter(groups.values()))
        vids = any_d["variants"]
        heads = [LABELS.get(v, "칼만" if v.startswith("kfnis") else v) for v in vids]
        L += [f"## {sim.PROFILES.get(profile, profile)} ({profile})", "",
              f"- 가상 시나리오 {len(any_d['scenarios'])}개, 비교 시드 {any_d['seed0']}부터 {any_d['seeds']}개, "
              f"보정 시드 1부터 {any_d['calSeeds']}개, 예산 {any_d['budget'] * 100:g}%",
              f"- 플러그인: {any_d['plugin']} (기준 교란 임계값 {_num(any_d['pluginNominalThreshold'])})",
              "- 비율의 95% 구간은 summary.csv에 있다. 오경보는 실행 1,000개라 5% 근처에서 약 ±1.4%p, "
              "0.3~0.8 m/s 탐지는 실행 5,000개라 많아야 ±1.4%p다", ""]
        rows = table_rows(groups)
        for mode, metric, title in TABLES:
            L += [f"### {title}", "", "| 설정 | 값 | " + " | ".join(heads) + " |",
                  "|---|---|" + "---:|" * len(heads)]
            for label, text, s, _ in rows:
                L.append(f"| {label} | {text} | " + " | ".join(_cell(s, mode, v, metric) for v in vids) + " |")
            L.append("")
    return "\n".join(L)


CSV_FIELDS = ("profile", "group", "label", "value", "text", "mode", "detector", "fa", "fa_lo", "fa_hi", "blind",
              "blind_lo", "blind_hi", "min_rate", "delay05", "delay10", "jump_delay", "near", "blind_near", "threshold")


def summary_rows(results):
    for profile, groups in results.items():
        for gid, d in groups.items():
            for s in d["settings"]:
                for mode in ("fixed", "recal"):
                    for vid in d["variants"]:
                        m = s[mode][vid]
                        thr = s["calibration"].get(vid, {}) if mode == "recal" else {}
                        yield {"profile": profile, "group": gid, "label": d["label"], "value": s["value"],
                               "text": s["text"], "mode": mode, "detector": vid,
                               "fa": m["falseAlarm"]["rate"], "fa_lo": m["falseAlarm"]["ci95"][0],
                               "fa_hi": m["falseAlarm"]["ci95"][1], "blind": m["blind"]["rate"],
                               "blind_lo": m["blind"]["ci95"][0], "blind_hi": m["blind"]["ci95"][1],
                               "min_rate": m["minRate"], "delay05": m["delay05"], "delay10": m["delay10"],
                               "jump_delay": m["jumpDelay"], "near": m["near"], "blind_near": m["blindNear"],
                               "threshold": json.dumps(thr, ensure_ascii=False) if thr else ""}


def write_report(root):
    results = load_results(root)
    if not results:
        raise SystemExit(f"{root}에 민감도 결과 JSON이 없습니다")
    with open(os.path.join(root, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report_md(results))
    with open(os.path.join(root, "summary.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(summary_rows(results))
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="설정 묶음을 돌려 묶음마다 JSON을 쓴다")
    r.add_argument("--profile", choices=("random", "channel"), default="random")
    r.add_argument("--groups", nargs="+", default=None, help=f"묶음(기본: 그 프로필의 전부). {', '.join(GROUPS)}")
    r.add_argument("--seeds", type=int, default=200, help="비교 시드 수(1001부터)")
    r.add_argument("--cal-seeds", type=int, default=cal.CAL_SEEDS, help="보정 시드 수(1부터)")
    r.add_argument("--budget", type=float, default=0.05)
    r.add_argument("--plugin", default=None, help="함께 잴 플러그인(기본: 프로필의 칼만 필터 기준 탐지기, none이면 없음)")
    r.add_argument("--scenarios", nargs="+", default=None, help="비교 시나리오(기본: 가상 시나리오 5개)")
    r.add_argument("-o", "--out", default="../results/sensitivity")
    p = sub.add_parser("report", help="묶음 JSON을 모아 report.md와 summary.csv를 쓴다")
    p.add_argument("root")
    a = ap.parse_args(argv)
    if a.cmd == "report":
        write_report(a.root)
        print(f"{a.root}에 report.md, summary.csv를 썼습니다")
        return 0
    groups = a.groups or groups_for(a.profile)
    bad = [g for g in groups if g not in groups_for(a.profile)]
    if bad:
        ap.error(f"{a.profile} 프로필에 없는 묶음: {', '.join(bad)}")
    outdir = os.path.join(a.out, a.profile)
    os.makedirs(outdir, exist_ok=True)
    for g in groups:
        res = run_group(a.profile, g, a.seeds, a.cal_seeds, a.budget, a.plugin, a.scenarios)
        with open(os.path.join(outdir, f"{g}.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
