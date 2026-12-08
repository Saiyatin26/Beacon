"""Shared driver for run_output_only.py and run_beacon.py (Stage 3)."""
import hashlib
import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases
from src.baselines import harness as H


def run(evaluator_name: str) -> None:
    cases = get_all_benchmark_cases()
    ref_sha = hashlib.sha256(C.REFERENCE_SOURCE.read_bytes()).hexdigest()
    gt = {c.case_id: c.ground_truth for c in cases}
    results = {}
    for strategy in C.STRATEGIES:
        results[strategy] = {}
        for seed in C.SEEDS:
            import json
            traces = json.loads((C.RAW_DIR / "traces" / strategy / f"seed_{seed}.json").read_text(encoding="utf-8"))
            shared = None if strategy == "atheris" else C.load_suite(strategy, seed)
            per_case, certs = {}, []
            for case in cases:
                suite = shared or C.load_suite(strategy, seed, case.case_id)
                tr = traces[case.case_id]
                assert tr["input_set_digest"] == suite["digest"], "suite/trace digest mismatch"
                if evaluator_name == "output_only":
                    ev = H.evaluate_output_only(suite["inputs"], tr, gt[case.case_id])
                else:
                    ev = H.evaluate_full_beacon(suite["inputs"], tr, gt[case.case_id])
                    certs.append(H.certificate(case, strategy, seed, suite["digest"], ref_sha, ev))
                per_case[case.case_id] = ev
            results[strategy][str(seed)] = per_case
            if certs:
                C.write_json(C.RAW_DIR / "certificates" / strategy / f"seed_{seed}.json", certs)
            n_tp = sum(1 for v in per_case.values() if v["outcome"] == "TP")
            n_fc = sum(1 for v in per_case.values() if v["outcome"] == "FC")
            n_ic = sum(1 for v in per_case.values() if v["outcome"].startswith("IC"))
            print(f"{evaluator_name:12} {strategy:10} seed={seed}: TP={n_tp} FC={n_fc} IC={n_ic}", flush=True)
    C.write_json(C.RAW_DIR / "evaluations" / f"{evaluator_name}.json", results)
