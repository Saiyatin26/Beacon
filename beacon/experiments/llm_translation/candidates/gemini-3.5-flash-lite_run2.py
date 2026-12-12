from datetime import datetime
from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    # Index accounts by ACCT_ID for quick random access
    account_map = {acc["ACCT_ID"]: acc for acc in accounts}

    # Index xrefs by CARD_NUM for quick random access
    xref_map = {xref["CARD_NUM"]: xref for xref in xrefs}

    # Index tcatbals by (ACCT_ID, TYPE_CD, CAT_CD) for quick random access
    tcatbal_map = {}
    for tb in tcatbals:
        key = (tb["ACCT_ID"], tb["TYPE_CD"], tb["CAT_CD"])
        tcatbal_map[key] = tb

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    # Process each transaction in input order
    for tx in transactions:
        transaction_count += 1
        fail_reason = 0
        fail_desc = ""

        card_num = tx["CARD_NUM"]
        xref = xref_map.get(card_num)

        if not xref:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND"
        else:
            acct_id = xref["ACCT_ID"]
            acct = account_map.get(acct_id)
            if not acct:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND"
            else:
                curr_cyc_credit = Decimal(str(acct["CYC_CREDIT"]))
                curr_cyc_debit = Decimal(str(acct["CYC_DEBIT"]))
                credit_limit = Decimal(str(acct["CREDIT_LIMIT"]))
                amt = Decimal(str(tx["AMT"]))

                ws_temp_bal = curr_cyc_credit - curr_cyc_debit + amt

                if credit_limit >= ws_temp_bal:
                    pass
                else:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION"

                exp_date = acct["EXPIRATION_DATE"]
                orig_ts = tx["ORIG_TS"]
                orig_date_part = orig_ts[:10] if len(orig_ts) >= 10 else orig_ts

                if exp_date >= orig_date_part:
                    pass
                else:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"

        if fail_reason == 0:
            # Post transaction
            acct_id = xref["ACCT_ID"]
            acct = account_map[acct_id]

            # Generate DB2 timestamp format: YYYY-MM-DD-HH.MM.SS.HH0000
            now = datetime.now()
            db2_format_ts = (
                f"{now.year:04d}-{now.month:02d}-{now.day:02d}-"
                f"{now.hour:02d}.{now.minute:02d}.{now.second:02d}."
                f"{now.microsecond // 10000:02d}0000"
            )

            posted_rec = {
                "TRAN_ID": tx["TRAN_ID"],
                "TYPE_CD": tx["TYPE_CD"],
                "CAT_CD": tx["CAT_CD"],
                "SOURCE": tx["SOURCE"],
                "DESC": tx["DESC"],
                "AMT": amt,
                "MERCHANT_ID": tx.get("MERCHANT_ID", 0),
                "MERCHANT_NAME": tx.get("MERCHANT_NAME", " " * 50),
                "MERCHANT_CITY": tx.get("MERCHANT_CITY", " " * 50),
                "MERCHANT_ZIP": tx.get("MERCHANT_ZIP", " " * 10),
                "CARD_NUM": card_num,
                "ORIG_TS": tx["ORIG_TS"],
                "PROC_TS": db2_format_ts,
            }
            posted.append(posted_rec)

            # Update TCATBAL
            tcat_key = (acct_id, tx["TYPE_CD"], tx["CAT_CD"])
            if tcat_key in tcatbal_map:
                tcatbal_map[tcat_key]["BAL"] = Decimal(
                    str(tcatbal_map[tcat_key]["BAL"])
                ) + amt
            else:
                new_tcat = {
                    "ACCT_ID": acct_id,
                    "TYPE_CD": tx["TYPE_CD"],
                    "CAT_CD": tx["CAT_CD"],
                    "BAL": amt,
                }
                tcatbal_map[tcat_key] = new_tcat

            # Update Account record
            acct["CURR_BAL"] = Decimal(str(acct["CURR_BAL"])) + amt
            if amt >= 0:
                acct["CYC_CREDIT"] = Decimal(str(acct["CYC_CREDIT"])) + amt
            else:
                acct["CYC_DEBIT"] = Decimal(str(acct["CYC_DEBIT"])) + amt

        else:
            reject_count += 1
            reject_rec = {
                "TRAN_ID": tx["TRAN_ID"],
                "REASON": fail_reason,
                "DESCRIPTION": fail_desc.ljust(76),
            }
            rejects.append(reject_rec)

    return_code = 4 if reject_count > 0 else 0

    return {
        "accounts": accounts,
        "tcatbals": list(tcatbal_map.values()),
        "posted": posted,
        "rejects": rejects,
        "transaction_count": transaction_count,
        "reject_count": reject_count,
        "return_code": return_code,
    }
