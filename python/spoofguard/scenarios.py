"""시나리오 정의와 타선 항적 만들기.

타선은 시나리오마다 (n+1) 스텝짜리 항적 배열로 바꿔 둔다. 합성 타선은 등속 직진,
`multi`·실제 해역 시나리오는 AIS 샘플을 보간한 항적이다. 타선은 자선을 피하지 않는다(재생만 한다).

실제 해역 시나리오는 "chart"(spoofguard/charts의 실제 해도)와 "route"(자선 계획 항로, 그 해도의 ENU 좌표)를 갖는다.
없으면 가상 해도와 기본 항로 ROUTE를 쓴다.

"duration"은 평가 실행 길이(s)다. 실제 해역은 배가 조류를 안고도 항로 끝에 닿을 만큼 길게 두고, 닿은 실행은 그때 끝난다
(sim.run_batch). 가상 시나리오는 540 s(sim.DURATION)로 충분해 두지 않는다(docs/real-data.md §6).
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

# 보정·ML 학습·기본 비교 실험에 쓰는 시나리오(가상 해도). 실제 해역 시나리오는 학습에 쓰지 않은 시험용이다.
CORE = ("headon", "crossing", "overtaking", "reef", "multi")

# 실제 해도(NOAA ENC) + 실제 AIS(NOAA MarineCadastre) 시나리오
SCENARIOS["nyc"] = {
    "label": "뉴욕항 내항 (실제 해도·AIS)",
    "rule": "COLREG 제13~15조 · 2023-06-01 14:02 실제 교통",
    "chart": "nyc_upper_bay",
    # 베라자노 해협 북쪽에서 앵커리지 수로를 따라 북북동으로(약 4.7 km)
    "route": ((-1000.0, -1300.0), (-300.0, 3300.0)),
    "ais": "nyc_upper_bay",
    "duration": 1100.0,
    "spoof_start": 60.0,
    # 앞서가는 ONE BLUE JAY를 추월하는 길목에서 자선을 그 배 쪽(좌현)으로 끌어간다. 보고 위치를 항로 오른쪽 앞 45°로 민다.
    "aim": {"target": None, "side": -0.7071, "along": 0.7071, "cap": 350.0},
}
SCENARIOS["sf"] = {
    "label": "금문교 (실제 해도·AIS)",
    "rule": "COLREG 제14조 · 좁은 수로 제9조 · 2023-06-01 05:56 실제 교통",
    "chart": "sf_golden_gate",
    # 바다 쪽에서 금문 해협 가운데를 지나 만 안으로(약 5.3 km, 동북동). 해도의 근사 썰물(0.9 m/s)을 거슬러 간다.
    "route": ((-2120.0, -90.0), (3080.0, 1160.0)),
    "ais": "sf_golden_gate",
    "duration": 1440.0,
    "spoof_start": 60.0,
    # 해협을 빠져나오는 335 m 컨테이너선 쪽(좌현)으로 끌어간다. 좁은 해협이라 비키면 북쪽 해안에 가까워진다.
    "aim": {"target": None, "side": -1.0, "cap": 300.0},
}

# 실제 AIS 항적 + 지형 없는 해도. "local"은 원자료를 다시 배포하지 못해 저장소·이미지·미리 계산 데이터에서 빼는 시나리오다.
# 샘플은 tools/dma_sample.py로 만들고, 타선은 곧게 간 남행 화물선 한 척만 재생한다(실제 상대인 페리와 주변 선박은 뺐다).
SCENARIOS["oresund"] = {
    "label": "외레순 횡단 (실제 AIS, 지형 없음)",
    "rule": "COLREG 제15조 · 자선이 피항선 · 2025-03-12 08:08 CET 실제 항적",
    "chart": "oresund_flat",
    # 헬싱보리 쪽에서 헬싱외르 쪽으로 서남서 258°. 타선 뒤 약 370 m를 지나 공격이 없으면 회피도 위반도 없도록 놓았다.
    # 여유가 270 m이면 공격이 없어도 시드 12개 중 3개에서 규칙 위반이 난다.
    "route": ((2459.0, 778.0), (-1061.0, 28.0)),
    "ais": "oresund_helsingor",
    "duration": 720.0,            # 샘플은 T+600 s까지지만 타선은 T+400 s 근처에 조우를 마치고 멀어진다
    "local": True,
    "spoof_start": 60.0,
    "aim": {"target": None, "side": -1.0, "cap": 540.0},
}

_CACHE = {}


def scenario_targets(name, dt, duration):
    """시나리오의 타선 항적: (meta 목록, x, y, hdg, cog, sog, valid 배열 [N, n+1]), 원점, aim.

    hdg는 화면에 그릴 선수 방향이고, 속도와 COLREG 판정은 이동 방향 cog를 쓴다.
    """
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
        cog = np.stack([tr["cog"] for tr in tracks])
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
        cog = hdg
        valid = np.ones_like(x, dtype=bool)
    out = {"meta": meta, "x": x, "y": y, "hdg": hdg, "cog": cog, "sog": sog, "valid": valid, "origin": origin,
           "aim": aim}
    _CACHE[key] = out
    return out
