"""Second subject (CBTRN02C): the full paired comparison, mirroring the COACTUPC study.

Stages
  1 suites       B1 random and B2 Hypothesis: one suite per seed shared by all candidates;
                 B3 Atheris: one campaign per candidate and seed (s2_atheris.py)
  2 execution    every suite is executed once on the reference and once on each candidate,
                 under O0 (primary) and O1 (extended); traces record mismatching inputs
  3 evaluation   output-only and full BEACON (src.baselines.harness, unchanged gate logic and
                 policy; rule set = s2_harness.SPEC_RULES) on the same traces
  4 coverage     coverage.py statement/branch coverage of the reference module
                 (harness-only run_vector() and scenario builders excluded)
Ground truth is read from experiments/subject2/ground_truth.json, fixed before this script runs.

    python s2_run.py [--skip-atheris]      (ATHERIS_WORKERS sets parallel campaigns)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import s2_harness as H
from s2_generators import hypothesis_suite, random_suite

H.install_beacon_rules()
from src.baselines import harness as HB  # noqa: E402

STRATEGIES = ["random", "hypothesis"] + ([] if "--skip-atheris" in sys.argv else ["atheris"])


def suite_path(st: str, s: int, cid: str | None = None) -> Path:
    if st == "atheris":
        return H.INPUTS_DIR / "atheris" / cid / f"seed_{s}.json"
    return H.INPUTS_DIR / st / f"seed_{s}.json"


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def campaign(job):
    cid, s = job
    out = suite_path("atheris", s, cid)
    if out.exists() and "--force" not in sys.argv:
        return cid, s, "cached"
    r = subprocess.run([sys.executable, "s2_atheris.py", "--case", cid, "--seed", str(s), "--out", str(out)],
                       cwd=H.S2_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    return cid, s, "ok" if out.exists() else f"FAILED rc={r.returncode} {r.stderr[-300:]}"


def execute(inputs, cand, ref, ref_out=None):
    mism, errs = [], []
    t0 = time.perf_counter()
    for i, inp in enumerate(inputs):
        r = ref_out[i] if ref_out is not None else ref(inp)
        try:
            c = cand(inp)
        except Exception:
            errs.append(i)
            continue
        if r != c:
            mism.append(i)
    return {"n_inputs": len(inputs), "mismatch_indices": mism, "candidate_error_indices": errs,
            "paired_execution_seconds": time.perf_counter() - t0}


def coverage_of(inputs) -> dict:
    import coverage
    import importlib.util
    name = f"__s2_cov_{time.perf_counter_ns()}"
    cov = coverage.Coverage(data_file=None, branch=True, include=[str(H.REFERENCE_SOURCE)], config_file=False)
    cov.exclude(r"def run_vector")
    cov.exclude(r"def _scenario_")
    cov.start()
    spec = importlib.util.spec_from_file_location(name, H.REFERENCE_SOURCE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    run = H.runner(mod, False)
    for inp in inputs:
        run(inp)
    cov.stop()
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "c.json"
        cov.json_report(outfile=str(out))
        t = json.loads(out.read_text())["totals"]
    del sys.modules[name]
    return {"statement_coverage": t["covered_lines"] / t["num_statements"],
            "branch_coverage": t["covered_branches"] / t["num_branches"],
            "statements": t["num_statements"], "branches": t["num_branches"]}


def main() -> None:
    t_start = time.perf_counter()
    gt_doc = json.loads((H.S2_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    gt = {cid: e["label"] for cid, e in gt_doc["cases"].items()}
    cases = sorted(gt)
    timing = {}

    # 1 suites
    t0 = time.perf_counter()
    for s in H.SEEDS:
        for st, fn in (("random", random_suite), ("hypothesis", hypothesis_suite)):
            p = suite_path(st, s)
            if not p.exists() or "--force" in sys.argv:
                H.write_json(p, fn(H.BUDGET, s))
    timing["b1_b2_generation_seconds"] = time.perf_counter() - t0
    if "atheris" in STRATEGIES:
        t0 = time.perf_counter()
        workers = int(os.environ.get("ATHERIS_WORKERS", max(1, (os.cpu_count() or 2) - 1)))
        with ThreadPoolExecutor(workers) as ex:
            for cid, s, status in ex.map(campaign, [(c, s) for c in cases for s in H.SEEDS]):
                if status not in ("ok", "cached"):
                    print(cid, s, status, flush=True)
        timing["atheris_wall_seconds"] = time.perf_counter() - t0
    print("suites ready", flush=True)

    # 2-4 execution, evaluation, coverage
    ref = {c: H.runner(H.reference_module(), c) for c in (False, True)}
    cands = {cid: {c: H.runner(H.candidate_module(cid), c) for c in (False, True)} for cid in cases}
    ref_sha = hashlib.sha256(H.REFERENCE_SOURCE.read_bytes()).hexdigest()
    evals = {con: {"output_only": {}, "beacon": {}} for con in ("O0", "O1")}
    traces_summary, coverage, meta = {}, {}, {}
    for st in STRATEGIES:
        for con in evals:
            for ev in evals[con]:
                evals[con][ev][st] = {}
        traces_summary[st], coverage[st], meta[st] = {}, {}, {}
        for s in H.SEEDS:
            shared = None if st == "atheris" else load(suite_path(st, s))
            if shared is not None:
                coverage[st][str(s)] = coverage_of(shared["inputs"])
                meta[st][str(s)] = {k: v for k, v in shared.items() if k != "inputs"}
            else:
                coverage[st][str(s)], meta[st][str(s)] = {}, {}
            for con in evals:
                for ev in evals[con]:
                    evals[con][ev][st][str(s)] = {}
            traces_summary[st][str(s)] = {}
            certs = []
            ref_cache = {ext: [ref[ext](i) for i in shared["inputs"]] for ext in (False, True)} if shared else None
            for cid in cases:
                suite = shared or load(suite_path(st, s, cid))
                if shared is None:
                    coverage[st][str(s)][cid] = coverage_of(suite["inputs"])
                    meta[st][str(s)][cid] = {k: v for k, v in suite.items() if k != "inputs"}
                for con, ext in (("O0", False), ("O1", True)):
                    tr = execute(suite["inputs"], cands[cid][ext], ref[ext], ref_cache[ext] if ref_cache else None)
                    tr["input_set_digest"] = suite["digest"]
                    traces_summary[st][str(s)].setdefault(cid, {})[con] = {
                        k: tr[k] for k in ("mismatch_indices", "candidate_error_indices", "paired_execution_seconds")}
                    oo = HB.evaluate_output_only(suite["inputs"], tr, gt[cid])
                    bc = HB.evaluate_full_beacon(suite["inputs"], tr, gt[cid])
                    evals[con]["output_only"][st][str(s)][cid] = oo
                    evals[con]["beacon"][st][str(s)][cid] = bc
                    if con == "O0":
                        case = SimpleNamespace(case_id=cid, source_sha256=hashlib.sha256(
                            (H.CANDIDATE_DIR / f"{cid}.py").read_bytes()).hexdigest())
                        certs.append(HB.certificate(case, st, s, suite["digest"], ref_sha, bc))
            H.write_json(H.RAW_DIR / "certificates" / st / f"seed_{s}.json", certs)
            for con in evals:
                oo, bc = evals[con]["output_only"][st][str(s)], evals[con]["beacon"][st][str(s)]
                cnt = lambda d, o: sum(1 for v in d.values() if v["outcome"] == o)
                print(f"{st:10} {con} seed={s}: OO TP={cnt(oo,'TP')} FC={cnt(oo,'FC')} TN={cnt(oo,'TN')} | BEACON "
                      f"TP={cnt(bc,'TP')} FC={cnt(bc,'FC')} TN={cnt(bc,'TN')} "
                      f"IC={sum(1 for v in bc.values() if v['outcome'].startswith('IC'))}", flush=True)
    H.write_json(H.RAW_DIR / "evaluations.json", evals)
    H.write_json(H.RAW_DIR / "traces_summary.json", traces_summary)
    H.write_json(H.RAW_DIR / "coverage.json", coverage)
    H.write_json(H.RAW_DIR / "suite_meta.json", meta)
    timing["total_seconds"] = time.perf_counter() - t_start
    import platform
    import hypothesis
    env = {"python": sys.version, "platform": platform.platform(), "hypothesis": hypothesis.__version__,
           "reference_source_sha256": ref_sha, "seeds": H.SEEDS, "budget": H.BUDGET,
           "atheris_raw_budget": H.ATHERIS_RAW_BUDGET, "timing": timing}
    try:
        import atheris
        env["atheris"] = getattr(atheris, "__version__", "3.1.0")
    except ImportError:
        pass
    H.write_json(H.RAW_DIR / "environment.json", env)
    print(f"done in {timing['total_seconds']:.0f}s")


if __name__ == "__main__":
    main()
