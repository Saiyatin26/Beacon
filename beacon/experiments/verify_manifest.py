"""Checks every file listed in the SHA-256 manifests. Run from the beacon/ folder: python experiments/verify_manifest.py"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent


def entries():
    for rel, digest in json.loads((ROOT / "results/revision/MANIFEST.json").read_text(encoding="utf-8")).items():
        yield rel, digest
    for a in json.loads((ROOT / "results/manifest.json").read_text(encoding="utf-8"))["artifacts"]:
        yield a["path"], a["sha256"]
    for rel, digest in json.loads((ROOT / "results/round3/MANIFEST.json").read_text(encoding="utf-8")).items():
        yield rel, digest


total, bad = 0, []
for rel, digest in entries():
    total += 1
    p = ROOT / rel
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
        bad.append(rel)
print(f"{total} files listed, {total - len(bad)} verified, {len(bad)} missing or different")
for rel in bad:
    print("  ", rel)
sys.exit(1 if bad else 0)
