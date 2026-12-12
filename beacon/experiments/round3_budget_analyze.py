"""Round 3: analysis of results/round3/budget_raw.json (no executions).

missed        mean share of the defective candidates that show no divergence within the budget
risk          share of defective candidates among the candidates that pass (no divergence), with a 95%
              percentile interval from 2,000 bootstrap samples of candidates (seeds stay together)
coverage      mean rule coverage, the only evidence factor that varied; full = share of suites at 1.0
bound         check of the rule of three: for pairs (defective candidate, seed) whose divergence rate in the
              other 19 suites (38,000 inputs) is above 3/n, the share that shows no divergence in n inputs
              (the bound promises at most 5 %); the same with n = number of distinct inputs
causes        defects that pass at n = 500, split by rate in all 40,000 inputs of the same generator:
              never diverges under this contract although another setting exposes it, or sampling
Writes results/round3/budget_summary.json
"""
import collections
import json
import random
from pathlib import Path

B = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((B / p).read_text(encoding="utf-8"))  # noqa: E731


def main() -> None:
    raw = J("results/round3/budget_raw.json")
    BU = raw["budgets"]
    gt = {"COACTUPC": {k: v["ground_truth"] == "DEFECTIVE" for k, v in J("results/ground_truth.json")["cases"].items()},
          "CBTRN02C": {k: v["label"] == "DEFECTIVE" for k, v in J("experiments/subject2/ground_truth.json")["cases"].items()}}
    runs = collections.defaultdict(list)
    for r in raw["runs"]:
        runs[r["subject"], r["generator"]].append(r)
    out, rng = {}, random.Random(1)
    for (subj, gen), rs in runs.items():
        g, cids = gt[subj], list(gt[subj])
        bad = [c for c in cids if g[c]]
        for con in ("narrow", "extended"):
            rows = []
            tot = {c: sum(r["divergences"][c][con][-1] for r in rs) for c in cids}
            for j, n in enumerate(BU):
                ok = {c: sum(r["divergences"][c][con][j] == 0 for r in rs) for c in cids}
                risk = lambda cs: (lambda d, t: d / t if t else None)(sum(ok[c] for c in cs if g[c]), sum(ok[c] for c in cs))  # noqa: E731
                bs = sorted(x for x in (risk(rng.choices(cids, k=len(cids))) for _ in range(2000)) if x is not None)
                chk, chk_d = [0, 0], [0, 0]
                for c in bad:
                    for r in rs:
                        p = (tot[c] - r["divergences"][c][con][-1]) / (BU[-1] * (len(rs) - 1))
                        z = r["divergences"][c][con][j] == 0
                        for m, acc in ((n, chk), (r["distinct"][j], chk_d)):
                            if p > 3 / m:
                                acc[0] += z
                                acc[1] += 1
                cov = [r["coverage"][j] for r in rs]
                rows.append({"n": n, "missed": sum(ok[c] for c in bad) / len(bad) / len(rs), "risk": risk(cids),
                             "risk_ci": [bs[int(.025 * len(bs))], bs[int(.975 * len(bs))]],
                             "coverage": sum(cov) / len(cov), "full": sum(x == 1 for x in cov) / len(cov),
                             "below_floor": sum(x < .8 for x in cov) / len(cov),
                             "distinct": sum(r["distinct"][j] for r in rs) / len(rs),
                             "bound": chk, "bound_distinct": chk_d,
                             "false_alarms": sum(r["divergences"][c][con][j] > 0 for c in cids if not g[c] for r in rs)})
            never = [c for c in bad if tot[c] == 0]
            j5 = BU.index(500)
            pairs = [c for c in bad for r in rs if r["divergences"][c][con][j5] == 0]
            out[f"{subj}|{gen}|{con}"] = {"rows": rows, "never_diverges_in_40000": sorted(never),
                                          "passes_at_500": len(pairs), "of_which_never": sum(c in set(never) for c in pairs)}
    (B / "results/round3/budget_summary.json").write_bytes(json.dumps({"description": __doc__, "settings": out}, indent=1).encode())
    for k, v in out.items():
        print(f"\n{k}  never in 40,000: {len(v['never_diverges_in_40000'])}; passes at 500: {v['passes_at_500']}, of these never: {v['of_which_never']}")
        for r in v["rows"]:
            print(f"  n={r['n']:5} missed={r['missed']:.3f} risk={r['risk']:.3f} [{r['risk_ci'][0]:.2f},{r['risk_ci'][1]:.2f}] cov={r['coverage']:.3f} "
                  f"full={r['full']:.2f} <floor={r['below_floor']:.2f} distinct={r['distinct']:.0f} bound={r['bound']} dist={r['bound_distinct']} FA={r['false_alarms']}")


if __name__ == "__main__":
    main()
