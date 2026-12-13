"""Writes results/round3/MANIFEST.json: SHA-256 of every round-3 result, frozen input pool, translation
response and extracted candidate. Checked by experiments/verify_manifest.py."""
import hashlib
import json
from pathlib import Path

B = Path(__file__).resolve().parents[1]
roots = [B / "results/round3", B / "results/llm_translation", B / "experiments/llm_translation/raw",
         B / "experiments/llm_translation/candidates", B / "datasets/test_inputs_subject2/round3_pool.json.gz"]
out = {}
for r in roots:
    for p in sorted([r] if r.is_file() else r.rglob("*")):
        if p.is_file() and p.name != "MANIFEST.json" and "__pycache__" not in p.parts:
            out[p.relative_to(B).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
(B / "results/round3/MANIFEST.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(f"{len(out)} files hashed -> results/round3/MANIFEST.json")
