"""실측 항해 결과를 해역 종류별로 모으는 도구(tools/real_pool.py)."""
import importlib.util
import json
import os

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "real_pool.py")


def _tool():
    spec = importlib.util.spec_from_file_location("real_pool", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _result(tmp_path, voyage, points, alarms, kinds=("cusum", "kfnis")):
    """points: [(위도, 경도, 조류 변화)], alarms: {탐지기: [오경보 창 번호]}."""
    d = tmp_path / f"ncei-{voyage}" / "random" / "run"
    d.mkdir(parents=True)
    meta = [{"lat": la, "lon": lo, "curRange180": cr} for la, lo, cr in points]
    res = {"windowMeta": meta, "kinds": {k: {"falseAlarmWindows": alarms.get(k, [])} for k in kinds}}
    (d / "result.json").write_text(json.dumps(res), encoding="utf-8")
    return str(d)


def test_zone_of_uses_harbor_boxes_then_voyage_default():
    rp = _tool()
    assert rp.zone_of("0309233", 30.2, -88.5) == "harbor"      # 파스카굴라 접근 사각형 안
    assert rp.zone_of("0309233", 27.0, -85.0) == "open"        # 멕시코만, 기본 종류
    assert rp.zone_of("0302616", 49.0, -123.5) == "channel"    # 오스카 다이슨호는 기본이 좁은 수로
    assert rp.zone_of("9999999", 0.0, 0.0) == "open"           # 모르는 항해는 넓은 바다


def test_pool_counts_by_zone(tmp_path):
    rp = _tool()
    a = _result(tmp_path, "0309233", [(27.0, -85.0, 0.1), (27.1, -85.1, 0.4), (30.2, -88.5, 0.6)],
                {"cusum": [1, 2], "kfnis": [2]})
    b = _result(tmp_path, "0302616", [(48.0, -123.0, 0.2), (49.0, -124.0, 0.5)], {"cusum": [1]},
                kinds=("cusum", "kfnis", "kfnis_ch"))
    runs = [rp.load(a), rp.load(b)]
    kinds, rows, pooled = rp.pool(runs)
    assert kinds == ["cusum", "kfnis"]                         # 모든 입력에 있는 탐지기만
    by = {(r["voyage"], r["zone"]): r for r in rows}
    assert by[("0309233", "open")]["n"] == 2 and by[("0309233", "open")]["fa"]["cusum"]["k"] == 1
    assert by[("0309233", "harbor")]["fa"]["kfnis"]["k"] == 1
    assert by[("0302616", "channel")]["cr3"]["k"] == 1
    total = {r["zone"]: r for r in pooled}
    assert [r["zone"] for r in pooled] == ["open", "harbor", "channel"]
    assert total["open"]["n"] == 2 and total["open"]["cr3"]["k"] == 1
    assert total["channel"]["fa"]["cusum"]["rate"] == 0.5
    md = rp.report_md(kinds, rows, pooled)
    assert "| 모두 | 넓은 바다 | 2 |" in md and "칼만" in md


def test_added_regions_leave_the_first_voyages_unchanged():
    """2026-12-14에 더한 사각형(REGIONS)과 항해(EXTRA)는 처음 다섯 항해의 해역을 바꾸지 않는다."""
    rp = _tool()
    assert set(rp.DEFAULT) == {"0302616", "0302513", "0313281", "0309233", "0306558"}
    assert not set(rp.DEFAULT) & set(rp.EXTRA) and rp.VOYAGES == {**rp.DEFAULT, **rp.EXTRA}
    # 처음 다섯 항해가 지난 곳의 대표 점: 더한 사각형 안에 있어도 종류가 그대로다
    assert rp.zone_of("0302616", 48.2, -122.7) == "channel"     # 퓨젓사운드(더한 사각형도 좁은 수로다)
    assert rp.zone_of("0302513", 40.0, -124.6) == "open"        # 캘리포니아 연안
    assert rp.zone_of("0313281", 38.5, -74.5) == "open"         # 델마바 연안
    assert rp.zone_of("0313281", 41.4, -71.4) == "harbor"       # 내러갠섯만과 입구
    assert rp.zone_of("0309233", 27.0, -85.0) == "open"
    for name, zone, la0, la1, lo0, lo1 in rp.REGIONS:
        assert zone in rp.ZONE_NAMES and la0 < la1 and lo0 < lo1
        for _, a0, a1, b0, b1 in rp.HARBORS:                     # 더한 사각형은 처음의 항만 사각형과 겹치지 않는다
            assert la1 <= a0 or a1 <= la0 or lo1 <= b0 or b1 <= lo0, name


def test_region_of_orders_harbor_channel_open_then_default():
    rp = _tool()
    assert rp.region_of("0307703", 40.75, -73.95) == ("이스트강과 뉴욕 어퍼만", "channel")
    assert rp.region_of("0307703", 40.50, -73.95) == ("뉴욕항 접근(로어만)", "harbor")
    assert rp.region_of("0307703", 39.0, -74.2) == (None, "open")                  # 뉴저지 연안, 항해의 기본 종류
    assert rp.region_of("0311830", 48.3, -124.0)[1] == "channel"                   # 후안데푸카 해협
    assert rp.region_of("0311830", 47.0, -125.0) == (None, "open")                 # 워싱턴 연안
    assert rp.region_of("0318487", 53.0, -129.0) == (None, "channel")              # 내항로, 항해의 기본 종류
    assert rp.region_of("0318487", 58.0, -145.0) == ("알래스카만", "open")           # 기본이 좁은 수로여도 알래스카만은 넓은 바다
    assert rp.region_of("0318487", 57.78, -152.42)[1] == "harbor"                  # 코디액 접근이 알래스카만보다 먼저다
    assert rp.region_of("0314981", 58.1, -152.2)[1] == "channel"                   # 마멋만
    assert rp.zone_of("9999999", 10.0, 10.0) == "open"                             # 모르는 항해
