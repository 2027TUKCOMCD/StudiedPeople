"""시나리오 정의와 타선 항적 만들기.

타선은 시나리오마다 (n+1) 스텝짜리 항적 배열로 바꿔 둔다. 합성 타선은 등속 직진,
`multi`는 AIS 샘플을 보간한 항적이다. 타선은 자선을 피하지 않는다(재생만 한다).
"""
from __future__ import annotations

import math

import numpy as np

ROUTE = ((0.0, -1800.0), (0.0, 2600.0))

SCENARIOS = {
    "headon": {
        "label": "정면 조우",
        "rule": "COLREG 제14조",
        "targets": [{"id": "T1", "name": "타선", "start": (-300.0, 2100.0), "hdg": 180.0, "speed": 5.0, "length": 40.0}],
        "spoof_start": 100.0,
        # 공격자는 타선 쪽으로 자선을 끌어오도록 반대 방향으로 위치를 틀어 보낸다.
        "aim": {"target": "T1", "side": -1.0, "cap": 300.0},
    },
    "crossing": {
        "label": "횡단",
        "rule": "COLREG 제15조 · 자선이 피항선",
        "targets": [{"id": "T1", "name": "타선", "start": (1370.0, 300.0), "hdg": 270.0, "speed": 5.0, "length": 40.0}],
        "spoof_start": 60.0,
        "aim": {"target": "T1", "side": -1.0, "cap": 380.0},
    },
    "overtaking": {
        "label": "추월",
        "rule": "COLREG 제13조 · 자선이 추월선",
        "targets": [{"id": "T1", "name": "타선", "start": (250.0, -900.0), "hdg": 0.0, "speed": 3.0, "length": 40.0}],
        "spoof_start": 70.0,
        "aim": {"target": "T1", "side": 1.0, "cap": 250.0},
    },
    "reef": {
        "label": "암초 유도",
        "rule": "좌초 위험 · 정적 장애물",
        # 항로는 동쪽 암초(R1) 서쪽 약 240 m를 지난다. 공격자는 자선을 암초 쪽(동쪽)으로 끌어간다.
        "targets": [{"id": "T1", "name": "정박선", "start": (1800.0, -600.0), "hdg": 20.0, "speed": 0.0, "length": 60.0}],
        "spoof_start": 230.0,
        "aim": {"target": None, "hazard": "R1", "side": 1.0, "cap": 340.0},
    },
    "multi": {
        "label": "다중 선박 (AIS)",
        "rule": "COLREG 제13~17조",
        "ais": "busan_approach",
        "spoof_start": 90.0,
        # aim.target은 AIS 샘플의 spoof_target(정면 조우 선박)으로 채운다.
        "aim": {"target": None, "side": -1.0, "cap": 250.0},
    },
}

_CACHE = {}


def scenario_targets(name, dt, duration):
    """시나리오의 타선 항적: (meta 목록, x, y, hdg, sog, valid 배열 [N, n+1]), 원점, aim."""
    key = (name, dt, duration)
    if key in _CACHE:
        return _CACHE[key]
    sc = SCENARIOS[name]
    n = int(round(duration / dt))
    t = np.arange(n + 1) * dt
    origin = None
    aim = dict(sc["aim"])
    if "ais" in sc:
        from . import ais

        sample = ais.load_sample(sc["ais"])
        lat0, lon0 = sample["origin"]
        tracks = ais.build_tracks(sample["rows"], lat0, lon0, sample["t_start"], duration, dt)
        meta = ais.tracks_to_targets_meta(tracks)
        x = np.stack([tr["x"] for tr in tracks])
        y = np.stack([tr["y"] for tr in tracks])
        hdg = np.stack([tr["hdg"] for tr in tracks])
        sog = np.stack([tr["sog"] for tr in tracks])
        valid = np.stack([tr["valid"] for tr in tracks]).astype(bool)
        origin = {"lat": float(lat0), "lon": float(lon0)}
        aim["target"] = str(sample.get("spoof_target", meta[0]["id"]))
    else:
        meta, xs, ys, hs, ss = [], [], [], [], []
        for tg in sc["targets"]:
            d = np.array([math.sin(math.radians(tg["hdg"])), math.cos(math.radians(tg["hdg"]))])
            xs.append(tg["start"][0] + d[0] * tg["speed"] * t)
            ys.append(tg["start"][1] + d[1] * tg["speed"] * t)
            hs.append(np.full(n + 1, float(tg["hdg"])))
            ss.append(np.full(n + 1, float(tg["speed"])))
            meta.append({"id": tg["id"], "name": tg["name"], "source": "synthetic", "mmsi": None, "length": tg["length"]})
        x, y, hdg, sog = np.stack(xs), np.stack(ys), np.stack(hs), np.stack(ss)
        valid = np.ones_like(x, dtype=bool)
    out = {"meta": meta, "x": x, "y": y, "hdg": hdg, "sog": sog, "valid": valid, "origin": origin, "aim": aim}
    _CACHE[key] = out
    return out
