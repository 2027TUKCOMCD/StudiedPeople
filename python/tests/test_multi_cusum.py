"""잔차별 CUSUM 결합 탐지기(multi_cusum) 테스트."""
import numpy as np
import pytest

from spoofguard import detectors
from spoofguard.sim import make_noise, run_batch, run_steps

BIG = 1e9
KINDS = ("position_cusum", "position_turn_cusum", "multi_cusum")


def _params(h=BIG, h_speed=BIG, h_turn=BIG):
    # 경보 원인을 분리할 때는 세 구성에 같은 기준을 준다.
    return detectors.merge_params({"multi_cusum": {"h": h, "h_speed": h_speed, "h_turn": h_turn}})


def _feed(det, path, vel=(0.0, 6.0)):
    """GPS 위치 path (T, 2)를 한 스텝씩 넣는다. 속력계와 자이로는 정북 6 m/s로 잰다."""
    velocity = np.tile(vel, (det.on.size, 1))
    for i, xy in enumerate(path):
        det.update(float(i), np.tile(xy, (det.on.size, 1)), velocity)
    return det


def _north(steps, extra=0.0, start=80):
    """정북으로 6 m/s 가다가 start 스텝부터 GPS 속력만 extra(m/s)만큼 빨라지는 경로."""
    i = np.arange(steps)
    return np.stack([np.zeros(steps), 6.0 * i + extra * np.maximum(0, i - start)], axis=1)


def _turn():
    """80 s부터 GPS만 오른쪽으로 돈다. 자이로는 직진한다."""
    hdg = np.radians(np.maximum(0, np.arange(140) - 80) * 1.5)
    return np.cumsum(np.stack([np.sin(hdg), np.cos(hdg)], axis=1) * 6.0, axis=0)


def _batch(kind, spoof="drift", rate=0.8, on=True, seeds=12, scenario="headon"):
    n = run_steps(scenario)
    noise = make_noise(range(200001, 200001 + seeds), n, "random")
    return run_batch(scenario, spoof, rate, np.arange(seeds), on, noise, avoidance=True, detector=kind)


def test_name_is_registered_with_own_thresholds():
    assert "multi_cusum" in detectors.TYPES
    p = detectors.PARAMS["multi_cusum"]
    assert detectors.thresholds_for("multi_cusum")[1] == p["h"] != detectors.PARAMS["fused"]["h"]
    assert detectors.residual_thresholds() == (p["h_speed"], p["h_turn"])


def test_variants_only_use_active_residuals_for_alarm_and_score():
    # GPS만 동쪽으로 200 m 뛰면 속도, 선회율, 위치 순으로 기준을 넘는다.
    # 뒤에 넘는 잔차가 울릴 때도 꺼 둔 잔차의 점수가 더 크다.
    path = _north(91)
    path[80:, 0] = 200.0
    params = _params(h=35.51, h_turn=54.52, h_speed=144.2)
    det = _feed(detectors.Detector(6, KINDS * 2, [True] * 3 + [False] * 3, params=params), path)
    assert det.cusum_h.tolist() == [35.51] * 6
    assert det.alarm_by.tolist() == ["position", "turn", "speed", "", "", ""]
    assert det.alarm_t[0] > det.alarm_t[1] > det.alarm_t[2] >= 80
    assert np.isnan(det.alarm_t[3:]).all()
    np.testing.assert_array_equal(det.exceed_t[3:], det.alarm_t[:3])
    # OFF에서는 같은 경로로 끝까지 가므로 세 점수를 직접 비교할 수 있다.
    scores = [det.cusum_score[-1], det.turn_cusum_score[-1], det.speed_cusum_score[-1]]
    assert 1 < scores[0] < scores[1] < scores[2]
    np.testing.assert_array_equal(det.score[3:], scores)


@pytest.mark.parametrize("threshold, reasons", [
    ("h_turn", ["", "turn", "turn"]),
    ("h_speed", ["", "", "speed"]),
    ("h", ["position", "position", "position"]),
])
def test_variants_with_one_residual_above_threshold(threshold, reasons):
    # 규칙 기준은 낮게 두고 위치, 선회율, 속도 중 하나만 CUSUM 기준을 넘게 한다.
    path = _turn() if threshold == "h_turn" else _north(200, extra=2.0)
    params = _params(**{threshold: 5.0})
    det = _feed(detectors.Detector(3, KINDS, params=params, rule_threshold=1.0), path)
    assert det.alarm_by.tolist() == reasons
    assert det.alarmed.tolist() == [bool(reason) for reason in reasons]
    assert np.isnan(det.exceed_t).tolist() == [not reason for reason in reasons]


def test_variants_keep_reacquisition_check():
    path = _north(95)
    path[65:80] = np.nan
    path[80:, 0] = 200.0
    det = _feed(detectors.Detector(3, KINDS), path)
    assert det.alarm_t.tolist() == [80.0] * 3
    assert det.alarm_by.tolist() == ["reacq"] * 3


def test_result_differs_from_fused():
    a, b = _batch("multi_cusum"), _batch("fused")
    assert not np.array_equal(a["alarm_t"], b["alarm_t"], equal_nan=True)


def test_differs_from_fused_even_with_same_thresholds():
    # 이름만 등록하고 np.select에 넣지 않으면 fused와 똑같이 움직인다. 기준값이 달라서 생긴 차이가 아닌지 보려고
    # 규칙 임계값과 위치 h를 똑같이 준다
    same = {"rule_threshold": 40.0, "cusum_h": BIG}
    path = _north(200, extra=2.0)
    fused = _feed(detectors.Detector(1, "fused", True, **same), path)
    quiet = _feed(detectors.Detector(1, "multi_cusum", True, params=_params(), **same), path)
    speed = _feed(detectors.Detector(1, "multi_cusum", True, params=_params(h_speed=5.0), **same), path)
    assert not np.isnan(fused.alarm_t[0])           # fused는 규칙으로 울린다
    assert np.isnan(quiet.alarm_t[0])               # 새 탐지기는 규칙을 쓰지 않는다
    assert speed.alarm_t[0] < fused.alarm_t[0]      # 속도 잔차로 먼저 울린다


def test_score_is_largest_of_three_residuals():
    det = detectors.Detector(1, "multi_cusum", False, params=_params(h=10.0, h_speed=5.0, h_turn=5.0))
    for i, xy in enumerate(_north(150, extra=2.0)):
        det.update(float(i), np.asarray([xy]), np.asarray([[0.0, 6.0]]))
        parts = (det.cusum_score[0], det.speed_cusum_score[0], det.turn_cusum_score[0])
        assert i == 0 or det.score[0] == max(parts)
    assert det.score[0] > 1.0


@pytest.mark.parametrize("name, kwargs", [("position", {"h": 1.0}), ("speed", {"h_speed": 5.0}), ("turn", {"h_turn": 1.0})])
def test_alarm_by_names_the_residual_that_fired(name, kwargs):
    path = _turn() if name == "turn" else _north(200, extra=2.0)
    det = _feed(detectors.Detector(1, "multi_cusum", True, params=_params(**kwargs)), path)
    assert det.alarm_t[0] > 80
    assert det.alarm_by[0] == name


def test_no_alarm_leaves_name_empty():
    det = _feed(detectors.Detector(1, "multi_cusum", True, params=_params()), _north(150))
    assert np.isnan(det.alarm_t[0]) and det.alarm_by[0] == ""


def test_alarm_by_only_for_multi_cusum():
    r = _batch(np.array(["multi_cusum", "cusum"] * 6), rate=1.5)
    assert not np.isnan(r["alarm_t"]).all()
    named = r["alarm_by"] != ""
    assert (named[0::2] == ~np.isnan(r["alarm_t"][0::2])).all()
    assert not named[1::2].any()


def test_accumulation_stops_while_residual_is_unusable():
    det = detectors.Detector(1, "multi_cusum", False, params=_params())
    path = _north(200, extra=2.0)
    path[120:125] = np.nan          # 5 s 끊김(재획득 검사로 누적을 0으로 되돌리는 10 s보다 짧다)
    seen = []
    for i, xy in enumerate(path):
        det.update(float(i), np.asarray([xy]), np.asarray([[0.0, 6.0]]))
        seen.append((det.speed_ok[0], det.speed_up[0], det.turn_ok[0], det.turn_up[0], det.turn_dn[0]))
    before = seen[119]
    assert before[0] and before[1] > 0
    for ok, up, *_ in seen[120:135]:        # 끊긴 5 스텝 + 창이 다시 찰 때까지 10 스텝
        assert not ok and up == before[1]
    assert seen[135][0] and seen[135][1] > before[1]
    for s in seen[120:145]:                 # 선회율은 창 두 개라 20 스텝을 기다린다
        assert not s[2] and s[3:] == before[3:]
    assert seen[145][2]


def test_no_accumulation_during_warmup():
    det = _feed(detectors.Detector(1, "multi_cusum", True, params=_params()), _north(detectors.BASE["warmup"], 3.0, 0))
    assert det.speed_cusum_max[0] == 0.0 and det.turn_cusum_max[0] == 0.0


def test_long_gap_resets_accumulation():
    path = _north(121, extra=2.0)
    path[100:115] = np.nan          # 10 s 이상 끊기면 다른 누적값처럼 0에서 다시 센다
    det = _feed(detectors.Detector(1, "multi_cusum", False, params=_params()), path)
    assert det.speed_cusum_max[0] > 0
    assert det.speed_up[0] == det.speed_dn[0] == det.turn_up[0] == det.turn_dn[0] == 0.0


def test_run_batch_returns_residual_stat_max():
    # 임계값이 통계 최댓값보다 크면 경보가 없고, 작으면 있다
    r = _batch("multi_cusum", on=False)
    for key in ("cusum_stat_max", "speed_cusum_max", "turn_cusum_max"):
        assert r[key].shape == (12,) and (r[key] > 0).all()
    p = detectors.PARAMS["multi_cusum"]
    over = ((r["cusum_stat_max"] > p["h"]) | (r["speed_cusum_max"] > p["h_speed"]) | (r["turn_cusum_max"] > p["h_turn"]))
    assert (over == ~np.isnan(r["exceed_t"])).all()


def test_only_turn_and_speed_need_residual_baseline(monkeypatch):
    monkeypatch.setattr(detectors, "load_residual_baseline", lambda: None)
    for kind in ("position_turn_cusum", "multi_cusum"):
        with pytest.raises(ValueError, match="residual_baseline"):
            detectors.Detector(1, kind)
    pos = _feed(detectors.Detector(1, "position_cusum"), _north(200, 2.0))
    assert pos.alarm_by[0] == "position"
    det = _feed(detectors.Detector(1, "fused"), _north(100, 2.0))     # 기준값을 만드는 실행은 fused로 돈다
    assert det.speed_cusum_max[0] == 0.0
