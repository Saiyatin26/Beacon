"""Round 3: test budget, evidence quality and false certification (both subjects).

20 new seeds (20001-20020, not used anywhere else). For every seed and generator one suite of 2,000
valid inputs is drawn; budget n is its first n inputs, so budgets are nested. Every candidate runs on
every input under the extended contract; the narrow contract is read from the same run.

Recorded per candidate, generator, contract and seed: cumulative divergence count at each budget (a
candidate exception counts as a divergence). Recorded per suite and budget: exercised rules, distinct
inputs. The analysis (round3_budget_analyze.py) needs no further execution.

Usage (from beacon/): python experiments/round3_budget.py [--seeds N] [--jobs N]
Writes results/round3/budget_raw.json
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

B = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(B), str(B / "backend"), str(B / "experiments"), str(B / "experiments" / "subject2")]
BUDGETS = (10, 20, 50, 100, 200, 500, 1000, 2000)
NMAX = BUDGETS[-1]
GENS = {"COACTUPC": ("random", "hypothesis", "hypothesis_extended"), "CBTRN02C": ("random", "hypothesis")}


def prefix(flags: list[int]) -> list[int]:
    out, c, j = [], 0, 0
    for i, f in enumerate(flags, 1):
        c += f
        if i == BUDGETS[j]:
            out.append(c)
            j += 1
            if j == len(BUDGETS):
                break
    return out


def subject1(gen: str, seed: int):
    from experiments.baselines import SPEC_RULES, classify_input_rules
    from experiments.benchmark_cases import get_all_benchmark_cases, reference_runner
    from experiments.run_observation_diagnostic import _module, extended_inputs, hypothesis_suite, make_runner
    from src.baselines.harness import OBSERVED_FIELDS
    from src.baselines.hypothesis_strategy import generate_hypothesis_suite
    from src.baselines.random_strategy import generate_random_suite
    if gen == "random":
        s = generate_random_suite(NMAX, seed, reference_runner)["inputs"]
    elif gen == "hypothesis":
        s = generate_hypothesis_suite(NMAX, seed, reference_runner)["inputs"]
    else:
        s = hypothesis_suite(extended_inputs(), NMAX, seed)
    cases = {c.case_id: (c.ground_truth, make_runner(_module(c.case_id), True)) for c in get_all_benchmark_cases()}
    return s, cases, make_runner(_module("CTRL_00"), True), OBSERVED_FIELDS, SPEC_RULES, classify_input_rules


def subject2(gen: str, seed: int):
    import s2_generators as G
    import s2_harness as H
    s = (G.random_suite if gen == "random" else G.hypothesis_suite)(NMAX, seed)["inputs"]
    gt = json.loads((H.S2_DIR / "ground_truth.json").read_text(encoding="utf-8"))["cases"]
    cases = {c: (v["label"], H.runner(H.candidate_module(c), True)) for c, v in gt.items()}
    wide = {"ACCOUNT_RECORDS", "CATEGORY_BALANCES", "POSTED_TRANSACTIONS", "REJECT_RECORDS"}
    return s, cases, H.runner(H.reference_module(), True), wide, H.SPEC_RULES, H.classify_input_rules


def job(a):
    subj, gen, seed = a
    t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        s, cases, ref, keys, rules, classify = (subject1 if subj == "COACTUPC" else subject2)(gen, seed)
    narrow = (lambda o: {k: o.get(k) for k in keys}) if subj == "COACTUPC" else \
             (lambda o: {k: v for k, v in o.items() if k not in keys})
    refs = [ref(i) for i in s]
    nref = [narrow(r) for r in refs]
    seen, dis, cov, dist = set(), set(), [], []
    for n, i in enumerate(s, 1):
        seen |= set(classify(i))
        dis.add(json.dumps(i, sort_keys=True))
        if n in BUDGETS:
            cov.append(len(seen & set(rules)) / len(rules))
            dist.append(len(dis))
    res = {}
    for cid, (_, run) in cases.items():
        fn, fw = [], []
        for i, r, nr in zip(s, refs, nref):
            try:
                o = run(i)
            except Exception:
                fn.append(1)
                fw.append(1)
                continue
            w = o != r
            fw.append(int(w))
            fn.append(int(w and narrow(o) != nr))
        res[cid] = {"narrow": prefix(fn), "extended": prefix(fw)}
    return {"subject": subj, "generator": gen, "seed": seed, "n_inputs": len(s), "coverage": cov, "distinct": dist,
            "divergences": res, "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=10)
    a = ap.parse_args()
    todo = [(s, g, 20001 + k) for k in range(a.seeds) for s in GENS for g in GENS[s]]
    out = []
    with Pool(a.jobs, maxtasksperchild=1) as p:
        for r in p.imap_unordered(job, todo):
            out.append(r)
            print(r["subject"], r["generator"], r["seed"], r["n_inputs"], r["seconds"], flush=True)
    out.sort(key=lambda r: (r["subject"], r["generator"], r["seed"]))
    p = B / "results" / "round3" / ("budget_raw.json" if a.seeds == 20 else "budget_smoke.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(json.dumps({"description": __doc__, "budgets": BUDGETS, "runs": out}, separators=(",", ":")).encode())
