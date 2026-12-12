from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    xref_map = {x["CARD_NUM"]: x["ACCT_ID"] for x in xrefs}
    account_map = {a["ACCT_ID"]: a for a in accounts}
    tcatbal_map = {(b["ACCT_ID"], b["TYPE_CD"], b["CAT_CD"]): b for b in tcatbals}

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    for tran in transactions:
        transaction_count += 1
        fail_reason = 0
        fail_desc = ""

        card_num = tran["CARD_NUM"]
        if card_num not in xref_map:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND"
        else:
            acct_id = xref_map[card_num]
            if acct_id not in account_map:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND"
            else:
                acct = account_map[acct_id]
                amt = tran["AMT"]
                temp_bal = acct["CYC_CREDIT"] - acct["CYC_DEBIT"] + amt

                if acct["CREDIT_LIMIT"] < temp_bal:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION"

                orig_ts_date = tran["ORIG_TS"][:10]
                if acct["EXPIRATION_DATE"] < orig_ts_date:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"

        if fail_reason == 0:
            acct_id = xref_map[tran["CARD_NUM"]]
            type_cd = tran["TYPE_CD"]
            cat_cd = tran["CAT_CD"]
            amt = tran["AMT"]

            # Update TCATBAL file
            tcatbal_key = (acct_id, type_cd, cat_cd)
            if tcatbal_key in tcatbal_map:
                tcatbal_map[tcatbal_key]["BAL"] += amt
            else:
                new_tcatbal = {
                    "ACCT_ID": acct_id,
                    "TYPE_CD": type_cd,
                    "CAT_CD": cat_cd,
                    "BAL": amt,
                }
                tcatbals.append(new_tcatbal)
                tcatbal_map[tcatbal_key] = new_tcatbal

            # Update Account record
            acct = account_map[acct_id]
            acct["CURR_BAL"] += amt
            if amt >= Decimal("0.00"):
                acct["CYC_CREDIT"] += amt
            else:
                acct["CYC_DEBIT"] += amt

            posted.append(tran)
        else:
            reject_count += 1
            rejects.append(
                {
                    "TRAN_ID": tran["TRAN_ID"],
                    "REASON": fail_reason,
                    "DESCRIPTION": fail_desc.ljust(76),
                }
            )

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
