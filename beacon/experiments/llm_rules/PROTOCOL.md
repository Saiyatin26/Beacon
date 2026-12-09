# E4: LLM rule extraction validated by BEACON (protocol, frozen before any model call)

Frozen: 2026-12-09, before the first Gemini request. Any later deviation is listed under
"Deviations" at the end of this file and reported in the paper.

## Question (RQ6)
How reliable are business rules that an LLM extracts from legacy COBOL source, and does
BEACON's deterministic validation accept the correct ones and reject the wrong ones?

## Subject
* `sources/COACTUPC.cbl`: AWS CardDemo, commit 59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e
  (sha256 b5bb7d6ccad0..., identical to the copy used in the rest of the study).
* Reference behaviour: the COACTUPC reference model used throughout the study
  (`experiments.benchmark_cases.reference_runner`), i.e. the third-party Python
  reimplementation, not the COBOL program itself.
* CBTRN02C is NOT included. Its inputs are nested batch files (accounts, cross-references,
  category balances, transactions); the rule contract supported by BEACON's extractor is a
  flat field/operator/value condition, which cannot express its rules. This is reported as
  a limitation.

## Models and runs
* gemini-2.5-flash: 5 independent runs. gemini-2.5-pro: 5 independent runs (if the free
  tier allows; completed runs are reported, failed calls are retried, never replaced by
  invented output).
* Same prompt for every run (`prompt.py`, sha256 recorded per call), temperature 1.0,
  JSON response mode. Raw responses are stored unmodified in `raw/`.

## Prompt contract
The model receives the full numbered COBOL source and the study's observation contract
(14 input fields with domains and their COBOL source fields; 12 observed output fields).
It must return up to 12 rules; each rule has 1-3 input conditions
(field, operator in {==, !=, in, not_in, <, <=, >, >=, is_numeric, not_numeric, is_blank, not_blank}, value),
1-3 output consequences (field, operator in {==, !=, contains}, value), and source anchors
(condition line + excerpt, effect line + excerpt).

## BEACON validation (deterministic, applied to every proposed rule)
V1 (well-formedness and source anchoring; mirrors `backend/mining/source_rule_extractor.py`):
reject if a field is outside the contract, an operator is unknown, a value has the wrong
shape, a list is missing, or a cited excerpt does not match the cited COBOL line within
+/-15 lines (whitespace-normalized; substring of >=4 characters), as in the implementation.
V2 (execution-based graduation; Equation 1 of the paper and
`backend/mining/confidence_scorer.py`, `evidence_collector._diversity`, imported unchanged):
validation inputs = the frozen random and Hypothesis suites of seed 12345 (1,000 inputs).
For the inputs that satisfy the rule's conditions (n), run the reference and check the
consequences. k = number of violations, b = pass rate (0 if n = 0),
e = min(n / 50, 1), d = _diversity(satisfying inputs),
c = clip(0.20 e + 0.20 d + 0.60 b - 0.50 min(0.5 k, 1)).
A rule graduates iff k = 0, b >= 0.8 and c >= 0.8 (settings.confidence_threshold).
A rule is ACCEPTED by BEACON iff it passes V1 and graduates in V2.

## Ground truth (independent of the validation inputs)
Truth pool = label pool seed 424242 (20,000 inputs) + frozen random, Hypothesis and Atheris
suites of seeds 12346-12349 (seed 12345 excluded because it is used for validation).
* TRUE: >= 1 pool input satisfies the conditions and none violates a consequence.
* FALSE: >= 1 pool input violates a consequence (a witness input is stored).
* UNTESTED: no pool input satisfies the conditions.
Rules that fail V1 are labelled on the same pool where they are executable; a rule that
cannot be executed at all (malformed) is labelled MALFORMED.

## Mapping to the 8 specification rules
A TRUE rule maps to specification rule RULE_k if >= 90% of its satisfying pool inputs
exercise RULE_k according to `experiments.baselines.classify_input_rules`.

## Outcomes (per model; per run and pooled over runs)
proposed rules; V1 rejections by reason; graduated; TRUE/FALSE/UNTESTED;
false accepted (accepted but FALSE) = wrong rules that slip through;
false rejected (TRUE but not accepted); true accepted; false rejected-correctly;
specification rules recovered by accepted TRUE rules (out of 8); run-to-run variability
(range and mean pairwise Jaccard similarity of recovered specification-rule sets).
No significance tests (5 runs per model are descriptive).

## Deviations
1. Anchor matching (decided while writing the scorer, before any response was inspected):
   the implementation's substring test `line in excerpt` also matches an empty or blank source
   line, so any excerpt would anchor to a blank COBOL line within the window. The scorer
   requires the source line used as a substring to have >= 4 characters, the same length
   condition the implementation already applies to the excerpt. The implementation's
   last-resort search over the whole file is not used; matching is limited to +/-15 lines, as
   frozen above.
2. Interpretation: for unary operators (is_numeric, not_numeric, is_blank, not_blank) any
   supplied value is ignored instead of being treated as a wrong shape, since no value is needed.
4. Models (changed before any rule-extraction response was obtained): gemini-2.5-flash and
   gemini-2.5-pro returned HTTP 404 ("no longer available to new users"), and every Pro model
   (gemini-pro-latest, gemini-3.1-pro-preview) returned HTTP 429 (no free-tier quota). The study
   therefore uses the two free-tier models that responded: gemini-3.5-flash (served by the API as
   modelVersion gemini-3.6-flash; the served version is recorded per call) and
   gemini-3.5-flash-lite, 5 runs each. The failed requests are kept in raw/errors.log.
5. POST-HOC analysis (added after inspecting the first results; exploratory, reported as such):
   the reference model reproduces only part of the COBOL program's validations (13 distinct
   messages on the truth pool), so a rule can be FALSE on the reference while describing COBOL
   behaviour correctly. FALSE rules are split mechanically: REFERENCE_GAP if a MESSAGE consequence
   (== or contains) quotes text that occurs in COACTUPC.cbl but is never produced by the reference
   on the truth pool; WRONG otherwise. The primary labels (TRUE/FALSE/UNTESTED) are unchanged.
3. Absent input fields take the defaults that `reference_runner` applies (e.g. FROM_PROGRAM =
   COMEN01C), and values are compared after stripping whitespace, as the reference does
   (EIBAID upper-cased).
6. POST-HOC follow-up (designed and run after the main results; exploratory, reported as such):
   unconstrained-field augmentation, `augment_followup.py`. For every executable rule, the
   validation inputs that satisfy its conditions are copied, and in each copy one bounded input
   field that the rule does not constrain is set to each value of its domain as declared in the
   observation contract given to the model: EIBCALEN boundaries {0, 32767}, EIBAID
   {ENTER, PF3, PF5, PF12}, ACTION {'', S, E, N, C, L, F}. The rule is re-graduated with
   Equation 1 unchanged on the original plus augmented satisfying inputs. The method is applied
   identically to every rule and uses no ground-truth information. The primary results above
   are unchanged; the follow-up is reported separately.
