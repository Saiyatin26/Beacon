from datetime import datetime
from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    # Setup lookup indices and mutable copies of state records
    # accounts input: ACCT_ID int, ACTIVE_STATUS str, CURR_BAL, CREDIT_LIMIT, CYC_CREDIT, CYC_DEBIT Decimal, EXPIRATION_DATE str
    # We maintain the account records in a dict keyed by ACCT_ID for fast access/update.
    acct_dict = {}
    for a in accounts:
        acct_dict[a["ACCT_ID"]] = {
            "ACCT_ID": a["ACCT_ID"],
            "ACCT_ACTIVE_STATUS": a.get("ACTIVE_STATUS", " "),
            "ACCT_CURR_BAL": a["CURR_BAL"],
            "ACCT_CREDIT_LIMIT": a["CREDIT_LIMIT"],
            "ACCT_CASH_CREDIT_LIMIT": a.get(
                "CASH_CREDIT_LIMIT", Decimal("0.00")
            ),
            "ACCT_OPEN_DATE": a.get("OPEN_DATE", " " * 10),
            "ACCT_EXPIRAION-DATE": a["EXPIRATION_DATE"],
            "ACCT_REISSUE-DATE": a.get("REISSUE_DATE", " " * 10),
            "ACCT_CURR_CYC_CREDIT": a["CYC_CREDIT"],
            "ACCT_CURR_CYC_DEBIT": a["CYC_DEBIT"],
            "ACCT_ADDR_ZIP": a.get("ADDR_ZIP", " " * 10),
            "ACCT_GROUP_ID": a.get("GROUP_ID", " " * 10),
            "FILLER": a.get("FILLER", " " * 178),
        }

    # xrefs input: CARD_NUM str, ACCT_ID int (plus any other fields)
    xref_dict = {}
    for x in xrefs:
        xref_dict[x["CARD_NUM"].strip()] = {
            "XREF_CARD_NUM": x["CARD_NUM"],
            "XREF_CUST_ID": x.get("CUST_ID", 0),
            "XREF_ACCT_ID": x["ACCT_ID"],
            "FILLER": x.get("FILLER", " " * 14),
        }

    # tcatbals input: ACCT_ID int, TYPE_CD str, CAT_CD int, BAL Decimal
    # Keyed by (ACCT_ID, TYPE_CD, CAT_CD)
    tcat_dict = {}
    for t in tcatbals:
        key = (t["ACCT_ID"], t["TYPE_CD"], t["CAT_CD"])
        tcat_dict[key] = {
            "TRANCAT_ACCT_ID": t["ACCT_ID"],
            "TRANCAT_TYPE_CD": t["TYPE_CD"],
            "TRANCAT_CD": t["CAT_CD"],
            "TRAN_CAT_BAL": t["BAL"],
            "FILLER": t.get("FILLER", " " * 22),
        }

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    # Process each transaction in file order
    for dtxn in transactions:
        transaction_count += 1

        # Extract DALYTRAN fields
        dt_id = dtxn.get("TRAN_ID", " " * 16)
        dt_type_cd = dtxn.get("TYPE_CD", " " * 2)
        dt_cat_cd = dtxn.get("CAT_CD", 0)
        dt_source = dtxn.get("SOURCE", " " * 10)
        dt_desc = dtxn.get("DESC", " " * 100)
        dt_amt = dtxn.get("AMT", Decimal("0.00"))
        dt_merch_id = dtxn.get("MERCHANT_ID", 0)
        dt_merch_name = dtxn.get("MERCHANT_NAME", " " * 50)
        dt_merch_city = dtxn.get("MERCHANT_CITY", " " * 50)
        dt_merch_zip = dtxn.get("MERCHANT_ZIP", " " * 10)
        dt_card_num = dtxn.get("CARD_NUM", " " * 16)
        dt_orig_ts = dtxn.get("ORIG_TS", " " * 26)

        fail_reason = 0
        fail_reason_desc = " " * 76

        # 1500-VALIDATE-TRAN -> 1500-A-LOOKUP-XREF
        trimmed_card = dt_card_num.strip()
        xref_rec = xref_dict.get(trimmed_card)
        if not xref_rec:
            fail_reason = 100
            fail_reason_desc = "INVALID CARD NUMBER FOUND".ljust(76)
        else:
            # 1500-B-LOOKUP-ACCT
            acct_id = xref_rec["XREF_ACCT_ID"]
            acct_rec = acct_dict.get(acct_id)
            if not acct_rec:
                fail_reason = 101
                fail_reason_desc = "ACCOUNT RECORD NOT FOUND".ljust(76)
            else:
                ws_temp_bal = (
                    acct_rec["ACCT_CURR_CYC_CREDIT"]
                    - acct_rec["ACCT_CURR_CYC_DEBIT"]
                    + dt_amt
                )
                if acct_rec["ACCT_CREDIT_LIMIT"] < ws_temp_bal:
                    fail_reason = 102
                    fail_reason_desc = "OVERLIMIT TRANSACTION".ljust(76)

                orig_date_part = dt_orig_ts[:10]
                if acct_rec["ACCT_EXPIRAION-DATE"] < orig_date_part:
                    fail_reason = 103
                    fail_reason_desc = (
                        "TRANSACTION RECEIVED AFTER ACCT EXPIRATION".ljust(76)
                    )

        if fail_reason == 0:
            # 2000-POST-TRANSACTION
            now = datetime.now()
            db2_format_ts = (
                f"{now.year:04d}-{now.month:02d}-{now.day:02d}-"
                f"{now.hour:02d}.{now.minute:02d}.{now.second:02d}.{now.microsecond // 10000:02d}0000"
            )

            # Update TCATBAL
            tcat_key = (acct_id, dt_type_cd, dt_cat_cd)
            if tcat_key in tcat_dict:
                tcat_dict[tcat_key]["TRAN_CAT_BAL"] += dt_amt
            else:
                tcat_dict[tcat_key] = {
                    "TRANCAT_ACCT_ID": acct_id,
                    "TRANCAT_TYPE_CD": dt_type_cd,
                    "TRANCAT_CD": dt_cat_cd,
                    "TRAN_CAT_BAL": dt_amt,
                    "FILLER": " " * 22,
                }

            # Update Account Record
            acct_rec["ACCT_CURR_BAL"] += dt_amt
            if dt_amt >= 0:
                acct_rec["ACCT_CURR_CYC_CREDIT"] += dt_amt
            else:
                acct_rec["ACCT_CURR_CYC_DEBIT"] += dt_amt

            # Write Transaction File Record
            trans_record = {
                "TRAN_ID": dt_id,
                "TYPE_CD": dt_type_cd,
                "CAT_CD": dt_cat_cd,
                "SOURCE": dt_source,
                "DESC": dt_desc,
                "AMT": dt_amt,
                "MERCHANT_ID": dt_merch_id,
                "MERCHANT_NAME": dt_merch_name,
                "MERCHANT_CITY": dt_merch_city,
                "MERCHANT_ZIP": dt_merch_zip,
                "CARD_NUM": dt_card_num,
                "ORIG_TS": dt_orig_ts,
                "PROC_TS": db2_format_ts,
                "FILLER": dtxn.get("FILLER", " " * 20),
            }
            posted.append(trans_record)
        else:
            reject_count += 1
            # 2500-WRITE-REJECT-REC
            # Construct DALYTRAN-RECORD layout image representation as string for REJECT-TRAN-DATA
            # Since input transactions come as dicts, we format them back or keep raw data structure.
            # Here we build a dict for the reject record matching the specification.
            rejects.append(
                {
                    "TRAN_ID": dt_id,
                    "REASON": fail_reason,
                    "DESCRIPTION": fail_reason_desc.strip(),
                }
            )

    return_code = 4 if reject_count > 0 else 0

    # Format output lists to match expected input dict keys
    out_accounts = []
    for a_id, a in acct_dict.items():
        out_accounts.append(
            {
                "ACCT_ID": a["ACCT_ID"],
                "ACTIVE_STATUS": a["ACCT_ACTIVE_STATUS"],
                "CURR_BAL": a["ACCT_CURR_BAL"],
                "CREDIT_LIMIT": a["ACCT_CREDIT_LIMIT"],
                "CYC_CREDIT": a["ACCT_CURR_CYC_CREDIT"],
                "CYC_DEBIT": a["ACCT_CURR_CYC_DEBIT"],
                "EXPIRATION_DATE": a["ACCT_EXPIRAION-DATE"],
            }
        )

    out_tcatbals = []
    for k, t in tcat_dict.items():
        out_tcatbals.append(
            {
                "ACCT_ID": t["TRANCAT_ACCT_ID"],
                "TYPE_CD": t["TRANCAT_TYPE_CD"],
                "CAT_CD": t["TRANCAT_CD"],
                "BAL": t["TRAN_CAT_BAL"],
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
