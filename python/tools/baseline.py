"""기존 탐지기 5종의 기준선을 만들고, 지금 코드가 같은 결과를 내는지 확인한다.

python/ 폴더에서 실행한다.

    python tools/baseline.py check           # 다시 계산해 저장된 기준선과 비교한다(파일을 바꾸지 않는다)
    python tools/baseline.py make            # 기준선을 처음 만든다
    python tools/baseline.py make --force    # 기준선을 새로 바꾼다(팀에서 정한 뒤에만)

조건은 baseline/config.json에서 읽고 `python -m spoofguard compare`와 같은 코드(compare.main)로 계산한다.
시작 시드, 위조 속도, 오경보 예산, 탐지기 목록은 compare의 명령줄 옵션이 아니라 코드의 값이다. 그래서 config.json의
expect에 적어 두고, 계산한 결과와 다르면 멈춘다. 설명: docs/baseline.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PYDIR = os.path.dirname(HERE)
ROOT = os.path.dirname(PYDIR)
sys.path.insert(0, PYDIR)

from spoofguard import compare  # noqa: E402

BASELINE = os.path.join(ROOT, "baseline")
OUTPUTS = ("compare.json", "summary.csv", "mcnemar.csv", "report.md")
INPUTS = ("detector_params.json", "ml_model.json")      # 임계값과 ML 모델. 바뀌면 결과도 바뀐다
VOLATILE = ("createdAt", "seconds", "numpy")            # 실행할 때마다 달라지는 meta 값
REL_TOL = 1e-9                                          # 실수 비교의 상대 오차. 횟수와 글자는 정확히 같아야 한다


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def compare_args(cfg, outdir):
    """config.json의 조건을 compare 명령의 인자로 바꾼다."""
    args = ["--seeds", str(cfg["seeds"]), "--scenarios", *cfg["scenarios"], "--profile", cfg["profile"]]
    if not cfg["avoidance"]:
        args.append("--no-avoid")
    return args + ["-o", outdir]


def check_expect(cfg, res):
    """코드에 있는 조건이 config.json의 expect와 다른 것을 돌려준다."""
    got = {**res["meta"], "variants": [v["id"] for v in res["variants"]]}
    return [f"{k}: 설정 {want}, 실제 {got.get(k)}" for k, want in cfg["expect"].items() if got.get(k) != want]


def diff(a, b, path=""):
    """두 JSON 값에서 다른 곳의 목록. a는 기준선, b는 새 결과다."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if path == "meta" and k in VOLATILE:
                continue
            p = f"{path}.{k}" if path else k
            if k not in a or k not in b:
                out.append(f"{p}: {'기준선' if k not in a else '새 결과'}에 없음")
            else:
                out += diff(a[k], b[k], p)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: 길이 {len(a)} → {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f"{path}[{i}]")]
    if isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=REL_TOL, abs_tol=0.0):
        return []
    return [] if a == b else [f"{path}: {a} → {b}"]


def _git(*args):
    try:
        return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _sha256(path):
    """줄바꿈을 LF로 맞춰 셈한다. Windows에서 받은 파일도 같은 값이 나온다."""
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def manifest(cfg, res):
    """기준선을 만든 코드, 입력 파일, 실행 환경."""
    changed = _git("status", "--porcelain", "--", "python/spoofguard")
    seed0 = res["meta"]["seed0"]
    return {
        "createdAt": res["meta"]["createdAt"],
        "command": "python -m spoofguard compare " + " ".join(compare_args(cfg, "<출력 폴더>")),
        "seedRange": [seed0, seed0 + cfg["seeds"] - 1],
        "commit": _git("rev-parse", "HEAD"),
        "codeModified": None if changed is None else bool(changed),   # 참이면 커밋하지 않은 코드로 만든 것이다
        "inputsSha256": {n: _sha256(os.path.join(PYDIR, "spoofguard", n)) for n in INPUTS},
        "python": platform.python_version(),
        "numpy": res["meta"]["numpy"],
        "platform": platform.platform(),
    }


def _run(cfg, outdir):
    compare.main(compare_args(cfg, outdir))
    res = load_json(os.path.join(outdir, "compare.json"))
    wrong = check_expect(cfg, res)
    if wrong:
        raise SystemExit("config.json의 expect와 코드의 조건이 다릅니다\n  " + "\n  ".join(wrong))
    return res


def make(folder, force=False):
    if os.path.exists(os.path.join(folder, "compare.json")) and not force:
        raise SystemExit("기준선이 이미 있습니다. 확인하려면 check, 정말 바꾸려면 make --force를 쓰세요")
    cfg = load_json(os.path.join(folder, "config.json"))
    with tempfile.TemporaryDirectory() as tmp:   # 계산이 끝난 뒤에만 옮긴다. 중간에 멈춰도 기준선은 그대로다
        res = _run(cfg, tmp)
        for name in OUTPUTS:
            shutil.copyfile(os.path.join(tmp, name), os.path.join(folder, name))
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest(cfg, res), fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"기준선을 {folder}에 썼습니다")
    return 0


def check(folder):
    cfg = load_json(os.path.join(folder, "config.json"))
    saved = load_json(os.path.join(folder, "compare.json"))
    with tempfile.TemporaryDirectory() as tmp:
        found = diff(saved, _run(cfg, tmp))
    if not found:
        print("기준선과 같습니다")
        return 0
    print(f"기준선과 다른 곳 {len(found)}개")
    for line in found[:20]:
        print("  " + line)
    old = load_json(os.path.join(folder, "manifest.json"))["inputsSha256"]
    for name in INPUTS:
        if old.get(name) != _sha256(os.path.join(PYDIR, "spoofguard", name)):
            print(f"  참고: {name}이 기준선을 만들 때와 다릅니다")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="기존 탐지기 5종의 기준선을 만들거나 확인한다")
    ap.add_argument("action", choices=["make", "check"])
    ap.add_argument("--dir", default=BASELINE, help="config.json과 결과가 있는 폴더(기본: baseline/)")
    ap.add_argument("--force", action="store_true", help="make에서 이미 있는 기준선을 바꾼다")
    a = ap.parse_args(argv)
    return make(a.dir, a.force) if a.action == "make" else check(a.dir)


if __name__ == "__main__":
    sys.exit(main())
