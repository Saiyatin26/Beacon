from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    xref_map = {x["CARD_NUM"]: x for x in xrefs}
    acct_map = {a["ACCT_ID"]: a for a in accounts}
    tcatbal_map = {
        (t["ACCT_ID"], t["TYPE_CD"], t["CAT_CD"]): t for t in tcatbals
    }

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    for tran in transactions:
        transaction_count += 1
        fail_reason = 0
        fail_desc = ""

        # 1500-A-LOOKUP-XREF
        card_num = tran["CARD_NUM"]
        xref = xref_map.get(card_num)
        if xref is None:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND"

        # 1500-B-LOOKUP-ACCT
        acct = None
        if fail_reason == 0:
            acct_id = xref["ACCT_ID"]
            acct = acct_map.get(acct_id)
            if acct is None:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND"
            else:
                ws_temp_bal = (
                    acct["CYC_CREDIT"] - acct["CYC_DEBIT"] + tran["AMT"]
                )

                if acct["CREDIT_LIMIT"] < ws_temp_bal:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION"

                orig_ts_date = tran["ORIG_TS"][:10]
                if acct["EXPIRATION_DATE"] < orig_ts_date:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"

        if fail_reason != 0:
            reject_count += 1
            rejects.append(
                {
                    "TRAN_ID": tran["TRAN_ID"],
                    "REASON": fail_reason,
                    "DESCRIPTION": fail_desc.ljust(76),
                }
            )
        else:
            # 2000-POST-TRANSACTION
            # 2700-UPDATE-TCATBAL
            tcat_key = (xref["ACCT_ID"], tran["TYPE_CD"], tran["CAT_CD"])
            tcat_rec = tcatbal_map.get(tcat_key)
            if tcat_rec is None:
                tcat_rec = {
                    "ACCT_ID": xref["ACCT_ID"],
                    "TYPE_CD": tran["TYPE_CD"],
                    "CAT_CD": tran["CAT_CD"],
                    "BAL": tran["AMT"],
                }
                tcatbals.append(tcat_rec)
                tcatbal_map[tcat_key] = tcat_rec
            else:
                tcat_rec["BAL"] += tran["AMT"]

            # 2800-UPDATE-ACCOUNT-REC
            acct["CURR_BAL"] += tran["AMT"]
            if tran["AMT"] >= Decimal(0):
                acct["CYC_CREDIT"] += tran["AMT"]
            else:
                acct["CYC_DEBIT"] += tran["AMT"]

            # 2900-WRITE-TRANSACTION-FILE
            posted.append(dict(tran))

    return_code = 4 if reject_count > 0 else 0

    return {
        "accounts": accounts,
        "tcatbals": tcatbals,
        "posted": posted,
        "rejects": rejects,
        "transaction_count": transaction_count,
        "reject_count": reject_count,
        "return_code": return_code,
    }
