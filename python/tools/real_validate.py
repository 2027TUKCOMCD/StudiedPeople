"""실측 항해 기록(GNSS, 자이로, 속력계)으로 탐지기를 검증한다(docs/real-data.md §7).

입력은 1 Hz로 맞춘 CSV다. 열은 t(s), lat, lon(도), hdg(도, 자이로), stw(m/s, 선수 방향 대수 속력)이고,
값이 없는 칸은 비워 둔다. tools/r2r_nav.py가 R2R 원자료에서 이 파일을 만든다.

실측 기록에는 위조가 없으므로 두 가지를 잰다.
1. 오경보: 항해 중인 구간을 평가 길이(기본 540 s)의 창으로 자르고, 창마다 탐지기를 처음부터 돌린다.
   경보가 한 번이라도 난 창의 비율이 오경보율이다. 시뮬레이터의 오경보 예산(5%)도 실행 540 s당 비율이다.
2. 합성 위조 탐지: 같은 창의 GNSS 위치에 서서히 틀기를 더한다. 모양은 시뮬레이터와 같다
   (60~240 s 사이에 시작, 방향 무작위, 끄는 거리 상한 300 m). 위조 시작 뒤 경보가 난 비율과 지연을 잰다.

임계값은 시뮬레이터에서 보정한 값(detector_params.json)을 그대로 쓴다. 실측 잡음이 시뮬레이터와 다르면
오경보율이 예산에서 벗어난다. 창마다 실측 자료로 다시 맞춘 임계값(5% 분위수)도 함께 적는다.

    cd python && ../.venv/bin/python -I tools/real_validate.py track.csv -o ../results/real-validate
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from spoofguard import ais, detectors, plugins  # noqa: E402
from spoofguard.compare import _prop, _ci, _pct, _num  # noqa: E402

KINDS = ("rule", "cusum", "fused", "ml")
LABELS = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML"}
RATES = (0.3, 0.5, 0.8, 1.0, 1.5)
SPOOF_T0 = (60.0, 240.0)   # sim.RANDOM_PROFILE["spoof_t0"]와 같다
CAP = 300.0                # 가상 시나리오 조준의 끄는 거리 상한(m)


def load_track(path):
    """CSV → 열 배열. 숫자가 아닌 칸은 nan이다."""
    cols = {k: [] for k in ("t", "lat", "lon", "hdg", "stw")}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for k in cols:
                try:
                    cols[k].append(float(row.get(k) or "nan"))
                except ValueError:
                    cols[k].append(float("nan"))
    out = {k: np.asarray(v, dtype=float) for k, v in cols.items()}
    if out["t"].size < 2 or not np.all(np.diff(out["t"]) > 0):
        raise ValueError("t는 늘어나는 1 Hz 시각이어야 합니다")
    return out


def _unit(hdg_deg):
    h = np.radians(hdg_deg)
    return np.stack([np.sin(h), np.cos(h)], axis=-1)


def make_windows(track, length=540, stride=270, min_speed=2.0):
    """항해 중이고 값이 빠짐없는 창을 고른다. 위치는 창 첫 점을 원점으로 한 동쪽, 북쪽 거리(m)다.

    고르는 조건: 창 안의 모든 초에 위치, 침로, 속력이 있고, 대수 속력의 최솟값이 min_speed 이상이다.
    시뮬레이터의 배는 계속 항해하므로, 부두와 정박 구간은 뺀다.
    """
    t, lat, lon, hdg, stw = (track[k] for k in ("t", "lat", "lon", "hdg", "stw"))
    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(hdg) & np.isfinite(stw)
    one_hz = np.concatenate([[True], np.isclose(np.diff(t), 1.0)])
    gps, vel, meta = [], [], []
    i = 0
    n = t.size
    while i + length <= n:
        sl = slice(i, i + length)
        if ok[sl].all() and one_hz[i + 1:i + length].all() and stw[sl].min() >= min_speed:
            x, y = ais.latlon_to_enu(lat[sl], lon[sl], lat[i], lon[i])
            g = np.stack([x, y], axis=1)
            v = stw[sl, None] * _unit(hdg[sl])
            gps.append(g)
            vel.append(v)
            sog = np.hypot(*np.diff(g, axis=0).T)
            app = (g[-1] - g[0]) / (length - 1) - v[:-1].mean(axis=0)   # 창 평균 겉보기 조류(m/s)
            meta.append({"t0": float(t[i]), "lat": float(lat[i]), "lon": float(lon[i]),
                         "stw": round(float(stw[sl].mean()), 2), "sog": round(float(sog.mean()), 2),
                         "current": round(float(np.hypot(*app)), 3)})
            i += stride
        else:
            i += 10
    if not gps:
        return np.zeros((0, length, 2)), np.zeros((0, length, 2)), []
    return np.stack(gps), np.stack(vel), meta


def spoof_plan(n_windows, rates, seed=1):
    """창 × 속도마다 위조 시작(s)과 방향(라디안). 탐지기마다 같은 값을 쓴다(짝 비교)."""
    rng = np.random.default_rng(seed)
    start = np.round(rng.uniform(*SPOOF_T0, size=(n_windows, len(rates))))
    ang = rng.uniform(0.0, 2.0 * math.pi, size=(n_windows, len(rates)))
    return start, ang


def run_detectors(gps, vel, kinds, params, scenario=None):
    """실행 R개(gps, vel: (R, L, 2))를 탐지기 종류 kinds((R,))로 돌린다."""
    r, length = gps.shape[0], gps.shape[1]
    det = detectors.Detector(r, np.asarray(kinds), True, params=params, dt=1.0, scenario=scenario)
    for i in range(length):
        det.update(float(i), gps[:, i], vel[:, i])
    return {"alarm_t": det.alarm_t.copy(), "rule_stat_max": det.rule_stat_max.copy(),
            "cusum_stat_max": det.cusum_stat_max.copy(), "ml_stat_max": det.ml_stat_max.copy(),
            "plugin_stat_max": det.plugin_stat_max.copy(), "reacq": det.reacq_alarm.copy()}


def evaluate(gps, vel, kinds=KINDS, rates=RATES, params=None, seed=1, scenario=None, budget=0.05):
    """오경보와 합성 위조 탐지를 잰다. 반환값은 JSON으로 쓸 수 있는 dict다."""
    p = params or detectors.PARAMS
    n, length = gps.shape[0], gps.shape[1]
    start, ang = spoof_plan(n, rates, seed)
    tau = np.arange(length)[None, None, :] - start[:, :, None]            # (N, M, L)
    mag = np.where(tau >= 0, np.minimum(CAP, np.asarray(rates)[None, :, None] * np.maximum(tau, 0)), 0.0)
    sdir = np.stack([np.sin(ang), np.cos(ang)], axis=-1)                    # (N, M, 2)
    spoofed = gps[:, None] + mag[..., None] * sdir[:, :, None, :]          # (N, M, L, 2)
    # 한 배치: 위조 없음 N개 + 위조 N × M개, 탐지기마다
    base_g = np.concatenate([gps, spoofed.reshape(-1, length, 2)])
    base_v = np.concatenate([vel, np.repeat(vel, len(rates), axis=0)])
    nb = base_g.shape[0]
    all_k = np.repeat(np.asarray(kinds, dtype=object), nb)
    res = run_detectors(np.tile(base_g, (len(kinds), 1, 1)), np.tile(base_v, (len(kinds), 1, 1)), all_k, p,
                        scenario=scenario)
    out = {"windows": n, "length": length, "rates": list(rates), "kinds": {}}
    for j, kind in enumerate(kinds):
        sl = slice(j * nb, (j + 1) * nb)
        at = res["alarm_t"][sl]
        clean = at[:n]
        sp = at[n:].reshape(n, len(rates))
        hit = sp >= start
        delay = np.where(hit, sp - start, np.nan)
        stat_key = {"rule": "rule_stat_max", "cusum": "cusum_stat_max", "ml": "ml_stat_max"}.get(kind)
        thr, h = detectors.thresholds_for(kind, params=p)
        entry = {
            "falseAlarm": _prop(~np.isnan(clean)),
            "falseAlarmReacq": int(res["reacq"][sl][:n].sum()),
            "detect": [_prop(hit[:, m]) for m in range(len(rates))],
            "delayMedian": [None if not hit[:, m].any() else float(np.nanmedian(delay[:, m]))
                            for m in range(len(rates))],
            "threshold": (float(p["ml"]["z"]) if kind == "ml" else float(h) if kind == "cusum" else float(thr)),
        }
        if kind == "fused":
            entry["h"] = float(h)
        # 실측 자료만으로 다시 맞춘 임계값: 위조 없는 창의 통계 최댓값의 (1 − 예산) 분위수
        if plugins.is_plugin(kind):
            stat_key = "plugin_stat_max"
        if stat_key:
            s = res[stat_key][sl][:n]
            s = s[np.isfinite(s)]
            entry["realThreshold"] = None if s.size == 0 else float(np.quantile(s, 1.0 - budget))
        elif kind == "fused":
            entry["realThreshold"] = {
                "rule": float(np.quantile(res["rule_stat_max"][sl][:n], 1.0 - budget)),
                "h": float(np.quantile(res["cusum_stat_max"][sl][:n], 1.0 - budget))}
        out["kinds"][kind] = entry
    return out


def report_md(res, meta, args):
    L = ["# 실측 항해 기록으로 한 탐지기 검증\n"]
    L.append(f"- 생성: {time.strftime('%Y-%m-%dT%H:%M:%S')}, 입력 {os.path.basename(args.track)}, "
             f"창 {res['windows']}개(길이 {res['length']} s, 간격 {args.stride} s, 대수 속력 {args.min_speed} m/s 이상)")
    cur = np.array([m["current"] for m in meta]) if meta else np.zeros(0)
    if cur.size:
        L.append(f"- 창 평균 겉보기 조류(GNSS 속도 − 속력계와 자이로 속도): 중앙값 {np.median(cur):.2f} m/s, "
                 f"90% 지점 {np.quantile(cur, 0.9):.2f} m/s, 최대 {cur.max():.2f} m/s")
    L.append(f"- 임계값: 시뮬레이터 보정값({args.thresholds}). 위조: 서서히 틀기, 시작 60~240 s, 방향 무작위, 상한 {CAP:.0f} m, 시드 {args.seed}\n")
    L.append("## 1. 오경보\n")
    L.append("| 탐지기 | 시뮬레이터 임계값 | 실측 오경보 (95% 구간) | 재획득 검사 경보 | 실측으로 맞춘 5% 임계값 |")
    L.append("|---|---|---|---|---|")
    for kind, e in res["kinds"].items():
        thr = f"{e['threshold']:.2f}, h {e['h']:.2f}" if "h" in e else f"{e['threshold']:.2f}"
        rt = e.get("realThreshold")
        rts = ("없음" if rt is None else f"{rt['rule']:.2f}, h {rt['h']:.2f}" if isinstance(rt, dict) else f"{rt:.2f}")
        L.append(f"| {LABELS.get(kind, kind)} | {thr} | {_ci(e['falseAlarm'])} | {e['falseAlarmReacq']} | {rts} |")
    L.append("\n## 2. 합성 위조 탐지율과 지연 중앙값\n")
    L.append("| 탐지기 | " + " | ".join(f"{r} m/s" for r in res["rates"]) + " |")
    L.append("|---|" + "---|" * len(res["rates"]))
    for kind, e in res["kinds"].items():
        cells = [_pct(d["rate"], 0) + ("" if m is None else f" ({_num(m, ' s')})")
                 for d, m in zip(e["detect"], e["delayMedian"])]
        L.append(f"| {LABELS.get(kind, kind)} | " + " | ".join(cells) + " |")
    L.append("\n칸마다 탐지율(지연 중앙값). 위조 시작 전에 난 경보는 탐지로 세지 않는다.\n")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="real_validate", description="실측 항해 기록으로 탐지기를 검증한다")
    ap.add_argument("track", help="1 Hz CSV(t, lat, lon, hdg, stw)")
    ap.add_argument("-o", "--out", required=True, help="결과 폴더(report.md, result.json)")
    ap.add_argument("--length", type=int, default=540, help="창 길이(s), 기본 540(가상 시나리오 실행 길이)")
    ap.add_argument("--stride", type=int, default=270, help="창 간격(s)")
    ap.add_argument("--min-speed", type=float, default=2.0, help="창 안 대수 속력의 최솟값(m/s)")
    ap.add_argument("--thresholds", default="core", help="core(가상 시나리오 보정값) 또는 해역 이름(nyc, sf)")
    ap.add_argument("--rates", type=float, nargs="+", default=list(RATES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plugin", action="append", default=[], help="플러그인(모듈:클래스 또는 파일.py:클래스)")
    ap.add_argument("--plugin-params", help="bench가 쓴 plugin_params.json")
    args = ap.parse_args(argv)

    kinds = list(KINDS)
    for spec in args.plugin:
        kinds.append(plugins.load(spec).name)
    if args.plugin_params:
        with open(args.plugin_params, encoding="utf-8") as f:
            for name, pp in json.load(f).items():
                if plugins.is_plugin(name):
                    plugins.set_params(name, pp)
    scenario = None if args.thresholds == "core" else args.thresholds
    params = detectors.params_for(scenario)
    if scenario and not params.get("region"):
        raise SystemExit(f"{scenario}의 해역 보정값이 없습니다(detector_params.json의 regions)")

    track = load_track(args.track)
    gps, vel, meta = make_windows(track, args.length, args.stride, args.min_speed)
    if not meta:
        raise SystemExit("조건에 맞는 창이 없습니다(값이 빠졌거나 배가 느림)")
    t0 = time.perf_counter()
    res = evaluate(gps, vel, kinds, args.rates, params, args.seed, scenario)
    res["seconds"] = round(time.perf_counter() - t0, 1)
    res["windowMeta"] = meta
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res, meta, args))
    print(f"{args.out}에 report.md, result.json을 썼습니다(창 {len(meta)}개, {res['seconds']}초)", file=sys.stderr)


if __name__ == "__main__":
    main()
