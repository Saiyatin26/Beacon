"""Runs the unmodified CBTRN02C COBOL program under GnuCOBOL (Linux/WSL only).

One input (a posting batch in the s2_harness contract) becomes real indexed and
sequential data sets, the compiled program is executed on them, and the output data
sets are read back into the same O0/O1 observation that s2_harness.run() returns.
Text is compared in COBOL representation: padded to the copybook width.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = Path(os.environ.get("COBOL_BIN", str(Path.home() / ".cache" / "beacon_cobol_bin")))
WORK = "/dev/shm" if os.path.isdir("/dev/shm") else None


def build() -> None:
    subprocess.run(["bash", str(HERE / "build.sh"), str(BIN)], check=True)


def _amt(text: str, digits: int) -> str:
    cents = int((Decimal(text) * 100).to_integral_exact())
    return ("-" if cents < 0 else "+") + str(abs(cents)).zfill(digits)


def _num(s: str) -> str:
    v = Decimal(int(s[1:])) / 100
    return f"{(-v if s[0] == '-' else v) + 0:.2f}"


def representable(inp: dict) -> bool:
    """Keys that differ only in trailing blanks are the same COBOL key."""
    cards = [x["CARD_NUM"].ljust(16) for x in inp["XREFS"]]
    keys = [(c["ACCT_ID"], c["TYPE_CD"].ljust(2), c["CAT_CD"]) for c in inp["TCATBALS"]]
    tids = [t["TRAN_ID"].ljust(16) for t in inp["TRANSACTIONS"]]
    return all(len(set(k)) == len(k) for k in (cards, keys, tids))


def pad(inp: dict) -> dict:
    """The input with every text field padded to its copybook width."""
    P = lambda d, w: {k: (v.ljust(w[k]) if k in w else v) for k, v in d.items()}  # noqa: E731
    return {"ACCOUNTS": [P(a, {"EXPIRATION_DATE": 10}) for a in inp["ACCOUNTS"]],
            "XREFS": [P(x, {"CARD_NUM": 16}) for x in inp["XREFS"]],
            "TCATBALS": [P(c, {"TYPE_CD": 2}) for c in inp["TCATBALS"]],
            "TRANSACTIONS": [P(t, {"TRAN_ID": 16, "CARD_NUM": 16, "TYPE_CD": 2, "ORIG_TS": 26,
                                   "SOURCE": 10, "DESC": 100}) for t in inp["TRANSACTIONS"]]}


def flat(inp: dict) -> str:
    L = []
    for a in inp["ACCOUNTS"]:
        L.append("A%011d" % a["ACCT_ID"] + "".join(_amt(a[k], 12) for k in
                 ("CURR_BAL", "CREDIT_LIMIT", "CYC_CREDIT", "CYC_DEBIT")) + a["EXPIRATION_DATE"])
    for x in inp["XREFS"]:
        L.append("X%011d" % x["ACCT_ID"] + x["CARD_NUM"])
    for c in inp["TCATBALS"]:
        L.append("C%011d%04d" % (c["ACCT_ID"], c["CAT_CD"]) + _amt(c["BAL"], 11) + c["TYPE_CD"])
    for t in inp["TRANSACTIONS"]:
        L.append("T%04d" % t["CAT_CD"] + _amt(t["AMT"], 11) + t["TRAN_ID"] + t["TYPE_CD"] + t["SOURCE"]
                 + t["DESC"] + t["CARD_NUM"] + t["ORIG_TS"])
    return "\n".join(L) + "\n"


def run(inp: dict) -> dict:
    """Full O1 observation of the COBOL program for one padded input."""
    inp = pad(inp)
    with tempfile.TemporaryDirectory(dir=WORK) as d:
        env = {"PATH": os.environ["PATH"], "LANG": "C"}
        for n in ("INPFLAT", "DALYTRAN", "TRANFILE", "XREFFILE", "DALYREJS", "ACCTFILE", "TCATBALF"):
            env["DD_" + n] = f"{d}/{n}"
        Path(d, "INPFLAT").write_text(flat(inp), encoding="ascii")
        P = lambda b: subprocess.run([str(BIN / b)], env=env, cwd=d, capture_output=True, text=True, timeout=30)  # noqa: E731
        r = P("s2load")
        if r.returncode:
            raise RuntimeError("load: " + r.stdout + r.stderr)
        m = P("cbtrn02c")
        if m.returncode not in (0, 4):
            return {"ABEND": m.returncode, "STDOUT": m.stdout[-300:], "STDERR": m.stderr[-300:]}
        out = P("s2dump").stdout.split("\n")
    cnt = {k: int(m.stdout.split(k)[1][:9]) for k in ("TRANSACTIONS PROCESSED :", "TRANSACTIONS REJECTED  :")}
    A, C, T, R = {}, [], [], []
    for ln in out:
        if ln[:1] == "A":
            A[str(int(ln[1:12]))] = {"CURR_BAL": _num(ln[12:25]), "CREDIT_LIMIT": _num(ln[25:38]),
                                     "CYC_CREDIT": _num(ln[38:51]), "CYC_DEBIT": _num(ln[51:64]),
                                     "ACTIVE_STATUS": ln[64:65], "EXPIRATION_DATE": ln[65:75].ljust(10)}
        elif ln[:1] == "C":
            C.append([int(ln[1:12]), ln[29:31].ljust(2), int(ln[12:16]), _num(ln[16:29])])
        elif ln[:1] == "T":
            b = ln[18:].ljust(170)
            T.append({"TRAN_ID": b[:16], "TYPE_CD": b[16:18], "CAT_CD": int(ln[1:5]), "AMT": _num(ln[5:18]),
                      "SOURCE": b[18:28], "DESC": b[28:128], "CARD_NUM": b[128:144], "ORIG_TS": b[144:170]})
        elif ln[:1] == "R":
            R.append([ln[5:21].ljust(16), int(ln[1:5]), ln[21:].rstrip()])
    return observation(inp, cnt["TRANSACTIONS PROCESSED :"], cnt["TRANSACTIONS REJECTED  :"], m.returncode, A, C, T, R)


def observation(inp, n, rej, rc, A, C, T, R) -> dict:
    code = {r[0]: r[1] for r in R}
    posted = {t["TRAN_ID"] for t in T}
    o = {"TRANSACTION_COUNT": n, "REJECT_COUNT": rej, "POSTED_COUNT": len(T), "RETURN_CODE": rc,
         "FAIL_CODES": ["0" if t["TRAN_ID"] in posted else str(code.get(t["TRAN_ID"], "?")) for t in inp["TRANSACTIONS"]]}
    for k in sorted(A):
        o["FINAL_BAL_" + k] = A[k]["CURR_BAL"]
    o["ACCOUNT_RECORDS"] = A
    o["CATEGORY_BALANCES"] = sorted(C)
    o["POSTED_TRANSACTIONS"] = sorted(T, key=lambda t: t["TRAN_ID"])
    o["REJECT_RECORDS"] = sorted(R)
    return o


O1_ONLY = ("ACCOUNT_RECORDS", "CATEGORY_BALANCES", "POSTED_TRANSACTIONS", "REJECT_RECORDS")


def o0(o: dict) -> dict:
    return {k: v for k, v in o.items() if k not in O1_ONLY}


def run_many(inputs: list[dict], workers: int | None = None) -> list[dict]:
    with ThreadPoolExecutor(workers or os.cpu_count()) as ex:
        return list(ex.map(run, inputs))
