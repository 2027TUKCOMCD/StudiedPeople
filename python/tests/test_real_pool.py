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
