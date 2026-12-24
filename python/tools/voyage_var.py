"""실측 항해 사이의 변동을 잰다(docs/real-data.md §11).

docs/real-data.md §8~§10은 항해 다섯 개의 창을 해역 종류별로 모아 한 비율로 적었다. 그 구간은 창이나 시간 블록을
단위로 본 것이라, 항해가 바뀔 때의 차이를 담지 못한다. 이 도구는 항해 열두 개(처음 다섯과 2026-12-14에 더한 일곱,
tools/real_pool.py의 DEFAULT와 EXTRA)로 세 가지를 잰다.

1. 항해별 비율: 해역 종류, 고르는 법(늘 random, 늘 channel, 해역 종류로, 앞 60분 규칙), 탐지기마다 항해별 오경보율과 탐지율.
2. 항해 사이 변동:
   - 가중 분산: 항해별 비율이 모은 비율에서 벗어난 제곱을 창 수로 가중해 평균한 값.
   - 섞기 검정: 1시간 블록의 항해 딱지를 섞어 가중 분산을 다시 구한다. 항해가 서로 같다면 나올 분산의 분포다.
     시간 블록을 단위로 섞으므로 이웃한 창의 상관은 지킨다.
   - 항해 사이 표준편차: (가중 분산 − 섞은 분산의 평균) / (1 − 가중치 제곱합)의 제곱근. 음수면 0이다.
   - 항해 단위 구간: 항해를 덩어리로 본 비율 추정량의 표준오차와 t 분포(자유도는 항해 수 − 1).
     항해를 복원 추출하고 그 안에서 블록을 복원 추출한 재표집 구간도 함께 적는다.
   - 항해 하나를 뺐을 때 모은 비율의 범위.
3. 처음 보는 항해: channel 프로필, 해역 종류로 고르는 규칙, 앞 60분 규칙은 처음 다섯 항해를 보고 정했다.
   더한 일곱 항해는 그 뒤에 받았다. 그래서 두 묶음의 비율을 따로 적는다.
4. 같은 길을 지난 두 항해: 오스카 다이슨호(0302616)와 벨 M. 시마다호(0318487)는 브리티시컬럼비아 내항로의 같은 구간을
   지났다. 위도 띠(0.5도)마다 두 항해의 오경보를 적고, 두 항해 모두 창이 PAIR_MIN개 이상인 띠만 골라 첫 항해의 창 수로
   가중한 비율(직접 표준화)을 견준다. 두 항해의 창이 놓인 곳이 달라서 생기는 차이를 뺀 비교다.

위조는 재는 창 안에만 넣는다(real_validate와 같다). 실측 항해 자료는 내려받은 자료라 -I로 돌린다.

    cd python
    ../.venv/bin/python -I tools/voyage_var.py -o ../results/voyage-var
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from spoofguard import numfmt  # noqa: E402
from spoofguard.calibrate import wilson  # noqa: E402

import profile_select as ps  # noqa: E402
import real_pool as rp  # noqa: E402
import resample as rs  # noqa: E402

SCHEMA = "spoofguard.voyage-var/1"
RATES = ps.RATES
POLICIES = ("random", "channel", "zone", "trail60-0.3")
PLAB = {"random": "늘 random", "channel": "늘 channel", "zone": "해역 종류로", "trail60-0.3": "앞 60분, 0.3 m/s"}
KINDS = ps.KINDS
KLAB = ps.KLAB
ZONES = ps.ZONES
SETS = {"all": tuple(rp.VOYAGES), "first": tuple(rp.DEFAULT), "new": tuple(rp.EXTRA)}
SLAB = {"all": "열두 항해", "first": "처음 다섯 항해", "new": "더한 일곱 항해"}
BLOCK_HOURS = (1.0, 6.0)
PAIR = ("0302616", "0318487")          # 같은 내항로를 지난 두 항해
PAIR_LAT = (48.5, 54.5, 0.5)           # 함께 지난 위도 범위와 띠의 폭(도)
PAIR_MIN = 10                          # 표준화에 쓰는 띠의 최소 창 수(두 항해 모두)
B = 4000
PERMS = 4000
SEED = rs.SEED
# 스튜던트 t 분포의 97.5% 점(자유도 1~30). 표준 라이브러리에 없어 표로 둔다.
T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def weighted_var(k, n):
    """항해별 비율이 모은 비율에서 벗어난 제곱의 창 수 가중 평균."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    p = k.sum() / n.sum()
    return float((n * (k / n - p) ** 2).sum() / n.sum())


def cluster_interval(k, n):
    """항해를 덩어리로 본 비율 추정량(모은 비율)의 95% 구간. 자유도 항해 수 − 1의 t 분포를 쓰고 0과 1에서 자른다.

    표준오차² = V / (V − 1) × Σ(k_i − P n_i)² / N². 항해가 둘보다 적으면 None이다.
    """
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    v = k.size
    if v < 2:
        return None
    p = k.sum() / n.sum()
    se = math.sqrt(v / (v - 1.0) * float(((k - p * n) ** 2).sum())) / n.sum()
    t = T975[min(v - 1, len(T975)) - 1]
    return [float(max(0.0, p - t * se)), float(min(1.0, p + t * se))]


def _blocks(x, voy, t0, hours):
    """블록마다 합, 창 수, 항해 번호. 항해 이름 목록도 준다(가나다순)."""
    inv, bv = rs.block_ids(voy, t0, hours)
    nb = bv.size
    bk = np.bincount(inv, weights=np.asarray(x, dtype=float), minlength=nb)
    bn = np.bincount(inv, minlength=nb).astype(float)
    names = sorted(set(bv.tolist()))
    vid = np.array([names.index(u) for u in bv])
    return bk, bn, vid, names


def _voyage_boot(bk, bn, vid, v, b, rng):
    """항해를 복원 추출하고, 뽑힌 항해마다 그 블록을 복원 추출해 모은 비율을 b번 구한다."""
    idx = [np.flatnonzero(vid == j) for j in range(v)]
    out = np.empty(b)
    for i in range(b):
        ks = ns = 0.0
        for j in rng.integers(0, v, size=v):
            pick = idx[j][rng.integers(0, idx[j].size, size=idx[j].size)]
            ks += bk[pick].sum()
            ns += bn[pick].sum()
        out[i] = ks / ns
    return out


def between(x, voy, t0, hours=1.0, perms=PERMS, b=B, rng=None):
    """창마다 0/1인 x(오경보나 탐지)의 항해 사이 변동.

    반환: 항해별 (k, n), 모은 비율과 Wilson 구간, 가중 분산, 섞기 검정 p, 항해 사이 표준편차, 항해 단위 구간,
    재표집 구간(블록만, 항해와 블록), 항해 하나를 뺐을 때의 범위.
    """
    rng = rng or np.random.default_rng(SEED)
    x = np.asarray(x, dtype=float)
    bk, bn, vid, names = _blocks(x, np.asarray(voy), np.asarray(t0, dtype=float), hours)
    v = len(names)
    k = np.bincount(vid, weights=bk, minlength=v)
    n = np.bincount(vid, weights=bn, minlength=v)
    p = float(k.sum() / n.sum())
    lo, hi = wilson(int(k.sum()), int(n.sum()))
    out = {"voyages": {names[j]: [int(k[j]), int(n[j])] for j in range(v)},
           "rate": float(p), "k": int(k.sum()), "n": int(n.sum()), "wilson": [float(lo), float(hi)],
           "min": float((k / n).min()), "max": float((k / n).max()),
           "voyageMean": float((k / n).mean()), "blockHours": hours, "blocks": int(bk.size)}
    if v < 2:
        return out
    obs = weighted_var(k, n)
    null = np.empty(perms)
    for i in range(perms):
        pv = rng.permutation(vid)
        null[i] = weighted_var(np.bincount(pv, weights=bk, minlength=v), np.bincount(pv, weights=bn, minlength=v))
    w = n / n.sum()
    tau2 = max(0.0, obs - float(null.mean())) / (1.0 - float((w ** 2).sum()))
    bw = rs.block_weights(np.array([names[j] for j in vid]), b, rng)
    loo = [(k.sum() - k[j]) / (n.sum() - n[j]) for j in range(v)]
    out.update({
        "weightedSd": float(math.sqrt(obs)), "nullSd": float(math.sqrt(float(null.mean()))),
        "tau": float(math.sqrt(tau2)), "p": float((1 + (null >= obs - 1e-15).sum()) / (1 + perms)),
        "clusterCi": cluster_interval(k, n),
        "blockCi": rs.interval((bw @ bk) / (bw @ bn)),
        "voyageBootCi": rs.interval(_voyage_boot(bk, bn, vid, v, b, rng)),
        "leaveOneOut": [float(min(loo)), float(max(loo))]})
    return out


def outcomes(v, policy, kind):
    """항해 v에서 고르는 법 policy로 탐지기 kind를 썼을 때의 창별 오경보(N)와 탐지(N, 속도)."""
    m = v["masks"][policy]
    fa = np.where(m, v["res"][("channel", kind)][0], v["res"][("random", kind)][0])
    det = np.where(m[:, None], v["res"][("channel", kind)][1], v["res"][("random", kind)][1])
    return fa, det


def _stack(voyages, zone, policy, kind):
    """해역 종류 zone(all이면 전체)의 창을 항해 순서대로 이어 붙인다. 반환: fa, det, 항해, 시작 시각, channel을 쓴 창."""
    fa, det, voy, t0, ch = [], [], [], [], []
    for v in voyages:
        sel = np.ones(v["t0"].size, dtype=bool) if zone == "all" else v["zone"] == zone
        if not sel.any():
            continue
        f, d = outcomes(v, policy, kind)
        fa.append(f[sel])
        det.append(d[sel])
        voy += [v["voyage"]] * int(sel.sum())
        t0.append(v["t0"][sel])
        ch.append(v["masks"][policy][sel])
    if not fa:
        return None
    return np.concatenate(fa), np.concatenate(det), np.array(voy), np.concatenate(t0), np.concatenate(ch)


def pooled(voyages, rates=RATES):
    """항해 묶음의 해역 종류 × 고르는 법 × 탐지기마다 모은 오경보와 탐지율(재표집 없음)."""
    out = {}
    for z in ("all",) + ZONES:
        for pol in POLICIES:
            for kind in KINDS:
                st = _stack(voyages, z, pol, kind)
                if st is None:
                    continue
                fa, det, voy, _, ch = st
                lo, hi = wilson(int(fa.sum()), int(fa.size))
                out.setdefault(z, {}).setdefault(pol, {})[kind] = {
                    "n": int(fa.size), "voyages": len(set(voy.tolist())), "channelShare": float(ch.mean()),
                    "faK": int(fa.sum()),
                    "fa": float(fa.mean()), "faWilson": [float(lo), float(hi)],
                    "detect": [float(x) for x in det.mean(axis=0)]}
    return out


def variation(voyages, rates=RATES, perms=PERMS, b=B, seed=SEED):
    """열두 항해의 해역 종류 × 고르는 법 × 탐지기마다 오경보와 속도별 탐지율의 항해 사이 변동."""
    rng = np.random.default_rng(seed)
    out = {}
    for z in ZONES:
        for pol in POLICIES:
            for kind in KINDS:
                st = _stack(voyages, z, pol, kind)
                if st is None:
                    continue
                fa, det, voy, t0, _ = st
                row = {"fa": between(fa, voy, t0, BLOCK_HOURS[0], perms, b, rng),
                       "fa6h": {k: v for k, v in between(fa, voy, t0, BLOCK_HOURS[1], perms, b, rng).items()
                                if k in ("tau", "p", "nullSd", "blockCi", "voyageBootCi", "blocks")},
                       "detect": [between(det[:, m], voy, t0, BLOCK_HOURS[0], perms, b, rng) for m in range(len(rates))]}
                out.setdefault(z, {}).setdefault(pol, {})[kind] = row
    return out


def regions(voyages):
    """항해 × 사각형(없으면 항해의 기본 종류)마다 창 수, 조류 변화 비율, 프로필과 탐지기마다의 오경보."""
    rows = []
    for v in voyages:
        keys = []
        for name, z in zip(v["region"], v["zone"]):
            if (name, z) not in keys:
                keys.append((name, z))
        for name, z in keys:
            sel = np.array([(a, c) == (name, z) for a, c in zip(v["region"], v["zone"])])
            row = {"voyage": v["voyage"], "region": name, "zone": z, "n": int(sel.sum()),
                   "cr3": float((v["cr"][sel] >= 0.3).mean()), "pc3": float((v["pc"][sel] >= 0.3).mean()),
                   "channelShare": float(v["masks"]["trail60-0.3"][sel].mean()), "fa": {}}
            for p in ("random", "channel"):
                for kind in KINDS:
                    row["fa"][f"{p}:{kind}"] = int(v["res"][(p, kind)][0][sel].sum())
            rows.append(row)
    return rows


def standardised(xa, ba, xb, bb, nbands, min_n=PAIR_MIN):
    """띠 번호 ba, bb(0 ~ nbands − 1, 범위 밖은 −1)로 나눈 두 항해의 0/1 값 xa, xb를 견준다.

    두 항해 모두 창이 min_n개 이상인 띠만 쓴다. 가중치는 첫 항해의 띠별 창 수다.
    반환: (첫 항해의 비율, 둘째 항해의 표준화 비율, 쓴 띠 목록). 쓴 띠가 없으면 (None, None, []).
    """
    na = np.bincount(ba[ba >= 0], minlength=nbands).astype(float)
    nb = np.bincount(bb[bb >= 0], minlength=nbands).astype(float)
    ka = np.bincount(ba[ba >= 0], weights=np.asarray(xa, dtype=float)[ba >= 0], minlength=nbands)
    kb = np.bincount(bb[bb >= 0], weights=np.asarray(xb, dtype=float)[bb >= 0], minlength=nbands)
    use = (na >= min_n) & (nb >= min_n)
    if not use.any():
        return None, None, []
    w = na[use] / na[use].sum()
    return float((w * ka[use] / na[use]).sum()), float((w * kb[use] / nb[use]).sum()), [int(i) for i in np.flatnonzero(use)]


def route_pair(voyages, pair=PAIR, lat=PAIR_LAT, b=B, seed=SEED):
    """같은 길을 지난 두 항해를 위도 띠로 맞춰 견준다. 구간은 항해마다 1시간 블록을 복원 추출한 것이다."""
    by = {v["voyage"]: v for v in voyages}
    if any(x not in by for x in pair):
        return None
    va, vb = by[pair[0]], by[pair[1]]
    edges = np.arange(lat[0], lat[1] + 1e-9, lat[2])
    nbands = edges.size - 1

    def band(v):
        i = np.floor((v["lat"] - lat[0]) / lat[2]).astype(int)
        return np.where((v["lat"] >= lat[0]) & (v["lat"] < lat[1]), i, -1)

    ba, bb = band(va), band(vb)
    rng = np.random.default_rng(seed)
    draws = []
    for v in (va, vb):                     # 항해마다 1시간 블록을 복원 추출한 창 번호
        inv, _ = rs.block_ids(np.array([v["voyage"]] * v["t0"].size), v["t0"], BLOCK_HOURS[0])
        members = [np.flatnonzero(inv == j) for j in range(int(inv.max()) + 1)]
        draws.append([np.concatenate([members[j] for j in rng.integers(0, len(members), size=len(members))])
                      for _ in range(b)])
    rows = []
    for j in range(nbands):
        row = {"lat": [round(float(edges[j]), 2), round(float(edges[j + 1]), 2)]}
        for name, v, bd in (("a", va, ba), ("b", vb, bb)):
            sel = bd == j
            row[name] = {"n": int(sel.sum()),
                         "cr3": None if not sel.any() else float((v["cr"][sel] >= 0.3).mean()),
                         "fa": {f"{p}:{k}": int(v["res"][(p, k)][0][sel].sum()) for p in ("random", "channel") for k in KINDS}}
        rows.append(row)
    std = {}
    for p in ("random", "channel"):
        for k in KINDS:
            xa, xb = va["res"][(p, k)][0], vb["res"][(p, k)][0]
            a, s, used = standardised(xa, ba, xb, bb, nbands)
            boot = [standardised(xa[ia], ba[ia], xb[ib], bb[ib], nbands)[:2] for ia, ib in zip(*draws)]
            boot = np.array([x for x in boot if x[0] is not None], dtype=float)
            raw_a = float(xa[ba >= 0].mean()) if (ba >= 0).any() else None
            raw_b = float(xb[bb >= 0].mean()) if (bb >= 0).any() else None
            std[f"{p}:{k}"] = {"a": None if a is None else float(a), "bStandardised": None if s is None else float(s),
                               "aRaw": None if raw_a is None else float(raw_a),
                               "bRaw": None if raw_b is None else float(raw_b), "bands": used,
                               "aCi": rs.interval(boot[:, 0]) if boot.size else None,
                               "bCi": rs.interval(boot[:, 1]) if boot.size else None,
                               "diffCi": rs.interval(boot[:, 0] - boot[:, 1]) if boot.size else None}
    return {"pair": list(pair), "lat": list(lat), "minBand": PAIR_MIN, "bootstrap": b, "bands": rows, "standardised": std,
            "n": [int((ba >= 0).sum()), int((bb >= 0).sum())]}


def run(data_root, rates=RATES, perms=PERMS, b=B):
    t0 = time.perf_counter()
    voyages = ps.collect(data_root, rates, voyages=SETS["all"])
    for v in voyages:
        v["masks"] = ps.policies(v)
    have = [v["voyage"] for v in voyages]
    print(f"창 {sum(v['t0'].size for v in voyages)}개, 항해 {len(voyages)}개 ({time.perf_counter() - t0:.0f} s)",
          file=sys.stderr, flush=True)
    res = {"schema": SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"), "rates": list(rates),
           "length": ps.LENGTH, "stride": ps.STRIDE, "blockHours": list(BLOCK_HOURS), "perms": perms, "bootstrap": b,
           "rngSeed": SEED, "policies": list(POLICIES),
           "voyages": [{"voyage": v["voyage"], "set": "first" if v["voyage"] in SETS["first"] else "new",
                        "n": int(v["t0"].size), "zones": {z: int((v["zone"] == z).sum()) for z in ZONES},
                        "scaleMedian": float(np.median(v["scale"])),
                        "scaleP10": float(np.quantile(v["scale"], 0.1)),
                        "scaleP90": float(np.quantile(v["scale"], 0.9)),
                        "antennaMedian": float(np.nanmedian(v["antenna"])),
                        "antennaP10": float(np.nanquantile(v["antenna"], 0.1)),
                        "antennaP90": float(np.nanquantile(v["antenna"], 0.9))} for v in voyages],
           "noWindows": [x for x in SETS["all"] if x not in have],
           "sets": {name: pooled([v for v in voyages if v["voyage"] in ids], rates) for name, ids in SETS.items()},
           "regions": regions(voyages),
           "pair": route_pair(voyages, b=b),
           "variation": variation(voyages, rates, perms, b)}
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


# --- 보고서 ---------------------------------------------------------------------------------------------------

def _pc(x, nd=1):
    """비율 하나나 비율 묶음(k, n이 있으면 횟수에서 셈한다)을 백분율 숫자로 쓴다."""
    if x is None or (isinstance(x, dict) and x.get("rate") is None):
        return "-"
    return numfmt.prop(x, nd)


def _signed(t):
    """부호 없는 숫자 문자열에 +를 붙인다."""
    return t if t.startswith("-") else "+" + t


def _ci(c, nd=1):
    return "-" if c is None else f"{_pc(c[0], nd)}~{_pc(c[1], nd)}"


def _p(p):
    return "-" if p is None else numfmt.pvalue(p)


def report_md(res):
    rates = res["rates"]
    i5, i8 = rates.index(0.5), rates.index(0.8)
    L = ["# 실측 항해 사이의 변동", "",
         f"- 생성: {res['createdAt']}, 창 길이 {res['length']} s, 간격 {res['stride']} s, 섞기 {res['perms']}번, 재표집 {res['bootstrap']}번",
         "- 칼만은 random일 때 kfnis, channel일 때 kfnis_ch다.", "",
         "## 항해", "", "| 항해 | 묶음 | 창 | 넓은 바다 | 항만 접근 | 좁은 수로 | 속력계 배율 중앙값(10~90%) | 안테나 위치 중앙값(10~90%) |",
         "|---|---|---:|---:|---:|---:|---|---|"]
    for v in res["voyages"]:
        L.append(f"| {v['voyage']} | {SLAB[v['set']]} | {v['n']} | {v['zones']['open']} | {v['zones']['harbor']} | "
                 f"{v['zones']['channel']} | {numfmt.fixed(v['scaleMedian'], 3)} ({numfmt.fixed(v['scaleP10'], 3)}~{numfmt.fixed(v['scaleP90'], 3)}) | "
                 f"{numfmt.fixed(-v['antennaMedian'], 1)} m ({numfmt.fixed(-v['antennaP90'], 1)}~{numfmt.fixed(-v['antennaP10'], 1)}) |")
    L += ["", "안테나 위치는 선회 중심보다 뒤쪽인 거리다. 창이 없는 항해: " + (", ".join(res["noWindows"]) or "없음") + ".", "",
          "## 항해와 사각형별", "",
          "칸은 오경보 %(random / channel)다. 조류 변화는 창을 180 s씩 셋으로 나눈 겉보기 조류의 최댓값과 최솟값의 차다.", "",
          "| 항해 | 곳 | 해역 | 창 | 조류 변화 0.3 m/s 이상 % | 앞 60분 규칙이 channel을 쓴 창 % | "
          + " | ".join(KLAB[k] for k in KINDS) + " |", "|---|---|---|---:|---:|---:|" + "---|" * len(KINDS)]
    for r in res["regions"]:
        L.append(f"| {r['voyage']} | {r['region'] or '(그 밖)'} | {rp.ZONE_NAMES[r['zone']]} | {r['n']} | {_pc(r['cr3'])} | "
                 f"{_pc(r['channelShare'])} | " + " | ".join(
                     f"{numfmt.ratio(r['fa'][f'random:{k}'], r['n'], 1)} / {numfmt.ratio(r['fa'][f'channel:{k}'], r['n'], 1)}" for k in KINDS) + " |")
    pr = res.get("pair")
    if pr:
        a, c = pr["pair"]
        L += ["", f"## 같은 길을 지난 두 항해({a}, {c})", "",
              f"위도 {pr['lat'][0]:g}~{pr['lat'][1]:g}°N의 창은 {a}가 {pr['n'][0]}개, {c}가 {pr['n'][1]}개다. "
              "칸은 창 수, 조류 변화 0.3 m/s 이상 %, CUSUM 오경보 %(random / channel)다.", "",
              f"| 위도(°N) | {a} | {c} |", "|---|---|---|"]
        for r in pr["bands"]:
            cells = []
            for name in ("a", "b"):
                d = r[name]
                cells.append("-" if not d["n"] else f"{d['n']}, {_pc(d['cr3'], 0)}, "
                             f"{numfmt.ratio(d['fa']['random:cusum'], d['n'], 1)} / {numfmt.ratio(d['fa']['channel:cusum'], d['n'], 1)}")
            L.append(f"| {r['lat'][0]:g}~{r['lat'][1]:g} | {cells[0]} | {cells[1]} |")
        L += ["", f"두 항해 모두 창이 {pr['minBand']}개 이상인 띠만 골라 {a}의 창 수로 가중한 오경보 %다. "
              "괄호는 항해마다 1시간 블록을 재표집한 95% 구간이다.", "",
              f"| 프로필 | 탐지기 | {a} | {c} 표준화 | 차(%p) | {a} 그대로 | {c} 그대로 |", "|---|---|---|---|---|---:|---:|"]
        for p in ("random", "channel"):
            for k in KINDS:
                d = pr["standardised"][f"{p}:{k}"]
                diff = None if d["a"] is None else d["a"] - d["bStandardised"]
                L.append(f"| {p} | {KLAB[k]} | {_pc(d['a'])} ({_ci(d['aCi'])}) | {_pc(d['bStandardised'])} ({_ci(d['bCi'])}) | "
                         f"{'-' if diff is None else f'{_signed(numfmt.pct(diff, 1))}'} ({_ci(d['diffCi'])}) | {_pc(d['aRaw'])} | {_pc(d['bRaw'])} |")
        used = pr["standardised"]["random:cusum"]["bands"]
        L += ["", "쓴 띠: " + ", ".join(f"{pr['bands'][j]['lat'][0]:g}~{pr['bands'][j]['lat'][1]:g}" for j in used) + "."]
    L += ["", "## 묶음별(모은 비율)", "", "칸은 오경보 %, 0.5 / 0.8 m/s 탐지 %다.", ""]
    for z in ("all",) + ZONES:
        L += [f"### {'전체' if z == 'all' else rp.ZONE_NAMES[z]}", "",
              "| 묶음 | 고르는 법 | 항해 | 창 | channel을 쓴 창 % | " + " | ".join(KLAB[k] for k in KINDS) + " |",
              "|---|---|---:|---:|---:|" + "---|" * len(KINDS)]
        for name in ("first", "new", "all"):
            for pol in POLICIES:
                row = res["sets"][name].get(z, {}).get(pol)
                if not row:
                    continue
                any_ = next(iter(row.values()))
                L.append(f"| {SLAB[name]} | {PLAB[pol]} | {any_['voyages']} | {any_['n']} | {_pc(any_['channelShare'])} | " + " | ".join(
                    f"{_pc(d['fa'])}, {numfmt.pct(d['detect'][i5], 0)} / {numfmt.pct(d['detect'][i8], 0)}" for d in row.values()) + " |")
        L.append("")
    L += ["## 항해 사이 변동(열두 항해)", "",
          "오경보다. 구간은 차례로 Wilson(창을 독립으로 봄), 1시간 블록 재표집(항해 안), 항해 단위 t 구간이다. "
          "항해 사이 표준편차와 p는 1시간 블록을 섞은 값이고, 괄호는 6시간 블록으로 섞은 값이다.", ""]
    for z in ZONES:
        for pol in POLICIES:
            rows = res["variation"].get(z, {}).get(pol)
            if not rows:
                continue
            L += [f"### {rp.ZONE_NAMES[z]}, {PLAB[pol]}", "",
                  "| 탐지기 | 항해 | 모은 오경보 % | Wilson | 블록 | 항해 단위 | 항해별 최소~최대 % | 항해 평균 % | "
                  "항해 사이 표준편차 %p | 섞기 p | 하나 뺀 범위 % |", "|---|---:|---:|---|---|---|---|---:|---|---|---|"]
            for kind, r in rows.items():
                f, f6 = r["fa"], r["fa6h"]
                L.append(f"| {KLAB[kind]} | {len(f['voyages'])} | {_pc(f)} | {_ci(f['wilson'])} | {_ci(f.get('blockCi'))} | "
                         f"{_ci(f.get('clusterCi'))} | {_pc(f['min'])}~{_pc(f['max'])} | {_pc(f['voyageMean'])} | "
                         f"{_pc(f.get('tau'))} ({_pc(f6.get('tau'))}) | {_p(f.get('p'))} ({_p(f6.get('p'))}) | {_ci(f.get('leaveOneOut'))} |")
            L += ["", "항해별 오경보 %(창 수): " + "; ".join(
                f"{KLAB[kind]} " + ", ".join(f"{v} {numfmt.pct(k / n, 1)} ({n})" for v, (k, n) in r["fa"]["voyages"].items())
                for kind, r in rows.items() if kind in ("cusum", "kalman")), "",
                  "탐지율(%, 모은 값, 항해별 최소~최대, 항해 사이 표준편차 %p):", "",
                  "| 탐지기 | " + " | ".join(f"{x:g} m/s" for x in rates) + " |", "|---|" + "---|" * len(rates)]
            for kind, r in rows.items():
                L.append(f"| {KLAB[kind]} | " + " | ".join(
                    f"{_pc(d)} ({_pc(d['min'], 0)}~{_pc(d['max'], 0)}, {_pc(d.get('tau'))})" for d in r["detect"]) + " |")
            L.append("")
    return "\n".join(L)


def main(argv=None):
    root = os.path.join(os.path.dirname(os.path.dirname(HERE)), "results")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default=os.path.join(root, "voyage-var"))
    ap.add_argument("--data", default=root, help="ncei-<번호>/track.csv와 bench-kf가 있는 폴더")
    ap.add_argument("--perms", type=int, default=PERMS)
    ap.add_argument("--bootstrap", type=int, default=B)
    a = ap.parse_args(argv)
    res = run(a.data, perms=a.perms, b=a.bootstrap)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "voyages.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    print(f"{a.out}에 voyages.json과 report.md를 썼습니다 ({res['seconds']:.0f} s)")


if __name__ == "__main__":
    main()
