"""NOAA SCS 원자료 파서(tools/scs_nav.py): 검사합, 검사합 없는 문장, 자정 넘김, 상태 V, 1 Hz 보간."""
import csv
import importlib.util
import os

import numpy as np

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "scs_nav.py")


def _tool():
    spec = importlib.util.spec_from_file_location("scs_nav", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _nmea(body):
    x = 0
    for ch in body:
        x ^= ord(ch)
    return f"${body}*{x:02X}"


def _write(path, name, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(f"ACQ Timestamp (Server Time in UTC), MessageID, Data Value For: {name}\r\n")
        for stamp, body in rows:
            f.write(f"{stamp}, 00000000-0000-0000-0000-000000000000, {body}\r\n")


def _files(tmp_path):
    gga, hdt, vbw = [], [], []
    # 23:59:58 ~ 00:00:02 (자정 넘김). 수신 시각은 GGA 시각보다 0.4~1.2 s 늦다.
    for k, (hh, recv) in enumerate([("235958.00", "2025-03-02T23:59:58.9"), ("235959.00", "2025-03-03T00:00:00.2"),
                                     ("000000.00", "2025-03-03T00:00:00.7"), ("000001.00", "2025-03-03T00:00:01.9"),
                                     ("000002.00", "2025-03-03T00:00:02.4")]):
        lat = f"{4800 + k * 0.01:.4f}"
        gga.append((recv + "Z", _nmea(f"GPGGA,{hh},{lat},N,12300.0000,W,2,10,0.8,10.0,M,-20.0,M,,")))
    gga.append(("2025-03-03T00:00:02.5Z", "$GPGGA,000002.00,9999.0000,N,12300.0000,W,2,10,0.8,10.0,M,-20.0,M,,*00"))
    for k, (stamp, deg) in enumerate([("2025-03-02T23:59:58.5Z", 358.0), ("2025-03-02T23:59:59.5Z", 359.0),
                                      ("2025-03-03T00:00:00.5Z", 1.0), ("2025-03-03T00:00:01.5Z", 2.0),
                                      ("2025-03-03T00:00:02.5Z", 3.0)]):
        hdt.append((stamp, _nmea(f"HEHDT,{deg:.2f},T")))
    for stamp, kn, st in [("2025-03-02T23:59:57.5Z", "10.00", "A"), ("2025-03-02T23:59:58.5Z", "10.00", "A"),
                          ("2025-03-02T23:59:59.5Z", "12.00", "A"), ("2025-03-03T00:00:00.5Z", "50.00", "V"),
                          ("2025-03-03T00:00:01.5Z", "12.00", "A")]:
        vbw.append((stamp, _nmea(f"VMVBW,{kn},0.50,{st},,,V,,V,,V")))
    paths = []
    for name, rows in (("GPGGA", gga), ("HEHDT", hdt), ("VMVBW", vbw)):
        p = tmp_path / f"{name}.RAW.log"
        _write(p, name, rows)
        paths.append(str(p))
    return paths


def test_parse_and_resample(tmp_path):
    sn = _tool()
    rec, bad, unchecked = sn.read_scs(_files(tmp_path))
    assert bad == 1                                   # 검사합이 틀린 GGA 한 줄
    assert unchecked == 0
    assert len(rec["gga"]) == 5 and len(rec["hdt"]) == 5 and len(rec["vbw"]) == 4   # 상태 V는 뺀다
    tr = sn.to_track(rec)
    assert tr["epoch"].size == 5                      # 23:59:58 ~ 00:00:02, 자정을 넘어도 이어진다
    assert np.all(np.diff(tr["epoch"]) == 1.0)
    assert np.allclose(tr["lat"], 48.0 + np.arange(5) * 0.01 / 60.0)
    assert np.allclose(tr["lon"], -123.0)
    # 침로: 첫 HDT(58.5 s)보다 앞선 23:59:58은 값이 없다. 23:59:59는 358°와 359° 사이라 358.5°,
    # 00:00:00은 359°와 1° 사이라 0°(360°를 넘는 보간), 00:00:01은 1.5°
    assert np.isnan(tr["hdg"][0])
    assert np.isclose(tr["hdg"][1], 358.5)
    assert np.isclose(tr["hdg"][2] % 360.0, 0.0, atol=1e-6)
    assert np.isclose(tr["hdg"][3], 1.5)
    # 속력: 23:59:58에 10 kn, 23:59:59에 11 kn, 00:00:00과 00:00:01은 상태 V를 빼고 12 kn(앞뒤 간격 2 s)
    kn = tr["stw"] / sn.KNOT
    assert np.allclose(kn[:4], [10.0, 11.0, 12.0, 12.0])
    assert np.isnan(kn[4])                            # 마지막 VBW 뒤라 값이 없다
    assert np.allclose(tr["stw_tr"][:2] / sn.KNOT, 0.5)


def test_csv_round_trip_with_real_validate(tmp_path):
    sn = _tool()
    rec, _, _ = sn.read_scs(_files(tmp_path))
    out = tmp_path / "track.csv"
    sn.write_csv(sn.to_track(rec), str(out))
    with open(out, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["t"] == "0" and rows[0]["utc"] == "2025-03-02T23:59:58Z" and rows[-1]["t"] == "4"
    assert rows[-1]["stw"] == ""
    spec = importlib.util.spec_from_file_location(
        "real_validate", os.path.join(os.path.dirname(__file__), "..", "tools", "real_validate.py"))
    rv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rv)
    tr = rv.load_track(str(out))
    assert tr["t"].size == 5 and np.isnan(tr["stw"][4])


def test_sentences_without_checksum(tmp_path):
    """검사합이 없는 문장은 쓰고 따로 센다. 검사합이 틀린 줄과 끝 필드가 T가 아닌 HDT는 버린다."""
    sn = _tool()
    p = tmp_path / "HEHDT.RAW.log"
    _write(p, "HEHDT", [("2025-10-01T00:00:00.1Z", "$HEHDT,273.5,T"),
                        ("2025-10-01T00:00:00.6Z", "$HEHDT,274.0,T"),
                        ("2025-10-01T00:00:01.1Z", "$HEHDT,275.0,T*00"),     # 검사합이 틀림
                        ("2025-10-01T00:00:01.6Z", "$HEHDT,276.0"),          # 끝 필드가 없음
                        ("2025-10-01T00:00:02.1Z", "$HEHDT,276.5,M"),        # 진방위가 아님
                        ("2025-10-01T00:00:02.6Z", _nmea("HEHDT,277.0,T"))])
    rec, bad, unchecked = sn.read_scs([str(p)])
    assert [h for _, h in rec["hdt"]] == [273.5, 274.0, 277.0]
    assert bad == 2                                   # 검사합이 틀린 줄, 필드가 모자란 줄
    assert unchecked == 3                             # 검사합이 없는 줄(쓰지 않은 M 줄 포함)


def test_position_and_speed_need_a_checksum(tmp_path):
    """깨진 문장은 `*`가 사라져 검사합 없는 문장처럼 보인다. GGA와 VBW는 검사합이 있어야 쓴다."""
    sn = _tool()
    g = tmp_path / "GPGGA.RAW.log"
    _write(g, "GPGGA", [("2026-05-08T18:05:14.0Z", "$GPGGA,180513.00,5812.6167,N,14858.6943,W,2,12,0.8,14.2,M"),
                        ("2026-05-08T18:05:15.0Z", _nmea("GPGGA,180514.00,5812.6167,N,14858.6943,W,2,12,0.8,14.2,M,9.6,M,,"))])
    v = tmp_path / "VDVBW.RAW.log"
    _write(v, "VDVBW", [("2026-05-08T18:05:14.0Z", "$VDVBW,12.00,0.10,A,,,V,,V,,V"),
                        ("2026-05-08T18:05:15.0Z", _nmea("VDVBW,12.00,0.10,A,,,V,,V,,V"))])
    h = tmp_path / "HEHDT.RAW.log"
    _write(h, "HEHDT", [("2026-05-08T18:05:14.0Z", "$HEHDT,27?.5,T"),          # 모양이 깨진 HDT
                        ("2026-05-08T18:05:15.0Z", "$HEHDT,273.5,T")])
    rec, bad, unchecked = sn.read_scs([str(g), str(v), str(h)])
    assert len(rec["gga"]) == 1 and len(rec["vbw"]) == 1
    assert [x for _, x in rec["hdt"]] == [273.5]
    assert bad == 3 and unchecked == 1


def test_position_jumps_are_dropped():
    """앞뒤 10 s 안의 이웃에서 500 m 넘게 튄 위치는 버린다. 이웃이 모자란 위치는 둔다."""
    sn = _tool()
    t = np.arange(30.0)
    g = np.stack([t, 48.0 + t * 5e-5, np.full(t.size, -123.0)], axis=1)      # 1 s에 약 5.6 m
    g[12, 1] += 0.01                                                          # 약 1.1 km
    g[20, 2] = 123.0                                                          # 경도의 부호가 뒤집힘
    far = np.array([[5000.0, 49.0, -124.0]])                                  # 이웃이 없는 외딴 위치
    kept, dropped = sn.drop_position_jumps(np.concatenate([g, far]))
    assert dropped == 2 and kept.shape[0] == 29
    assert 12.0 not in kept[:, 0] and 20.0 not in kept[:, 0] and 5000.0 in kept[:, 0]
    same, none = sn.drop_position_jumps(np.delete(g, [12, 20], axis=0))
    assert none == 0 and same.shape[0] == 28
    track = sn.to_track({"gga": [tuple(r) for r in g], "hdt": [(0.0, 0.0), (29.0, 0.0)], "vbw": [(0.0, 5.0, 0.0), (29.0, 5.0, 0.0)]})
    assert np.isnan(track["lat"][12]) or abs(track["lat"][12] - (48.0 + 12 * 5e-5)) < 1e-6   # 튄 값이 들어가지 않는다
    assert np.nanmax(np.abs(np.diff(track["lon"]))) < 1e-9


def test_clock_offset_only_when_far_from_nominal():
    sn = _tool()
    recv = np.arange(0.0, 1800.0, 1.0)
    lag = np.column_stack([recv, np.full(recv.size, 0.9)])
    starts, corr = sn.clock_offset(lag)
    assert starts.size == 3 and not np.any(corr)          # 0.9 s는 문장이 늦게 오는 보통의 시간이다
    assert sn.fix_clock(recv, (starts, corr)) is not None and np.array_equal(sn.fix_clock(recv, (starts, corr)), recv)
    lag[:600, 1] = -41.0                                   # 첫 10분은 기록 장치의 시계가 41 s 늦다
    starts, corr = sn.clock_offset(lag)
    assert np.allclose(corr, [-41.0 - sn.NOMINAL_LAG, 0.0, 0.0])
    assert np.allclose(sn.fix_clock(np.array([10.0, 700.0]), (starts, corr)), [10.0 + 41.0 + sn.NOMINAL_LAG, 700.0])
    assert sn.clock_offset([])[0].size == 0


def test_slow_logger_clock_is_aligned_to_gnss_time(tmp_path):
    """기록 장치의 시계가 40 s 늦으면 침로와 속력의 수신 시각을 GNSS 시각에 맞춘다(고든 건터호 0309233)."""
    import calendar
    import time

    sn = _tool()
    t0 = calendar.timegm((2025, 3, 2, 12, 0, 0))

    def stamp(epoch):
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(epoch)) + f".{int(round((epoch % 1) * 10)):d}Z"

    gga, hdt, vbw = [], [], []
    for k in range(120):
        fix = t0 + k
        hh = time.strftime("%H%M%S", time.gmtime(fix)) + ".00"
        gga.append((stamp(fix - 40.0 + 0.8), _nmea(f"GPGGA,{hh},{4800 + k * 0.001:.4f},N,12300.0000,W,2,10,0.8,10.0,M,-20.0,M,,")))
        hdt.append((stamp(fix - 40.0), _nmea(f"HEHDT,{k:.2f},T")))                    # 참 시각 fix의 침로는 k도다
        vbw.append((stamp(fix - 40.0), _nmea(f"VMVBW,{10 + 0.1 * k:.2f},0.00,A,,,V,,V,,V")))
    paths = []
    for name, rows in (("GPGGA", gga), ("HEHDT", hdt), ("VMVBW", vbw)):
        p = tmp_path / f"{name}.RAW.log"
        _write(p, name, rows)
        paths.append(str(p))
    rec, _, _ = sn.read_scs(paths)
    assert np.allclose(sn.clock_offset(rec["lag"])[1], -40.0, atol=0.11)
    track = sn.to_track(rec)
    k = np.arange(track["epoch"].size)
    ok = np.isfinite(track["hdg"])
    assert ok.sum() > 100
    assert np.allclose(track["hdg"][ok], k[ok], atol=0.15)          # 고치지 않으면 40도 어긋난다
    assert np.allclose(track["stw"][ok], (10 + 0.1 * k[ok]) * sn.KNOT, atol=0.01)
    rec.pop("lag")                                                    # 시계 자료가 없으면 예전처럼 수신 시각을 그대로 쓴다
    old = sn.to_track(rec)
    assert np.nanmin(np.abs(old["hdg"] - np.arange(old["epoch"].size))) > 30.0
