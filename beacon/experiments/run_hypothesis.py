"""B2: generate and record the Hypothesis suites (5 seeds x 500 valid inputs).

With --shrink, also runs the native Hypothesis differential property test (with
shrinking) for every candidate and seed and records executions-to-first-failure,
shrinking executions and the minimised counterexample, separately from the
primary 500-input budget.
"""
import sys
import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases, reference_runner
from src.baselines.hypothesis_strategy import generate_hypothesis_suite, shrink_counterexample

if "--shrink" not in sys.argv:
    for seed in C.SEEDS:
        s = generate_hypothesis_suite(C.BUDGET, seed, reference_runner)
        C.write_json(C.suite_path("hypothesis", seed), s)
        print(f"hypothesis seed={seed} n={len(s['inputs'])} reached={s['budget_reached']} invalid={s['invalid_rejected']} t={s['generation_seconds']:.2f}s v={s['hypothesis_version']}")
else:
    out = {}
    for case in get_all_benchmark_cases():
        out[case.case_id] = {}
        for seed in C.SEEDS:
            out[case.case_id][str(seed)] = shrink_counterexample(C.BUDGET, seed, reference_runner, case.runner)
        print(case.case_id, [out[case.case_id][str(s)]["failure_found"] for s in C.SEEDS])
    C.write_json(C.RAW_DIR / "hypothesis_shrinking.json", out)
