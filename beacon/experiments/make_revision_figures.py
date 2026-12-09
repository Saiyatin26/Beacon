"""Figures for the revision experiment, generated only from results/revision/summary/revision_summary.json."""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import revision_config as C  # noqa: E402

S = json.loads((C.SUMMARY_DIR / "revision_summary.json").read_text(encoding="utf-8"))
C.FIG_DIR.mkdir(parents=True, exist_ok=True)
STRATS = list(C.STRATEGIES)
LABEL = {"random": "Random (B1)", "hypothesis": "Hypothesis (B2)", "atheris": "Atheris (B3)"}
COL = {"output_only": "#4C72B0", "beacon": "#DD8452"}
plt.rcParams.update({"font.family": "serif", "font.size": 8})

# ---- Figure A: recall and false certification per strategy x evaluator (seed mean, min-max bars)
fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.7), sharey=False)
for ax, (key, title, denom_note) in zip(axes, [
        ("recall", "Recall", "of 60"), ("fcr", "False certification", "of 60"),
        ("ic_rate", "Insufficient coverage", "of 76")]):
    x = np.arange(len(STRATS))
    for j, ev in enumerate(["output_only", "beacon"]):
        d = [S["seed_summary"][st][ev][key] for st in STRATS]
        mean = np.array([v["mean"] for v in d]) * 100
        lo = mean - np.array([v["min"] for v in d]) * 100
        hi = np.array([v["max"] for v in d]) * 100 - mean
        ax.bar(x + (j - 0.5) * 0.36, mean, 0.36, yerr=[lo, hi], capsize=2, color=COL[ev],
               label="Output-only" if ev == "output_only" else "Full BEACON")
    ax.set_xticks(x)
    ax.set_xticklabels([LABEL[s].split(" ")[0] for s in STRATS])
    ax.set_title(f"{title} (% {denom_note})", fontsize=9)
    ax.set_ylim(0, 100)
    ax.grid(axis="y", lw=0.3)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, frameon=False, loc="lower center", ncol=2)
fig.tight_layout(rect=(0, 0.08, 1, 1))
fig.savefig(C.FIG_DIR / "fig_revision_rates.pdf")
fig.savefig(C.FIG_DIR / "fig_revision_rates.png", dpi=200)

# ---- Figure B: per-defect detection (fraction of the 5 seeds, output-only) by generator
pd = S["per_defect"]
defs = [c for c in pd if pd[c]["ground_truth"] == "DEFECTIVE"]
mat = np.array([[pd[c][st]["detected_seed_fraction"] for st in STRATS] for c in defs])
order = np.lexsort(tuple(-mat[:, k] for k in reversed(range(mat.shape[1]))))
fig, ax = plt.subplots(figsize=(7.2, 2.6))
im = ax.imshow(mat[order].T, aspect="auto", cmap="Blues", vmin=0, vmax=1)
ax.set_yticks(range(len(STRATS)))
ax.set_yticklabels([LABEL[s] for s in STRATS], fontsize=8)
ax.set_xticks(range(len(defs)))
ax.set_xticklabels([defs[i].replace("DEF_", "") for i in order], rotation=90, fontsize=6.5,
                   family="monospace")
ax.set_xticks(np.arange(-0.5, len(defs), 1), minor=True)
ax.set_yticks(np.arange(-0.5, len(STRATS), 1), minor=True)
ax.grid(which="minor", color="white", linewidth=0.4)
ax.tick_params(which="minor", length=0)
ax.set_xlabel("Defective candidate (sorted by detection pattern)", fontsize=7.5)
cb = fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01)
cb.set_label("seeds detected / 5", fontsize=7)
cb.ax.tick_params(labelsize=7)
fig.tight_layout()
fig.savefig(C.FIG_DIR / "fig_revision_detection_map.pdf")
fig.savefig(C.FIG_DIR / "fig_revision_detection_map.png", dpi=200)
print("figures written to", C.FIG_DIR)
