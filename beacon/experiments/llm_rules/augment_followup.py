"""E4 follow-up (post hoc, see PROTOCOL.md deviation 6): unconstrained-field augmentation.

For every executable rule, the validation inputs that satisfy its conditions are copied, and in each copy
one bounded input field that the rule does NOT constrain is set to a value from its declared domain in the
observation contract given to the model (prompt.INPUT_FIELDS):
  EIBCALEN -> boundaries {0, 32767};  EIBAID -> {ENTER, PF3, PF5, PF12};  ACTION -> {'', S, E, N, C, L, F}.
The rule is then re-graduated (Equation 1, unchanged) on original + augmented satisfying inputs.
The method is rule-agnostic and uses no ground-truth information; it is applied identically to every rule.
No model is called. Usage: python augment_followup.py   (after evaluate_llm_rules.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import evaluate_llm_rules as ev  # noqa: E402

DOMAINS = {
    "EIBCALEN": [0, 32767],
    "EIBAID": ["ENTER", "PF3", "PF5", "PF12"],
    "ACTION": ["", "S", "E", "N", "C", "L", "F"],
}


def augmented(rule, val):
    constrained = {c["field"] for c in rule["conditions"]}
    base = [x for x in val if ev.applies(rule, ev.effective(x))]
    extra = []
    for x in base:
        for f, values in DOMAINS.items():
            if f in constrained:
                continue
            for v in values:
                y = dict(x)
                y[f] = v
                extra.append(y)
    return ev.dedupe(base + extra)


def main() -> None:
    val = ev.validation_inputs()
    rows = json.loads((ev.OUT / "rules_evaluated.json").read_text(encoding="utf-8"))
    out_rows = []
    for r in rows:
        if r["v2"] is None:
            continue
        rule = r["rule"]
        inputs = augmented(rule, val)
        effs = [ev.effective(x) for x in inputs]
        outs = [ev.reference_runner(x) for x in inputs]
        g = ev.graduation(rule, inputs, effs, outs)
        acc = bool(r["v1_pass"] and g["graduated"])
        out_rows.append({"model": r["model"], "run": r["run"], "index": r["index"],
                         "label": r["truth"]["label"], "false_kind": r["truth"].get("false_kind"),
                         "accepted_before": r["accepted"], "accepted_after": acc,
                         "v2_before": r["v2"], "v2_after": g, "augmented_inputs": len(inputs)})
    tot = lambda pred: sum(1 for x in out_rows if pred(x))  # noqa: E731
    summary = {
        "method": "unconstrained-field augmentation (post hoc)",
        "domains": DOMAINS,
        "executable_rules": len(out_rows),
        "before": {"accepted": tot(lambda x: x["accepted_before"]),
                   "accepted_true": tot(lambda x: x["accepted_before"] and x["label"] == "TRUE"),
                   "accepted_false": tot(lambda x: x["accepted_before"] and x["label"] == "FALSE")},
        "after": {"accepted": tot(lambda x: x["accepted_after"]),
                  "accepted_true": tot(lambda x: x["accepted_after"] and x["label"] == "TRUE"),
                  "accepted_false": tot(lambda x: x["accepted_after"] and x["label"] == "FALSE")},
        "newly_rejected_true": tot(lambda x: x["accepted_before"] and not x["accepted_after"] and x["label"] == "TRUE"),
        "newly_accepted": tot(lambda x: x["accepted_after"] and not x["accepted_before"]),
        "augmented_inputs_per_rule": {
            "min": min(x["augmented_inputs"] for x in out_rows),
            "max": max(x["augmented_inputs"] for x in out_rows),
            "mean": round(sum(x["augmented_inputs"] for x in out_rows) / len(out_rows), 1)},
    }
    (ev.OUT / "followup_augmented_rules.json").write_text(json.dumps(out_rows, indent=1), encoding="utf-8")
    (ev.OUT / "followup_augmented_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
