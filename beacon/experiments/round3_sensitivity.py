"""Round 3: sensitivity of the missed-defect rates to dependent defects, distinct LLM rules, and costs.
No executions. Needs budget_raw.json and policies.json. Writes results/round3/sensitivity.json

clusters  defects of one subject with identical divergence counts in every suite, budget, generator and
          contract of the budget study are put in one group (same counts, not proven identical behaviour);
          missed rate at n = 500 per defect and with every group weighted as one defect
cost      break-even ratio c = cost(false certificate) / cost(withheld correct candidate) above which the
          reliability and coverage gates of the engine pay off against output-only testing
"""
import collections
import json
from pathlib import Path

B = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((B / p).read_text(encoding="utf-8"))  # noqa: E731
raw = J("results/round3/budget_raw.json")
gt = {"COACTUPC": [k for k, v in J("results/ground_truth.json")["cases"].items() if v["ground_truth"] == "DEFECTIVE"],
      "CBTRN02C": [k for k, v in J("experiments/subject2/ground_truth.json")["cases"].items() if v["label"] == "DEFECTIVE"]}
j5 = raw["budgets"].index(500)
out = {"description": __doc__, "clusters": {}, "cost": {}}
for s, bad in gt.items():
    sig = collections.defaultdict(list)
    for c in bad:
        sig[json.dumps([r["divergences"][c] for r in raw["runs"] if r["subject"] == s])].append(c)
    w = {c: 1 / len(v) for v in sig.values() for c in v}
    miss = {}
    for g in sorted({r["generator"] for r in raw["runs"] if r["subject"] == s}):
        rs = [r for r in raw["runs"] if r["subject"] == s and r["generator"] == g]
        for con in ("narrow", "extended"):
            m = {c: sum(r["divergences"][c][con][j5] == 0 for r in rs) / len(rs) for c in bad}
            miss[f"{g}|{con}"] = {"per_defect": sum(m.values()) / len(bad), "per_group": sum(m[c] * w[c] for c in bad) / len(sig)}
    out["clusters"][s] = {"defects": len(bad), "groups": len(sig), "largest": max(map(len, sig.values())),
                          "members": [v for v in sig.values() if len(v) > 1], "missed_at_500": miss}
for k, p in J("results/round3/policies.json")["candidate_seed_counts"].items():
    a, b = p["OO"], p["ENGINE"]
    saved, withheld = a.get("FC", 0) - b.get("FC", 0), b.get("IC-equivalent", 0)
    if saved or withheld:
        out["cost"][k] = {"false_certificates_avoided": saved, "correct_candidates_withheld": withheld,
                          "break_even_cost_ratio": withheld / saved if saved else None}
(B / "results/round3/sensitivity.json").write_bytes(json.dumps(out, indent=1).encode())
for s, v in out["clusters"].items():
    print(s, v["defects"], v["groups"], v["largest"], {k: (round(x["per_defect"], 3), round(x["per_group"], 3)) for k, x in v["missed_at_500"].items()})
print(out["cost"])
