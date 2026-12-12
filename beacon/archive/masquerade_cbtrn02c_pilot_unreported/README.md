# Unreported exploratory pilot: Masquerade CBTRN02C

This folder preserves (with machine-specific home paths replaced by `/path/to`) an exploratory pilot that applied BEACON to the
CardDemo batch program CBTRN02C using the Python reimplementation in
masquerade-cobol (https://github.com/billybillymc/masquerade-cobol, commit 685c484).

**It is not part of any reported result.** It is kept only for transparency.

Why it was excluded:

* The 30 candidates (`masquerade_mutants/`) are separately written
  re-implementations of `post_daily_transactions` (147-line wrappers), not
  controlled source-level mutants of the Masquerade reference `cbtrn02c.py`.
  Even the six "equivalent" controls are rewritten logic, so equivalence and the
  intended defect of each candidate could not be established to the standard of
  the COACTUPC benchmark (single, diff-verifiable source edit per candidate).
* The pilot used its own evaluator code path (`run_experiment_6_masquerade.py`)
  and a budget of 250 inputs, so its numbers are not comparable with the
  reported 500-input COACTUPC experiments.
* The scripts hard-code a machine-specific path to the Masquerade checkout.

A properly constructed second subject program (source-level mutants of the
reference, independently reviewed labels, shared harness) remains future work
and is listed as such in the manuscript.
