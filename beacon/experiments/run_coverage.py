"""Statement and branch coverage of the reference program for every recorded suite.

Tool: coverage.py (branch=True).  Measured file: the canonical reference source
data/staged_sources/modern/coactupc.py (SHA-256 513f5428...).  Denominator: all
executable statements / branch arcs of that file EXCLUDING the function
`run_vector`, a harness-only scenario entry point that the benchmark never calls.
Each measurement loads a fresh copy of the module under the tracer, so
module-level statements are counted consistently, and runs it through the exact
runner code of experiments/benchmark_cases.make_candidate_runner.
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import coverage

import revision_config as C
from experiments import benchmark_cases as BC

_counter = {"n": 0}


def measure(inputs: list[dict]) -> dict:
    _counter["n"] += 1
    name = f"__coverage_reference_{_counter['n']}"
    cov = coverage.Coverage(data_file=None, branch=True, include=[str(C.REFERENCE_SOURCE)], config_file=False)
    cov.exclude(r"def run_vector")
    cov.start()
    spec = importlib.util.spec_from_file_location(name, C.REFERENCE_SOURCE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    BC._MUTANT_MODULE_CACHE[name] = mod
    runner = BC.make_candidate_runner(name)
    for inp in inputs:
        runner(inp)
    cov.stop()
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "cov.json"
        cov.json_report(outfile=str(out))
        totals = json.loads(out.read_text())["totals"]
    del BC._MUTANT_MODULE_CACHE[name]
    del sys.modules[name]
    return {
        "statements": totals["num_statements"],
        "covered_statements": totals["covered_lines"],
        "statement_coverage": totals["covered_lines"] / totals["num_statements"],
        "branches": totals["num_branches"],
        "covered_branches": totals["covered_branches"],
        "branch_coverage": totals["covered_branches"] / totals["num_branches"],
    }


if __name__ == "__main__":
    from experiments.benchmark_cases import get_all_benchmark_cases

    case_ids = [c.case_id for c in get_all_benchmark_cases()]
    result = {"tool": f"coverage.py {coverage.__version__} (branch=True)",
              "file": "data/staged_sources/modern/coactupc.py", "excluded": "run_vector()"}
    for strategy in C.STRATEGIES:
        result[strategy] = {}
        for seed in C.SEEDS:
            if strategy == "atheris":
                result[strategy][str(seed)] = {cid: measure(C.load_suite(strategy, seed, cid)["inputs"]) for cid in case_ids}
            else:
                result[strategy][str(seed)] = measure(C.load_suite(strategy, seed)["inputs"])
        print(strategy, "done", flush=True)
    C.write_json(C.RAW_DIR / "coverage.json", result)
