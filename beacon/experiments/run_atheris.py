"""B3: coverage-guided differential fuzzing campaigns with Atheris (Linux/macOS only).

Launches one libFuzzer subprocess per (candidate, seed): 76 x 5 = 380 campaigns.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases

try:
    import atheris  # noqa: F401
except ImportError:
    sys.exit("Atheris is not installed (it supports Linux/macOS only). See README_REVISION.md.")

jobs = [(c.case_id, s) for c in get_all_benchmark_cases() for s in C.SEEDS]
workers = int(os.environ.get("ATHERIS_WORKERS", max(1, (os.cpu_count() or 2) - 1)))


def run(job):
    cid, seed = job
    out = C.suite_path("atheris", seed, cid)
    if out.exists() and "--force" not in sys.argv:
        return cid, seed, "cached"
    r = subprocess.run(
        [sys.executable, "-m", "src.baselines.atheris_fuzz", "--case", cid, "--seed", str(seed),
         "--budget", str(C.BUDGET), "--raw-budget", str(C.ATHERIS_RAW_BUDGET), "--out", str(out)],
        cwd=C.BEACON_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    return cid, seed, "ok" if out.exists() else f"FAILED rc={r.returncode} {r.stderr[-300:]}"


with ThreadPoolExecutor(workers) as ex:
    for cid, seed, status in ex.map(run, jobs):
        print(cid, seed, status, flush=True)
