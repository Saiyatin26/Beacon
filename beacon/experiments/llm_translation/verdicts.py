"""Verdicts for the translations: output-only testing, the BEACON engine and simple gates.
Reads results/llm_translation/raw.json, writes results/llm_translation/summary.json (no executions)."""
import json
import sys
from pathlib import Path

B = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(B / "experiments")]
import round3_policies as R  # noqa: E402
import s2_harness as H  # noqa: E402

raw = json.loads((B / "results/llm_translation/raw.json").read_text(encoding="utf-8"))["candidates"]
cov = {}
for g in ("random", "hypothesis"):
    for s in H.SEEDS:
        seen = set()
        for i in json.loads((H.INPUTS_DIR / g / f"seed_{s}.json").read_text(encoding="utf-8"))["inputs"]:
            seen |= H.classify_input_rules(i)
        cov[f"{g}|{s}"] = len(seen) / len(H.SPEC_RULES)
out = {"description": __doc__, "rule_coverage": cov, "candidates": {}}
for c, v in raw.items():
    row = {"label": "DEFECTIVE" if any(x["extended"] for x in v["suites"].values()) else "no difference found",
           "only_field_size": not any(x["not_field_size"] for x in v["suites"].values()),
           "pool_differences": {k: len(v["suites"]["label pool|777777"][k]) for k in ("narrow", "extended")}}
    for g in ("random", "hypothesis"):
        for con in ("narrow", "extended"):
            cert = {"output_only": 0, "engine": 0, "simple_gates": 0}
            for s in H.SEEDS:
                x = v["suites"][f"{g}|{s}"]
                m, e, n = len(x[con]), len(x["errors"]), x["n"]
                cert["output_only"] += m == 0
                cert["engine"] += R.engine(n, m, e, cov[f"{g}|{s}"])[0].startswith("CERTIFIED")
                cert["simple_gates"] += R.simple_gates(n, m, e, cov[f"{g}|{s}"]) == "CERTIFIED"
            row[f"{g}|{con}|certified_of_5_seeds"] = cert
    out["candidates"][c] = row
    print(c, row)
(B / "results/llm_translation/summary.json").write_bytes(json.dumps(out, indent=1).encode())
print(cov)
