"""Experiment E1 (second revision round): both evaluators under the EXTENDED observation contract.

The observation diagnostic (run_observation_diagnostic.py) showed that most of the original
false certifications differ only in state outside the 12 primary fields.  This experiment
re-runs the paired comparison of the primary study with that extended contract as the
comparison contract:

  * suites      the frozen B1/B2/B3 suites (datasets/test_inputs), unchanged, plus the
                extended-input Hypothesis suites (I2) frozen by
                generate_extended_suites.py (datasets/test_inputs/hypothesis_extended)
  * execution   reference = CTRL_00 module (byte-identical to the reference source),
                candidate = mutant module, both through run_observation_diagnostic.make_runner
                with extended_observation=True
  * evaluators  output-only and full BEACON, unchanged (src.baselines.harness)

BEACON's rule-coverage factor depends only on the inputs, so any verdict change relative to
the primary study is caused by the observation contract alone.

Writes results/revision/raw/extended_observation/{traces_<strategy>_seed_<s>.json, evaluations.json}.
"""
from __future__ import annotations

import json
import time

import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases
from experiments.run_observation_diagnostic import _module, make_runner
from src.baselines import harness as H

OUT = C.RAW_DIR / "extended_observation"


def execute(inputs, cand_run, ref_run):
    mism, errs, keys = [], [], set()
    for i, inp in enumerate(inputs):
        r = ref_run(inp)
        try:
            c = cand_run(inp)
        except Exception:
            errs.append(i)
            continue
        if r != c:
            mism.append(i)
            keys.update(k for k in r if r.get(k) != c.get(k))
    return {"n_inputs": len(inputs), "mismatch_indices": mism, "candidate_error_indices": errs,
            "differing_observables": sorted(keys)}


if __name__ == "__main__":
    t0 = time.perf_counter()
    cases = get_all_benchmark_cases()
    gt = {c.case_id: c.ground_truth for c in cases}
    ref_mod = _module("CTRL_00")
    ref_run = make_runner(ref_mod, True)
    cand_runs = {c.case_id: make_runner(_module(c.case_id), True) for c in cases}

    strategies = list(C.STRATEGIES) + ["hypothesis_extended"]
    evaluations = {"output_only": {}, "beacon": {}}
    for st in strategies:
        for ev in evaluations:
            evaluations[ev][st] = {}
        for s in C.SEEDS:
            if st == "atheris":
                shared = None
            else:
                shared = C.load_suite(st, s)
            traces = {}
            oo, bc = {}, {}
            for case in cases:
                suite = shared or C.load_suite(st, s, case.case_id)
                tr = execute(suite["inputs"], cand_runs[case.case_id], ref_run)
                tr["input_set_digest"] = suite["digest"]
                traces[case.case_id] = tr
                oo[case.case_id] = H.evaluate_output_only(suite["inputs"], tr, gt[case.case_id])
                bc[case.case_id] = H.evaluate_full_beacon(suite["inputs"], tr, gt[case.case_id])
            C.write_json(OUT / f"traces_{st}_seed_{s}.json", traces)
            evaluations["output_only"][st][str(s)] = oo
            evaluations["beacon"][st][str(s)] = bc
            cnt = lambda d, o: sum(1 for v in d.values() if v["outcome"] == o)
            print(f"{st:20} seed={s}: OO TP={cnt(oo,'TP')} FC={cnt(oo,'FC')} TN={cnt(oo,'TN')} | "
                  f"BEACON TP={cnt(bc,'TP')} FC={cnt(bc,'FC')} TN={cnt(bc,'TN')} "
                  f"IC={sum(1 for v in bc.values() if v['outcome'].startswith('IC'))}", flush=True)
    C.write_json(OUT / "evaluations.json", {"description": __doc__, "evaluations": evaluations,
                                            "seconds": time.perf_counter() - t0})
    print(f"done in {time.perf_counter() - t0:.1f}s")
