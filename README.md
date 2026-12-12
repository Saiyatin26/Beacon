# BEACON replication package

Code, data and results for the manuscript *"BEACON: Evidence-calibrated behavioral equivalence certification for AI-assisted legacy modernization"* (release tag `v1.5-paper`).

## Start here

| What you want | Where it is |
|---|---|
| Environment, commands and expected outputs | [beacon/README_REVISION.md](beacon/README_REVISION.md) |
| Map from each table and figure to its result file | [beacon/README_REVISION.md](beacon/README_REVISION.md), section "Manuscript map" |
| First-round experiments (seeded defects, degradation, ablation, scaling) | [beacon/README_EXPERIMENTS.md](beacon/README_EXPERIMENTS.md) |
| The BEACON framework itself | [beacon/README.md](beacon/README.md) |

## Quick check

```bash
cd beacon
python experiments/verify_manifest.py                     # checks the SHA-256 digest of every listed file
pip install -r requirements-experiments.txt
python experiments/llm_rules/evaluate_llm_rules.py        # RQ6, from the stored model responses; no API key needed
```

`bash run_all.sh` reruns every experiment in order (Linux or WSL2, because Atheris needs Linux). `python experiments/run_all.py` reruns only the independent-generator study, the second subject and RQ6.

If names in the files appear as placeholders such as `XXXX-1`, you are viewing the copy anonymized for double-blind review. In that copy the few files that contain a replaced name differ from the original.

## Not part of the reported results

* `beacon/BEACON_seeded_defect_*` and `beacon/llm_judge_rerun_*`: an early 30-case pilot, replaced by the 76-case benchmark in the manuscript.
* `beacon/archive/`: an exploratory pilot, kept for transparency.

Licensed under the Apache License 2.0 (`beacon/LICENSE`, `beacon/NOTICE`).
