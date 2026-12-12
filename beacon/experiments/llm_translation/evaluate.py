"""Runs the translations (and the third-party port) against the real COBOL program (see PROTOCOL.md).
Linux, after experiments/cobol_reference/build.sh. Writes results/llm_translation/raw.json

Text returned by a candidate is padded to its PICTURE width and reject descriptions are compared without
trailing blanks, so layout choices that the interface leaves open are not counted as defects.
"unbounded" is the COBOL behaviour without field-size truncation (FIX1 of port_vs_cobol.py, which was shown to
differ from COBOL only through field sizes). A candidate that always equals it has only field-size defects.
"""
from __future__ import annotations

import copy
import json
import sys
import types
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parents[1]
sys.path[:0] = [str(B / "experiments" / "cobol_reference")]
import port_vs_cobol as V  # noqa: E402

K, P, H = V.K, V.P, V.H


def load(path: Path):
    m = types.ModuleType(path.stem)
    sys.modules[path.stem] = m
    exec(compile(path.read_text(encoding="utf-8"), path.name, "exec"), m.__dict__)
    return m.run_batch


def observe(fn, inp: dict) -> dict:
    i = K.pad(inp)
    D = Decimal
    acc = [{"ACCT_ID": a["ACCT_ID"], "ACTIVE_STATUS": "Y", **{k: D(a[k]) for k in ("CURR_BAL", "CREDIT_LIMIT", "CYC_CREDIT", "CYC_DEBIT")},
            "EXPIRATION_DATE": a["EXPIRATION_DATE"]} for a in i["ACCOUNTS"]]
    xr = [{"CARD_NUM": x["CARD_NUM"], "ACCT_ID": x["ACCT_ID"]} for x in i["XREFS"]]
    tb = [{"ACCT_ID": c["ACCT_ID"], "TYPE_CD": c["TYPE_CD"], "CAT_CD": c["CAT_CD"], "BAL": D(c["BAL"])} for c in i["TCATBALS"]]
    tr = [{"TRAN_ID": t["TRAN_ID"], "TYPE_CD": t["TYPE_CD"], "CAT_CD": t["CAT_CD"], "SOURCE": t["SOURCE"], "DESC": t["DESC"],
           "AMT": D(t["AMT"]), "CARD_NUM": t["CARD_NUM"], "ORIG_TS": t["ORIG_TS"]} for t in i["TRANSACTIONS"]]
    r, m = fn(acc, xr, tb, tr), P._m
    A = {str(int(a["ACCT_ID"])): {**{k: m(a[k]) for k in ("CURR_BAL", "CREDIT_LIMIT", "CYC_CREDIT", "CYC_DEBIT")},
                                  "ACTIVE_STATUS": a["ACTIVE_STATUS"], "EXPIRATION_DATE": a["EXPIRATION_DATE"].ljust(10)} for a in r["accounts"]}
    C = [[int(c["ACCT_ID"]), c["TYPE_CD"].ljust(2), int(c["CAT_CD"]), m(c["BAL"])] for c in r["tcatbals"]]
    T = [{"TRAN_ID": t["TRAN_ID"].ljust(16), "TYPE_CD": t["TYPE_CD"].ljust(2), "CAT_CD": int(t["CAT_CD"]), "AMT": m(t["AMT"]),
          "SOURCE": t["SOURCE"].ljust(10), "DESC": t["DESC"].ljust(100), "CARD_NUM": t["CARD_NUM"].ljust(16),
          "ORIG_TS": t["ORIG_TS"].ljust(26)} for t in r["posted"]]
    R = [[x["TRAN_ID"].ljust(16), int(x["REASON"]), x["DESCRIPTION"].rstrip()] for x in r["rejects"]]
    return K.observation(i, r["transaction_count"], r["reject_count"], r["return_code"], A, C, T, R)


def main() -> None:
    cands = {p.stem: (lambda f: lambda i: observe(f, i))(load(p)) for p in sorted((HERE / "candidates").glob("*.py"))}
    port = H.reference_module()
    cands["third_party_port"] = lambda i: P.run(port, i)
    unb = V.patched("fix1", V.FIX1)
    res = {c: {"suites": {}, "examples": []} for c in cands}
    for g, s, inputs in V.suites():
        idx = [i for i, x in enumerate(inputs) if K.representable(x)]
        co = K.run_many([inputs[i] for i in idx])
        ub = [P.run(unb, inputs[i]) for i in idx]
        for c, fn in cands.items():
            r = {"n": len(idx), "narrow": [], "extended": [], "errors": [], "not_field_size": []}
            for i, o, u in zip(idx, co, ub):
                try:
                    p = fn(copy.deepcopy(inputs[i]))
                except Exception as e:
                    r["errors"].append(i)
                    p = {"EXCEPTION": f"{type(e).__name__}: {e}"}
                if p != o:
                    r["extended"].append(i)
                    if K.o0(p) != K.o0(o):
                        r["narrow"].append(i)
                    if p != u:
                        r["not_field_size"].append(i)
                        if len(res[c]["examples"]) < 3:
                            res[c]["examples"].append({"suite": g, "seed": s, "input": inputs[i],
                                                       "differs": {k: [o.get(k), p.get(k)] for k in sorted(set(o) | set(p)) if o.get(k) != p.get(k)}})
            res[c]["suites"][f"{g}|{s}"] = r
        print(g, s, {c: [len(res[c]["suites"][f"{g}|{s}"][k]) for k in ("narrow", "extended", "errors", "not_field_size")] for c in cands}, flush=True)
    out = B / "results" / "llm_translation" / "raw.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"description": __doc__, "candidates": res}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
