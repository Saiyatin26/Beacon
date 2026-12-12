from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    ws_transaction_count = 0
    ws_reject_count = 0
    return_code = 0

    posted = []
    rejects = []

    xref_map = {x['CARD_NUM']: x for x in xrefs}
    acct_map = {a['ACCT_ID']: a for a in accounts}
    tcatbal_map = {(t['ACCT_ID'], t['TYPE_CD'], t['CAT_CD']): t for t in tcatbals}

    zero = Decimal('0')

    for tran in transactions:
        ws_transaction_count += 1
        ws_validation_fail_reason = 0
        ws_validation_fail_reason_desc = ""

        # 1500-A-LOOKUP-XREF
        card_num = tran['CARD_NUM']
        xref = xref_map.get(card_num)
        if xref is None:
            ws_validation_fail_reason = 100
            ws_validation_fail_reason_desc = "INVALID CARD NUMBER FOUND"
        else:
            # 1500-B-LOOKUP-ACCT
            acct_id = xref['ACCT_ID']
            acct = acct_map.get(acct_id)
            if acct is None:
                ws_validation_fail_reason = 101
                ws_validation_fail_reason_desc = "ACCOUNT RECORD NOT FOUND"
            else:
                ws_temp_bal = (
                    acct['CYC_CREDIT'] - acct['CYC_DEBIT'] + tran['AMT']
                )

                if acct['CREDIT_LIMIT'] < ws_temp_bal:
                    ws_validation_fail_reason = 102
                    ws_validation_fail_reason_desc = "OVERLIMIT TRANSACTION"

                if acct['EXPIRATION_DATE'] < tran['ORIG_TS'][:10]:
                    ws_validation_fail_reason = 103
                    ws_validation_fail_reason_desc = (
                        "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"
                    )

        if ws_validation_fail_reason == 0:
            # 2000-POST-TRANSACTION
            # 2700-UPDATE-TCATBAL
            acct_id = xref['ACCT_ID']
            type_cd = tran['TYPE_CD']
            cat_cd = tran['CAT_CD']
            key = (acct_id, type_cd, cat_cd)
            if key in tcatbal_map:
                tcatbal_map[key]['BAL'] += tran['AMT']
            else:
                new_tcatbal = {
                    'ACCT_ID': acct_id,
                    'TYPE_CD': type_cd,
                    'CAT_CD': cat_cd,
                    'BAL': tran['AMT'],
                }
                tcatbals.append(new_tcatbal)
                tcatbal_map[key] = new_tcatbal

            # 2800-UPDATE-ACCOUNT-REC
            acct['CURR_BAL'] += tran['AMT']
            if tran['AMT'] >= zero:
                acct['CYC_CREDIT'] += tran['AMT']
            else:
                acct['CYC_DEBIT'] += tran['AMT']

            # 2900-WRITE-TRANSACTION-FILE
            posted.append(dict(tran))
        else:
            ws_reject_count += 1
            # 2500-WRITE-REJECT-REC
            rejects.append(
                {
                    'TRAN_ID': tran['TRAN_ID'],
                    'REASON': ws_validation_fail_reason,
                    'DESCRIPTION': ws_validation_fail_reason_desc.ljust(76),
                }
            )

    if ws_reject_count > 0:
        return_code = 4

    return {
        'accounts': accounts,
        'tcatbals': tcatbals,
        'posted': posted,
        'rejects': rejects,
        'transaction_count': ws_transaction_count,
        'reject_count': ws_reject_count,
        'return_code': return_code,
    }
