"""Fixes the ground truth of the second subject before the comparison is run.

Input: results/subject2/raw/label_validation.json (s2_label.py).
  * candidates that diverged on the label pool        -> DEFECTIVE (witness recorded there)
  * candidates that never diverged                     -> must have a written argument below;
    they are labeled EQUIVALENT (mutants: "equivalent mutant"; refactorings: "control")
The script refuses to run if a surviving candidate has no argument or an argued candidate
diverged, so the labels cannot silently drift.
Output: experiments/subject2/ground_truth.json
"""
from __future__ import annotations

import json

import s2_harness as H

# Arguments for every candidate that survived the 30,000-input label pool under O1.
EQUIVALENCE_ARGUMENTS = {
    "CTRL_00": "Unmodified reference.",
    "MUT_006": "Deletes the initialisation fail_desc = \"\". fail_desc is read only when a reject record is "
               "written; a reject is written only when fail_reason != 0, and every branch that sets a non-zero "
               "fail_reason also sets fail_desc in the same iteration.",
    "MUT_007": "Deletes xref = None; the next statement unconditionally assigns xref.",
    "MUT_008": "Deletes acct = None. acct is read only in the posting condition `fail_reason == 0 and ... and acct "
               "is not None`; when the account lookup is skipped (xref is None) fail_reason is 100, so the "
               "short-circuit `and` never reads acct, and otherwise acct is assigned by the lookup.",
    "MUT_016": "Replaces reject_count > 0 by reject_count != 0; reject_count starts at 0 and is only incremented.",
    "MUT_041": "Replaces fail_reason == 0 by fail_reason <= 0 in the posting condition; fail_reason is always "
               "0, 100, 101, 102 or 103, never negative.",
    "MUT_058": "Replaces fail_reason == 0 by fail_reason <= 0 before the expiration check; same argument as MUT_041.",
    "MUT_080": "Deletes the assignment of the local variable cat_key, which is never read.",
    "MUT_086": "Deletes account_repo.update(acct). acct is the object stored in the repository (find() returns the "
               "stored record) and is modified in place, and update() would store the same object under the same "
               "key, so the repository state is identical.",
    "MUT_092": "Deletes tcatbal_repo.upsert(existing) on the update path. existing is the stored record, modified "
               "in place; upsert() would store the same object under the same key.",
}


# Survivors judged NOT equivalent: a hand-constructed witness that this script verifies.
MANUAL_WITNESSES = {
    "MUT_095": ("Replaces amt >= 0 by amt > 0, so a zero amount is added to the cycle debit instead of the cycle "
                "credit. With a cycle credit of -0.00 (a valid S9(10)V99 value) the reference's sum gives 0.00 "
                "while the mutant leaves -0.00, so the account record differs.",
                {"ACCOUNTS": [{"ACCT_ID": 100000001, "CREDIT_LIMIT": "1000.00", "CURR_BAL": "0.00",
                               "CYC_CREDIT": "-0.00", "CYC_DEBIT": "0.00", "EXPIRATION_DATE": "2099-12-31"}],
                 "XREFS": [{"CARD_NUM": "4111000000000001", "ACCT_ID": 100000001}], "TCATBALS": [],
                 "TRANSACTIONS": [{"TRAN_ID": "TRN0000000000000", "CARD_NUM": "4111000000000001", "TYPE_CD": "01",
                                   "CAT_CD": 1, "AMT": "0.00", "ORIG_TS": "2026-04-09-12.00.00.000000",
                                   "SOURCE": "POS", "DESC": "x"}]}),
}


def main() -> None:
    lv = json.loads((H.RAW_DIR / "label_validation.json").read_text(encoding="utf-8"))["candidates"]
    controls = {m["case_id"]: m for m in json.loads((H.CANDIDATE_DIR / "controls_manifest.json").read_text())}
    mutants = {m["case_id"]: m for m in json.loads((H.CANDIDATE_DIR / "manifest.json").read_text())}
    survivors = {c for c, v in lv.items() if not v["diverged"]}
    refactorings = {c for c in controls if c.startswith("REF_")}
    diverged_controls = sorted(c for c in controls if lv[c]["diverged"])
    if diverged_controls:
        raise SystemExit(f"controls diverged (not equivalent): {diverged_controls}")
    ref = H.runner(H.reference_module(), True)
    for cid, (_, w) in MANUAL_WITNESSES.items():
        assert H.is_schema_valid(w) and H.reference_accepts(w), cid
        r, c = ref(w), H.runner(H.candidate_module(cid), True)(w)
        if r == c:
            raise SystemExit(f"manual witness of {cid} does not diverge")
        MANUAL_WITNESSES[cid] = MANUAL_WITNESSES[cid] + (sorted(k for k in r if r.get(k) != c.get(k)),)
    missing = sorted(survivors - set(EQUIVALENCE_ARGUMENTS) - refactorings - set(MANUAL_WITNESSES))
    wrong = sorted(set(EQUIVALENCE_ARGUMENTS) - survivors)
    if missing or wrong:
        raise SystemExit(f"survivors without argument: {missing}; argued but diverged: {wrong}")
    cases = {}
    for cid, v in sorted(lv.items()):
        if v["diverged"]:
            fd = v["first_divergence"]
            cases[cid] = {"label": "DEFECTIVE", "kind": "mutant", "operator": mutants[cid]["operator"],
                          "line": mutants[cid]["line"], "original": mutants[cid]["original"],
                          "mutated": mutants[cid]["mutated"],
                          "basis": "diverged on the label pool under O1",
                          "witness_pool_index": fd["index"],
                          "witness_differing_observables": fd.get("differing_observables"),
                          "witness_candidate_exception": fd.get("candidate_exception")}
        elif cid in MANUAL_WITNESSES:
            arg, w, obs = MANUAL_WITNESSES[cid]
            cases[cid] = {"label": "DEFECTIVE", "kind": "mutant", "operator": mutants[cid]["operator"],
                          "line": mutants[cid]["line"], "original": mutants[cid]["original"],
                          "mutated": mutants[cid]["mutated"],
                          "basis": "survived the label pool; hand-constructed witness verified to diverge under O1",
                          "argument": arg, "manual_witness": w, "witness_differing_observables": obs}
        elif cid in mutants:
            cases[cid] = {"label": "EQUIVALENT", "kind": "equivalent mutant", "operator": mutants[cid]["operator"],
                          "line": mutants[cid]["line"], "original": mutants[cid]["original"],
                          "mutated": mutants[cid]["mutated"],
                          "basis": "no divergence on the 30,000-input label pool under O1; manual argument",
                          "argument": EQUIVALENCE_ARGUMENTS[cid]}
        else:
            cases[cid] = {"label": "EQUIVALENT", "kind": "control", "description": controls[cid]["description"],
                          "basis": "semantics-preserving by construction; no divergence on the label pool under O1",
                          "argument": EQUIVALENCE_ARGUMENTS.get(cid, controls[cid]["description"])}
    doc = {"definition": "DEFECTIVE iff some contract-valid input makes the full-state observation (O1) differ "
                         "from the reference or makes the candidate raise",
           "label_pool": "20,000 rule-boundary batches + 10,000 Hypothesis batches (seed 777777), O1",
           "fixed_before_comparison": True, "cases": cases}
    (H.S2_DIR / "ground_truth.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    labels = [c["label"] for c in cases.values()]
    print(len(cases), "cases:", labels.count("DEFECTIVE"), "defective,", labels.count("EQUIVALENT"), "equivalent")


if __name__ == "__main__":
    main()
