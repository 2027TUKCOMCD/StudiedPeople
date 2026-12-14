"""실측 항해 사이의 변동을 재는 도구(tools/voyage_var.py)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import profile_select as ps  # noqa: E402
import voyage_var as vv  # noqa: E402


def test_weighted_var_and_cluster_interval():
    assert vv.weighted_var([5, 5], [100, 100]) == 0.0
    # 비율 0.0과 0.2, 창 수가 같다: 모은 비율 0.1에서 ±0.1
    assert abs(vv.weighted_var([0, 20], [100, 100]) - 0.01) < 1e-12
    # 큰 항해가 모은 비율을 끌어간다: 300개 0.0, 100개 0.4 → 모은 비율 0.1
    assert abs(vv.weighted_var([0, 40], [300, 100]) - (300 * 0.01 + 100 * 0.09) / 400) < 1e-12
    assert vv.cluster_interval([3], [100]) is None
    same = vv.cluster_interval([5, 5, 5, 5], [100, 100, 100, 100])
    assert same == [0.05, 0.05]                                   # 항해가 모두 같으면 폭이 0이다
    lo, hi = vv.cluster_interval([0, 20], [100, 100])              # 자유도 1: t = 12.706, 표준오차 0.1
    assert lo == 0.0 and hi == 1.0
    lo, hi = vv.cluster_interval([8, 12, 8, 12, 8, 12], [100] * 6)
    se = np.sqrt(6 / 5 * 6 * 4.0) / 600                           # Σ(k − P n)² = 6 × 2²
    assert abs(lo - (0.10 - 2.571 * se)) < 1e-6 and abs(hi - (0.10 + 2.571 * se)) < 1e-6
    assert vv.cluster_interval([0, 10, 0, 10, 0, 10], [100] * 6)[0] == 0.0     # 아래 끝은 0에서 자른다


def _windows(rates, n=240, seed=0):
    """항해마다 창 n개(270 s 간격, 10시간쯤)를 만들고, 항해 i의 창은 확률 rates[i]로 1이다."""
    rng = np.random.default_rng(seed)
    x, voy, t0 = [], [], []
    for i, p in enumerate(rates):
        x.append(rng.random(n) < p)
        voy += [f"v{i}"] * n
        t0.append(np.arange(n) * 270.0)
    return np.concatenate(x), np.array(voy), np.concatenate(t0)


def test_between_finds_no_spread_when_voyages_are_alike():
    x, voy, t0 = _windows([0.1] * 6)
    r = vv.between(x, voy, t0, perms=400, b=200, rng=np.random.default_rng(1))
    assert r["n"] == 1440 and len(r["voyages"]) == 6 and r["k"] == int(x.sum())
    assert r["p"] > 0.05 and r["tau"] < 0.02
    assert r["wilson"][0] < r["rate"] < r["wilson"][1]
    assert r["clusterCi"][0] <= r["rate"] <= r["clusterCi"][1]
    assert r["leaveOneOut"][0] <= r["rate"] <= r["leaveOneOut"][1]
    assert r["min"] <= r["voyageMean"] <= r["max"]


def test_between_recovers_a_known_spread():
    rates = [0.02, 0.02, 0.02, 0.30, 0.30, 0.30]                  # 참 표준편차 0.14
    x, voy, t0 = _windows(rates, seed=3)
    r = vv.between(x, voy, t0, perms=400, b=200, rng=np.random.default_rng(1))
    assert r["p"] < 0.01
    assert 0.10 < r["tau"] < 0.18
    assert r["nullSd"] < r["weightedSd"]
    assert r["clusterCi"][1] - r["clusterCi"][0] > r["wilson"][1] - r["wilson"][0]    # 항해 단위 구간이 더 넓다
    assert r["voyageBootCi"][1] - r["voyageBootCi"][0] > r["blockCi"][1] - r["blockCi"][0]
    one = vv.between(x[voy == "v0"], voy[voy == "v0"], t0[voy == "v0"], perms=10, b=10)
    assert "tau" not in one and one["n"] == 240                   # 항해가 하나면 변동을 구하지 않는다


def test_standardised_removes_a_difference_in_where_windows_lie():
    """두 항해가 띠마다 같은 비율인데 창이 놓인 띠가 다르면, 그대로 모은 비율은 다르고 표준화한 비율은 같다."""
    ba = np.repeat([0, 1], [20, 80])                              # 첫 항해: 조용한 띠 20개, 거친 띠 80개
    bb = np.repeat([0, 1, -1], [80, 20, 5])                       # 둘째 항해: 반대로, 범위 밖 5개
    xa = np.concatenate([np.zeros(20), np.repeat([1.0, 0.0], [40, 40])])               # 띠 0은 0%, 띠 1은 50%
    xb = np.concatenate([np.zeros(80), np.repeat([1.0, 0.0], [10, 10]), np.ones(5)])
    a, b, used = vv.standardised(xa, ba, xb, bb, 2)
    assert used == [0, 1] and abs(a - 0.4) < 1e-12 and abs(b - 0.4) < 1e-12
    assert abs(xb[bb >= 0].mean() - 0.1) < 1e-12                  # 그대로 모으면 10%
    a, b, used = vv.standardised(xa, ba, xb, bb, 2, min_n=30)     # 띠 0은 첫 항해가 20개뿐, 띠 1은 둘째 항해가 20개뿐
    assert used == [] and a is None and b is None


def _voyage(name, n, zone, fa_r, fa_c, pc, lat=50.0):
    rng = np.random.default_rng(len(name) + n)
    res = {}
    for k in ps.KINDS:
        res[("random", k)] = (rng.random(n) < fa_r, np.ones((n, len(ps.RATES)), dtype=bool))
        res[("channel", k)] = (rng.random(n) < fa_c, np.zeros((n, len(ps.RATES)), dtype=bool))
    v = {"voyage": name, "t0": np.arange(n) * 270.0, "zone": np.array([zone] * n), "region": [None] * n,
         "lat": np.full(n, lat), "lon": np.full(n, -127.0), "cr": np.full(n, pc), "pc": np.full(n, pc),
         "scale": np.ones(n), "antenna": np.zeros(n), "res": res}
    v["masks"] = ps.policies(v)
    return v


def test_pooled_variation_and_report_use_the_policy_outcomes():
    vs = [_voyage("0302616", 120, "channel", 0.3, 0.05, 0.6), _voyage("0318487", 120, "channel", 0.1, 0.0, 0.1),
          _voyage("0302513", 120, "open", 0.01, 0.0, 0.05)]
    pooled = vv.pooled(vs)
    ch = pooled["channel"]
    assert ch["random"]["cusum"]["n"] == 240 and ch["random"]["cusum"]["voyages"] == 2
    assert ch["zone"]["cusum"] == ch["channel"]["cusum"]          # 좁은 수로는 해역 종류로 골라도 channel이다
    assert pooled["open"]["zone"]["cusum"] == pooled["open"]["random"]["cusum"]
    assert ch["random"]["cusum"]["detect"] == [1.0] * len(ps.RATES) and ch["channel"]["cusum"]["detect"] == [0.0] * len(ps.RATES)
    var = vv.variation(vs, perms=50, b=50)
    assert set(var) == {"open", "channel"} and len(var["channel"]["random"]["cusum"]["fa"]["voyages"]) == 2
    assert "tau" not in var["open"]["random"]["cusum"]["fa"]      # 넓은 바다는 항해가 하나다
    pair = vv.route_pair(vs, b=50)
    assert pair["n"] == [120, 120] and pair["standardised"]["random:cusum"]["bands"] == [3]     # 50.0~50.5°N 띠 하나
    reg = vv.regions(vs)
    assert [r["n"] for r in reg] == [120, 120, 120] and reg[0]["zone"] == "channel"
    res = {"createdAt": "t", "length": 540, "stride": 270, "perms": 50, "bootstrap": 50, "rates": list(ps.RATES),
           "voyages": [{"voyage": v["voyage"], "set": "first", "n": 120, "zones": {"open": 0, "harbor": 0, "channel": 120},
                        "scaleMedian": 1.0, "scaleP10": 1.0, "scaleP90": 1.0, "antennaMedian": 0.0, "antennaP10": 0.0,
                        "antennaP90": 0.0} for v in vs],
           "noWindows": [], "sets": {"all": pooled, "first": pooled, "new": {}}, "regions": reg, "pair": pair, "variation": var}
    md = vv.report_md(res)
    assert "같은 길을 지난 두 항해" in md and "항해 사이 변동" in md
