"""Statistics for the second subject (same unit of analysis and tests as analyze_revision.py).

Unit of analysis: the candidate.  Seeds are repetitions, reported per seed and summarised
by the candidate-level majority verdict (>= 3 of 5 seeds); never pooled.  95% Wilson
intervals; exact two-sided McNemar tests on paired candidates.
Writes results/subject2/summary/subject2_summary.json.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter

import s2_harness as H
from experiments.metrics import exact_mcnemar_test, wilson_ci

EV = json.loads((H.RAW_DIR / "evaluations.json").read_text(encoding="utf-8"))
COV = json.loads((H.RAW_DIR / "coverage.json").read_text(encoding="utf-8"))
META = json.loads((H.RAW_DIR / "suite_meta.json").read_text(encoding="utf-8"))
GT_DOC = json.loads((H.S2_DIR / "ground_truth.json").read_text(encoding="utf-8"))
GT = {c: e["label"] for c, e in GT_DOC["cases"].items()}
DEF = sorted(c for c, l in GT.items() if l == "DEFECTIVE")
EQV = sorted(c for c, l in GT.items() if l == "EQUIVALENT")
SEEDS = [str(s) for s in H.SEEDS]
STRATS = list(EV["O0"]["output_only"])
OPS = {m["case_id"]: m["operator"] for m in json.loads((H.CANDIDATE_DIR / "manifest.json").read_text())}


def ci(k, n):
    lo, hi = wilson_ci(k, n)
    return [round(lo, 4), round(hi, 4)]


def outcome(con, ev, st, s, c):
    return EV[con][ev][st][s][c]["outcome"]


def majority(con, ev, st, c, pred):
    return sum(1 for s in SEEDS if pred(outcome(con, ev, st, s, c))) >= 3


def per_seed(con, ev, st):
    out = {}
    for s in SEEDS:
        o = Counter(outcome(con, ev, st, s, c) for c in DEF + EQV)
        tp, fc, tn = o["TP"], o["FC"], o["TN"]
        ic = sum(v for k, v in o.items() if k.startswith("IC"))
        out[s] = {"TP": tp, "FC": fc, "TN": tn, "IC": ic, "recall": tp / len(DEF), "recall_ci": ci(tp, len(DEF)),
                  "fcr": fc / len(DEF), "fcr_ci": ci(fc, len(DEF)), "control_acceptance": tn / len(EQV)}
    return out


def cand_level(con, ev, st):
    tp = sum(majority(con, ev, st, c, lambda o: o == "TP") for c in DEF)
    fc = sum(majority(con, ev, st, c, lambda o: o == "FC") for c in DEF)
    tn = sum(majority(con, ev, st, c, lambda o: o == "TN") for c in EQV)
    ic = sum(majority(con, ev, st, c, lambda o: o.startswith("IC")) for c in DEF + EQV)
    return {"TP": tp, "FC": fc, "TN": tn, "IC": ic, "no_majority_defective": len(DEF) - tp - fc -
            sum(majority(con, ev, st, c, lambda o: o.startswith("IC")) for c in DEF),
            "recall_ci": ci(tp, len(DEF)), "fcr_ci": ci(fc, len(DEF)), "ctrl_ci": ci(tn, len(EQV)),
            "TP_any_seed": sum(any(outcome(con, ev, st, s, c) == "TP" for s in SEEDS) for c in DEF),
            "TP_all_seeds": sum(all(outcome(con, ev, st, s, c) == "TP" for s in SEEDS) for c in DEF)}


def mcnemar_eval(con, st):
    res = {}
    for s in SEEDS:
        r = {}
        for name, pop, pred in (("detection", DEF, lambda o: o == "TP"), ("false_certification", DEF, lambda o: o == "FC"),
                                ("control_acceptance", EQV, lambda o: o == "TN")):
            b = sum(1 for c in pop if pred(outcome(con, "beacon", st, s, c)) and not pred(outcome(con, "output_only", st, s, c)))
            a = sum(1 for c in pop if pred(outcome(con, "output_only", st, s, c)) and not pred(outcome(con, "beacon", st, s, c)))
            r[name] = {"beacon_only": b, "output_only_only": a, "p": exact_mcnemar_test(b, a)}
        res[s] = r
    return res


def mcnemar_strat(con, s1, s2):
    d1 = {c: majority(con, "output_only", s1, c, lambda o: o == "TP") for c in DEF}
    d2 = {c: majority(con, "output_only", s2, c, lambda o: o == "TP") for c in DEF}
    b = sum(1 for c in DEF if d2[c] and not d1[c])
    a = sum(1 for c in DEF if d1[c] and not d2[c])
    return {f"{s2}_only": b, f"{s1}_only": a, "p": exact_mcnemar_test(b, a)}


def ic_reasons(con, st):
    r = Counter()
    for s in SEEDS:
        for c in DEF + EQV:
            v = EV[con]["beacon"][st][s][c]
            if v["outcome"].startswith("IC"):
                r[v["reason"].split(":")[0]] += 1
    return dict(r)


def cov_summary(st):
    vals = []
    for s in SEEDS:
        d = COV[st][s]
        vals += list(d.values()) if "branch_coverage" not in d else [d]
    return {"branch_mean": statistics.mean(v["branch_coverage"] for v in vals),
            "branch_min": min(v["branch_coverage"] for v in vals), "branch_max": max(v["branch_coverage"] for v in vals),
            "statement_mean": statistics.mean(v["statement_coverage"] for v in vals)}


def meta_summary(st):
    vals = []
    for s in SEEDS:
        d = META[st][s]
        vals += list(d.values()) if "digest" not in d else [d]
    out = {"generation_seconds_mean": statistics.mean(v["generation_seconds"] for v in vals),
           "generation_seconds_total": sum(v["generation_seconds"] for v in vals), "suites": len(vals)}
    if st == "atheris":
        out["invalid_raw_fraction"] = sum(v["invalid_rejected"] for v in vals) / sum(v["raw_generated"] for v in vals)
        out["corpus_admitted_mean"] = statistics.mean(v["coverage_corpus_valid_admitted"] for v in vals)
        out["distinct_valid_mean"] = statistics.mean(v["distinct_valid_generated"] for v in vals)
        out["budget_reached_all"] = all(v["budget_reached"] for v in vals)
    else:
        out["distinct_inputs_mean"] = statistics.mean(v["distinct_inputs"] for v in vals)
    return out


summary = {
    "n_defective": len(DEF), "n_equivalent": len(EQV),
    "unit_of_analysis": "candidate; 5 seeds are repetitions, not pooled",
    "per_seed": {con: {ev: {st: per_seed(con, ev, st) for st in STRATS} for ev in ("output_only", "beacon")} for con in ("O0", "O1")},
    "candidate_level_majority": {con: {ev: {st: cand_level(con, ev, st) for st in STRATS} for ev in ("output_only", "beacon")} for con in ("O0", "O1")},
    "mcnemar_output_only_vs_beacon": {con: {st: mcnemar_eval(con, st) for st in STRATS} for con in ("O0", "O1")},
    "mcnemar_between_generators_O0": {f"{b}_vs_{a}": mcnemar_strat("O0", a, b) for a, b in
                                      (("random", "hypothesis"), ("random", "atheris"), ("hypothesis", "atheris")) if b in STRATS},
    "beacon_insufficient_coverage_reasons": {con: {st: ic_reasons(con, st) for st in STRATS} for con in ("O0", "O1")},
    "coverage": {st: cov_summary(st) for st in STRATS},
    "suite_meta": {st: meta_summary(st) for st in STRATS},
    "detected_by_any_generator_O0_majority": sum(any(majority("O0", "output_only", st, c, lambda o: o == "TP") for st in STRATS) for c in DEF),
    "detected_by_any_generator_O1_majority": sum(any(majority("O1", "output_only", st, c, lambda o: o == "TP") for st in STRATS) for c in DEF),
    "missed_O0_by_all_detected_O1": sorted(c for c in DEF if not any(majority("O0", "output_only", st, c, lambda o: o == "TP") for st in STRATS)
                                           and any(majority("O1", "output_only", st, c, lambda o: o == "TP") for st in STRATS)),
    "missed_by_all_O1": sorted(c for c in DEF if not any(majority("O1", "output_only", st, c, lambda o: o == "TP") for st in STRATS)),
    "by_operator_O0_output_only_majority": {
        st: {op: {"defective": sum(1 for c in DEF if OPS.get(c) == op),
                  "detected": sum(1 for c in DEF if OPS.get(c) == op and majority("O0", "output_only", st, c, lambda o: o == "TP"))}
             for op in sorted({OPS[c] for c in DEF if c in OPS})} for st in STRATS},
}
H.write_json(H.SUMMARY_DIR / "subject2_summary.json", summary)
print(json.dumps(summary["candidate_level_majority"], indent=1))
print(json.dumps({k: summary[k] for k in ("mcnemar_between_generators_O0", "beacon_insufficient_coverage_reasons", "coverage", "suite_meta",
                                          "detected_by_any_generator_O0_majority", "detected_by_any_generator_O1_majority",
                                          "missed_O0_by_all_detected_O1", "missed_by_all_O1")}, indent=1))
