"""Statistics for the second-round COACTUPC experiments (same unit of analysis and tests as
analyze_revision.py):

  E1  both evaluators under the extended observation contract   (run_extended_observation.py)
  E3  tuned coverage-guided fuzzing B3-T                         (run_atheris_tuned.py)

Writes results/revision/summary/round2_summary.json.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter

import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases
from experiments.metrics import exact_mcnemar_test, wilson_ci

CASES = get_all_benchmark_cases()
GT = {c.case_id: c.ground_truth for c in CASES}
DEF = [c for c, g in GT.items() if g == "DEFECTIVE"]
EQV = [c for c, g in GT.items() if g == "EQUIVALENT"]
SEEDS = [str(s) for s in C.SEEDS]


def ci(k, n):
    lo, hi = wilson_ci(k, n)
    return [round(lo, 4), round(hi, 4)]


def summarise(ev_by_evaluator: dict) -> dict:
    """ev_by_evaluator: {evaluator: {seed: {case: verdict-dict}}}"""
    out = {}
    for ev, by_seed in ev_by_evaluator.items():
        o = lambda s, c: by_seed[s][c]["outcome"]  # noqa: E731
        maj = lambda c, pred: sum(pred(o(s, c)) for s in SEEDS) >= 3  # noqa: E731
        per_seed = {}
        for s in SEEDS:
            cnt = Counter(o(s, c) for c in DEF + EQV)
            per_seed[s] = {"TP": cnt["TP"], "FC": cnt["FC"], "TN": cnt["TN"],
                           "IC": sum(v for k, v in cnt.items() if k.startswith("IC"))}
        tp = sum(maj(c, lambda x: x == "TP") for c in DEF)
        fc = sum(maj(c, lambda x: x == "FC") for c in DEF)
        tn = sum(maj(c, lambda x: x == "TN") for c in EQV)
        ic = sum(maj(c, lambda x: x.startswith("IC")) for c in DEF + EQV)
        out[ev] = {"per_seed": per_seed,
                   "per_seed_TP_range": [min(v["TP"] for v in per_seed.values()), max(v["TP"] for v in per_seed.values())],
                   "majority": {"TP": tp, "FC": fc, "TN": tn, "IC": ic, "recall_ci": ci(tp, 60), "fcr_ci": ci(fc, 60),
                                "TP_any_seed": sum(any(o(s, c) == "TP" for s in SEEDS) for c in DEF),
                                "TP_all_seeds": sum(all(o(s, c) == "TP" for s in SEEDS) for c in DEF)},
                   "never_detected": sorted(c for c in DEF if not any(o(s, c) == "TP" for s in SEEDS))}
    if "output_only" in ev_by_evaluator and "beacon" in ev_by_evaluator:
        a, b = ev_by_evaluator["output_only"], ev_by_evaluator["beacon"]
        mc = {}
        for s in SEEDS:
            r = {}
            for name, pop, pred in (("detection", DEF, lambda x: x == "TP"), ("false_certification", DEF, lambda x: x == "FC"),
                                    ("control_acceptance", EQV, lambda x: x == "TN")):
                bo = sum(1 for c in pop if pred(b[s][c]["outcome"]) and not pred(a[s][c]["outcome"]))
                ao = sum(1 for c in pop if pred(a[s][c]["outcome"]) and not pred(b[s][c]["outcome"]))
                r[name] = {"beacon_only": bo, "output_only_only": ao, "p": exact_mcnemar_test(bo, ao)}
            mc[s] = r
        out["mcnemar_output_only_vs_beacon"] = mc
        reasons = Counter(b[s][c]["reason"].split(":")[0] for s in SEEDS for c in DEF + EQV
                          if b[s][c]["outcome"].startswith("IC"))
        out["beacon_ic_reasons"] = dict(reasons)
    return out


def majority_tp(by_seed, c):
    return sum(by_seed[s][c]["outcome"] == "TP" for s in SEEDS) >= 3


def compare(name_a, a, name_b, b):
    bo = sum(1 for c in DEF if majority_tp(b, c) and not majority_tp(a, c))
    ao = sum(1 for c in DEF if majority_tp(a, c) and not majority_tp(b, c))
    return {f"{name_b}_only": bo, f"{name_a}_only": ao, "p": exact_mcnemar_test(bo, ao)}


if __name__ == "__main__":
    res = {}
    prim = json.loads((C.RAW_DIR / "evaluations" / "output_only.json").read_text(encoding="utf-8"))
    e1 = json.loads((C.RAW_DIR / "extended_observation" / "evaluations.json").read_text(encoding="utf-8"))["evaluations"]
    res["E1_extended_observation"] = {
        st: summarise({ev: e1[ev][st] for ev in ("output_only", "beacon")}) for st in e1["output_only"]}
    res["E1_primary_vs_extended_output_only"] = {
        st: compare("primary", prim[st], "extended", e1["output_only"][st]) for st in prim}
    tuned_path = C.RAW_DIR / "atheris_tuned" / "evaluations.json"
    if tuned_path.exists():
        e3 = json.loads(tuned_path.read_text(encoding="utf-8"))
        res["E3_atheris_tuned"] = {con: summarise(e3["evaluations"][con]) for con in ("primary", "extended")}
        res["E3_vs_primary_generators_output_only"] = {
            "tuned_vs_atheris": compare("atheris", prim["atheris"], "atheris_tuned", e3["evaluations"]["primary"]["output_only"]),
            "tuned_vs_random": compare("random", prim["random"], "atheris_tuned", e3["evaluations"]["primary"]["output_only"]),
            "tuned_vs_hypothesis": compare("hypothesis", prim["hypothesis"], "atheris_tuned", e3["evaluations"]["primary"]["output_only"]),
        }
        cov = [v for s in e3["coverage"].values() for v in s.values()]
        meta = [v for s in e3["suite_meta"].values() for v in s.values()]
        res["E3_suite_metrics"] = {
            "branch_coverage_mean": statistics.mean(v["branch_coverage"] for v in cov),
            "branch_coverage_min": min(v["branch_coverage"] for v in cov),
            "branch_coverage_max": max(v["branch_coverage"] for v in cov),
            "statement_coverage_mean": statistics.mean(v["statement_coverage"] for v in cov),
            "generation_seconds_mean": statistics.mean(v["generation_seconds"] for v in meta),
            "generation_seconds_total": sum(v["generation_seconds"] for v in meta),
            "invalid_raw_fraction": sum(v["invalid_rejected"] for v in meta) / sum(v["raw_generated"] for v in meta),
            "corpus_admitted_mean": statistics.mean(v["coverage_corpus_valid_admitted"] for v in meta),
            "distinct_valid_mean": statistics.mean(v["distinct_valid_generated"] for v in meta),
            "budget_reached_all": all(v["budget_reached"] for v in meta),
            "campaigns": len(meta),
        }
    C.write_json(C.SUMMARY_DIR / "round2_summary.json", res)
    for k, v in res.items():
        print("##", k)
        print(json.dumps(v if "E1_extended" not in k and "E3_atheris" not in k else
                         {a: {e: (b[e]["majority"], b[e]["per_seed_TP_range"]) if e in ("output_only", "beacon") else None
                              for e in b if e in ("output_only", "beacon")} for a, b in v.items()}, indent=0)[:3000])
