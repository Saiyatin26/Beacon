"""B1: generate and record the random differential-testing suites (5 seeds x 500 valid inputs)."""
import revision_config as C  # noqa: F401  (sets sys.path)
from experiments.benchmark_cases import reference_runner
from src.baselines.random_strategy import generate_random_suite

for seed in C.SEEDS:
    s = generate_random_suite(C.BUDGET, seed, reference_runner)
    C.write_json(C.suite_path("random", seed), s)
    print(f"random seed={seed} n={len(s['inputs'])} invalid={s['invalid_rejected']} digest={s['digest'][:16]} t={s['generation_seconds']:.3f}s")
