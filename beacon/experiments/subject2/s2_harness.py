"""Second subject (CardDemo CBTRN02C, daily transaction posting): shared harness.

Reference
    data/staged_sources/modern/cbtrn02c.py -- the masquerade-cobol reimplementation of
    CBTRN02C (commit 685c484, MIT), unchanged except for an import fallback so it can be
    loaded outside its package.  Candidates are source-level mutants of this file
    (s2_mutate.py) and semantics-preserving refactorings of it (s2_controls.py).

Input contract (one input = one posting batch; widths from the COBOL copybooks)
    ACCOUNTS      1..3 accounts, ids 100000001..100000003
                  CREDIT_LIMIT, CURR_BAL, CYC_CREDIT, CYC_DEBIT  money text, PIC S9(10)V99
                  EXPIRATION_DATE  PIC X(10) printable text
    XREFS         card (PIC X(16)) -> account id; an xref may point to a missing account
    TCATBALS      0..4 initial category balances (acct id, TYPE_CD X(02), CAT_CD 9(04),
                  BAL money text S9(09)V99)
    TRANSACTIONS  1..6 daily transactions: TRAN_ID X(16) (unique in the batch), CARD_NUM X(16),
                  TYPE_CD X(02), CAT_CD 9(04), AMT money text S9(09)V99,
                  ORIG_TS X(26), SOURCE X(10), DESC X(100)
    An input is valid iff it satisfies the contract and the reference runs it without raising.

Observation contracts
    O0 (primary)  the outputs of masquerade's own differential-harness adapter
                  (cbtrn02c.run_vector): TRANSACTION_COUNT, REJECT_COUNT, POSTED_COUNT,
                  RETURN_CODE, FAIL_CODES and FINAL_BAL_<acct> for every account.
    O1 (extended) O0 + every field of every account record after the run, all category
                  balance records, every posted transaction record (except the processing
                  timestamp, which is wall-clock time) and every reject record.
    Ground truth is defined on O1: a candidate is DEFECTIVE iff some valid input makes its
    O1 observation differ from the reference's.

Specification rules (for BEACON's rule-coverage factor; classified on the INPUT with the
initial batch state, independent of any implementation)
    R1 invalid card (code 100)         R5 posting creates a category balance
    R2 account not found (code 101)    R6 posting updates an existing category balance
    R3 over credit limit (code 102)    R7 posting of a credit (amount >= 0)
    R4 after expiration (code 103)     R8 posting of a debit (amount < 0)
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import importlib.util
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

BEACON_DIR = Path(__file__).resolve().parents[2]
for p in (BEACON_DIR, BEACON_DIR / "data" / "python_companions", BEACON_DIR / "data" / "staged_sources" / "modern"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from carddemo_data import AccountRecord, CardXrefRecord, TranCatBalRecord  # noqa: E402
from cbtrn01c import DalyTranRecord  # noqa: E402

REFERENCE_SOURCE = BEACON_DIR / "data" / "staged_sources" / "modern" / "cbtrn02c.py"
S2_DIR = BEACON_DIR / "experiments" / "subject2"
CANDIDATE_DIR = S2_DIR / "candidates"
INPUTS_DIR = BEACON_DIR / "datasets" / "test_inputs_subject2"
RAW_DIR = BEACON_DIR / "results" / "subject2" / "raw"
SUMMARY_DIR = BEACON_DIR / "results" / "subject2" / "summary"

SEEDS = [12345, 12346, 12347, 12348, 12349]
BUDGET = 500
ATHERIS_RAW_BUDGET = 100_000

ACCOUNT_IDS = (100000001, 100000002, 100000003)
MISSING_ACCOUNT_ID = 100000009
PRINTABLE = "".join(chr(c) for c in range(0x20, 0x7F))
WIDTH = {"EXPIRATION_DATE": 10, "CARD_NUM": 16, "TYPE_CD": 2, "TRAN_ID": 16, "ORIG_TS": 26,
         "SOURCE": 10, "DESC": 100}
MONEY10 = Decimal("9999999999.99")  # PIC S9(10)V99
MONEY9 = Decimal("999999999.99")    # PIC S9(09)V99

SPEC_RULES = [
    "R1_INVALID_CARD", "R2_ACCOUNT_NOT_FOUND", "R3_OVERLIMIT", "R4_EXPIRED",
    "R5_POST_NEW_CATEGORY_BALANCE", "R6_POST_EXISTING_CATEGORY_BALANCE",
    "R7_POST_CREDIT", "R8_POST_DEBIT",
]


# ----------------------------------------------------------------------------- contract
def _money(text: Any, limit: Decimal) -> bool:
    if not isinstance(text, str):
        return False
    try:
        d = Decimal(text)
    except InvalidOperation:
        return False
    return d.is_finite() and d == d.quantize(Decimal("0.01")) and abs(d) <= limit and text == f"{d:.2f}"


def _text(v: Any, width: int) -> bool:
    return isinstance(v, str) and len(v) <= width and all(c in PRINTABLE for c in v)


def schema_violations(inp: dict) -> list[str]:
    bad: list[str] = []
    try:
        accts, xrefs, cats, trans = inp["ACCOUNTS"], inp["XREFS"], inp["TCATBALS"], inp["TRANSACTIONS"]
    except (KeyError, TypeError):
        return ["missing section"]
    if not (1 <= len(accts) <= 3) or not (1 <= len(trans) <= 6) or len(cats) > 4 or len(xrefs) > 6:
        bad.append("section size")
    ids = [a.get("ACCT_ID") for a in accts]
    if len(set(ids)) != len(ids) or any(i not in ACCOUNT_IDS for i in ids):
        bad.append("account ids")
    for a in accts:
        for k in ("CREDIT_LIMIT", "CURR_BAL", "CYC_CREDIT", "CYC_DEBIT"):
            if not _money(a.get(k), MONEY10):
                bad.append(f"account {k}")
        if not _text(a.get("EXPIRATION_DATE"), 10):
            bad.append("account EXPIRATION_DATE")
    cards = [x.get("CARD_NUM") for x in xrefs]
    if len(set(cards)) != len(cards):
        bad.append("duplicate card")
    for x in xrefs:
        if not _text(x.get("CARD_NUM"), 16) or x.get("ACCT_ID") not in ACCOUNT_IDS + (MISSING_ACCOUNT_ID,):
            bad.append("xref")
    keys = set()
    for c in cats:
        key = (c.get("ACCT_ID"), c.get("TYPE_CD"), c.get("CAT_CD"))
        if key in keys:
            bad.append("duplicate category balance")
        keys.add(key)
        if c.get("ACCT_ID") not in ACCOUNT_IDS or not _text(c.get("TYPE_CD"), 2) \
                or not isinstance(c.get("CAT_CD"), int) or not (0 <= c["CAT_CD"] <= 9999) or not _money(c.get("BAL"), MONEY9):
            bad.append("category balance")
    tids = [t.get("TRAN_ID") for t in trans]
    if len(set(tids)) != len(tids):
        bad.append("duplicate TRAN_ID")
    for t in trans:
        for k in ("TRAN_ID", "CARD_NUM", "TYPE_CD", "ORIG_TS", "SOURCE", "DESC"):
            if not _text(t.get(k), WIDTH[k]):
                bad.append(f"transaction {k}")
        if not isinstance(t.get("CAT_CD"), int) or not (0 <= t["CAT_CD"] <= 9999):
            bad.append("transaction CAT_CD")
        if not _money(t.get("AMT"), MONEY9):
            bad.append("transaction AMT")
    return bad


def is_schema_valid(inp: dict) -> bool:
    return not schema_violations(inp)


def canonical_key(inp: dict) -> str:
    return json.dumps(inp, sort_keys=True, separators=(",", ":"))


def suite_digest(suite: list[dict]) -> str:
    return hashlib.sha256(json.dumps(suite, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------- execution
_MODULES: dict[str, Any] = {}


def load_module(path: Path, name: str):
    if name not in _MODULES:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        _MODULES[name] = mod
    return _MODULES[name]


def reference_module():
    return load_module(REFERENCE_SOURCE, "s2_reference_cbtrn02c")


def candidate_module(case_id: str):
    return load_module(CANDIDATE_DIR / f"{case_id}.py", f"s2_candidate_{case_id}")


def _plain(obj) -> dict:
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in dataclasses.asdict(obj).items()}


def run(mod, inp: dict, extended: bool) -> dict:
    """Builds the repositories from the input, runs the batch and returns the observation."""
    accounts = {a["ACCT_ID"]: AccountRecord(
        acct_id=a["ACCT_ID"], acct_active_status="Y",
        acct_curr_bal=Decimal(a["CURR_BAL"]), acct_credit_limit=Decimal(a["CREDIT_LIMIT"]),
        acct_curr_cyc_credit=Decimal(a["CYC_CREDIT"]), acct_curr_cyc_debit=Decimal(a["CYC_DEBIT"]),
        acct_expiration_date=a["EXPIRATION_DATE"]) for a in inp["ACCOUNTS"]}
    xrefs = {x["CARD_NUM"]: CardXrefRecord(xref_card_num=x["CARD_NUM"], xref_cust_id=1, xref_acct_id=x["ACCT_ID"])
             for x in inp["XREFS"]}
    cats = {(c["ACCT_ID"], c["TYPE_CD"], c["CAT_CD"]): TranCatBalRecord(
        trancat_acct_id=c["ACCT_ID"], trancat_type_cd=c["TYPE_CD"], trancat_cd=c["CAT_CD"],
        tran_cat_bal=Decimal(c["BAL"])) for c in inp["TCATBALS"]}
    trans = [DalyTranRecord(
        tran_id=t["TRAN_ID"], tran_type_cd=t["TYPE_CD"], tran_cat_cd=t["CAT_CD"], tran_source=t["SOURCE"],
        tran_desc=t["DESC"], tran_amt=float(t["AMT"]), tran_card_num=t["CARD_NUM"], tran_orig_ts=t["ORIG_TS"])
        for t in inp["TRANSACTIONS"]]
    acct_repo = mod.AccountRepository(dict(accounts))
    cat_repo = mod.TcatbalRepository(dict(cats))
    res = mod.post_daily_transactions(trans, mod.XrefRepository(xrefs), acct_repo, cat_repo, logger=lambda _: None)

    # O0: exactly the output schema of masquerade's run_vector adapter
    posted_ids = [p.tran_id for p in res.posted_transactions]
    rejected = {r.tran_data.tran_id: r.fail_reason for r in res.rejected_records}
    codes = ["0" if t.tran_id in posted_ids else str(rejected.get(t.tran_id, 0)) for t in trans]
    obs = {
        "TRANSACTION_COUNT": str(res.transaction_count),
        "REJECT_COUNT": str(res.reject_count),
        "POSTED_COUNT": str(len(res.posted_transactions)),
        "RETURN_CODE": str(res.return_code),
        "FAIL_CODES": ",".join(codes),
    }
    for aid in sorted(accounts):
        obs[f"FINAL_BAL_{aid}"] = f"{accounts[aid].acct_curr_bal.quantize(Decimal('0.01')):.2f}"
    if extended:
        obs["ACCOUNT_RECORDS"] = {str(k): _plain(v) for k, v in sorted(acct_repo._accounts.items())}
        obs["CATEGORY_BALANCES"] = sorted(
            (json.dumps(_plain(v), sort_keys=True) for v in cat_repo._records.values()))
        obs["POSTED_TRANSACTIONS"] = [{k: v for k, v in _plain(p).items() if k != "tran_proc_ts"}
                                      for p in res.posted_transactions]
        obs["REJECT_RECORDS"] = [[r.tran_data.tran_id, r.fail_reason, r.fail_reason_desc] for r in res.rejected_records]
    return obs


def runner(mod, extended: bool) -> Callable[[dict], dict]:
    return lambda inp: run(mod, copy.deepcopy(inp), extended)


def reference_accepts(inp: dict) -> bool:
    try:
        run(reference_module(), copy.deepcopy(inp), True)
        return True
    except Exception:
        return False


# ----------------------------------------------------------------------------- spec rules
def classify_input_rules(inp: dict) -> set[str]:
    """Specification-level classification of the rules a batch exercises, evaluated on the
    initial state of the batch (the specification of CBTRN02C, not any implementation)."""
    rules: set[str] = set()
    accts = {a["ACCT_ID"]: a for a in inp.get("ACCOUNTS", [])}
    xref = {x["CARD_NUM"]: x["ACCT_ID"] for x in inp.get("XREFS", [])}
    cats = {(c["ACCT_ID"], c["TYPE_CD"], c["CAT_CD"]) for c in inp.get("TCATBALS", [])}
    for t in inp.get("TRANSACTIONS", []):
        if t["CARD_NUM"] not in xref:
            rules.add("R1_INVALID_CARD")
            continue
        aid = xref[t["CARD_NUM"]]
        if aid not in accts:
            rules.add("R2_ACCOUNT_NOT_FOUND")
            continue
        a = accts[aid]
        amt = Decimal(t["AMT"])
        if Decimal(a["CREDIT_LIMIT"]) < Decimal(a["CYC_CREDIT"]) - Decimal(a["CYC_DEBIT"]) + amt:
            rules.add("R3_OVERLIMIT")
            continue
        if a["EXPIRATION_DATE"] < t["ORIG_TS"][:10]:
            rules.add("R4_EXPIRED")
            continue
        rules.add("R6_POST_EXISTING_CATEGORY_BALANCE" if (aid, t["TYPE_CD"], t["CAT_CD"]) in cats
                  else "R5_POST_NEW_CATEGORY_BALANCE")
        rules.add("R7_POST_CREDIT" if amt >= 0 else "R8_POST_DEBIT")
    return rules


def install_beacon_rules() -> None:
    """Points the unchanged BEACON evaluator at this subject's rule set (same gate logic,
    same weights, same policy; only the rule classifier and the rule list differ)."""
    from experiments import baselines
    baselines.SPEC_RULES = SPEC_RULES
    baselines.classify_input_rules = classify_input_rules


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")
