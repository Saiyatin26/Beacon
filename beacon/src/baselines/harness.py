"""Common paired-execution harness and evaluator adapters.

Stage separation required by the revision plan:
  (1) test generation   -> a recorded suite of contract-valid inputs (per strategy/seed[/case])
  (2) paired execution  -> each input is executed ONCE on the reference and ONCE on the
                           candidate with the existing runners, normalisation and
                           mismatch rule (dict equality over the 12 observed fields);
                           the outcome per input is recorded in an execution trace
  (3) evaluation        -> Evaluator A (output-only, experiments.baselines.evaluate_m1_output_only)
                           and Evaluator B (full BEACON, experiments.baselines.evaluate_m4_full_beacon)
                           are applied UNCHANGED to the same trace via replay runners, so
                           both evaluators see exactly the same executions.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Callable

from experiments.baselines import evaluate_m1_output_only, evaluate_m4_full_beacon
from experiments.metrics import classify_outcome

OBSERVED_FIELDS = (
    "ACTION", "ERROR", "SUCCESS", "MESSAGE", "XCTL_PROGRAM", "RETURN_TO_PREV",
    "ACCT_ID", "ACCT_STATUS", "ACCT_BAL", "CREDIT_LIMIT", "CASH_CREDIT_LIMIT", "LAST_NAME",
)

# Primary policy of the submitted study (Section 5.7 / Table S2 sensitivity setting)
THETA = 0.90
MIN_COVERAGE = 0.80
MIN_RELIABILITY = 0.90


def execute_pairs(inputs: list[dict[str, Any]], candidate_runner: Callable, reference_runner: Callable) -> dict[str, Any]:
    mismatch_idx: list[int] = []
    error_idx: list[int] = []
    field_diffs: dict[str, int] = {}
    first_example = None
    t0 = time.perf_counter()
    for i, inp in enumerate(inputs):
        ref = reference_runner(inp)  # suites only contain reference-accepted inputs
        try:
            cand = candidate_runner(inp)
        except Exception as exc:
            error_idx.append(i)
            if first_example is None:
                first_example = {"index": i, "input": inp, "candidate_exception": type(exc).__name__}
            continue
        if ref != cand:
            mismatch_idx.append(i)
            for k in OBSERVED_FIELDS:
                if ref.get(k) != cand.get(k):
                    field_diffs[k] = field_diffs.get(k, 0) + 1
            if first_example is None:
                first_example = {
                    "index": i,
                    "input": inp,
                    "differing_fields": {k: [ref.get(k), cand.get(k)] for k in OBSERVED_FIELDS if ref.get(k) != cand.get(k)},
                }
    elapsed = time.perf_counter() - t0
    return {
        "n_inputs": len(inputs),
        "mismatch_indices": mismatch_idx,
        "candidate_error_indices": error_idx,
        "field_difference_counts": field_diffs,
        "first_divergence": first_example,
        "paired_execution_seconds": elapsed,
        "executions": 2 * len(inputs),
    }


class _Replay:
    """Replays a recorded trace through the original evaluator code paths."""

    def __init__(self, inputs: list[dict[str, Any]], trace: dict[str, Any]):
        self._idx = {id(inp): i for i, inp in enumerate(inputs)}
        self._mm = set(trace["mismatch_indices"])
        self._err = set(trace["candidate_error_indices"])

    def reference(self, inp):
        return {"observation": "reference"}

    def candidate(self, inp):
        i = self._idx[id(inp)]
        if i in self._err:
            raise RuntimeError("recorded candidate execution error")
        return {"observation": "different" if i in self._mm else "reference"}


def _verdict_dict(v, ground_truth: str) -> dict[str, Any]:
    return {
        "verdict": v.verdict,
        "reason": v.verdict_reason,
        "outcome": classify_outcome(ground_truth, v.verdict),
        "R": v.behavioral_score_R,
        "Q": v.evidence_quality_Q,
        "S_adj": v.adjusted_score_S,
        "mismatches": v.mismatch_count,
        "evaluated": v.evaluated_count,
        "factors": v.factors,
        "active_gates": v.active_gates,
        "evaluator_seconds": v.elapsed_seconds,
    }


def evaluate_output_only(inputs, trace, ground_truth: str) -> dict[str, Any]:
    rp = _Replay(inputs, trace)
    v = evaluate_m1_output_only(inputs, rp.candidate, rp.reference)
    return _verdict_dict(v, ground_truth)


def evaluate_full_beacon(inputs, trace, ground_truth: str) -> dict[str, Any]:
    rp = _Replay(inputs, trace)
    v = evaluate_m4_full_beacon(
        inputs, rp.candidate, rp.reference,
        theta=THETA, min_coverage=MIN_COVERAGE, min_reliability=MIN_RELIABILITY,
    )
    return _verdict_dict(v, ground_truth)


def certificate(case, strategy: str, seed: int, suite_digest: str, ref_sha: str, ev: dict[str, Any]) -> dict[str, Any]:
    """BEACON certificate record bound by a canonical-JSON SHA-256 digest."""
    body = {
        "certificate_id": f"CERT-{strategy}-{case.case_id}-{seed}",
        "schema": "beacon-revision-certificate/1",
        "strategy": strategy,
        "case_id": case.case_id,
        "seed": seed,
        "input_set_digest": suite_digest,
        "reference_source_sha256": ref_sha,
        "candidate_source_sha256": case.source_sha256,
        "policy": {"theta": THETA, "min_coverage": MIN_COVERAGE, "min_reliability": MIN_RELIABILITY,
                   "weights": "experiments.baselines.DEFAULT_WEIGHTS"},
        "verdict": ev["verdict"],
        "verdict_reason": ev["reason"],
        "scores": {"R": ev["R"], "Q": ev["Q"], "S_adj": ev["S_adj"]},
        "evidence_factors": ev["factors"],
        "active_gates": ev["active_gates"],
    }
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"))
    body["certificate_digest_sha256"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    return body
