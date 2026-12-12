"""Recomputes the design-analysis numbers of the manuscript (RQ2) with the implementation's scorer.

These are calculations on the scoring function, not measurements on a subject program:
weight sensitivity, evidence availability, input requirements, per-factor shortfalls and
aggregation rules (Supplementary Tables S7, S8, S9, S-D.1 and S-H.2, Figures S6-S13).

    python experiments/design_analysis.py      # writes results/design_analysis.json
"""
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from certification.scorer import EVIDENCE_SCORE_WEIGHTS, evidence_adjusted_score  # noqa: E402

NAMES = list(EVIDENCE_SCORE_WEIGHTS)
W = np.array([EVIDENCE_SCORE_WEIGHTS[n] for n in NAMES])
SCENARIOS = {"perfect": [1, 1, 1, 1, 1, 1], "degraded": [0.7, 0.6, 0.8, 0.9, 1, 1], "poor": [0.3, 0.4, 0.5, 0.6, 1, 1]}
SEED, DRAWS, CONCENTRATION, BOUND_DRAWS = 12345, 20_000, 40, 5_000


def score(r, factors):
    return evidence_adjusted_score(r, dict(zip(NAMES, factors)))[:2]


def weight_sensitivity():
    draws = np.random.default_rng(SEED).dirichlet(CONCENTRATION * W, DRAWS)
    out = {}
    for name, f in SCENARIOS.items():
        f = np.array(f, float)
        base = score(0.95, f)[0]
        s = 0.95 * draws @ f
        out[name] = {"default": base, "mean": s.mean(), "p05": np.quantile(s, 0.05), "p95": np.quantile(s, 0.95),
                     **{f"flip_percent_{t}": 100 * np.mean((s >= t - 1e-12) != (base >= t - 1e-12)) for t in (0.70, 0.80)}}
    f = np.array(SCENARIOS["degraded"], float)
    d = draws[:BOUND_DRAWS]
    bound = 0.5 * np.abs(d - W).sum(axis=1) * (f.max() - f.min())
    out["proposition_2_bound_violations"] = int(np.sum(np.abs(d @ f - W @ f) > bound + 1e-12))
    out["proposition_2_draws_checked"] = BOUND_DRAWS
    return out


def availability():
    f = SCENARIOS["degraded"]
    full = score(1.0, f)[1]
    renorm, conservative = [], []
    for k in range(1, 7):
        for keep in combinations(range(6), k):
            renorm.append(score(1.0, [f[i] if i in keep else None for i in range(6)])[1])
            conservative.append(sum(W[i] * f[i] for i in keep))
    return {"patterns": len(renorm), "full_quality": full,
            "percent_above_full": 100 * sum(q > full + 1e-9 for q in renorm) / len(renorm),
            "max_renormalized": max(renorm), "max_conservative": max(conservative)}


def min_inputs(theta, other=1.0):
    """Smallest n of 100 target inputs that reaches theta at R = 1 (input coverage = n/100), or None."""
    return next((n for n in range(101) if score(1.0, [other, n / 100, other, other, other, other])[0] >= theta - 1e-9), None)


def random_inputs_needed(p, confidence=0.95):
    return math.ceil(math.log(1 - confidence) / math.log(1 - p))


def aggregation():
    cases = {"1 test, weak evidence": (1, 0.5), "R=.95, degraded": (0.95, 0.775), "R=.95, poor": (0.95, 0.51),
             "zero oracle coverage": (1, 0.7), "R=.80, perfect": (0.8, 1), "R=.50, perfect": (0.5, 1)}
    return {k: {"product": r * q, "min": min(r, q), "geometric": math.sqrt(r * q), "arithmetic": (r + q) / 2,
                "harmonic": 2 * r * q / (r + q)} for k, (r, q) in cases.items()}


result = {
    "seed": SEED, "dirichlet_draws": DRAWS, "dirichlet_concentration": CONCENTRATION,
    "weight_sensitivity": weight_sensitivity(),
    "availability": availability(),
    "scenario_scores": {"perfect": score(0.95, SCENARIOS["perfect"]), "degraded": score(0.95, SCENARIOS["degraded"]),
                        "poor": score(0.95, SCENARIOS["poor"]), "moderate_behavior": score(0.80, SCENARIOS["perfect"]),
                        "zero_behavior": score(0.0, SCENARIOS["perfect"])},
    "zero_oracle_coverage_score": score(1.0, [0, 1, 1, 1, 1, 1])[0],
    "reliability_0.89_score": score(1.0, [1, 1, 0.89, 1, 1, 1])[0],
    "max_gain_from_hiding_a_zero_factor": max(1.0 - score(1.0, [0 if i == j else 1 for i in range(6)])[1] for j in range(6)),
    "min_inputs_of_100": {str(t): min_inputs(t) for t in (0.70, 0.80, 0.90, 0.95)},
    "min_inputs_of_100_theta_0.95_other_factors": {str(o): min_inputs(0.95, o) for o in (0.95, 0.90)},
    "random_inputs_for_95_percent_exposure": {"p=0.01": random_inputs_needed(0.01), "p=0.001": random_inputs_needed(0.001)},
    "largest_single_factor_shortfall": {str(t): dict(zip(NAMES, [min(1.0, (1 - t) / w) for w in W])) for t in (0.80, 0.90, 0.95)},
    "min_oracle_coverage": {str(t): max(0.0, 1 - (1 - t) / W[0]) for t in (0.70, 0.80, 0.90, 0.95)},
    "aggregation_rules": aggregation(),
}
rounded = json.loads(json.dumps(result, default=float), parse_float=lambda x: round(float(x), 4))
(ROOT / "results" / "design_analysis.json").write_bytes((json.dumps(rounded, indent=1) + "\n").encode("utf-8"))
print(json.dumps(rounded, indent=1))
