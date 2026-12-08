"""Stage 2: execute every recorded suite once on the reference and once on each candidate.

Writes results/revision/raw/traces/<strategy>/seed_<seed>.json  (case_id -> trace).
"""
import sys
import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases, reference_runner
from src.baselines.harness import execute_pairs

strategies = [s for s in C.STRATEGIES if s in sys.argv[1:]] or C.STRATEGIES
cases = get_all_benchmark_cases()
for strategy in strategies:
    for seed in C.SEEDS:
        traces = {}
        shared = None if strategy == "atheris" else C.load_suite(strategy, seed)
        for case in cases:
            suite = shared or C.load_suite(strategy, seed, case.case_id)
            tr = execute_pairs(suite["inputs"], case.runner, reference_runner)
            tr["input_set_digest"] = suite["digest"]
            traces[case.case_id] = tr
        C.write_json(C.RAW_DIR / "traces" / strategy / f"seed_{seed}.json", traces)
        det = sum(1 for t in traces.values() if t["mismatch_indices"] or t["candidate_error_indices"])
        print(f"{strategy} seed={seed}: candidates with >=1 divergence = {det}/76", flush=True)
