"""Round 3: decision policies compared on the recorded evidence (no new executions).

For every recorded evaluation of the two subjects (primary, extended and tuned suites), the same
evidence (inputs, mismatches, candidate exceptions, exercised rules) is judged by
  OO       output-only: any mismatch or exception blocks certification
  GF       gates first: the evaluator of rounds 1 and 2 (experiments/baselines.py), in which the
           reliability and rule-coverage gates are tested before the mismatch gate
  ENGINE   backend/certification CertificationEngine.certify, the tool's own decision code
  SG       simple gates: OO plus non-empty input, reliability >= 0.90, rule coverage >= 0.80 and
           digest checks, with no weighted score
ENGINE receives the recorded evidence as an EvaluationResult: a candidate exception is an input whose
outcome differs and also an execution error, and the share of exercised rules is passed as coverage.
Policy: score threshold 0.90, coverage floor 0.80, reliability floor 0.90, as in the paper.

Writes results/round3/policies.json.    Usage: python experiments/round3_policies.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

B = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(B), str(B / "backend"), str(B / "experiments"), str(B / "experiments" / "subject2")]

from certification.certification_engine import CertificationEngine  # noqa: E402
from certification.models import CertificationContext, CertificationPolicy  # noqa: E402
from evaluation.models import (EvaluationResult, EvaluationSummary, EvaluationVerdict,  # noqa: E402
                               compute_evaluation_result_hash)
from threshold.models import DifferenceMetric, ThresholdResolution, ThresholdStatus, ThresholdStrategy  # noqa: E402

THETA, COV, REL = 0.90, 0.80, 0.90
ENGINE, CACHE = CertificationEngine(), {}
POLICY = CertificationPolicy(min_equivalence_score=THETA, min_oracle_coverage=COV, min_execution_reliability=REL)
THRESH = ThresholdResolution(resolution_id="R3-EXACT", metric=DifferenceMetric.ABSOLUTE_DIFF,
                             strategy=ThresholdStrategy.FIXED, status=ThresholdStatus.RESOLVED, raw_value=0.0,
                             final_value=0.0, policy_id="exact", policy_version="1.0.0")


def engine(n: int, mism: int, err: int, cov: float) -> tuple[str, float, float]:
    key = (n, mism, err, cov)
    if key not in CACHE:
        s = EvaluationSummary(total_inputs=n, evaluated_inputs=n, equivalent_inputs=n - mism, different_inputs=mism,
                              error_inputs=err, overall_verdict=EvaluationVerdict.DIFFERENT if mism else EvaluationVerdict.EQUIVALENT,
                              behavioral_score=(n - mism) / n if n else 0.0, observed_deviation=mism / n if n else 1.0,
                              coverage=cov, coverage_ratio=cov)
        r = EvaluationResult(evaluation_id="R3", application_id="round3", verdict=s.overall_verdict,
                             status=s.overall_verdict, summary=s)
        r.evaluation_hash = compute_evaluation_result_hash(r)
        ctx = CertificationContext(benchmark_id="round3", benchmark_version="1", benchmark_name="round3",
                                   benchmark_provenance="CONTROLLED", evaluation_mode="CONTROLLED",
                                   modernization_variant_id="c", modernization_variant_name="candidate",
                                   legacy_implementation_id="reference", modernized_implementation_id="candidate",
                                   legacy_implementation_hash="recorded", modernized_implementation_hash="recorded",
                                   policy_id=POLICY.policy_id, policy_version=1, policy_hash=POLICY.compute_hash(),
                                   certification_run_id="R3", run_timestamp="", run_status="")
        a = ENGINE.certify(application_id="round3", evaluation_result=r, policy=POLICY, context=ctx,
                           threshold_resolution=THRESH)
        CACHE[key] = (a.status.value, a.metrics.evidence_quality_score, a.metrics.evidence_adjusted_score)
    return CACHE[key]


def simple_gates(n: int, mism: int, err: int, cov: float) -> str:
    if mism:
        return "NOT_CERTIFIED"
    return "CERTIFIED" if n and 1 - err / n >= REL and cov >= COV else "INSUFFICIENT_COVERAGE"


def outcome(verdict: str, defective: bool) -> str:
    if verdict.startswith("CERTIFIED"):
        return "FC" if defective else "TN"
    if verdict == "NOT_CERTIFIED":
        return "TP" if defective else "FA"
    return "IC-defective" if defective else "IC-equivalent"


def blocks():
    """(subject, contract, generator, seed, case, defective, gates-first evaluation, output-only evaluation)"""
    J = lambda p: json.loads((B / p).read_text(encoding="utf-8"))  # noqa: E731
    g1 = {k: v["ground_truth"] == "DEFECTIVE" for k, v in J("results/ground_truth.json")["cases"].items()}
    g2 = {k: v["label"] == "DEFECTIVE" for k, v in J("experiments/subject2/ground_truth.json")["cases"].items()}
    ev = lambda n: J(f"results/revision/raw/evaluations/{n}.json")  # noqa: E731
    src = [("COACTUPC", "12 fields", ev("beacon"), ev("output_only"), g1)]
    t = J("results/revision/raw/atheris_tuned/evaluations.json")["evaluations"]
    for c, name in (("primary", "12 fields"), ("extended", "extended")):
        src.append(("COACTUPC", name, {"atheris_tuned": t[c]["beacon"]}, {"atheris_tuned": t[c]["output_only"]}, g1))
    x = J("results/revision/raw/extended_observation/evaluations.json")
    x = x.get("evaluations", x)
    src.append(("COACTUPC", "extended", x["beacon"], x["output_only"], g1))
    s2 = J("results/subject2/raw/evaluations.json")
    for c in ("O0", "O1"):
        src.append(("CBTRN02C", c, s2[c]["beacon"], s2[c]["output_only"], g2))
    for subj, con, be, oo, g in src:
        for gen in be:
            for seed in be[gen]:
                for case, e in be[gen][seed].items():
                    yield subj, con, gen, seed, case, g[case], e, oo[gen][seed][case]


def main() -> None:
    tab = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    agree, n_all, moved, qs = collections.Counter(), 0, collections.Counter(), collections.defaultdict(collections.Counter)
    per_case = collections.defaultdict(lambda: collections.defaultdict(list))
    for subj, con, gen, seed, case, d, e, o in blocks():
        n, mism = 500, e["mismatches"]
        f3 = e["factors"]["execution_reliability"]          # recorded as 1 - err / (n - err)
        err = round(n * (1 - f3) / (2 - f3))
        if f3 == 0:
            err = mism
        cov = e["factors"]["oracle_coverage"]
        v_eng, q, _ = engine(n, mism, err, cov)
        v = {"OO": o["verdict"], "GF": e["verdict"], "ENGINE": v_eng, "SG": simple_gates(n, mism, err, cov)}
        n_all += 1
        agree["ENGINE=SG"] += v["ENGINE"] == v["SG"]
        agree["ENGINE=OO or abstains"] += v["ENGINE"] in (v["OO"], "INSUFFICIENT_COVERAGE")
        if v["GF"] != v["ENGINE"]:
            moved[f"{subj}|{gen}|{v['GF']}->{v['ENGINE']}|{'defective' if d else 'equivalent'}"] += 1
        if v_eng == "CERTIFIED":
            qs[subj][f"{q:.4f}"] += 1
        for p, x in v.items():
            tab[f"{subj}|{con}|{gen}"][p][outcome(x, d)] += 1
            per_case[f"{subj}|{con}|{gen}"][(p, case, d)].append(outcome(x, d))
    cand = {}
    for k, dct in per_case.items():
        c = collections.defaultdict(collections.Counter)
        for (p, _, _), xs in dct.items():
            top, cnt = collections.Counter(xs).most_common(1)[0]
            c[p][top if cnt >= 3 else "no majority"] += 1
        cand[k] = {p: dict(v) for p, v in c.items()}
    out = {"description": __doc__, "evaluations": n_all, "agreement": dict(agree), "gates_first_to_engine": dict(moved),
           "engine_quality_of_certified": {k: dict(v) for k, v in qs.items()},
           "candidate_seed_counts": {k: {p: dict(c) for p, c in v.items()} for k, v in tab.items()},
           "candidate_majority_counts": cand}
    p = B / "results" / "round3" / "policies.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(json.dumps(out, indent=1).encode())
    print(json.dumps({k: out[k] for k in out if k != "description"}, indent=1))


if __name__ == "__main__":
    main()
