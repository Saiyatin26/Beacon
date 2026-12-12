"""Compares the third-party Python port of CBTRN02C (the reference of the second subject) with the real
COBOL program on all recorded random and Hypothesis suites and on the label pool.

PORT   the port as published
FIX1   PORT with the reject-code precedence of the COBOL program (the expiry test also runs after an
       over-limit result, so code 103 replaces code 102)
FIX2   FIX1 plus the field sizes of the COBOL program (high-order digits beyond the PICTURE are lost)
If FIX2 agrees with COBOL on every input, the two causes explain every difference.
Writes results/round3/port_vs_cobol.json.    Run on Linux after build.sh (see README of this folder).
"""
from __future__ import annotations

import collections
import gzip
import json
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parents[1]
sys.path[:0] = [str(HERE), str(B / "experiments" / "subject2")]
import cobol_cbtrn02c as K  # noqa: E402
import python_port as P  # noqa: E402
import s2_harness as H  # noqa: E402
from s2_generators import label_pool  # noqa: E402


def patched(name: str, edits: list[tuple[str, str]]):
    src = H.REFERENCE_SOURCE.read_text(encoding="utf-8")
    for a, b in edits:
        assert src.count(a) == 1, (src.count(a), a)
        src = src.replace(a, b)
    m = types.ModuleType(name)
    sys.modules[name] = m
    exec(compile(src, name, "exec"), m.__dict__)
    return m


FIX1 = [("                if fail_reason == 0:\n                    tran_date", "                if True:\n                    tran_date")]
FIX2 = FIX1 + [
    ("                if acct.acct_credit_limit < temp_bal:", "                temp_bal = _pic(temp_bal, 9)\n                if acct.acct_credit_limit < temp_bal:"),
    ("        existing.tran_cat_bal += amt", "        existing.tran_cat_bal = _pic(existing.tran_cat_bal + amt, 9)"),
    ("    acct.acct_curr_bal += amt", "    acct.acct_curr_bal = _pic(acct.acct_curr_bal + amt, 10)"),
    ("        acct.acct_curr_cyc_credit += amt", "        acct.acct_curr_cyc_credit = _pic(acct.acct_curr_cyc_credit + amt, 10)"),
    ("        acct.acct_curr_cyc_debit += amt", "        acct.acct_curr_cyc_debit = _pic(acct.acct_curr_cyc_debit + amt, 10)"),
    ("\n@dataclass\nclass PostResult:", "\ndef _pic(v, digits):\n    r = abs(v) % (Decimal(10) ** digits)\n    return -r if v < 0 else r\n\n\n@dataclass\nclass PostResult:"),
]


def suites():
    for g in ("random", "hypothesis"):
        for s in H.SEEDS:
            yield g, s, json.loads((H.INPUTS_DIR / g / f"seed_{s}.json").read_text(encoding="utf-8"))["inputs"]
    # Hypothesis also draws constants from the modules that are loaded, so the pool is frozen in a file
    f = H.INPUTS_DIR / "round3_pool.json.gz"
    if not f.exists():
        f.write_bytes(gzip.compress(json.dumps(label_pool(4000, 4000), separators=(",", ":")).encode(), mtime=0))
    yield "label pool", 777777, json.loads(gzip.decompress(f.read_bytes()))


def main() -> None:
    mods = {"PORT": H.reference_module(), "FIX1": patched("fix1", FIX1), "FIX2": patched("fix2", FIX2)}
    out = collections.defaultdict(lambda: collections.Counter())
    same_idx = {}
    for g, s, inputs in suites():
        idx = [i for i, x in enumerate(inputs) if K.representable(x)]
        co = K.run_many([inputs[i] for i in idx])
        c = out[g]
        c["inputs"] += len(inputs)
        c["not representable"] += len(inputs) - len(idx)
        same = []
        for i, o in zip(idx, co):
            c["abend"] += "ABEND" in o
            for n, m in mods.items():
                p = P.run(m, inputs[i])
                c[f"{n} O1 differs"] += p != o
                c[f"{n} O0 differs"] += K.o0(p) != K.o0(o)
                if n == "PORT" and p == o:
                    same.append(i)
        same_idx[f"{g}|{s}"] = same
        print(g, s, dict(c), flush=True)
    # mismatches recorded in the study, restricted to inputs on which the port reproduces COBOL
    gt = json.loads((H.S2_DIR / "ground_truth.json").read_text(encoding="utf-8"))["cases"]
    det = {}
    import copy
    ref = H.reference_module()
    for g in ("random", "hypothesis"):
        allc, samec = [], []
        for s in H.SEEDS:
            inputs = json.loads((H.INPUTS_DIR / g / f"seed_{s}.json").read_text(encoding="utf-8"))["inputs"]
            sset = set(same_idx[f"{g}|{s}"])
            refs = [H.run(ref, copy.deepcopy(i), True) for i in inputs]
            a = b = 0
            for cid, v in gt.items():
                if v["label"] != "DEFECTIVE":
                    continue
                run, hit, hs = H.runner(H.candidate_module(cid), True), False, False
                for k, i in enumerate(inputs):
                    if hit and (hs or k not in sset):
                        continue
                    try:
                        d = run(i) != refs[k]
                    except Exception:
                        d = True
                    if d:
                        hit = True
                        hs = hs or k in sset
                    if hs:
                        break
                a += hit
                b += hs
            allc.append(a)
            samec.append(b)
        det[g] = {"defects_detected_all_inputs": allc, "defects_detected_where_port_equals_cobol": samec}
        print(g, det[g], flush=True)
    (B / "results" / "round3").mkdir(parents=True, exist_ok=True)
    (B / "results" / "round3" / "port_vs_cobol.json").write_text(json.dumps(
        {"description": __doc__, "counts": out, "detection": det}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
