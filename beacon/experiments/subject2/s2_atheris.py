"""B3 for the second subject: coverage-guided differential fuzzing of CBTRN02C with Atheris.

Same design as src/baselines/atheris_fuzz.py (B3 of COACTUPC): raw bytes are decoded with
FuzzedDataProvider into a posting batch (text fields may be up to two characters too
wide and hold any byte, so invalid raw inputs occur and are rejected); coverage feedback
comes from instrumenting the reference, the candidate and the shared data modules; one
campaign of 100,000 raw executions per (candidate, seed); the suite is every distinct valid
input in the coverage-retained corpus, then a seeded sample of the other distinct valid
inputs, up to 500.

    python s2_atheris.py --case MUT_001 --seed 12345 --out <file>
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atheris  # noqa: E402

import s2_harness as H  # noqa: E402

CARDS = ("4111000000000001", "4111000000000002", "4111000000000003")


def _txt(fdp, width: int) -> str:
    return fdp.ConsumeBytes(fdp.ConsumeIntInRange(0, width + 2)).decode("latin-1")


def _money(fdp, cents: int) -> str:
    v = fdp.ConsumeIntInRange(-cents, cents)
    sign = "-" if v < 0 else ""
    return f"{sign}{abs(v) // 100}.{abs(v) % 100:02d}"


def decode(data: bytes) -> dict:
    fdp = atheris.FuzzedDataProvider(data)
    n_acct = fdp.ConsumeIntInRange(1, 3)
    accts = [{"ACCT_ID": H.ACCOUNT_IDS[i], "CREDIT_LIMIT": _money(fdp, 999999999999),
              "CURR_BAL": _money(fdp, 999999999999), "CYC_CREDIT": _money(fdp, 999999999999),
              "CYC_DEBIT": _money(fdp, 999999999999), "EXPIRATION_DATE": _txt(fdp, 10)} for i in range(n_acct)]
    xrefs = []
    for i in range(n_acct):
        card = CARDS[i] if fdp.ConsumeBool() else _txt(fdp, 16)
        xrefs.append({"CARD_NUM": card, "ACCT_ID": H.ACCOUNT_IDS[i]})
    if fdp.ConsumeBool():
        xrefs.append({"CARD_NUM": _txt(fdp, 16), "ACCT_ID": H.MISSING_ACCOUNT_ID})
    cats = [{"ACCT_ID": H.ACCOUNT_IDS[fdp.ConsumeIntInRange(0, n_acct - 1)], "TYPE_CD": _txt(fdp, 2),
             "CAT_CD": fdp.ConsumeIntInRange(0, 9999), "BAL": _money(fdp, 99999999999)}
            for _ in range(fdp.ConsumeIntInRange(0, 4))]
    trans = []
    for k in range(fdp.ConsumeIntInRange(1, 6)):
        pick = fdp.ConsumeIntInRange(0, len(xrefs))
        card = xrefs[pick]["CARD_NUM"] if pick < len(xrefs) else _txt(fdp, 16)
        trans.append({"TRAN_ID": f"TRN{k:013d}", "CARD_NUM": card, "TYPE_CD": _txt(fdp, 2),
                      "CAT_CD": fdp.ConsumeIntInRange(0, 9999), "AMT": _money(fdp, 99999999999),
                      "ORIG_TS": _txt(fdp, 26), "SOURCE": _txt(fdp, 10), "DESC": _txt(fdp, 30)})
    return {"ACCOUNTS": accts, "XREFS": xrefs, "TCATBALS": cats, "TRANSACTIONS": trans}


def _instrument(mod) -> None:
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
    ap.add_argument("--out", required=True)
    ap.add_argument("--budget", type=int, default=H.BUDGET)
    ap.add_argument("--raw-budget", type=int, default=H.ATHERIS_RAW_BUDGET)
    args = ap.parse_args()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    corpus_dir = out_path.parent / f"corpus_{args.seed}"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    for f in corpus_dir.iterdir():
        f.unlink()

    ref_mod, cand_mod = H.reference_module(), H.candidate_module(args.case)
    import carddemo_data
    import cbtrn01c
    for m in (ref_mod, cand_mod, carddemo_data, cbtrn01c):
        _instrument(m)
    cand = H.runner(cand_mod, False)

    state = {"raw": 0, "invalid_schema": 0, "invalid_reference": 0, "duplicate_valid": 0,
             "candidate_exceptions": 0, "t0": time.perf_counter(), "written": False}
    distinct, seen = [], set()

    def dump() -> None:
        if state["written"]:
            return
        state["written"] = True
        corpus, ckeys = [], set()
        files = sorted(corpus_dir.iterdir())
        for f in files:
            inp = decode(f.read_bytes())
            key = H.canonical_key(inp)
            if key in seen and key not in ckeys:
                ckeys.add(key)
                corpus.append(inp)
        rest = [i for i in distinct if H.canonical_key(i) not in ckeys]
        fill = random.Random(args.seed).sample(rest, min(max(0, args.budget - len(corpus)), len(rest)))
        admitted = (corpus + fill)[: args.budget]
        payload = {"strategy": "atheris", "case_id": args.case, "seed": args.seed, "budget": args.budget,
                   "budget_reached": len(admitted) >= args.budget, "inputs": admitted,
                   "digest": H.suite_digest(admitted), "generation_seconds": time.perf_counter() - state["t0"],
                   "raw_generated": state["raw"],
                   "invalid_rejected": state["invalid_schema"] + state["invalid_reference"],
                   "invalid_schema": state["invalid_schema"], "invalid_reference": state["invalid_reference"],
                   "duplicate_valid": state["duplicate_valid"],
                   "candidate_exceptions_during_fuzzing": state["candidate_exceptions"],
                   "coverage_corpus_files": len(files), "coverage_corpus_valid_admitted": len(corpus),
                   "distinct_valid_generated": len(distinct), "raw_execution_budget": args.raw_budget}
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, out_path)

    atexit.register(dump)

    def one(data: bytes) -> None:
        if state["raw"] >= args.raw_budget:
            dump()
            sys.stdout.flush()
            os._exit(0)
        state["raw"] += 1
        inp = decode(data)
        if not H.is_schema_valid(inp):
            state["invalid_schema"] += 1
            return
        if not H.reference_accepts(inp):
            state["invalid_reference"] += 1
            return
        try:
            cand(inp)
        except Exception:
            state["candidate_exceptions"] += 1
        key = H.canonical_key(inp)
        if key in seen:
            state["duplicate_valid"] += 1
            return
        seen.add(key)
        distinct.append(inp)

    atheris.Setup([sys.argv[0], str(corpus_dir), f"-seed={args.seed}", "-max_len=512", "-len_control=0",
                   f"-runs={args.raw_budget + 10}", "-print_final_stats=0"], one)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
