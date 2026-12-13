# BEACON revision experiment: independent differential-testing baselines

This package reproduces the revision experiment, which compares BEACON with three
independent input generators on the COACTUPC benchmark:

* **B1** random generation
* **B2** property-based testing (Hypothesis)
* **B3** coverage-guided fuzzing (Atheris/libFuzzer)

It also includes:

* coverage and cost measurements
* Hypothesis counterexample shrinking
* an observation-contract diagnostic that attributes each originally false-certified defect

> **Provenance.** This package was assembled for the revised manuscript. It was **not**
> available when the earlier version of the paper was submitted. Earlier results
> (results/01_* … 05_*) are produced by `run_all.sh`. The revision experiment lives
> entirely under the paths listed below.

## Design

**Benchmark**

* 76 COACTUPC candidates: 60 seeded defects and 16 equivalent controls.
* Python reference: `data/staged_sources/modern/coactupc.py`, SHA-256 recorded in `results/revision/environment.json`.
* Seeds: 12345–12349.
* Each suite holds 500 valid inputs. B1 and B2 do not depend on the candidate, so all
  76 candidates share one suite per seed; B1 and B2 keep repeated inputs as drawn (mean
  288 and 443 distinct inputs). B3 runs one campaign per candidate and seed and selects
  500 distinct inputs.

**Valid input.** An input is valid when it satisfies the shared 14-field input contract
(`src/baselines/input_contract.py`) and the reference executes it without raising.

**Paired evaluators.** For each suite, the candidate and the reference are executed once
on identical inputs (`run_paired_execution.py`). The same trace is then judged by:

* **Output-only differential testing**: NOT_CERTIFIED on any divergence in the
  12-field observation contract, otherwise CERTIFIED.
* **Full BEACON** (`evaluate_m4_full_beacon`, unchanged).
  * Policy: θ = 0.90, minimum coverage 0.80, minimum reliability 0.90.
  * Verdicts: CERTIFIED, NOT_CERTIFIED or INSUFFICIENT_COVERAGE.

Any difference between the two evaluators is therefore due to the evaluator, not the inputs.

**Generators**

| Strategy | Module | How valid inputs are obtained |
|---|---|---|
| B1 random | `src/baselines/random_strategy.py` | Unchanged original generator; suites are byte-identical to the original study |
| B2 Hypothesis | `src/baselines/hypothesis_strategy.py` | Typed composite strategy (`Phase.generate`, no example database), `@seed(s)` |
| B3 Atheris | `src/baselines/atheris_fuzz.py` | Fixed campaign of 100,000 raw libFuzzer executions with coverage feedback over the reference, the candidate and the data module; invalid raw inputs are counted and discarded; the suite is the valid coverage corpus, then a seeded sample of the other distinct valid inputs, up to 500 |

**Unit of analysis.**

* Per-seed results are reported separately. Seeds are never pooled.
* Candidate-level results use a majority verdict over the five seeds.
* Intervals are Wilson 95% intervals.
* Paired comparisons (evaluator vs evaluator on the same suite, and generator vs
  generator) use exact McNemar tests.

Ground-truth labels are never passed to an evaluator. They are used only by `analyze_revision.py`.

## Environment

* Linux or WSL2 (required for Atheris), Python 3.12.3.
* The frozen run used Ubuntu on WSL2. The exact environment is in `results/revision/environment.json`.

```bash
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-experiments.txt
```

B1, B2 and all analysis also run on Windows and macOS:

```bash
python experiments/run_all.py --no-atheris
```

That command omits the B3 rows.

## Reproduce everything

`bash run_all.sh` runs every experiment in order: the first-round experiments, the mechanism
experiments and design analysis, and then `experiments/run_all.py`. The commands below run only the
independent-generator study, the second subject and RQ6.

```bash
cd beacon
python experiments/run_all.py                      # serial: Atheris alone takes about 70 min
ATHERIS_WORKERS=11 python experiments/run_all.py   # setting of the frozen run: about 18 min in total
```

Individual steps, in order:

| Step | Script | Output |
|---|---|---|
| Generate B1 suites | `experiments/run_random.py` | `datasets/test_inputs/random/<case>/seed_<s>.json` |
| Generate B2 suites | `experiments/run_hypothesis.py` | `datasets/test_inputs/hypothesis/...` |
| Generate B3 suites | `experiments/run_atheris.py --force` | `datasets/test_inputs/atheris/...` (with campaign statistics) |
| Paired execution | `experiments/run_paired_execution.py` | `results/revision/raw/traces/<strategy>/seed_<s>.json` |
| Output-only verdicts | `experiments/run_output_only.py` | `results/revision/raw/evaluations/output_only.json` |
| BEACON verdicts and certificates | `experiments/run_beacon.py` | `results/revision/raw/evaluations/beacon.json`, `raw/certificates/` |
| Coverage | `experiments/run_coverage.py` | `results/revision/raw/coverage.json` |
| Shrinking | `experiments/run_hypothesis.py --shrink` | `results/revision/raw/hypothesis_shrinking.json` |
| Freeze extended-input Hypothesis suites (I2) and the 20,000-input label pool | `experiments/generate_extended_suites.py` | `datasets/test_inputs/hypothesis_extended/` |
| Observation and label diagnostic | `experiments/run_observation_diagnostic.py` | `results/revision/raw/observation_diagnostic.json` |
| E1: both evaluators under the extended observation contract | `experiments/run_extended_observation.py` | `results/revision/raw/extended_observation/` |
| E3: tuned Atheris (B3-T) | `experiments/run_atheris_tuned.py` | `datasets/test_inputs/atheris_tuned/`, `results/revision/raw/atheris_tuned/` |
| Round-2 statistics | `experiments/analyze_round2.py` | `results/revision/summary/round2_summary.json` |
| Second subject CBTRN02C (mutants, controls, labels, comparison) | `experiments/subject2/s2_*.py` (see below) | `results/subject2/`, `datasets/test_inputs_subject2/` |
| Statistics and tables | `experiments/analyze_revision.py` | `results/revision/summary/` |
| Figures | `experiments/make_revision_figures.py` | `figures/revision/` |
| E4 (RQ6): LLM rule extraction validated by BEACON (re-evaluates stored responses; no key needed) | `experiments/llm_rules/evaluate_llm_rules.py` | `results/llm_rules/summary.json`, `rules_evaluated.json` |
| E4 follow-up (post hoc): unconstrained-field augmentation of the validation inputs | `experiments/llm_rules/augment_followup.py` | `results/llm_rules/followup_augmented_summary.json`, `followup_augmented_rules.json` |

Each suite file records its SHA-256 digest. The evaluators refuse a trace whose digest
does not match the suite. `results/revision/MANIFEST.json` lists SHA-256 hashes for
every generated file.

## Manuscript map

| Manuscript item | File |
|---|---|
| Supplementary Table S-I.7 (budget and configuration) | `results/revision/environment.json`, `experiments/revision_config.py` |
| Supplementary Table S6: mechanism experiments EXP-01 to EXP-08 | `benchmarks/evidence_scoring_experiments.json` (`scripts/run_inventive_step_experiments.py`) |
| Supplementary Tables S7, S8, S9, S-D.1 and S-H.2, and the numbers behind Figures S6 to S13 | `results/design_analysis.json` (`experiments/design_analysis.py`) |
| Supplementary Figure S13 | `experiments/make_figure_s13.py` |
| Supplementary Figure S14 | `results/03_sufficiency/curves.json` |
| Supplementary Figure S15 | `results/05_scaling/table23_scaling.json`, `table24_stage_breakdown.json` |
| Table 4: benchmark and defect profile | `results/01_benchmark/table13_benchmark_profile.json` |
| Table 5: confusion matrix | `results/01_benchmark/table15_confusion.json` |
| Supplementary Table S-I.6: method comparison | `results/02_baselines/table16_method_comparison.json` |
| Supplementary Table S-F.1: case-level results | `results/01_benchmark/table14_case_results.json` |
| Supplementary Table S-H.3: results by defect category | `results/01_benchmark/table17_by_category.json` |
| Supplementary Table S-H.8: evidence sufficiency | `results/03_sufficiency/table18_sufficiency_by_coverage.json` |
| Supplementary Table S-H.4: verdict transitions | `results/03_sufficiency/table19_verdict_transitions.json` |
| Supplementary Table S-H.9: component ablation | `results/04_ablation/table20_ablation.json` |
| Supplementary Table S11: benchmark-level weight sensitivity | `results/04_ablation/table21_weight_sensitivity.json` |
| Supplementary Table S-H.5: integrity tampering | `results/04_ablation/table22_integrity_tampering.json` |
| Supplementary Table S-H.6: runtime and memory scaling | `results/05_scaling/table23_scaling.json` |
| Supplementary Table S12: runtime by stage | `results/05_scaling/table24_stage_breakdown.json` |
| Table 6: generator outcomes (recall, false certification, controls, coverage, distinct inputs, cost) | `results/revision/summary/table10_rows.tex` |
| Table 7: output-only vs BEACON on identical suites (engine verdicts) | `results/round3/policies.json` (stand-alone evaluator: `results/revision/summary/table11_rows.tex`) |
| Supplementary Table S-H.11: attribution of the 15 originally false-certified defects | `results/revision/summary/table_attribution_rows.tex` |
| Supplementary Table S-E.1: per-seed results | `results/revision/summary/tableS_per_seed_rows.tex` |
| BEACON insufficient-coverage reasons (all G5 on Atheris suites) | `revision_summary.json` → `beacon_insufficient_coverage_reasons` |
| All numbers quoted in the text | `results/revision/summary/revision_summary.json` |
| Supplementary Figure S-H.2 | `figures/revision/fig_revision_detection_map.pdf` |
| Table 8: both evaluators under the extended observation contract | `results/revision/summary/round2_summary.json` → `E1_extended_observation` |
| Supplementary Table S-I.8: original vs tuned Atheris | `round2_summary.json` → `E3_atheris_tuned`, `E3_suite_metrics`; `results/revision/raw/atheris_tuned/evaluations.json` |
| Supplementary Table S-H.7: setup of the two subjects | `experiments/subject2/candidates/manifest.json`, `candidates/controls_manifest.json`, `experiments/subject2/ground_truth.json` |
| Table 9: CBTRN02C results | `results/subject2/summary/subject2_summary.json`; BEACON columns: `results/round3/policies.json` |
| Table 10 and Supplementary Table S-G.3: LLM rule extraction (RQ6) | `results/llm_rules/summary.json` (per rule: `rules_evaluated.json`) |
| Supplementary Tables S-G.1 and S-G.2: per-seed B3-T and CBTRN02C | `results/revision/summary/tableS_tuned_rows.tex`, `results/subject2/summary/tableS_subject2_rows.tex` |

| Figure 3: budget study | `results/round3/budget_summary.json` (`experiments/round3_figure.py`) |
| Supplementary Table S-I.1: decision policies (output-only, gates first, engine, simple gates) | `results/round3/policies.json` |
| Supplementary Tables S-I.2 and S-I.3: budget study and dependent defects | `results/round3/budget_summary.json`, `sensitivity.json` |
| Observation coverage (Section 7.5) | `results/round3/observation.json` |
| Supplementary Table S-I.4: published port vs COBOL | `results/round3/port_vs_cobol.json` |
| Table 11 and Supplementary Table S-I.5: LLM translations vs COBOL (RQ7) | `results/llm_translation/summary.json`, `raw.json` |

The file names `table10_rows.tex` and `table11_rows.tex` follow the numbering in the
revision plan, not the manuscript.

## Main results (candidate-level majority over five seeds)

The BEACON columns in this section come from the stand-alone evaluator of rounds 1 and 2,
which tests the gates before the mismatch gate. The manuscript reports the certification
engine's verdicts (round 3 below): Atheris 29 / 24 / 15 / 2 here, 77 / 16 / 0 in every
CBTRN02C row under O0, and the O1 detections equal output-only testing.

| Generator | Output-only: detected / FC / controls | BEACON: detected / FC / controls / IC |
|---|---|---|
| B1 random | 45 / 15 / 16 | 45 / 15 / 16 / 0 |
| B2 Hypothesis | 45 / 15 / 16 | 45 / 15 / 16 / 0 |
| B3 Atheris | 29 / 31 / 16 | 27 / 24 / 15 / 2 |

Under BEACON on B3 suites, 8 defects have no majority outcome (their seeds split between
TP, FC and IC). The two IC candidates are one defect and one control.

* BEACON never detected a defect that output-only testing missed. On B3 suites, gate G5
  (rule coverage below 0.80) fired in 67 of 380 candidate–seed evaluations, 47 of them
  in seed 12347.
* Observation diagnostic: with the extended observation contract, detection rises from
  45 to 55 (random), 55 (Hypothesis) and 59 (extended Hypothesis) of 60. The only
  defect never detected is DEF_TX_09, the suspected equivalent mutant.
* Label check: 16 controls plus DEF_TX_09, each on 30,000 inputs, gave zero divergences
  and zero errors.

## Second-round experiments

| Experiment | Result (candidate-level majority) |
|---|---|
| E1: both evaluators under the extended observation contract | OO detected: random 55, Hypothesis 55, Atheris 39, extended-input Hypothesis 59 of 60. BEACON is identical except on Atheris suites (36 detected, 15 FC, 2 IC). |
| E3: tuned Atheris B3-T (400,000 raw executions, printable decoder, `experiments/atheris_coactupc.dict`) | OO 46/60 [64.6, 85.6], 14 FC, 16/16 controls, branch coverage 82.7%, 0% invalid raw inputs. BEACON gives the same majority verdicts. G5 abstained in 28 of 380 evaluations: 5 FC avoided, 16 TP hidden, 7 controls not accepted. |

B3-T campaigns ran concurrently with the subject-2 run on the same machine, so their
wall-clock time (mean 114 s) is not comparable with the B3 timings.

## Post-run changes (frozen data unchanged)

After the frozen WSL run, these files were changed. No raw trace, suite or verdict was
regenerated.

* `analyze_revision.py` gained an `I0|O1` column in the attribution rows.
* `make_revision_figures.py` got a layout fix (titles and legend).
* The generator label string in `src/baselines/atheris_fuzz.py` was corrected. The frozen
  B3 suite files still carry the old label, `"libFuzzer, instrument_all,
  reference+candidate coverage"`. Instrumentation in fact covered the reference, the
  candidate and the shared data module, as documented above.

The analysis and figures were then rerun on the frozen raw data. `revision_summary.json`
and the Table 9, 10 and per-seed rows were byte-identical to the frozen run. The
manifest was regenerated.

## Second subject: CardDemo CBTRN02C (`experiments/subject2/`)

**Benchmark**

* Reference: masquerade-cobol Python reimplementation of the batch posting job
  (`data/staged_sources/modern/cbtrn02c.py`, same commit as COACTUPC, import fallback only).
* 102 mutants from seven operators (ROR, AOR, ASR, LCR, COI, CRP, SDL) applied to the two
  procedure-division functions, with no sampling or selection and syntactic duplicates
  removed (`s2_mutate.py` → `candidates/MUT_*.py`, `candidates/manifest.json`).
* 10 controls: the unmodified reference and nine semantics-preserving refactorings
  (`s2_controls.py`).

**Ground truth**, fixed before the comparison:

* A candidate is DEFECTIVE if some contract-valid input makes its full-state observation
  differ from the reference's, or makes it raise.
* `s2_label.py` runs every candidate on a 30,000-input label pool: 20,000 rule-boundary
  batches and 10,000 Hypothesis batches, with a seed that no compared suite uses.
* Survivors are argued by hand in `s2_ground_truth.py`.
* Result: 93 DEFECTIVE and 19 EQUIVALENT (10 controls, 9 equivalent mutants).
* `python s2_label.py --verify` re-checks every label without the pool: each defective
  label reproduces from its recorded witness, and each equivalent label carries an argument.

**Comparison** (`s2_run.py`, `s2_analyze.py`)

* B1, B2 and B3 with 500 valid inputs per suite and seeds 12345–12349.
* Atheris: 100,000 raw executions per campaign, maximum length 512.
* Both evaluators, under contract O0 (masquerade's adapter output) and O1 (full state).

| Contract | Generator | OO detected / FC | BEACON detected / FC / IC | Equivalent accepted |
|---|---|---|---|---|
| O0 | random, Hypothesis, Atheris | 77 / 16 (each) | 60 / 16 / 17 (each) | 19/19 |
| O1 | random | 91 / 2 | 74 / 2 / 17 | 19/19 |
| O1 | Hypothesis | 92 / 1 | 75 / 1 / 17 | 19/19 |
| O1 | Atheris | 90 / 3 | 73 / 3 / 17 | 19/19 |

The certification decisions (certified or not) of the two evaluators are identical in all
3,360 candidate–seed evaluations. Every IC is gate G2 on a defect that raises exceptions,
which output-only testing reports as NOT_CERTIFIED. The Hypothesis and Atheris timings were
measured while the B3-T run shared the machine, so they are not comparable with the B3
timings.

## LLM rule extraction (RQ6, `experiments/llm_rules/`)

Two free-tier Gemini models (gemini-3.5-flash, served as gemini-3.6-flash, and
gemini-3.5-flash-lite; temperature 1.0; five runs each; December 2026) extracted rules from
the full COACTUPC COBOL source (`sources/COACTUPC.cbl`, CardDemo commit 59cc6c2). BEACON then
validated every rule deterministically: V1 checks well-formedness and the COBOL line anchors,
and V2 executes the rule on the reference over the seed-12345 random and Hypothesis suites and
applies the graduation rule of Equation 1, using the implementation's own weights, diversity
measure and threshold. Correctness is judged on a separate pool of 83,262 distinct inputs.

* `PROTOCOL.md`: frozen before the first call, with every deviation listed (Gemini 2.5 and Pro
  models were unavailable on the free tier; one post-hoc analysis is marked as such).
* `prompt.py`: the fixed prompt. `run_llm_rules.py`: calls the API; the key is read from
  `GEMINI_API_KEY` and never stored. `raw/`: unmodified responses and the failed requests
  (`errors.log`).
* `evaluate_llm_rules.py`: reproduces every reported number from `raw/` without an API key.
  New calls will return different rules.

Result: 106 rules proposed, 13 malformed, 13 TRUE, 80 FALSE (45 wrong, 35 quoting COBOL
messages the reference does not implement). BEACON accepted 20 (12 TRUE, 8 FALSE) and rejected
72 of the 80 FALSE rules. The 8 accepted FALSE rules are one rule ("PF5 with ACTION = N
commits") without the first-entry guard; its counterexamples (0.8% of its inputs) were not in
the validation suite. A post-hoc follow-up (`augment_followup.py`, PROTOCOL.md deviation 6)
re-validated every rule after varying each bounded input field the rule does not constrain
over its declared domain: all 8 FALSE acceptances were rejected (every counterexample had
EIBCALEN = 0) and all 12 TRUE acceptances were kept. CBTRN02C was not used, because its nested batch inputs cannot be
expressed in the flat rule contract.

## Round 3: evidence measures and real translations (RQ2, RQ7)

`bash experiments/round3_run_all.sh` (Linux or WSL2 with GnuCOBOL 3.1.2) runs, in order:

| Step | Script | Output |
|---|---|---|
| Replay of all 6,780 evaluations under output-only, gates-first, engine and simple-gate policies | `round3_policies.py` | `results/round3/policies.json` |
| Observation coverage of the contracts | `round3_observation.py` | `results/round3/observation.json` |
| Budget study: seeds 20001-20020, nested prefixes of 2,000 inputs | `round3_budget.py`, `round3_budget_analyze.py` | `results/round3/budget_raw.json`, `budget_summary.json` |
| Dependent defects, break-even cost ratios | `round3_sensitivity.py` | `results/round3/sensitivity.json` |
| Figure 3 | `round3_figure.py` | `results/round3/fig_budget.pdf` |
| Compile the unmodified CBTRN02C | `cobol_reference/build.sh` | binaries in `$COBOL_BIN` |
| Published port vs COBOL, with the two repairs | `cobol_reference/port_vs_cobol.py` | `results/round3/port_vs_cobol.json` |
| Extract, run and judge the ten stored LLM translations | `llm_translation/extract.py`, `evaluate.py`, `verdicts.py` | `results/llm_translation/raw.json`, `summary.json` |
| Manifest | `round3_manifest.py` | `results/round3/MANIFEST.json` |

`llm_translation/PROTOCOL.md` was frozen before the first request and lists the two deviations.
New translations can be requested with `llm_translation/run_translation.py` (needs
`GEMINI_API_KEY`); they will differ from the stored ones. Hypothesis output depends on the
modules loaded in the process, so the separate pool is frozen to
`datasets/test_inputs_subject2/round3_pool.json.gz`; a repeated budget run of seed 20001 gave
identical counts.

## Reproducibility of the Hypothesis suites

Hypothesis output for a fixed `@seed` is stable only within an identical process
history. Generating several suites in one process, or after other Hypothesis runs, can
change the examples drawn. In the first version of the diagnostic, the extended-input
suites (I2) were regenerated in-process and were therefore not byte-reproducible.

They are now generated once, one fresh interpreter per seed
(`generate_extended_suites.py`), and frozen to
`datasets/test_inputs/hypothesis_extended/seed_<s>.json` with their digests. Two
independent generations gave identical digests. The 20,000-input label pool (seed
424242) is frozen the same way. `run_observation_diagnostic.py` and
`run_extended_observation.py` load the frozen files and never regenerate them. Both
were rerun on the frozen suites, and the manuscript reports the rerun values.

The B2 suites (`run_hypothesis.py`) were always generated once and frozen to disk, so
the primary results were not affected.

## Notes on labels

* **Observation diagnostic.** `run_observation_diagnostic.py` crosses input generators
  (random, Hypothesis, Hypothesis over an extended input contract) with observation
  contracts (the 12 reported fields vs an extended contract with result records,
  persisted repository state and the commarea). It separates defects that are
  missed because of inputs from those missed because their effect is unobserved.
* **Equivalent controls.** All 16 controls showed no divergence under any generator
  or contract, including a label check on 30,000 additional inputs.
* **DEF_TX_09 is a suspected equivalent mutant.** Its edit
  (`result.commarea = None`) is overwritten on every path, and no generator or
  contract found a difference. It keeps its original label in all tables. Its effect
  on the rates is discussed in the manuscript.
* **Second benchmark.** CBTRN02C is evaluated with a new mutant benchmark (next
  section). An earlier exploratory pilot with 30 separately written candidates remains
  excluded. See `archive/masquerade_cbtrn02c_pilot_unreported/README.md`.

## Licence

* Apache-2.0 (`LICENSE`).
* Third-party material and the MIT notice of masquerade-cobol are listed in `NOTICE` and `third_party_licenses/`.

## Note on two archived equivalent controls

The source files of the controls `EQUIV_03` and `EQUIV_06` differ from the versions recorded in the
archived first-round files (`results/review_sheet.csv`, `results/ground_truth.json`,
`results/01_benchmark/table14_case_results.json`): the operator, description and SHA-256 recorded there
describe earlier versions. The archived files are kept unchanged. Rerunning the benchmark preparation
and experiments 1 and 2 on the current files gives the same scores and verdicts for all 76 cases; only
timestamps, run times, the wording of the verdict reason and this metadata change.
