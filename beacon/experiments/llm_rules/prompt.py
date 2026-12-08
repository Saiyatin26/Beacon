"""Fixed prompt for experiment E4 (LLM rule extraction). Identical for every run."""

from __future__ import annotations

import hashlib
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "sources" / "COACTUPC.cbl"

INPUT_FIELDS = [
    ("EIBCALEN", "integer 0..32767", "EIBCALEN (commarea length; 0 = first entry into the program)"),
    ("EIBAID", "one of ENTER, PF3, PF5, PF12", "EIBAID / CCARD-AID (attention key pressed)"),
    ("ACTION", "one of '', S, E, N, C, L, F", "ACUP-CHANGE-ACTION (state of the update dialogue before this call)"),
    ("ACCT_ID", "string, max 11 chars", "ACUP-NEW-ACCT-ID-X / CC-ACCT-ID (account number typed on the screen)"),
    ("ACTIVE_STATUS", "string, max 1 char", "ACUP-NEW-ACTIVE-STATUS"),
    ("CREDIT_LIMIT", "string, max 15 chars", "ACUP-NEW-CREDIT-LIMIT-X"),
    ("CASH_CREDIT_LIMIT", "string, max 15 chars", "ACUP-NEW-CASH-CREDIT-LIMIT-X"),
    ("CURR_BAL", "string, max 15 chars", "ACUP-NEW-CURR-BAL-X"),
    ("LAST_NAME", "string, max 25 chars", "ACUP-NEW-CUST-LAST-NAME"),
    ("FIRST_NAME", "string, max 25 chars", "ACUP-NEW-CUST-FIRST-NAME"),
    ("FICO_SCORE", "string, max 3 chars", "ACUP-NEW-CUST-FICO-SCORE-X"),
    ("ADDR_ZIP", "string, max 10 chars", "ACUP-NEW-CUST-ADDR-ZIP"),
    ("FROM_PROGRAM", "string, max 8 chars", "CDEMO-FROM-PROGRAM"),
    ("FROM_TRANID", "string, max 4 chars", "CDEMO-FROM-TRANID"),
]

OUTPUT_FIELDS = [
    ("ACTION", "value of ACUP-CHANGE-ACTION after the call ('', S, E, N, C, L or F)"),
    ("ERROR", "'Y' if an input error was flagged, else 'N'"),
    ("SUCCESS", "'Y' if the account/customer update was committed, else 'N'"),
    ("MESSAGE", "text of the information or error message shown to the user ('' if none)"),
    ("XCTL_PROGRAM", "program to which control is transferred (EXEC CICS XCTL), '' if none"),
    ("RETURN_TO_PREV", "'Y' if control returns to the calling/menu program, else 'N'"),
    ("ACCT_ID", "account id of the account record shown after the call ('' if none)"),
    ("ACCT_STATUS", "active status of the account record shown ('' if none)"),
    ("ACCT_BAL", "current balance of the account record shown ('' if none)"),
    ("CREDIT_LIMIT", "credit limit of the account record shown ('' if none)"),
    ("CASH_CREDIT_LIMIT", "cash credit limit of the account record shown ('' if none)"),
    ("LAST_NAME", "customer last name shown ('' if none)"),
]

COND_OPS = ["==", "!=", "in", "not_in", "<", "<=", ">", ">=", "is_numeric", "not_numeric", "is_blank", "not_blank"]
CONS_OPS = ["==", "!=", "contains"]


def numbered_source() -> str:
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    return "\n".join(f"{i + 1:5d}| {line}" for i, line in enumerate(lines))


def build_prompt() -> str:
    inp = "\n".join(f"- {n}: {t}. COBOL: {c}" for n, t, c in INPUT_FIELDS)
    out = "\n".join(f"- {n}: {d}" for n, d in OUTPUT_FIELDS)
    return f"""You are analysing a legacy COBOL/CICS program from the AWS CardDemo application (COACTUPC, account update screen).
Extract the externally observable business rules of this program as machine-checkable rules.

The program is executed through a test harness with the following observation contract.
INPUT FIELDS (one call = one screen interaction):
{inp}

OBSERVED OUTPUT FIELDS (after the call):
{out}

Return at most 12 distinct rules that together describe the program's observable behaviour
(navigation, input validation, lookup, confirmation and commit behaviour). Each rule must state
when it applies (conditions on INPUT FIELDS only) and what is observed (consequences on OBSERVED
OUTPUT FIELDS only). Use only the field names listed above.

Condition operators: {", ".join(COND_OPS)}.
  "in"/"not_in" take a JSON list as value; is_numeric/not_numeric/is_blank/not_blank take value null;
  <, <=, >, >= compare numerically. All conditions of a rule are combined with AND.
Consequence operators: {", ".join(CONS_OPS)} (contains = substring of the output value).
Every rule must cite the COBOL line (number as shown) and the exact text of that line where the
condition is tested, and the line and exact text where the effect is produced.

Return JSON only, in exactly this form:
{{"rules": [
  {{"rule_id": "R1",
    "description": "short explanation",
    "conditions": [{{"field": "EIBAID", "operator": "==", "value": "PF3"}}],
    "consequences": [{{"field": "RETURN_TO_PREV", "operator": "==", "value": "Y"}}],
    "condition_source_line": 123,
    "condition_source_excerpt": "exact text of that COBOL line",
    "effect_source_line": 456,
    "effect_source_excerpt": "exact text of that COBOL line"}}
]}}

COBOL SOURCE (line number | text):
{numbered_source()}
"""


def prompt_sha256() -> str:
    return hashlib.sha256(build_prompt().encode("utf-8")).hexdigest()
