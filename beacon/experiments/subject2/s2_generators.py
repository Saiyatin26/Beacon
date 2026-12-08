"""Input generators for the second subject (CBTRN02C posting batches).

B1 random     Python random.Random, every field drawn uniformly from a small fixed value
              list (the same style as the original COACTUPC random generator).
B2 Hypothesis composite strategy derived from the copybook widths and pictures (not from
              any mutant): money as two-decimal Decimals over the full PIC range with
              boundary values, dates from st.dates() or arbitrary printable text, cards
              from the batch's own cross-references, a dangling reference or arbitrary
              16-character text, and arbitrary printable text for the free-text fields.
LABEL pool    a third generator used ONLY to establish ground truth (s2_label.py), never in
              the comparison: rule-boundary batches built from the CBTRN02C specification
              (amount exactly at the credit limit and one cent either side, transaction date
              equal to / one day before / one day after the expiration date, new and existing
              category balances, credits, debits and zero amounts, invalid and dangling cards),
              plus Hypothesis batches with a separate seed.
All generators emit only contract-valid inputs that the reference accepts.
"""
from __future__ import annotations

import datetime as dt
import random
import time
from decimal import Decimal

import hypothesis
from hypothesis import HealthCheck, Phase, given, seed, settings
from hypothesis import strategies as st

from s2_harness import (ACCOUNT_IDS, MISSING_ACCOUNT_ID, MONEY10, MONEY9, PRINTABLE, canonical_key,
                        is_schema_valid, reference_accepts, suite_digest)

CARDS = ("4111000000000001", "4111000000000002", "4111000000000003")
DANGLING_CARD = "4111000000000009"
INVALID_CARD = "9999999999999999"


def _finish(inputs: list[dict], strategy: str, s: int, t0: float, raw: int, invalid: int) -> dict:
    return {"strategy": strategy, "seed": s, "budget": len(inputs), "inputs": inputs,
            "digest": suite_digest(inputs), "generation_seconds": time.perf_counter() - t0,
            "raw_generated": raw, "invalid_rejected": invalid,
            "distinct_inputs": len({canonical_key(i) for i in inputs})}


# ----------------------------------------------------------------------------- B1 random
def random_input(rng: random.Random) -> dict:
    n_acct = rng.randint(1, 3)
    accts = [{"ACCT_ID": ACCOUNT_IDS[i],
              "CREDIT_LIMIT": rng.choice(["1000.00", "5000.00", "10000.00"]),
              "CURR_BAL": rng.choice(["0.00", "1000.00", "2500.50"]),
              "CYC_CREDIT": rng.choice(["0.00", "500.00", "2500.00"]),
              "CYC_DEBIT": rng.choice(["0.00", "100.00", "750.25"]),
              "EXPIRATION_DATE": rng.choice(["2020-01-01", "2026-04-09", "2099-12-31"])} for i in range(n_acct)]
    xrefs = [{"CARD_NUM": CARDS[i], "ACCT_ID": ACCOUNT_IDS[i]} for i in range(n_acct)]
    if rng.random() < 0.3:
        xrefs.append({"CARD_NUM": DANGLING_CARD, "ACCT_ID": MISSING_ACCOUNT_ID})
    cats, keys = [], set()
    for _ in range(rng.randint(0, 2)):
        key = (rng.choice(ACCOUNT_IDS[:n_acct]), rng.choice(["01", "02"]), rng.choice([1, 2]))
        if key not in keys:
            keys.add(key)
            cats.append({"ACCT_ID": key[0], "TYPE_CD": key[1], "CAT_CD": key[2], "BAL": rng.choice(["0.00", "100.00"])})
    cards = [x["CARD_NUM"] for x in xrefs] + [INVALID_CARD]
    trans = [{"TRAN_ID": f"TRN{i:013d}", "CARD_NUM": rng.choice(cards), "TYPE_CD": rng.choice(["01", "02"]),
              "CAT_CD": rng.choice([1, 2]),
              "AMT": rng.choice(["-50.00", "0.00", "25.00", "150.25", "1000.00", "6000.00"]),
              "ORIG_TS": rng.choice(["2020-01-01", "2026-04-09", "2099-12-31"]) + "-12.00.00.000000",
              "SOURCE": "POS", "DESC": "Purchase"} for i in range(rng.randint(1, 5))]
    return {"ACCOUNTS": accts, "XREFS": xrefs, "TCATBALS": cats, "TRANSACTIONS": trans}


def random_suite(budget: int, s: int) -> dict:
    t0, rng, out, raw, invalid = time.perf_counter(), random.Random(s), [], 0, 0
    while len(out) < budget:
        inp = random_input(rng)
        raw += 1
        if is_schema_valid(inp) and reference_accepts(inp):
            out.append(inp)
        else:
            invalid += 1
    return _finish(out, "random", s, t0, raw, invalid)


# ----------------------------------------------------------------------------- B2 Hypothesis
def _money(limit: Decimal):
    return st.decimals(min_value=-limit, max_value=limit, places=2, allow_nan=False,
                       allow_infinity=False).map(lambda d: f"{d:.2f}")


_date = st.one_of(st.dates(dt.date(1990, 1, 1), dt.date(2100, 12, 31)).map(lambda d: d.isoformat()),
                  st.text(PRINTABLE, max_size=10))
_text = lambda n: st.text(PRINTABLE, max_size=n)  # noqa: E731


@st.composite
def batches(draw):
    n_acct = draw(st.integers(1, 3))
    ids = list(ACCOUNT_IDS[:n_acct])
    accts = [{"ACCT_ID": i, "CREDIT_LIMIT": draw(_money(MONEY10)), "CURR_BAL": draw(_money(MONEY10)),
              "CYC_CREDIT": draw(_money(MONEY10)), "CYC_DEBIT": draw(_money(MONEY10)),
              "EXPIRATION_DATE": draw(_date)} for i in ids]
    cards = draw(st.lists(st.one_of(st.sampled_from(CARDS), _text(16)), min_size=n_acct, max_size=n_acct, unique=True))
    xrefs = [{"CARD_NUM": c, "ACCT_ID": i} for c, i in zip(cards, ids)]
    if draw(st.booleans()) and DANGLING_CARD not in cards:
        xrefs.append({"CARD_NUM": DANGLING_CARD, "ACCT_ID": MISSING_ACCOUNT_ID})
    type_cd = st.one_of(st.sampled_from(["01", "02", "03"]), _text(2))
    cat_cd = st.one_of(st.integers(1, 5), st.integers(0, 9999))
    cat_list = draw(st.lists(st.tuples(st.sampled_from(ids), type_cd, cat_cd), max_size=4, unique=True))
    cats = [{"ACCT_ID": a, "TYPE_CD": t, "CAT_CD": c, "BAL": draw(_money(MONEY9))} for a, t, c in cat_list]
    known = [x["CARD_NUM"] for x in xrefs]
    n_tr = draw(st.integers(1, 6))
    trans = []
    for k in range(n_tr):
        trans.append({
            "TRAN_ID": f"TRN{k:013d}",
            "CARD_NUM": draw(st.one_of(st.sampled_from(known), st.just(INVALID_CARD), _text(16))),
            "TYPE_CD": draw(st.one_of(st.sampled_from([c[1] for c in cat_list] or ["01"]), type_cd)),
            "CAT_CD": draw(st.one_of(st.sampled_from([c[2] for c in cat_list] or [1]), cat_cd)),
            "AMT": draw(_money(MONEY9)),
            "ORIG_TS": draw(st.one_of(_date.map(lambda d: d + "-12.00.00.000000" if len(d) == 10 else d), _text(26))),
            "SOURCE": draw(_text(10)), "DESC": draw(_text(30)),
        })
    return {"ACCOUNTS": accts, "XREFS": xrefs, "TCATBALS": cats, "TRANSACTIONS": trans}


def hypothesis_inputs(strategy, n: int, s: int) -> tuple[list[dict], int, int]:
    out: list[dict] = []
    cnt = {"raw": 0, "invalid": 0}

    @settings(max_examples=n * 3, phases=[Phase.generate], database=None, deadline=None,
              suppress_health_check=list(HealthCheck))
    @seed(s)
    @given(strategy)
    def _collect(inp):
        if len(out) >= n:
            return
        cnt["raw"] += 1
        if is_schema_valid(inp) and reference_accepts(inp):
            out.append(inp)
        else:
            cnt["invalid"] += 1

    _collect()
    return out, cnt["raw"], cnt["invalid"]


def hypothesis_suite(budget: int, s: int) -> dict:
    t0 = time.perf_counter()
    out, raw, invalid = hypothesis_inputs(batches(), budget, s)
    if len(out) < budget:
        raise RuntimeError(f"Hypothesis produced only {len(out)} valid inputs")
    res = _finish(out, "hypothesis", s, t0, raw, invalid)
    res["hypothesis_version"] = hypothesis.__version__
    return res


# ----------------------------------------------------------------------------- label pool
def boundary_input(rng: random.Random) -> dict:
    """Rule-boundary batch from the CBTRN02C specification (used only for labeling)."""
    n_acct = rng.randint(1, 3)
    accts, xrefs, cats = [], [], []
    for i in range(n_acct):
        limit = Decimal(rng.choice(["0.00", "100.00", "1000.00", "9999999999.99"]))
        credit = Decimal(rng.choice(["0.00", "50.00", "600.00"]))
        debit = Decimal(rng.choice(["0.00", "25.00", "-40.00"]))
        exp = dt.date(2026, 4, 9) + dt.timedelta(days=rng.choice([-1, 0, 1, -4000, 4000]))
        accts.append({"ACCT_ID": ACCOUNT_IDS[i], "CREDIT_LIMIT": f"{limit:.2f}",
                      "CURR_BAL": rng.choice(["0.00", "-10.00", "1000.00"]),
                      "CYC_CREDIT": f"{credit:.2f}", "CYC_DEBIT": f"{debit:.2f}",
                      "EXPIRATION_DATE": rng.choice([exp.isoformat(), "", "9999-99-99"])})
        xrefs.append({"CARD_NUM": CARDS[i], "ACCT_ID": ACCOUNT_IDS[i]})
    if rng.random() < 0.5:
        xrefs.append({"CARD_NUM": DANGLING_CARD, "ACCT_ID": MISSING_ACCOUNT_ID})
    keys = set()
    for _ in range(rng.randint(0, 4)):
        key = (rng.choice(ACCOUNT_IDS[:n_acct]), rng.choice(["01", "02"]), rng.choice([0, 1, 2]))
        if key not in keys:
            keys.add(key)
            cats.append({"ACCT_ID": key[0], "TYPE_CD": key[1], "CAT_CD": key[2],
                         "BAL": rng.choice(["0.00", "-5.00", "300.00"])})
    trans = []
    for k in range(rng.randint(1, 6)):
        r = rng.random()
        if r < 0.1:
            card, a = INVALID_CARD, None
        elif r < 0.2 and any(x["ACCT_ID"] == MISSING_ACCOUNT_ID for x in xrefs):
            card, a = DANGLING_CARD, None
        else:
            j = rng.randrange(n_acct)
            card, a = CARDS[j], accts[j]
        if a is not None and rng.random() < 0.6:
            room = Decimal(a["CREDIT_LIMIT"]) - Decimal(a["CYC_CREDIT"]) + Decimal(a["CYC_DEBIT"])
            amt = room + Decimal(rng.choice(["-0.01", "0.00", "0.01"]))
        else:
            amt = Decimal(rng.choice(["-100.00", "-0.01", "0.00", "0.01", "75.50", "999999999.99"]))
        if abs(amt) > MONEY9:
            amt = MONEY9 if amt > 0 else -MONEY9
        if a is not None and a["EXPIRATION_DATE"][:4].isdigit() and a["EXPIRATION_DATE"] != "9999-99-99":
            d = dt.date.fromisoformat(a["EXPIRATION_DATE"]) + dt.timedelta(days=rng.choice([-1, 0, 1]))
            ts = d.isoformat() + "-12.00.00.000000"
        else:
            ts = rng.choice(["2026-04-09-12.00.00.000000", "", "2026-04-09"])
        trans.append({"TRAN_ID": f"LBL{k:013d}", "CARD_NUM": card, "TYPE_CD": rng.choice(["01", "02"]),
                      "CAT_CD": rng.choice([0, 1, 2]), "AMT": f"{amt:.2f}", "ORIG_TS": ts,
                      "SOURCE": rng.choice(["POS", ""]), "DESC": rng.choice(["x", ""])})
    return {"ACCOUNTS": accts, "XREFS": xrefs, "TCATBALS": cats, "TRANSACTIONS": trans}


def label_pool(n_boundary: int, n_hypothesis: int, s: int = 777777) -> list[dict]:
    rng, pool = random.Random(s), []
    while len(pool) < n_boundary:
        inp = boundary_input(rng)
        if is_schema_valid(inp) and reference_accepts(inp):
            pool.append(inp)
    hyp, _, _ = hypothesis_inputs(batches(), n_hypothesis, s)
    return pool + hyp
