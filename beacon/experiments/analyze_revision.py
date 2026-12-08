"""Computes every reported number of the revision experiment from the raw files.

Unit of analysis: the benchmark candidate (60 defective, 16 equivalent).  The five
seeds are repetitions with independently generated and recorded suites; they are
NOT pooled as independent observations.  For each strategy x evaluator we report
  * per-seed proportions with 95% Wilson intervals (supplementary table),
  * the mean and range over seeds, and
  * a candidate-level verdict by majority over the five seeds (>= 3 of 5), whose
    proportion is reported with a 95% Wilson interval (main tables).
Paired comparisons (same candidates, same inputs) use the exact McNemar test.
"""
from __future__ import annotations

import json
import statistics as stats_mod
from collections import Counter

import revision_config as C
from experiments.benchmark_cases import get_all_benchmark_cases
from experiments.metrics import exact_mcnemar_test, wilson_ci

STRAT_LABEL = {"random": "Random", "hypothesis": "Hypothesis", "atheris": "Atheris"}
EVAL_LABEL = {"output_only": "Output-only", "beacon": "BEACON"}


def load(p):
    return json.loads((C.RAW_DIR / p).read_text(encoding="utf-8"))


cases = get_all_benchmark_cases()
GT = {c.case_id: c.ground_truth for c in cases}
CAT = {c.case_id: c.category for c in cases}
DEF = [c.case_id for c in cases if c.ground_truth == "DEFECTIVE"]
EQV = [c.case_id for c in cases if c.ground_truth == "EQUIVALENT"]
ORIGINAL_FC = ["DEF_CALC_06", "DEF_CALC_10", "DEF_BOUND_06", "DEF_BOUND_07", "DEF_BOUND_09", "DEF_BOUND_12",
               "DEF_RULE_06", "DEF_UPDATE_05", "DEF_UPDATE_06", "DEF_UPDATE_07", "DEF_UPDATE_09",
               "DEF_UPDATE_10", "DEF_UPDATE_11", "DEF_UPDATE_12", "DEF_TX_09"]

EV = {"output_only": load("evaluations/output_only.json"), "beacon": load("evaluations/beacon.json")}
COV = load("coverage.json")
SEEDS = [str(s) for s in C.SEEDS]


def pct(x):
    return f"{100 * x:.1f}"


def ci_str(k, n):
    lo, hi = wilson_ci(k, n)
    return f"[{100 * lo:.1f}, {100 * hi:.1f}]"


def counts(per_case):
    oc = Counter(per_case[c]["outcome"] for c in per_case)
    return {
        "TP": oc["TP"], "FC": oc["FC"], "IC_def": oc["IC_defective"], "TN": oc["TN"],
        "FP": oc["FP"], "IC_eq": oc["IC_equivalent"],
    }


def majority(strategy, evaluator, cid, outcome_pred):
    return sum(1 for s in SEEDS if outcome_pred(EV[evaluator][strategy][s][cid]["outcome"])) >= 3


# ---------------------------------------------------------------- per-seed metrics
per_seed = {}
for st in C.STRATEGIES:
    per_seed[st] = {}
    for ev in EV:
        rows = {}
        for s in SEEDS:
            k = counts(EV[ev][st][s])
            rows[s] = {
                **k,
                "recall": k["TP"] / 60, "recall_ci": wilson_ci(k["TP"], 60),
                "fcr": k["FC"] / 60, "fcr_ci": wilson_ci(k["FC"], 60),
                "control_acceptance": k["TN"] / 16, "control_acceptance_ci": wilson_ci(k["TN"], 16),
                "ic_rate": (k["IC_def"] + k["IC_eq"]) / 76, "ic_rate_ci": wilson_ci(k["IC_def"] + k["IC_eq"], 76),
            }
        per_seed[st][ev] = rows


def seed_summary(st, ev, key):
    vals = [per_seed[st][ev][s][key] for s in SEEDS]
    return {"mean": stats_mod.mean(vals), "min": min(vals), "max": max(vals)}


def cand_level(st, ev):
    tp = sum(majority(st, ev, c, lambda o: o == "TP") for c in DEF)
    fc = sum(majority(st, ev, c, lambda o: o == "FC") for c in DEF)
    tn = sum(majority(st, ev, c, lambda o: o == "TN") for c in EQV)
    ic = sum(majority(st, ev, c, lambda o: o.startswith("IC")) for c in DEF + EQV)
    any_tp = sum(any(EV[ev][st][s][c]["outcome"] == "TP" for s in SEEDS) for c in DEF)
    all_tp = sum(all(EV[ev][st][s][c]["outcome"] == "TP" for s in SEEDS) for c in DEF)
    return {"TP": tp, "FC": fc, "TN": tn, "IC": ic, "TP_any_seed": any_tp, "TP_all_seeds": all_tp,
            "recall_ci": wilson_ci(tp, 60), "fcr_ci": wilson_ci(fc, 60), "ctrl_ci": wilson_ci(tn, 16),
            "ic_ci": wilson_ci(ic, 76)}


# ------------------------------------------------------------- suite-level metrics
def suite_meta():
    meta = {}
    for st in C.STRATEGIES:
        gen, uniq, raw, invalid, corpus, dup, distinct = [], [], [], [], [], [], []
        for s in C.SEEDS:
            if st == "atheris":
                for c in cases:
                    d = C.load_suite(st, s, c.case_id)
                    gen.append(d["generation_seconds"]); raw.append(d["raw_generated"])
                    invalid.append(d["invalid_rejected"]); corpus.append(d["coverage_corpus_valid_admitted"])
                    dup.append(d["duplicate_valid"]); distinct.append(d["distinct_valid_generated"])
                    uniq.append(len({json.dumps(i, sort_keys=True) for i in d["inputs"]}))
                    assert d["budget_reached"] and len(d["inputs"]) == C.BUDGET, (c.case_id, s)
            else:
                d = C.load_suite(st, s)
                assert len(d["inputs"]) == C.BUDGET
                gen.append(d["generation_seconds"]); raw.append(d["raw_generated"]); invalid.append(d["invalid_rejected"])
                uniq.append(len({json.dumps(i, sort_keys=True) for i in d["inputs"]}))
        m = {"generation_seconds_mean": stats_mod.mean(gen), "generation_seconds_total": sum(gen),
             "suites": len(gen), "unique_valid_mean": stats_mod.mean(uniq), "unique_valid_min": min(uniq),
             "unique_valid_max": max(uniq), "raw_generated_mean": stats_mod.mean(raw),
             "invalid_rejected_mean": stats_mod.mean(invalid)}
        if st == "atheris":
            m.update({"coverage_corpus_admitted_mean": stats_mod.mean(corpus),
                      "duplicate_valid_mean": stats_mod.mean(dup),
                      "distinct_valid_generated_mean": stats_mod.mean(distinct),
                      "invalid_raw_fraction": sum(invalid) / sum(raw)})
        # paired execution time per candidate suite
        ex = []
        for s in C.SEEDS:
            tr = load(f"traces/{st}/seed_{s}.json")
            ex += [t["paired_execution_seconds"] for t in tr.values()]
        m["paired_execution_seconds_per_candidate_mean"] = stats_mod.mean(ex)
        m["paired_execution_seconds_total"] = sum(ex)
        # coverage
        if st == "atheris":
            stmt = [v["statement_coverage"] for s in SEEDS for v in COV[st][s].values()]
            br = [v["branch_coverage"] for s in SEEDS for v in COV[st][s].values()]
        else:
            stmt = [COV[st][s]["statement_coverage"] for s in SEEDS]
            br = [COV[st][s]["branch_coverage"] for s in SEEDS]
        m.update({"statement_coverage_mean": stats_mod.mean(stmt), "statement_coverage_min": min(stmt),
                  "statement_coverage_max": max(stmt), "branch_coverage_mean": stats_mod.mean(br),
                  "branch_coverage_min": min(br), "branch_coverage_max": max(br)})
        meta[st] = m
    return meta


META = suite_meta()

# ------------------------------------------------------------------- McNemar tests
def mcnemar_eval(st):
    """Output-only vs BEACON on the same inputs: detection (60 defectives) and
    certification-error (FC, 60 defectives) and control acceptance (16)."""
    out = {}
    for s in SEEDS:
        a, b = EV["output_only"][st][s], EV["beacon"][st][s]
        res = {}
        for name, pop, pred in (("detection", DEF, lambda o: o == "TP"),
                                ("false_certification", DEF, lambda o: o == "FC"),
                                ("control_acceptance", EQV, lambda o: o == "TN")):
            b_only = sum(1 for c in pop if pred(b[c]["outcome"]) and not pred(a[c]["outcome"]))
            a_only = sum(1 for c in pop if pred(a[c]["outcome"]) and not pred(b[c]["outcome"]))
            res[name] = {"beacon_only": b_only, "output_only_only": a_only, "p": exact_mcnemar_test(b_only, a_only)}
        out[s] = res
    return out


def mcnemar_strategies(s1, s2, ev="output_only"):
    out = {}
    for s in SEEDS + ["majority"]:
        if s == "majority":
            d1 = {c: majority(s1, ev, c, lambda o: o == "TP") for c in DEF}
            d2 = {c: majority(s2, ev, c, lambda o: o == "TP") for c in DEF}
        else:
            d1 = {c: EV[ev][s1][s][c]["outcome"] == "TP" for c in DEF}
            d2 = {c: EV[ev][s2][s][c]["outcome"] == "TP" for c in DEF}
        b = sum(1 for c in DEF if d2[c] and not d1[c])
        a = sum(1 for c in DEF if d1[c] and not d2[c])
        out[s] = {f"{s2}_only": b, f"{s1}_only": a, "p": exact_mcnemar_test(b, a)}
    return out


MCN_EVAL = {st: mcnemar_eval(st) for st in C.STRATEGIES}
MCN_STRAT = {
    "hypothesis_vs_random": mcnemar_strategies("random", "hypothesis"),
    "atheris_vs_random": mcnemar_strategies("random", "atheris"),
    "atheris_vs_hypothesis": mcnemar_strategies("hypothesis", "atheris"),
}

# --------------------------------------------------------- per-defect detection map
def detect_frac(st, cid, ev="output_only"):
    return sum(1 for s in SEEDS if EV[ev][st][s][cid]["outcome"] == "TP") / len(SEEDS)


def trigger_rate(st, cid):
    vals = []
    for s in C.SEEDS:
        t = load_trace_cached(st, s)[cid]
        vals.append((len(t["mismatch_indices"]) + len(t["candidate_error_indices"])) / t["n_inputs"])
    return stats_mod.mean(vals)


_TR = {}


def load_trace_cached(st, s):
    if (st, s) not in _TR:
        _TR[(st, s)] = load(f"traces/{st}/seed_{s}.json")
    return _TR[(st, s)]


DETECTION = {c: {st: {"detected_seed_fraction": detect_frac(st, c), "mean_trigger_rate": trigger_rate(st, c)}
                 for st in C.STRATEGIES} | {"category": CAT[c], "ground_truth": GT[c]} for c in DEF + EQV}
union_any = [c for c in DEF if any(DETECTION[c][st]["detected_seed_fraction"] > 0 for st in C.STRATEGIES)]
union_majority = [c for c in DEF if any(DETECTION[c][st]["detected_seed_fraction"] >= 0.6 for st in C.STRATEGIES)]

# ---------------------------------------------------------------- BEACON IC causes
IC_REASONS = {}
for st in C.STRATEGIES:
    reasons = Counter()
    for s in SEEDS:
        for c, v in EV["beacon"][st][s].items():
            if v["verdict"] == "INSUFFICIENT_COVERAGE":
                reasons[v["reason"].split(":")[0]] += 1
    IC_REASONS[st] = dict(reasons)

# ----------------------------------------------------------- diagnostic attribution
DIAG = load("observation_diagnostic.json")
SHRINK = load("hypothesis_shrinking.json") if (C.RAW_DIR / "hypothesis_shrinking.json").exists() else None


def attribution(cid):
    g = DIAG["grid"][cid]
    def det(key):
        return g[key]["seeds_detected"]
    prim = {st: DETECTION[cid][st]["detected_seed_fraction"] for st in C.STRATEGIES}
    if any(v > 0 for v in prim.values()):
        cause = "input distribution (exposed by a stronger generator under the 12-field contract)"
    elif det("I1_hypothesis|O1_extended") or det("I0_random|O1_extended"):
        cause = "observation contract (difference only in unobserved state)"
    elif det("I2_hypothesis_extended|O1_extended"):
        cause = "input and observation contracts (field not settable through the harness, effect unobserved)"
    else:
        cause = "no observable difference found (candidate equivalence suspected)"
    return {"primary_detection_fraction": prim,
            "diagnostic_seeds_detected": {k: v["seeds_detected"] for k, v in g.items() if isinstance(v, dict)},
            "differing_observables_extended": g["I2_hypothesis_extended|O1_extended"]["differing_observables"],
            "attributed_cause": cause}


ATTR = {c: attribution(c) for c in ORIGINAL_FC}
diag_full = {
    key: sum(1 for c in DEF if DIAG["grid"][c][key]["seeds_detected"] >= 3)
    for key in DIAG["grid"][DEF[0]] if "|" in key
}

# ------------------------------------------------------------------ write summary
summary = {
    "unit_of_analysis": "candidate (60 defective, 16 equivalent); 5 seeds are repetitions, not pooled",
    "per_seed": per_seed,
    "seed_summary": {st: {ev: {k: seed_summary(st, ev, k) for k in ("recall", "fcr", "control_acceptance", "ic_rate")}
                          for ev in EV} for st in C.STRATEGIES},
    "candidate_level_majority": {st: {ev: cand_level(st, ev) for ev in EV} for st in C.STRATEGIES},
    "suite_metrics": META,
    "mcnemar_output_only_vs_beacon": MCN_EVAL,
    "mcnemar_between_strategies_output_only": MCN_STRAT,
    "beacon_insufficient_coverage_reasons": IC_REASONS,
    "union_detected_any_strategy_any_seed": {"count": len(union_any), "cases": union_any},
    "union_detected_any_strategy_majority": {"count": len(union_majority)},
    "never_detected_by_any_strategy": [c for c in DEF if c not in union_any],
    "per_defect": DETECTION,
    "original_false_certification_attribution": ATTR,
    "diagnostic_defects_detected_majority_by_cell": diag_full,
    "label_validation": DIAG["label_validation"],
}
if SHRINK:
    sh = []
    for c in DEF:
        for s in SEEDS:
            r = SHRINK[c][s]
            if r["failure_found"]:
                sh.append(r)
    summary["hypothesis_shrinking"] = {
        "failing_runs": len(sh),
        "runs": len(DEF) * len(SEEDS),
        "executions_to_first_failure_median": stats_mod.median(r["executions_to_first_failure"] for r in sh),
        "shrink_executions_median": stats_mod.median(r["shrink_executions"] for r in sh),
        "shrink_executions_total": sum(r["shrink_executions"] for r in sh),
        "controls_with_failure": sum(1 for c in EQV for s in SEEDS if SHRINK[c][s]["failure_found"]),
    }
C.write_json(C.SUMMARY_DIR / "revision_summary.json", summary)

# ------------------------------------------------------------------ LaTeX tables
def fmt_range(d, scale=100):
    return f"{scale * d['mean']:.1f} ({scale * d['min']:.1f}--{scale * d['max']:.1f})"


lines10 = []
for st in C.STRATEGIES:
    cl = summary["candidate_level_majority"][st]["output_only"]
    m = META[st]
    gen = (f"{m['generation_seconds_mean']:.2f}\\,s/suite" if st != "atheris"
           else f"{m['generation_seconds_mean']:.2f}\\,s/campaign")
    lines10.append(
        f"{STRAT_LABEL[st]} & {cl['TP']}/60 ({pct(cl['TP']/60)}) {ci_str(cl['TP'],60)} & "
        f"{cl['FC']}/60 ({pct(cl['FC']/60)}) {ci_str(cl['FC'],60)} & "
        f"{cl['TN']}/16 ({pct(cl['TN']/16)}) & "
        f"{100*m['branch_coverage_mean']:.1f} & {100*m['statement_coverage_mean']:.1f} & "
        f"{m['unique_valid_mean']:.0f} & {gen} \\\\")
(C.SUMMARY_DIR / "table10_rows.tex").write_text("\n".join(lines10) + "\n", encoding="utf-8")

lines11 = []
for st in C.STRATEGIES:
    a = summary["candidate_level_majority"][st]["output_only"]
    b = summary["candidate_level_majority"][st]["beacon"]
    disc = sum(MCN_EVAL[st][s]["detection"]["beacon_only"] + MCN_EVAL[st][s]["detection"]["output_only_only"] for s in SEEDS)
    pmin = min(MCN_EVAL[st][s]["detection"]["p"] for s in SEEDS)
    lines11.append(
        f"{STRAT_LABEL[st]} & {pct(a['TP']/60)} & {pct(b['TP']/60)} & {pct(a['FC']/60)} & {pct(b['FC']/60)} & "
        f"{pct(a['TN']/16)} & {pct(b['TN']/16)} & {pct(b['IC']/76)} & {disc} & {pmin:.3g} \\\\")
(C.SUMMARY_DIR / "table11_rows.tex").write_text("\n".join(lines11) + "\n", encoding="utf-8")

lines_seed = []
for st in C.STRATEGIES:
    for ev in EV:
        for s in SEEDS:
            r = per_seed[st][ev][s]
            lines_seed.append(
                f"{STRAT_LABEL[st]} & {EVAL_LABEL[ev]} & {s} & {r['TP']} & {pct(r['recall'])} {ci_str(r['TP'],60)} & "
                f"{r['FC']} & {pct(r['fcr'])} {ci_str(r['FC'],60)} & {r['TN']}/16 & {r['IC_def']+r['IC_eq']} \\\\")
(C.SUMMARY_DIR / "tableS_per_seed_rows.tex").write_text("\n".join(lines_seed) + "\n", encoding="utf-8")

short = {"input distribution (exposed by a stronger generator under the 12-field contract)": "Input distribution",
         "observation contract (difference only in unobserved state)": "Observation contract",
         "input and observation contracts (field not settable through the harness, effect unobserved)": "Input + observation contract",
         "no observable difference found (candidate equivalence suspected)": "None found (equivalent?)"}
lines_attr = []
for c in ORIGINAL_FC:
    a = ATTR[c]
    p = a["primary_detection_fraction"]
    d = a["diagnostic_seeds_detected"]
    obs = ", ".join(x.replace("_", "\\_") for x in a["differing_observables_extended"]) or "--"
    lines_attr.append(
        f"{c.replace('_', chr(92) + '_')} & {int(5*p['random'])}/5 & {int(5*p['hypothesis'])}/5 & {int(5*p.get('atheris', 0))}/5 & "
        f"{d['I0_random|O1_extended']}/5 & {d['I1_hypothesis|O1_extended']}/5 & {d['I2_hypothesis_extended|O1_extended']}/5 & {short[a['attributed_cause']]} \\\\")
(C.SUMMARY_DIR / "table_attribution_rows.tex").write_text("\n".join(lines_attr) + "\n", encoding="utf-8")

print(json.dumps({st: summary["candidate_level_majority"][st] for st in C.STRATEGIES}, indent=1))
print(json.dumps(summary["seed_summary"], indent=1)[:3000])
print("union any:", len(union_any), "never:", summary["never_detected_by_any_strategy"])
print("IC reasons:", IC_REASONS)
print("McNemar strategies:", json.dumps(MCN_STRAT, indent=0)[:1500])
print("diag cells:", diag_full)
for c in ORIGINAL_FC:
    print(c, ATTR[c]["primary_detection_fraction"], ATTR[c]["attributed_cause"][:40])
