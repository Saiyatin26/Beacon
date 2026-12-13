#!/usr/bin/env bash
# Round 3 (RQ2 and RQ7): decision policies, observation coverage, budget study, COBOL reference and
# LLM translations. Linux or WSL2 with GnuCOBOL 3.1.2 (cobc) and its indexed-file handler.
# Run from beacon/: bash experiments/round3_run_all.sh
set -e
python experiments/round3_policies.py              # replays all 6,780 evaluations (no executions)
python experiments/round3_observation.py           # observation coverage of the contracts
python experiments/round3_budget.py                # 20 seeds x 2,000 inputs, about 20 min with all cores
python experiments/round3_budget_analyze.py
python experiments/round3_sensitivity.py           # dependent defects, break-even cost ratios
python experiments/round3_figure.py                # Figure 3 of the manuscript
export COBOL_BIN="${COBOL_BIN:-$HOME/.cache/beacon_cobol_bin}"
bash experiments/cobol_reference/build.sh "$COBOL_BIN"
python experiments/cobol_reference/port_vs_cobol.py
python experiments/llm_translation/extract.py      # stored responses -> candidates/ (no API key)
python experiments/llm_translation/evaluate.py
python experiments/llm_translation/verdicts.py
python experiments/round3_manifest.py
