"""Frozen configuration of the revision experiment (differential-testing baselines)."""
import os
from pathlib import Path
import sys

BEACON_DIR = Path(__file__).resolve().parent.parent
if str(BEACON_DIR) not in sys.path:
    sys.path.insert(0, str(BEACON_DIR))

SEEDS = [12345, 12346, 12347, 12348, 12349]
BUDGET = 500                      # valid paired inputs per candidate per strategy per seed
ATHERIS_RAW_BUDGET = 100_000      # raw libFuzzer executions per (candidate, seed) campaign
STRATEGIES = ["random", "hypothesis"] + ([] if os.environ.get("BEACON_SKIP_ATHERIS") == "1" else ["atheris"])

INPUTS_DIR = BEACON_DIR / "datasets" / "test_inputs"
REV_DIR = BEACON_DIR / "results" / "revision"
RAW_DIR = REV_DIR / "raw"
SUMMARY_DIR = REV_DIR / "summary"
FIG_DIR = BEACON_DIR / "figures" / "revision"
REFERENCE_SOURCE = BEACON_DIR / "data" / "staged_sources" / "modern" / "coactupc.py"


def suite_path(strategy: str, seed: int, case_id: str | None = None) -> Path:
    if strategy in ("atheris", "atheris_tuned"):
        return INPUTS_DIR / strategy / case_id / f"seed_{seed}.json"
    return INPUTS_DIR / strategy / f"seed_{seed}.json"


def load_suite(strategy: str, seed: int, case_id: str | None = None) -> dict:
    import json
    return json.loads(suite_path(strategy, seed, case_id).read_text(encoding="utf-8"))


def read_json(path: Path):
    """Reads a .json file or a gzip-compressed .json.gz file."""
    import gzip
    import json
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def write_json(path: Path, obj) -> None:
    import gzip
    import json
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, indent=1, sort_keys=False, default=str).encode("utf-8")
    path.write_bytes(gzip.compress(data, mtime=0) if path.suffix == ".gz" else data)
