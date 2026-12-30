"""탐지기 플러그인: 다른 연구자의 탐지기를 내장 탐지기와 같은 조건으로 비교한다.

같은 조건이란 같은 시나리오, 같은 시드와 교란, 같은 오경보 예산(보정 방식), 같은 경보 뒤 항법, 같은 사고 지표다.
플러그인은 탐지 규칙만 정한다. 실행 R개를 한꺼번에 받아, 매 스텝 관측(Observation)마다 실행별 점수 하나를 돌려준다.
점수가 임계값을 hold_steps 동안 연속으로 넘으면 경보다. 임계값은 위조 없는 실행으로 보정한다(calibrate).

    import numpy as np
    from spoofguard import plugins

    @plugins.register
    class Ewma(plugins.DetectorPlugin):
        name = "ewma"
        label = "잔차 EWMA"
        hold_steps = 3

        def reset(self, n_runs, dt, scenario):
            self.s = np.zeros(n_runs)

        def step(self, obs):
            r = np.hypot(*(obs.innovation - obs.current_share).T)
            self.s = np.where(obs.gps_ok, 0.9 * self.s + 0.1 * r, self.s)
            return self.s

명령줄 벤치마크(보정 → 내장 탐지기와 비교 → 보고서):

    python -m spoofguard bench --plugin mypkg.mydet:Ewma --seeds 40 -o results/bench

자세한 설명과 지켜야 할 약속: docs/plugins.md
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import sys
from dataclasses import dataclass

import numpy as np


@dataclass
class Observation:
    """한 스텝의 관측. 배열의 첫 축은 이 플러그인이 맡은 실행들이다.

    좌표는 항로 원점 기준의 동(x), 북(y) 거리(m), 속도는 m/s다. 플러그인은 gps, gps_ok, vel_meas만으로 자기 필터를
    만들어도 되고, 내장 상보 필터의 값(pred, innovation, current, current_share)을 그대로 써도 된다.
    """

    t: float                    # 시각(s)
    dt: float                   # 스텝 간격(s)
    gps: np.ndarray             # (R, 2) GPS 측정 위치. 끊긴 실행은 nan
    gps_ok: np.ndarray          # (R,) GPS 측정이 있는지
    vel_meas: np.ndarray        # (R, 2) 속력계와 자이로로 잰 대수 속도(조류는 들어 있지 않다)
    pred: np.ndarray            # (R, 2) 내장 필터의 추측항법 예측(직전 추정치 + vel_meas × dt, 끊긴 동안은 기준 조류도 더함)
    innovation: np.ndarray      # (R, 2) gps − pred. 끊긴 실행은 0
    current: np.ndarray         # (R, 2) 내장 필터의 기준 조류 추정(직전 스텝 값, m/s)
    current_share: np.ndarray   # (R, 2) 기준 조류가 만드는 정상 상태 잔차(current × dt / gain)
    gap_steps: np.ndarray       # (R,) 이 측정 직전까지 연속으로 끊긴 스텝 수(0이면 끊기지 않았다)
    step_index: int             # 실행 시작부터 센 스텝 번호(0부터)
    scenario: str | None        # 시나리오 이름


class DetectorPlugin:
    """플러그인의 기본 클래스. name, label, step을 정하고 필요하면 reset, hold_steps, threshold를 바꾼다.

    한 배치(run_batch 한 번)마다 새 인스턴스를 만들고 reset을 한 번 부른다. step은 매 스텝 한 번, GPS가 끊긴
    스텝에도 부른다. 돌려줄 점수는 (R,) 실수 배열이고, 아직 판단할 수 없으면 -inf를 넣는다. nan은 -inf로 본다.
    """

    name = "plugin"          # 등록 이름. 내장 탐지기 이름(rule, cusum, fused, ml)과 겹치면 안 된다
    label = ""               # 보고서에 쓰는 이름
    hold_steps = 1           # 점수가 임계값을 이만큼 연속으로 넘으면 경보
    threshold = None         # 보정하지 않았을 때 쓰는 임계값. None이면 보정하거나 직접 주기 전에는 경보하지 않는다
    reacq_check = True       # 오래 끊겼다가 돌아온 측정이 예측에서 너무 멀면 경보하는 내장 재획득 검사를 함께 쓸지

    def reset(self, n_runs: int, dt: float, scenario: str | None) -> None:
        """배치를 시작할 때 한 번. 실행 수만큼 상태를 만든다."""

    def step(self, obs: Observation) -> np.ndarray:
        raise NotImplementedError


_REGISTRY: dict[str, type] = {}
# 보정한 임계값: 이름 → {"threshold": x, "regions": {시나리오: {"threshold": y}}, ...}
_PARAMS: dict[str, dict] = {}
BUILTIN = ("rule", "cusum", "fused", "ml", "multi_cusum", "position_cusum", "position_turn_cusum")


def register(cls):
    """플러그인 클래스를 등록한다(데코레이터로 써도 된다). 같은 이름을 다시 등록하면 새 클래스로 바꾼다."""
    if not (isinstance(cls, type) and issubclass(cls, DetectorPlugin)):
        raise TypeError("DetectorPlugin을 상속한 클래스만 등록할 수 있습니다")
    name = str(cls.name)
    if not name or name in BUILTIN or name == "plugin":
        raise ValueError(f"플러그인 이름 {name!r}은 쓸 수 없습니다(비었거나 내장 탐지기 이름과 겹침)")
    if int(cls.hold_steps) < 1:
        raise ValueError("hold_steps는 1 이상이어야 합니다")
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        _PARAMS.pop(name, None)
    _REGISTRY[name] = cls
    return cls


def unregister(name: str) -> None:
    _REGISTRY.pop(name, None)
    _PARAMS.pop(name, None)


def is_plugin(kind) -> bool:
    return str(kind) in _REGISTRY


def get(name: str) -> type:
    try:
        return _REGISTRY[str(name)]
    except KeyError:
        raise ValueError(f"등록되지 않은 탐지기: {name!r} (내장: {', '.join(BUILTIN)}; 플러그인: "
                         f"{', '.join(_REGISTRY) or '없음'})") from None


def types() -> dict:
    """등록된 플러그인의 이름 → 보고서 이름."""
    return {n: (c.label or n) for n, c in _REGISTRY.items()}


def load(spec: str) -> type:
    """"패키지.모듈:클래스" 또는 "파일.py:클래스"를 불러와 등록한다. 이미 등록돼 있으면 그대로 둔다.

    명령줄에서만 쓴다. 남이 준 문자열로 부르면 그 코드가 실행되므로 api 서버는 이 함수를 쓰지 않는다.
    """
    mod_name, _, cls_name = spec.partition(":")
    if not mod_name or not cls_name:
        raise ValueError(f"플러그인은 '모듈:클래스' 꼴로 줍니다 (받은 값: {spec!r})")
    if mod_name.endswith(".py"):
        path = os.path.abspath(mod_name)
        name = "spoofguard_plugin_" + os.path.splitext(os.path.basename(path))[0]
        spec_obj = importlib.util.spec_from_file_location(name, path)
        if spec_obj is None or spec_obj.loader is None:
            raise ValueError(f"플러그인 파일을 열 수 없습니다: {path}")
        module = importlib.util.module_from_spec(spec_obj)
        sys.modules[name] = module
        spec_obj.loader.exec_module(module)
    else:
        module = importlib.import_module(mod_name)
    cls = getattr(module, cls_name, None)
    if cls is None:
        raise ValueError(f"{mod_name}에 {cls_name}이 없습니다")
    if _REGISTRY.get(getattr(cls, "name", None)) is not cls:
        register(cls)
    return cls


def set_params(name: str, params: dict | None) -> None:
    """보정한 임계값을 둔다. None이면 지운다(클래스의 threshold로 돌아간다)."""
    get(name)
    if params is None:
        _PARAMS.pop(name, None)
    else:
        _PARAMS[name] = json.loads(json.dumps(params))


def params(name: str) -> dict | None:
    return json.loads(json.dumps(_PARAMS[name])) if name in _PARAMS else None


def threshold_for(name: str, scenario: str | None = None) -> float:
    """시나리오에 쓸 임계값: 해역 보정값 → 보정값 → 클래스 기본값. 없으면 nan(경보하지 않음)."""
    cls = get(name)
    p = _PARAMS.get(name) or {}
    region = (p.get("regions") or {}).get(scenario) if scenario else None
    for src in (region, p):
        if src and src.get("threshold") is not None:
            return float(src["threshold"])
    return float("nan") if cls.threshold is None else float(cls.threshold)


class Runner:
    """Detector 안에서 플러그인 하나(그 플러그인 종류의 실행들)를 돌린다."""

    def __init__(self, name, rows, dt, scenario):
        self.name = name
        self.rows = rows
        self.cls = get(name)
        self.plugin = self.cls()
        self.hold = int(self.cls.hold_steps)
        self.recent = np.full((rows.size, self.hold), -np.inf)
        self.plugin.reset(int(rows.size), float(dt), scenario)

    def step(self, obs):
        score = np.asarray(self.plugin.step(obs), dtype=float)
        if score.shape != (self.rows.size,):
            raise ValueError(f"플러그인 {self.name}의 step은 ({self.rows.size},) 배열을 돌려줘야 합니다 "
                             f"(받은 모양: {score.shape})")
        score = np.where(np.isnan(score), -np.inf, score)
        self.recent = np.roll(self.recent, 1, axis=1)
        self.recent[:, 0] = score
        return score, self.recent.min(axis=1)


# ---------------------------------------------------------------- 보정과 벤치마크

def _stats(name, scenario, seed0, seeds, profile, avoidance):
    """위조 없는 실행에서 실행별 통계 최댓값(최근 hold_steps개 점수의 최솟값의 최댓값)."""
    from .sim import make_noise, run_batch, run_steps

    noise = make_noise(range(seed0, seed0 + seeds), run_steps(scenario), profile)
    res = run_batch(scenario, "none", 0.0, np.arange(seeds), False, noise, avoidance=avoidance, detector=name)
    return np.asarray(res["plugin_stat_max"], dtype=float)


def calibrate(name, budget=None, seeds=None, profile="random", avoidance=True, regions=None, region_seeds=None,
              validation_seeds=200, quiet=True):
    """내장 탐지기와 같은 방식으로 임계값을 고른다.

    가상 시나리오(CORE)는 보정 시드 1~seeds(기본 1,000개), 해역(nyc, sf)은 시드 400001~(기본 2,000개)로
    위조 없는 실행의 통계를 모아 (1 − 예산) 분위수를 잡는다. 검증 시드(50001~)의 오경보율도 함께 적는다.
    돌려준 값은 set_params로 등록하고, 결과 사전을 돌려준다.
    """
    from . import calibrate as cal
    from . import detectors
    from .scenarios import CORE

    budget = float(budget if budget is not None else (detectors.PARAMS.get("budget") or 0.05))
    seeds = int(seeds or cal.CAL_SEEDS)
    regions = cal.REGIONS if regions is None else tuple(regions)
    region_seeds = int(region_seeds or cal.REGION_SEEDS)
    q = 1.0 - budget

    def pick(stat):
        finite = stat[np.isfinite(stat)]
        if finite.size == 0:
            return None
        return float(np.nextafter(cal._quantile(stat, q), np.inf))

    def fa(stat, thr):
        if thr is None:
            return None
        k, n = int((stat > thr).sum()), int(stat.size)
        lo, hi = cal.wilson(k, n)
        return {"rate": round(k / n, 4), "k": k, "n": n, "ci": [round(lo, 4), round(hi, 4)]}

    core = np.concatenate([_stats(name, sc, cal.CAL_SEED0, seeds, profile, avoidance) for sc in CORE])
    thr = pick(core)
    out = {"threshold": thr, "budget": budget, "seeds": seeds, "profile": profile}
    if validation_seeds:
        val = np.concatenate([_stats(name, sc, cal.VAL_SEED0, int(validation_seeds), profile, avoidance) for sc in CORE])
        out["validation"] = {"core": fa(val, thr)}
    if not quiet:
        print(f"  {name}: 가상 시나리오 임계값 {thr}", file=sys.stderr)
    reg_out = {}
    for sc in regions:
        st = _stats(name, sc, cal.REGION_SEED0, region_seeds, profile, avoidance)
        rthr = pick(st)
        reg_out[sc] = {"threshold": rthr, "seeds": region_seeds}
        if validation_seeds:
            vs = _stats(name, sc, cal.VAL_SEED0, int(validation_seeds), profile, avoidance)
            reg_out[sc]["validation"] = fa(vs, rthr)
        if not quiet:
            print(f"  {name}: {sc} 임계값 {rthr}", file=sys.stderr)
    if reg_out:
        out["regions"] = reg_out
    set_params(name, out)
    return out


def bench(specs, seeds=40, outdir="results/bench", scenarios=None, params_path=None, calibrate_seeds=None,
          regions=None, region_seeds=None, budget=None, quiet=False, profile="random", keep_runs=False):
    """플러그인을 불러와 보정하고, 내장 탐지기와 같은 시드로 비교한 결과를 outdir에 쓴다.

    profile은 교란 프로필이다. 플러그인은 그 프로필로 보정하고, 내장 탐지기는 그 프로필의 보정값을 쓴다.
    keep_runs가 참이면 실행별 결과를 runs.npz로도 쓴다(compare.run_compare).
    """
    from . import compare, ml
    from .sweep import VARIANTS

    names = [load(s).name for s in specs]
    saved = {}
    if params_path and os.path.exists(params_path):
        with open(params_path, encoding="utf-8") as fh:
            saved = json.load(fh)
    cal_out = {}
    for n in names:
        if n in saved:
            set_params(n, saved[n])
            cal_out[n] = saved[n]
            if not quiet:
                print(f"  {n}: 저장된 임계값을 씁니다({params_path})", file=sys.stderr)
        else:
            if not quiet:
                print(f"  {n}: 보정 중", file=sys.stderr)
            cal_out[n] = calibrate(n, budget=budget, seeds=calibrate_seeds, profile=profile, regions=regions,
                                   region_seeds=region_seeds, quiet=quiet)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "plugin_params.json"), "w", encoding="utf-8") as fh:
        json.dump(cal_out, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    builtin = VARIANTS if ml.load_model() is not None else [v for v in VARIANTS if v["detector"] != "ml"]
    variants = list(builtin) + [{"id": n, "label": f"{get(n).label or n} (플러그인, 보정)", "detector": n}
                                for n in names]
    res = compare.run_compare(seeds, scenarios, variants=variants, profile=profile, quiet=quiet, keep_runs=keep_runs)
    compare.write_outputs(res, outdir)
    return {"params": cal_out, "compare": res, "outdir": outdir}


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="python -m spoofguard bench",
                                 description="탐지기 플러그인을 보정하고 내장 탐지기와 같은 시드로 비교한다")
    ap.add_argument("--plugin", action="append", required=True,
                    help="'패키지.모듈:클래스' 또는 '파일.py:클래스'. 여러 번 줄 수 있다")
    ap.add_argument("--seeds", type=int, default=40, help="비교 시드 수(1001부터, 기본 40)")
    ap.add_argument("--scenarios", nargs="*", default=None, help="비교 시나리오(기본: 가상 시나리오 5개)")
    ap.add_argument("--params", default=None, help="저장된 임계값 JSON(bench가 쓴 plugin_params.json). 있으면 보정을 건너뛴다")
    ap.add_argument("--calibrate-seeds", type=int, default=None, help="가상 시나리오 보정 시드 수(기본 1000)")
    ap.add_argument("--regions", nargs="*", default=None, help="따로 보정할 실제 해역(기본 nyc sf, 빈 값이면 하지 않음)")
    ap.add_argument("--region-seeds", type=int, default=None, help="해역 보정 시드 수(기본 2000)")
    ap.add_argument("--budget", type=float, default=None, help="오경보 예산(기본: 내장 탐지기와 같은 값)")
    ap.add_argument("--profile", choices=["random", "channel"], default="random",
                    help="교란 프로필. channel이면 플러그인도 그 프로필로 보정하고 내장 탐지기는 profiles.channel 값을 쓴다")
    ap.add_argument("-o", "--out", default="results/bench", help="출력 디렉터리")
    ap.add_argument("--save-runs", action="store_true", help="실행별 결과를 runs.npz로도 쓴다(tools/resample.py가 읽는다)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    out = bench(a.plugin, seeds=a.seeds, outdir=a.out, scenarios=a.scenarios, params_path=a.params,
                calibrate_seeds=a.calibrate_seeds, regions=a.regions, region_seeds=a.region_seeds, budget=a.budget,
                quiet=a.quiet, profile=a.profile, keep_runs=a.save_runs)
    if not a.quiet:
        print(f"{out['outdir']}에 report.md, summary.csv, mcnemar.csv, compare.json, plugin_params.json을 썼습니다",
              file=sys.stderr)
    return 0


__all__ = ["Observation", "DetectorPlugin", "register", "unregister", "is_plugin", "get", "types", "load",
           "set_params", "params", "threshold_for", "calibrate", "bench", "main"]

if __name__ == "__main__":
    sys.exit(main())
