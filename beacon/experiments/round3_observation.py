"""Round 3: observation coverage = written state fields that the contract compares / written state fields.

The written fields are measured on the REFERENCE only (no candidate, no defect label): a field of the
persisted state counts as written if its value changes, or its record is created, in at least one input
of the recorded suites. A field counts as observed if the contract compares its value, directly or through
the copy that the program returns (a generous reading: a returned copy does not prove the write).
A gate "observation coverage >= 0.80" is then applied to the decisions of round3_policies.py. This gate was
proposed after the results were known, so its effect here is an illustration and not a validation.
Writes results/round3/observation.json.    Usage: python experiments/round3_observation.py
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
from pathlib import Path

B = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(B), str(B / "backend"), str(B / "experiments"), str(B / "experiments" / "subject2")]
FLOOR = 0.80


def coactupc() -> dict:
    import revision_config as C
    from experiments.run_observation_diagnostic import _module, make_runner
    mod = _module("CTRL_00")
    run = make_runner(mod, True)
    from experiments.run_observation_diagnostic import _plain
    before = {"ACCOUNT": _plain(mod._SEED_ACCOUNTS[100000001]), "CUSTOMER": _plain(mod._SEED_CUSTOMERS[1])}
    written = set()
    for st in ("random", "hypothesis", "hypothesis_extended"):
        for seed in C.SEEDS:
            for i in C.load_suite(st, seed)["inputs"]:
                o = run(i)
                for rec, key in (("ACCOUNT", "PERSISTED_ACCOUNT_100000001"), ("CUSTOMER", "PERSISTED_CUSTOMER_1")):
                    written |= {f"{rec}.{k}" for k, v in o[key].items() if v != before[rec][k]}
    narrow = {"ACCOUNT.acct_active_status", "ACCOUNT.acct_curr_bal", "ACCOUNT.acct_credit_limit",
              "ACCOUNT.acct_cash_credit_limit", "CUSTOMER.cust_last_name"}
    return {"written": sorted(written), "narrow": sorted(written & narrow), "extended": sorted(written)}


def cbtrn02c() -> dict:
    import s2_harness as H
    mod, written = H.reference_module(), set()
    for st in ("random", "hypothesis"):
        for seed in H.SEEDS:
            for i in json.loads((H.INPUTS_DIR / st / f"seed_{seed}.json").read_text(encoding="utf-8"))["inputs"]:
                o = H.run(mod, copy.deepcopy(i), True)
                for a in i["ACCOUNTS"]:
                    r = o["ACCOUNT_RECORDS"][str(a["ACCT_ID"])]
                    for src, f in (("CURR_BAL", "acct_curr_bal"), ("CYC_CREDIT", "acct_curr_cyc_credit"), ("CYC_DEBIT", "acct_curr_cyc_debit"),
                                   ("CREDIT_LIMIT", "acct_credit_limit"), ("EXPIRATION_DATE", "acct_expiration_date")):
                        x, y = r[f], a[src]
                        if (H.Decimal(x) != H.Decimal(y)) if src != "EXPIRATION_DATE" else x != y:
                            written.add(f"ACCOUNT.{f}")
                old = {(c["ACCT_ID"], c["TYPE_CD"], c["CAT_CD"]): H.Decimal(c["BAL"]) for c in i["TCATBALS"]}
                for c in map(json.loads, o["CATEGORY_BALANCES"]):
                    k = (c["trancat_acct_id"], c["trancat_type_cd"], c["trancat_cd"])
                    if k not in old:
                        written |= {f"TCATBAL.{x}" for x in c}
                    elif old[k] != H.Decimal(c["tran_cat_bal"]):
                        written.add("TCATBAL.tran_cat_bal")
                for p in o["POSTED_TRANSACTIONS"]:
                    written |= {f"TRANSACT.{k}" for k, v in p.items() if v not in ("", 0, None)}
                if o["REJECT_RECORDS"]:
                    written |= {"DALYREJS.tran_id", "DALYREJS.reason", "DALYREJS.description"}
    narrow = {"ACCOUNT.acct_curr_bal", "TRANSACT.tran_id", "DALYREJS.tran_id", "DALYREJS.reason"}
    return {"written": sorted(written), "narrow": sorted(written & narrow), "extended": sorted(written)}


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        d = {"COACTUPC": coactupc(), "CBTRN02C": cbtrn02c()}
    pol = json.loads((B / "results/round3/policies.json").read_text(encoding="utf-8"))["candidate_seed_counts"]
    out = {"description": __doc__, "floor": FLOOR, "subjects": {}}
    for s, v in d.items():
        cov = {c: len(v[c]) / len(v["written"]) for c in ("narrow", "extended")}
        gate = {}
        for key, p in pol.items():
            subj, con, gen = key.split("|")
            if subj == s and con in ("12 fields", "O0"):
                e = p["ENGINE"]
                gate[gen] = {"certified_defective": e.get("FC", 0), "certified_equivalent": e.get("TN", 0),
                             "withheld_by_gate": (e.get("FC", 0) + e.get("TN", 0)) if cov["narrow"] < FLOOR else 0}
        out["subjects"][s] = {**v, "observation_coverage": cov, "narrow_contract_with_gate": gate}
        print(s, len(v["written"]), {k: round(x, 3) for k, x in cov.items()}, v["narrow"], gate)
        print("  written:", v["written"])
    (B / "results/round3/observation.json").write_bytes(json.dumps(out, indent=1).encode())
