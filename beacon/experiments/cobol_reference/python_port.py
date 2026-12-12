"""Adapter for the third-party Python port of CBTRN02C (masquerade-cobol) and its mutants:
returns the same observation as cobol_cbtrn02c.run() for a padded input."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "subject2"))
import s2_harness as H  # noqa: E402
import cobol_cbtrn02c as K  # noqa: E402


def _m(v) -> str:
    return f"{Decimal(str(v)).quantize(Decimal('0.01')) + 0:.2f}"


def run(mod, inp: dict) -> dict:
    inp = K.pad(inp)
    accounts = {a["ACCT_ID"]: H.AccountRecord(
        acct_id=a["ACCT_ID"], acct_active_status="Y", acct_curr_bal=Decimal(a["CURR_BAL"]),
        acct_credit_limit=Decimal(a["CREDIT_LIMIT"]), acct_curr_cyc_credit=Decimal(a["CYC_CREDIT"]),
        acct_curr_cyc_debit=Decimal(a["CYC_DEBIT"]), acct_expiration_date=a["EXPIRATION_DATE"])
        for a in inp["ACCOUNTS"]}
    xrefs = {x["CARD_NUM"]: H.CardXrefRecord(xref_card_num=x["CARD_NUM"], xref_cust_id=1, xref_acct_id=x["ACCT_ID"])
             for x in inp["XREFS"]}
    cats = {(c["ACCT_ID"], c["TYPE_CD"], c["CAT_CD"]): H.TranCatBalRecord(
        trancat_acct_id=c["ACCT_ID"], trancat_type_cd=c["TYPE_CD"], trancat_cd=c["CAT_CD"],
        tran_cat_bal=Decimal(c["BAL"])) for c in inp["TCATBALS"]}
    trans = [H.DalyTranRecord(
        tran_id=t["TRAN_ID"], tran_type_cd=t["TYPE_CD"], tran_cat_cd=t["CAT_CD"], tran_source=t["SOURCE"],
        tran_desc=t["DESC"], tran_amt=float(t["AMT"]), tran_card_num=t["CARD_NUM"], tran_orig_ts=t["ORIG_TS"])
        for t in inp["TRANSACTIONS"]]
    ar, cr = mod.AccountRepository(accounts), mod.TcatbalRepository(cats)
    res = mod.post_daily_transactions(trans, mod.XrefRepository(xrefs), ar, cr, logger=lambda _: None)
    A = {str(k): {"CURR_BAL": _m(v.acct_curr_bal), "CREDIT_LIMIT": _m(v.acct_credit_limit),
                  "CYC_CREDIT": _m(v.acct_curr_cyc_credit), "CYC_DEBIT": _m(v.acct_curr_cyc_debit),
                  "ACTIVE_STATUS": v.acct_active_status, "EXPIRATION_DATE": v.acct_expiration_date}
         for k, v in ar._accounts.items()}
    C = [[v.trancat_acct_id, v.trancat_type_cd, v.trancat_cd, _m(v.tran_cat_bal)] for v in cr._records.values()]
    T = [{"TRAN_ID": p.tran_id, "TYPE_CD": p.tran_type_cd, "CAT_CD": p.tran_cat_cd, "AMT": _m(p.tran_amt),
          "SOURCE": p.tran_source, "DESC": p.tran_desc, "CARD_NUM": p.tran_card_num, "ORIG_TS": p.tran_orig_ts}
         for p in res.posted_transactions]
    R = [[r.tran_data.tran_id, r.fail_reason, r.fail_reason_desc] for r in res.rejected_records]
    return K.observation(inp, res.transaction_count, res.reject_count, res.return_code, A, C, T, R)
