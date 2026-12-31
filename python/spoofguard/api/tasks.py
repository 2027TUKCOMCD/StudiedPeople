"""입력 검증, 작업 종류별 실행(작업 프로세스 안)과 결과 저장(worker 부모 프로세스).

작업 종류는 명령줄 하위 명령에 대응한다(docs/design-3tier.md 3.3절).

| kind        | 부르는 함수                      | 결과                                              |
|-------------|----------------------------------|---------------------------------------------------|
| experiment  | experiments.run_experiment       | experiments, runs, condition_stats, store 보고서   |
| compare     | compare.run_compare              | store의 compare.json·report.md                     |
| attacks     | attacks.attack_matrix            | store의 attacks.json·report.md                     |
| curve       | sweep.limit_curve (시드가 많을 때) | sim_cache                                         |
| ml_train    | ml.build_dataset → ml.train      | datasets, models(비활성)                           |
| calibrate   | calibrate.calibrate              | param_sets(비활성)                                 |
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os

from . import compute
from .versions import canonical, sha256_obj

MAX_SEED = 1_000_000


class ValidationError(ValueError):
    """요청이 잘못됐을 때. message는 화면에 그대로 보여 줄 한국어."""

    def __init__(self, message, code="invalid"):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- 공통 검사

def _obj(v, what="본문"):
    if not isinstance(v, dict):
        raise ValidationError(f"{what}은(는) JSON 객체여야 합니다")
    return v


def _unknown(body, allowed, what):
    extra = [k for k in body if k not in allowed]
    if extra:
        raise ValidationError(f"{what}에 알 수 없는 값이 있습니다: {', '.join(map(str, extra))} (가능: {', '.join(allowed)})")


def _num(body, key, default, lo, hi, *, allow_none=False):
    v = body.get(key, default)
    if v is None and allow_none:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValidationError(f"{key}은(는) 수여야 합니다 (받은 값: {v!r})")
    if not lo <= v <= hi:
        raise ValidationError(f"{key}은(는) {lo:g}~{hi:g} 사이여야 합니다 (받은 값: {v:g})")
    return float(v)


def _int(body, key, default, lo, hi):
    v = body.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int):
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        else:
            raise ValidationError(f"{key}은(는) 정수여야 합니다 (받은 값: {v!r})")
    if not lo <= v <= hi:
        raise ValidationError(f"{key}은(는) {lo}~{hi} 사이여야 합니다 (받은 값: {v})")
    return int(v)


def _bool(body, key, default):
    v = body.get(key, default)
    if not isinstance(v, bool):
        raise ValidationError(f"{key}은(는) true 또는 false여야 합니다 (받은 값: {v!r})")
    return v


def _choice(body, key, default, choices):
    v = body.get(key, default)
    if v not in choices:
        raise ValidationError(f"{key}은(는) {', '.join(choices)} 중 하나여야 합니다 (받은 값: {v!r})")
    return v


def scenario_table(allow_local: bool) -> dict:
    """화면·api가 쓸 수 있는 시나리오. 재배포할 수 없는 데이터로 만든 로컬 시나리오(oresund)는 서버에서 뺀다."""
    from ..sim import SCENARIOS

    return {k: v for k, v in SCENARIOS.items() if allow_local or not v.get("local")}


def _scenario(body, key, default, allow_local):
    v = body.get(key, default)
    table = scenario_table(allow_local)
    if v not in table:
        from ..sim import SCENARIOS

        if v in SCENARIOS:
            raise ValidationError(f"'{v}' 시나리오는 재배포할 수 없는 데이터로 만든 것이라 서버에서 돌리지 않습니다",
                                  code="scenario_not_allowed")
        raise ValidationError(f"{key}은(는) {', '.join(table)} 중 하나여야 합니다 (받은 값: {v!r})")
    return v


def _scenario_list(body, key, default, allow_local):
    v = body.get(key, default)
    if not isinstance(v, list) or not v:
        raise ValidationError(f"{key}은(는) 비어 있지 않은 목록이어야 합니다")
    out = []
    for item in v:
        name = _scenario({key: item}, key, None, allow_local)
        if name not in out:
            out.append(name)
    return out


# ---------------------------------------------------------------- 짧은 계산

SIMULATE_KEYS = ("scenario", "spoof_type", "rate", "seed", "threshold", "avoidance", "detector", "profile",
                 "sensor_spoof")
CURVE_KEYS = ("scenario", "seeds", "avoidance", "profile")


def validate_simulate(body, allow_local=False) -> dict:
    from .. import detectors, sensor_spoof, sim

    body = _obj(body)
    _unknown(body, SIMULATE_KEYS, "simulate 매개변수")
    out = {
        "scenario": _scenario(body, "scenario", "headon", allow_local),
        "spoof_type": _choice(body, "spoof_type", "drift", list(sim.SPOOF_TYPES)),
        "rate": _num(body, "rate", 1.5, 0.0, 10.0),
        "seed": _int(body, "seed", 3, 0, MAX_SEED),
        "threshold": _num(body, "threshold", None, 0.1, 1000.0, allow_none=True),
        "avoidance": _bool(body, "avoidance", True),
        "detector": _choice(body, "detector", sim.DEFAULT_DETECTOR, list(detectors.TYPES)),
        "profile": _choice(body, "profile", "fixed", list(sim.PROFILES)),
    }
    if body.get("sensor_spoof") is not None:   # 끈 요청의 캐시 키는 그대로 둔다
        try:
            out["sensor_spoof"] = sensor_spoof.normalize(body["sensor_spoof"], duration=sim.run_steps(out["scenario"]) * sim.DT)
        except ValueError as e:
            raise ValidationError(str(e)) from None
    return out


def validate_curve(body, allow_local=False, max_seeds=2000) -> dict:
    from .. import sim

    body = _obj(body)
    _unknown(body, CURVE_KEYS, "curve 매개변수")
    return {
        "scenario": _scenario(body, "scenario", "headon", allow_local),
        "seeds": _int(body, "seeds", 40, 1, max_seeds),
        "avoidance": _bool(body, "avoidance", True),
        "profile": _choice(body, "profile", "random", list(sim.PROFILES)),
    }


def curve_runs(params) -> int:
    from ..sweep import RATES, VARIANTS

    nv = len(VARIANTS)
    return params["seeds"] * (len(RATES) * (nv + 1) + nv)


# ---------------------------------------------------------------- 작업 검증

def _v_experiment(params, allow_local):
    from .. import experiments

    try:
        cfg = experiments.validate_config(params)
    except experiments.ConfigError as e:
        raise ValidationError(f"실험 설정 오류: {e}") from None
    table = scenario_table(allow_local)
    for scn in cfg["scenarios"]:
        if scn not in table:
            raise ValidationError(f"'{scn}' 시나리오는 재배포할 수 없는 데이터로 만든 것이라 서버에서 돌리지 않습니다",
                                  code="scenario_not_allowed")
    runs = len(experiments.expand_conditions(cfg)) * len(cfg["seeds"])
    clean = {k: v for k, v in params.items() if not str(k).startswith("_")}
    return clean, runs


def _v_compare(params, allow_local):
    from ..scenarios import CORE
    from ..sweep import RATES, VARIANTS

    _unknown(params, ("seeds", "scenarios", "avoidance"), "compare 매개변수")
    p = {
        "seeds": _int(params, "seeds", 40, 1, 1000),
        "scenarios": _scenario_list(params, "scenarios", list(CORE), allow_local),
        "avoidance": _bool(params, "avoidance", True),
    }
    nv = len(VARIANTS)
    return p, len(p["scenarios"]) * p["seeds"] * (len(RATES) * (nv + 1) + 2 * nv)


def _v_attacks(params, allow_local):
    from ..scenarios import CORE
    from ..sim import GPS_SPOOFS, RATE_SPOOFS, SPOOF_TYPES
    from ..sweep import VARIANTS

    _unknown(params, ("seeds",), "attacks 매개변수")
    p = {"seeds": _int(params, "seeds", 40, 1, 500)}
    types = [t for t in SPOOF_TYPES if t in GPS_SPOOFS] + ["jam"]
    combos = sum(2 if t in RATE_SPOOFS else 1 for t in types)
    return p, len(CORE) * combos * (len(VARIANTS) + 1) * p["seeds"]


def _v_curve(params, allow_local):
    p = validate_curve(params, allow_local)
    return p, curve_runs(p)


def _v_ml_train(params, allow_local):
    from ..scenarios import CORE

    _unknown(params, ("seeds", "l2", "budget", "profile"), "ml_train 매개변수")
    p = {
        "seeds": _int(params, "seeds", 60, 8, 400),
        "l2": _num(params, "l2", 1e-3, 0.0, 10.0),
        "budget": _num(params, "budget", 0.05, 0.001, 0.5),
        "profile": _choice(params, "profile", "random", ["random", "fixed"]),
    }
    return p, len(CORE) * (2 * p["seeds"] + max(1, round(0.25 * p["seeds"])))


def _v_calibrate(params, allow_local):
    from ..calibrate import REGION_SEEDS, REGIONS
    from ..scenarios import CORE

    _unknown(params, ("budget", "seeds", "validation_seeds", "profile", "regions", "region_seeds"), "calibrate 매개변수")
    regions = params.get("regions", list(REGIONS))
    if not isinstance(regions, list):
        raise ValidationError("regions은(는) 목록이어야 합니다(빈 목록이면 가상 시나리오만 보정)")
    regions = _scenario_list({"regions": regions}, "regions", None, allow_local) if regions else []
    for name in regions:
        if name in CORE:
            raise ValidationError(f"regions에는 실제 해역만 넣습니다('{name}'은(는) 가상 시나리오)")
    p = {
        "budget": _num(params, "budget", 0.05, 0.001, 0.5),
        "seeds": _int(params, "seeds", 200, 20, 2000),
        "validation_seeds": _int(params, "validation_seeds", 100, 20, 2000),
        "profile": _choice(params, "profile", "random", ["random", "fixed"]),
        "regions": regions,
        "region_seeds": _int(params, "region_seeds", REGION_SEEDS, 20, 4000),
    }
    return p, (len(CORE) * p["seeds"] + len(regions) * p["region_seeds"]
               + (len(CORE) + len(regions)) * p["validation_seeds"])


KINDS = {
    "experiment": ("실험", _v_experiment),
    "compare": ("탐지기 비교", _v_compare),
    "attacks": ("공격 평가", _v_attacks),
    "curve": ("탐지 한계 곡선", _v_curve),
    "ml_train": ("ML 학습", _v_ml_train),
    "calibrate": ("탐지기 보정", _v_calibrate),
}


def validate_job(kind, params, *, allow_local=False, max_runs=200_000):
    """(정규화한 매개변수, 예상 실행 수). 잘못되면 ValidationError."""
    if kind not in KINDS:
        raise ValidationError(f"kind는 {', '.join(KINDS)} 중 하나여야 합니다 (받은 값: {kind!r})")
    p, runs = KINDS[kind][1](_obj(params, "params"), allow_local)
    if runs > max_runs:
        raise ValidationError(f"실행 수가 {runs:,}회로 한도 {max_runs:,}회를 넘습니다. 시드나 조건 수를 줄이세요",
                              code="too_many_runs")
    return p, runs


def job_label(kind, params) -> str:
    name = KINDS.get(kind, (kind,))[0]
    if kind == "experiment":
        return f"{name} · {params.get('name', 'experiment')}"
    if kind == "curve":
        return f"{name} · {params.get('scenario')} · 시드 {params.get('seeds')}"
    if "seeds" in params:
        return f"{name} · 시드 {params['seeds']}"
    return name


# ---------------------------------------------------------------- 작업 실행 (작업 프로세스 안)

def run_task(kind, params, outdir, versions, progress):
    """작업을 돌리고 결과 파일을 outdir에 쓴다. 저장(DB)은 부모 프로세스가 persist로 한다.

    progress(fraction 0~1, message)는 진행 상황을 부모에게 알린다.
    """
    compute.apply_versions(versions)
    os.makedirs(outdir, exist_ok=True)
    if kind == "experiment":
        from .. import experiments

        def cb(done, total, label):
            progress(done / max(1, total), f"[{done}/{total}] {label}")

        summary = experiments.run_experiment(params, outdir, quiet=True, progress=cb)
        return {"runs": summary["runs"]}
    if kind == "compare":
        from .. import compare, ml
        from ..sweep import VARIANTS

        variants = VARIANTS if ml.load_model() is not None else [v for v in VARIANTS if v["detector"] != "ml"]
        res = compare.run_compare(params["seeds"], params["scenarios"], variants=variants,
                                  avoidance=params["avoidance"], quiet=True,
                                  on_progress=lambda d, t, label: progress(d / t * 0.95, f"[{d}/{t}] {label} 완료"))
        compare.write_outputs(res, outdir)
        return {"runs": res["meta"]["runs"]}
    if kind == "attacks":
        from .. import attacks

        matrix = attacks.attack_matrix(params["seeds"], quiet=True,
                                       on_progress=lambda d, t, label: progress(d / t * 0.8, f"[{d}/{t}] {label} 완료"))
        progress(0.85, "공격 시나리오 카탈로그 계산 중")
        cat = attacks.catalog(outcomes=True)
        with open(os.path.join(outdir, "attacks.json"), "w", encoding="utf-8") as fh:
            json.dump({"matrix": matrix, "catalog": cat}, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as fh:
            fh.write(attacks.report_md(matrix, cat))
        return {"runs": matrix["meta"]["runs"]}
    if kind == "curve":
        progress(0.05, f"{params['scenario']} 곡선 계산 중")
        data = compute.curve_gz(params, None)
        path = os.path.join(outdir, "curve.json.gz")
        _write_bytes(path, data)
        return {"path": path, "bytes": len(data)}
    if kind == "ml_train":
        from .. import ml

        progress(0.02, f"데이터셋 만드는 중 (시나리오마다 시드 {params['seeds']}개)")
        ds = ml.build_dataset(params["seeds"], profile=params["profile"])
        ds_path = os.path.join(outdir, "dataset.npz")
        ml.save_dataset(ds, ds_path)
        progress(0.6, f"학습 중 (실행 {ds['X'].shape[0]}개, 시나리오 하나 빼기 교차 검증)")
        model = ml.train(ds, params["l2"], params["budget"])
        model_path = os.path.join(outdir, "ml_model.json")
        ml.save_model(model, model_path)
        return {"dataset_path": ds_path, "model_path": model_path, "runs": int(ds["X"].shape[0])}
    if kind == "calibrate":
        from .. import calibrate

        progress(0.05, f"위조 없는 실행으로 통계를 모으는 중 (시나리오마다 시드 {params['seeds']}개)")
        result = calibrate.calibrate(params["budget"], params["seeds"], params["profile"],
                                     validation_seeds=params["validation_seeds"],
                                     regions=params.get("regions", list(calibrate.REGIONS)),
                                     region_seeds=params.get("region_seeds", calibrate.REGION_SEEDS))
        path = os.path.join(outdir, "detector_params.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        return {"params_path": path}
    raise ValueError(f"알 수 없는 작업 종류: {kind}")


def _write_bytes(path, data):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 결과 저장 (worker 부모 프로세스, 동기 psycopg)

RUN_BOOL = {"avoidance", "detector", "collided", "near_miss", "detected", "false_alarm"}
RUN_INT = {"run_id", "seed", "collision_target", "min_range_target", "colreg_violations"}
RUN_TEXT = {"scenario", "spoof_type"}


def _cell(col, text):
    if text == "":
        return None
    if col in RUN_BOOL:
        return text == "1"
    if col in RUN_INT:
        return int(float(text))
    if col in RUN_TEXT:
        return text
    return float(text)


def read_runs_csv(path):
    from ..experiments import RUN_COLUMNS

    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        if tuple(head) != tuple(RUN_COLUMNS):
            raise ValueError(f"runs.csv 열이 다릅니다: {head}")
        for row in rd:
            yield {c: _cell(c, v) for c, v in zip(head, row)}


STAT_COLUMNS = ("scenario", "scenario_label", "spoof_type", "spoof_label", "rate", "avoidance", "detector", "threshold",
                "n", "collisions", "collision_rate", "collision_ci_low", "collision_ci_high",
                "near_misses", "near_miss_rate", "near_miss_ci_low", "near_miss_ci_high",
                "detections", "detection_rate", "detection_ci_low", "detection_ci_high",
                "false_alarms", "false_alarm_rate", "false_alarm_ci_low", "false_alarm_ci_high",
                "detect_delay_median", "detect_delay_p90",
                "colreg_violations_mean", "min_range_mean", "max_xte_mean", "avoid_active_s_mean")
RUN_DB_COLUMNS = ("run_id", "scenario", "spoof_type", "rate", "avoidance", "detector", "detector_type", "threshold",
                  "seed", "collided", "collision_t", "collision_target", "min_range", "min_range_t",
                  "min_range_target", "near_miss", "alarm_t", "detected", "false_alarm", "detect_delay", "max_xte",
                  "colreg_violations", "first_violation_t", "avoid_active_s")


def insert_experiment(conn, outdir, *, job_id, code_version, param_set_id, model_id, source):
    """run_experiment가 쓴 파일(meta.json, summary.json, runs.csv)을 DB에 넣고 experiment id를 돌려준다.

    통계는 다시 계산하지 않는다: summary.json의 조건 행(experiments.py의 wilson_ci 등으로 계산)을 그대로 넣는다.
    """
    with open(os.path.join(outdir, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    with open(os.path.join(outdir, "summary.json"), encoding="utf-8") as fh:
        summary = json.load(fh)
    resolved = meta.get("resolved", {})
    det_type = resolved.get("detector_type", summary.get("definitions", {}).get("detector_type", "fused"))
    profile = resolved.get("profile", "fixed")
    short = {k: v for k, v in summary.items() if k != "conditions"}
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO experiments (job_id, name, description, config, resolved, config_sha256, code_version,
                   detector_type, profile, detector_params_id, model_id, summary, report_path, total_runs, elapsed_s,
                   source)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (job_id, meta["name"], summary.get("description"), json.dumps(meta["config"]), json.dumps(resolved),
             meta["config_sha256"], code_version, det_type, profile, param_set_id, model_id, json.dumps(short),
             outdir, meta["total_runs"], meta.get("elapsed_s"), source))
        exp_id = cur.fetchone()["id"]
        cols = ("experiment_id",) + RUN_DB_COLUMNS
        with cur.copy(f"COPY runs ({', '.join(cols)}) FROM STDIN") as cp:
            for r in read_runs_csv(os.path.join(outdir, "runs.csv")):
                r["detector_type"] = det_type
                cp.write_row((exp_id,) + tuple(r[c] for c in RUN_DB_COLUMNS))
        cur.executemany(
            f"""INSERT INTO condition_stats (experiment_id, cond_index, {', '.join(STAT_COLUMNS)})
                VALUES (%s, %s, {', '.join(['%s'] * len(STAT_COLUMNS))})""",
            [(exp_id, i) + tuple(row.get(c) for c in STAT_COLUMNS) for i, row in enumerate(summary["conditions"])])
    return exp_id


def report_files(outdir):
    try:
        return sorted(n for n in os.listdir(outdir) if not n.endswith((".npz", ".gz")) and not n.startswith("."))
    except OSError:
        return []


def param_thresholds(body):
    """설정 목록과 보정 결과에 실제 저장된 잔차별 기준도 보여 준다."""
    from ..detectors import RESIDUAL_CUSUMS

    thresholds = {k: body.get(k) for k in ("rule", "cusum", "fused", "ml")}
    thresholds.update({k: body[k] for k in RESIDUAL_CUSUMS if k in body})
    return thresholds


def persist(conn, job, payload, outdir, store):
    """작업 결과를 DB에 넣고 jobs.result로 쓸 dict를 돌려준다(같은 트랜잭션)."""
    from . import db

    kind, params = job["kind"], job["params"]
    files = report_files(outdir)
    if kind == "experiment":
        exp_id = insert_experiment(conn, outdir, job_id=job["id"], code_version=job["code_version"],
                                   param_set_id=job["param_set_id"], model_id=job["model_id"], source="job")
        with open(os.path.join(outdir, "summary.json"), encoding="utf-8") as fh:
            summary = json.load(fh)
        return {"experimentId": exp_id, "runs": payload["runs"], "highlights": summary.get("highlights", []),
                "files": files}
    if kind == "compare":
        with open(os.path.join(outdir, "compare.json"), encoding="utf-8") as fh:
            res = json.load(fh)
        brief = [{"id": v["id"], "label": v["label"], "falseAlarm": v["falseAlarm"]["rate"], "minRate": v["minRate"],
                  "blindDetect": v["blindDetect"]["rate"], "collision": v["collision"]["rate"]}
                 for v in res["variants"]]
        return {"runs": payload["runs"], "variants": brief, "files": files}
    if kind == "attacks":
        return {"runs": payload["runs"], "files": files}
    if kind == "curve":
        versions = db.version_shas(conn, job["param_set_id"], job["model_id"])
        from .versions import cache_key

        key = cache_key("curve", params, job["code_version"], versions[0], versions[1])
        path = os.path.join(store, "frames", f"{key}.json.gz")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.replace(payload["path"], path)
        db.put_cache(conn, key, "curve", params, job["code_version"], path, payload["bytes"])
        return {"cacheKey": key, "runs": curve_runs(params)}
    if kind == "ml_train":
        with open(payload["model_path"], encoding="utf-8") as fh:
            weights = json.load(fh)
        ds_dir = os.path.join(store, "datasets")
        os.makedirs(ds_dir, exist_ok=True)
        ds_path = os.path.join(ds_dir, f"{job['id']}.npz")
        os.replace(payload["dataset_path"], ds_path)
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO datasets (kind, name, source, license, redistributable, path, sha256, bytes, meta, job_id)
                   VALUES ('ml_dataset', %s, 'simulator', '시뮬레이터 생성', true, %s, %s, %s, %s, %s) RETURNING id""",
                (f"ml-dataset-{str(job['id'])[:8]}", ds_path, _sha256_file(ds_path), os.path.getsize(ds_path),
                 json.dumps({"params": params, "runs": payload["runs"]}), job["id"]))
            ds_id = cur.fetchone()["id"]
            sha = sha256_obj(weights)
            cur.execute(
                """INSERT INTO models (kind, sha256, weights, metrics, dataset_id, code_version, source, job_id)
                   VALUES (%s, %s, %s, %s, %s, %s, 'ml_train', %s)
                   ON CONFLICT (sha256) DO UPDATE SET metrics = EXCLUDED.metrics RETURNING id""",
                (weights.get("type", "logistic"), sha, json.dumps(weights), json.dumps(weights.get("cv")), ds_id,
                 job["code_version"], job["id"]))
            model_id = cur.fetchone()["id"]
        return {"modelId": model_id, "datasetId": ds_id, "runs": payload["runs"],
                "trainAuc": weights.get("training", {}).get("trainAuc"), "cv": weights.get("cv"), "files": files}
    if kind == "calibrate":
        with open(payload["params_path"], encoding="utf-8") as fh:
            body = json.load(fh)
        sha = sha256_obj(body)
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO param_sets (sha256, body, source, job_id) VALUES (%s, %s, 'calibrate', %s)
                   ON CONFLICT (sha256) DO UPDATE SET source = param_sets.source RETURNING id""",
                (sha, json.dumps(body), job["id"]))
            ps_id = cur.fetchone()["id"]
        summary = {**param_thresholds(body), "budget": body.get("budget")}
        summary["regions"] = {k: param_thresholds(v) for k, v in (body.get("regions") or {}).items()}
        return {"paramSetId": ps_id, "params": summary, "validation": body.get("validation"),
                "residualCalibration": body.get("residualCalibration"), "files": files}
    raise ValueError(f"알 수 없는 작업 종류: {kind}")


def job_params_key(kind, params, code, params_sha, model_sha):
    from .versions import cache_key

    return cache_key(f"job:{kind}", params, code, params_sha, model_sha)


__all__ = ["ValidationError", "validate_simulate", "validate_curve", "validate_job", "run_task", "persist",
           "insert_experiment", "KINDS", "canonical"]
