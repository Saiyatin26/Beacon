from datetime import datetime
from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    # Setup working copies to simulate file state changes
    # Accounts dict mapped by ACCT_ID for fast random access
    acc_map = {}
    for a in accounts:
        # Create a mutable copy of the account record
        acc_map[a["ACCT_ID"]] = {
            "ACCT_ID": a["ACCT_ID"],
            "ACCT_ACTIVE_STATUS": a.get("ACTIVE_STATUS", " "),
            "ACCT_CURR_BAL": a.get("CURR_BAL", Decimal("0.00")),
            "ACCT_CREDIT_LIMIT": a.get("CREDIT_LIMIT", Decimal("0.00")),
            "ACCT_CASH_CREDIT_LIMIT": a.get(
                "CASH_CREDIT_LIMIT", Decimal("0.00")
            ),
            "ACCT_OPEN_DATE": a.get("OPEN_DATE", " " * 10),
            "ACCT_EXPIRAION-DATE": a.get("EXPIRATION_DATE", " " * 10),
            "ACCT_REISSUE-DATE": a.get("REISSUE_DATE", " " * 10),
            "ACCT_CURR_CYC-CREDIT": a.get("CYC_CREDIT", Decimal("0.00")),
            "ACCT_CURR_CYC-DEBIT": a.get("CYC_DEBIT", Decimal("0.00")),
            "ACCT_ADDR_ZIP": a.get("ADDR_ZIP", " " * 10),
            "ACCT_GROUP_ID": a.get("GROUP_ID", " " * 10),
            "FILLER": a.get("FILLER", " " * 178),
        }

    # Xrefs mapped by CARD_NUM
    xref_map = {}
    for x in xrefs:
        xref_map[x["CARD_NUM"]] = {
            "XREF_CARD_NUM": x["CARD_NUM"],
            "XREF_CUST_ID": x.get("CUST_ID", 0),
            "XREF_ACCT_ID": x["ACCT_ID"],
            "FILLER": x.get("FILLER", " " * 14),
        }

    # Tcatbals mapped by (ACCT_ID, TYPE_CD, CAT_CD)
    tcat_map = {}
    for t in tcatbals:
        key = (t["ACCT_ID"], t["TYPE_CD"], t["CAT_CD"])
        tcat_map[key] = {
            "ACCT_ID": t["ACCT_ID"],
            "TYPE_CD": t["TYPE_CD"],
            "CAT_CD": t["CAT_CD"],
            "BAL": t.get("BAL", Decimal("0.00")),
            "FILLER": t.get("FILLER", " " * 22),
        }

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    for tx in transactions:
        transaction_count += 1
        fail_reason = 0
        fail_desc = ""

        # 1500-A-LOOKUP-XREF
        card_num = tx.get("CARD_NUM", " " * 16)
        xref_rec = xref_map.get(card_num)
        if not xref_rec:
            fail_reason = 100
            fail_desc = "INVALID CARD NUMBER FOUND"
        else:
            # 1500-B-LOOKUP-ACCT
            acct_id = xref_rec["XREF_ACCT_ID"]
            acc_rec = acc_map.get(acct_id)
            if not acc_rec:
                fail_reason = 101
                fail_desc = "ACCOUNT RECORD NOT FOUND"
            else:
                amt = tx.get("AMT", Decimal("0.00"))
                ws_temp_bal = (
                    acc_rec["ACCT_CURR_CYC-CREDIT"]
                    - acc_rec["ACCT_CURR_CYC-DEBIT"]
                    + amt
                )
                if acc_rec["ACCT_CREDIT_LIMIT"] >= ws_temp_bal:
                    pass
                else:
                    fail_reason = 102
                    fail_desc = "OVERLIMIT TRANSACTION"

                orig_ts = tx.get("ORIG_TS", " " * 26)
                orig_date_part = orig_ts[0:10]
                if acc_rec["ACCT_EXPIRAION-DATE"] >= orig_date_part:
                    pass
                else:
                    fail_reason = 103
                    fail_desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"

        if fail_reason == 0:
            # 2000-POST-TRANSACTION
            tran_id = tx.get("TRAN_ID", " " * 16)
            type_cd = tx.get("TYPE_CD", " " * 2)
            cat_cd = tx.get("CAT_CD", 0)
            source = tx.get("SOURCE", " " * 10)
            desc = tx.get("DESC", " " * 100)
            amt = tx.get("AMT", Decimal("0.00"))
            merchant_id = tx.get("MERCHANT_ID", 0)
            merchant_name = tx.get("MERCHANT_NAME", " " * 50)
            merchant_city = tx.get("MERCHANT_CITY", " " * 50)
            merchant_zip = tx.get("MERCHANT_ZIP", " " * 10)
            orig_ts = tx.get("ORIG_TS", " " * 26)

            # DB2 Timestamp format: EEEE-MM-DD-UU.MM.SS.HH0000 -> YYYY-MM-DD-HH.MM.SS.mm0000
            now = datetime.now()
            db2_ts = (
                f"{now.year:04d}-{now.month:02d}-{now.day:02d}-"
                f"{now.hour:02d}.{now.minute:02d}.{now.second:02d}."
                f"{int(now.microsecond / 10000):02d}0000"
            )

            # 2700-UPDATE-TCATBAL
            tkey = (acct_id, type_cd, cat_cd)
            if tkey in tcat_map:
                tcat_map[tkey]["BAL"] += amt
            else:
                tcat_map[tkey] = {
                    "ACCT_ID": acct_id,
                    "TYPE_CD": type_cd,
                    "CAT_CD": cat_cd,
                    "BAL": amt,
                    "FILLER": " " * 22,
                }

            # 2800-UPDATE-ACCOUNT-REC
            acc_rec["ACCT_CURR_BAL"] += amt
            if amt >= 0:
                acc_rec["ACCT_CURR_CYC-CREDIT"] += amt
            else:
                acc_rec["ACCT_CURR_CYC-DEBIT"] += amt

            # 2900-WRITE-TRANSACTION-FILE
            posted.append(
                {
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
                    "PROC_TS": db2_ts,
                    "FILLER": " " * 20,
                }
            )
        else:
            reject_count += 1
            # Build reject record format (TRAN_ID + CUST_DATA = 350 chars total)
            dalytran_id = tx.get("TRAN_ID", " " * 16)
            c_data = tx.get("CUST_DATA", " " * 334)
            reject_tran_data = (dalytran_id + c_data)[:350].ljust(350)
            trailer = f"{fail_reason:04d}".ljust(80)
            rejects.append(
                {
                    "TRAN_ID": dalytran_id,
                    "REASON": fail_reason,
                    "DESCRIPTION": fail_desc,
                    "REJECT_TRAN_DATA": reject_tran_data,
                    "VALIDATION-TRAILER": trailer,
                }
            )

    return_code = 4 if reject_count > 0 else 0

    # Convert accounts back to required list format
    out_accounts = []
    for a_id in sorted(acc_map.keys()):
        ar = acc_map[a_id]
        out_accounts.append(
            {
                "ACCT_ID": ar["ACCT_ID"],
                "ACTIVE_STATUS": ar["ACCT_ACTIVE_STATUS"],
                "CURR_BAL": ar["ACCT_CURR_BAL"],
                "CREDIT_LIMIT": ar["ACCT_CREDIT_LIMIT"],
                "CASH_CREDIT_LIMIT": ar["ACCT_CASH_CREDIT_LIMIT"],
                "OPEN_DATE": ar["ACCT_OPEN_DATE"],
                "EXPIRATION_DATE": ar["ACCT_EXPIRAION-DATE"],
                "REISSUE_DATE": ar["ACCT_REISSUE-DATE"],
                "CYC_CREDIT": ar["ACCT_CURR_CYC-CREDIT"],
                "CYC_DEBIT": ar["ACCT_CURR_CYC-DEBIT"],
                "ADDR_ZIP": ar["ACCT_ADDR_ZIP"],
                "GROUP_ID": ar["ACCT_GROUP_ID"],
                "FILLER": ar["FILLER"],
            }
        )

    # Convert tcatbals back to required list format
    out_tcatbals = []
    for tk in sorted(tcat_map.keys()):
        tr = tcat_map[tk]
        out_tcatbals.append(
            {
                "ACCT_ID": tr["ACCT_ID"],
                "TYPE_CD": tr["TYPE_CD"],
                "CAT_CD": tr["CAT_CD"],
                "BAL": tr["BAL"],
                "FILLER": tr["FILLER"],
            }
        )

    return {
        "accounts": out_accounts,
        "tcatbals": out_tcatbals,
        "posted": posted,
        "rejects": rejects,
        "transaction_count": transaction_count,
        "reject_count": reject_count,
        "return_code": return_code,
    }
