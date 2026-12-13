"""Main-text figure of the budget study, drawn only from results/round3/budget_summary.json."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

B = Path(__file__).resolve().parents[1]
S = json.loads((B / "results/round3/budget_summary.json").read_text(encoding="utf-8"))["settings"]
INK, MUTED = "#222222", "#666666"
CON = {"narrow": ("#2a78d6", "narrow contract"), "extended": ("#c2571a", "extended contract")}
GEN = {"random": ("-", "o", "random"), "hypothesis": ("--", "s", "Hypothesis")}
plt.rcParams.update({"font.family": "serif", "font.size": 8, "pdf.fonttype": 42, "axes.edgecolor": MUTED,
                     "xtick.color": INK, "ytick.color": INK})
fig, ax = plt.subplots(1, 3, figsize=(7.2, 2.35), sharey=True)
for a, subj, t in zip(ax, ("COACTUPC", "CBTRN02C"), ("(a) Missed defects, COACTUPC", "(b) Missed defects, CBTRN02C")):
    for c, (col, cn) in CON.items():
        for g, (ls, m, gn) in GEN.items():
            r = S[f"{subj}|{g}|{c}"]["rows"]
            a.plot([x["n"] for x in r], [100 * x["missed"] for x in r], ls, marker=m, ms=3.6, lw=1.4, color=col,
                   mec="white", mew=0.5, label=f"{gn}, {cn}")
    a.set_title(t, fontsize=8.5, color=INK)
for subj, shade in (("COACTUPC", "#222222"), ("CBTRN02C", "#8a8a8a")):
    for g, (ls, m, gn) in GEN.items():
        r = S[f"{subj}|{g}|narrow"]["rows"]
        ax[2].plot([x["n"] for x in r], [100 * x["coverage"] for x in r], ls, marker=m, ms=3.6, lw=1.4, color=shade,
                   mec="white", mew=0.5, label=f"{gn}, {subj}")
ax[2].set_title("(c) Rule coverage of the suite", fontsize=8.5, color=INK)
for a in ax:
    a.set_xscale("log")
    a.set_xticks([10, 100, 1000])
    a.set_xticklabels(["10", "100", "1000"])
    a.set_ylim(0, 103)
    a.set_xlabel("Inputs per suite")
    a.grid(axis="y", lw=0.3, color="#dddddd")
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
ax[0].set_ylabel("Percent")
h, l = ax[0].get_legend_handles_labels()
fig.legend(h, l, frameon=False, loc="lower center", ncol=4, fontsize=7, bbox_to_anchor=(0.5, -0.01), columnspacing=1.2)
ax[2].legend(frameon=False, fontsize=6.5, loc="lower right")
fig.tight_layout(rect=(0, 0.07, 1, 1))
for e in ("pdf", "png"):
    fig.savefig(B / "results/round3" / f"fig_budget.{e}", dpi=200)
