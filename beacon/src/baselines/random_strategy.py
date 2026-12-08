"""B1 - Random differential testing.

Uses the *unchanged* generator of the submitted study
(experiments.benchmark_cases.generate_random_valid_input, Python ``random.Random``
seeded per repetition) and admits inputs that satisfy the shared contract.
Because every input of the original generator is contract-valid, the admitted
suite for a seed is byte-identical to the suite used in the submitted study.

Distribution (documented for the replication package): the generator first draws
a transaction phase with fixed probabilities - first entry 8%, PF3 8%, PF12 8%,
account lookup 16%, validate/preview (ACTION='S') 30%, commit phase (ACTION='N')
30% - and then draws each field uniformly from a small fixed value list
(see generate_random_valid_input for the lists).
"""

from __future__ import annotations

import random
import time
from typing import Any, Callable

from experiments.benchmark_cases import generate_random_valid_input
from src.baselines.input_contract import is_schema_valid, reference_accepts, suite_digest


def generate_random_suite(budget: int, seed: int, reference_runner: Callable) -> dict[str, Any]:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    suite: list[dict[str, Any]] = []
    raw = invalid = 0
    while len(suite) < budget:
        inp = generate_random_valid_input(rng)
        raw += 1
        if is_schema_valid(inp) and reference_accepts(inp, reference_runner):
            suite.append(inp)
        else:
            invalid += 1
    elapsed = time.perf_counter() - t0
    return {
        "strategy": "random",
        "seed": seed,
        "budget": budget,
        "inputs": suite,
        "digest": suite_digest(suite),
        "generation_seconds": elapsed,
        "raw_generated": raw,
        "invalid_rejected": invalid,
        "generator": "experiments.benchmark_cases.generate_random_valid_input (Python random.Random)",
    }
