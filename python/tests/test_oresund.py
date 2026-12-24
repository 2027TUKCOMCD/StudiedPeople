"""외레순 로컬 시나리오: DMA 표본은 저장소와 배포물에 넣지 않고, 표본이 있으면 실제 항적으로 횡단을 재생한다."""
import glob
import importlib.util
import json
import os

import pytest

import spoofguard.__main__ as cli
from spoofguard import ais, attacks, environment, simulate
from spoofguard.scenarios import CORE, SCENARIOS, scenario_targets

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
SAMPLE = os.path.join(ais.SAMPLE_DIR, "oresund_helsingor.csv")
CARGO = "212900000"
needs_sample = pytest.mark.skipif(not os.path.exists(SAMPLE), reason="DMA 표본은 저장소에 없다(tools/dma_sample.py)")

spec = importlib.util.spec_from_file_location("dma_sample", os.path.join(HERE, "..", "tools", "dma_sample.py"))
dma_sample = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dma_sample)

HEADER = "# Timestamp,Type of mobile,MMSI,Latitude,Longitude,Navigational status,ROT,SOG,COG,Heading,Ship type,Length\n"


def dma_row(stamp, mmsi=CARGO, sog="8.0"):
    return f"{stamp},Class A,{mmsi},56.03,12.63,Under way,0,{sog},185.0,184,Cargo,88\n"


def text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_convert_keeps_the_chosen_ship_in_the_window_once():
    lines = [HEADER,
             dma_row("12/03/2025 07:08:10"),
             dma_row("12/03/2025 07:08:10", sog="9.9"),        # 같은 초의 중복 줄은 처음 것만
             dma_row("12/03/2025 07:07:30"),                   # 시작 60 s 전까지는 남긴다
             dma_row("12/03/2025 07:06:00"),                   # 창 밖
             dma_row("12/03/2025 07:18:11"),                   # 끝 60 s 뒤 + 1 s
             dma_row("12/03/2025 07:09:00", mmsi="219000000"),
             dma_row("not a time")]
    rows = dma_sample.convert(lines, [CARGO], "2025-03-12T07:08:10Z")
    assert [r["timestamp"] for r in rows] == ["2025-03-12T07:07:30Z", "2025-03-12T07:08:10Z"]
    assert rows[1]["sog"] == "8.0"
    assert rows[1]["name"] == "Cargo" and rows[1]["length"] == "88"


def test_convert_names_the_missing_column():
    with pytest.raises(ValueError, match="lat"):
        dma_sample.convert(["# Timestamp,MMSI,SOG\n"], [CARGO], "2025-03-12T07:08:10Z")


def test_flat_chart_has_nothing_to_hit_and_says_so():
    name = SCENARIOS["oresund"]["chart"]
    with open(os.path.join(os.path.dirname(ais.__file__), "charts", f"{name}.json"), encoding="utf-8") as fh:
        assert json.load(fh) == dma_sample.flat_chart(name, ais.SAMPLES["oresund_helsingor"]["origin"])
    chart = environment.get_chart(name)
    assert chart.hazards == [] and (chart.depth > chart.draft).all()
    lat0, lon0 = ais.SAMPLES["oresund_helsingor"]["origin"]
    assert (chart.origin["lat"], chart.origin["lon"]) == (lat0, lon0)
    for x, y in SCENARIOS["oresund"]["route"]:
        dist, _ = chart.hazard_lookup(x, y)
        assert dist > 5000.0


def test_dma_sample_stays_out_of_git_images_and_the_viewer():
    pattern = "python/spoofguard/samples/oresund_*.csv"
    assert pattern in text(".gitignore").splitlines()
    assert pattern in text(".dockerignore").splitlines()
    # 화면은 이 시나리오를 고르게 하지 않고, 서버 api는 요청이 와도 거절한다(test_api.py)
    assert "oresund" not in text("index.html")
    assert not [f for f in glob.glob(os.path.join(ROOT, "src", "*.js")) if "oresund" in text(f)]
    assert not glob.glob(os.path.join(ROOT, "data", "**", "*oresund*"), recursive=True)
    assert SCENARIOS["oresund"]["local"] is True
    assert "oresund" not in CORE
    assert "oresund" not in {p["scenario"] for p in attacks.PRESETS}


def test_precompute_skips_local_scenarios(monkeypatch, tmp_path):
    seen = set()
    monkeypatch.setattr(cli, "simulate", lambda sc, *a, **k: seen.add(sc) or {})
    monkeypatch.setattr(cli, "limit_curve", lambda sc, *a, **k: seen.add(sc) or {})
    monkeypatch.setattr(cli, "to_json", lambda log: "{}")
    monkeypatch.setattr(attacks, "PRESETS", [])
    monkeypatch.setattr(attacks, "catalog", lambda outcomes=False: {})
    cli._precompute(str(tmp_path))
    assert "oresund" not in seen and {"nyc", "sf"} <= seen


def test_missing_sample_says_how_to_make_it(monkeypatch, tmp_path):
    monkeypatch.setattr(ais, "SAMPLE_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="dma_sample"):
        ais.load_sample("oresund_helsingor")


@needs_sample
def test_only_the_straight_cargo_ship_is_replayed():
    trk = scenario_targets("oresund", 1.0, 540)
    assert [m["id"] for m in trk["meta"]] == [CARGO]
    assert trk["aim"]["target"] == CARGO
    assert trk["valid"].all()


@needs_sample
def test_own_ship_gives_way_and_passes_clear_without_attack():
    log = simulate("oresund", "none", 0.0, 3)
    ev = log["runs"]["off"]["events"]
    assert ev["collisionT"] is None and ev["colregViolations"] == 0 and ev["avoidActiveS"] == 0
    assert ev["minRange"] > 220.0
    assert log["runs"]["on"]["events"]["alarmT"] is None
    first = next(f["colreg"] for f in log["runs"]["off"]["frames"] if f["colreg"])
    assert first == [{"targetId": CARGO, "encounter": "crossing_giveway"}]
    assert "지형 자료 없음" in log["meta"]["environment"]["source"]["title"]


@needs_sample
def test_spoof_pulls_the_undetected_ship_toward_the_cargo_ship():
    # 시드 3 시연. 탐지기 없이 시드 30개를 돌리면 24개가 충돌하고 시드 3은 70 m로 비켜 간다.
    log = simulate("oresund", "drift", 1.5, 3)
    off, on = log["runs"]["off"]["events"], log["runs"]["on"]["events"]
    assert off["minRange"] < 100.0 and off["colregViolations"] >= 1 and off["alarmT"] is None
    assert on["alarmT"] is not None and on["collisionT"] is None
    assert on["minRange"] > 220.0 and on["colregViolations"] == 0
