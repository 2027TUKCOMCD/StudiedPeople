"""보고서 반올림: 한 번만, 가운데 값은 올린다."""
import random
from fractions import Fraction

import numpy as np
import pytest

from spoofguard import numfmt


@pytest.mark.parametrize("x, nd, want", [
    (6.05, 1, "6.1"), (6.15, 1, "6.2"), (0.125, 2, "0.13"), (2.5, 0, "3"), (3.5, 0, "4"),
    (-2.5, 0, "-3"), (-0.04, 1, "0.0"), (0.0, 2, "0.00"), (604.46, 0, "604"), (1e-5, 3, "0.000"),
    (0.208504, 3, "0.209"), (0.2852, 2, "0.29"), (12, 1, "12.0"),
])
def test_fixed_rounds_half_away_from_zero(x, nd, want):
    assert numfmt.fixed(x, nd) == want


def test_fixed_reads_numpy_scalars_and_non_finite():
    assert numfmt.fixed(np.float64(6.05), 1) == "6.1"
    assert numfmt.fixed(np.float32(0.5), 0) == "1"
    assert numfmt.fixed(float("nan")) == "nan"


@pytest.mark.parametrize("x, nd, want", [(0.0605, 1, "6.1"), (0.7505, 1, "75.1"), (0.0455, 1, "4.6"), (0.3125, 1, "31.3"),
                                         (0.125, 0, "13"), (1.0, 0, "100"), (0.0, 1, "0.0")])
def test_pct_multiplies_in_decimal(x, nd, want):
    assert numfmt.pct(x, nd) == want


@pytest.mark.parametrize("k, n, nd, want", [
    (121, 2000, 1, "6.1"), (1501, 2000, 1, "75.1"), (91, 2000, 1, "4.6"), (5, 16, 1, "31.3"),   # 가운데 값
    (734, 13000, 1, "5.6"), (630, 13000, 1, "4.8"), (84, 13000, 1, "0.6"), (1100, 5200, 1, "21.2"),
    (1, 8, 0, "13"), (0, 5, 1, "0.0"), (5, 5, 0, "100"), (1, 3, 3, "33.333"),
])
def test_ratio_from_counts(k, n, nd, want):
    assert numfmt.ratio(k, n, nd) == want


def test_ratio_matches_exact_fraction():
    rng = random.Random(7)
    for _ in range(2000):
        n = rng.randint(1, 20000)
        k = rng.randint(0, n)
        nd = rng.randint(0, 3)
        got = Fraction(numfmt.ratio(k, n, nd))
        exact = Fraction(100 * k, n)
        step = Fraction(1, 10 ** nd)
        assert abs(got - exact) <= step / 2
        if abs(got - exact) == step / 2:
            assert got > exact   # 가운데 값은 올린다


def test_prop_uses_counts_before_a_stored_rate():
    stored = {"k": 734, "n": 13000, "rate": round(734 / 13000, 4)}
    assert numfmt.pct(stored["rate"]) == "5.7"      # 저장값을 다시 반올림하면 틀린다
    assert numfmt.prop(stored) == "5.6"
    assert numfmt.prop({"rate": 0.0605}) == "6.1"
    assert numfmt.prop(0.0605) == "6.1"
    assert numfmt.prop({"rate": 0.075, "count": 3, "runs": 40}) == "7.5"
    assert numfmt.prop({"rate": None, "k": 0, "n": 0, "ci95": [0.0, 1.0]} | {"rate": 0.0}) == "0.0"


def test_counts():
    assert numfmt.counts({"k": 3, "n": 40}) == (3, 40)
    assert numfmt.counts({"count": 3, "runs": 40}) == (3, 40)
    assert numfmt.counts({"k": 0, "n": 0}) is None
    assert numfmt.counts({"rate": 0.1}) is None
    assert numfmt.counts(0.1) is None


def test_compare_keeps_unrounded_rates_and_prints_from_counts():
    from spoofguard import compare

    hits = np.zeros(13000, dtype=bool)
    hits[:734] = True
    pr = compare._prop(hits)
    assert pr["rate"] == 734 / 13000 and (pr["k"], pr["n"]) == (734, 13000)
    assert compare._pct(pr) == "5.6%"
    assert compare._ci(pr).startswith("5.6% (")
    lo, hi = compare.wilson(734, 13000)
    assert pr["ci95"] == [lo, hi]                       # 구간의 끝도 반올림하지 않는다
    tie = compare._prop(np.arange(2000) < 121)           # 6.05%는 6.1%로 쓴다
    assert compare._pct(tie) == "6.1%" and compare._pct(tie, 0) == "6%"
    assert compare._pct(compare._prop(np.zeros(0, dtype=bool))) == "–"
    assert compare._pct(None) == "–" and compare._pct(0.045, 0) == "5%"


def test_attacks_rate_keeps_counts():
    from spoofguard import attacks

    r = attacks._rate(np.arange(200) < 9)
    assert r["rate"] == 9 / 200 and (r["k"], r["n"]) == (9, 200)
    assert attacks._pct(r) == "5%" and attacks._pct(0.125) == "13%"
    assert attacks._m0(112.5) == "113"


def test_short_drops_trailing_zeros_only():
    assert numfmt.short(300.0, 1) == "300"
    assert numfmt.short(15.7, 2) == "15.7"
    assert numfmt.short(129.5, 2) == "129.5"
    assert numfmt.short(0.0, 2) == "0"
    assert numfmt.short(0.125, 2) == "0.13"          # 가운데 값은 올린다
    assert numfmt.short(1200, 0) == "1200"           # 정수의 0은 떼지 않는다
    assert numfmt.short(-0.004, 2) == "0"


def test_pvalue_never_prints_zero():
    assert numfmt.pvalue(1 / 2001) == "< 0.001"
    assert numfmt.pvalue(0.00099) == "< 0.001"
    assert numfmt.pvalue(0.001) == "0.001"
    assert numfmt.pvalue(0.0445) == "0.045" and numfmt.pvalue(0.04449) == "0.044"
    assert numfmt.pvalue(1.0) == "1.000"
    assert numfmt.pvalue(0.0002, below="<") == "<0.001"


def test_compare_keeps_unrounded_p_values():
    from spoofguard import compare

    a = np.array([True] * 30 + [False] * 70)
    b = np.array([True] * 18 + [False] * 82)
    m = compare.mcnemar(a, b)
    assert m["p"] == pytest.approx(2 * 0.5 ** 12)        # 한쪽만 맞힌 12개가 모두 a 쪽이다
    assert compare._pval(m["p"]) == "<0.001" and compare._pval(0.04449) == "0.044"
