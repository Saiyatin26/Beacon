"""E4 step 2: deterministic BEACON validation and ground-truth labelling of LLM-proposed rules.

Implements PROTOCOL.md. No model is called here; the raw responses in raw/ are the only input.
Usage: python evaluate_llm_rules.py
"""

from __future__ import annotations

import glob
import gzip
import itertools
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEACON = HERE.parents[1]
sys.path.insert(0, str(BEACON))
sys.path.insert(0, str(BEACON / "backend"))
sys.path.insert(0, str(HERE))

from experiments.baselines import SPEC_RULES, classify_input_rules  # noqa: E402
from experiments.benchmark_cases import reference_runner  # noqa: E402
from mining.confidence_scorer import WEIGHTS  # noqa: E402  (Equation 1 weights, unchanged)
from mining.evidence_collector import _diversity  # noqa: E402  (unchanged)
from common.config import settings  # noqa: E402
from prompt import CONS_OPS, COND_OPS, INPUT_FIELDS, OUTPUT_FIELDS, SOURCE  # noqa: E402

RAW = HERE / "raw"
OUT = BEACON / "results" / "llm_rules"
DS = BEACON / "datasets" / "test_inputs"

IN_NAMES = {n for n, _, _ in INPUT_FIELDS}
OUT_NAMES = {n for n, _ in OUTPUT_FIELDS}
UNARY = {"is_numeric", "not_numeric", "is_blank", "not_blank"}
NUMERIC = {"<", "<=", ">", ">="}
MAX_ITEMS = 3
ANCHOR_WINDOW = 15
NORM_BASE = 50.0  # evidence_collector norm_base

# Defaults applied by experiments.benchmark_cases.reference_runner to absent fields.
DEFAULTS = {"EIBCALEN": 100, "EIBAID": "ENTER", "ACTION": "S", "ACCT_ID": "100000001", "ACTIVE_STATUS": "Y",
            "CREDIT_LIMIT": "10000.00", "CASH_CREDIT_LIMIT": "5000.00", "CURR_BAL": "5000.00",
            "LAST_NAME": "Doe", "FIRST_NAME": "John", "FICO_SCORE": "750", "ADDR_ZIP": "10001",
            "FROM_PROGRAM": "COMEN01C", "FROM_TRANID": "CM00"}


def effective(inp: dict) -> dict:
    e = {**DEFAULTS, **inp}
    e = {k: (str(v).strip() if k != "EIBCALEN" else int(v)) for k, v in e.items()}
    e["EIBAID"] = e["EIBAID"].upper()
    return e


# ------------------------------------------------------------------ loading
def load_suite(path: Path) -> list[dict]:
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)["inputs"]


def dedupe(inputs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for x in inputs:
        k = json.dumps(x, sort_keys=True)
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def validation_inputs() -> list[dict]:
    return load_suite(DS / "random" / "seed_12345.json") + load_suite(DS / "hypothesis" / "seed_12345.json")


def truth_pool() -> list[dict]:
    pool = load_suite(DS / "hypothesis_extended" / "label_pool_seed_424242.json.gz")
    for s in (12346, 12347, 12348, 12349):
        pool += load_suite(DS / "random" / f"seed_{s}.json")
        pool += load_suite(DS / "hypothesis" / f"seed_{s}.json")
        for f in sorted(glob.glob(str(DS / "atheris" / "*" / f"seed_{s}.json"))):
            pool += load_suite(Path(f))
    return dedupe(pool)


def parse_rules(rec: dict) -> tuple[list | None, str | None]:
    try:
        parts = rec["response"]["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except (KeyError, IndexError, TypeError):
        return None, "no candidate text"
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e}"
    rules = data.get("rules") if isinstance(data, dict) else data if isinstance(data, list) else None
    if not isinstance(rules, list):
        return None, "no rules array"
    return rules, None


# ------------------------------------------------------------------ V1: well-formedness and anchoring
SRC_LINES = SOURCE.read_text(encoding="utf-8").splitlines()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip())


def _line_matches(line: str, excerpt: str) -> bool:
    ls, ex = _norm(line), _norm(excerpt)
    if not ex:
        return False
    if ls == ex:
        return True
    # implementation rule: substring either way when the excerpt has >= 4 characters;
    # guard added: the line used as a substring must also be non-trivial (>= 4 chars), otherwise a
    # blank COBOL line would match any excerpt (see Deviations in PROTOCOL.md).
    return len(ex) >= 4 and ((ex in ls) or (len(ls) >= 4 and ls in ex))


def anchored(line_no, excerpt) -> bool:
    try:
        n = int(line_no)
    except (TypeError, ValueError):
        return False
    if not isinstance(excerpt, str):
        return False
    lo, hi = max(1, n - ANCHOR_WINDOW), min(len(SRC_LINES), n + ANCHOR_WINDOW)
    return any(_line_matches(SRC_LINES[i - 1], excerpt) for i in range(lo, hi + 1))


def _is_scalar(v) -> bool:
    return isinstance(v, (str, int, float)) and not isinstance(v, bool)


def _is_number(v) -> bool:
    try:
        float(v)
        return not isinstance(v, bool)
    except (TypeError, ValueError):
        return False


def v1_reasons(rule) -> list[str]:
    if not isinstance(rule, dict):
        return ["not an object"]
    r: list[str] = []
    conds, cons = rule.get("conditions"), rule.get("consequences")
    if not isinstance(conds, list) or not (1 <= len(conds) <= MAX_ITEMS):
        r.append("condition list missing or size outside 1-3")
        conds = conds if isinstance(conds, list) else []
    if not isinstance(cons, list) or not (1 <= len(cons) <= MAX_ITEMS):
        r.append("consequence list missing or size outside 1-3")
        cons = cons if isinstance(cons, list) else []
    for c in conds:
        if not isinstance(c, dict) or c.get("field") not in IN_NAMES:
            r.append("condition field outside contract")
            continue
        op = c.get("operator")
        if op not in COND_OPS:
            r.append("unknown condition operator")
        elif op in ("in", "not_in"):
            if not isinstance(c.get("value"), list) or not c["value"] or not all(_is_scalar(x) for x in c["value"]):
                r.append("condition value has wrong shape")
        elif op in NUMERIC:
            if not _is_number(c.get("value")):
                r.append("condition value has wrong shape")
        elif op not in UNARY and not _is_scalar(c.get("value")):
            r.append("condition value has wrong shape")
    for c in cons:
        if not isinstance(c, dict) or c.get("field") not in OUT_NAMES:
            r.append("consequence field outside contract")
            continue
        if c.get("operator", "==") not in CONS_OPS:
            r.append("unknown consequence operator")
        elif not _is_scalar(c.get("value")):
            r.append("consequence value has wrong shape")
    if not anchored(rule.get("condition_source_line"), rule.get("condition_source_excerpt")):
        r.append("condition anchor does not match source")
    if not anchored(rule.get("effect_source_line"), rule.get("effect_source_excerpt")):
        r.append("effect anchor does not match source")
    return sorted(set(r))


def executable(rule) -> bool:
    """A rule can be executed if every condition and consequence is well formed."""
    return isinstance(rule, dict) and not [x for x in v1_reasons(rule) if "anchor" not in x]


# ------------------------------------------------------------------ semantics
def _s(v) -> str:
    return str(v).strip()


def cond_holds(c: dict, e: dict) -> bool:
    op, val, v = c["operator"], c.get("value"), e[c["field"]]
    s = _s(v)
    if op == "==":
        return s == _s(val)
    if op == "!=":
        return s != _s(val)
    if op == "in":
        return s in {_s(x) for x in val}
    if op == "not_in":
        return s not in {_s(x) for x in val}
    if op == "is_numeric":
        return s.isdigit()
    if op == "not_numeric":
        return not s.isdigit()
    if op == "is_blank":
        return s == ""
    if op == "not_blank":
        return s != ""
    try:
        a, b = float(s), float(val)
    except (TypeError, ValueError):
        return False
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def cons_holds(c: dict, out: dict) -> bool:
    op, val, got = c.get("operator", "=="), _s(c.get("value")), _s(out.get(c["field"], ""))
    if op == "==":
        return got == val
    if op == "!=":
        return got != val
    return val in got  # contains


def applies(rule, e) -> bool:
    return all(cond_holds(c, e) for c in rule["conditions"])


def holds(rule, out) -> bool:
    return all(cons_holds(c, out) for c in rule["consequences"])


# ------------------------------------------------------------------ evaluation
def graduation(rule, inputs, effs, outs) -> dict:
    sat = [i for i, e in enumerate(effs) if applies(rule, e)]
    n = len(sat)
    k = sum(1 for i in sat if not holds(rule, outs[i]))
    b = (n - k) / n if n else 0.0
    e_norm = min(n / NORM_BASE, 1.0)
    d = _diversity([inputs[i] for i in sat]) if n else 0.0
    c = WEIGHTS["evidence"] * e_norm + WEIGHTS["diversity"] * d + WEIGHTS["boundary"] * b \
        - WEIGHTS["contradiction"] * min(0.5 * k, 1.0)
    c = round(max(0.0, min(1.0, c)), 4)
    grad = k == 0 and b >= 0.8 and c >= settings.confidence_threshold
    return {"n": n, "violations": k, "b": round(b, 4), "e": round(e_norm, 4), "d": d, "c": c, "graduated": grad}


def truth(rule, pool, effs, outs) -> dict:
    sat = [i for i, e in enumerate(effs) if applies(rule, e)]
    bad = [i for i in sat if not holds(rule, outs[i])]
    if not sat:
        return {"label": "UNTESTED", "n_pool": 0, "violations": 0}
    lab = "FALSE" if bad else "TRUE"
    res = {"label": lab, "n_pool": len(sat), "violations": len(bad)}
    if bad:
        i = bad[0]
        res["witness"] = {"input": pool[i], "reference_output": outs[i]}
    # specification-rule mapping
    counts: dict[str, int] = {}
    for i in sat:
        for r in classify_input_rules(pool[i]):
            counts[r] = counts.get(r, 0) + 1
    res["maps_to"] = sorted(r for r, m in counts.items() if m / len(sat) >= 0.90)
    return res


def jaccard(a: set, b: set) -> float:
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    val = validation_inputs()
    pool = truth_pool()
    print(f"validation inputs {len(val)}, truth pool {len(pool)} (deduplicated)", flush=True)
    val_e = [effective(x) for x in val]
    val_o = [reference_runner(x) for x in val]
    pool_e = [effective(x) for x in pool]
    pool_o = [reference_runner(x) for x in pool]

    # Post-hoc (PROTOCOL.md, deviation 5): messages the reference ever produces on the truth pool.
    ref_messages = {o["MESSAGE"] for o in pool_o}
    cobol_text = SOURCE.read_text(encoding="utf-8")

    def false_kind(rule) -> str:
        for c in rule["consequences"]:
            if c["field"] == "MESSAGE" and c.get("operator", "==") in ("==", "contains"):
                t = _s(c.get("value"))
                if t and t in cobol_text and not any(t in m for m in ref_messages):
                    return "REFERENCE_GAP"
        return "WRONG"

    per_rule, per_run = [], []
    for f in sorted(RAW.glob("*_run*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        model, run = rec["model"], rec["run"]
        rules, err = parse_rules(rec)
        run_row = {"model": model, "run": run, "model_version": rec["response"].get("modelVersion"),
                   "parse_error": err, "proposed": 0}
        if rules is None:
            per_run.append(run_row)
            continue
        run_row["proposed"] = len(rules)
        for idx, rule in enumerate(rules):
            reasons = v1_reasons(rule)
            row = {"model": model, "run": run, "index": idx + 1,
                   "rule_id": rule.get("rule_id") if isinstance(rule, dict) else None,
                   "description": rule.get("description") if isinstance(rule, dict) else None,
                   "v1_pass": not reasons, "v1_reasons": reasons}
            if executable(rule):
                row["v2"] = graduation(rule, val, val_e, val_o)
                row["truth"] = truth(rule, pool, pool_e, pool_o)
                if row["truth"]["label"] == "FALSE":
                    row["truth"]["false_kind"] = false_kind(rule)
            else:
                row["v2"] = None
                row["truth"] = {"label": "MALFORMED"}
            row["accepted"] = bool(row["v1_pass"] and row["v2"] and row["v2"]["graduated"])
            row["rule"] = rule
            per_rule.append(row)
        per_run.append(run_row)

    summary = {"validation_inputs": len(val), "truth_pool": len(pool), "models": {}}
    for model in sorted({r["model"] for r in per_run}):
        runs = [r for r in per_run if r["model"] == model]
        rr = [r for r in per_rule if r["model"] == model]
        recov_by_run = []
        run_stats = []
        for run in runs:
            x = [r for r in rr if r["run"] == run["run"]]
            acc_true = [r for r in x if r["accepted"] and r["truth"]["label"] == "TRUE"]
            any_true = [r for r in x if r["truth"]["label"] == "TRUE"]
            rec_acc = set().union(*[set(r["truth"].get("maps_to", [])) for r in acc_true]) if acc_true else set()
            rec_any = set().union(*[set(r["truth"].get("maps_to", [])) for r in any_true]) if any_true else set()
            recov_by_run.append(rec_acc)
            run_stats.append({
                "run": run["run"], "parse_error": run["parse_error"], "proposed": run["proposed"],
                "v1_rejected": sum(not r["v1_pass"] for r in x),
                "accepted": sum(r["accepted"] for r in x),
                "true": sum(r["truth"]["label"] == "TRUE" for r in x),
                "false": sum(r["truth"]["label"] == "FALSE" for r in x),
                "untested": sum(r["truth"]["label"] == "UNTESTED" for r in x),
                "malformed": sum(r["truth"]["label"] == "MALFORMED" for r in x),
                "true_accepted": len(acc_true),
                "false_accepted": sum(r["accepted"] and r["truth"]["label"] == "FALSE" for r in x),
                "untested_accepted": sum(r["accepted"] and r["truth"]["label"] == "UNTESTED" for r in x),
                "true_rejected": sum((not r["accepted"]) and r["truth"]["label"] == "TRUE" for r in x),
                "false_rejected": sum((not r["accepted"]) and r["truth"]["label"] == "FALSE" for r in x),
                "false_wrong": sum(r["truth"].get("false_kind") == "WRONG" for r in x),
                "false_reference_gap": sum(r["truth"].get("false_kind") == "REFERENCE_GAP" for r in x),
                "false_wrong_accepted": sum(r["accepted"] and r["truth"].get("false_kind") == "WRONG" for r in x),
                "spec_recovered_accepted": sorted(rec_acc),
                "spec_recovered_any_true": sorted(rec_any),
            })
        pairs = list(itertools.combinations(recov_by_run, 2))
        tot = lambda k: sum(s[k] for s in run_stats)  # noqa: E731
        reasons: dict[str, int] = {}
        for r in rr:
            for why in r["v1_reasons"]:
                reasons[why] = reasons.get(why, 0) + 1
        summary["models"][model] = {
            "runs": run_stats,
            "model_versions": sorted({str(r["model_version"]) for r in runs}),
            "totals": {k: tot(k) for k in ("proposed", "v1_rejected", "accepted", "true", "false", "untested",
                                             "malformed", "true_accepted", "false_accepted", "untested_accepted",
                                             "true_rejected", "false_rejected", "false_wrong",
                                             "false_reference_gap", "false_wrong_accepted")},
            "distinct_reference_messages": len(ref_messages),
            "v1_reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
            "spec_recovered_per_run": [len(s) for s in recov_by_run],
            "spec_recovered_union": sorted(set().union(*recov_by_run)) if recov_by_run else [],
            "spec_never_recovered": sorted(set(SPEC_RULES) - set().union(*recov_by_run)) if recov_by_run else SPEC_RULES,
            "mean_pairwise_jaccard": round(sum(jaccard(a, b) for a, b in pairs) / len(pairs), 3) if pairs else None,
        }
    (OUT / "rules_evaluated.json").write_text(json.dumps(per_rule, indent=1, default=str), encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({m: {"totals": v["totals"], "spec_per_run": v["spec_recovered_per_run"],
                          "jaccard": v["mean_pairwise_jaccard"]} for m, v in summary["models"].items()}, indent=1))


if __name__ == "__main__":
    main()
