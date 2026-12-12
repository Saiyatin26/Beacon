"""Draws Supplementary Figure S13: aggregation rules for R and Q.

Pure arithmetic (no experimental data). Usage: python experiments/make_figure_s13.py figures/figure_s13.pdf
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

plt.rcParams.update({"font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 10})

x = np.linspace(0.0, 1.0, 401)


def rules(r, q):
    with np.errstate(divide="ignore", invalid="ignore"):
        harm = np.where((r + q) > 0, 2 * r * q / (r + q), 0.0)
    return [
        (r * q, dict(color="#1f5fa8", lw=1.8, ls="-"), r"product $R\times Q$ (BEACON)"),
        (np.minimum(r, q), dict(color="#777777", lw=1.4, ls="-"), r"min$(R,Q)$"),
        (np.sqrt(r * q), dict(color="#e07020", lw=1.4, ls="--"), "geometric mean"),
        ((r + q) / 2, dict(color="#2e8b3e", lw=1.4, ls="-."), "arithmetic mean"),
        (harm, dict(color="#6a4c9c", lw=1.6, ls=":"), "harmonic mean"),
    ]


fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
panels = [(axes[0], rules(np.full_like(x, 0.95), x), r"(a) $R=0.95$, varying $Q$", r"Evidence quality $Q$"),
          (axes[1], rules(x, np.full_like(x, 0.50)), r"(b) $Q=0.50$, varying $R$", r"Raw agreement $R$")]
for ax, curves, title, xlabel in panels:
    for y, style, label in curves:
        ax.plot(x, y, label=label, **style)
    ax.axhline(0.70, color="#c0392b", lw=1.0, ls=":")
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(0.0, 1.03)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Aggregate score")
    ax.spines[["top", "right"]].set_visible(False)
axes[0].text(0.02, 0.715, r"$\Theta=0.70$", color="#c0392b", fontsize=9)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, fontsize=8.5,
           handlelength=2.2, columnspacing=1.2)
fig.tight_layout(rect=(0, 0.09, 1, 1))
fig.savefig(sys.argv[1])
fig.savefig(sys.argv[1].replace(".pdf", ".png"), dpi=150)
