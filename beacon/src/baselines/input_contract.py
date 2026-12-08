"""Shared COACTUPC input contract used by every test-generation strategy.

All three generators (random, Hypothesis, Atheris) must emit inputs that satisfy
this contract.  It is the *same* 14-field interface that the existing harness
(``experiments/benchmark_cases.py``) passes to the reference and to each
candidate; nothing is added or removed, so results stay comparable with the
submitted study.

Field widths come from the COBOL source (COACTUPC.cbl, ACUP-NEW-* fields and the
CICS commarea).  Categorical domains come from the program's own state machine
(module docstring of coactupc.py): EIBAID in {ENTER, PF3, PF5, PF12} and the
ACUP-CHANGE-ACTION flag in {'', S, E, N, C, L, F}.

Validity is *format* validity, not business validity: a non-numeric account id
or a malformed credit limit is a valid screen input that the program must reject.
An input is admitted to a paired suite iff
  (1) it satisfies the field/type/width/charset constraints below, and
  (2) the reference program executes it without raising.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

EIBAID_DOMAIN = ("ENTER", "PF3", "PF5", "PF12")
ACTION_DOMAIN = ("", "S", "E", "N", "C", "L", "F")
EIBCALEN_MIN, EIBCALEN_MAX = 0, 32767  # PIC S9(4) COMP, non-negative length

# field -> maximum width (characters).  All string fields: printable ASCII.
STRING_FIELDS: dict[str, int] = {
    "ACCT_ID": 11,            # ACUP-NEW-ACCT-ID-X PIC X(11)
    "ACTIVE_STATUS": 1,       # ACUP-NEW-ACTIVE-STATUS PIC X(01)
    "CREDIT_LIMIT": 15,       # ACUP-NEW-CREDIT-LIMIT-X PIC X(15)
    "CASH_CREDIT_LIMIT": 15,  # ACUP-NEW-CASH-CREDIT-LIMIT-X PIC X(15)
    "CURR_BAL": 15,           # ACUP-NEW-CURR-BAL-X PIC X(15)
    "LAST_NAME": 25,          # ACUP-NEW-CUST-LAST-NAME PIC X(25)
    "FIRST_NAME": 25,         # ACUP-NEW-CUST-FIRST-NAME PIC X(25)
    "FICO_SCORE": 3,          # ACUP-NEW-CUST-FICO-SCORE-X PIC X(03)
    "ADDR_ZIP": 10,           # ACUP-NEW-CUST-ADDR-ZIP PIC X(10)
    "FROM_PROGRAM": 8,        # CDEMO-FROM-PROGRAM PIC X(08)
    "FROM_TRANID": 4,         # CDEMO-FROM-TRANID PIC X(04)
}

ALL_FIELDS = ("EIBCALEN", "EIBAID", "ACTION") + tuple(STRING_FIELDS)
PRINTABLE_ASCII = "".join(chr(c) for c in range(0x20, 0x7F))


def schema_violations(inp: dict[str, Any]) -> list[str]:
    """Returns the list of contract violations (empty list = schema-valid)."""
    problems: list[str] = []
    for key in inp:
        if key not in ALL_FIELDS:
            problems.append(f"unknown field {key}")
    calen = inp.get("EIBCALEN", 100)
    if not isinstance(calen, int) or isinstance(calen, bool) or not (EIBCALEN_MIN <= calen <= EIBCALEN_MAX):
        problems.append("EIBCALEN out of range")
    if inp.get("EIBAID", "ENTER") not in EIBAID_DOMAIN:
        problems.append("EIBAID not in domain")
    if inp.get("ACTION", "S") not in ACTION_DOMAIN:
        problems.append("ACTION not in domain")
    for field, width in STRING_FIELDS.items():
        if field not in inp:
            continue
        val = inp[field]
        if not isinstance(val, str):
            problems.append(f"{field} not a string")
        elif len(val) > width:
            problems.append(f"{field} wider than {width}")
        elif any(ch not in PRINTABLE_ASCII for ch in val):
            problems.append(f"{field} has non-printable characters")
    return problems


def is_schema_valid(inp: dict[str, Any]) -> bool:
    return not schema_violations(inp)


def canonical_key(inp: dict[str, Any]) -> str:
    """Canonicalisation used to count distinct inputs: sorted-key compact JSON
    of the input exactly as passed to the harness (absent field != empty field)."""
    return json.dumps(inp, sort_keys=True, separators=(",", ":"))


def suite_digest(suite: list[dict[str, Any]]) -> str:
    """Same digest definition as experiments/benchmark_cases.generate_canonical_input_suite."""
    payload = json.dumps(suite, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def reference_accepts(inp: dict[str, Any], reference_runner) -> bool:
    """Second validity condition: the reference program runs the input without raising."""
    try:
        reference_runner(inp)
        return True
    except Exception:
        return False
