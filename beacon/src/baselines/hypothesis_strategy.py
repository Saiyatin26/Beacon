"""B2 - Property-based differential testing with Hypothesis.

Strategies are defined from the COACTUPC input schema (src/baselines/input_contract.py),
NOT from the seeded defects.  Hypothesis inputs are *not* uniformly random: the
distribution is determined by the strategy definitions below and by Hypothesis's
own generation heuristics (which favour boundary values, small/empty values and
duplicates).  The strategy definitions and the Hypothesis version are recorded
with every generated suite.

Design (per field):
  EIBCALEN          0 with weight 1/8, otherwise integers 1..32767 (PIC S9(4) COMP)
  EIBAID            sampled_from {ENTER, PF3, PF5, PF12}
  ACTION            sampled_from {'', S, E, N, C, L, F} (ACUP-CHANGE-ACTION domain)
  ACCT_ID           one of: fixture id '100000001'; '0' (spec: "must be non zero");
                    integers 0..99999999999 as text (PIC 9(11)); arbitrary printable text <= 11
  ACTIVE_STATUS     3/4 sampled_from {Y, N}; 1/4 arbitrary printable text <= 1
  CREDIT_LIMIT,
  CASH_CREDIT_LIMIT,
  CURR_BAL          3/4 decimals in [-9999999999.99, 9999999999.99] with 2 places
                    (PIC S9(10)V99, includes min/max/zero boundaries);
                    1/4 arbitrary printable text <= 15
  (duplicate)       with weight 1/4 CASH_CREDIT_LIMIT := CREDIT_LIMIT
  LAST_NAME,
  FIRST_NAME        arbitrary printable text <= 25 (includes empty and blank)
  FICO_SCORE        3/4 integers 0..999 as text (PIC 9(03)); 1/4 printable text <= 3
  ADDR_ZIP          3/4 digit strings of length 0..10; 1/4 printable text <= 10
  FROM_PROGRAM      3/4 sampled_from CardDemo callers {COMEN01C, COCRDLIC, COSGN00C};
                    1/4 printable text <= 8
  FROM_TRANID       3/4 'CM00'; 1/4 printable text <= 4
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Callable

import hypothesis
from hypothesis import HealthCheck, Phase, assume, given, seed, settings
from hypothesis import strategies as st

from src.baselines.input_contract import (
    ACTION_DOMAIN,
    EIBAID_DOMAIN,
    PRINTABLE_ASCII,
    is_schema_valid,
    reference_accepts,
    suite_digest,
)

TEXT = lambda n: st.text(alphabet=PRINTABLE_ASCII, max_size=n)  # noqa: E731


def _weighted(valid: st.SearchStrategy, arbitrary: st.SearchStrategy) -> st.SearchStrategy:
    """3/4 schema-typed value, 1/4 arbitrary printable text of the field width."""
    return st.integers(0, 3).flatmap(lambda i: arbitrary if i == 0 else valid)


_money = st.decimals(
    min_value=Decimal("-9999999999.99"),
    max_value=Decimal("9999999999.99"),
    places=2,
    allow_nan=False,
    allow_infinity=False,
).map(lambda d: f"{d:.2f}")


@st.composite
def coactupc_inputs(draw) -> dict[str, Any]:
    calen = draw(st.integers(0, 7).flatmap(lambda i: st.just(0) if i == 0 else st.integers(1, 32767)))
    inp: dict[str, Any] = {
        "EIBCALEN": calen,
        "EIBAID": draw(st.sampled_from(EIBAID_DOMAIN)),
        "ACTION": draw(st.sampled_from(ACTION_DOMAIN)),
        "ACCT_ID": draw(st.one_of(
            st.just("100000001"),
            st.just("0"),
            st.integers(0, 99999999999).map(str),
            TEXT(11),
        )),
        "ACTIVE_STATUS": draw(_weighted(st.sampled_from(["Y", "N"]), TEXT(1))),
        "CREDIT_LIMIT": draw(_weighted(_money, TEXT(15))),
        "CASH_CREDIT_LIMIT": draw(_weighted(_money, TEXT(15))),
        "CURR_BAL": draw(_weighted(_money, TEXT(15))),
        "LAST_NAME": draw(TEXT(25)),
        "FIRST_NAME": draw(TEXT(25)),
        "FICO_SCORE": draw(_weighted(st.integers(0, 999).map(str), TEXT(3))),
        "ADDR_ZIP": draw(_weighted(st.text(alphabet="0123456789", max_size=10), TEXT(10))),
        "FROM_PROGRAM": draw(_weighted(st.sampled_from(["COMEN01C", "COCRDLIC", "COSGN00C"]), TEXT(8))),
        "FROM_TRANID": draw(_weighted(st.just("CM00"), TEXT(4))),
    }
    if draw(st.integers(0, 3)) == 0:  # repeated/duplicate value where valid
        inp["CASH_CREDIT_LIMIT"] = inp["CREDIT_LIMIT"]
    return inp


def _settings(budget: int, phases) -> settings:
    return settings(
        max_examples=budget,
        phases=phases,
        database=None,
        deadline=None,
        suppress_health_check=list(HealthCheck),
        report_multiple_bugs=False,
    )


def generate_hypothesis_suite(budget: int, seed_value: int, reference_runner: Callable) -> dict[str, Any]:
    """Generation phase only: collects the first `budget` contract-valid examples."""
    suite: list[dict[str, Any]] = []
    rejected = {"n": 0, "calls": 0}

    @_settings(budget, [Phase.generate])
    @seed(seed_value)
    @given(coactupc_inputs())
    def _collect(inp):
        rejected["calls"] += 1
        if len(suite) >= budget:
            return
        if not (is_schema_valid(inp) and reference_accepts(inp, reference_runner)):
            rejected["n"] += 1
            assume(False)
        suite.append(inp)

    t0 = time.perf_counter()
    _collect()
    elapsed = time.perf_counter() - t0
    return {
        "strategy": "hypothesis",
        "seed": seed_value,
        "budget": budget,
        "inputs": suite,
        "digest": suite_digest(suite),
        "generation_seconds": elapsed,
        "raw_generated": rejected["calls"],
        "invalid_rejected": rejected["n"],
        "budget_reached": len(suite) >= budget,
        "hypothesis_version": hypothesis.__version__,
        "generator": "src.baselines.hypothesis_strategy.coactupc_inputs (Phase.generate only, database=None)",
    }


def shrink_counterexample(
    budget: int,
    seed_value: int,
    reference_runner: Callable,
    candidate_runner: Callable,
) -> dict[str, Any]:
    """Native Hypothesis differential property test with shrinking enabled.

    Reported separately from the primary 500-input budget: the number of examples
    executed before the first failure, the number of extra executions spent
    shrinking, and the minimised counterexample.
    """
    calls = {"total": 0, "first_fail_at": None}
    failures: list[dict[str, Any]] = []

    @_settings(budget, [Phase.generate, Phase.shrink])
    @seed(seed_value)
    @given(coactupc_inputs())
    def _prop(inp):
        calls["total"] += 1
        assume(is_schema_valid(inp) and reference_accepts(inp, reference_runner))
        ref = reference_runner(inp)
        try:
            cand = candidate_runner(inp)
        except Exception as exc:  # candidate-only crash is a behavioural divergence
            cand = {"__exception__": type(exc).__name__}
        if ref != cand:
            if calls["first_fail_at"] is None:
                calls["first_fail_at"] = calls["total"]
            failures.append(inp)
            raise AssertionError("differential mismatch")

    t0 = time.perf_counter()
    found = False
    try:
        _prop()
    except AssertionError:
        found = True
    elapsed = time.perf_counter() - t0
    first = calls["first_fail_at"]
    return {
        "failure_found": found,
        "executions_to_first_failure": first,
        "total_executions": calls["total"],
        "shrink_executions": (calls["total"] - first) if first is not None else 0,
        "minimal_counterexample": failures[-1] if failures else None,
        "seconds": elapsed,
    }
