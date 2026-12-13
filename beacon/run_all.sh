#!/usr/bin/env bash
# BEACON Evaluation Master Reproduction Script
# Re-runs all experiments from scratch in strict sequence.

set -e

echo "=== Step 1: Benchmark Preparation & Trigger Rate Quantification ==="
python experiments/run_benchmark_prep.py

echo "=== Step 2: Experiment 1 (Benchmark Profile & Defect Certification) ==="
python experiments/run_experiment_1_benchmark.py

echo "=== Step 3: Experiment 2 (Comparative Baseline Evaluation) ==="
python experiments/run_experiment_2_baselines.py

echo "=== Step 4: Experiment 3 (Evidence Sufficiency & Incomplete Coverage) ==="
python experiments/run_experiment_3_sufficiency.py

echo "=== Step 5: Experiment 4 (Component Ablation & Sensitivity Analysis) ==="
python experiments/run_experiment_4_ablation.py

echo "=== Step 6: Experiment 5 (Runtime & Memory Scaling Microbenchmark) ==="
python experiments/run_experiment_5_scaling.py

echo "=== Step 7: Mechanism Experiments EXP-01..EXP-08 and Design Analysis (RQ1, RQ2) ==="
python scripts/run_inventive_step_experiments.py
python experiments/design_analysis.py

echo "=== Step 8: Manifest Generation & Verification ==="
python experiments/generate_manifest_and_summary.py

echo "=== Revision experiment (independent differential-testing baselines; Atheris needs Linux/WSL2) ==="
python experiments/run_all.py

echo "=== Round 3 (RQ2, RQ7): engine replay, budget study, COBOL reference, LLM translations; needs GnuCOBOL ==="
bash experiments/round3_run_all.sh

echo "=== ALL BEACON EXPERIMENTS COMPLETED SUCCESSFULLY ==="
