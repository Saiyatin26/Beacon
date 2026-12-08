"""B3 - Coverage-guided differential fuzzing with Atheris (libFuzzer).

Run as a subprocess (libFuzzer owns the process and exits when done):

    python -m src.baselines.atheris_fuzz --case DEF_CALC_01 --seed 12345 \
        --budget 500 --out datasets/test_inputs/atheris/DEF_CALC_01/seed_12345.json

Harness:
  * raw bytes are decoded with atheris.FuzzedDataProvider into the 14-field
    COACTUPC input contract (categorical fields by index; string fields as raw
    latin-1 bytes of length 0..width+2, so over-wide or non-printable values are
    possible and are rejected as *invalid raw inputs*);
  * a schema-valid input is executed on the reference; if the reference raises the
    input is invalid; otherwise the candidate is executed as well;
  * coverage feedback comes from atheris instrumentation of the reference module,
    the candidate module and the shared CardDemo data module (differential fuzzing);
    libFuzzer keeps inputs that increase coverage in its corpus directory and
    mutates them;
  * each (candidate, seed) gets a fuzzing campaign with a fixed raw-execution budget
    (default 20,000 libFuzzer executions, -len_control=0);
  * admission: every distinct valid input in libFuzzer's coverage-retained corpus is
    admitted first (these are the inputs that increased coverage); the suite is then
    filled to `budget` with a seeded uniform sample of the other distinct valid inputs
    the coverage-guided campaign produced.  Invalid raw inputs, duplicate valid
    inputs, raw executions, corpus size and wall time are reported separately as
    fuzzing overhead and are NOT part of the 500-input paired budget.
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import random
import sys
import time
from pathlib import Path

BEACON_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BEACON_DIR))

import atheris  # noqa: E402

from experiments.benchmark_cases import make_candidate_runner, reference_runner  # noqa: E402
from src.baselines.input_contract import (  # noqa: E402
    ACTION_DOMAIN,
    EIBAID_DOMAIN,
    STRING_FIELDS,
    canonical_key,
    is_schema_valid,
    suite_digest,
)


_PRINTABLE = "".join(chr(c) for c in range(0x20, 0x7F))
DECODER = {"mode": "raw"}  # "raw" (frozen B3) or "printable" (tuned variant B3-T)


def decode(data: bytes) -> dict:
    if DECODER["mode"] == "printable":
        return decode_printable(data)
    fdp = atheris.FuzzedDataProvider(data)
    inp = {
        "EIBCALEN": fdp.ConsumeIntInRange(0, 32767),
        "EIBAID": EIBAID_DOMAIN[fdp.ConsumeIntInRange(0, len(EIBAID_DOMAIN) - 1)],
        "ACTION": ACTION_DOMAIN[fdp.ConsumeIntInRange(0, len(ACTION_DOMAIN) - 1)],
    }
    for field, width in STRING_FIELDS.items():
        n = fdp.ConsumeIntInRange(0, width + 2)
        inp[field] = fdp.ConsumeBytes(n).decode("latin-1")
    return inp


def decode_printable(data: bytes) -> dict:
    """Structure-aware decoder of the tuned variant: every string field is mapped onto
    printable ASCII and clamped to its COBOL width, so every decoded input is
    schema-valid.  Raw bytes that already are printable (e.g. dictionary tokens) are
    kept unchanged."""
    fdp = atheris.FuzzedDataProvider(data)
    inp = {
        "EIBCALEN": fdp.ConsumeIntInRange(0, 32767),
        "EIBAID": EIBAID_DOMAIN[fdp.ConsumeIntInRange(0, len(EIBAID_DOMAIN) - 1)],
        "ACTION": ACTION_DOMAIN[fdp.ConsumeIntInRange(0, len(ACTION_DOMAIN) - 1)],
    }
    for field, width in STRING_FIELDS.items():
        n = fdp.ConsumeIntInRange(0, width)
        raw = fdp.ConsumeBytes(n)
        inp[field] = "".join(chr(b) if 0x20 <= b < 0x7F else _PRINTABLE[b % len(_PRINTABLE)] for b in raw)
    return inp


def _instrument_module(mod) -> None:
    for obj in list(vars(mod).values()):
        if getattr(obj, "__module__", None) != mod.__name__:
            continue
        if isinstance(obj, type):
            for attr in list(vars(obj).values()):
                fn = getattr(attr, "__func__", attr)
                if hasattr(fn, "__code__"):
                    atheris.instrument_func(fn)
        elif hasattr(obj, "__code__"):
            atheris.instrument_func(obj)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--budget", type=int, default=500)
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw-budget", type=int, default=20_000)
    ap.add_argument("--decoder", choices=["raw", "printable"], default="raw")
    ap.add_argument("--dict", default=None, help="libFuzzer dictionary file (tuned variant)")
    ap.add_argument("--label", default="atheris")
    args = ap.parse_args()
    DECODER["mode"] = args.decoder

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    corpus_dir = out_path.parent / f"corpus_{args.seed}"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    for f in corpus_dir.iterdir():  # fresh corpus per run for reproducibility
        f.unlink()

    candidate = make_candidate_runner(args.case)
    # Coverage instrumentation of the program under test only: the reference model,
    # the candidate module and the shared CardDemo data classes.
    import coactupc
    import carddemo_data
    _instrument_module(coactupc)
    _instrument_module(carddemo_data)
    _instrument_module(sys.modules[f"mutant_{args.case}"])

    state = {
        "raw": 0, "invalid_schema": 0, "invalid_reference": 0, "duplicate_valid": 0,
        "candidate_exceptions": 0, "t0": time.perf_counter(), "written": False,
    }
    distinct_valid: list[dict] = []
    seen: set[str] = set()

    def dump(reached: bool) -> None:
        if state["written"]:
            return
        state["written"] = True
        elapsed = time.perf_counter() - state["t0"]
        # 1) coverage-retained corpus inputs (decoded, valid, distinct)
        corpus_inputs, corpus_keys = [], set()
        corpus_files = sorted(corpus_dir.iterdir())
        for f in corpus_files:
            inp = decode(f.read_bytes())
            key = canonical_key(inp)
            if key in seen and key not in corpus_keys:
                corpus_keys.add(key)
                corpus_inputs.append(inp)
        # 2) seeded uniform fill from the other distinct valid inputs of the campaign
        rest = [i for i in distinct_valid if canonical_key(i) not in corpus_keys]
        rng = random.Random(args.seed)
        need = max(0, args.budget - len(corpus_inputs))
        fill = rng.sample(rest, min(need, len(rest)))
        admitted = (corpus_inputs + fill)[: args.budget]
        payload = {
            "strategy": args.label,
            "decoder": args.decoder,
            "dictionary": args.dict,
            "case_id": args.case,
            "seed": args.seed,
            "budget": args.budget,
            "budget_reached": reached,
            "inputs": admitted,
            "digest": suite_digest(admitted),
            "generation_seconds": elapsed,
            "raw_generated": state["raw"],
            "invalid_rejected": state["invalid_schema"] + state["invalid_reference"],
            "invalid_schema": state["invalid_schema"],
            "invalid_reference": state["invalid_reference"],
            "duplicate_valid": state["duplicate_valid"],
            "candidate_exceptions_during_fuzzing": state["candidate_exceptions"],
            "coverage_corpus_files": len(corpus_files),
            "coverage_corpus_valid_admitted": len(corpus_inputs),
            "distinct_valid_generated": len(distinct_valid),
            "raw_execution_budget": args.raw_budget,
            "atheris_version": getattr(atheris, "__version__", "unknown"),
            "generator": "src.baselines.atheris_fuzz (libFuzzer; coverage instrumentation of reference, candidate and data module)",
        }
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, out_path)

    atexit.register(lambda: dump(len(distinct_valid) >= args.budget))

    def test_one_input(data: bytes) -> None:
        if state["raw"] >= args.raw_budget:  # libFuzzer exits without Python atexit
            dump(len(distinct_valid) >= args.budget)
            sys.stdout.flush()
            os._exit(0)
        state["raw"] += 1
        inp = decode(data)
        if not is_schema_valid(inp):
            state["invalid_schema"] += 1
            return
        try:
            reference_runner(inp)
        except Exception:
            state["invalid_reference"] += 1
            return
        try:
            candidate(inp)
        except Exception:
            state["candidate_exceptions"] += 1
        key = canonical_key(inp)
        if key in seen:
            state["duplicate_valid"] += 1
            return
        seen.add(key)
        distinct_valid.append(inp)

    lf_args = [sys.argv[0], str(corpus_dir), f"-seed={args.seed}", "-max_len=256", "-len_control=0",
               f"-runs={args.raw_budget + 10}", "-print_final_stats=0"]
    if args.dict:
        lf_args.append(f"-dict={args.dict}")
    atheris.Setup(lf_args, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
