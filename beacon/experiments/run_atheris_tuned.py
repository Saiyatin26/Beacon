"""Experiment E3 (second revision round): a tuned coverage-guided fuzzing configuration (B3-T).

The primary B3 configuration (100,000 raw executions, raw byte decoder) produced many
invalid inputs and detected fewer defects than B1/B2.  To test whether this is a property
of coverage-guided fuzzing or of that one configuration, B3-T changes three settings and
nothing else:

  * raw budget      400,000 libFuzzer executions per campaign (4x)
  * decoder         structure-aware: string fields are mapped onto printable ASCII and
                    clamped to their COBOL widths, so every decoded input is schema-valid
  * dictionary      experiments/atheris_coactupc.dict (schema tokens, the same explicit
                    values that the B2 strategy uses; none derived from a defect)

Suites: datasets/test_inputs/atheris_tuned/<case>/seed_<s>.json (500 distinct valid inputs,
corpus first, then a seeded sample, exactly as in B3).  Both evaluators are applied to the
same suites under the primary 12-field contract and under the extended contract.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases, reference_runner
from src.baselines import harness as H

RAW_BUDGET = 400_000
DICT = C.BEACON_DIR / "experiments" / "atheris_coactupc.dict"
OUT = C.RAW_DIR / "atheris_tuned"


def campaign(job):
    cid, seed = job
    out = C.suite_path("atheris_tuned", seed, cid)
    if out.exists() and "--force" not in sys.argv:
        return cid, seed, "cached"
    r = subprocess.run(
        [sys.executable, "-m", "src.baselines.atheris_fuzz", "--case", cid, "--seed", str(seed),
         "--budget", str(C.BUDGET), "--raw-budget", str(RAW_BUDGET), "--out", str(out),
         "--decoder", "printable", "--dict", "experiments/atheris_coactupc.dict", "--label", "atheris_tuned"],
        cwd=C.BEACON_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    return cid, seed, "ok" if out.exists() else f"FAILED rc={r.returncode} {r.stderr[-300:]}"


if __name__ == "__main__":
    cases = get_all_benchmark_cases()
    gt = {c.case_id: c.ground_truth for c in cases}
    t0 = time.perf_counter()
    if "--evaluate-only" not in sys.argv:
        workers = int(os.environ.get("ATHERIS_WORKERS", max(1, (os.cpu_count() or 2) - 1)))
        jobs = [(c.case_id, s) for c in cases for s in C.SEEDS]
        with ThreadPoolExecutor(workers) as ex:
            for cid, seed, status in ex.map(campaign, jobs):
                if status not in ("ok", "cached"):
                    print(cid, seed, status, flush=True)
        print(f"campaigns done in {time.perf_counter() - t0:.1f}s", flush=True)

    from experiments.run_coverage import measure
    from experiments.run_extended_observation import execute as execute_ext
    from experiments.run_observation_diagnostic import _module, make_runner

    ref_ext = make_runner(_module("CTRL_00"), True)
    evals = {"primary": {"output_only": {}, "beacon": {}}, "extended": {"output_only": {}, "beacon": {}}}
    coverage, meta = {}, {}
    for s in C.SEEDS:
        for contract in evals:
            for ev in evals[contract]:
                evals[contract][ev][str(s)] = {}
        coverage[str(s)], meta[str(s)] = {}, {}
        for case in cases:
            suite = C.load_suite("atheris_tuned", s, case.case_id)
            meta[str(s)][case.case_id] = {k: v for k, v in suite.items() if k not in ("inputs",)}
            tr = H.execute_pairs(suite["inputs"], case.runner, reference_runner)
            tr_x = execute_ext(suite["inputs"], make_runner(_module(case.case_id), True), ref_ext)
            for contract, trace in (("primary", tr), ("extended", tr_x)):
                evals[contract]["output_only"][str(s)][case.case_id] = H.evaluate_output_only(suite["inputs"], trace, gt[case.case_id])
                evals[contract]["beacon"][str(s)][case.case_id] = H.evaluate_full_beacon(suite["inputs"], trace, gt[case.case_id])
            coverage[str(s)][case.case_id] = measure(suite["inputs"])
        for contract in evals:
            oo, bc = evals[contract]["output_only"][str(s)], evals[contract]["beacon"][str(s)]
            cnt = lambda d, o: sum(1 for v in d.values() if v["outcome"] == o)
            print(f"B3-T {contract:8} seed={s}: OO TP={cnt(oo,'TP')} FC={cnt(oo,'FC')} TN={cnt(oo,'TN')} | "
                  f"BEACON TP={cnt(bc,'TP')} FC={cnt(bc,'FC')} TN={cnt(bc,'TN')} "
                  f"IC={sum(1 for v in bc.values() if v['outcome'].startswith('IC'))}", flush=True)
    C.write_json(OUT / "evaluations.json", {"description": __doc__, "raw_budget": RAW_BUDGET,
                                            "evaluations": evals, "coverage": coverage, "suite_meta": meta,
                                            "seconds": time.perf_counter() - t0})
    print(f"done in {time.perf_counter() - t0:.1f}s")
