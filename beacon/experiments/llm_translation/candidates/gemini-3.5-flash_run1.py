from decimal import Decimal


def run_batch(accounts, xrefs, tcatbals, transactions):
    xref_map = {x['CARD_NUM']: x for x in xrefs}
    acct_map = {a['ACCT_ID']: a for a in accounts}
    tcatbal_map = {(tb['ACCT_ID'], tb['TYPE_CD'], tb['CAT_CD']): tb for tb in tcatbals}

    posted = []
    rejects = []
    transaction_count = 0
    reject_count = 0

    for tran in transactions:
        transaction_count += 1
        reason = 0
        desc = ""

        card_num = tran['CARD_NUM']
        if card_num not in xref_map:
            reason = 100
            desc = "INVALID CARD NUMBER FOUND"
        else:
            xref_rec = xref_map[card_num]
            acct_id = xref_rec['ACCT_ID']
            if acct_id not in acct_map:
                reason = 101
                desc = "ACCOUNT RECORD NOT FOUND"
            else:
                acct_rec = acct_map[acct_id]
                temp_bal = acct_rec['CYC_CREDIT'] - acct_rec['CYC_DEBIT'] + tran['AMT']

                if acct_rec['CREDIT_LIMIT'] < temp_bal:
                    reason = 102
                    desc = "OVERLIMIT TRANSACTION"

                if acct_rec['EXPIRATION_DATE'] < tran['ORIG_TS'][:10]:
                    reason = 103
                    desc = "TRANSACTION RECEIVED AFTER ACCT EXPIRATION"

        if reason == 0:
            xref_rec = xref_map[card_num]
            acct_id = xref_rec['ACCT_ID']
            type_cd = tran['TYPE_CD']
            cat_cd = tran['CAT_CD']
            amt = tran['AMT']

            # Update TCATBAL
            tcat_key = (acct_id, type_cd, cat_cd)
            if tcat_key in tcatbal_map:
                tcatbal_rec = tcatbal_map[tcat_key]
                tcatbal_rec['BAL'] += amt
            else:
                tcatbal_rec = {
                    'ACCT_ID': acct_id,
                    'TYPE_CD': type_cd,
                    'CAT_CD': cat_cd,
                    'BAL': amt
                }
                tcatbals.append(tcatbal_rec)
                tcatbal_map[tcat_key] = tcatbal_rec

            # Update Account
            acct_rec = acct_map[acct_id]
            acct_rec['CURR_BAL'] += amt
            if amt >= Decimal('0'):
                acct_rec['CYC_CREDIT'] += amt
            else:
                acct_rec['CYC_DEBIT'] += amt

            posted.append(tran.copy())
        else:
            reject_count += 1
            rejects.append({
                'TRAN_ID': str(tran['TRAN_ID']),
                'REASON': reason,
                'DESCRIPTION': desc.ljust(76)
            })

    return_code = 4 if reject_count > 0 else 0

    return {
        'accounts': accounts,
        'tcatbals': tcatbals,
        'posted': posted,
        'rejects': rejects,
        'transaction_count': transaction_count,
        'reject_count': reject_count,
        'return_code': return_code
    }
