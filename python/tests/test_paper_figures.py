"""tools/paper_figures.py: 원고의 그림. 결과 파일 없이 만든 입력으로 시험한다."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import paper_figures as pf  # noqa: E402

RATES = [0.1, 0.5, 1.0]
IDS = ("rule", "cusum", "fused", "ml", "kfnis", "kfnis_ch")


def sim(profile, base):
    variants = [{"id": v, "detect": [{"rate": min(1.0, base + 0.1 * k + 0.3 * j), "k": 0, "n": 10,
                                      "ci95": [base + 0.3 * j, min(1.0, base + 0.2 + 0.3 * j)]} for j in range(3)]}
                for k, v in enumerate(IDS)]
    return {"profile": profile, "scenarios": list("abcde"), "rates": RATES, "variants": variants}


def sim_json():
    geo = dict(sim("random", 0.0), scenarios=["x", "y"])
    return {"runs": [sim("random", 0.1), sim("channel", 0.0), geo]}


def bound_json():
    def entry(zone, profile):
        kal = pf.KALMAN[profile]
        return {"zone": zone, "profile": profile,
                "detectors": {d: {"detect": [0.2, 0.6, 0.95]} for d in ("rule", "cusum", "fused", "ml", kal)}}
    return {"realRates": [0.3, 0.5, 0.8], "real": [entry(z, p) for z in ("open", "harbor", "channel") for p in ("random", "channel")]}


def onboard_json():
    fixed = {"0302616": [147, 663], "0314981": [3, 458], "0312104": [5, 16], "0302513": [10, 769]}
    trail = {"0302616": [42, 663], "0314981": [12, 458], "0312104": [4, 16], "0302513": [37, 769]}
    return {"rules": {"sim": {"cusum": {"all": {"byVoyage": fixed}}}, "trail": {"cusum": {"all": {"byVoyage": trail}}}}}


def balanced(tex):
    return tex.count("{") == tex.count("}") and tex.count(r"\begin{") == tex.count(r"\end{")


def test_number_is_rounded_once_and_trimmed():
    assert pf._n(90.40004) == "90.4"
    assert pf._n(5.0) == "5"
    assert pf._n(-0.00001) == "0"
    assert pf._n(0.03125) == "0.0313" and pf._n(31.25) == "31.25"   # 가운데 값은 올린다


def test_coords_write_asymmetric_error_bars():
    c = pf.coords([0.4], [90.4], [88.0], [92.5])
    assert c == "(0.4,90.4) += (0,2.1) -= (0,2.4)"
    assert pf.coords([1, 2], [3, 4]) == "(1,3) (2,4)"


def test_core_runs_take_the_five_scenario_runs():
    runs = pf.core_runs(sim_json())
    assert set(runs) == {"random", "channel"}
    assert all(len(r["scenarios"]) == 5 for r in runs.values())


def test_kalman_curve_follows_the_profile():
    runs = pf.core_runs(sim_json())
    _, y_random, _, _ = pf.detect_curve(runs["random"], "kalman")
    _, y_channel, lo, hi = pf.detect_curve(runs["channel"], "kalman")
    assert np.allclose(y_random, [50.0, 80.0, 100.0])       # kfnis는 다섯째
    assert np.allclose(y_channel, [50.0, 80.0, 100.0])      # kfnis_ch는 여섯째, 바탕이 0.1 낮다
    assert np.allclose(lo, [0.0, 30.0, 60.0]) and np.allclose(hi, [20.0, 50.0, 80.0])


def test_voyage_rates_put_small_voyages_last():
    rows = pf.voyage_rates(onboard_json())
    assert [r[0] for r in rows] == ["0302616", "0302513", "0314981", "0312104"]
    assert np.isclose(rows[0][2], 100.0 * 147 / 663) and np.isclose(rows[0][3], 100.0 * 42 / 663)
    assert rows[-1][1] == 16


def test_track_panels_centre_on_the_quiet_position():
    n = 600
    e = np.full(n, 10.0)
    north = np.full(n, -5.0)
    e[200:] += np.arange(n - 200) * 0.3
    e[250] = np.nan
    panels = pf.track_panels({1: {"e": e, "n": north}}, quiet=(100, 200), onset=200, first_hour=100, step_first=1, step_later=2)
    first, later = panels[1]
    assert first.shape == (99, 2)                            # 빠진 초 하나를 뺀다
    assert np.allclose(first[0], [0.0, 0.0])
    assert later.shape == (150, 2) and np.isclose(later[0, 0], 30.0)
    x0, x1, y0, y1 = pf.view_box(panels)
    assert x0 <= 0.0 and x1 >= later[:, 0].max() - 1.0 and y0 < 0.0 < y1


def test_figures_are_balanced_ascii_tex():
    panels = {1: (np.array([[0.0, 0.0], [900.0, 5.0]]), np.array([[10.0, 0.0], [20.0, 5.0]])),
              2: (np.array([[1.0, 1.0]]), np.array([[15.0, 2.0]]))}
    for tex in (pf.fig1(sim_json()), pf.fig2(bound_json()), pf.fig3(onboard_json()), pf.fig4(panels)):
        tex.encode("ascii")
        assert balanced(tex)
        assert tex.rstrip().endswith(r"\end{document}")


def test_every_detector_keeps_its_colour_and_mark():
    one, two = pf.fig1(sim_json()), pf.fig2(bound_json())
    for sid, name, hexa, mark in pf.SERIES:
        assert rf"\definecolor{{{sid}}}{{HTML}}{{{hexa}}}" in one
        assert f"color={sid}, mark={mark}," in one and f"color={sid}, mark={mark}," in two
        assert rf"\addlegendentry{{{name}}}" in one


def test_fig3_marks_the_small_voyages_and_fig4_counts_points_outside():
    three = pf.fig3(onboard_json())
    assert "Fewer than 80 windows" in three
    assert "(0,3.5)" in three                                # 큰 항해 셋 아래의 가름선
    assert "Oscar Dyson, 1 Mar 2025 (663)" in three
    panels = {1: (np.array([[0.0, 0.0], [900.0, 5.0]]), np.array([[10.0, 0.0], [20.0, 5.0]]))}
    four = pf.fig4(panels)
    assert "1 of 2 first-hour points lie outside" in four and "later points lie outside" not in four
    assert "Fixed threshold (random profile)" in three
    assert "First hour (every 1 s), Second and third hours (every 6 s), Position before transmission (origin)}" in four
    assert pf.CREDIT_LINE in four


def test_fig4_invents_no_point_and_counts_clipped_later_points():
    far = np.array([[900.0, 5.0], [950.0, 5.0]])
    later = np.concatenate([np.tile([[10.0, 0.0], [20.0, 5.0]], (300, 1)), [[5000.0, 0.0]]])
    four = pf.fig4({1: (far, later)})
    assert "2 of 2 first-hour points lie outside" in four and "1 of 601 later points lie outside" in four
    assert four.count("coordinates {(0,0)}") == 1            # 송신 앞의 위치 표식 하나뿐이다
    assert r"\addlegendimage{only marks, mark=*, mark size=0.55pt, color=black!38, mark size=1.5pt}" in four
    assert balanced(four)


def test_main_warns_about_a_pdf_it_did_not_rebuild(tmp_path, capsys):
    import json
    res = tmp_path / "results"
    for sub, name, data in (("resample", "sim.json", sim_json()), ("threat", "bound.json", bound_json()),
                            ("onboard-cal", "onboard.json", onboard_json())):
        (res / sub).mkdir(parents=True)
        (res / sub / name).write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "figures"
    out.mkdir()
    (out / "fig2.pdf").write_bytes(b"old")
    (out / "fig4.pdf").write_bytes(b"old")
    assert pf.main(["--results", str(res), "-o", str(out), "--no-build"]) == 0
    said = capsys.readouterr().out
    assert "fig2.pdf는 다시 만들지 않았습니다" in said and "fig1.pdf는 다시 만들지 않았습니다" not in said
    assert "fig4.tex와 fig4.pdf는 그대로 두었습니다" in said
    assert (out / "fig1.tex").exists() and not (out / "fig4.tex").exists()


def test_header_names_the_tool_and_credits_the_recorded_data():
    assert pf.header("fig1").count("\n") == 1 and "paper_figures.py" in pf.header("fig1")
    assert "CC BY 4.0" in pf.header("fig4") and all(line.startswith("%") for line in pf.header("fig4").splitlines())
