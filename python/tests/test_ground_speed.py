"""tools/ground_speed.py: 대지 속도 칸 읽기, 독립성 값, 대지 속도로 하는 추측 항법. 내려받은 자료 없이 만든 항해로 시험한다."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from spoofguard import ais  # noqa: E402

import ground_speed as gs  # noqa: E402
import real_validate as rv  # noqa: E402
import scs_nav as sn  # noqa: E402

LAT0, LON0 = 41.0, -71.0
CURRENT = np.array([0.30, 0.20])           # 동, 북(m/s)
LEVER = -30.0                              # 안테나가 송수파기보다 30 m 뒤
FACTOR = 0.98 * np.exp(1j * math.radians(2.0))   # GNSS 속도 = FACTOR × 기록된 대지 속도


def _nmea(body):
    x = 0
    for ch in body:
        x ^= ord(ch)
    return f"${body}*{x:02X}"


def voyage(hours=8.0, derived=False, seed=0):
    """곧은 구간 20분과 0.5도/s 선회 3분을 되풀이하는 항해. 송수파기가 조류에 실려 가고, 안테나는 LEVER만큼 떨어져 있다.

    선회는 늘 우현 90도라서 배가 사각형을 그리며 원점 가까이에 머문다. 멀리 가면 평면의 북과 그 자리의 북이 벌어진다.
    derived가 참이면 대지 속도 칸을 안테나의 GNSS 속도에서 만든다(GNSS에서 나온 값의 본보기).
    """
    rng = np.random.default_rng(seed)
    n = int(hours * 3600)
    yaw = np.zeros(n)
    for start in range(1200, n - 400, 1380):
        yaw[start:start + 180] = math.radians(0.5)
    h = math.radians(40.0) + np.concatenate([[0.0], np.cumsum(yaw)[:-1]])
    stw = np.full(n, 5.0)
    bow = np.stack([np.sin(h), np.cos(h)], axis=1)
    star = np.stack([np.cos(h), -np.sin(h)], axis=1)
    hm = h + yaw / 2.0                                                          # 한 초 동안의 가운데 침로
    step = stw[:, None] * np.stack([np.sin(hm), np.cos(hm)], axis=1) + CURRENT
    vel = stw[:, None] * bow + CURRENT
    pos = np.concatenate([[[0.0, 0.0]], np.cumsum(step, axis=0)[:-1]])         # 송수파기
    ant = pos + LEVER * bow + rng.normal(0.0, 0.02, (n, 2))
    lat, lon = ais.enu_to_latlon(ant[:, 0], ant[:, 1], LAT0, LON0)
    if derived:
        va = np.gradient(ant, axis=0)
        true = (va * bow).sum(axis=1) + 1j * (va * star).sum(axis=1)
        rec = true
    else:
        true = (vel * bow).sum(axis=1) + 1j * (vel * star).sum(axis=1)
        rec = true / FACTOR
    return {"t": np.arange(n, dtype=float), "lat": np.asarray(lat), "lon": np.asarray(lon),
            "hdg": np.degrees(h) % 360.0, "stw": stw, "lg": rec.real, "tg": rec.imag}


def test_read_ground_keeps_valid_fields(tmp_path):
    rows = [("2026-02-27T15:10:34.8Z", _nmea("VDVBW,8.71,,A,8.11,-0.14,A,,V,,V")),
            ("2026-02-27T15:10:35.8Z", _nmea("VDVBW,8.70,,A,,,V,,V,,V")),
            ("2026-02-27T15:10:36.8Z", "$VDVBW,8.70,,A,8.00,0.10,A,,V,,V*00"),          # 검사합이 틀리다
            ("2026-02-27T15:10:37.8Z", _nmea("VDVBW,8.60,,V,8.05,0.20,A,,V,,V"))]
    p = tmp_path / "x-$VDVBW.RAW.log"
    with open(p, "w", encoding="utf-8-sig") as f:
        f.write("ACQ Timestamp (Server Time in UTC), MessageID, Data Value For: VDVBW\r\n")
        for stamp, body in rows:
            f.write(f"{stamp}, 00000000-0000-0000-0000-000000000000, {body}\r\n")
    v = gs.read_ground([str(p)])
    assert v.shape == (3, 5)
    assert np.allclose(v[0, 1:], [8.71 * sn.KNOT, 8.11 * sn.KNOT, -0.14 * sn.KNOT, 1.0])
    assert v[1, 4] == 0.0 and np.isnan(v[1, 2])
    assert np.isnan(v[2, 1]) and v[2, 4] == 1.0                                         # 대수 상태 V, 대지 상태 A


def test_complex_fit_gives_scale_and_angle():
    rng = np.random.default_rng(1)
    zv = rng.normal(5.0, 1.0, 200) + 1j * rng.normal(0.0, 0.3, 200)
    c = gs.complex_fit(FACTOR * zv, zv)
    assert abs(abs(c) - 0.98) < 1e-12 and abs(math.degrees(math.atan2(c.imag, c.real)) - 2.0) < 1e-9


def test_independence_recovers_scale_angle_and_lever():
    d = gs.independence(voyage())
    assert abs(d["scale"] - 0.98) < 0.002 and abs(d["angleDeg"] - 2.0) < 0.15
    assert d["lever"]["n"] >= 10 and abs(d["lever"]["antennaAhead"] - LEVER) < 2.0
    assert d["alongCurrent"]["corr"] > 0.99 and d["sameAsWater"] < 0.01
    assert d["dropouts"]["groundLostGnssOk"] == 0 and d["jumps"]["runs"] == 0


def test_independence_of_a_gnss_derived_value_shows_no_offsets():
    """GNSS에서 만든 값이면 눈금은 1, 각은 0, 안테나 거리는 0에 가깝다."""
    d = gs.independence(voyage(derived=True))
    assert abs(d["scale"] - 1.0) < 0.002 and abs(d["angleDeg"]) < 0.15
    assert abs(d["lever"]["antennaAhead"]) < 2.0


def test_dropouts_and_jumps_are_counted():
    tr = voyage(hours=3.0)
    tr["lg"][5000:5011] = np.nan
    tr["tg"][5000:5011] = np.nan
    lat, lon = ais.enu_to_latlon(np.array([0.0]), np.array([40.0]), tr["lat"][2000], tr["lon"][2000])
    tr["lat"][2000], tr["lon"][2000] = float(lat[0]), float(lon[0])                    # 위치 하나가 40 m 튄다
    d = gs.independence(tr)
    assert d["dropouts"]["groundLostGnssOk"] == 11 and d["dropouts"]["runs"] == 1 and d["dropouts"]["longest"] == 11
    assert d["jumps"]["runs"] >= 1 and d["jumps"]["gnssJumped"] == d["jumps"]["runs"] and d["jumps"]["groundJumped"] == 0


def test_trailing_factor_and_lever_use_only_the_past():
    tr = voyage()
    c, lever = gs.trailing_factor(tr), gs.past_lever(tr)
    assert np.isnan(c[:1800]).all() and np.isnan(lever[:600]).all()                    # 자료가 쌓이기 전에는 값이 없다
    assert abs(abs(c[-1]) - 0.98) < 0.002 and abs(math.degrees(np.angle(c[-1])) - 2.0) < 0.15
    assert abs(lever[-1] - LEVER) < 2.0
    late = dict(tr)
    late["lg"] = tr["lg"].copy()
    late["lg"][20000:] *= 1.5                                                           # 뒤의 자료를 바꿔도 앞의 값은 그대로다
    assert np.array_equal(np.nan_to_num(gs.trailing_factor(late)[:20000]), np.nan_to_num(c[:20000]))


def test_ground_dead_reckoning_removes_the_current():
    tr = voyage()
    arr, kept, dropped = gs.paired_windows(tr, "0307703")
    assert len(kept) > 20 and dropped >= 0
    drift = {}
    for v in gs.VARIANTS:
        g, vel = arr[v]
        assert g.shape == vel.shape == (len(kept), gs.LENGTH, 2)
        end = g[:, -1] - g[:, 0] - vel[:, :-1].sum(axis=1)                              # GNSS 변위 − 추측 항법 변위
        drift[v] = np.hypot(*end.T) / (gs.LENGTH - 1)
    assert np.median(drift["water"]) > 0.3                                              # 조류 0.36 m/s가 그대로 남는다
    assert np.median(drift["ground"]) < 0.02
    cur, rng = gs.disturbance(*arr["ground"], [m["hdg"] for m in kept])
    assert np.median(cur) < 0.02 and cur.shape == rng.shape == (len(kept),)
    assert {m["zone"] for m in kept} <= set(gs.ZONES)


def test_windows_without_ground_speed_are_dropped_from_every_variant():
    tr = voyage()
    base = len(gs.paired_windows(tr, "0307703")[1])
    tr["tg"][25000:25100] = np.nan
    arr, kept, dropped = gs.paired_windows(tr, "0307703")
    assert len(kept) < base and dropped >= 1
    assert all(arr[v][0].shape[0] == len(kept) for v in gs.VARIANTS)


def test_report_is_written_from_a_small_result():
    st = {"clean": np.linspace(0, 1, 50), "pre": np.zeros((50, len(gs.RATES))), "post": np.ones((50, len(gs.RATES)))}
    import roc_curves as rc

    stats = {k: {a: v.copy() for a, v in st.items()} for k in ("rule", "cusum", "ml", "kalman", "kalmanCh")}
    row = {"n": 50, "groups": {"0307703": 50}, "diff": {}, "variants": {}}
    for v in gs.VARIANTS:
        row["variants"][v] = {"fixed": {}, "matched": {f"{x:g}": rc.matched(stats, gs.DETS, x, gs.RATES) for x in gs.TARGETS},
                              "leaveOneOut": None, "current": {"median": 0.1, "p95": 0.2},
                              "range180": {"median": 0.05, "p95": 0.1}}
    ind = gs.independence(voyage(hours=3.0))
    res = {"createdAt": "2026-12-16T00:00:00", "hours": 6.0, "b": 0, "seconds": 1.0, "rates": list(gs.RATES),
           "independence": {"0307703": {"ship": "Pisces", **ind}},
           "voyages": {"0307703": {"windows": 50, "dropped": 0, "factor": [0.98, 0.99], "factorDeg": [1.9, 2.1], "lever": [-31.0, -29.0]}},
           "zones": {"all": row}, "perVoyage": {}}
    text = gs.report_md(res)
    assert "## 독립성" in text and "대지 속도, 두 축" in text and "| 0307703 | Pisces |" in text
    assert not any(chr(c) in text for c in (0x2013, 0x2014, 0x00B7))          # 보고서의 빈 칸은 ASCII 하이픈이다
