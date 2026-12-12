"""Fixed prompt of the LLM translation case study (identical for every model and run)."""
from __future__ import annotations

import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "llm_rules" / "sources" / "CBTRN02C.cbl"
CPY = HERE.parents[1] / "data" / "copybooks"
BOOKS = ("CVTRA06Y", "CVTRA05Y", "CVACT03Y", "CVACT01Y", "CVTRA01Y")


def build_prompt() -> str:
    books = "\n\n".join(f"===== COPYBOOK {b} =====\n" + (CPY / f"{b}.cpy").read_text(encoding="utf-8") for b in BOOKS)
    return f"""Translate the following COBOL batch program (CBTRN02C, AWS CardDemo) to Python 3.12.
The Python program must behave exactly like the COBOL program. Use only the standard library.

Because the files are not available, provide one function with this interface:

def run_batch(accounts, xrefs, tcatbals, transactions):
    ...
    return result

Every argument is a list of dicts; each dict is one record. Alphanumeric fields are str, already
padded with blanks to the PIC X width. Numeric display fields without decimals are int. Signed
amounts are decimal.Decimal with two decimals.
  accounts      (ACCOUNT-FILE):  ACCT_ID int, ACTIVE_STATUS str, CURR_BAL, CREDIT_LIMIT, CYC_CREDIT,
                CYC_DEBIT Decimal, EXPIRATION_DATE str
  xrefs         (XREF-FILE):     CARD_NUM str, ACCT_ID int
  tcatbals      (TCATBAL-FILE):  ACCT_ID int, TYPE_CD str, CAT_CD int, BAL Decimal
  transactions  (DALYTRAN-FILE, in file order): TRAN_ID, TYPE_CD str, CAT_CD int, SOURCE, DESC str,
                AMT Decimal, CARD_NUM, ORIG_TS str
Return a dict with the state of the files and counters after the run:
  accounts      list of dicts, same keys as the input accounts
  tcatbals      list of dicts, same keys as the input tcatbals
  posted        records written to TRANSACT-FILE: list of dicts, same keys as transactions
  rejects       records written to DALYREJS-FILE: list of dicts with TRAN_ID str, REASON int,
                DESCRIPTION str
  transaction_count int, reject_count int, return_code int
Merchant fields and the processing timestamp are not part of the interface and can be ignored.

Return only the Python source code in one ```python block.

===== PROGRAM CBTRN02C =====
{SRC.read_text(encoding="utf-8")}

{books}
"""


def prompt_sha256() -> str:
    return hashlib.sha256(build_prompt().encode("utf-8")).hexdigest()
