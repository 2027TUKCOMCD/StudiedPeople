"""ML 탐지기: 인과적 창 특징 + 로지스틱 회귀(numpy만으로 학습·추론).

탐지기와 같은 상보 필터의 잔차·겉보기 조류에서 최근 60 s 창 특징을 1 s마다 뽑는다. 미래 값은 쓰지 않는다.
학습한 가중치는 ml_model.json에 두고, 시뮬레이터와 브라우저(Pyodide)가 같은 파일을 numpy로 읽어 추론한다.

    python -m spoofguard ml dataset -o results/ml/dataset.npz      # 탐지기 OFF 실행에서 특징·라벨을 모은다
    python -m spoofguard ml train results/ml/dataset.npz           # 시나리오 하나 빼기 교차 검증 + 최종 학습
    python -m spoofguard ml cv results/ml/dataset.npz              # 시나리오와 시드를 함께 뺀 교차 검증(모델 파일은 안 바꾼다)
    python -m spoofguard calibrate                                 # 경보 기준(로짓)을 오경보 예산으로 보정

경보 규칙: 로짓 z가 보정값 z*를 HOLD 스텝 연속으로 넘으면 경보(규칙 탐지기의 연속 초과와 같다).
설계: docs/detector-design.md §4
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import sys
import time

import numpy as np

WINDOW = 60       # 창 길이(스텝 = s)
HOLD = 5          # 경보까지 연속으로 넘어야 하는 스텝 수
WARMUP = 60       # 이 스텝 전에는 경보하지 않는다(창이 차고 필터가 수렴할 때까지)
MIN_SPEED = 0.1   # m/s, 이보다 느리면 속력계·자이로로 침로를 잡지 않는다
CUSUM_DELTA = 0.05   # 특징 cusum_g의 누적 δ(m/s). 모델을 이 값으로 학습했다. 탐지기의 δ(detectors.BASE)와 따로 둔다

FEATURES = (
    ("res_mean", "잔차 크기 60 s 평균 (log1p m)"),
    ("res_min5", "최근 5 s 잔차 최솟값 (log1p m)"),
    ("res_max", "잔차 60 s 최댓값 (log1p m)"),
    ("res_slope", "잔차 크기 60 s 기울기 (m/s)"),
    ("d_now", "겉보기 조류가 기준에서 벗어난 정도 (m/s)"),
    ("d_mean", "벗어난 정도 60 s 평균 (m/s)"),
    ("along_mean", "벗어남의 선수 방향 성분 60 s 평균 크기 (m/s)"),
    ("cross_mean", "벗어남의 옆 방향 성분 60 s 평균 크기 (m/s)"),
    ("cusum_g", "CUSUM 누적값 (log1p)"),
    ("hrate_std", "자이로 침로 변화율 60 s 표준편차 (도/s)"),
)
NAMES = tuple(name for name, _ in FEATURES)
MODEL_FILE = os.path.join(os.path.dirname(__file__), "ml_model.json")
MODEL_SCHEMA = "spoofguard.ml-model/1"
CV_SCHEMA = "spoofguard.ml-cv/1"
DATASET_SCHEMA = "spoofguard.ml-dataset/1"

# 시드 구간: 보정(1~)·곡선(1001~)·검증(50001~)과 겹치지 않는다. 위조 유형마다 시드를 따로 쓴다.
TRAIN_SEED0 = 20001
RATE_RANGE = (0.1, 3.0)    # 서서히 틀기 속도, 로그 균등
RATE_BINS = ((0.1, 0.3), (0.3, 0.6), (0.6, 1.2), (1.2, 3.01))


class Features:
    """실행 R개의 창 특징. 탐지기가 매 스텝 잔차·겉보기 조류 벗어남·CUSUM 값·측정 속도를 넣는다."""

    def __init__(self, n_runs, window=WINDOW):
        self.w = window
        self.buf = np.zeros((n_runs, window, 5))   # 잔차, 벗어남 크기, 선수 성분, 옆 성분, 침로 변화율
        self.n = 0
        self.idx = 0
        self.hdg = None
        self.x = np.zeros((n_runs, len(NAMES)))

    def update(self, rvec, dev, g, vel_meas, dt=1.0):
        speed = np.hypot(vel_meas[:, 0], vel_meas[:, 1])
        h = np.arctan2(vel_meas[:, 0], vel_meas[:, 1])
        if self.hdg is None:
            self.hdg = h
        h = np.where(speed > MIN_SPEED, h, self.hdg)
        hrate = np.degrees((h - self.hdg + math.pi) % (2 * math.pi) - math.pi) / dt
        self.hdg = h
        ux, uy = np.sin(h), np.cos(h)
        res = np.hypot(rvec[:, 0], rvec[:, 1])
        self.buf[:, self.idx] = np.stack([res, np.hypot(dev[:, 0], dev[:, 1]),
                                          dev[:, 0] * ux + dev[:, 1] * uy,
                                          dev[:, 0] * uy - dev[:, 1] * ux, hrate], axis=1)
        self.idx = (self.idx + 1) % self.w
        self.n = min(self.n + 1, self.w)

        order = (self.idx - self.n + np.arange(self.n)) % self.w      # 오래된 것 → 최근
        win = self.buf[:, order]
        r = win[..., 0]
        tc = np.arange(self.n) - (self.n - 1) / 2.0
        slope = (r @ tc) / (tc @ tc) / dt if self.n > 1 else np.zeros(r.shape[0])
        x = self.x
        x[:, 0] = np.log1p(r.mean(axis=1))
        x[:, 1] = np.log1p(r[:, -HOLD:].min(axis=1))
        x[:, 2] = np.log1p(r.max(axis=1))
        x[:, 3] = slope
        x[:, 4] = win[:, -1, 1]
        x[:, 5] = win[..., 1].mean(axis=1)
        x[:, 6] = np.abs(win[..., 2].mean(axis=1))
        x[:, 7] = np.abs(win[..., 3].mean(axis=1))
        x[:, 8] = np.log1p(g)
        x[:, 9] = win[..., 4].std(axis=1)
        return x


# --- 모델 ------------------------------------------------------------------------------------------------

def sigmoid(z):
    return 0.5 * (1.0 + np.tanh(0.5 * np.asarray(z, dtype=float)))


def logit(model, x):
    """특징 (..., F) → 로짓 (...). model은 ml_model.json 내용."""
    return model["intercept"] + ((x - model["_mean"]) / model["_std"]) @ model["_coef"]


def _prepare(model):
    if model.get("features") != list(NAMES):
        raise ValueError(f"ML 모델의 특징 목록이 이 코드와 다릅니다. 다시 학습하세요: python -m spoofguard ml train")
    model["_mean"] = np.asarray(model["mean"], dtype=float)
    model["_std"] = np.asarray(model["std"], dtype=float)
    model["_coef"] = np.asarray(model["coef"], dtype=float)
    return model


_cache = {}


def load_model(path=MODEL_FILE):
    """ml_model.json을 읽는다. 없으면 None."""
    if path not in _cache:
        try:
            with open(path, encoding="utf-8") as fh:
                _cache[path] = _prepare(json.load(fh))
        except OSError:
            _cache[path] = None
    return _cache[path]


def fit_logistic(x, y, w=None, l2=1e-3, iters=50):
    """L2 정규화 로지스틱 회귀(뉴턴법). x는 표준화한 특징 (N, F). (coef, intercept)를 돌려준다."""
    n, f = x.shape
    w = np.ones(n) if w is None else np.asarray(w, dtype=float)
    w = w / w.sum()
    xb = np.hstack([x, np.ones((n, 1))])
    beta = np.zeros(f + 1)
    pen = np.full(f + 1, l2)
    pen[-1] = 0.0                                   # 절편은 벌점 없음
    for _ in range(iters):
        p = sigmoid(xb @ beta)
        grad = xb.T @ (w * (p - y)) + pen * beta
        hess = (xb * (w * p * (1.0 - p))[:, None]).T @ xb + np.diag(pen) + 1e-12 * np.eye(f + 1)
        step = np.linalg.solve(hess, grad)
        beta -= step
        if np.max(np.abs(step)) < 1e-9:
            break
    return beta[:-1], float(beta[-1])


def auc(score, y):
    """ROC 곡선 아래 면적(동점은 평균 순위)."""
    score, y = np.asarray(score, dtype=float), np.asarray(y, dtype=bool)
    npos, nneg = int(y.sum()), int((~y).sum())
    if npos == 0 or nneg == 0:
        return None
    order = np.argsort(score, kind="mergesort")
    _, first, counts = np.unique(score[order], return_index=True, return_counts=True)
    r = np.empty(score.size)
    r[order] = np.repeat(first + (counts - 1) / 2.0 + 1.0, counts)
    return float((r[y].sum() - npos * (npos + 1) / 2.0) / (npos * nneg))


def hold_min(z, hold=HOLD):
    """마지막 축을 따라 최근 hold개 값의 최솟값(앞쪽 hold-1개는 -inf)."""
    out = np.full(z.shape, -np.inf)
    if z.shape[-1] >= hold:
        stack = np.stack([z[..., k:z.shape[-1] - hold + 1 + k] for k in range(hold)])
        out[..., hold - 1:] = stack.min(axis=0)
    return out


# --- 데이터셋 ----------------------------------------------------------------------------------------------

def build_dataset(seeds=150, scenarios=None, profile="random", avoidance=True, jump_share=0.25, rng_seed=7):
    """탐지기 OFF 실행(시나리오 × {위조 없음, 서서히 틀기(속도 무작위), 점프})에서 스텝별 특징을 모은다.

    반환: X (실행, 스텝, F) float32, 실행별 scenario·spoof·rate·seed·start·end. end는 충돌·좌초 시각(없으면 inf)으로,
    그 뒤의 스텝은 학습에 쓰지 않는다.
    """
    from . import sim

    from .scenarios import CORE

    scenarios = list(scenarios or CORE)
    n_steps = int(round(sim.DURATION / sim.DT))
    rng = np.random.default_rng(rng_seed)
    n_jump = max(1, int(round(seeds * jump_share)))
    plan = [("none", TRAIN_SEED0, seeds), ("drift", TRAIN_SEED0 + seeds, seeds),
            ("jump", TRAIN_SEED0 + 2 * seeds, n_jump)]
    xs, meta = [], {k: [] for k in ("scenario", "spoof", "rate", "seed", "start", "end")}
    for spoof, seed0, count in plan:
        seed_list = list(range(seed0, seed0 + count))
        noise = sim.make_noise(seed_list, n_steps, profile)
        for scn in scenarios:
            if spoof == "drift":
                rates = np.exp(rng.uniform(math.log(RATE_RANGE[0]), math.log(RATE_RANGE[1]), count))
            else:
                rates = np.zeros(count)
            res = sim.run_batch(scn, spoof, rates, np.arange(count), False, noise, avoidance=avoidance, features=True)
            xs.append(res["features"].astype(np.float32))
            end = np.fmin(res["collision_t"], res["ground_t"])
            meta["scenario"] += [scenarios.index(scn)] * count
            meta["spoof"] += [spoof] * count
            meta["rate"] += list(rates)
            meta["seed"] += seed_list
            meta["start"] += list(res["spoof_start"]) if spoof != "none" else [np.nan] * count
            meta["end"] += list(np.where(np.isnan(end), np.inf, end))
    return {
        "X": np.concatenate(xs),
        "scenario": np.array(meta["scenario"], dtype=np.int16),
        "spoof": np.array(meta["spoof"]),
        "rate": np.array(meta["rate"], dtype=float),
        "seed": np.array(meta["seed"], dtype=np.int32),
        "start": np.array(meta["start"], dtype=float),
        "end": np.array(meta["end"], dtype=float),
        "scenarios": np.array(scenarios),
        "features": np.array(NAMES),
        "dt": np.float64(sim.DT),
        "profile": np.array(profile),
        "avoidance": np.bool_(avoidance),
        "schema": np.array(DATASET_SCHEMA),
    }


def save_dataset(ds, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    np.savez_compressed(path, **ds)


def load_dataset(path):
    with np.load(path, allow_pickle=False) as z:
        ds = {k: z[k] for k in z.files}
    if str(ds.get("schema")) != DATASET_SCHEMA:
        raise ValueError(f"{path}: 데이터셋 형식이 다릅니다(schema={ds.get('schema')})")
    if list(ds["features"]) != list(NAMES):
        raise ValueError(f"{path}: 특징 목록이 이 코드와 다릅니다. 데이터셋을 다시 만드세요")
    return ds


def _rows(ds, runs):
    """학습에 쓰는 스텝: 경보 가능 구간(WARMUP 이후)이고 충돌·좌초 전. 라벨은 t ≥ 위조 시작."""
    x = ds["X"][runs]
    t = np.arange(x.shape[1]) * float(ds["dt"])
    keep = (t[None, :] >= WARMUP) & (t[None, :] < ds["end"][runs, None])
    start = np.where(np.isnan(ds["start"][runs]), np.inf, ds["start"][runs])
    y = (t[None, :] >= start[:, None])
    return x[keep].astype(float), y[keep]


def _fit(ds, runs, l2):
    x, y = _rows(ds, runs)
    mean, std = x.mean(axis=0), x.std(axis=0)
    std = np.where(std > 1e-9, std, 1.0)
    pos = y.mean()
    w = np.where(y, 0.5 / pos, 0.5 / (1.0 - pos))      # 두 라벨의 무게를 같게
    coef, intercept = fit_logistic((x - mean) / std, y.astype(float), w, l2)
    return {"features": list(NAMES), "mean": mean.tolist(), "std": std.tolist(),
            "coef": coef.tolist(), "intercept": intercept, "_mean": mean, "_std": std, "_coef": coef}


def _run_logits(model, ds, runs):
    z = logit(model, ds["X"][runs].astype(float))
    t = np.arange(z.shape[1]) * float(ds["dt"])
    z[:, t < WARMUP] = -np.inf
    return hold_min(z), t


def _first_alarm(zh, t, zstar):
    hit = zh > zstar
    first = np.where(hit.any(axis=1), t[np.argmax(hit, axis=1)], np.nan)
    return first


def _quantile_higher(x, q):
    try:
        return float(np.quantile(x, q, method="higher"))
    except TypeError:  # numpy < 1.22
        return float(np.quantile(x, q, interpolation="higher"))


def evaluate_fold(model, ds, train_runs, test_runs, budget):
    """train_runs의 위조 없는 실행으로 z*를 고르고, test_runs에서 오경보율·속도 구간별 탐지율을 잰다."""
    clean_tr = train_runs[ds["spoof"][train_runs] == "none"]
    zh, t = _run_logits(model, ds, clean_tr)
    zstar = _quantile_higher(zh.max(axis=1), 1.0 - budget) + 1e-6
    out = {"zstar": round(zstar, 4)}
    x, y = _rows(ds, test_runs)
    out["auc"] = None if not y.any() else round(auc(logit(model, x), y), 4)
    zh, t = _run_logits(model, ds, test_runs)
    first = _first_alarm(zh, t, zstar)
    spoof = ds["spoof"][test_runs]
    clean = spoof == "none"
    out["false_alarm"] = round(float((~np.isnan(first[clean])).mean()), 4) if clean.any() else None
    drift = spoof == "drift"
    start = ds["start"][test_runs]
    with np.errstate(invalid="ignore"):
        det = first >= start
    bins = []
    for lo, hi in RATE_BINS:
        m = drift & (ds["rate"][test_runs] >= lo) & (ds["rate"][test_runs] < hi)
        bins.append({"rate": [lo, round(min(hi, RATE_RANGE[1]), 2)], "runs": int(m.sum()),
                     "detect": round(float(det[m].mean()), 4) if m.any() else None})
    out["detect_by_rate"] = bins
    jump = spoof == "jump"
    out["detect_jump"] = round(float(det[jump].mean()), 4) if jump.any() else None
    return out


def train(ds, l2=1e-3, budget=0.05):
    """시나리오 하나를 통째로 빼는 교차 검증을 하고, 전체로 최종 모델을 학습한다."""
    all_runs = np.arange(ds["X"].shape[0])
    names = [str(s) for s in ds["scenarios"]]
    cv = []
    for k, scn in enumerate(names):
        test = all_runs[ds["scenario"] == k]
        tr = all_runs[ds["scenario"] != k]
        model = _fit(ds, tr, l2)
        cv.append({"heldOut": scn, **evaluate_fold(model, ds, tr, test, budget)})
    model = _fit(ds, all_runs, l2)
    x, y = _rows(ds, all_runs)
    model.update({
        "schema": MODEL_SCHEMA,
        "type": "logistic",
        "window": WINDOW,
        "hold": HOLD,
        "warmup": WARMUP,
        "labels": [label for _, label in FEATURES],
        "trainedAt": datetime.date.today().isoformat(),
        "training": {
            "profile": str(ds["profile"]), "avoidance": bool(ds["avoidance"]), "scenarios": names,
            "runs": int(all_runs.size), "rows": int(y.size), "positiveShare": round(float(y.mean()), 4),
            "seed0": TRAIN_SEED0, "rateRange": list(RATE_RANGE), "l2": l2, "trainAuc": round(auc(logit(model, x), y), 4),
            "numpy": np.__version__,
        },
        "cv": {"method": "시나리오 하나 빼기", "budget": budget, "folds": cv},
    })
    return model


# --- 시나리오와 시드를 함께 뺀 교차 검증 ------------------------------------------------------------------

def cv_split(ds, scenario, group, seed_folds):
    """(학습, 처음 보는 시드의 검증, 학습과 같은 시드의 검증) 실행 번호.

    같은 시드의 실행은 시나리오가 달라도 교란 실현(조류, 바람, 센서 오차, GNSS 잡음)이 같다.
    학습은 다른 시나리오이면서 시드 묶음이 group이 아닌 실행만 쓴다. 검증은 뺀 시나리오의 실행이다.
    unseen은 시드 묶음이 group인 실행(학습이 못 본 교란), seen은 나머지(학습이 다른 시나리오에서 본 교란)다.
    """
    runs = np.arange(ds["X"].shape[0])
    held = ds["scenario"] == scenario
    g = (ds["seed"] % seed_folds) == group
    return runs[~held & ~g], runs[held & g], runs[held & ~g]


def _run_counts(model, ds, runs, zstar):
    """실행 단위로 센다: 위조 없는 실행의 경보, 속도 구간별 탐지와 지연(s), 점프 탐지. 시작 전 경보는 탐지가 아니다."""
    zh, t = _run_logits(model, ds, runs)
    first = _first_alarm(zh, t, zstar)
    spoof, start, rate = ds["spoof"][runs], ds["start"][runs], ds["rate"][runs]
    with np.errstate(invalid="ignore"):
        det = first >= start
    clean, jump = spoof == "none", spoof == "jump"
    bins = []
    for lo, hi in RATE_BINS:
        m = (spoof == "drift") & (rate >= lo) & (rate < hi)
        bins.append({"k": int(det[m].sum()), "n": int(m.sum()), "delays": list((first - start)[m & det])})
    return {"clean": [int((~np.isnan(first[clean])).sum()), int(clean.sum())], "bins": bins,
            "jump": [int(det[jump].sum()), int(jump.sum())]}


def _merge_counts(parts, aucs):
    def prop(k, n, key="rate"):
        return {"k": int(k), "n": int(n), key: None if not n else round(k / n, 4)}
    bins = []
    for j, (lo, hi) in enumerate(RATE_BINS):
        delays = [d for p in parts for d in p["bins"][j]["delays"]]
        bins.append({"rate": [lo, round(min(hi, RATE_RANGE[1]), 2)],
                     **prop(sum(p["bins"][j]["k"] for p in parts), sum(p["bins"][j]["n"] for p in parts), "detect"),
                     "delayMedian": None if not delays else round(float(np.median(delays)), 1)})
    aucs = [a for a in aucs if a is not None]
    return {"auc": None if not aucs else round(float(np.mean(aucs)), 4),
            "aucRange": None if not aucs else [round(min(aucs), 4), round(max(aucs), 4)],
            "falseAlarm": prop(sum(p["clean"][0] for p in parts), sum(p["clean"][1] for p in parts)),
            "detectByRate": bins,
            "jump": prop(sum(p["jump"][0] for p in parts), sum(p["jump"][1] for p in parts))}


def cross_validate(ds, l2=1e-3, budget=0.05, seed_folds=5):
    """시나리오 하나와 시드 묶음 하나를 함께 빼고 학습해, 뺀 시나리오를 두 가지 시드로 검증한다.

    모델 하나(다른 시나리오, 다른 시드 묶음으로 학습)를 같은 시나리오의 두 실행 집합에 쓴다(cv_split).
    둘의 차이는 학습과 검증이 교란 실현을 같이 쓰는지뿐이다. 경보 기준은 학습 쪽 위조 없는 실행으로 예산에 맞춘다.
    unseen은 실행마다 한 번, seen은 (seed_folds − 1)번 센다. AUC는 스텝 단위이고 모델마다 따로 재서 평균한다.
    """
    names = [str(s) for s in ds["scenarios"]]
    folds, pool = [], {"unseen": ([], []), "seen": ([], [])}
    for k, scn in enumerate(names):
        acc = {"unseen": ([], []), "seen": ([], [])}
        for g in range(seed_folds):
            tr, unseen, seen = cv_split(ds, k, g, seed_folds)
            model = _fit(ds, tr, l2)
            zh, _ = _run_logits(model, ds, tr[ds["spoof"][tr] == "none"])
            zstar = _quantile_higher(zh.max(axis=1), 1.0 - budget) + 1e-6
            for key, runs in (("unseen", unseen), ("seen", seen)):
                x, y = _rows(ds, runs)
                acc[key][0].append(_run_counts(model, ds, runs, zstar))
                acc[key][1].append(auc(logit(model, x), y) if y.any() and not y.all() else None)
        row = {"heldOut": scn}
        for key in acc:
            row[key] = _merge_counts(*acc[key])
            pool[key][0].extend(acc[key][0])
            pool[key][1].extend(acc[key][1])
        folds.append(row)
    return {"schema": CV_SCHEMA, "createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
            "method": "시나리오 하나와 시드 묶음 하나를 함께 빼기", "seedFolds": seed_folds, "l2": l2, "budget": budget,
            "dataset": {"profile": str(ds["profile"]), "avoidance": bool(ds["avoidance"]), "scenarios": names,
                        "runs": int(ds["X"].shape[0]), "seed0": TRAIN_SEED0, "seeds": int(np.unique(ds["seed"]).size)},
            "folds": folds, "pooled": {key: _merge_counts(*pool[key]) for key in pool}, "numpy": np.__version__}


def save_model(model, path=MODEL_FILE):
    keys = ("schema", "type", "features", "labels", "mean", "std", "coef", "intercept", "window", "hold", "warmup",
            "trainedAt", "training", "cv")
    out = {k: model[k] for k in keys if k in model}
    for k in ("mean", "std", "coef"):
        out[k] = [round(float(v), 6) for v in out[k]]
    out["intercept"] = round(float(out["intercept"]), 6)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    _cache.pop(path, None)


# --- 명령줄 -----------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="spoofguard ml", description="ML 탐지기 데이터셋 만들기·학습")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dataset", help="탐지기 OFF 실행에서 스텝별 특징·라벨을 모은다(.npz)")
    d.add_argument("--seeds", type=int, default=150, help="위조 유형·시나리오마다 쓸 시드 수(점프는 이것의 1/4)")
    d.add_argument("--profile", choices=["random", "fixed", "channel"], default="random")
    d.add_argument("-o", "--out", default="results/ml/dataset.npz")
    t = sub.add_parser("train", help="교차 검증과 최종 학습을 하고 가중치 JSON을 쓴다")
    t.add_argument("dataset")
    t.add_argument("--l2", type=float, default=1e-3)
    t.add_argument("--budget", type=float, default=0.05, help="교차 검증에서 쓸 오경보 예산")
    t.add_argument("-o", "--out", default=MODEL_FILE, help="가중치 JSON(기본: 패키지의 ml_model.json)")
    c = sub.add_parser("cv", help="시나리오와 시드를 함께 뺀 교차 검증을 하고 JSON을 쓴다(모델 파일은 안 바꾼다)")
    c.add_argument("dataset")
    c.add_argument("--l2", type=float, default=1e-3)
    c.add_argument("--budget", type=float, default=0.05)
    c.add_argument("--seed-folds", type=int, default=5, help="시드를 나눌 묶음 수")
    c.add_argument("-o", "--out", default="results/ml/cv.json")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    if a.cmd == "cv":
        res = cross_validate(load_dataset(a.dataset), a.l2, a.budget, a.seed_folds)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        for row in res["folds"] + [{"heldOut": "모두", **res["pooled"]}]:
            for key in ("unseen", "seen"):
                r = row[key]
                rates = " · ".join(f"{b['rate'][0]}~{b['rate'][1]} {b['detect']:.0%}" for b in r["detectByRate"] if b["n"])
                print(f"  {row['heldOut']:<10} {key:<6} AUC {r['auc']} · 오경보 {r['falseAlarm']['k']}/{r['falseAlarm']['n']} · 탐지 {rates}",
                      file=sys.stderr)
        print(f"{a.out}에 썼습니다 ({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
        return 0
    if a.cmd == "dataset":
        ds = build_dataset(a.seeds, profile=a.profile)
        save_dataset(ds, a.out)
        print(f"실행 {ds['X'].shape[0]}개 × 스텝 {ds['X'].shape[1]} × 특징 {ds['X'].shape[2]} → {a.out} "
              f"({time.perf_counter() - t0:.1f}초)", file=sys.stderr)
        return 0
    ds = load_dataset(a.dataset)
    model = train(ds, a.l2, a.budget)
    save_model(model, a.out)
    tr = model["training"]
    print(f"학습: 실행 {tr['runs']}개, 스텝 {tr['rows']}개, 학습 AUC {tr['trainAuc']} ({time.perf_counter() - t0:.1f}초)",
          file=sys.stderr)
    for f in model["cv"]["folds"]:
        rates = " · ".join(f"{b['rate'][0]}~{b['rate'][1]} {b['detect']:.0%}" for b in f["detect_by_rate"]
                           if b["detect"] is not None)
        print(f"  빼고 학습 {f['heldOut']:<10} AUC {f['auc']} · 오경보 {f['false_alarm']:.1%} · 탐지 {rates}", file=sys.stderr)
    print(f"{a.out}에 썼습니다. 경보 기준은 python -m spoofguard calibrate로 보정하세요", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
