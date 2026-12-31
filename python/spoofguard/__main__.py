"""명령줄 실행.

    python -m spoofguard export --scenario crossing --spoof jump -o log.json
    python -m spoofguard sweep --scenario headon --seeds 100 -o curve.json
    python -m spoofguard experiment experiments/quick.json -o results/quick
    python -m spoofguard serve --port 8766                 # WebSocket 실시간 스트리밍
    python -m spoofguard log convert log.json --to ndjson -o log.ndjson
    python -m spoofguard compare --seeds 200 -o results/compare
    python -m spoofguard bench --plugin mypkg.mydet:MyDetector -o results/bench   # 탐지기 플러그인 비교
    python -m spoofguard ml dataset -o results/ml/dataset.npz && python -m spoofguard ml train results/ml/dataset.npz
    python -m spoofguard precompute ../data
    python -m spoofguard api --host 0.0.0.0 --port 8000      # 세 계층 backend: HTTP·WebSocket api
    python -m spoofguard worker                              # 세 계층 backend: 작업 큐 worker
    python -m spoofguard db migrate | import results/quick   # DB 스키마, 명령줄 실험 결과 가져오기
"""
import argparse
import json
import os
import sys
import time

from . import DEFAULT_SEED, SCENARIOS, SPOOF_TYPES, limit_curve, simulate, to_json
from .sim import BASIC_SPOOFS

# 다른 모듈에 맡기는 하위 명령: 이름 → (모듈, 설명). 모듈은 쓸 때만 불러온다(서버는 websockets가 필요).
DELEGATED = {
    "experiment": ("experiments", "실험 설정(JSON)대로 여러 조건을 한꺼번에 돌리고 결과 파일을 쓴다"),
    "serve": ("server", "WebSocket으로 시뮬레이션을 실시간 스트리밍한다"),
    "log": ("logio", "로그를 검증하거나 JSON·NDJSON·CSV로 바꾼다"),
    "calibrate": ("calibrate", "오경보 예산으로 탐지기 임계값을 고른다(detector_params.json)"),
    "compare": ("compare", "같은 시드로 기본 탐지기 5종 또는 잔차별 CUSUM 3종(--residuals)을 비교한다"),
    "attacks": ("attacks", "가상 공격자: 공격 방식(GPS 위조·재밍·AIS 위조)별 탐지기 평가와 공격 시나리오 카탈로그"),
    "ml": ("ml", "ML 탐지기: 데이터셋(ml dataset)을 만들고 로지스틱 회귀를 학습한다(ml train → ml_model.json)"),
    "bench": ("plugins", "탐지기 플러그인을 보정하고 내장 탐지기와 같은 시드로 비교한다(docs/plugins.md)"),
    "api": ("api.cli:serve", "세 계층 backend의 api 서버(FastAPI). 짧은 계산·작업 접수·통계·WebSocket"),
    "worker": ("worker", "세 계층 backend의 작업 큐 worker(실험·비교·공격 평가·학습·보정)"),
    "db": ("api.cli:db_main", "DB 스키마 적용(db migrate), 명령줄 실험 결과 가져오기(db import <폴더>)"),
}


def _write(text, path):
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)


def _precompute(outdir):
    os.makedirs(os.path.join(outdir, "replay"), exist_ok=True)
    os.makedirs(os.path.join(outdir, "curve"), exist_ok=True)
    for sc in SCENARIOS:
        if SCENARIOS[sc].get("local"):
            continue
        for sp in BASIC_SPOOFS:
            _write(to_json(simulate(sc, sp, 1.5, DEFAULT_SEED, avoidance=True)),
                   os.path.join(outdir, "replay", f"{sc}-{sp}.json"))
            _write(to_json(simulate(sc, sp, 1.5, DEFAULT_SEED, avoidance=False)),
                   os.path.join(outdir, "replay", f"{sc}-{sp}-noavoid.json"))
        _write(to_json(limit_curve(sc)), os.path.join(outdir, "curve", f"{sc}.json"))
        print(f"  {sc} 완료", file=sys.stderr)
    # 공격 시나리오: 기본 위조가 아닌 것만 리플레이를 더 만들고(회피 켬), 카탈로그를 쓴다
    from . import attacks

    for p in attacks.PRESETS:
        if p["spoof"] not in BASIC_SPOOFS:
            _write(to_json(simulate(p["scenario"], p["spoof"], p.get("rate", attacks.PRESET_RATE), attacks.PRESET_SEED,
                                    avoidance=True)),
                   os.path.join(outdir, "replay", f"{p['scenario']}-{p['spoof']}.json"))
    _write(json.dumps(attacks.catalog(outcomes=True), ensure_ascii=False, indent=1) + "\n",
           os.path.join(outdir, "attacks.json"))
    print("  공격 시나리오 완료", file=sys.stderr)
    print(f"{outdir}에 기본 데이터를 썼습니다", file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in DELEGATED:
        import importlib

        target, _, func = DELEGATED[argv[0]][0].partition(":")
        module = importlib.import_module(f".{target}", __package__)
        return getattr(module, func or "main")(argv[1:])

    ap = argparse.ArgumentParser(prog="spoofguard")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ex = sub.add_parser("export", help="리플레이 로그(JSON) 하나를 만든다")
    ex.add_argument("--scenario", choices=SCENARIOS, default="headon")
    ex.add_argument("--spoof", choices=SPOOF_TYPES, default="drift")
    ex.add_argument("--rate", type=float, default=1.5, help="서서히 틀기 속도(m/s)")
    ex.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ex.add_argument("--threshold", type=float, default=None, help="탐지기 임계값(m)")
    ex.add_argument("--no-avoid", action="store_true", help="충돌 회피를 끈다")
    ex.add_argument("-o", "--out")

    sw = sub.add_parser("sweep", help="탐지 한계 곡선(JSON)을 계산한다")
    sw.add_argument("--scenario", choices=SCENARIOS, default="headon")
    sw.add_argument("--seeds", type=int, default=40)
    sw.add_argument("--no-avoid", action="store_true", help="충돌 회피를 끈다")
    sw.add_argument("-o", "--out")

    pc = sub.add_parser("precompute", help="뷰어가 Python 없이 열릴 때 쓸 기본 데이터를 만든다")
    pc.add_argument("outdir")

    for name, (_, help_text) in DELEGATED.items():
        sub.add_parser(name, help=help_text, add_help=False)

    a = ap.parse_args(argv)
    if a.cmd == "export":
        _write(to_json(simulate(a.scenario, a.spoof, a.rate, a.seed, a.threshold, avoidance=not a.no_avoid)), a.out)
    elif a.cmd == "sweep":
        t0 = time.perf_counter()
        curve = limit_curve(a.scenario, seeds=a.seeds, avoidance=not a.no_avoid)
        _write(to_json(curve), a.out)
        print(f"{curve['meta']['runs']}회 실행, {time.perf_counter() - t0:.2f}초", file=sys.stderr)
    else:
        _precompute(a.outdir)


if __name__ == "__main__":
    sys.exit(main())
