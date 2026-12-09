"""Runs the complete revision experiment end-to-end (Linux/WSL2 required for Atheris).

    python experiments/run_all.py            # everything
    python experiments/run_all.py --no-atheris   # B1+B2 only (any OS; B3, B3-T and subject 2 skipped)

Order (plan Sec. 11): generate & record suites -> paired execution -> output-only and
full-BEACON evaluation on the same traces -> coverage -> Hypothesis shrinking ->
frozen extended-input suites -> observation/label diagnostic -> both evaluators under the
extended observation contract (E1) -> tuned Atheris (E3) -> second subject CBTRN02C
(mutants, controls, labels, comparison) -> statistics, tables, figures -> SHA-256 manifest.
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import time

import revision_config as C

PY = sys.executable
no_atheris = "--no-atheris" in sys.argv
if no_atheris:
    os.environ["BEACON_SKIP_ATHERIS"] = "1"


def step(script, *args):
    print(f"\n=== {script} {' '.join(args)} ===", flush=True)
    t0 = time.time()
    subprocess.run([PY, f"experiments/{script}", *args], cwd=C.BEACON_DIR, check=True)
    print(f"--- {script} finished in {time.time() - t0:.1f}s", flush=True)


def step_s2(script, *args):
    print(f"\n=== subject2/{script} {' '.join(args)} ===", flush=True)
    t0 = time.time()
    subprocess.run([PY, script, *args], cwd=C.BEACON_DIR / "experiments" / "subject2", check=True)
    print(f"--- subject2/{script} finished in {time.time() - t0:.1f}s", flush=True)


def environment():
    import importlib.metadata as md
    pk = {}
    for p in ("hypothesis", "atheris", "coverage", "scipy", "numpy", "matplotlib"):
        try:
            pk[p] = md.version(p)
        except md.PackageNotFoundError:
            pk[p] = None
    ref_sha = hashlib.sha256(C.REFERENCE_SOURCE.read_bytes()).hexdigest()
    return {"python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor(), "packages": pk, "seeds": C.SEEDS, "budget": C.BUDGET,
            "atheris_raw_budget": C.ATHERIS_RAW_BUDGET, "reference_source_sha256": ref_sha,
            "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


C.write_json(C.REV_DIR / "environment.json", environment())
step("run_random.py")
step("run_hypothesis.py")
if not no_atheris:
    step("run_atheris.py", "--force")
step("run_paired_execution.py")
step("run_output_only.py")
step("run_beacon.py")
step("run_coverage.py")
step("run_hypothesis.py", "--shrink")
step("generate_extended_suites.py")
step("run_observation_diagnostic.py")
step("run_extended_observation.py")
if not no_atheris:
    step("run_atheris_tuned.py")
step("analyze_revision.py")
step("analyze_round2.py")
step("make_revision_figures.py")
if not no_atheris:
    step_s2("s2_mutate.py")
    step_s2("s2_controls.py")
    step_s2("s2_label.py")
    step_s2("s2_ground_truth.py")
    step_s2("s2_label.py", "--verify")
    step_s2("s2_run.py")
    step_s2("s2_analyze.py")
    step("make_round2_supplement_rows.py")
# E4 (RQ6): deterministic re-evaluation of the stored Gemini responses (no API key needed).
# New responses can be requested with experiments/llm_rules/run_llm_rules.py (needs GEMINI_API_KEY).
step("llm_rules/evaluate_llm_rules.py")
step("llm_rules/augment_followup.py")

manifest = {}
S2 = C.BEACON_DIR / "experiments" / "subject2"
for root in (C.REV_DIR, C.INPUTS_DIR, C.FIG_DIR, C.BEACON_DIR / "results" / "subject2",
             C.BEACON_DIR / "datasets" / "test_inputs_subject2", S2 / "candidates",
             C.BEACON_DIR / "results" / "llm_rules", C.BEACON_DIR / "experiments" / "llm_rules" / "raw"):
    if not root.exists():
        continue
    for p in sorted(root.rglob("*")):
        if p.is_file() and "corpus_" not in str(p) and p.name != "MANIFEST.json":
            manifest[str(p.relative_to(C.BEACON_DIR)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()
for p in (S2 / "ground_truth.json",):
    if p.exists():
        manifest[str(p.relative_to(C.BEACON_DIR)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()
(C.REV_DIR / "MANIFEST.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
print(f"\nManifest: {len(manifest)} files hashed -> results/revision/MANIFEST.json")
