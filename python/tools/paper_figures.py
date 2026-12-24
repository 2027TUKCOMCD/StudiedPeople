#!/usr/bin/env python3
"""원고의 그림을 결과 파일에서 만든다.

  python tools/paper_figures.py
  python -I tools/paper_figures.py --record ../results/jammertest25/raw/gps.csv

그림마다 pgfplots 소스(paper/figures/figN.tex)를 쓰고 tectonic으로 PDF를 만든다. 원고와 같은 조판 도구를
쓰므로 그림 패키지를 새로 깔지 않는다. --no-build를 주면 소스만 쓴다.

입력
  results/resample/sim.json          그림 1. 모의 탐지율과 시드 재표집 구간
  results/threat/bound.json          그림 2. 실측 창의 해역별 탐지율
  results/onboard-cal/onboard.json   그림 3. 항해마다의 오경보율(고정 임계값은 random 프로필의 것)
  --record gps.csv                   그림 4. 기록된 위조 궤적(spoof_replay.py가 읽는 기록). 없으면 건너뛴다.
                                     원점은 송신 앞 조용한 구간의 중앙값이다. 결과 파일은 읽지 않는다.

탐지기의 색과 표식은 그림이 달라도 같다. 색의 순서는 색각 이상 구분 검사를 통과한 것이다
(파랑, 주황, 보라, 초록, 빨강). 흑백 인쇄에서는 표식으로 가른다.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))

from spoofguard import numfmt  # noqa: E402

WIDTH_MM = 127.0                 # NAV.cls의 본문 너비
SERIES = (                       # 결과의 이름, 그림의 이름, 색, 표식
    ("cusum", "CUSUM", "257DE0", "*"),
    ("fused", "Fused", "F47230", "square*"),
    ("ml", "ML", "6A4CE2", "triangle*"),
    ("kalman", "Kalman", "008A17", "diamond*"),
    ("rule", "Rule", "EC4647", "x"),
)
KALMAN = {"random": "kfnis", "channel": "kfnis_ch"}
PROFILE_NAME = {"random": "random", "channel": "channel"}
ZONE_PANELS = (("open", "random", "Open sea"), ("harbor", "channel", "Harbour approach"),
               ("channel", "channel", "Narrow channel"))
VOYAGE_LABEL = {                 # 원고 표 5의 배와 첫날
    "0302616": "Oscar Dyson, 1 Mar 2025", "0302513": "Bell M. Shimada, 1 Feb 2025",
    "0313281": "Pisces, 27 Feb 2026", "0309233": "Gordon Gunter, 1 Oct 2025",
    "0306558": "Henry B. Bigelow, 12 Feb 2025", "0311830": "Oscar Dyson, 14 Jan 2026",
    "0312104": "Oscar Dyson, 23 Jan 2026", "0318487": "Bell M. Shimada, 7 Sep 2026",
    "0313280": "Pisces, 2 Mar 2026", "0307703": "Pisces, 16 Aug 2025",
    "0318582": "Henry B. Bigelow, 9 Sep 2026", "0314981": "Fairweather, 8 May 2026",
}
TARGET = 5.0                     # %, 오경보 목표
MIN_WINDOWS = 80                 # onboard_cal.py가 항해별 범위에 넣는 항해의 창 수
FIRST_HOUR = 3600                # s, 분석 원점(17:00:00)부터 한 시간. 그림은 이 구간을 옅게 그린다
STEP_FIRST, STEP_LATER = 1, 6    # s, 그림 4에 찍는 점의 간격(첫 시간, 그 뒤)
REF_LABEL = r"\node[anchor=south west, font=\scriptsize, black!60, inner sep=1.5pt] at (axis cs:<<x>>,90) {90\%};"

CREDIT = {"fig4": "Data: Mekrache et al. (2026), SimulaMet gnss-nmea-jammertest25 gps.csv, CC BY 4.0."}
CREDIT_LINE = "Data: Mekrache et al. (2026), CC BY 4.0"   # 그림 4 안에 보이는 줄

PREAMBLE = r"""\documentclass[border=1pt]{standalone}
\usepackage[T1]{fontenc}
\usepackage{newtxtext,newtxmath}
\usepackage{pgfplots}
\usepgfplotslibrary{groupplots}
\usetikzlibrary{calc}
\pgfplotsset{compat=1.17}
<<colours>>
\pgfplotsset{
  paper/.style={
    font=\footnotesize,
    tick label style={font=\scriptsize},
    title style={font=\footnotesize, yshift=-1.5mm},
    axis line style={black!55}, tick style={black!55}, tick align=outside, tick pos=left,
    grid=major, grid style={black!10, line width=0.3pt},
    xminorticks=false, yminorticks=false,
    legend style={draw=none, fill=none, font=\scriptsize, legend cell align=left, /tikz/every even column/.append style={column sep=3mm}},
  },
  ref/.style={black!60, dashed, line width=0.6pt},
}
\begin{document}
"""


# --- 조각 ---------------------------------------------------------------------------------------------------

def preamble():
    colours = "\n".join(rf"\definecolor{{{sid}}}{{HTML}}{{{hexa}}}" for sid, _, hexa, _ in SERIES)
    return PREAMBLE.replace("<<colours>>", colours)


def _n(x):
    """좌표에 쓰는 수. 소수 넷째 자리로 한 번만 반올림한다(가운데 값은 올린다)."""
    return numfmt.short(x, 4)


def series_style(sid, mark):
    size = "1.9pt" if mark == "x" else "1.4pt"
    return (f"color={sid}, mark={mark}, mark size={size}, line width=0.8pt, "
            f"mark options={{solid, fill={sid}, line width=0.6pt}}")


def coords(xs, ys, lo=None, hi=None):
    """(x, y)와, 구간이 있으면 위아래 오차 막대."""
    out = []
    for i, (x, y) in enumerate(zip(xs, ys)):
        c = f"({_n(x)},{_n(y)})"
        if lo is not None:
            c += f" += (0,{_n(max(hi[i] - y, 0.0))}) -= (0,{_n(max(y - lo[i], 0.0))})"
        out.append(c)
    return " ".join(out)


def legend_node(name, anchor_tex):
    return rf"\node[anchor=north] at ({anchor_tex}) {{\pgfplotslegendfromname{{{name}}}}};"


# --- 그림 1. 모의 탐지율 ------------------------------------------------------------------------------------

def core_runs(sim):
    """프로필 → 다섯 가상 시나리오의 비교 결과."""
    out = {}
    for r in sim["runs"]:
        if len(r["scenarios"]) == 5:
            out[r["profile"]] = r
    return out


def detect_curve(run, sid):
    """속도, 탐지율(%), 구간의 아래와 위(%)."""
    vid = KALMAN[run["profile"]] if sid == "kalman" else sid
    v = next(x for x in run["variants"] if x["id"] == vid)
    y = [100.0 * d["rate"] for d in v["detect"]]
    lo = [100.0 * d["ci95"][0] for d in v["detect"]]
    hi = [100.0 * d["ci95"][1] for d in v["detect"]]
    return list(run["rates"]), y, lo, hi


def fig1(sim):
    runs = core_runs(sim)
    L = [preamble(), r"\begin{tikzpicture}",
         r"\begin{groupplot}[paper, group style={group size=2 by 1, horizontal sep=5mm, ylabels at=edge left, "
         r"yticklabels at=edge left}, width=67mm, height=55mm, xmode=log, xmin=0.085, xmax=3.5, ymin=0, ymax=104, "
         r"xtick={0.1,0.2,0.3,0.5,0.8,1.2,2,3}, xticklabels={0.1,0.2,0.3,0.5,0.8,1.2,2,3}, "
         r"ytick={0,20,40,60,80,100}, xlabel={Drift speed (m/s)}, ylabel={Detection (\%)}]"]
    for k, profile in enumerate(("random", "channel")):
        run = runs[profile]
        legend = ", legend to name=figonelegend, legend columns=5" if k == 1 else ""
        L.append(rf"\nextgroupplot[title={{({'ab'[k]}) {PROFILE_NAME[profile].capitalize()} profile}}{legend}]")
        L.append(r"\addplot[ref, forget plot] coordinates {(0.085,90) (3.5,90)};")
        if k == 0:
            L.append(REF_LABEL.replace("<<x>>", "0.09"))
        for sid, name, _, mark in SERIES:
            x, y, lo, hi = detect_curve(run, sid)
            L.append(rf"\addplot+[{series_style(sid, mark)}, error bars/.cd, y dir=both, y explicit, "
                     rf"error bar style={{line width=0.4pt}}, error mark options={{rotate=90, mark size=1.1pt, line width=0.4pt}}] "
                     rf"coordinates {{{coords(x, y, lo, hi)}}};")
            if k == 1:
                L.append(rf"\addlegendentry{{{name}}}")
    L += [r"\end{groupplot}", legend_node("figonelegend", r"$(group c1r1.south)!0.5!(group c2r1.south)+(0,-9.5mm)$"),
          r"\end{tikzpicture}", r"\end{document}", ""]
    return "\n".join(L)


# --- 그림 2. 실측 창의 해역별 탐지율 ------------------------------------------------------------------------

def zone_entry(bound, zone, profile):
    return next(e for e in bound["real"] if e["zone"] == zone and e["profile"] == profile)


def fig2(bound):
    rates = list(bound["realRates"])
    L = [preamble(), r"\begin{tikzpicture}",
         r"\begin{groupplot}[paper, group style={group size=3 by 1, horizontal sep=4mm, ylabels at=edge left, "
         r"yticklabels at=edge left}, width=48.5mm, height=50mm, xmin=0.22, xmax=1.58, ymin=0, ymax=104, "
         r"xtick={0.3,0.5,0.8,1,1.2,1.5}, xticklabels={0.3,0.5,0.8,1.0,1.2,1.5}, "
         r"ytick={0,20,40,60,80,100}, xlabel={Injected speed (m/s)}, ylabel={Detection (\%)}]"]
    for k, (zone, profile, name) in enumerate(ZONE_PANELS):
        e = zone_entry(bound, zone, profile)
        legend = ", legend to name=figtwolegend, legend columns=5" if k == 2 else ""
        L.append(rf"\nextgroupplot[title={{({'abc'[k]}) {name}, {PROFILE_NAME[profile]}}}{legend}]")
        L.append(r"\addplot[ref, forget plot] coordinates {(0.22,90) (1.58,90)};")
        if k == 0:
            L.append(REF_LABEL.replace("<<x>>", "0.225"))
        for sid, label, _, mark in SERIES:
            d = e["detectors"][KALMAN[profile] if sid == "kalman" else sid]
            L.append(rf"\addplot+[{series_style(sid, mark)}] coordinates {{{coords(rates, [100.0 * v for v in d['detect']])}}};")
            if k == 2:
                L.append(rf"\addlegendentry{{{label}}}")
    L += [r"\end{groupplot}", legend_node("figtwolegend", r"$(group c2r1.south)+(0,-9.5mm)$"),
          r"\end{tikzpicture}", r"\end{document}", ""]
    return "\n".join(L)


# --- 그림 3. 항해마다의 오경보율 ----------------------------------------------------------------------------

def voyage_rates(onboard, kind="cusum", min_windows=MIN_WINDOWS):
    """[(항해, 창 수, 고정 임계값의 오경보율 %, 지난 6시간 임계값의 오경보율 %)].

    창이 min_windows개 이상인 항해가 앞에 온다. 묶음 안에서는 고정 쪽이 큰 순서다.
    """
    fixed = onboard["rules"]["sim"][kind]["all"]["byVoyage"]
    trail = onboard["rules"]["trail"][kind]["all"]["byVoyage"]
    rows = [(v, int(fixed[v][1]), 100.0 * fixed[v][0] / fixed[v][1], 100.0 * trail[v][0] / trail[v][1]) for v in fixed]
    return sorted(rows, key=lambda r: (r[1] < min_windows, -r[2], r[0]))


def fig3(onboard):
    rows = voyage_rates(onboard)
    n = len(rows)
    big = sum(1 for r in rows if r[1] >= MIN_WINDOWS)
    labels = ", ".join(f"{{{VOYAGE_LABEL.get(v, v)} ({numfmt.fixed(k, 0)})}}" for v, k, _, _ in rows)
    top = _n(5.0 * np.ceil((max(max(r[2], r[3]) for r in rows) + 1.5) / 5.0))
    L = [preamble(), r"\begin{tikzpicture}",
         rf"\begin{{axis}}[paper, clip=false, width=92mm, height=64mm, xmin=0, xmax={top}, "
         rf"ymin=0.4, ymax={n}.6, y dir=reverse, ytick={{1,...,{n}}}, yticklabels={{{labels}}}, ymajorgrids=false, "
         r"xlabel={Windows with a CUSUM alarm and no injection (\%)}, legend to name=figthreelegend, legend columns=2]",
         rf"\addplot[ref, forget plot] coordinates {{({_n(TARGET)},0.4) ({_n(TARGET)},{n}.6)}};",
         rf"\node[anchor=south, font=\scriptsize, black!60, inner sep=1.5pt] at (axis cs:{_n(TARGET)},0.4) {{5\% target}};"]
    if 0 < big < n:
        L += [rf"\addplot[black!55, line width=0.4pt, forget plot] coordinates {{(0,{big}.5) ({top},{big}.5)}};",
              rf"\node[anchor=north west, font=\scriptsize, black!60, inner sep=2pt] at (axis cs:{_n(TARGET + 0.6)},{big}.5) "
              rf"{{Fewer than {MIN_WINDOWS} windows}};"]
    for i, (_, _, a, b) in enumerate(rows, start=1):
        L.append(rf"\addplot[black!35, line width=0.8pt, forget plot] coordinates {{({_n(a)},{i}) ({_n(b)},{i})}};")
    L += [rf"\addplot[only marks, color=cusum, mark=o, mark size=2pt, line width=0.8pt] coordinates "
          rf"{{{' '.join(f'({_n(a)},{i})' for i, (_, _, a, _) in enumerate(rows, start=1))}}};",
          r"\addlegendentry{Fixed threshold (random profile)}",
          rf"\addplot[only marks, color=cusum, mark=*, mark size=2pt, mark options={{fill=cusum}}] coordinates "
          rf"{{{' '.join(f'({_n(b)},{i})' for i, (_, _, _, b) in enumerate(rows, start=1))}}};",
          r"\addlegendentry{Trailing 6 h threshold}",
          r"\end{axis}", legend_node("figthreelegend", r"$(current axis.south)+(0,-9.5mm)$"),
          r"\end{tikzpicture}", r"\end{document}", ""]
    return "\n".join(L)


# --- 그림 4. 기록된 위조 궤적 -------------------------------------------------------------------------------

def track_panels(rec, quiet, onset, first_hour=FIRST_HOUR, step_first=1, step_later=6):
    """수신기 → 참 위치를 원점으로 한 (첫 시간의 점, 그 뒤의 점). 점은 (동, 북) m다.

    rec: 수신기 → {"e", "n"} 1초 열. quiet: 조용한 구간의 (처음, 끝) 초. onset: 송신 시작 초.
    """
    out = {}
    for m, r in rec.items():
        e, n = np.asarray(r["e"], dtype=float), np.asarray(r["n"], dtype=float)
        q = slice(quiet[0], quiet[1])
        e0, n0 = np.nanmedian(e[q]), np.nanmedian(n[q])
        first = np.stack([e[onset:onset + first_hour:step_first] - e0, n[onset:onset + first_hour:step_first] - n0], axis=1)
        later = np.stack([e[onset + first_hour::step_later] - e0, n[onset + first_hour::step_later] - n0], axis=1)
        out[m] = (first[np.isfinite(first).all(axis=1)], later[np.isfinite(later).all(axis=1)])
    return out


def view_box(panels, pad=30.0, grid=20.0):
    """그 뒤의 점의 0.5%~99.5%에 여백을 둔 범위(동의 처음과 끝, 북의 처음과 끝). 원점도 담는다.

    동떨어진 점 몇 개가 범위를 키우지 않게 백분위수를 쓴다. 범위 밖에 남은 점의 수는 fig4가 그림에 적는다.
    """
    pts = np.concatenate([p[1] for p in panels.values()] + [np.zeros((1, 2))])
    lo = np.floor((np.percentile(pts, 0.5, axis=0) - pad) / grid) * grid
    hi = np.ceil((np.percentile(pts, 99.5, axis=0) + pad) / grid) * grid
    return float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1])


def outside(pts, box):
    """범위 밖에 있는 점을 가리는 참거짓 열."""
    x0, x1, y0, y1 = box
    return ~((pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1))


def fig4(panels, step_first=1, step_later=6):
    box = x0, x1, y0, y1 = view_box(panels)
    grey = "only marks, mark=*, mark size=0.55pt, color=black!38"
    L = [preamble(), r"\begin{tikzpicture}",
         rf"\begin{{groupplot}}[paper, group style={{group size=2 by 1, horizontal sep=5mm, ylabels at=edge left, "
         rf"yticklabels at=edge left}}, width=67mm, axis equal image, xmin={_n(x0)}, xmax={_n(x1)}, ymin={_n(y0)}, ymax={_n(y1)}, "
         r"xtick distance=100, ytick distance=100, xlabel={East (m)}, ylabel={North (m)}]"]
    for k, m in enumerate(sorted(panels)):
        first, later = panels[m]
        inside, lost = ~outside(first, box), outside(later, box)
        legend = ", legend to name=figfourlegend, legend columns=3" if k == len(panels) - 1 else ""
        L.append(rf"\nextgroupplot[title={{({'ab'[k]}) Module {m}}}{legend}]")
        if inside.any():
            L.append(rf"\addplot[{grey}, legend image post style={{mark size=1.5pt}}] coordinates "
                     rf"{{{' '.join(f'({_n(a)},{_n(b)})' for a, b in first[inside])}}};")
        else:                                                # 그릴 점이 없으면 범례의 자리만 둔다
            L.append(rf"\addlegendimage{{{grey}, mark size=1.5pt}}")
        L.append(r"\addplot[only marks, mark=*, mark size=0.55pt, color=black, legend image post style={mark size=1.5pt}] coordinates "
                 rf"{{{' '.join(f'({_n(a)},{_n(b)})' for a, b in later)}}};")
        L.append(r"\addplot[only marks, mark=+, mark size=3.2pt, line width=1pt, color=rule] coordinates {(0,0)};")
        if k == len(panels) - 1:
            L.append(rf"\legend{{First hour (every {step_first} s), Second and third hours (every {step_later} s), "
                     r"Position before transmission (origin)}")
        notes = []
        if not inside.all():
            notes.append(f"{int((~inside).sum())} of {int(inside.size)} first-hour points lie outside")
        if lost.any():
            notes.append(f"{int(lost.sum())} of {int(lost.size)} later points lie outside")
        if notes:
            L.append(rf"\node[anchor=south west, align=left, font=\scriptsize, black!60, inner sep=2pt] at (rel axis cs:0.02,0.01) "
                     rf"{{{(chr(92) * 2).join(notes)}}};")
    L += [r"\end{groupplot}",
          legend_node("figfourlegend", r"$(group c1r1.south)!0.5!(group c2r1.south)+(0,-9.5mm)$"),
          r"\node[anchor=north, font=\scriptsize, black!60] at ($(group c1r1.south)!0.5!(group c2r1.south)+(0,-14.5mm)$) "
          rf"{{{CREDIT_LINE}}};",
          r"\end{tikzpicture}", r"\end{document}", ""]
    return "\n".join(L)


# --- 쓰기와 조판 --------------------------------------------------------------------------------------------

def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def header(name):
    """그림 소스의 첫 줄들. 만든 도구와, 남의 자료를 그린 그림이면 그 출처."""
    lines = ["% Written by python/tools/paper_figures.py. Edit the tool, not this file."]
    if name in CREDIT:
        lines.append("% " + CREDIT[name])
    return "\n".join(lines) + "\n"


def stale_pdf(out_dir, name):
    """다시 만들지 않은 figN.pdf가 폴더에 남아 있는가."""
    return os.path.exists(os.path.join(out_dir, name + ".pdf"))


def build(out_dir, name, tectonic):
    """figN.tex를 PDF로 만든다. 도구가 없으면 False."""
    if not tectonic:
        return False
    r = subprocess.run([tectonic, name + ".tex"], cwd=out_dir, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"{name}.tex를 조판하지 못했습니다:\n{r.stderr[-2000:]}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=os.path.join(ROOT, "results"), help="결과 폴더")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "paper", "figures"), help="그림을 쓰는 폴더")
    ap.add_argument("--record", help="그림 4에 쓰는 gps.csv")
    ap.add_argument("--no-build", action="store_true", help="소스만 쓰고 PDF는 만들지 않는다")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    figs = {"fig1": fig1(_load(os.path.join(a.results, "resample", "sim.json"))),
            "fig2": fig2(_load(os.path.join(a.results, "threat", "bound.json"))),
            "fig3": fig3(_load(os.path.join(a.results, "onboard-cal", "onboard.json")))}
    if a.record:
        import spoof_replay as sr
        rec = sr.load_record(a.record)
        figs["fig4"] = fig4(track_panels(rec, sr.QUIET, sr.ONSET, step_first=STEP_FIRST, step_later=STEP_LATER),
                            step_first=STEP_FIRST, step_later=STEP_LATER)
    tectonic = None if a.no_build else (shutil.which("tectonic") or ("/opt/homebrew/bin/tectonic" if os.path.exists("/opt/homebrew/bin/tectonic") else None))
    for name, tex in figs.items():
        with open(os.path.join(a.out, name + ".tex"), "w", encoding="ascii") as f:
            f.write(header(name) + tex)
        built = build(a.out, name, tectonic)
        print(f"{name}: {'tex와 pdf' if built else 'tex'}를 썼습니다")
        if not built and stale_pdf(a.out, name):
            print(f"  경고: {name}.pdf는 다시 만들지 않았습니다. 폴더의 PDF는 예전 것일 수 있습니다")
    if not a.record:
        print("fig4: --record가 없어 건너뛰었습니다")
        if stale_pdf(a.out, "fig4"):
            print("  경고: fig4.tex와 fig4.pdf는 그대로 두었습니다. 예전 것일 수 있습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
