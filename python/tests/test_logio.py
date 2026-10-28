import copy
import importlib.util
import json
import os
import subprocess
import sys

import pytest

from spoofguard import DEFAULT_SEED, logio, simulate

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(ROOT, "tests", "web", "unit", "fixtures")


def _load_fixtures():
    spec = importlib.util.spec_from_file_location("make_fixtures", os.path.join(FIX, "make_fixtures.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mf = _load_fixtures()


@pytest.fixture(scope="module")
def real_log():
    return simulate("headon", "drift", 1.5, DEFAULT_SEED)


# ── upgrade ──────────────────────────────────────────────

def test_upgrade_moves_v1_target_into_targets():
    v1 = mf.v1_small()
    before = copy.deepcopy(v1)
    log = logio.upgrade(v1)
    assert v1 == before  # 입력은 그대로
    assert log["schema"] == logio.SCHEMA
    assert log["meta"]["targets"] == [{"id": "T1", "name": "타선", "source": "synthetic", "mmsi": None, "length": 40}]
    assert log["meta"]["origin"] is None and log["meta"]["avoidance"]["enabled"] is False
    for k in ("off", "on"):
        run = log["runs"][k]
        assert run["eventLog"] == []
        assert set(logio.SUMMARY_KEYS) <= set(run["events"])
        f = run["frames"][0]
        assert "target" not in f
        assert f["targets"][0]["id"] == "T1" and f["targets"][0]["valid"] is True
        assert f["m"]["nearestId"] == "T1"
        assert f["avoid"] == {"active": False, "targetId": None, "cmdHdg": None}
        assert f["colreg"] == []
    assert logio.validate(log) == []
    assert logio.upgrade(log) == log  # 두 번 올려도 같다


def test_upgrade_fills_speed_summary_and_after_from_frames():
    log = logio.upgrade(mf.v1_small())
    on = log["runs"]["on"]
    ev = on["events"]  # on 실행에는 요약이 없었다 → 프레임에서 계산
    assert ev["alarmT"] == 12 and ev["collisionT"] == 11 and ev["collisionTargetId"] == "T1"
    frames = on["frames"]
    assert frames[0]["targets"][0]["sog"] == 5.0          # 앞뒤 위치 차이로 계산
    assert frames[-1]["targets"][0]["sog"] == 0.0         # 충돌 후 멈춤
    assert [f["after"] for f in frames] == [f["t"] > 11 for f in frames]
    off = log["runs"]["off"]["events"]  # 있던 요약값은 그대로, 빠진 키만 덧붙인다
    assert list(off)[:6] == ["alarmT", "exceedT", "collisionT", "minRange", "minRangeT", "maxXte"]
    assert off["collisionT"] == 13.0 and off["collisionTargetId"] == "T1"


def test_upgrade_rejects_unusable_logs():
    with pytest.raises(ValueError, match="runs.off와 runs.on"):
        logio.upgrade({"meta": {}, "runs": {"off": {"frames": []}}})
    with pytest.raises(ValueError, match="스키마"):
        logio.upgrade({"schema": "spoofguard.log/9", "runs": {}})


def test_simulator_output_is_valid_v2(real_log):
    log = logio.upgrade(real_log)
    assert logio.validate(log) == []
    n = len(log["runs"]["off"]["frames"])
    assert n == round(log["meta"]["duration"] / log["meta"]["dt"]) + 1


def test_precomputed_replays_upgrade_cleanly():
    folder = os.path.join(ROOT, "data", "replay")
    names = sorted(os.listdir(folder))[:3] if os.path.isdir(folder) else []
    if not names:
        pytest.skip("data/replay가 없습니다")
    for name in names:
        log = logio.load(os.path.join(folder, name))
        assert logio.validate(log) == [], name


# ── validate ─────────────────────────────────────────────

def _broken(fn):
    log = json.loads(logio.to_json(mf.v2_multi()))
    fn(log)
    return log


def _set(path, value):
    def fn(log):
        node = log
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    return fn


BROKEN = [
    (_set(["runs", "on", "frames", 5, "t"], 1.0), "시간이 늘지 않습니다"),
    (lambda log: log["runs"]["on"]["frames"].pop(), "프레임 수가 다릅니다"),
    (_set(["runs", "off", "frames", 3, "targets", 0, "id"], "T9"), "meta.targets에 없는 타선 id"),
    (lambda log: log["runs"]["off"]["frames"][2].pop("own"), "own: 객체가 없습니다"),
    (_set(["runs", "off", "frames", 2, "det", "residual"], "12"), "det.residual: 숫자가 아닙니다"),
    (_set(["runs", "off", "frames", 2, "det", "nav"], "ins"), "det.nav"),
    (_set(["runs", "off", "frames", 2, "targets", 0, "valid"], "yes"), "valid: true/false"),
    (_set(["runs", "off", "frames", 2, "colreg", 0, "encounter"], "sideways"), "조우 유형"),
    (_set(["runs", "off", "frames", 2, "avoid", "targetId"], "T7"), "avoid.targetId"),
    (_set(["runs", "off", "eventLog", 1, "t"], 0.2), "시간순이 아닙니다"),
    (_set(["runs", "off", "events", "minRange"], "가깝다"), "events.minRange"),
    (_set(["runs", "off", "events", "collisionTargetId"], "T8"), "events.collisionTargetId"),
    (_set(["meta", "dt"], 0), "meta.dt"),
    (_set(["meta", "source"], "ftp"), "meta.source"),
    (_set(["meta", "targets", 1, "id"], "T1"), "같은 id가 두 번"),
    (lambda log: log.pop("schema"), "schema"),
    (lambda log: log["runs"].pop("on"), "runs.on"),
]


@pytest.mark.parametrize("breaker,expected", BROKEN)
def test_validate_catches_broken_logs(breaker, expected):
    errors = logio.validate(_broken(breaker))
    assert errors, expected
    assert any(expected in e for e in errors), errors


def test_validate_groups_repeated_problems_and_flags_raw_v1():
    log = _broken(lambda log: [f["det"].update(alarm="no") for f in log["runs"]["off"]["frames"]])
    errors = logio.validate(log)
    assert len(errors) == 1 and "같은 문제 20건" in errors[0]
    raw = logio.validate(mf.v1_small())
    assert any("schema" in e for e in raw) and any("v1 형식 target" in e for e in raw)
    assert logio.validate([]) == ["로그가 JSON 객체가 아닙니다"]


# ── NDJSON ───────────────────────────────────────────────

@pytest.mark.parametrize("name", ["v1_small", "v2_multi", "real"])
def test_ndjson_round_trip(name, real_log):
    src = real_log if name == "real" else getattr(mf, name)()
    text = logio.to_ndjson(src)
    assert logio.read_ndjson(text) == logio.upgrade(src)
    msgs = [json.loads(line) for line in text.splitlines()]
    assert msgs[0]["type"] == "meta" and msgs[0]["schema"] == logio.SCHEMA
    assert msgs[-1]["type"] == "end" and set(msgs[-1]["runs"]) == {"off", "on"}
    steps = [m for m in msgs if m["type"] == "step"]
    assert len(steps) == len(logio.upgrade(src)["runs"]["off"]["frames"])
    assert all(m["t"] == m["off"]["t"] == m["on"]["t"] for m in steps)


def test_events_are_interleaved_at_their_time():
    msgs = list(logio.iter_messages(mf.v2_multi()))
    last_t = None
    seen = []
    for m in msgs:
        if m["type"] == "step":
            last_t = m["t"]
        elif m["type"] == "event":
            seen.append((m["run"], m["event"]["type"]))
            if m["event"]["t"] <= 9.5:
                assert last_t is not None and m["event"]["t"] <= last_t < m["event"]["t"] + 0.5
    # 마지막 프레임 뒤의 사건(t=99)은 end 바로 앞에 나온다
    assert msgs[-2] == {"type": "event", "run": "off", "event": mf.v2_multi()["runs"]["off"]["eventLog"][-1]}
    assert seen.count(("on", "alarm")) == 1 and len(seen) == 7


def test_truncated_stream_is_still_a_log():
    full = logio.to_ndjson(mf.v2_multi())
    lines = full.split("\n")
    cut = "\n".join(lines[:12]) + "\n" + lines[12][:40]  # end 없음 + 마지막 줄이 잘림
    log = logio.read_ndjson(cut)
    n = sum(1 for line in lines[:12] if '"type":"step"' in line)
    assert len(log["runs"]["off"]["frames"]) == n == len(log["runs"]["on"]["frames"])
    assert log["runs"]["on"]["events"]["alarmT"] is None  # 경보(t=4) 전에 끊겼다
    assert log["runs"]["off"]["eventLog"] == [{"t": 1.0, "type": "spoof_start"}, {
        "t": 3.0, "type": "avoid_start", "targetId": "T2", "encounter": "crossing_giveway", "cmdHdg": 35}]
    assert logio.validate(log) == []
    with pytest.raises(ValueError, match="2번째 줄"):
        logio.read_ndjson(lines[0] + "\n{망가진 줄\n" + lines[1] + "\n")
    with pytest.raises(ValueError, match="meta"):
        logio.read_ndjson('{"type":"hello"}\n')


def test_read_ndjson_accepts_whole_log_and_v1_frames():
    v1 = mf.v1_small()
    assert logio.read_ndjson(json.dumps(v1, ensure_ascii=False)) == logio.upgrade(v1)
    lines = [json.dumps({"type": "meta", "meta": v1["meta"]})]
    for fo, fn in zip(v1["runs"]["off"]["frames"], v1["runs"]["on"]["frames"]):
        lines.append(json.dumps({"type": "step", "t": fo["t"], "off": fo, "on": fn}))
    log = logio.read_ndjson("\n".join(lines))
    assert log["runs"]["on"]["frames"][3]["targets"][0]["id"] == "T1"
    assert logio.validate(log) == []


# ── CSV ──────────────────────────────────────────────────

def test_csv_columns_and_values():
    text = logio.to_csv(mf.v2_multi(), "both")
    rows = text.splitlines()
    tgt = [f"tgt_{i}_{c}" for i in ("T1", "T2", "440123456") for c in ("x", "y", "hdg", "sog", "valid")]
    assert rows[0].split(",") == list(logio.CSV_COLUMNS) + tgt
    assert len(rows) == 1 + 2 * 20 and text.endswith("\n")
    first = dict(zip(rows[0].split(","), rows[1].split(",")))
    assert first["run"] == "off" and first["t"] == "0" and first["own_sog"] == "6"   # 6.0 → "6"
    assert first["alarm"] == "0" and first["nav"] == "gps" and first["tgt_440123456_valid"] == "0"
    assert first["tgt_440123456_x"] == ""
    last = dict(zip(rows[0].split(","), rows[-1].split(",")))
    assert last["run"] == "on" and last["t"] == "9.5" and last["tgt_T2_x"] == "" and last["tgt_T2_valid"] == "0"
    on = logio.to_csv(mf.v2_multi(), "on").splitlines()
    assert len(on) == 21 and all(r.startswith("on,") for r in on[1:])
    with pytest.raises(ValueError):
        logio.to_csv(mf.v2_multi(), "middle")


def test_csv_of_v1_log_and_quoting():
    rows = logio.to_csv(mf.v1_small(), "off").splitlines()
    assert rows[0].endswith("after,tgt_T1_x,tgt_T1_y,tgt_T1_hdg,tgt_T1_sog,tgt_T1_valid")
    edge = logio.to_csv(mf.edge(), "off").splitlines()
    assert '"tgt_A,""1""_x"' in edge[0]
    assert edge[1].split(",")[10] == "1e-7" and ",1e+21," in edge[3]


def test_curve_csv():
    rows = logio.curve_to_csv(mf.curve()).splitlines()
    assert rows[0].split(",") == list(logio.CURVE_CSV_COLUMNS)
    assert len(rows) == 1 + 2 * 3
    assert rows[4] == "headon,35,0.5,0,,0.5,1,0.75,1,0,,"          # 예전 곡선: variant 빈칸


def test_shared_fixtures_match_logio():
    """tests/web/unit/fixtures는 logfmt.js 검사의 기준이다. 다르면 make_fixtures.py로 다시 만든다."""
    for name, text in mf.build().items():
        with open(os.path.join(FIX, name), encoding="utf-8", newline="") as fh:
            assert fh.read() == text, f"{name}: make_fixtures.py를 다시 돌려야 합니다"


# ── 명령줄 ───────────────────────────────────────────────

def test_cli_convert_and_validate(tmp_path, capsys):
    src = tmp_path / "v1.json"
    src.write_text(json.dumps(mf.v1_small(), ensure_ascii=False), encoding="utf-8")
    nd, csv, js = tmp_path / "a.ndjson", tmp_path / "a.csv", tmp_path / "a.json"
    assert logio.main(["convert", str(src), "--to", "ndjson", "-o", str(nd)]) == 0
    assert logio.main(["convert", str(nd), "--to", "csv", "--run", "on", "-o", str(csv)]) == 0
    assert logio.main(["convert", str(nd), "--to", "json", "-o", str(js)]) == 0
    assert json.loads(js.read_text(encoding="utf-8")) == logio.upgrade(mf.v1_small())
    assert csv.read_text(encoding="utf-8") == logio.to_csv(mf.v1_small(), "on")
    capsys.readouterr()

    assert logio.main(["validate", str(nd)]) == 0
    assert "검사 통과" in capsys.readouterr().out
    assert logio.main(["validate", str(src)]) == 0
    assert "v1 로그" in capsys.readouterr().out

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_broken(lambda log: log["runs"]["on"]["frames"].pop())), encoding="utf-8")
    assert logio.main(["validate", str(bad)]) == 1
    assert "프레임 수가 다릅니다" in capsys.readouterr().out
    assert logio.main(["validate", str(tmp_path / "없음.json")]) == 2

    curve = tmp_path / "curve.json"
    curve.write_text(json.dumps(mf.curve()), encoding="utf-8")
    assert logio.main(["convert", str(curve), "--to", "csv", "-o", str(tmp_path / "c.csv")]) == 0
    assert (tmp_path / "c.csv").read_text(encoding="utf-8") == logio.curve_to_csv(mf.curve())


def test_cli_runs_as_module(tmp_path):
    src = tmp_path / "v2.json"
    src.write_text(json.dumps(mf.v2_multi()), encoding="utf-8")
    run = lambda *args: subprocess.run([sys.executable, "-m", "spoofguard.logio", *args], cwd=os.path.join(ROOT, "python"),
                                       capture_output=True, text=True, timeout=60)
    ok = run("validate", str(src))
    assert ok.returncode == 0, ok.stderr
    out = run("convert", str(src), "--to", "csv", "--run", "off")
    assert out.returncode == 0 and out.stdout == logio.to_csv(mf.v2_multi(), "off")


def test_curve_csv_with_detector_variants():
    from spoofguard import limit_curve
    curve = limit_curve("headon", seeds=4, rates=[0.5, 1.5])
    rows = logio.curve_to_csv(curve).strip().split("\n")
    assert len(rows) == 1 + len(curve["meta"]["variants"]) * 2
    assert {r.split(",")[-1] for r in rows[1:]} == {v["id"] for v in curve["meta"]["variants"]}
