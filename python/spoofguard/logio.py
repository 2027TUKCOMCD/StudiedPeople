"""로그 입출력: 스키마 v2로 올리기·검사, NDJSON(WebSocket 메시지)·CSV 변환.

    python -m spoofguard log convert log.json --to ndjson -o log.ndjson
    python -m spoofguard log convert log.json --to csv --run on -o on.csv   # --run off|on|both(기본)
    python -m spoofguard log validate log.ndjson
    (python -m spoofguard.logio ... 도 같다)

표준 라이브러리만 쓴다. 브라우저 쪽 src/logfmt.js와 결과(키 순서, 숫자 표기, CSV 열)가 같도록 맞춰 두었으니
한쪽을 고치면 다른 쪽도 고치고 tests/web/unit/fixtures를 다시 만든다(make_fixtures.py).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal

SCHEMA = "spoofguard.log/2"
SCHEMA_V1 = "spoofguard.log/1"
RUNS = ("off", "on")
SOURCES = ("python", "file", "live")
ENCOUNTERS = ("none", "headon", "crossing_giveway", "crossing_standon", "overtaking", "overtaken")
DEFAULT_THRESHOLDS = {"collision": 50, "danger": 200, "residual": 35}
SUMMARY_KEYS = ("alarmT", "exceedT", "collisionT", "collisionTargetId", "minRange", "minRangeT",
                "minRangeTargetId", "maxXte", "colregViolations", "avoidActiveS")
CSV_COLUMNS = ("run", "t", "own_x", "own_y", "own_hdg", "own_sog", "gps_x", "gps_y", "est_x", "est_y",
               "residual", "alarm", "nav", "avoid_active", "avoid_target", "range", "nearest_id", "xte", "after")
CSV_TARGET_FIELDS = ("x", "y", "hdg", "sog", "valid")
CURVE_CSV_COLUMNS = ("scenario", "threshold", "rate", "detect", "delay_median", "collision_on", "near_on",
                     "collision_off", "near_off", "false_alarm", "min_rate", "variant")


# ── 공용 ─────────────────────────────────────────────────

_EXACT = 2.0 ** 53  # 이보다 작은 정수값 실수만 정수로 쓴다(JS와 같은 자릿수)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _r2(v):
    # JS Math.floor(v * 100 + 0.5) / 100과 같은 계산(반올림 방식까지 맞춘다)
    return math.floor(v * 100 + 0.5) / 100


def _dist(ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    return math.sqrt(dx * dx + dy * dy)


def _obj(v):
    return v if isinstance(v, dict) else {}


def _jsonable(v):
    """JSON.stringify와 같은 글자가 나오도록 정수값 실수는 정수로, NaN/무한대는 null로 바꾼다."""
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return int(v) if v.is_integer() and abs(v) < _EXACT else v
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return v


def dumps(obj):
    """한 줄 JSON(공백 없음, 한글 그대로). JS JSON.stringify와 같은 글자를 낸다."""
    return json.dumps(_jsonable(obj), ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _num_str(v):
    """숫자를 JS String(number)와 같은 모양으로 쓴다(6.0 → "6", 1e-05 → "0.00001")."""
    if isinstance(v, int):
        return str(v)
    if not math.isfinite(v):
        return ""
    r = repr(v)
    if v.is_integer() and abs(v) < 1e21:
        if abs(v) < _EXACT:
            return str(int(v))
        return r[:-2] if r.endswith(".0") else format(Decimal(r), "f")
    if "e" not in r:
        return r
    mant, exp = r.split("e")
    e = int(exp)
    if -7 < e < 21:
        return format(Decimal(r), "f")
    return f"{mant}e{'+' if e > 0 else '-'}{abs(e)}"


# ── v1 → v2 ──────────────────────────────────────────────

def is_v1(log):
    """스키마 표시가 없거나 프레임이 target(한 척)을 쓰면 v1로 본다."""
    if not isinstance(log, dict):
        return False
    if log.get("schema") == SCHEMA_V1:
        return True
    frames = _obj(_obj(log.get("runs")).get("off")).get("frames")
    first = frames[0] if isinstance(frames, list) and frames else None
    return log.get("schema") is None or (isinstance(first, dict) and "target" in first and "targets" not in first)


def _nearest(own, targets):
    if not (_is_num(own.get("x")) and _is_num(own.get("y"))):
        return None, None
    best, best_id = None, None
    for tg in targets:
        if not isinstance(tg, dict) or tg.get("valid") is False:
            continue
        if not (_is_num(tg.get("x")) and _is_num(tg.get("y"))):
            continue
        d = _dist(own["x"], own["y"], tg["x"], tg["y"])
        if best is None or d < best:
            best, best_id = d, tg.get("id")
    return (None, None) if best is None else (_r2(best), best_id)


def _convert_frame(f):
    """프레임 하나: target → targets, 빠진 est·avoid·colreg·m 값을 채운다(sog·valid·after는 뒤에서)."""
    if not isinstance(f, dict):
        return f
    g = {}
    for k, v in f.items():
        if k == "target" and "targets" not in f:
            if isinstance(v, dict):
                tg = {"id": v["id"] if "id" in v else "T1"}
                for kk, vv in v.items():
                    if kk != "id":
                        tg[kk] = vv
                g["targets"] = [tg]
            else:
                g["targets"] = []
        else:
            g[k] = v
    if isinstance(g.get("targets"), list):
        targets = []
        for i, tg in enumerate(g["targets"]):
            if isinstance(tg, dict):
                tg = dict(tg)
                if "id" not in tg:
                    tg["id"] = f"T{i + 1}"
            targets.append(tg)
        g["targets"] = targets
    if "est" not in g and isinstance(g.get("gps"), dict):
        g["est"] = dict(g["gps"])
    if "avoid" not in g:
        g["avoid"] = {"active": False, "targetId": None, "cmdHdg": None}
    if "colreg" not in g:
        g["colreg"] = []
    if "m" not in g or isinstance(g["m"], dict):
        m = dict(_obj(g.get("m")))
        if "range" not in m or "nearestId" not in m:
            rng, nid = _nearest(_obj(g.get("own")), g["targets"] if isinstance(g.get("targets"), list) else [])
            if "range" not in m:
                m["range"] = rng
            if "nearestId" not in m:
                m["nearestId"] = nid
        if "xte" not in m:
            m["xte"] = None
        g["m"] = m
    return g


def _fill_target_motion(frames):
    """타선의 빠진 sog는 앞뒤 프레임 위치로 계산하고, 빠진 valid는 true로 둔다."""
    pos = []
    for f in frames:
        d = {}
        if isinstance(f, dict) and isinstance(f.get("targets"), list):
            for tg in f["targets"]:
                if isinstance(tg, dict) and _is_num(tg.get("x")) and _is_num(tg.get("y")):
                    d[tg.get("id")] = (tg["x"], tg["y"])
        pos.append(d)

    def speed(i, j, tid):
        a, b = frames[i], frames[j]
        if tid not in pos[i] or tid not in pos[j] or not (_is_num(a.get("t")) and _is_num(b.get("t"))):
            return None
        dt = b["t"] - a["t"]
        if dt <= 0:
            return None
        (ax, ay), (bx, by) = pos[i][tid], pos[j][tid]
        return _r2(_dist(ax, ay, bx, by) / dt)

    n = len(frames)
    for i, f in enumerate(frames):
        if not isinstance(f, dict) or not isinstance(f.get("targets"), list):
            continue
        for tg in f["targets"]:
            if not isinstance(tg, dict):
                continue
            if "sog" not in tg:
                tid = tg.get("id")
                s = speed(i, i + 1, tid) if i + 1 < n and isinstance(frames[i + 1], dict) else None
                if s is None and i > 0 and isinstance(frames[i - 1], dict):
                    s = speed(i - 1, i, tid)
                tg["sog"] = s
            if "valid" not in tg:
                tg["valid"] = True


def summarize(frames, thresholds=None, dt=None, event_log=None):
    """프레임에서 요약값(events)을 계산한다. 로그에 요약이 없거나 스트림이 중간에 끊겼을 때 쓴다."""
    th = _obj(thresholds)
    coll = th["collision"] if _is_num(th.get("collision")) else DEFAULT_THRESHOLDS["collision"]
    step = dt if _is_num(dt) else 1
    alarm_t = collision_t = collision_id = None
    min_range = min_t = min_id = None
    max_xte = 0
    active = 0
    for f in frames:
        if not isinstance(f, dict):
            continue
        t = f.get("t")
        det, m = _obj(f.get("det")), _obj(f.get("m"))
        if alarm_t is None and det.get("alarm") is True:
            alarm_t = t
        rng = m.get("range")
        if _is_num(rng):
            if collision_t is None and rng < coll:
                collision_t, collision_id = t, m.get("nearestId")
            if min_range is None or rng < min_range:
                min_range, min_t, min_id = rng, t, m.get("nearestId")
        if _is_num(m.get("xte")):
            max_xte = max(max_xte, abs(m["xte"]))
        if _obj(f.get("avoid")).get("active") is True:
            active += 1
    violations = sum(1 for e in (event_log or []) if isinstance(e, dict) and e.get("type") == "colreg_violation")
    return {
        "alarmT": alarm_t, "exceedT": None, "collisionT": collision_t, "collisionTargetId": collision_id,
        "minRange": min_range, "minRangeT": min_t, "minRangeTargetId": min_id, "maxXte": max_xte,
        "colregViolations": violations, "avoidActiveS": _r2(active * step),
    }


def upgrade(log):
    """v1/v2 로그를 완전한 v2 로그로 만든다. 빠진 키는 채우고, 있는 값과 키 순서는 그대로 둔다.

    입력 객체는 바꾸지 않는다(하위 객체 일부는 결과와 공유한다). 같은 로그에 두 번 적용해도 결과가 같다.
    """
    if not isinstance(log, dict):
        raise ValueError("로그가 JSON 객체가 아닙니다")
    schema = log.get("schema")
    if schema not in (None, SCHEMA_V1, SCHEMA):
        raise ValueError(f"지원하지 않는 스키마입니다: {schema}")
    runs_in = log.get("runs")
    if not isinstance(runs_in, dict) or not isinstance(runs_in.get("off"), dict) or not isinstance(runs_in.get("on"), dict):
        raise ValueError("runs.off와 runs.on이 필요합니다")
    for k in RUNS:
        if not isinstance(runs_in[k].get("frames"), list):
            raise ValueError("각 실행에 frames 배열이 필요합니다")

    v1 = any(isinstance(f, dict) and "target" in f and "targets" not in f
             for k in RUNS for f in runs_in[k]["frames"])
    frames = {}
    for k in RUNS:
        frames[k] = [_convert_frame(f) for f in runs_in[k]["frames"]]
        _fill_target_motion(frames[k])

    meta = dict(log["meta"]) if isinstance(log.get("meta"), dict) else {}
    ff = [f for f in frames["off"] if isinstance(f, dict)]
    if "source" not in meta:
        meta["source"] = "file"
    if "scenarioLabel" not in meta:
        meta["scenarioLabel"] = meta["scenario"] if meta.get("scenario") is not None else "불러온 로그"
    if "dt" not in meta:
        ok = len(ff) >= 2 and _is_num(ff[0].get("t")) and _is_num(ff[1].get("t"))
        meta["dt"] = ff[1]["t"] - ff[0]["t"] if ok else 1
    if "duration" not in meta:
        meta["duration"] = ff[-1]["t"] if ff and _is_num(ff[-1].get("t")) else 0
    if "route" not in meta:
        a, b = (_obj(ff[0].get("own")), _obj(ff[-1].get("own"))) if ff else ({}, {})
        ok = all(_is_num(p.get(c)) for p in (a, b) for c in ("x", "y"))
        meta["route"] = [[a["x"], a["y"]], [b["x"], b["y"]]] if ok else []
    if "origin" not in meta:
        meta["origin"] = None
    if "targets" not in meta:
        ids = []
        for k in RUNS:
            for f in frames[k]:
                if isinstance(f, dict) and isinstance(f.get("targets"), list):
                    for tg in f["targets"]:
                        if isinstance(tg, dict) and tg.get("id") not in ids:
                            ids.append(tg.get("id"))
        meta["targets"] = [{"id": tid} for tid in ids]
    if isinstance(meta["targets"], list):
        filled = []
        for tg in meta["targets"]:
            if isinstance(tg, dict):
                tg = dict(tg)
                tid = tg.get("id")
                if not isinstance(tid, str) or (v1 and tid == "T1"):
                    name = "타선"
                else:
                    name = "타선 " + (tid[1:] if tid.startswith("T") else tid)
                for key, val in (("name", name), ("source", "synthetic"), ("mmsi", None), ("length", 40)):
                    if key not in tg:
                        tg[key] = val
            filled.append(tg)
        meta["targets"] = filled
    th = dict(meta["thresholds"]) if isinstance(meta.get("thresholds"), dict) else {}
    for key, val in DEFAULT_THRESHOLDS.items():
        if key not in th:
            th[key] = val
    meta["thresholds"] = th
    sp = dict(meta["spoof"]) if isinstance(meta.get("spoof"), dict) else {}
    for key, val in (("type", None), ("label", "로그 기준"), ("start", None)):
        if key not in sp:
            sp[key] = val
    meta["spoof"] = sp
    if "natural" not in meta:
        meta["natural"] = []
    if "avoidance" not in meta:
        meta["avoidance"] = {"enabled": False, "dSafe": None}

    runs = {}
    for k in RUNS:
        src = runs_in[k]
        event_log = list(src["eventLog"]) if isinstance(src.get("eventLog"), list) else []
        given = src.get("events")
        ev = dict(given) if isinstance(given, dict) else {}
        if any(key not in ev for key in SUMMARY_KEYS):
            calc = summarize(frames[k], meta["thresholds"], meta.get("dt"), event_log)
            for key in SUMMARY_KEYS:
                if key not in ev:
                    ev[key] = calc[key]
        coll_t = ev.get("collisionT")
        for f in frames[k]:
            if isinstance(f, dict) and "after" not in f:
                f["after"] = _is_num(coll_t) and _is_num(f.get("t")) and f["t"] > coll_t
        run = {"frames": frames[k], "events": ev, "eventLog": event_log}
        for key, val in src.items():
            if key not in run:
                run[key] = val
        runs[k] = run
    for key, val in runs_in.items():
        if key not in runs:
            runs[key] = val

    out = {"schema": SCHEMA, "meta": meta, "runs": runs}
    for key, val in log.items():
        if key not in out:
            out[key] = val
    return out


# ── 검사 ─────────────────────────────────────────────────

class _Errors:
    """같은 종류의 오류는 첫 번째 것만 적고 몇 번 나왔는지 센다."""

    def __init__(self):
        self.items = {}

    def add(self, key, msg):
        if key in self.items:
            self.items[key][1] += 1
        else:
            self.items[key] = [msg, 1]

    def result(self):
        return [m if n == 1 else f"{m} (같은 문제 {n}건)" for m, n in self.items.values()]


def _check_fields(errs, key, path, obj, fields, allow_none=False):
    if not isinstance(obj, dict):
        errs.add(key, f"{path}: 객체가 없습니다")
        return
    for c in fields:
        v = obj.get(c)
        if not (_is_num(v) or (allow_none and v is None)):
            errs.add(f"{key}.{c}", f"{path}.{c}: 숫자가 아닙니다 ({v!r})")


def _check_id(errs, key, path, v, ids, allow_none=True):
    if v is None and allow_none:
        return
    if not isinstance(v, str):
        errs.add(key, f"{path}: 타선 id가 문자열이 아닙니다 ({v!r})")
    elif ids is not None and v not in ids:
        errs.add(key, f"{path}: meta.targets에 없는 타선 id입니다 ({v})")


def _check_frame(errs, k, i, f, ids):
    p = f"runs.{k}.frames[{i}]"
    if not isinstance(f, dict):
        errs.add(f"{k}.frame", f"{p}: 프레임이 객체가 아닙니다")
        return
    if not _is_num(f.get("t")):
        errs.add(f"{k}.t", f"{p}.t: 숫자가 아닙니다 ({f.get('t')!r})")
    _check_fields(errs, f"{k}.own", f"{p}.own", f.get("own"), ("x", "y", "hdg", "sog"))
    _check_fields(errs, f"{k}.gps", f"{p}.gps", f.get("gps"), ("x", "y"))
    _check_fields(errs, f"{k}.est", f"{p}.est", f.get("est"), ("x", "y"))

    targets = f.get("targets")
    if not isinstance(targets, list):
        if "target" in f:
            errs.add(f"{k}.targets", f"{p}: targets 대신 v1 형식 target이 있습니다")
        else:
            errs.add(f"{k}.targets", f"{p}.targets: 배열이 아닙니다")
    else:
        seen = set()
        for j, tg in enumerate(targets):
            q = f"{p}.targets[{j}]"
            if not isinstance(tg, dict):
                errs.add(f"{k}.tgt", f"{q}: 객체가 아닙니다")
                continue
            _check_id(errs, f"{k}.tgt.id", f"{q}.id", tg.get("id"), ids, allow_none=False)
            if tg.get("id") in seen:
                errs.add(f"{k}.tgt.dup", f"{p}.targets: 같은 id가 두 번 있습니다 ({tg.get('id')})")
            seen.add(tg.get("id"))
            _check_fields(errs, f"{k}.tgt", q, tg, ("x", "y", "hdg", "sog"), allow_none=tg.get("valid") is False)
            if not isinstance(tg.get("valid"), bool):
                errs.add(f"{k}.tgt.valid", f"{q}.valid: true/false가 아닙니다")

    det = f.get("det")
    if not isinstance(det, dict):
        errs.add(f"{k}.det", f"{p}.det: 객체가 없습니다")
    else:
        if not _is_num(det.get("residual")):
            errs.add(f"{k}.det.residual", f"{p}.det.residual: 숫자가 아닙니다 ({det.get('residual')!r})")
        if not isinstance(det.get("alarm"), bool):
            errs.add(f"{k}.det.alarm", f"{p}.det.alarm: true/false가 아닙니다")
        if det.get("nav") not in ("gps", "dr"):
            errs.add(f"{k}.det.nav", f"{p}.det.nav: \"gps\" 또는 \"dr\"이어야 합니다 ({det.get('nav')!r})")

    m = f.get("m")
    if not isinstance(m, dict):
        errs.add(f"{k}.m", f"{p}.m: 객체가 없습니다")
    else:
        _check_fields(errs, f"{k}.m", f"{p}.m", m, ("range", "xte"), allow_none=True)
        if "nearestId" in m:
            _check_id(errs, f"{k}.m.nearestId", f"{p}.m.nearestId", m["nearestId"], ids)

    if "avoid" in f:
        av = f["avoid"]
        if not isinstance(av, dict):
            errs.add(f"{k}.avoid", f"{p}.avoid: 객체가 아닙니다")
        else:
            if not isinstance(av.get("active"), bool):
                errs.add(f"{k}.avoid.active", f"{p}.avoid.active: true/false가 아닙니다")
            _check_id(errs, f"{k}.avoid.targetId", f"{p}.avoid.targetId", av.get("targetId"), ids)
            if not (av.get("cmdHdg") is None or _is_num(av.get("cmdHdg"))):
                errs.add(f"{k}.avoid.cmdHdg", f"{p}.avoid.cmdHdg: 숫자가 아닙니다")
    if "colreg" in f:
        cr = f["colreg"]
        if not isinstance(cr, list):
            errs.add(f"{k}.colreg", f"{p}.colreg: 배열이 아닙니다")
        else:
            for j, c in enumerate(cr):
                if not isinstance(c, dict):
                    errs.add(f"{k}.colreg", f"{p}.colreg[{j}]: 객체가 아닙니다")
                    continue
                _check_id(errs, f"{k}.colreg.targetId", f"{p}.colreg[{j}].targetId", c.get("targetId"), ids, allow_none=False)
                if c.get("encounter") not in ENCOUNTERS:
                    errs.add(f"{k}.colreg.encounter", f"{p}.colreg[{j}].encounter: 알 수 없는 조우 유형입니다 ({c.get('encounter')!r})")
    if "after" in f and not isinstance(f["after"], bool):
        errs.add(f"{k}.after", f"{p}.after: true/false가 아닙니다")


def validate(log):
    """v2 로그를 검사해 문제를 한국어 문장 목록으로 돌려준다. 빈 목록이면 통과.

    v1 로그는 upgrade()로 올린 뒤 넣는다(그대로 넣으면 schema 오류가 난다).
    """
    if not isinstance(log, dict):
        return ["로그가 JSON 객체가 아닙니다"]
    errs = _Errors()
    if log.get("schema") != SCHEMA:
        errs.add("schema", f"schema: {SCHEMA}가 아닙니다 ({log.get('schema')!r}). v1 로그는 upgrade()로 올린 뒤 검사합니다")

    meta = log.get("meta")
    if not isinstance(meta, dict):
        errs.add("meta", "meta: 객체가 없습니다")
        meta = {}
    ids = None
    targets = meta.get("targets")
    if not isinstance(targets, list):
        errs.add("meta.targets", "meta.targets: 배열이 아닙니다")
    else:
        ids = set()
        for i, tg in enumerate(targets):
            tid = tg.get("id") if isinstance(tg, dict) else None
            if not isinstance(tid, str):
                errs.add("meta.targets.id", f"meta.targets[{i}].id: 문자열이 아닙니다")
            elif tid in ids:
                errs.add("meta.targets.dup", f"meta.targets: 같은 id가 두 번 있습니다 ({tid})")
            else:
                ids.add(tid)
    if not (_is_num(meta.get("dt")) and meta["dt"] > 0):
        errs.add("meta.dt", f"meta.dt: 0보다 큰 숫자여야 합니다 ({meta.get('dt')!r})")
    if not (_is_num(meta.get("duration")) and meta["duration"] >= 0):
        errs.add("meta.duration", f"meta.duration: 0 이상의 숫자여야 합니다 ({meta.get('duration')!r})")
    _check_fields(errs, "meta.thresholds", "meta.thresholds", meta.get("thresholds"), tuple(DEFAULT_THRESHOLDS))
    if "source" in meta and meta["source"] not in SOURCES:
        errs.add("meta.source", f"meta.source: python, file, live 중 하나여야 합니다 ({meta['source']!r})")
    route = meta.get("route")
    if route is not None and not (isinstance(route, list) and all(
            isinstance(pt, list) and len(pt) == 2 and all(_is_num(c) for c in pt) for pt in route)):
        errs.add("meta.route", "meta.route: [[x, y], ...] 모양이 아닙니다")
    origin = meta.get("origin")
    if origin is not None:
        _check_fields(errs, "meta.origin", "meta.origin", origin, ("lat", "lon"))

    runs = log.get("runs")
    if not isinstance(runs, dict):
        errs.add("runs", "runs: 객체가 없습니다")
        return errs.result()
    frames = {}
    for k in RUNS:
        run = runs.get(k)
        if not isinstance(run, dict):
            errs.add(f"runs.{k}", f"runs.{k}: 실행이 없습니다")
            continue
        fr = run.get("frames")
        if not isinstance(fr, list):
            errs.add(f"runs.{k}.frames", f"runs.{k}.frames: 배열이 아닙니다")
        elif not fr:
            errs.add(f"runs.{k}.frames", f"runs.{k}.frames: 비어 있습니다")
        else:
            frames[k] = fr
            prev = None
            for i, f in enumerate(fr):
                _check_frame(errs, k, i, f, ids)
                t = f.get("t") if isinstance(f, dict) else None
                if _is_num(t):
                    if prev is not None and t <= prev:
                        errs.add(f"{k}.t.order", f"runs.{k}.frames[{i}].t: 시간이 늘지 않습니다 ({prev} → {t})")
                    prev = t

        ev = run.get("events")
        if not isinstance(ev, dict):
            errs.add(f"runs.{k}.events", f"runs.{k}.events: 요약 객체가 없습니다")
        else:
            for key in SUMMARY_KEYS:
                if key not in ev:
                    continue
                if key.endswith("TargetId"):
                    _check_id(errs, f"{k}.events.{key}", f"runs.{k}.events.{key}", ev[key], ids)
                elif not (ev[key] is None or _is_num(ev[key])):
                    errs.add(f"{k}.events.{key}", f"runs.{k}.events.{key}: 숫자나 null이 아닙니다 ({ev[key]!r})")

        el = run.get("eventLog")
        if not isinstance(el, list):
            errs.add(f"runs.{k}.eventLog", f"runs.{k}.eventLog: 배열이 아닙니다")
        else:
            prev = None
            for i, e in enumerate(el):
                q = f"runs.{k}.eventLog[{i}]"
                if not isinstance(e, dict):
                    errs.add(f"{k}.ev", f"{q}: 객체가 아닙니다")
                    continue
                if not _is_num(e.get("t")):
                    errs.add(f"{k}.ev.t", f"{q}.t: 숫자가 아닙니다 ({e.get('t')!r})")
                elif prev is not None and e["t"] < prev:
                    errs.add(f"{k}.ev.order", f"{q}.t: 시간순이 아닙니다 ({prev} → {e['t']})")
                else:
                    prev = e["t"]
                if not (isinstance(e.get("type"), str) and e["type"]):
                    errs.add(f"{k}.ev.type", f"{q}.type: 문자열이 아닙니다")
                if "targetId" in e:
                    _check_id(errs, f"{k}.ev.targetId", f"{q}.targetId", e["targetId"], ids)

    if "off" in frames and "on" in frames:
        a, b = frames["off"], frames["on"]
        if len(a) != len(b):
            errs.add("runs.count", f"runs: 실행별 프레임 수가 다릅니다 (off {len(a)}개, on {len(b)}개)")
        for i, (fa, fb) in enumerate(zip(a, b)):
            ta = fa.get("t") if isinstance(fa, dict) else None
            tb = fb.get("t") if isinstance(fb, dict) else None
            if ta != tb:
                errs.add("runs.t", f"runs: {i}번째 프레임의 t가 실행마다 다릅니다 (off {ta}, on {tb})")
                break
    return errs.result()


# ── NDJSON / WebSocket 메시지 ────────────────────────────

def _event_t(e):
    return e["t"] if isinstance(e, dict) and _is_num(e.get("t")) else -math.inf


def iter_messages(log):
    """로그를 §3 메시지로 푼다: meta, (step, 그 시각까지의 event…)…, end. hello는 서버가 따로 보낸다."""
    log = upgrade(log)
    runs = log["runs"]
    yield {"type": "meta", "schema": SCHEMA, "meta": log["meta"]}
    off, on = runs["off"]["frames"], runs["on"]["frames"]
    ptr = {k: 0 for k in RUNS}

    def flush(limit):
        for k in RUNS:
            el = runs[k]["eventLog"]
            while ptr[k] < len(el) and _event_t(el[ptr[k]]) <= limit:
                yield {"type": "event", "run": k, "event": el[ptr[k]]}
                ptr[k] += 1

    for i in range(max(len(off), len(on))):
        fo = off[i] if i < len(off) else None
        fn = on[i] if i < len(on) else None
        t = _obj(fo if fo is not None else fn).get("t")
        msg = {"type": "step", "t": t}
        if fo is not None:
            msg["off"] = fo
        if fn is not None:
            msg["on"] = fn
        yield msg
        yield from flush(t if _is_num(t) else -math.inf)
    yield from flush(math.inf)
    yield {"type": "end", "runs": {k: {"events": runs[k]["events"]} for k in RUNS}}


class LogBuilder:
    """메시지를 하나씩 받아 v2 로그를 키운다(src/logfmt.js LogBuilder와 같은 동작).

    end 없이 끊긴 스트림이면 요약값을 받은 프레임에서 계산한다. 새 meta가 오면 처음부터 다시 쌓는다.
    """

    def __init__(self):
        self.hello = None
        self.error = None
        self._reset()

    def _reset(self):
        self._schema = None
        self._meta = None
        self._frames = {k: [] for k in RUNS}
        self._event_log = {k: [] for k in RUNS}
        self._summary = {}
        self._done = False
        self._cache = None

    def push(self, msg):
        if not isinstance(msg, dict):
            return
        typ = msg.get("type")
        if typ == "hello":
            self.hello = msg
        elif typ == "meta":
            self._reset()
            self._schema = msg.get("schema")
            self._meta = dict(msg["meta"]) if isinstance(msg.get("meta"), dict) else {}
        elif typ == "step" and self._meta is not None:
            for k in RUNS:
                if isinstance(msg.get(k), dict):
                    self._frames[k].append(msg[k])
        elif typ == "event" and self._meta is not None:
            if msg.get("run") in RUNS and isinstance(msg.get("event"), dict):
                self._event_log[msg["run"]].append(msg["event"])
        elif typ == "end" and self._meta is not None:
            runs = _obj(msg.get("runs"))
            for k in RUNS:
                ev = _obj(runs.get(k)).get("events")
                if isinstance(ev, dict):
                    self._summary[k] = ev
            self._done = True
        elif typ == "error":
            self.error = msg.get("message")
        else:
            return
        self._cache = None

    @property
    def done(self):
        return self._done

    @property
    def log(self):
        if self._meta is None:
            return None
        if self._cache is None:
            runs = {}
            for k in RUNS:
                runs[k] = {"frames": self._frames[k], "eventLog": self._event_log[k]}
                if k in self._summary:
                    runs[k]["events"] = self._summary[k]
            self._cache = upgrade({"schema": self._schema, "meta": self._meta, "runs": runs})
        return self._cache


def to_ndjson(log):
    return "".join(dumps(m) + "\n" for m in iter_messages(log))


def read_ndjson(text):
    """NDJSON 텍스트를 v2 로그로 읽는다. end 없이 끊긴 스트림, 끝이 잘린 마지막 줄,
    한 줄짜리 로그 JSON(v1/v2)도 받는다."""
    lines = text.lstrip("﻿").split("\n")
    nonblank = [i for i, s in enumerate(lines) if s.strip()]
    last = nonblank[-1] if nonblank else -1
    b = LogBuilder()
    for i in nonblank:
        try:
            msg = json.loads(lines[i])
        except ValueError as e:
            if i == last:
                break  # 쓰는 중에 잘린 마지막 줄
            raise ValueError(f"{i + 1}번째 줄이 JSON이 아닙니다: {e}") from None
        if isinstance(msg, dict) and "type" not in msg and "runs" in msg:
            return upgrade(msg)
        b.push(msg)
    if b.log is None:
        raise ValueError("meta 메시지가 없습니다" + (f" (서버 오류: {b.error})" if b.error else ""))
    return b.log


# ── CSV ──────────────────────────────────────────────────

def _csv_cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return _num_str(v)
    s = v if isinstance(v, str) else dumps(v)
    if any(c in s for c in ',"\n\r'):
        return '"' + s.replace('"', '""') + '"'
    return s


def _csv_line(cells):
    return ",".join(_csv_cell(c) for c in cells)


def _csv_target_ids(log):
    ids = [tg["id"] for tg in log["meta"]["targets"] if isinstance(tg, dict) and isinstance(tg.get("id"), str)]
    for k in RUNS:
        for f in log["runs"][k]["frames"]:
            if isinstance(f, dict) and isinstance(f.get("targets"), list):
                for tg in f["targets"]:
                    if isinstance(tg, dict) and isinstance(tg.get("id"), str) and tg["id"] not in ids:
                        ids.append(tg["id"])
    return ids


def to_csv(log, run="both"):
    """프레임당 한 줄. run은 "off", "on", "both"(off 다음 on). 참/거짓은 1/0, 값이 없으면 빈 칸."""
    if run not in RUNS + ("both",):
        raise ValueError(f"run은 off, on, both 중 하나여야 합니다 ({run})")
    log = upgrade(log)
    ids = _csv_target_ids(log)
    header = list(CSV_COLUMNS) + [f"tgt_{tid}_{c}" for tid in ids for c in CSV_TARGET_FIELDS]
    lines = [_csv_line(header)]
    for k in (RUNS if run == "both" else (run,)):
        for f in log["runs"][k]["frames"]:
            if not isinstance(f, dict):
                continue
            own, gps, est = _obj(f.get("own")), _obj(f.get("gps")), _obj(f.get("est"))
            det, av, m = _obj(f.get("det")), _obj(f.get("avoid")), _obj(f.get("m"))
            row = [k, f.get("t"), own.get("x"), own.get("y"), own.get("hdg"), own.get("sog"),
                   gps.get("x"), gps.get("y"), est.get("x"), est.get("y"),
                   det.get("residual"), det.get("alarm"), det.get("nav"), av.get("active"), av.get("targetId"),
                   m.get("range"), m.get("nearestId"), m.get("xte"), f.get("after")]
            by_id = {}
            for tg in f.get("targets") if isinstance(f.get("targets"), list) else []:
                if isinstance(tg, dict):
                    by_id[tg.get("id")] = tg
            for tid in ids:
                tg = by_id.get(tid)
                row += [tg.get(c) for c in CSV_TARGET_FIELDS] if tg else [None, None, None, None, False]
            lines.append(_csv_line(row))
    return "\n".join(lines) + "\n"


def is_curve(obj):
    return isinstance(obj, dict) and "runs" not in obj and "detect" in obj and isinstance(obj.get("meta"), dict)


def curve_to_csv(curve):
    """탐지 한계 곡선(sweep 결과)을 계열(탐지기 변형 또는 임계값)×속도마다 한 줄인 표로 쓴다."""
    meta = _obj(curve.get("meta"))
    rates = meta.get("rates") or []
    # 계열: 새 곡선은 탐지기 변형(variants), 예전 곡선은 임계값(thresholds)
    if isinstance(meta.get("variants"), list):
        series = [(_obj(v).get("id"), _obj(v).get("threshold")) for v in meta["variants"]]
    else:
        series = [(None, th) for th in (meta.get("thresholds") or [])]

    def at(key, *idx):
        v = curve.get(key)
        for i in idx:
            if not isinstance(v, list) or i >= len(v):
                return None
            v = v[i]
        return v

    lines = [_csv_line(CURVE_CSV_COLUMNS)]
    for j, (variant, th) in enumerate(series):
        for i, rate in enumerate(rates):
            lines.append(_csv_line([
                meta.get("scenario"), th, rate, at("detect", j, i), at("delayMedian", j, i),
                at("collisionOn", j, i), at("nearOn", j, i), at("collisionOff", i), at("nearOff", i),
                at("falseAlarm", j), at("minRate", j), variant,
            ]))
    return "\n".join(lines) + "\n"


# ── 파일 ─────────────────────────────────────────────────

def parse(text):
    """JSON 또는 NDJSON 텍스트를 읽는다. 로그는 v2로 올려서, 탐지 한계 곡선은 그대로 돌려준다."""
    text = text.lstrip("﻿")
    try:
        obj = json.loads(text)
    except ValueError:
        return read_ndjson(text)
    if isinstance(obj, dict) and "type" in obj:
        return read_ndjson(text)
    if is_curve(obj):
        return obj
    return upgrade(obj)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return parse(fh.read())


def _write(text, path):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def to_json(log):
    return dumps(upgrade(log))


def write_json(log, path):
    _write(to_json(log), path)


def write_ndjson(log, path):
    _write(to_ndjson(log), path)


def write_csv(log, path, run="both"):
    _write(to_csv(log, run), path)


# ── 실시간 흉내 ─────────────────────────────────────────

def play(log, path, pace=8.0, sleep=None):
    """로그를 외부 시뮬레이터처럼 NDJSON 파일에 한 줄씩 덧붙여 쓴다(serve --follow 시험·시연용).

    파일은 처음에 비운다(따라가던 서버는 처음부터 다시 보낸다). pace는 실제 1초에 쓸 시뮬레이션 초, 0이면 한 번에.
    """
    import time

    sleep = sleep or time.sleep
    t0 = wall0 = None
    with open(path, "w", encoding="utf-8") as fh:
        for msg in iter_messages(upgrade(log)):
            t = msg.get("t") if msg.get("type") == "step" else None
            if pace > 0 and isinstance(t, (int, float)):
                if t0 is None:
                    t0, wall0 = t, time.monotonic()
                delay = wall0 + (t - t0) / pace - time.monotonic()
                if delay > 0:
                    sleep(delay)
            fh.write(dumps(msg) + "\n")
            fh.flush()


# ── 명령줄 ───────────────────────────────────────────────

def main(argv=None, prog="python -m spoofguard log"):
    ap = argparse.ArgumentParser(prog=prog, description="SpoofGuard 로그 변환·검사 (v1 로그는 v2로 올려서 다룬다)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    cv = sub.add_parser("convert", help="로그를 json, ndjson, csv로 바꾼다")
    cv.add_argument("input", help="로그 파일(.json 또는 .ndjson, -는 표준 입력)")
    cv.add_argument("--to", choices=("json", "ndjson", "csv"), required=True)
    cv.add_argument("--run", choices=("off", "on", "both"), default="both", help="CSV로 낼 실행(기본: 둘 다)")
    cv.add_argument("-o", "--out", help="출력 파일(없으면 표준 출력)")
    va = sub.add_parser("validate", help="로그가 스키마 v2를 따르는지 검사한다")
    va.add_argument("input", help="로그 파일(.json 또는 .ndjson, -는 표준 입력)")
    pl = sub.add_parser("play", help="로그를 실시간처럼 NDJSON 파일에 한 줄씩 덧붙여 쓴다(serve --follow 시험·시연용)")
    pl.add_argument("input", help="로그 파일(.json 또는 .ndjson, -는 표준 입력)")
    pl.add_argument("-o", "--out", required=True, help="덧붙여 쓸 NDJSON 파일(처음에 비운다)")
    pl.add_argument("--pace", type=float, default=8.0, help="실제 1초에 쓸 시뮬레이션 초(기본 8, 0이면 한 번에)")
    a = ap.parse_args(argv)

    try:
        if a.input == "-":
            text = sys.stdin.read()
        else:
            with open(a.input, encoding="utf-8") as fh:
                text = fh.read()
    except OSError as e:
        print(f"{a.input}: 읽지 못했습니다. {e}", file=sys.stderr)
        return 2
    text = text.lstrip("\ufeff")
    try:
        raw = json.loads(text)
    except ValueError:
        raw = None

    if a.cmd == "play":
        try:
            obj = parse(text)
        except ValueError as e:
            print(f"{a.input}: 읽지 못했습니다. {e}", file=sys.stderr)
            return 2
        if is_curve(obj):
            print("탐지 한계 곡선은 재생할 수 없습니다. 리플레이 로그를 넣어 주세요", file=sys.stderr)
            return 2
        if a.pace < 0:
            print("--pace는 0 이상이어야 합니다", file=sys.stderr)
            return 2
        try:
            play(obj, a.out, a.pace)
        except KeyboardInterrupt:
            print("쓰기를 멈췄습니다", file=sys.stderr)
        return 0

    if a.cmd == "validate" and isinstance(raw, dict) and "runs" in raw and not is_v1(raw):
        # v2 JSON은 채우기 전 모양 그대로 검사한다
        errors, log = validate(raw), raw
    else:
        try:
            obj = parse(text)
        except ValueError as e:
            print(f"{a.input}: 읽지 못했습니다. {e}", file=sys.stderr)
            return 2
        if a.cmd == "convert":
            if is_curve(obj):
                if a.to == "ndjson":
                    print("탐지 한계 곡선은 json이나 csv로만 바꿀 수 있습니다", file=sys.stderr)
                    return 2
                out = curve_to_csv(obj) if a.to == "csv" else dumps(obj)
            elif a.to == "csv":
                out = to_csv(obj, a.run)
            else:
                out = to_ndjson(obj) if a.to == "ndjson" else to_json(obj)
            if a.out:
                _write(out, a.out)
            else:
                sys.stdout.write(out)
            return 0
        if is_curve(obj):
            print("탐지 한계 곡선 파일입니다. validate는 리플레이 로그만 검사합니다", file=sys.stderr)
            return 2
        if isinstance(raw, dict) and is_v1(raw):
            print("v1 로그입니다. v2로 올린 결과를 검사합니다.")
        errors, log = validate(obj), obj

    if errors:
        for e in errors:
            print(f"- {e}")
        print(f"검사 실패: 문제 {len(errors)}가지")
        return 1
    runs = log["runs"]
    print(f"검사 통과: 실행별 프레임 {len(runs['off']['frames'])}개 · 타선 {len(log['meta']['targets'])}척 · "
          f"이벤트 off {len(runs['off']['eventLog'])}개 / on {len(runs['on']['eventLog'])}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
