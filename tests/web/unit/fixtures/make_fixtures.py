"""logio.py ↔ logfmt.js 일치 검사용 고정 데이터를 만든다.

    .venv/bin/python tests/web/unit/fixtures/make_fixtures.py          # 다시 쓴다
    .venv/bin/python tests/web/unit/fixtures/make_fixtures.py --check  # 지금 파일과 다르면 1로 끝난다

입력 로그(*.json)는 여기서 직접 만들고(시뮬레이터 변경과 무관), 기대 출력(*.v2.json, *.ndjson, *.csv)은 logio.py로 만든다.
node 테스트(logfmt.test.mjs)는 같은 입력에서 logfmt.js가 같은 글자를 내는지 본다.
"""
from __future__ import annotations

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "python"))

from spoofguard import logio  # noqa: E402

LOGS = ("v1-small", "v2-multi", "edge")


def _r(v):
    return round(v, 2)


def v1_small():
    """v1 모양(frame.target). off에는 요약이 있고 on에는 없다(프레임에서 계산)."""
    def run(detector):
        frames = []
        stopped = None
        ox, oy, tx, ty = 0.0, -100.0, 10.0, 60.0
        for i in range(25):
            t = float(i)
            off = max(0.0, (t - 5.0) * 1.5)
            alarm = detector and t >= 12
            rng = math.hypot(tx - ox, ty - oy)
            frames.append({
                "t": t,
                "own": {"x": _r(ox), "y": _r(oy), "hdg": 0.0 if not alarm else 3.5, "sog": 0.0 if stopped else 6.0},
                "gps": {"x": _r(ox + off), "y": _r(oy + 0.4)},
                "est": {"x": _r(ox + off * 0.3), "y": _r(oy)},
                "target": {"x": _r(tx), "y": _r(ty), "hdg": 180.0},
                "det": {"residual": _r(off * 0.8), "alarm": alarm, "nav": "dr" if alarm else "gps"},
                "m": {"range": _r(rng), "xte": _r(ox)},
            })
            if stopped is None and rng < 50:
                stopped = t
            if stopped is None:
                ox, oy, ty = ox - 0.5 * (1.0 if not alarm else 0.2), oy + 6.0, ty - 5.0
        return frames

    off, on = run(False), run(True)
    return {
        "meta": {
            "source": "python", "scenario": "headon", "scenarioLabel": "정면 조우", "rule": "COLREG 제14조",
            "seed": 3, "dt": 1.0, "duration": 24,
            "route": [[0.0, -100.0], [0.0, 2600.0]],
            "thresholds": {"collision": 50.0, "danger": 200.0, "residual": 35.0},
            "detector": {"gain": 0.02, "holdSteps": 5},
            "spoof": {"type": "drift", "label": "서서히 틀기", "rate": 1.5, "start": 5.0},
            "natural": [{"t0": 10.0, "t1": 50.0, "label": "조류 변화"}],
        },
        "runs": {
            "off": {"frames": off, "events": {"alarmT": None, "exceedT": 9.0, "collisionT": 13.0,
                                              "minRange": 12.5, "minRangeT": 14.0, "maxXte": 6.5}},
            "on": {"frames": on},
        },
    }


def v2_multi():
    """v2 모양, 타선 3척(AIS 1척은 앞부분 무효), 빠진 키 일부, 사건 목록."""
    ids = ("T1", "T2", "440123456")

    def run(detector):
        frames = []
        for i in range(20):
            t = i * 0.5
            own = {"x": _r(0.3 * i), "y": _r(-50.0 + 3.0 * i), "hdg": 2.0, "sog": 6.0}
            tgts = [
                {"id": "T1", "x": -20.0, "y": _r(80.0 - 2.5 * i), "hdg": 180.0, "sog": 5.0, "valid": True},
                {"id": "T2", "x": _r(60.0 - 2.0 * i), "y": 10.0, "hdg": 270.0, "sog": 4.0, "valid": True},
            ]
            if i >= 15:
                tgts.pop(1)  # T2가 보고를 멈춘다(CSV 빈 칸)
            if t < 2:
                tgts.append({"id": ids[2], "x": None, "y": None, "hdg": None, "sog": None, "valid": False})
            else:
                tgts.append({"id": ids[2], "x": _r(30.0 + i), "y": _r(-30.0 + 0.5 * i), "hdg": 45.5, "sog": 1.25, "valid": True})
            near = min((tg for tg in tgts if tg["valid"]), key=lambda tg: math.hypot(tg["x"] - own["x"], tg["y"] - own["y"]))
            active = 6 <= i <= 12
            alarm = detector and i >= 8
            f = {
                "t": t, "own": own,
                "gps": {"x": _r(own["x"] + 0.1 * i), "y": own["y"]},
                "est": {"x": own["x"], "y": own["y"]},
                "targets": tgts,
                "det": {"residual": 0.1 + 0.2 if i == 3 else (1234567.891 if i == 4 else _r(0.7 * i)),
                        "alarm": alarm, "nav": "dr" if alarm else "gps"},
                "avoid": {"active": active, "targetId": "T2" if active else None, "cmdHdg": 35.0 if active else 2.0},
                "colreg": [{"targetId": "T1", "encounter": "headon"}, {"targetId": "T2", "encounter": "crossing_giveway"}],
                "m": {"range": _r(math.hypot(near["x"] - own["x"], near["y"] - own["y"])), "nearestId": near["id"], "xte": own["x"]},
            }
            if not detector:
                f["after"] = False
            frames.append(f)
        return frames

    return {
        "schema": logio.SCHEMA,
        "meta": {
            "source": "python", "scenario": "multi", "scenarioLabel": "부산 접근 · 다중 선박", "rule": "COLREG 제13~17조",
            "seed": 7, "dt": 0.5, "duration": 9.5,
            "route": [[0, -50], [0, 2600]],
            "targets": [
                {"id": "T1", "name": "타선 1", "source": "synthetic", "mmsi": None, "length": 40},
                {"id": "T2", "name": "타선 2", "source": "synthetic", "mmsi": None, "length": 25.5},
                {"id": ids[2], "name": "부산 예인선", "source": "ais", "mmsi": ids[2], "length": 32},
            ],
            "thresholds": {"collision": 50, "danger": 200, "residual": 35},
            "detector": {"gain": 0.02, "holdSteps": 5},
            "spoof": {"type": "jump", "label": "점프", "rate": 1.5, "start": 1.0},
            "natural": [],
        },
        "runs": {
            "off": {
                "frames": run(False),
                "events": {"alarmT": None, "exceedT": 4.0, "collisionT": None, "collisionTargetId": None,
                           "minRange": 21.5, "minRangeT": 9.5, "minRangeTargetId": "T2", "maxXte": 5.7,
                           "colregViolations": 1, "avoidActiveS": 3.5},
                "eventLog": [
                    {"t": 1.0, "type": "spoof_start"},
                    {"t": 3.0, "type": "avoid_start", "targetId": "T2", "encounter": "crossing_giveway", "cmdHdg": 35},
                    {"t": 4.2, "type": "colreg_violation", "targetId": "T1", "rule": "15", "detail": "피항선이 타선 선수 앞을 가로지름"},
                    {"t": 6.0, "type": "avoid_end", "targetId": "T2"},
                    {"t": 99.0, "type": "collision", "targetId": "T1", "x": -280.5, "y": 330, "relSpeed": 10.8,
                     "impactAngle": 12.0, "ownPart": "선수", "targetPart": "우현"},
                ],
            },
            "on": {
                "frames": run(True),
                "events": {"alarmT": 4.0, "exceedT": 4.0, "collisionT": None, "minRange": 30.25, "minRangeT": 9.0, "maxXte": 5.7},
                "eventLog": [{"t": 0, "type": "alarm"}, {"t": 1.0, "type": "spoof_start"}],
            },
        },
    }


def edge():
    """CSV 따옴표 처리, 큰 수·작은 수 표기. JSON 글자 비교는 하지 않는다(1e-07 ↔ 1e-7)."""
    tid = 'A,"1"'

    def run():
        frames = []
        for i, (res, xte) in enumerate(((1e-7, -0.0), (1.2345678901234568e20, 1e-6), (1e21, 12.0))):
            frames.append({
                "t": float(i), "own": {"x": 0.0, "y": float(i), "hdg": 359.99, "sog": 2.0 ** 53},
                "gps": {"x": 0.0, "y": float(i)}, "est": {"x": 0.0, "y": float(i)},
                "targets": [{"id": tid, "x": 5.0, "y": 5.0, "hdg": 0.0, "sog": 0.0, "valid": i != 1}],
                "det": {"residual": res, "alarm": i == 2, "nav": "dr" if i == 2 else "gps"},
                "m": {"range": 7.07 if i != 1 else None, "nearestId": tid if i != 1 else None, "xte": xte},
                "after": False,
            })
        return frames

    return {
        "schema": logio.SCHEMA,
        "meta": {"scenario": "edge", "scenarioLabel": "따옴표, 쉼표 \"검사\"", "dt": 1, "duration": 2,
                 "targets": [{"id": tid, "name": "이상한 id"}]},
        "runs": {"off": {"frames": run()}, "on": {"frames": run()}},
    }


def curve():
    return {
        "meta": {"scenario": "headon", "scenarioLabel": "정면 조우", "spoofType": "drift", "spoofStart": 120.0,
                 "seeds": 4, "rates": [0.5, 1.0, 1.5], "thresholds": [15.0, 35.0], "baseThreshold": 35.0,
                 "targetDetect": 0.9, "holdSteps": 5, "danger": 200.0, "runs": 40},
        "falseAlarm": [0.25, 0.0],
        "detect": [[0.5, 1.0, 1.0], [0.0, 0.75, 1.0]],
        "delayMedian": [[60.5, 20.0, 12.0], [None, 80.25, 30.0]],
        "collisionOn": [[0.0, 0.0, 0.0], [0.5, 0.25, 0.0]],
        "nearOn": [[0.25, 0.0, 0.0], [1.0, 0.5, 0.0]],
        "collisionOff": [0.75, 1.0, 1.0],
        "nearOff": [1.0, 1.0, 1.0],
        "minRate": [0.5, None],
    }


def build():
    """파일 이름 → 내용."""
    out = {}
    makers = {"v1-small": v1_small, "v2-multi": v2_multi, "edge": edge}
    for name in LOGS:
        log = makers[name]()
        out[f"{name}.json"] = json.dumps(log, ensure_ascii=False, indent=1) + "\n"
        out[f"{name}.v2.json"] = logio.to_json(log)
        out[f"{name}.ndjson"] = logio.to_ndjson(log)
        out[f"{name}.both.csv"] = logio.to_csv(log, "both")
        out[f"{name}.on.csv"] = logio.to_csv(log, "on")
    # 끊긴 스트림: 앞 12줄 + 13번째 줄의 절반
    lines = out["v2-multi.ndjson"].split("\n")
    partial = "\n".join(lines[:12]) + "\n" + lines[12][: len(lines[12]) // 2]
    out["v2-multi.partial.ndjson"] = partial
    out["v2-multi.partial.v2.json"] = logio.to_json(logio.read_ndjson(partial))
    c = curve()
    out["curve.json"] = json.dumps(c, ensure_ascii=False, indent=1) + "\n"
    out["curve.csv"] = logio.curve_to_csv(c)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    files = build()
    if "--check" in argv:
        bad = []
        for name, text in files.items():
            path = os.path.join(HERE, name)
            if not os.path.exists(path) or open(path, encoding="utf-8", newline="").read() != text:
                bad.append(name)
        if bad:
            print("다시 만들어야 하는 파일: " + ", ".join(bad))
            return 1
        print("고정 데이터가 logio.py 결과와 같습니다")
        return 0
    for name, text in files.items():
        with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    print(f"{HERE}에 {len(files)}개 파일을 썼습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
