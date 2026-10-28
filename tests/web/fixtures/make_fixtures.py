"""웹 뷰어 시험용 로그 만들기 (표준 라이브러리만 사용).

    python3 tests/web/fixtures/make_fixtures.py

- v1-headon.json : v1 시뮬레이터가 만든 data/replay/headon-drift.json 복사본 (v1, 타선 1척).
                   이미 있으면 그대로 둔다. data/가 v2로 바뀐 뒤 새로 만들면 v2 로그를 v1 모양으로 줄여 쓴다.
- v2-multi.json  : 손으로 짠 작은 v2 로그. 81프레임(dt 2 s), 타선 3척(합성 1 + AIS 2, AIS 한 척은 앞뒤가 비어 있음),
                   회피 사건, COLREG 위반 1건(OFF), 충돌과 충돌 후 표류 프레임(OFF)
- invalid.json   : runs.on이 빠진 로그 (검증 오류 문구 확인용)

시뮬레이터(python/spoofguard)와는 별개의 단순 운동 모델이다. 값의 정밀도가 아니라 화면 경로를 시험하려는 자료다.
"""
import json
import math
import random
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

DT = 2.0
N = 80
SPEED = 6.0
ROUTE = [[0.0, -600.0], [0.0, 700.0]]
SPOOF_START, SPOOF_RATE = 20.0, 3.0
RESIDUAL_TH, HOLD = 35.0, 3
COLLISION, DANGER, D_SAFE = 50.0, 200.0, 300.0
T_TRIGGER, COOLDOWN = 50.0, 40.0  # 회피 시작: CPA < D_SAFE 이고 TCPA < T_TRIGGER. 끝난 뒤 같은 타선은 COOLDOWN 동안 다시 안 봄
TAU_STOP = 15.0
CURRENT = (0.25, -0.12)  # 조류 m/s (동, 북)

TARGETS = [
    {"id": "T1", "name": "타선 1", "source": "synthetic", "mmsi": None, "length": 40,
     "start": (-150.0, 610.0), "hdg": 180.0, "speed": 5.0, "valid": (0, 999)},
    {"id": "T2", "name": "HANBADA", "source": "ais", "mmsi": "440123456", "length": 62,
     "start": (1300.0, 380.0), "hdg": 270.0, "speed": 4.0, "valid": (0, 999)},
    {"id": "T3", "name": "SEOHAE 3", "source": "ais", "mmsi": "440987654", "length": 28,
     "start": (-760.0, -260.0), "hdg": 62.0, "speed": 3.2, "valid": (20.0, 140.0)},
]


def wrap180(d):
    return (d + 180.0) % 360.0 - 180.0


def bearing(ax, ay, bx, by):
    return math.degrees(math.atan2(bx - ax, by - ay)) % 360.0


def vel(hdg, sog):
    h = math.radians(hdg)
    return math.sin(h) * sog, math.cos(h) * sog


def classify(own, tg):
    rng = math.hypot(tg["x"] - own["x"], tg["y"] - own["y"])
    if rng > 2000:
        return "none"
    rel = (bearing(own["x"], own["y"], tg["x"], tg["y"]) - own["hdg"]) % 360.0
    back = (bearing(tg["x"], tg["y"], own["x"], own["y"]) - tg["hdg"]) % 360.0
    dh = abs(wrap180(tg["hdg"] - own["hdg"]))
    if dh > 160 and (rel < 15 or rel > 345):
        return "headon"
    if 112.5 < back < 247.5 and dh < 67.5:
        return "overtaking"
    if 112.5 < rel < 247.5 and dh < 67.5:
        return "overtaken"
    return "crossing_giveway" if rel < 112.5 else "crossing_standon"


def cpa(px, py, vx, vy, tx, ty, ux, uy):
    rx, ry, wx, wy = tx - px, ty - py, ux - vx, uy - vy
    w2 = wx * wx + wy * wy
    tc = 0.0 if w2 < 1e-9 else -(rx * wx + ry * wy) / w2
    return math.hypot(rx + wx * tc, ry + wy * tc), tc


def part(rel):
    b = rel % 360.0
    if b < 30 or b > 330:
        return "선수"
    if b <= 150:
        return "우현"
    if b < 210:
        return "선미"
    return "좌현"


def target_tracks():
    tracks = []
    for tg in TARGETS:
        vx, vy = vel(tg["hdg"], tg["speed"])
        tracks.append([{
            "x": tg["start"][0] + vx * i * DT, "y": tg["start"][1] + vy * i * DT,
            "hdg": tg["hdg"], "sog": tg["speed"],
            "valid": tg["valid"][0] <= i * DT <= tg["valid"][1],
        } for i in range(N + 1)])
    return tracks


def run(detector_on, seed):
    rnd = random.Random(seed)
    tracks = target_tracks()
    x, y, hdg, sog = 0.0, ROUTE[0][1], 0.0, SPEED
    est_x, est_y = x, y
    over, alarm_t = 0, None
    avoid_target, collided, col = None, None, None
    frames, events = [], [{"t": SPOOF_START, "type": "spoof_start"}]
    violated = False
    released = {}
    for i in range(N + 1):
        t = i * DT
        spoof = SPOOF_RATE * (t - SPOOF_START) if t >= SPOOF_START else 0.0
        gx, gy = x + spoof + rnd.gauss(0, 2.5), y + rnd.gauss(0, 2.5)
        residual = math.hypot(gx - est_x, gy - est_y)
        over = over + 1 if residual > RESIDUAL_TH else 0
        if detector_on and alarm_t is None and over >= HOLD:
            alarm_t = t
            events.append({"t": t, "type": "alarm"})
        nav_dr = alarm_t is not None
        nx, ny = (est_x, est_y) if nav_dr else (gx, gy)

        # 충돌한 타선은 아래(다음 스텝 계산)에서 감속·표류 위치로 덮어쓴다
        tg_now = [{"id": tg["id"], **tracks[k][i]} for k, tg in enumerate(TARGETS)]

        # 회피 판단: 자선이 믿는 위치(nx, ny)로 CPA를 본다. 위조되면 판단도 틀린다.
        active, cmd = False, None
        if col is None:
            ovx, ovy = vel(hdg, sog)
            seen = {}
            for tg in tg_now:
                if tg["valid"]:
                    seen[tg["id"]] = cpa(nx, ny, ovx, ovy, tg["x"], tg["y"], *vel(tg["hdg"], tg["sog"]))
            if avoid_target is not None:
                d, tc = seen.get(avoid_target, (1e9, -1))
                if tc <= 0 or d > 1.2 * D_SAFE:
                    events.append({"t": t, "type": "avoid_end", "targetId": avoid_target})
                    released[avoid_target] = t
                    avoid_target = None
            if avoid_target is None:
                cands = [(tc, tid) for tid, (d, tc) in seen.items()
                         if d < D_SAFE and 0 < tc < T_TRIGGER and t - released.get(tid, -1e9) > COOLDOWN]
                if cands:
                    avoid_target = min(cands)[1]
                    tg = next(g for g in tg_now if g["id"] == avoid_target)
                    events.append({"t": t, "type": "avoid_start", "targetId": avoid_target,
                                   "encounter": classify({"x": x, "y": y, "hdg": hdg}, tg), "cmdHdg": 32.0})
            if avoid_target is not None:
                active, cmd = True, 32.0

        own = {"x": x, "y": y, "hdg": hdg % 360.0}
        colreg = [{"targetId": tg["id"], "encounter": classify(own, tg) if tg["valid"] else "none"} for tg in tg_now]
        valid = [(math.hypot(tg["x"] - x, tg["y"] - y), tg["id"]) for tg in tg_now if tg["valid"]]
        rng, near = min(valid)
        frames.append({
            "t": t,
            "own": {"x": round(x, 2), "y": round(y, 2), "hdg": round(hdg % 360.0, 2), "sog": round(sog, 2)},
            "gps": {"x": round(gx, 2), "y": round(gy, 2)},
            "est": {"x": round(est_x, 2), "y": round(est_y, 2)},
            "targets": [{"id": tg["id"], "x": round(tg["x"], 2) if tg["valid"] else None,
                         "y": round(tg["y"], 2) if tg["valid"] else None, "hdg": round(tg["hdg"], 1),
                         "sog": round(tg["sog"], 2), "valid": tg["valid"]} for tg in tg_now],
            "det": {"residual": round(residual, 2), "alarm": nav_dr, "nav": "dr" if nav_dr else "gps"},
            "avoid": {"active": active, "targetId": avoid_target if active else None,
                      "cmdHdg": cmd if active else round(hdg % 360.0, 1)},
            "colreg": colreg,
            "m": {"range": round(rng, 2), "nearestId": near, "xte": round(x, 2)},
            "after": col is not None and t > col["t"],
        })

        # COLREG 위반(단순): 정면 조우 중 좌현으로 크게 변침
        t1 = next(c for c in colreg if c["targetId"] == "T1")
        g1 = tg_now[0]
        r1 = math.hypot(g1["x"] - x, g1["y"] - y)
        if not violated and t1["encounter"] == "headon" and r1 < 700 and wrap180(hdg) < -8 and col is None:
            violated = True
            events.append({"t": t, "type": "colreg_violation", "targetId": "T1", "rule": "14",
                           "detail": "정면 조우에서 좌현 쪽으로 변침함"})

        # 충돌
        if col is None and rng < COLLISION:
            tg = next(g for g in tg_now if g["id"] == near)
            ovx, ovy = vel(hdg, sog)
            tvx, tvy = vel(tg["hdg"], tg["sog"])
            dh = abs(wrap180(hdg - tg["hdg"]))
            col = {"t": t, "type": "collision", "targetId": near,
                   "x": round((x + tg["x"]) / 2, 1), "y": round((y + tg["y"]) / 2, 1),
                   "relSpeed": round(math.hypot(ovx - tvx, ovy - tvy), 2), "impactAngle": round(dh, 1),
                   "ownPart": part(bearing(x, y, tg["x"], tg["y"]) - hdg),
                   "targetPart": part(bearing(tg["x"], tg["y"], x, y) - tg["hdg"])}
            events.append(col)
            if avoid_target:
                events.append({"t": t, "type": "avoid_end", "targetId": avoid_target})
                avoid_target = None
            collided = near

        # 다음 스텝: 침로 결정 → 이동
        if col is None:
            want = cmd if active else math.degrees(math.atan2(-nx, 260.0))
            hdg += max(-4.0 * DT, min(4.0 * DT, wrap180(want - hdg)))
            vx, vy = vel(hdg, sog)
            x += (vx + CURRENT[0] * 0.4) * DT
            y += (vy + CURRENT[1] * 0.4) * DT
            est_x += vx * DT
            est_y += vy * DT
            if not nav_dr and over == 0:
                est_x, est_y = est_x + 0.05 * (gx - est_x), est_y + 0.05 * (gy - est_y)
        else:
            sog *= math.exp(-DT / TAU_STOP)
            hdg += 1.5 * DT
            vx, vy = vel(hdg, sog)
            x += (vx + CURRENT[0]) * DT
            y += (vy + CURRENT[1]) * DT
            est_x, est_y = est_x + vx * DT, est_y + vy * DT
            k = next(j for j, g in enumerate(TARGETS) if g["id"] == collided)
            if i + 1 <= N:
                p = tracks[k][i]
                tsog = p["sog"] * math.exp(-DT / TAU_STOP)
                tvx, tvy = vel(p["hdg"] - 1.0 * DT, tsog)
                tracks[k][i + 1] = {"x": p["x"] + (tvx + CURRENT[0]) * DT, "y": p["y"] + (tvy + CURRENT[1]) * DT,
                                    "hdg": p["hdg"] - 1.0 * DT, "sog": tsog, "valid": True}
    events.sort(key=lambda e: e["t"])
    return frames, events


def summary(frames, events):
    alarm = next((f["t"] for f in frames if f["det"]["alarm"]), None)
    over, exceed = 0, None
    for f in frames:
        over = over + 1 if f["det"]["residual"] > RESIDUAL_TH else 0
        if exceed is None and over >= HOLD:
            exceed = f["t"]
    pre = [f for f in frames if not f["after"]]
    mn = min(pre, key=lambda f: f["m"]["range"])
    col = next((e for e in events if e["type"] == "collision"), None)
    viol = [e for e in events if e["type"] == "colreg_violation"]
    return {
        "alarmT": alarm, "exceedT": exceed,
        "collisionT": col["t"] if col else None, "collisionTargetId": col["targetId"] if col else None,
        "minRange": mn["m"]["range"], "minRangeT": mn["t"], "minRangeTargetId": mn["m"]["nearestId"],
        "maxXte": round(max(abs(f["m"]["xte"]) for f in pre), 2),
        "colregViolations": len(viol),
        "avoidActiveS": sum(DT for f in frames if f["avoid"]["active"]),
    }


def to_v1(log):
    """v2 로그를 v1 모양(frame.target 하나, v1 요약 키)으로 줄인다."""
    meta = {k: v for k, v in log["meta"].items() if k not in ("targets", "avoidance", "origin")}
    keys = ("alarmT", "exceedT", "collisionT", "minRange", "minRangeT", "maxXte")
    runs = {}
    for key, run in log["runs"].items():
        frames = []
        for f in run["frames"]:
            tg = f["targets"][0]
            frames.append({"t": f["t"], "own": f["own"], "gps": f["gps"], "est": f.get("est", f["gps"]),
                           "target": {"x": tg["x"], "y": tg["y"], "hdg": tg["hdg"]}, "det": f["det"],
                           "m": {"range": f["m"]["range"], "xte": f["m"]["xte"]}})
        runs[key] = {"frames": frames, "events": {k: run["events"].get(k) for k in keys}}
    return {"meta": meta, "runs": runs}


def write_v1():
    dst = HERE / "v1-headon.json"
    if dst.exists():
        return
    src = ROOT / "data" / "replay" / "headon-drift.json"
    log = json.loads(src.read_text())
    if log.get("schema") == "spoofguard.log/2":
        dst.write_text(json.dumps(to_v1(log), ensure_ascii=False, separators=(",", ":")) + "\n")
    else:
        shutil.copyfile(src, dst)


def main():
    write_v1()

    runs = {}
    for key, on in (("off", False), ("on", True)):
        frames, events = run(on, seed=7)
        runs[key] = {"frames": frames, "events": summary(frames, events), "eventLog": events}
    log = {
        "schema": "spoofguard.log/2",
        "meta": {
            "source": "python", "scenario": "multi", "scenarioLabel": "다중 선박 (시험용)",
            "rule": "COLREG 제13~17조", "seed": 7, "dt": DT, "duration": N * DT, "route": ROUTE,
            "origin": {"lat": 35.08, "lon": 129.08},
            "targets": [{k: tg[k] for k in ("id", "name", "source", "mmsi", "length")} for tg in TARGETS],
            "thresholds": {"collision": COLLISION, "danger": DANGER, "residual": RESIDUAL_TH},
            "detector": {"gain": 0.02, "holdSteps": HOLD},
            "avoidance": {"enabled": True, "dSafe": D_SAFE},
            "spoof": {"type": "drift", "label": "서서히 틀기", "rate": SPOOF_RATE, "start": SPOOF_START},
            "natural": [{"t0": 4.0, "t1": 16.0, "label": "조류 변화"}],
        },
        "runs": runs,
    }
    (HERE / "v2-multi.json").write_text(json.dumps(log, ensure_ascii=False, indent=None, separators=(",", ":")) + "\n")

    invalid = {
        "schema": "spoofguard.log/2",
        "meta": {"scenario": "headon", "dt": 1, "duration": 2},
        "runs": {"off": {"frames": [
            {"t": 0, "own": {"x": 0, "y": 0, "hdg": 0}, "gps": {"x": 0, "y": 0}, "targets": []},
            {"t": 1, "own": {"x": 0, "y": 6, "hdg": 0}, "gps": {"x": 0, "y": 6}, "targets": []},
        ]}},
    }
    (HERE / "invalid.json").write_text(json.dumps(invalid, ensure_ascii=False, indent=2) + "\n")

    for key in ("off", "on"):
        ev = runs[key]["events"]
        print(key, json.dumps(ev, ensure_ascii=False))
        print("  ", [(e["t"], e["type"], e.get("targetId")) for e in runs[key]["eventLog"]])


if __name__ == "__main__":
    main()
