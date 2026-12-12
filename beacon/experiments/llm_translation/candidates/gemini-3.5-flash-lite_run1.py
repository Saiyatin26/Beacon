from datetime import datetime
from decimal import Decimal

def run_batch(accounts, xrefs, tcatbals, transactions):
    # Convert input list of accounts into a lookup dictionary by ACCT_ID for mutable in-memory updating
    # and keep a reference structure mapping keys as expected.
    # accounts schema: ACCT_ID int, ACTIVE_STATUS str, CURR_BAL, CREDIT_LIMIT, CYC_CREDIT, CYC_DEBIT Decimal, EXPIRATION_DATE str
    # Plus other fields needed from ACCOUNT-RECORD: OPEN-DATE, REISSUE-DATE, CASH-CREDIT-LIMIT, ADDR-ZIP, GROUP-ID
    acc_map = {}
    for acc in accounts:
        aid = int(acc["ACCT_ID"])
        acc_map[aid] = {
            "ACCT_ID": aid,
            "ACCT_ACTIVE_STATUS": acc.get("ACTIVE_STATUS", " "),
            "ACCT_CURR_BAL": acc.get("CURR_BAL", Decimal("0.00")),
            "ACCT_CREDIT_LIMIT": acc.get("CREDIT_LIMIT", Decimal("0.00")),
            "ACCT_CASH-CREDIT-LIMIT": acc.get("CASH_CREDIT_LIMIT", Decimal("0.00")),
            "ACCT_OPEN-DATE": acc.get("OPEN_DATE", "          "),
            "ACCT_EXPIRAION-DATE": acc.get("EXPIRATION_DATE", "          "),
            "ACCT_REISSUE-DATE": acc.get("REISSUE_DATE", "          "),
            "ACCT_CURR_CYC-CREDIT": acc.get("CYC_CREDIT", Decimal("0.00")),
            "ACCT_CURR_CYC-DEBIT": acc.get("CYC_DEBIT", Decimal("0.00")),
            "ACCT_ADDR-ZIP": acc.get("ADDR_ZIP", "          "),
            "ACCT_GROUP-ID": acc.get("GROUP_ID", "          "),
            "FILLER": acc.get("FILLER", " " * 178),
        }

    # xrefs lookup: CARD_NUM -> dict with XREF_ACCT_ID, XREF_CUST_ID, etc.
    xref_map = {}
    for xr in xrefs:
        cnum = str(xr["CARD_NUM"]).strip()
        xref_map[cnum] = {
            "XREF_CARD_NUM": cnum,
            "XREF_CUST_ID": int(xr.get("CUST_ID", 0)),
            "XREF_ACCT_ID": int(xr["ACCT_ID"]),
            "FILLER": xr.get("FILLER", " " * 14)
        }

    # tcatbals lookup: (ACCT_ID, TYPE_CD, CAT_CD) -> bal dict
    tcat_map = {}
    for tb in tcatbals:
        key = (int(tb["ACCT_ID"]), str(tb["TYPE_CD"]), int(tb["CAT_CD"]))
        tcat_map[key] = {
            "ACCT_ID": int(tb["ACCT_ID"]),
            "TYPE_CD": str(tb["TYPE_CD"]),
            "CAT_CD": int(tb["CAT_CD"]),
            "BAL": Decimal(tb["BAL"]),
            "FILLER": tb.get("FILLER", " " * 22)
        }

    posted = []
    rejects = []
    ws_transaction_count = 0
    ws_reject_count = 0

    now = datetime.now()
    db2_ts = now.strftime("%Y-%m-%d-%H.%M.%S.%f")[:22] + "0000"

    for tx in transactions:
        ws_transaction_count += 1
        fail_reason = 0
        fail_desc = " " * 76

        tran_id = str(tx.get("TRAN_ID", ""))
        type_cd = str(tx.get("TYPE_CD", ""))
        cat_cd = int(tx.get("CAT_CD", 0))
        source = str(tx.get("SOURCE", ""))
        desc = str(tx.get("DESC", ""))
        amt = Decimal(tx.get("AMT", "0.00"))
        card_num = str(tx.get("CARD_NUM", ""))
        orig_ts = str(tx.get("ORIG_TS", ""))

        merchant_id = int(tx.get("MERCHANT_ID", 0))
        merchant_name = str(tx.get("MERCHANT_NAME", ""))
        merchant_city = str(tx.get("MERCHANT_CITY", ""))
        merchant_zip = str(tx.get("MERCHANT_ZIP", ""))

        # 1500-A-LOOKUP-XREF
        xref_rec = xref_map.get(card_num.strip())
        if not xref_rec:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND".ljust(76)
        else:
            # 1500-B-LOOKUP-ACCT
            acct_id = xref_rec["XREF_ACCT_ID"]
            acct_rec = acc_map.get(acct_id)
            if not acct_rec:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND".ljust(76)
            else:
                ws_temp_bal = acct_rec["ACCT_CURR_CYC-CREDIT"] - acct_rec["ACCT_CURR_CYC-DEBIT"] + amt
                if acct_rec["ACCT_CREDIT_LIMIT"] >= ws_temp_bal:
                    pass
                else:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION".ljust(76)

                exp_date = acct_rec["ACCT_EXPIRAION-DATE"]
                orig_date_part = orig_ts[:10]
                if exp_date >= orig_date_part:
                    pass
                else:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION".ljust(76)

        if fail_reason == 0:
            # Post transaction
            proc_ts = db2_ts

            # 2700-UPDATE-TCATBAL
            tcat_key = (acct_id, type_cd, cat_cd)
            if tcat_key not in tcat_map:
                tcat_map[tcat_key] = {
                    "ACCT_ID": acct_id,
                    "TYPE_CD": type_cd,
                    "CAT_CD": cat_cd,
                    "BAL": Decimal("0.00"),
                    "FILLER": " " * 22
                }
            tcat_map[tcat_key]["BAL"] += amt

            # 2800-UPDATE-ACCOUNT-REC
            acct_rec["ACCT_CURR_BAL"] += amt
            if amt >= 0:
                acct_rec["ACCT_CURR_CYC-CREDIT"] += amt
            else:
                acct_rec["ACCT_CURR_CYC-DEBIT"] += amt

            # 2900-WRITE-TRANSACTION-FILE
            posted.append({
                "TRAN_ID": tran_id,
                "TYPE_CD": type_cd,
                "CAT_CD": cat_cd,
                "SOURCE": source,
                "DESC": desc,
                "AMT": amt,
                "MERCHANT_ID": merchant_id,
                "MERCHANT_NAME": merchant_name,
                "MERCHANT_CITY": merchant_city,
                "MERCHANT_ZIP": merchant_zip,
                "CARD_NUM": card_num,
                "ORIG_TS": orig_ts,
                "PROC_TS": proc_ts,
                "FILLER": tx.get("FILLER", " " * 20)
            })
        else:
            ws_reject_count += 1
            rejects.append({
                "TRAN_ID": tran_id,
                "REASON": fail_reason,
                "DESCRIPTION": fail_desc.strip()
            })

    return_code = 4 if ws_reject_count > 0 else 0

    # Build output accounts list matching input format expectations
    out_accounts = []
    for aid, acc in acc_map.items():
        out_accounts.append({
            "ACCT_ID": acc["ACCT_ID"],
            "ACTIVE_STATUS": acc["ACCT_ACTIVE_STATUS"],
            "CURR_BAL": acc["ACCT_CURR_BAL"],
            "CREDIT_LIMIT": acc["ACCT_CREDIT_LIMIT"],
            "CYC_CREDIT": acc["ACCT_CURR_CYC-CREDIT"],
            "CYC_DEBIT": acc["ACCT_CURR_CYC-DEBIT"],
            "EXPIRATION_DATE": acc["ACCT_EXPIRAION-DATE"]
        })

    out_tcatbals = []
    for k, tb in tcat_map.items():
        out_tcatbals.append({
            "ACCT_ID": tb["ACCT_ID"],
            "TYPE_CD": tb["TYPE_CD"],
            "CAT_CD": tb["CAT_CD"],
            "BAL": tb["BAL"]
        })

    return {
        "accounts": out_accounts,
        "tcatbals": out_tcatbals,
        "posted": posted,
        "rejects": rejects,
        "transaction_count": ws_transaction_count,
        "reject_count": ws_reject_count,
        "return_code": return_code
    }
