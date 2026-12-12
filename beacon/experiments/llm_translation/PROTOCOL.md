# LLM translation case study (COBOL CBTRN02C to Python)
Frozen: 2026-12-12, before the first model request. Later changes are listed under "Deviations".

Question: what does BEACON report, compared with output-only differential testing, on programs
that a language model translated from COBOL, when the reference is the COBOL program itself?

Reference: the unmodified `CBTRN02C.cbl` (CardDemo commit 59cc6c2) compiled with GnuCOBOL 3.1.2
and run on real indexed files (`experiments/cobol_reference`). Only the abend service CEE3ABD is
replaced by a stand-in.

Candidates: one translation per model call, fixed prompt (`prompt.py`), temperature 1.0, every
response kept in `raw/`. Five runs for each of the two models of the rule study (E4): gemini-3.5-flash and
gemini-3.5-flash-lite. The code is
used as returned; no repair and no second attempt. A response without runnable code is recorded as
"not runnable" and is not replaced. The third-party Python port (masquerade-cobol) is an extra candidate.

Inputs: the frozen CBTRN02C suites of the second subject (random and Hypothesis, 500 inputs, seeds
12345 to 12349), restricted to inputs that COBOL can represent (no two keys that differ only in
trailing blanks). A candidate exception is counted as a mismatch with an execution error.

Contracts: O0 (counts, return code, reject codes, balances) and O1 (full file state).

Ground truth: a candidate is DEFECTIVE if it differs from COBOL under O1 on any input of the pool (the five
random and five Hypothesis suites and 4,000 boundary and 4,000 Hypothesis inputs with label seed 777777). Otherwise
it is "no difference found". Differences that appear only when a value overflows its PICTURE are
reported separately, because they need amounts at the limit of the field.

Evaluators: output-only, the BEACON engine (`CertificationEngine`), and simple gates without a score.

Analysis: descriptive. Number of defective translations, how many each evaluator certifies under
O0 and O1, and the causes of the differences, read from the source code.

## Deviations
1. The label pool (4,000 boundary and 4,000 Hypothesis inputs) differed slightly between two processes,
   because Hypothesis also draws constants from the loaded modules. It was therefore frozen in
   `datasets/test_inputs_subject2/round3_pool.json.gz` and all comparisons were rerun. No label changed.
2. Text returned by a candidate is padded to its PICTURE width, and reject descriptions are compared
   without trailing blanks, because the interface leaves this open (decided before the first evaluation).
