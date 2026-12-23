import math

import numpy as np
import pytest

from spoofguard.colreg import (ENCOUNTER_LABELS, ENCOUNTERS, GIVEWAY, HEADON, NONE, OVERTAKEN, OVERTAKING,
                               STANDON, ColregMonitor, classify, cpa_tcpa, relative_bearing)


def _vel(hdg, speed):
    h = np.radians(np.asarray(hdg, float))
    return np.stack([np.sin(h), np.cos(h)], axis=-1) * np.asarray(speed, float)[..., None]


def _scripted(own_cmd, targets, steps=500, rate=2.5, speed=6.0, n_runs=1):
    """자선은 own_cmd(t, run)가 주는 침로를 선회율 제한으로 따라가고, 타선은 등속 직진.

    targets: 실행마다 [(x, y, hdg, speed), ...] 목록(모든 실행의 타선 수가 같아야 함).
    """
    tg = np.array(targets, float).reshape(n_runs, -1, 4)
    n = tg.shape[1]
    mon = ColregMonitor(n_runs, n, record_events=True)
    p = np.zeros((n_runs, 2))
    h = np.zeros(n_runs)
    q = tg[..., :2].copy()
    tv = _vel(tg[..., 2], tg[..., 3])
    encs = []
    for i in range(steps + 1):
        mon.update(float(i), p, h, _vel(h, np.full(n_runs, speed)), q, tg[..., 2], tv, np.ones((n_runs, n), bool))
        encs.append(mon.encounter.copy())
        cmd = np.array([own_cmd(i, r) for r in range(n_runs)])
        h = (h + np.clip((cmd - h + 180.0) % 360.0 - 180.0, -rate, rate)) % 360.0
        p = p + _vel(h, np.full(n_runs, speed))
        q = q + tv
    return mon, np.array(encs)


def _rules(mon, run=0):
    return [e["rule"] for e in mon.events[run]]


# ---------------------------------------------------------------- 기하 함수

def test_cpa_tcpa_known_values():
    # 정면: 상대 속력 10 m/s, 1000 m 앞, 옆으로 100 m
    d, t = cpa_tcpa([0, 0], [0, 5], [100, 1000], [0, -5])
    assert t == pytest.approx(100.0)
    assert d == pytest.approx(100.0)
    # 횡단 충돌 코스: 250 s 뒤 (0, 1500)에서 만남
    d, t = cpa_tcpa([0, 0], [0, 6], [1250, 1500], [-5, 0])
    assert t == pytest.approx(250.0)
    assert d == pytest.approx(0.0, abs=1e-6)
    # 멀어지는 중: TCPA < 0
    _, t = cpa_tcpa([0, 0], [0, 6], [0, -500], [0, -5])
    assert t < 0
    # 상대 속도 0: TCPA = 0, DCPA = 현재 거리
    d, t = cpa_tcpa([0, 0], [0, 5], [300, 400], [0, 5])
    assert t == 0.0 and d == pytest.approx(500.0)


def test_cpa_tcpa_broadcasts_runs_and_targets():
    own_pos = np.array([[0.0, 0.0], [0.0, 100.0]])            # (R=2, 2)
    own_vel = np.array([[0.0, 5.0], [0.0, 5.0]])
    tgt_pos = np.array([[100.0, 1000.0], [-200.0, 2000.0], [0.0, 3000.0]])  # (N=3, 2), 실행 공유
    tgt_vel = np.tile([0.0, -5.0], (3, 1))
    d, t = cpa_tcpa(own_pos, own_vel, np.broadcast_to(tgt_pos, (2, 3, 2)), np.broadcast_to(tgt_vel, (2, 3, 2)))
    assert d.shape == t.shape == (2, 3)
    assert t[0, 0] == pytest.approx(100.0) and t[1, 0] == pytest.approx(90.0)
    np.testing.assert_allclose(d[:, 1], 200.0)


def test_relative_bearing():
    b = relative_bearing([0, 0], 90.0, [[0, 100], [100, 0], [0, -100], [-100, 0]])
    np.testing.assert_allclose(b, [270.0, 0.0, 90.0, 180.0], atol=1e-9)
    # (R,) 자선 침로와 (R, N) 타선
    b = relative_bearing(np.zeros((2, 2)), np.array([0.0, 180.0]), np.broadcast_to([[100.0, 100.0]], (2, 1, 2)))
    np.testing.assert_allclose(b[:, 0], [45.0, 225.0])


CANON = [  # (x, y, hdg, speed) → 기대 조우. 자선은 (0, 0)에서 북쪽 6 m/s
    ((-30, 3000, 180, 5), HEADON),
    ((2000, 2400, 270, 5), GIVEWAY),
    ((-2000, 2400, 90, 5), STANDON),
    ((50, 1000, 0, 3), OVERTAKING),
    ((-50, -1000, 0, 9), OVERTAKEN),
    ((3000, 0, 90, 5), NONE),          # 멀어지는 배
    ((-2000, 400, 90, 5), NONE),        # 자선 뒤로 지나감(DCPA 큼)
]


def _canon_batch(rot):
    tg = np.array([c[0] for c in CANON], float)
    a = math.radians(rot)
    rotm = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])  # 시계 방향 회전
    pos = tg[:, :2] @ rotm.T
    hdg = (tg[:, 2] + rot) % 360.0
    return pos, hdg, _vel(hdg, tg[:, 3]), _vel(rot, 6.0)


def test_classify_canonical_geometries():
    pos, hdg, vel, own_vel = _canon_batch(0.0)
    enc = classify([0, 0], 0.0, own_vel, pos, hdg, vel)
    assert list(enc) == [c[1] for c in CANON]


def test_classify_is_rotation_invariant_and_vectorized():
    batches = [_canon_batch(rot) for rot in (0.0, 90.0, 213.0)]
    own_hdg = np.array([0.0, 90.0, 213.0])
    own_vel = np.stack([b[3] for b in batches])
    pos = np.stack([b[0] for b in batches])
    hdg = np.stack([b[1] for b in batches])
    vel = np.stack([b[2] for b in batches])
    enc = classify(np.zeros((3, 2)), own_hdg, own_vel, pos, hdg, vel)
    assert enc.shape == (3, len(CANON))
    for row in enc:
        assert list(row) == [c[1] for c in CANON]


def test_encounter_labels_are_korean():
    assert set(ENCOUNTER_LABELS) == set(ENCOUNTERS)
    assert ENCOUNTER_LABELS["headon"] == "정면 조우"
    assert ENCOUNTER_LABELS["crossing_giveway"] == "횡단(피항선)"
    assert ENCOUNTER_LABELS["crossing_standon"] == "횡단(유지선)"
    assert ENCOUNTER_LABELS["overtaking"] == "추월"
    assert ENCOUNTER_LABELS["overtaken"] == "피추월"
    assert ENCOUNTER_LABELS["none"] == "없음"


# ---------------------------------------------------------------- 감시

def test_monitor_flags_port_turn_in_headon():
    mon, _ = _scripted(lambda t, r: -30.0 if t >= 30 else 0.0, [(-30, 3000, 180, 5)], steps=300)
    assert "14" in _rules(mon)
    ev = next(e for e in mon.events[0] if e["rule"] == "14")
    assert ev["type"] == "colreg_violation" and ev["targetIndex"] == 0
    assert 30 < ev["t"] < 60 and "좌현" in ev["detail"]
    assert mon.first_violation_t[0] <= ev["t"]
    assert mon.violations[0] == len(mon.events[0])


def test_monitor_flags_giveway_inaction_once():
    mon, _ = _scripted(lambda t, r: 0.0, [(2000, 2400, 270, 5)], steps=500)
    assert _rules(mon) == ["16"]
    assert mon.violations[0] == 1
    # TCPA 180 s 안으로 들어온 첫 스텝(t = 400 - 180)
    assert mon.first_violation_t[0] == pytest.approx(221.0, abs=2.0)


def test_monitor_accepts_substantial_starboard_action():
    mon, _ = _scripted(lambda t, r: 40.0 if t >= 20 else 0.0, [(2000, 2400, 270, 5)], steps=500)
    assert mon.violations[0] == 0


STANDON_CLEAR = (-2000, 2000, 90, 5)   # 좌현에서 오는 타선, DCPA ≈ 256 m(위험은 있지만 비켜 가는 중)
STANDON_HIT = (-2000, 2400, 90, 5)     # 좌현에서 오는 타선, 충돌 코스(DCPA ≈ 0)


def test_monitor_flags_premature_standon_action():
    # TCPA ≈ 300 s, DCPA ≈ 256 m에서 유지선이 크게 변침 → 너무 이른 동작
    mon, _ = _scripted(lambda t, r: 40.0 if t >= 60 else 0.0, [STANDON_CLEAR], steps=500)
    assert _rules(mon) == ["17"]
    assert "유지선" in mon.events[0][0]["detail"]


def test_monitor_allows_standon_action_when_giveway_does_nothing():
    # 피항선이 움직이지 않아 DCPA < d_critical: 제17조(a)(ii)로 유지선 동작 허용
    mon, _ = _scripted(lambda t, r: 40.0 if t >= 60 else 0.0, [STANDON_HIT], steps=500)
    assert "17" not in _rules(mon)


def test_monitor_allows_last_moment_standon_action():
    # 제17조(b): TCPA < 120 s가 된 뒤의 우현 변침은 위반이 아니다
    for tg in (STANDON_CLEAR, STANDON_HIT):
        mon, _ = _scripted(lambda t, r: 60.0 if t >= 300 else 0.0, [tg], steps=500)
        assert "17" not in _rules(mon)


def test_monitor_flags_crossing_ahead_of_standon_vessel():
    mon, _ = _scripted(lambda t, r: 0.0, [(1200, 1000, 270, 5)], steps=300)
    assert "15" in _rules(mon)


def test_monitor_flags_close_overtaking():
    mon, _ = _scripted(lambda t, r: 0.0, [(50, 1000, 0, 3)], steps=400)
    assert "13" in _rules(mon)


def test_monitor_latches_encounter_until_risk_clears():
    _, encs = _scripted(lambda t, r: 0.0, [(-150, 3000, 180, 5)], steps=400)
    k = encs[:, 0, 0]
    assert k[0] == HEADON
    # 상대 방위가 10°를 넘는 가까운 거리(남은 거리 ~600 m, 약 14°)에서도 정면 조우 유지
    assert k[int(round((3000 - 600) / 11))] == HEADON
    assert k[-1] == NONE


def test_monitor_ignores_invalid_targets():
    mon = ColregMonitor(1, 1)
    for i in range(300):
        mon.update(float(i), [[0.0, 6.0 * i]], [0.0], [[0.0, 6.0]], [[[2000.0 - 5 * i, 2400.0]]], [[270.0]],
                   [[[-5.0, 0.0]]], [[False]])
    assert mon.encounter[0, 0] == NONE and mon.violations[0] == 0


def test_monitor_vectorized_matches_single_runs():
    cmds = [lambda t: -30.0 if t >= 30 else 0.0, lambda t: 0.0, lambda t: 40.0 if t >= 60 else 0.0]
    targets = [[(-30, 3000, 180, 5), (5000, 5000, 0, 1)],
               [(5000, 5000, 0, 1), (2000, 2400, 270, 5)],
               [STANDON_CLEAR, (5000, -5000, 0, 1)]]
    batch, _ = _scripted(lambda t, r: cmds[r](t), targets, steps=500, n_runs=3)
    for r in range(3):
        single, _ = _scripted(lambda t, _r: cmds[r](t), [targets[r]], steps=500)
        assert batch.events[r] == single.events[0]
        assert batch.violations[r] == single.violations[0]
    assert [e["rule"] for e in batch.events[0]][:1] == ["14"]
    assert [(e["rule"], e["targetIndex"]) for e in batch.events[1]] == [("16", 1)]
    assert [e["rule"] for e in batch.events[2]] == ["17"]
    assert np.all(~np.isnan(batch.first_violation_t))
