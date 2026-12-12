from datetime import datetime
from decimal import Decimal

def run_batch(accounts, xrefs, tcatbals, transactions):
    # Index accounts by ACCT_ID for quick random access
    # accounts schema: ACCT_ID int, ACTIVE_STATUS str, CURR_BAL, CREDIT_LIMIT, CYC_CREDIT, CYC_DEBIT Decimal, EXPIRATION_DATE str
    # Plus other fields needed for ACCOUNT-RECORD structure representation if updated/rewritten
    # We maintain accounts as a dict for processing, then convert back to list.
    acc_map = {}
    for acc in accounts:
        # We need to preserve all original fields from the input dict
        acc_map[acc["ACCT_ID"]] = dict(acc)

    # Index xrefs by CARD_NUM
    xref_map = {}
    for xr in xrefs:
        xref_map[xr["CARD_NUM"]] = xr

    # Index tcatbals by (ACCT_ID, TYPE_CD, CAT_CD)
    tcat_map = {}
    for tb in tcatbals:
        key = (tb["ACCT_ID"], tb["TYPE_CD"], tb["CAT_CD"])
        tcat_map[key] = dict(tb)

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    # Helper for current timestamp matching COBOL FUNCTION CURRENT-DATE
    def get_db2_timestamp():
        now = datetime.now()
        # Format: EEEE-MM-DD-UU.MM.SS.HH0000 -> YYYY-MM-DD-HH.MM.SS.mm0000
        return f"{now.year:04d}-{now.month:02d}-{now.day:02d}-{now.hour:02d}.{now.minute:02d}.{now.second:02d}.{now.microsecond // 10000:02d}0000"

    for tx in transactions:
        transaction_count += 1
        fail_reason = 0
        fail_desc = " " * 76

        card_num = tx.get("CARD_NUM", "")
        # 1500-A-LOOKUP-XREF
        xref = xref_map.get(card_num)
        if not xref:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND".ljust(76)
        else:
            acct_id = xref["ACCT_ID"]
            acc = acc_map.get(acct_id)
            if not acc:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND".ljust(76)
            else:
                # 1500-B-LOOKUP-ACCT
                curr_cyc_credit = acc.get("CYC_CREDIT", Decimal("0.00"))
                curr_cyc_debit = acc.get("CYC_DEBIT", Decimal("0.00"))
                amt = tx.get("AMT", Decimal("0.00"))
                
                ws_temp_bal = curr_cyc_credit - curr_cyc_debit + amt
                credit_limit = acc.get("CREDIT_LIMIT", Decimal("0.00"))

                if credit_limit >= ws_temp_bal:
                    pass
                else:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION".ljust(76)

                exp_date = acc.get("EXPIRATION_DATE", "")
                orig_ts = tx.get("ORIG_TS", "")
                orig_date_part = orig_ts[:10] if len(orig_ts) >= 10 else ""

                if exp_date >= orig_date_part:
                    pass
                else:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION".ljust(76)

        if fail_reason == 0:
            # Post transaction
            proc_ts = get_db2_timestamp()
            posted_record = {
                "TRAN_ID": tx.get("TRAN_ID"),
                "TYPE_CD": tx.get("TYPE_CD"),
                "CAT_CD": tx.get("CAT_CD"),
                "SOURCE": tx.get("SOURCE"),
                "DESC": tx.get("DESC"),
                "AMT": tx.get("AMT"),
                "MERCHANT_ID": tx.get("MERCHANT_ID", 0),
                "MERCHANT_NAME": tx.get("MERCHANT_NAME", ""),
                "MERCHANT_CITY": tx.get("MERCHANT_CITY", ""),
                "MERCHANT_ZIP": tx.get("MERCHANT_ZIP", ""),
                "CARD_NUM": tx.get("CARD_NUM"),
                "ORIG_TS": tx.get("ORIG_TS"),
                "PROC_TS": proc_ts,
            }
            posted.append(posted_record)

            # 2700-UPDATE-TCATBAL
            tcat_key = (acct_id, tx.get("TYPE_CD"), tx.get("CAT_CD"))
            tcat_rec = tcat_map.get(tcat_key)
            if not tcat_rec:
                # Create
                tcat_rec = {
                    "ACCT_ID": acct_id,
                    "TYPE_CD": tx.get("TYPE_CD"),
                    "CAT_CD": tx.get("CAT_CD"),
                    "BAL": amt
                }
                tcat_map[tcat_key] = tcat_rec
            else:
                # Update
                tcat_rec["BAL"] = tcat_rec.get("BAL", Decimal("0.00")) + amt

            # 2800-UPDATE-ACCOUNT-REC
            acc["CURR_BAL"] = acc.get("CURR_BAL", Decimal("0.00")) + amt
            if amt >= 0:
                acc["CYC_CREDIT"] = acc.get("CYC_CREDIT", Decimal("0.00")) + amt
            else:
                acc["CYC_DEBIT"] = acc.get("CYC_DEBIT", Decimal("0.00")) + amt
        else:
            reject_count += 1
            reject_record = {
                "TRAN_ID": tx.get("TRAN_ID"),
                "REASON": fail_reason,
                "DESCRIPTION": fail_desc.strip()
            }
            rejects.append(reject_record)

    return_code = 4 if reject_count > 0 else 0

    # Reconstruct final lists
    final_accounts = list(acc_map.values())
    final_tcatbals = list(tcat_map.values())

    return {
        "accounts": final_accounts,
        "tcatbals": final_tcatbals,
        "posted": posted,
        "rejects": rejects,
        "transaction_count": transaction_count,
        "reject_count": reject_count,
        "return_code": return_code
    }
