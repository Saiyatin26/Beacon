"""Generate and freeze the extended-input Hypothesis suites (I2) used by the observation
diagnostic and by experiment E1.

Hypothesis output for a fixed @seed is stable only within an identical process history:
generating several suites in one process, or after other Hypothesis runs, can change the
examples drawn. Each seed is therefore generated in its own fresh interpreter and written
to datasets/test_inputs/hypothesis_extended/seed_<s>.json together with its digest; the
20,000-input label-validation pool (seed 424242) is frozen the same way.
Downstream scripts load these files; they never regenerate the suites.

    python experiments/generate_extended_suites.py            # all seeds, skip existing
    python experiments/generate_extended_suites.py --force    # regenerate
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import revision_config as C  # noqa: E402

STRATEGY = "hypothesis_extended"


LABEL_POOL_SEED, LABEL_POOL_SIZE = 424242, 20_000


def label_pool_path() -> Path:
    return C.INPUTS_DIR / STRATEGY / f"label_pool_seed_{LABEL_POOL_SEED}.json.gz"


def _one(seed: int) -> None:
    import time
    import hypothesis
    from experiments.run_observation_diagnostic import extended_inputs, hypothesis_suite
    from src.baselines.input_contract import suite_digest

    pool = seed == LABEL_POOL_SEED
    n = LABEL_POOL_SIZE if pool else C.BUDGET
    t0 = time.perf_counter()
    inputs = hypothesis_suite(extended_inputs(), n, seed)
    C.write_json(label_pool_path() if pool else C.suite_path(STRATEGY, seed), {
        "strategy": STRATEGY, "seed": seed, "budget": n, "inputs": inputs,
        "digest": suite_digest(inputs), "generation_seconds": time.perf_counter() - t0,
        "hypothesis_version": hypothesis.__version__,
        "generator": "experiments.run_observation_diagnostic.extended_inputs "
                     "(Phase.generate only, database=None, one fresh process per seed)",
    })
    print(f"{STRATEGY} seed={seed} n={len(inputs)} digest={suite_digest(inputs)[:12]}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--one":
        _one(int(sys.argv[2]))
        sys.exit(0)
    force = "--force" in sys.argv
    for s in list(C.SEEDS) + [LABEL_POOL_SEED]:
        path = label_pool_path() if s == LABEL_POOL_SEED else C.suite_path(STRATEGY, s)
        if path.exists() and not force:
            print(f"{STRATEGY} seed={s}: exists, skipped (use --force)")
            continue
        subprocess.run([sys.executable, __file__, "--one", str(s)], check=True)
