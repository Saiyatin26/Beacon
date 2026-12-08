"""Equivalent controls for the second subject: the unmodified reference and nine
semantics-preserving refactorings of it.

Each refactoring is an exact text edit of the reference (asserted to apply once).  The
rationale for equivalence is given with each edit; all controls are additionally checked
on the large label-validation pool (s2_label.py) under the full-state contract O1.
Decimal arithmetic in this program is exact: all amounts have two decimals and at most
13 digits, far below the 28-digit default context, so reordering additions is exact.
"""
from __future__ import annotations

import hashlib
import json
import re

from s2_harness import CANDIDATE_DIR, REFERENCE_SOURCE

REFACTORINGS = {
    "REF_01": ("swap the operands of the credit-limit comparison",
               [("if acct.acct_credit_limit < temp_bal:", "if temp_bal > acct.acct_credit_limit:")]),
    "REF_02": ("reorder the terms of the exact Decimal sum temp_bal",
               [("""                temp_bal = (
                    acct.acct_curr_cyc_credit
                    - acct.acct_curr_cyc_debit
                    + Decimal(str(tran.tran_amt))
                )""", """                temp_bal = (
                    Decimal(str(tran.tran_amt))
                    + acct.acct_curr_cyc_credit
                    - acct.acct_curr_cyc_debit
                )""")]),
    "REF_03": ("replace the conditional expression for the transaction date by `or`",
               [('tran_date = tran.tran_orig_ts[:10] if tran.tran_orig_ts else ""',
                 'tran_date = (tran.tran_orig_ts or "")[:10]')]),
    "REF_04": ("invert the credit/debit test and swap its branches",
               [("""    if amt >= 0:
        acct.acct_curr_cyc_credit += amt
    else:
        acct.acct_curr_cyc_debit += amt""", """    if amt < 0:
        acct.acct_curr_cyc_debit += amt
    else:
        acct.acct_curr_cyc_credit += amt""")]),
    "REF_05": ("set the return code with a conditional expression",
               [("""    if result.reject_count > 0:
        result.return_code = 4""", """    result.return_code = 4 if result.reject_count > 0 else result.return_code""")]),
    "REF_06": ("rename the local variable fail_desc to reason_text", "RENAME"),
    "REF_07": ("expand the augmented category-balance update",
               [("existing.tran_cat_bal += amt", "existing.tran_cat_bal = existing.tran_cat_bal + amt")]),
    "REF_08": ("extract the expiration test into a helper function",
               [("""                    if acct.acct_expiration_date < tran_date:
                        fail_reason = FAIL_EXPIRED""", """                    if _is_expired(acct, tran_date):
                        fail_reason = FAIL_EXPIRED"""),
                ("""def _format_bal(d: Decimal) -> str:""", """def _is_expired(acct: AccountRecord, tran_date: str) -> bool:
    return acct.acct_expiration_date < tran_date


def _format_bal(d: Decimal) -> str:""")]),
    "REF_09": ("update the cycle totals before the current balance (independent fields)",
               [("""    acct.acct_curr_bal += amt
    if amt >= 0:
        acct.acct_curr_cyc_credit += amt
    else:
        acct.acct_curr_cyc_debit += amt""", """    if amt >= 0:
        acct.acct_curr_cyc_credit += amt
    else:
        acct.acct_curr_cyc_debit += amt
    acct.acct_curr_bal += amt""")]),
}


def main() -> None:
    src = REFERENCE_SOURCE.read_text(encoding="utf-8")
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    manifest = [{"case_id": "CTRL_00", "description": "unmodified reference",
                 "sha256": hashlib.sha256(src.encode()).hexdigest()}]
    (CANDIDATE_DIR / "CTRL_00.py").write_text(src, encoding="utf-8")
    for cid, (desc, edits) in REFACTORINGS.items():
        out = src
        if edits == "RENAME":
            assert len(re.findall(r"\bfail_desc\b", out)) == 6
            out = re.sub(r"\bfail_desc\b", "reason_text", out)
        else:
            for old, new in edits:
                assert out.count(old) == 1, (cid, old[:50])
                out = out.replace(old, new)
        (CANDIDATE_DIR / f"{cid}.py").write_text(out, encoding="utf-8")
        manifest.append({"case_id": cid, "description": desc, "sha256": hashlib.sha256(out.encode()).hexdigest()})
    (CANDIDATE_DIR / "controls_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(len(manifest), "controls")


if __name__ == "__main__":
    main()
