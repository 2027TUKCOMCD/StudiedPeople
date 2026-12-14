"""결과를 글로 옮길 때 쓰는 반올림.

규칙은 둘이다.

1. 결과 파일(JSON, CSV)에는 반올림하지 않은 값을 둔다. 미리 반올림한 값을 보고서가 한 번 더 반올림하면 끝자리가
   틀린다. 734 / 13,000은 5.646%인데, 0.0565로 저장한 뒤 다시 반올림하면 5.7%가 된다. 반올림한 값을 다음 계산에
   넣어도 같은 일이 생긴다.
2. 글로 옮길 때 여기 함수로 한 번만 반올림한다. 정확히 가운데에 걸린 값은 0에서 먼 쪽으로 올린다(6.05%는 6.1%).
   f"{x:.1f}"는 이진 표현을 따르므로 같은 꼴의 값을 올리기도 하고 내리기도 한다. 그래서 보고서에는 쓰지 않는다.

비율은 횟수(k, n)가 있으면 횟수에서 바로 셈한다. 횟수가 없는 실수는 가장 짧은 십진 표현(repr)으로 읽는다.
보고서보다 거친 자리로 옮겨 적을 때는 보고서의 수를 다시 반올림하지 말고 결과 파일의 값을 이 함수에 넣는다.
"""
import math
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction


def _text(d, nd):
    q = d.quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    if q == 0:
        q = abs(q)   # "-0.0"을 쓰지 않는다
    return f"{q:f}"


def fixed(x, nd=1):
    """실수 x를 소수 nd자리 문자열로 쓴다. 가운데 값은 올린다."""
    x = float(x)
    if not math.isfinite(x):
        return str(x)
    return _text(Decimal(repr(x)), nd)


def short(x, nd=1):
    """fixed와 같되 끝의 0을 뗀다(300.0은 300, 15.70은 15.7). 자릿수를 맞출 필요가 없는 글에 쓴다."""
    t = fixed(x, nd)
    return t.rstrip("0").rstrip(".") if "." in t else t


def pvalue(p, nd=3, below="< "):
    """p값을 소수 nd자리로 쓴다. 10^-nd보다 작으면 0.000으로 쓰지 않고 "< 0.001"처럼 쓴다."""
    p = float(p)
    if math.isfinite(p) and p < 10.0 ** -nd:
        return below + _text(Decimal(1).scaleb(-nd), nd)
    return fixed(p, nd)


def pct(x, nd=1):
    """비율 x를 백분율 숫자로 쓴다(기호는 붙이지 않는다). 100을 십진수로 곱하므로 0.0605는 6.05가 된다."""
    x = float(x)
    if not math.isfinite(x):
        return str(x)
    return _text(Decimal(repr(x)) * 100, nd)


def ratio(k, n, nd=1, scale=100):
    """k / n × scale을 소수 nd자리 문자열로 쓴다. 횟수에서 바로 셈하므로 실수 오차가 끼지 않는다."""
    return _text(Decimal(_half_up(Fraction(int(k) * scale * 10 ** nd, int(n)))).scaleb(-nd), nd)


def _half_up(q):
    """분수 q에 가장 가까운 정수. 가운데 값은 0에서 먼 쪽이다."""
    a = (2 * abs(q.numerator) + q.denominator) // (2 * q.denominator)
    return a if q >= 0 else -a


def counts(p):
    """비율 묶음에서 (k, n)을 꺼낸다. 횟수가 없거나 n이 0이면 None이다."""
    if not isinstance(p, dict):
        return None
    k = p.get("k", p.get("count"))
    n = p.get("n", p.get("runs"))
    if k is None or not n:
        return None
    return int(k), int(n)


def prop(p, nd=1):
    """비율 묶음({"k", "n", "rate"})이나 비율 하나를 백분율 숫자로 쓴다. 횟수가 있으면 횟수를 쓴다."""
    c = counts(p)
    if c is not None:
        return ratio(c[0], c[1], nd)
    return pct(p["rate"] if isinstance(p, dict) else p, nd)
