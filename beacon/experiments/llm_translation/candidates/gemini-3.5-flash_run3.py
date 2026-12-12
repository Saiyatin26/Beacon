def run_batch(accounts, xrefs, tcatbals, transactions):
    xref_map = {x['CARD_NUM']: x for x in xrefs}
    acct_map = {a['ACCT_ID']: a for a in accounts}
    tcatbal_map = {(tc['ACCT_ID'], tc['TYPE_CD'], tc['CAT_CD']): tc for tc in tcatbals}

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
            desc = 'INVALID CARD NUMBER FOUND'
        else:
            xref = xref_map[card_num]
            acct_id = xref['ACCT_ID']
            if acct_id not in acct_map:
                reason = 101
                desc = 'ACCOUNT RECORD NOT FOUND'
            else:
                acct = acct_map[acct_id]
                temp_bal = acct['CYC_CREDIT'] - acct['CYC_DEBIT'] + tran['AMT']
                if acct['CREDIT_LIMIT'] < temp_bal:
                    reason = 102
                    desc = 'OVERLIMIT TRANSACTION'

                orig_ts_date = tran['ORIG_TS'][:10]
                if acct['EXPIRATION_DATE'] < orig_ts_date:
                    reason = 103
                    desc = 'TRANSACTION RECEIVED AFTER ACCT EXPIRATION'

        if reason == 0:
            xref = xref_map[card_num]
            acct_id = xref['ACCT_ID']
            acct = acct_map[acct_id]

            tcat_key = (acct_id, tran['TYPE_CD'], tran['CAT_CD'])
            if tcat_key in tcatbal_map:
                tcatbal_map[tcat_key]['BAL'] += tran['AMT']
            else:
                new_tcatbal = {
                    'ACCT_ID': acct_id,
                    'TYPE_CD': tran['TYPE_CD'],
                    'CAT_CD': tran['CAT_CD'],
                    'BAL': tran['AMT']
                }
                tcatbals.append(new_tcatbal)
                tcatbal_map[tcat_key] = new_tcatbal

            acct['CURR_BAL'] += tran['AMT']
            if tran['AMT'] >= 0:
                acct['CYC_CREDIT'] += tran['AMT']
            else:
                acct['CYC_DEBIT'] += tran['AMT']

            posted.append(dict(tran))
        else:
            reject_count += 1
            rejects.append({
                'TRAN_ID': tran['TRAN_ID'],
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
