"""배에서 교란 프로필(random, channel)을 고르는 규칙을 실측 항해로 잰다(docs/real-data.md §10).

docs/real-data.md §8은 해역 종류를 사람이 정해 프로필을 골랐다(넓은 바다는 random, 항만 접근과 좁은 수로는 channel).
배에서는 해역 종류를 따로 알려 주는 것이 없다. 이 도구는 창 앞의 자료만으로 고르는 규칙을 잰다.

    규칙: 창이 시작하기 전 T분 안에 시작해 그 창 전에 끝난 창들의 지속 변화(threat_bounds.persistent_change) 최댓값이
          c m/s 이상이면 channel, 아니면 random을 쓴다. 앞 자료가 T분의 절반에 못 미치면 channel을 쓴다.

비교 대상은 늘 random, 늘 channel, 해역 종류로 고르기다. 위조는 재는 창 안에만 넣는다. 고르는 데 쓰는 앞 자료에는
위조가 없다고 본다. 공격자가 미리 조류 변화를 흉내 내 channel로 넘기는 경우는 재지 않는다.
실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/profile_select.py -o ../results/profile-select
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import detectors  # noqa: E402

import real_pool as rp  # noqa: E402
import real_validate as rv  # noqa: E402
import threat_bounds as tb  # noqa: E402

SCHEMA = "spoofguard.profile-select/1"
RATES = (0.3, 0.5, 0.8, 1.0)
HISTORY = (30, 60)            # 분: 고를 때 보는 앞 자료의 길이
CUTS = (0.2, 0.3, 0.4)        # m/s: 이 이상이면 channel
MAIN = (60, 0.3)              # 미리 정한 기준 설정(0.3 m/s는 §7과 §8이 조류 변화를 가른 값이다)
LENGTH, STRIDE = 540, 270
KINDS = ("rule", "cusum", "fused", "ml", "kalman")
KLAB = {"rule": "규칙", "cusum": "CUSUM", "fused": "결합", "ml": "ML", "kalman": "칼만"}
ZONES = ("open", "harbor", "channel")


def trailing_max(t0, value, minutes, length=LENGTH):
    """창마다 그 창이 시작하기 전 minutes분 안에 시작해 그 창 전에 끝난 창들의 value 최댓값.

    그런 창이 없거나, 가장 이른 창이 minutes분의 절반보다 가까우면 nan이다(앞 자료가 모자란다).
    """
    t0 = np.asarray(t0, dtype=float)
    value = np.asarray(value, dtype=float)
    span = minutes * 60.0
    out = np.full(t0.size, np.nan)
    for i in range(t0.size):
        sel = (t0 + length <= t0[i]) & (t0 >= t0[i] - span)
        if sel.any() and t0[i] - t0[sel].min() >= span / 2.0:
            out[i] = value[sel].max()
    return out


def use_channel(trail, cut):
    """channel을 쓸 창. 앞 자료가 모자란 창(nan)은 channel이다."""
    return ~(np.asarray(trail) < cut)


def policies(v):
    """정책 이름 → channel을 쓰는 창(bool)."""
    n = v["t0"].size
    out = {"random": np.zeros(n, dtype=bool), "channel": np.ones(n, dtype=bool),
           "zone": np.array([tb.ZONE_PROFILE[z] == "channel" for z in v["zone"]])}
    for minutes in HISTORY:
        tr = trailing_max(v["t0"], v["pc"], minutes)
        for cut in CUTS:
            out[f"trail{minutes}-{cut:g}"] = use_channel(tr, cut)
    return out


def collect(data_root, rates=RATES, voyages=None):
    """항해마다 창의 시각, 해역 종류, 지속 조류 변화, 프로필과 탐지기마다의 창별 결과를 모은다.

    voyages를 주지 않으면 처음 다섯 항해(real_pool.DEFAULT)다. 창이 없는 항해는 뺀다.
    """
    plug = {p: tb._use_plugin(p, data_root) for p in ("random", "channel")}
    out = []
    for voyage in (rp.DEFAULT if voyages is None else voyages):
        gps, vel, meta = tb._real_windows(data_root, voyage, LENGTH, STRIDE)
        if not meta:
            continue
        res = {}
        for p in ("random", "channel"):
            params = detectors.params_for(None, profile=p)
            for k in list(rv.KINDS) + [plug[p]]:
                e = rv.evaluate(gps, vel, [k], rates, params, seed=1, per_window=True)["kinds"][k]["_perWindow"]
                res[(p, "kalman" if k == plug[p] else k)] = (e["falseAlarm"], e["detect"])
        where = [rp.region_of(voyage, m["lat"], m["lon"]) for m in meta]
        out.append({"voyage": voyage, "t0": np.array([m["t0"] for m in meta]),
                    "zone": np.array([z for _, z in where]), "region": [r for r, _ in where],
                    "lat": np.array([m["lat"] for m in meta]), "lon": np.array([m["lon"] for m in meta]),
                    "cr": np.array([m["curRange180"] for m in meta]), "scale": np.array([m["scale"] for m in meta]),
                    "antenna": np.array([m.get("antenna", np.nan) for m in meta]),
                    "pc": tb.persistent_change(gps, vel), "res": res})
    return out


def summarise(voyages, rates=RATES):
    """정책마다, 해역 종류마다(all 포함) channel을 쓴 비율과 탐지기별 오경보, 탐지율."""
    zone = np.concatenate([v["zone"] for v in voyages])
    masks = [policies(v) for v in voyages]
    out = {}
    for name in masks[0]:
        m = np.concatenate([x[name] for x in masks])
        rows = {}
        for z in ("all",) + ZONES:
            sel = np.ones(zone.size, dtype=bool) if z == "all" else zone == z
            if not sel.any():
                continue
            row = {"n": int(sel.sum()), "channelShare": round(float(m[sel].mean()), 6), "detectors": {}}
            for k in KINDS:
                fa = np.where(m, *(np.concatenate([v["res"][(p, k)][0] for v in voyages]) for p in ("channel", "random")))
                det = np.where(m[:, None], *(np.concatenate([v["res"][(p, k)][1] for v in voyages]) for p in ("channel", "random")))
                row["detectors"][k] = {"fa": round(float(fa[sel].mean()), 6), "faK": int(fa[sel].sum()),
                                       "detect": [round(float(x), 6) for x in det[sel].mean(axis=0)]}
            rows[z] = row
        out[name] = rows
    return out


def run(data_root, rates=RATES):
    t0 = time.perf_counter()
    voyages = collect(data_root, rates)
    return {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "rates": list(rates),
            "history": list(HISTORY), "cuts": list(CUTS), "main": list(MAIN), "length": LENGTH, "stride": STRIDE,
            "voyages": [{"voyage": v["voyage"], "n": int(v["t0"].size)} for v in voyages],
            "policies": summarise(voyages, rates), "seconds": round(time.perf_counter() - t0, 1)}


def _name(key):
    if key.startswith("trail"):
        minutes, cut = key[5:].split("-")
        return f"앞 {minutes}분, {cut} m/s"
    return {"random": "늘 random", "channel": "늘 channel", "zone": "해역 종류로"}[key]


def report_md(res):
    rates = res["rates"]
    i5, i8 = rates.index(0.5), rates.index(0.8)
    pol = res["policies"]
    L = ["# 배에서 프로필을 고르는 규칙", "",
         f"- 생성: {res['createdAt']}, 창 {pol['random']['all']['n']}개(길이 {res['length']} s, 간격 {res['stride']} s)",
         "- 칸은 오경보 %, 0.5 / 0.8 m/s 탐지 %다. 칼만은 random일 때 kfnis, channel일 때 kfnis_ch다.", ""]
    for z in ("all",) + ZONES:
        if z not in pol["random"]:
            continue
        title = "전체" if z == "all" else rp.ZONE_NAMES[z]
        L += [f"## {title} (창 {pol['random'][z]['n']}개)", "",
              "| 고르는 법 | channel을 쓴 창 % | " + " | ".join(KLAB[k] for k in KINDS) + " |", "|---|---:|" + "---|" * len(KINDS)]
        for key, rows in pol.items():
            r = rows[z]
            L.append(f"| {_name(key)} | {r['channelShare'] * 100:.1f} | " + " | ".join(
                f"{d['fa'] * 100:.1f}, {d['detect'][i5] * 100:.0f} / {d['detect'][i8] * 100:.0f}" for d in r["detectors"].values()) + " |")
        L.append("")
    return "\n".join(L)


def main(argv=None):
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "results")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default=os.path.join(root, "profile-select"))
    ap.add_argument("--data", default=root, help="ncei-<번호>/track.csv와 bench-kf가 있는 폴더")
    a = ap.parse_args(argv)
    res = run(a.data)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "select.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 select.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)")


if __name__ == "__main__":
    main()
