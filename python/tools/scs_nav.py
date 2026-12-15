"""NOAA 선박 SCS 원자료(NCEI OMAO-SCS)에서 real_validate용 1 Hz CSV를 만든다(docs/real-data.md §7).

SCS 원자료는 센서 문장마다 파일이 따로 있고, 한 줄이 "수신 시각(UTC), 메시지 ID, NMEA 문장"이다.
- 위치: GGA 문장(예: $GPGGA). 시각은 문장 안의 UTC 시각을 쓴다. 수신 시각은 1 s 넘게 흔들린다.
  수신기를 하나만 넣는다(GPS와 POS MV를 같이 넣으면 같은 초에 두 값이 생긴다. 먼저 읽은 값을 쓴다).
- 침로: HDT 문장(자이로, 예: $HEHDT). 수신 시각에 맞춰 1 Hz로 보간한다. 각도는 풀어서 보간한다.
- 기록 장치의 시계: 수신 시각은 기록 장치의 시계이고 GGA 안의 시각은 GNSS의 시각이다. 둘의 차는 보통 0.8~1.2 s다
  (문장이 늦게 오는 시간). 이보다 2 s 넘게 벗어난 구간은 기록 장치의 시계가 틀린 것으로 보고, 침로와 속력의 수신 시각을
  그만큼 고친다(clock_offset). 고든 건터호 0309233은 시계가 41~42 s 늦고, 비글로호 0306558은 3.8 s 빠르다
  (문장이 늦게 오는 0.8 s를 뺀 값). 다이슨호 0312104는 일부 구간에서 4 s 늦다(docs/real-data.md §20).
- 대수 속력: VBW 문장(전자기 $VMVBW, 도플러 $VDVBW)의 선수 방향 대수 속도(노트). 대수 상태가 A일 때만 쓴다.
  옆 방향 대수 속도는 stw_tr 열(m/s, 우현 +)에 따로 적는다. real_validate는 쓰지 않는다.

NMEA 검사합이 틀린 줄, 위치 품질이 0인 GGA, 주변 2 s 안에 값이 없는 초는 빈칸으로 둔다.
검사합이 아예 없는 문장은 모양이 온전한 HDT(예: 고든 건터호 자이로의 `$HEHDT,273.5,T`)만 쓰고 따로 센다.
GGA와 VBW는 검사합이 있어야 쓴다. 기록 장치로 오는 선에서 깨진 문장은 `*`가 사라져 검사합 없는 문장처럼 보인다
(페어웨더호 0314981).
깨진 문장이 우연히 검사합을 통과하는 경우도 있다(256분의 1). 그래서 앞뒤 10 s 안의 위치들의 중앙값에서 500 m 넘게
떨어진 위치는 버린다(drop_position_jumps). 배는 10 s에 500 m를 가지 못한다.
HDT는 끝 필드가 T(진방위)일 때만 쓴다.
출력 열: t(첫 초부터 s), utc, lat, lon, hdg(도), stw(m/s), stw_tr(m/s).

    cd python && ../.venv/bin/python -I tools/scs_nav.py <원자료 파일...> -o track.csv
"""
from __future__ import annotations

import argparse
import calendar
import csv
import math
import re
import sys
import time

import numpy as np

KNOT = 1852.0 / 3600.0
MAX_GAP = 2.0     # 보간할 때 앞뒤 값 사이의 최대 간격(s)
JUMP_SPAN = 10.0  # 위치 튐을 볼 때 이웃으로 치는 시간(s)
JUMP_LIMIT = 500.0   # 이웃 위치의 중앙값에서 이보다 멀면 버린다(m)
NOMINAL_LAG = 0.8    # GGA 문장이 제 시각보다 늦게 기록되는 보통의 시간(s). 시계가 맞는 항해의 중앙값은 0.75~1.18 s다
CLOCK_TOL = 2.0      # 수신 시각 − GGA 시각이 NOMINAL_LAG에서 이보다 크게 벗어나면 기록 장치의 시계를 고친다(s)
CLOCK_BIN = 600.0    # 시계 오차를 재는 구간(s)
_HDT_PLAIN = re.compile(r"\$[A-Z]{2}HDT,\d{1,3}(?:\.\d+)?,[A-Z]")   # 검사합 없이도 받는 문장의 모양


def _checksum_ok(sentence):
    """검사합이 맞으면 True, 틀리면 False, 검사합이 없으면 None."""
    if not sentence.startswith("$"):
        return False
    if "*" not in sentence:
        return None
    body, _, cs = sentence[1:].partition("*")
    x = 0
    for ch in body:
        x ^= ord(ch)
    try:
        return int(cs[:2], 16) == x
    except ValueError:
        return False


def _epoch(stamp):
    """"2025-03-02T09:29:14.3390151Z" → UTC 초."""
    s = stamp.strip().rstrip("Z")
    main, _, frac = s.partition(".")
    tm = time.strptime(main, "%Y-%m-%dT%H:%M:%S")
    return calendar.timegm(tm) + (float("0." + frac) if frac else 0.0)


def _deg(value, hemi):
    """NMEA ddmm.mmmm(또는 dddmm.mmmm)과 반구 → 도."""
    v = float(value)
    d = math.floor(v / 100.0)
    out = d + (v - 100.0 * d) / 60.0
    return -out if hemi in ("S", "W") else out


def _gga_epoch(hhmmss, recv):
    """GGA의 UTC 시각(날짜 없음)에 수신 시각의 날짜를 붙인다. 자정 전후는 수신 시각에 가까운 날을 고른다."""
    h, m, s = int(hhmmss[0:2]), int(hhmmss[2:4]), float(hhmmss[4:])
    day0 = math.floor(recv / 86400.0) * 86400.0
    sod = h * 3600 + m * 60 + s
    cands = [day0 + k * 86400.0 + sod for k in (-1, 0, 1)]
    return min(cands, key=lambda c: abs(c - recv))


def read_scs(paths):
    """원자료 파일들 → ({"gga": [(t, lat, lon)], "hdt": [(t, hdg)], "vbw": [(t, stw, stw_tr)],
    "lag": [(수신 시각, 수신 시각 − GGA 시각)]}, 버린 줄 수, 검사합이 없는 줄 수)."""
    out = {"gga": [], "hdt": [], "vbw": [], "lag": []}
    bad = 0
    unchecked = 0
    for path in paths:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                parts = line.strip().split(",", 2)
                if len(parts) < 3 or not parts[0][:1].isdigit():
                    continue
                sentence = parts[2].strip()
                cs = _checksum_ok(sentence)
                if cs is False or (cs is None and not _HDT_PLAIN.fullmatch(sentence)):
                    bad += 1
                    continue
                try:
                    recv = _epoch(parts[0])
                    fields = sentence[1:].split("*")[0].split(",")
                    kind = fields[0][-3:]
                    if kind == "GGA":
                        if not fields[2] or not fields[6] or int(fields[6]) == 0:
                            continue
                        fix = _gga_epoch(fields[1], recv)
                        out["gga"].append((fix, _deg(fields[2], fields[3]), _deg(fields[4], fields[5])))
                        out["lag"].append((recv, recv - fix))
                    elif kind == "HDT":
                        if fields[1] and fields[2] == "T":
                            out["hdt"].append((recv, float(fields[1]) % 360.0))
                    elif kind == "VBW":
                        if fields[3] == "A" and fields[1]:
                            tr = float(fields[2]) * KNOT if fields[2] else float("nan")
                            out["vbw"].append((recv, float(fields[1]) * KNOT, tr))
                    if cs is None:
                        unchecked += 1
                except (ValueError, IndexError):
                    bad += 1
    return out, bad, unchecked


def _interp(grid, t, v, period=None):
    """grid 시각에 선형 보간한다. 앞뒤 값 사이가 MAX_GAP보다 멀면 nan. period가 있으면 각도로 푼다."""
    out = np.full(grid.size, np.nan)
    if t.size < 2:
        return out
    order = np.argsort(t, kind="stable")
    t, v = t[order], v[order]
    keep = np.concatenate([[True], np.diff(t) > 0])
    t, v = t[keep], v[keep]
    if period is not None:
        v = np.unwrap(v, period=period)
    j = np.searchsorted(t, grid)
    inside = (j > 0) & (j < t.size)
    jj = np.clip(j, 1, t.size - 1)
    t0, t1 = t[jj - 1], t[jj]
    exact = (j < t.size) & (t[np.clip(j, 0, t.size - 1)] == grid)
    ok = inside & (t1 - t0 <= MAX_GAP)
    w = np.where(ok, (grid - t0) / np.where(t1 > t0, t1 - t0, 1.0), 0.0)
    val = v[jj - 1] + w * (v[jj] - v[jj - 1])
    out[ok] = val[ok]
    out[exact] = v[np.clip(j, 0, t.size - 1)][exact]
    if period is not None:
        out = np.mod(out, period)
    return out


def drop_position_jumps(g, span=JUMP_SPAN, limit=JUMP_LIMIT, k=5):
    """앞뒤 span초 안의 이웃 위치(앞뒤 k개까지)의 중앙값에서 limit(m) 넘게 떨어진 위치를 뺀다.

    g: (N, 3) 시각, 위도, 경도. 이웃이 셋보다 적으면 판단하지 않고 둔다. 반환: (남긴 배열(시각 순), 뺀 개수).
    """
    g = np.asarray(g, dtype=float).reshape(-1, 3)
    g = g[np.argsort(g[:, 0], kind="stable")]
    n = g.shape[0]
    if n < 4:
        return g, 0
    idx = np.arange(n)[:, None] + np.concatenate([np.arange(-k, 0), np.arange(1, k + 1)])[None, :]
    inside = (idx >= 0) & (idx < n)
    idx = np.clip(idx, 0, n - 1)
    near = inside & (np.abs(g[idx, 0] - g[:, None, 0]) <= span)
    lat = np.where(near, g[idx, 1], np.nan)
    lon = np.where(near, g[idx, 2], np.nan)
    enough = near.sum(axis=1) >= 3
    with np.errstate(all="ignore"):
        mlat = np.nanmedian(np.where(enough[:, None], lat, 0.0), axis=1)
        mlon = np.nanmedian(np.where(enough[:, None], lon, 0.0), axis=1)
    dn = (g[:, 1] - mlat) * 111194.9
    de = (g[:, 2] - mlon) * 111194.9 * np.cos(np.radians(np.clip(mlat, -89.0, 89.0)))
    jump = enough & ~(np.hypot(dn, de) <= limit)
    return g[~jump], int(jump.sum())


def clock_offset(lag, bin_s=CLOCK_BIN, nominal=NOMINAL_LAG, tol=CLOCK_TOL):
    """기록 장치의 시계가 GNSS 시각보다 앞선 시간을 구간마다 잰다. 반환: (구간 시작 시각 배열, 고칠 시간 배열).

    lag은 (수신 시각, 수신 시각 − GGA 시각) 행이다. bin_s마다 중앙값을 내고, nominal에서 tol 넘게 벗어난 구간만
    (중앙값 − nominal)을 고칠 시간으로 둔다. 나머지 구간은 0이다(지금까지의 처리와 같다).
    """
    a = np.asarray(lag, dtype=float).reshape(-1, 2)
    if a.shape[0] == 0:
        return np.zeros(0), np.zeros(0)
    key = np.floor(a[:, 0] / bin_s).astype(np.int64)
    order = np.argsort(key, kind="stable")
    key, val = key[order], a[order, 1]
    uniq, start = np.unique(key, return_index=True)
    med = np.array([np.median(v) for v in np.split(val, start[1:])])
    return uniq * bin_s, np.where(np.abs(med - nominal) > tol, med - nominal, 0.0)


def fix_clock(recv, clock):
    """수신 시각을 GNSS 시각에 맞춘다. 각 시각이 든 구간(없으면 그 앞의 가장 가까운 구간)의 값을 뺀다."""
    starts, corr = clock
    recv = np.asarray(recv, dtype=float)
    if starts.size == 0 or not np.any(corr):
        return recv
    k = np.clip(np.searchsorted(starts, recv, side="right") - 1, 0, starts.size - 1)
    return recv - corr[k]


def to_track(rec):
    """읽은 문장 → 1 Hz 열 배열. 격자는 위치가 있는 첫 초부터 마지막 초까지다. 튄 위치는 뺀다(drop_position_jumps).

    침로와 속력의 수신 시각은 기록 장치의 시계 오차만큼 고친다(clock_offset). "lag"이 없으면 고치지 않는다.
    """
    if len(rec["gga"]) < 2:
        raise ValueError("GGA 위치가 두 개보다 적습니다")
    g, _ = drop_position_jumps(rec["gga"])
    grid = np.arange(math.ceil(g[:, 0].min()), math.floor(g[:, 0].max()) + 1, 1.0)
    clock = clock_offset(rec.get("lag", []))
    h = np.asarray(rec["hdt"], dtype=float).reshape(-1, 2)
    b = np.asarray(rec["vbw"], dtype=float).reshape(-1, 3)
    h = np.column_stack([fix_clock(h[:, 0], clock), h[:, 1]])
    b = np.column_stack([fix_clock(b[:, 0], clock), b[:, 1:]])
    return {
        "epoch": grid,
        "lat": _interp(grid, g[:, 0], g[:, 1]),
        "lon": _interp(grid, g[:, 0], g[:, 2]),
        "hdg": _interp(grid, h[:, 0], h[:, 1], period=360.0),
        "stw": _interp(grid, b[:, 0], b[:, 1]),
        "stw_tr": _interp(grid, b[:, 0], b[:, 2]),
    }


def write_csv(track, path):
    ep = track["epoch"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "utc", "lat", "lon", "hdg", "stw", "stw_tr"])
        for i in range(ep.size):
            def cell(k, nd):
                x = track[k][i]
                return "" if not np.isfinite(x) else f"{x:.{nd}f}"
            w.writerow([f"{ep[i] - ep[0]:.0f}", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ep[i])),
                        cell("lat", 7), cell("lon", 7), cell("hdg", 2), cell("stw", 3), cell("stw_tr", 3)])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scs_nav", description="NOAA SCS 원자료 → 1 Hz 항해 CSV")
    ap.add_argument("files", nargs="+", help="SCS RAW 파일(GGA, HDT, VBW 문장)")
    ap.add_argument("-o", "--out", required=True, help="출력 CSV")
    args = ap.parse_args(argv)
    rec, bad, unchecked = read_scs(args.files)
    jumps = drop_position_jumps(rec["gga"])[1]
    track = to_track(rec)
    write_csv(track, args.out)
    n = track["epoch"].size
    corr = clock_offset(rec["lag"])[1]
    if np.any(corr):
        print(f"기록 장치의 시계를 고쳤습니다: 10분 구간 {corr.size}개 가운데 {int(np.count_nonzero(corr))}개, "
              f"{corr[corr != 0].min():+.2f}~{corr[corr != 0].max():+.2f} s", file=sys.stderr)
    cov = {k: float(np.isfinite(track[k]).mean()) for k in ("lat", "hdg", "stw")}
    print(f"{args.out}: {n} s ({n / 3600:.1f} h), GGA {len(rec['gga'])}, HDT {len(rec['hdt'])}, "
          f"VBW {len(rec['vbw'])}, 버린 줄 {bad}, 검사합 없는 줄 {unchecked}, 튄 위치 {jumps}, 채운 비율 위치 {cov['lat']:.1%}, 침로 {cov['hdg']:.1%}, "
          f"속력 {cov['stw']:.1%}", file=sys.stderr)


if __name__ == "__main__":
    main()
