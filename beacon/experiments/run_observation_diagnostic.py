"""Diagnostic (NOT part of the primary comparison): why were defects missed?

Plan Sec. 8, outcome (4): when a candidate is falsely certified, determine whether
the miss arose from the input distribution, from the input contract (fields the
harness cannot supply), or from the observation contract (fields that are not
compared).  We cross two factors on all 76 candidates and all 5 seeds:

  Inputs       I0 random suites (primary B1)
               I1 Hypothesis suites (primary B2)
               I2 Hypothesis suites over an EXTENDED input contract that also supplies
                  the remaining AccountUpdateInput fields (dates, group id, middle name,
                  address, phones, ...), which the primary harness never sets
  Observation  O0 the primary 12-field observation contract
               O1 an EXTENDED contract: the 12 fields + every field of the returned
                  account and customer records + the persisted repository state after
                  the transaction (account 100000001, customer 1) + commarea presence

The primary comparison (B1-B3) uses only O0 and the 14-field input contract.  This
experiment only attributes misses; it changes no verdict of the primary comparison.

Label validation: every equivalent control and DEF_TX_09 is additionally run on
20,000 extended-contract Hypothesis inputs plus 10,000 random inputs under O1.
"""
from __future__ import annotations

import dataclasses
import random
import time
from decimal import Decimal

from hypothesis import HealthCheck, Phase, given, seed, settings
from hypothesis import strategies as st

import revision_config as C
from experiments import benchmark_cases as BC
from experiments.benchmark_cases import generate_random_valid_input, get_all_benchmark_cases
from src.baselines.hypothesis_strategy import coactupc_inputs
from src.baselines.input_contract import PRINTABLE_ASCII

EXTRA_FIELDS = {  # input key -> (AccountUpdateInput attribute, width)
    "CURR_CYC_CREDIT": ("curr_cyc_credit", 15), "CURR_CYC_DEBIT": ("curr_cyc_debit", 15),
    "OPEN_DATE": ("open_date", 10), "EXPIRY_DATE": ("expiry_date", 10),
    "REISSUE_DATE": ("reissue_date", 10), "GROUP_ID": ("group_id", 10),
    "MIDDLE_NAME": ("middle_name", 25), "ADDR_LINE1": ("addr_line1", 50),
    "ADDR_LINE2": ("addr_line2", 50), "ADDR_LINE3": ("addr_line3", 50),
    "ADDR_STATE": ("addr_state", 2), "ADDR_COUNTRY": ("addr_country", 3),
    "PHONE1": ("phone1", 15), "PHONE2": ("phone2", 15),
    "EFT_ACCOUNT_ID": ("eft_account_id", 10), "PRI_CARD_HOLDER": ("pri_card_holder", 1),
    "DOB": ("dob", 10), "GOVT_ISSUED_ID": ("govt_issued_id", 20),
}
_date = st.dates().map(lambda d: d.isoformat())


@st.composite
def extended_inputs(draw):
    inp = draw(coactupc_inputs())
    for key, (_, width) in EXTRA_FIELDS.items():
        if key.endswith("DATE") or key == "DOB":
            inp[key] = draw(st.one_of(_date, st.text(PRINTABLE_ASCII, max_size=width)))
        else:
            inp[key] = draw(st.text(PRINTABLE_ASCII, max_size=width))
    return inp


def hypothesis_suite(strategy, n: int, seed_value: int) -> list[dict]:
    out: list[dict] = []

    @settings(max_examples=n, phases=[Phase.generate], database=None, deadline=None,
              suppress_health_check=list(HealthCheck))
    @seed(seed_value)
    @given(strategy)
    def _collect(inp):
        out.append(inp)

    _collect()
    return out


def _plain(obj):
    if obj is None:
        return None
    d = dataclasses.asdict(obj)
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in d.items()}


def make_runner(mod, extended_observation: bool):
    """Same construction as benchmark_cases.make_candidate_runner, plus the extra
    input fields and (optionally) the extended observation contract."""
    def run(inputs: dict) -> dict:
        commarea = mod.CarddemoCommarea(
            cdemo_from_tranid=inputs.get("FROM_TRANID", "CM00"),
            cdemo_from_program=inputs.get("FROM_PROGRAM", "COMEN01C"),
            cdemo_user_id="USER0001", cdemo_user_type="U", cdemo_pgm_context=1,
        )
        acct_repo = mod.AccountRepository(dict(mod._SEED_ACCOUNTS))
        cust_repo = mod.CustomerRepository(dict(mod._SEED_CUSTOMERS))
        xref_repo = mod.XrefRepository(list(mod._SEED_XREFS))
        kw = dict(
            acct_id=str(inputs.get("ACCT_ID", "100000001")).strip(),
            active_status=str(inputs.get("ACTIVE_STATUS", "Y")).strip(),
            credit_limit=str(inputs.get("CREDIT_LIMIT", "10000.00")).strip(),
            cash_credit_limit=str(inputs.get("CASH_CREDIT_LIMIT", "5000.00")).strip(),
            curr_bal=str(inputs.get("CURR_BAL", "5000.00")).strip(),
            last_name=str(inputs.get("LAST_NAME", "Doe")).strip(),
            first_name=str(inputs.get("FIRST_NAME", "John")).strip(),
            fico_score=str(inputs.get("FICO_SCORE", "750")).strip(),
            addr_zip=str(inputs.get("ADDR_ZIP", "10001")).strip(),
        )
        for key, (attr, _) in EXTRA_FIELDS.items():
            if key in inputs:
                kw[attr] = str(inputs[key])
        res = mod.process_account_update(
            eibcalen=int(inputs.get("EIBCALEN", 100)),
            eibaid=str(inputs.get("EIBAID", "ENTER")).upper().strip(),
            commarea=commarea, inp=mod.AccountUpdateInput(**kw),
            acct_repo=acct_repo, cust_repo=cust_repo, xref_repo=xref_repo,
            current_action=str(inputs.get("ACTION", "S")).strip(),
            old_acct=acct_repo.find(100000001), old_cust=cust_repo.find(1),
        )
        obs = {
            "ACTION": res.action, "ERROR": "Y" if res.error else "N",
            "SUCCESS": "Y" if res.success else "N", "MESSAGE": res.message,
            "XCTL_PROGRAM": res.xctl_program or "",
            "RETURN_TO_PREV": "Y" if res.return_to_prev else "N",
            "ACCT_ID": str(res.acct_record.acct_id) if res.acct_record else "",
            "ACCT_STATUS": res.acct_record.acct_active_status if res.acct_record else "",
            "ACCT_BAL": str(res.acct_record.acct_curr_bal) if res.acct_record else "",
            "CREDIT_LIMIT": str(res.acct_record.acct_credit_limit) if res.acct_record else "",
            "CASH_CREDIT_LIMIT": str(res.acct_record.acct_cash_credit_limit) if res.acct_record else "",
            "LAST_NAME": res.cust_record.cust_last_name if res.cust_record else "",
        }
        if extended_observation:
            obs["RESULT_ACCOUNT_RECORD"] = _plain(res.acct_record)
            obs["RESULT_CUSTOMER_RECORD"] = _plain(res.cust_record)
            obs["PERSISTED_ACCOUNT_100000001"] = _plain(acct_repo.find(100000001))
            obs["PERSISTED_CUSTOMER_1"] = _plain(cust_repo.find(1))
            obs["COMMAREA_PRESENT"] = res.commarea is not None
            obs["COMMAREA"] = _plain(res.commarea) if res.commarea is not None else None
        return obs
    return run


def _module(case_id: str):
    BC.make_candidate_runner(case_id)  # loads & caches the mutant module
    return BC._MUTANT_MODULE_CACHE[case_id]


def count_divergences(ref_run, cand_run, inputs) -> tuple[int, int, set]:
    mism = errs = 0
    keys: set = set()
    for inp in inputs:
        try:
            r = ref_run(inp)
        except Exception:
            continue
        try:
            c = cand_run(inp)
        except Exception:
            errs += 1
            continue
        if r != c:
            mism += 1
            keys.update(k for k in r if r.get(k) != c.get(k))
    return mism, errs, keys


if __name__ == "__main__":
    cases = get_all_benchmark_cases()
    ref_mod = _module("CTRL_00")  # byte-identical to the canonical reference source
    suites = {"I0_random": {}, "I1_hypothesis": {}, "I2_hypothesis_extended": {}}
    for s in C.SEEDS:
        suites["I0_random"][s] = C.load_suite("random", s)["inputs"]
        suites["I1_hypothesis"][s] = C.load_suite("hypothesis", s)["inputs"]
        suites["I2_hypothesis_extended"][s] = C.load_suite("hypothesis_extended", s)["inputs"]  # frozen by generate_extended_suites.py

    t0 = time.perf_counter()
    grid: dict = {}
    for case in cases:
        cmod = _module(case.case_id)
        grid[case.case_id] = {"ground_truth": case.ground_truth, "category": case.category}
        for obs_name, ext in (("O0_12_fields", False), ("O1_extended", True)):
            rr, cr = make_runner(ref_mod, ext), make_runner(cmod, ext)
            for in_name, by_seed in suites.items():
                detected, fields = [], set()
                for s in C.SEEDS:
                    m, e, keys = count_divergences(rr, cr, by_seed[s])
                    detected.append(bool(m or e))
                    fields |= keys
                grid[case.case_id][f"{in_name}|{obs_name}"] = {
                    "seeds_detected": sum(detected), "differing_observables": sorted(fields)}
        print(case.case_id, {k: v["seeds_detected"] for k, v in grid[case.case_id].items() if isinstance(v, dict)}, flush=True)

    # Label validation: large-volume runs on controls and DEF_TX_09 under O1.
    import json
    from generate_extended_suites import label_pool_path
    big_hyp = json.loads(label_pool_path().read_text(encoding="utf-8"))["inputs"]  # frozen 20,000-input pool
    rng = random.Random(424242)
    big_rand = [generate_random_valid_input(rng) for _ in range(10_000)]
    validation = {}
    for case in cases:
        if case.ground_truth == "EQUIVALENT" or case.case_id == "DEF_TX_09":
            cmod = _module(case.case_id)
            rr, cr = make_runner(ref_mod, True), make_runner(cmod, True)
            m1, e1, k1 = count_divergences(rr, cr, big_hyp)
            m2, e2, k2 = count_divergences(rr, cr, big_rand)
            validation[case.case_id] = {
                "ground_truth": case.ground_truth,
                "extended_hypothesis_inputs": len(big_hyp), "divergences_hypothesis": m1, "errors_hypothesis": e1,
                "random_inputs": len(big_rand), "divergences_random": m2, "errors_random": e2,
                "differing_observables": sorted(k1 | k2),
            }
            print("validation", case.case_id, m1, e1, m2, e2, flush=True)

    C.write_json(C.RAW_DIR / "observation_diagnostic.json", {
        "description": __doc__, "budget_per_seed": C.BUDGET, "seeds": C.SEEDS,
        "grid": grid, "label_validation": validation, "seconds": time.perf_counter() - t0,
    })
