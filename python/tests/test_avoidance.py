import numpy as np
import pytest

from spoofguard.avoidance import DEFAULT_PARAMS, Avoidance
from spoofguard.colreg import GIVEWAY, HEADON, NONE, OVERTAKING, STANDON, ColregMonitor, cpa_tcpa
from spoofguard.sim import CONFIRM_S, MOTION_SIGMA
from spoofguard.sim import D_SAFE as SIM_D_SAFE

D_SAFE = DEFAULT_PARAMS["d_safe"]
SPEED = 6.0

HEADON_PORT = (-30, 3000, 180, 5)    # 정면, 선수 약간 좌현
HEADON_STBD = (30, 3000, 180, 5)     # 정면, 선수 약간 우현
CROSS_STBD = (2000, 2400, 270, 5)    # 우현에서 오는 횡단(충돌 코스, 400 s 뒤)
CROSS_PORT = (-2000, 2400, 90, 5)    # 좌현에서 오는 횡단(자선이 유지선)


def _vel(hdg, speed):
    h = np.radians(np.asarray(hdg, float))
    return np.stack([np.sin(h), np.cos(h)], axis=-1) * np.asarray(speed, float)[..., None]


def _turn(cmd, hdg):
    """자선 침로 cmd에서 hdg를 뺀 각도(-180~180). 양수 = 우현."""
    return (np.asarray(cmd) - np.asarray(hdg) + 180.0) % 360.0 - 180.0


def _one_shot(targets, own=(0.0, 0.0), hdg=0.0, nav=None, route=0.0, enabled=True, valid=None, params=None):
    tg = np.array(targets, float).reshape(-1, 4)
    av = Avoidance(1, len(tg), params)
    v = np.ones(len(tg), bool) if valid is None else np.asarray(valid, bool)
    out = av.command(0.0, [nav if nav is not None else own], [hdg], [SPEED], [route], tg[:, :2],
                     _vel(tg[:, 2], tg[:, 3]), v, enabled)
    return [o[0] for o in out]


def _closed_loop(targets, avoid=True, steps=600, rate=2.5, n_runs=1, params=None):
    """자선은 (0, 0)에서 북쪽 6 m/s로 출발해 x = 0 항로를 LOS로 따른다(침로는 선회율 제한).

    타선은 등속 직진. 실행마다 targets[r] = [(x, y, hdg, speed), ...].
    """
    tg = np.array(targets, float).reshape(n_runs, -1, 4)
    n = tg.shape[1]
    av = Avoidance(n_runs, n, params)
    mon = ColregMonitor(n_runs, n, params={"d_safe": av.params["d_safe"]}, record_events=True)
    p = np.zeros((n_runs, 2))
    h = np.zeros(n_runs)
    q = tg[..., :2].copy()
    tv = _vel(tg[..., 2], tg[..., 3])
    valid = np.ones((n_runs, n), bool)
    log = {k: [] for k in ("cmd", "route", "active", "target", "enc", "dist")}
    for i in range(steps + 1):
        route = np.degrees(np.arctan2(-p[:, 0], 300.0))
        mon.update(float(i), p, h, _vel(h, np.full(n_runs, SPEED)), q, tg[..., 2], tv, valid)
        cmd, act, k, enc = av.command(float(i), p, h, np.full(n_runs, SPEED), route, q, tv, valid, avoid)
        for key, val in zip(log, (cmd, route, act, k, enc, np.hypot(*(q - p[:, None]).transpose(2, 0, 1)).min(1))):
            log[key].append(val)
        h = (h + np.clip(_turn(cmd, h), -rate, rate)) % 360.0
        p = p + _vel(h, np.full(n_runs, SPEED))
        q = q + tv
    return {k: np.array(v) for k, v in log.items()}, mon


# ---------------------------------------------------------------- 한 스텝 판단

@pytest.mark.parametrize("target", [HEADON_PORT, HEADON_STBD])
def test_headon_turns_to_starboard(target):
    cmd, active, k, enc = _one_shot([target])
    assert active and k == 0 and enc == HEADON
    assert DEFAULT_PARAMS["min_turn"] <= _turn(cmd, 0.0) <= DEFAULT_PARAMS["max_turn"]


def test_starboard_crossing_turns_to_starboard():
    cmd, active, k, enc = _one_shot([CROSS_STBD])
    assert active and enc == GIVEWAY
    assert _turn(cmd, 0.0) > 0


def test_standon_keeps_course_until_critical():
    cmd, active, k, enc = _one_shot([CROSS_PORT], route=3.0)
    assert not active and k == -1 and enc == NONE and cmd == 3.0
    # 300 s 뒤 같은 기하: TCPA 100 s, DCPA ≈ 0 → 제17조(b) 마지막 순간 우현 변침
    x, y, h, s = CROSS_PORT
    cmd, active, k, enc = _one_shot([(x + 5 * 300, y, h, s)], own=(0.0, 1800.0), route=3.0)
    assert active and enc == STANDON and _turn(cmd, 0.0) > 0


@pytest.mark.parametrize("dx, side", [(60.0, -1), (-60.0, 1)])
def test_overtaking_passes_on_side_with_more_clearance(dx, side):
    cmd, active, k, enc = _one_shot([(dx, 1000, 0, 3)])
    assert active and enc == OVERTAKING
    assert np.sign(_turn(cmd, 0.0)) == side


def test_no_threat_disabled_or_invalid_passes_route_through():
    far = (3000, 0, 90, 5)
    assert _one_shot([far], route=7.0) == [7.0, False, -1, NONE]
    assert _one_shot([HEADON_PORT], route=7.0, enabled=False) == [7.0, False, -1, NONE]
    assert _one_shot([HEADON_PORT], route=7.0, valid=[False]) == [7.0, False, -1, NONE]


# 시작 게이트: 시뮬레이터와 같은 조정값. 정면 조우 상대 속도 11 m/s라 y = 2200이면 TCPA 200 s, 1100이면 100 s다.
GATE = {"d_safe": SIM_D_SAFE, "motion_sigma": MOTION_SIGMA}


def _steps(valid_seq, target=HEADON_PORT, params=None):
    tg = np.array(target, float).reshape(1, 4)
    av = Avoidance(1, 1, {**GATE, "confirm_s": CONFIRM_S, **(params or {})})
    return [bool(av.command(float(i), [(0.0, 0.0)], [0.0], [SPEED], [0.0], tg[:, :2], _vel(tg[:, 2], tg[:, 3]),
                            [ok], True)[1][0]) for i, ok in enumerate(valid_seq)]


def test_threat_must_last_confirm_s_before_starting():
    assert _steps([True] * CONFIRM_S) == [False] * (CONFIRM_S - 1) + [True]


def test_short_threat_blip_does_not_start_and_resets_the_count():
    # GPS 튐(최대 8 s)처럼 위협이 잠깐 나타났다 사라지면 시작하지 않고, 처음부터 다시 센다
    assert not any(_steps([True] * 8 + [False] + [True] * 9))


def test_confirmed_avoidance_keeps_going_when_the_threat_flickers():
    tg = np.array(HEADON_PORT, float).reshape(1, 4)
    av = Avoidance(1, 1, {**GATE, "confirm_s": CONFIRM_S})
    step = lambda pos: av.command(0.0, [(0.0, 0.0)], [0.0], [SPEED], [0.0], pos, _vel(tg[:, 2], tg[:, 3]), [True], True)[1][0]
    assert [step(tg[:, :2]) for _ in range(CONFIRM_S)][-1]
    assert step(tg[:, :2] + [900.0, 0.0])      # 위협이 잠깐 사라져도 시작한 회피는 그대로 간다


def test_threat_within_motion_margin_needs_the_route_course_to_agree():
    # 믿는 침로 0°로는 DCPA 200 m지만 TCPA 200 s면 침로 오차로 ±40 m 흔들린다. 항로 침로 +10°는 타선에서 멀어진다.
    assert not _one_shot([(-200, 2200, 180, 5)], route=10.0, params=GATE)[1]
    assert _one_shot([(-150, 2200, 180, 5)], route=10.0, params=GATE)[1]     # 여유를 둬도 남는 위협
    assert _one_shot([(200, 2200, 180, 5)], route=10.0, params=GATE)[1]      # 항로 침로로 가도 위협


def test_route_course_opinion_counts_only_ahead_inside_the_horizon():
    # 항로 침로가 180°면 타선이 앞서 멀어져 TCPA < 0이다. 그 예측은 두 번째 의견이 될 수 없다.
    assert not _one_shot([(-200, 2200, 180, 5)], route=180.0, params=GATE)[1]
    # 타선이 더 빠르면 항로 침로로 다가오긴 하지만 상대 속도 1 m/s라 TCPA가 t_horizon 밖이다.
    assert not _one_shot([(-200, 2200, 180, 7)], route=180.0, params=GATE)[1]


def test_confirm_counts_only_while_enabled_and_zero_needs_a_real_threat():
    tg = np.array(HEADON_PORT, float).reshape(1, 4)
    av = Avoidance(2, 1, {**GATE, "confirm_s": CONFIRM_S})
    for _ in range(CONFIRM_S):
        av.command(0.0, [(0.0, 0.0)] * 2, [0.0] * 2, [SPEED] * 2, [0.0] * 2, tg[:, :2], _vel(tg[:, 2], tg[:, 3]),
                   [True], [False, True])
    assert av.confirm[:, 0].tolist() == [0, CONFIRM_S]
    av.command(0.0, [(0.0, 0.0)] * 2, [0.0] * 2, [SPEED] * 2, [0.0] * 2, tg[:, :2], _vel(tg[:, 2], tg[:, 3]), [True], False)
    assert av.confirm[:, 0].tolist() == [0, 0]
    far = (0, -3000, 0, 5)                                                   # 뒤쪽에서 멀어지는 배
    assert not _one_shot([far], valid=[False], params={**GATE, "confirm_s": 0})[1]


def test_no_new_turn_inside_t_critical_unless_last_moment():
    # TCPA 100 s에 DCPA 200 m는 그대로 지나간다. 지금 크게 꺾으면 타선 선수로 파고든다.
    assert not _one_shot([(200, 1100, 180, 5)], params=GATE)[1]
    assert _one_shot([(120, 1100, 180, 5)], params=GATE)[1]                  # DCPA < d_critical: 마지막 순간 동작


def test_decision_uses_believed_position():
    # 실제로는 충돌 코스지만, 믿는 위치가 옆으로 400 m 밀려 있으면 타선이 비켜 가는 것으로 보여 회피하지 않는다
    target = (0, 3000, 180, 5)
    assert _one_shot([target])[1]
    cmd, active, _, _ = _one_shot([target], nav=(400.0, 0.0), route=0.0)
    assert not active and cmd == 0.0


def test_picks_most_urgent_threat():
    # 정면 타선은 TCPA ≈ 360 s, 횡단 타선은 TCPA 150 s → 횡단 타선이 대상
    _, active, k, enc = _one_shot([(-30, 4000, 180, 5), (750, 900, 270, 5)])
    assert active and k == 1 and enc == GIVEWAY


def test_picks_smallest_safe_alteration():
    params = {"min_turn": 5.0, "turn_delay": 0.0}
    target = HEADON_PORT
    cmd, active, _, _ = _one_shot([target], params=params)
    turn = _turn(cmd, 0.0)
    assert active and turn % 5.0 == pytest.approx(0.0)

    def dcpa(alt):
        d, t = cpa_tcpa([0, 0], _vel(alt, SPEED), target[:2], _vel(target[2], target[3]))
        return d

    assert dcpa(turn) >= D_SAFE
    assert turn == 5.0 or dcpa(turn - 5.0) < D_SAFE
    # 기본 min_turn(20°)이면 더 크게 돈다(제8조: 눈에 띄는 변침)
    assert _turn(_one_shot([target])[0], 0.0) >= max(turn, DEFAULT_PARAMS["min_turn"])


# ---------------------------------------------------------------- 폐루프

@pytest.mark.parametrize("target", [HEADON_PORT, HEADON_STBD, CROSS_STBD], ids=["headon", "headon_stbd", "crossing"])
def test_closed_loop_keeps_safe_distance_and_releases(target):
    log, mon = _closed_loop([target], avoid=True)
    assert log["dist"].min() >= 0.8 * D_SAFE
    assert mon.violations[0] == 0
    active = log["active"][:, 0]
    assert active[0]
    first_off = int(np.argmin(active))          # 처음으로 해제된 스텝
    assert 0 < first_off < len(active) - 1
    assert not active[first_off:].any()          # 다시 켜지지 않는다
    np.testing.assert_allclose(log["cmd"][first_off:, 0], log["route"][first_off:, 0])
    # 처음 판단은 우현 변침
    assert _turn(log["cmd"][0, 0], 0.0) > 0


@pytest.mark.parametrize("target", [HEADON_PORT, CROSS_STBD], ids=["headon", "crossing"])
def test_closed_loop_without_avoidance_nearly_collides(target):
    log, mon = _closed_loop([target], avoid=False)
    assert log["dist"].min() < 60.0
    assert not log["active"].any()
    assert "16" in [e["rule"] for e in mon.events[0]]


def test_closed_loop_standon_acts_only_at_last_moment():
    log, mon = _closed_loop([CROSS_PORT], avoid=True)
    active = log["active"][:, 0]
    t_on = int(np.argmax(active))
    assert t_on > 250                              # TCPA 120 s 안(= t > 280 근처)에서야 움직인다
    assert log["dist"].min() >= 0.8 * D_SAFE
    assert mon.violations[0] == 0


def test_vectorized_mixed_batch_matches_single_runs():
    far = (5000, -5000, 0, 1)
    targets = [[HEADON_PORT, far], [far, CROSS_STBD], [far, (-3000, 0, 270, 5)]]   # 실행 2는 위협 없음
    batch, bmon = _closed_loop(targets, avoid=True, steps=500, n_runs=3)
    for r in range(3):
        single, smon = _closed_loop([targets[r]], avoid=True, steps=500)
        for key in batch:
            np.testing.assert_allclose(batch[key][:, r], single[key][:, 0], err_msg=f"run {r} {key}")
        assert bmon.events[r] == smon.events[0]
    assert batch["target"][0, 0] == 0 and batch["enc"][0, 0] == HEADON
    assert batch["target"][0, 1] == 1 and batch["enc"][0, 1] == GIVEWAY
    assert not batch["active"][:, 2].any()
    np.testing.assert_allclose(batch["cmd"][:, 2], batch["route"][:, 2])
