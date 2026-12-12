"""Writes the LaTeX rows of Supplementary Tables S-G.1 (tuned Atheris, B3-T) and S-G.2
(second subject CBTRN02C), per seed, from the round-2 summary files.

    python experiments/make_round2_supplement_rows.py
Outputs results/revision/summary/tableS_tuned_rows.tex and
results/subject2/summary/tableS_subject2_rows.tex.
"""
from __future__ import annotations

import json
from pathlib import Path

import revision_config  # noqa: F401  (puts the package root on sys.path)
from experiments.metrics import wilson_ci

BEACON = Path(__file__).resolve().parent.parent
EV_NAME = {"output_only": "Output-only", "beacon": "BEACON"}


def pct_ci(k: int, n: int) -> str:
    lo, hi = wilson_ci(k, n)
    return f"{100 * k / n:.1f} [{100 * lo:.1f}, {100 * hi:.1f}]"


def tuned_rows() -> str:
    r = json.loads((BEACON / "results/revision/summary/round2_summary.json").read_text(encoding="utf-8"))
    out = []
    for con, cname in (("primary", "12 fields"), ("extended", "Extended")):
        for ev in ("output_only", "beacon"):
            for seed, v in sorted(r["E3_atheris_tuned"][con][ev]["per_seed"].items()):
                out.append(f"{cname} & {EV_NAME[ev]} & {seed} & {v['TP']} & {pct_ci(v['TP'], 60)} & {v['FC']} & "
                           f"{pct_ci(v['FC'], 60)} & {v['TN']}/16 & {v['IC']} \\\\")
        out.append("\\midrule")
    return "\n".join(out[:-1]) + "\n"


def s2_rows() -> str:
    s = json.loads((BEACON / "results/subject2/summary/subject2_summary.json").read_text(encoding="utf-8"))
    nd, ne = s["n_defective"], s["n_equivalent"]
    out = []
    for con in ("O0", "O1"):
        for st, sname in (("random", "Random"), ("hypothesis", "Hypothesis"), ("atheris", "Atheris")):
            for ev in ("output_only", "beacon"):
                for seed, v in sorted(s["per_seed"][con][ev][st].items()):
                    out.append(f"{con} & {sname} & {EV_NAME[ev]} & {seed} & {v['TP']} & {pct_ci(v['TP'], nd)} & "
                               f"{v['FC']} & {v['TN']}/{ne} & {v['IC']} \\\\")
            out.append("\\midrule")
    return "\n".join(out[:-1]) + "\n"


if __name__ == "__main__":
    a = BEACON / "results/revision/summary/tableS_tuned_rows.tex"
    b = BEACON / "results/subject2/summary/tableS_subject2_rows.tex"
    a.write_text(tuned_rows(), encoding="utf-8")
    b.write_text(s2_rows(), encoding="utf-8")
    print(a, b)
