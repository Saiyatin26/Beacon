"""Ground truth for the second subject, established BEFORE the comparison is run.

Definition: a candidate is DEFECTIVE iff some contract-valid input makes its full-state
observation (contract O1) differ from the reference's, or makes it raise.

Step 1 (this script): every candidate is executed on a label pool that no compared
generator uses -- 20,000 rule-boundary batches and 10,000 Hypothesis batches with a
separate seed (s2_generators.label_pool) -- under O1.  A candidate that diverges is
DEFECTIVE; its first witness input and the differing observables are recorded.
Step 2 (manual, ground_truth.json): every candidate that never diverges is inspected
and classified as EQUIVALENT with a written argument, or as DEFECTIVE with a
hand-constructed witness input that this script then verifies (--verify).
"""
from __future__ import annotations

import json
import sys
import time

import s2_harness as H
from s2_generators import label_pool


def case_ids() -> list[str]:
    ids = [p.stem for p in sorted(H.CANDIDATE_DIR.glob("*.py"))]
    return [i for i in ids if i.startswith(("MUT_", "CTRL_", "REF_"))]


def main() -> None:
    t0 = time.perf_counter()
    pool = label_pool(20_000, 10_000)
    ref = H.runner(H.reference_module(), True)
    ref_out = [ref(i) for i in pool]
    print(f"pool of {len(pool)} built and run on the reference in {time.perf_counter() - t0:.0f}s", flush=True)
    result = {}
    for cid in case_ids():
        cand = H.runner(H.candidate_module(cid), True)
        killed = None
        for k, (inp, r) in enumerate(zip(pool, ref_out)):
            try:
                c = cand(inp)
            except Exception as exc:
                killed = {"index": k, "witness": inp, "candidate_exception": type(exc).__name__}
                break
            if c != r:
                killed = {"index": k, "witness": inp,
                          "differing_observables": sorted(x for x in r if r.get(x) != c.get(x))}
                break
        result[cid] = {"diverged": killed is not None, "first_divergence": killed,
                       "inputs_until_divergence_or_pool_size": (killed["index"] + 1) if killed else len(pool)}
        print(cid, "DIVERGED" if killed else "survived", flush=True)
    H.write_json(H.RAW_DIR / "label_validation.json", {
        "description": __doc__, "pool": {"rule_boundary": 20_000, "hypothesis_seed_777777": 10_000},
        "candidates": result, "seconds": time.perf_counter() - t0})


def verify() -> None:
    """Re-checks every DEFECTIVE label from its recorded witness, without regenerating the pool.

    Witnesses come from label_validation.json (first divergence on the pool) or, for pool
    survivors, from the hand-constructed manual_witness in ground_truth.json. Each must be
    contract-valid, accepted by the reference and make the candidate's O1 state differ (or
    make it raise). EQUIVALENT labels must carry a written argument and no witness.
    """
    gt = json.loads((H.S2_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    lv_path = H.RAW_DIR / "label_validation.json"
    lv = json.loads(lv_path.read_text(encoding="utf-8"))["candidates"] if lv_path.exists() else {}
    ref = H.runner(H.reference_module(), True)
    bad = 0
    for cid, entry in sorted(gt["cases"].items()):
        label = entry["label"]
        fd = (lv.get(cid) or {}).get("first_divergence")
        w = entry.get("manual_witness") or (fd or {}).get("witness")
        if label == "EQUIVALENT":
            ok = bool(entry.get("argument")) and not w
            print(cid, "EQUIVALENT argument" if ok else "EQUIVALENT LABEL INCONSISTENT")
            bad += not ok
            continue
        if not w:
            print(cid, "DEFECTIVE WITHOUT WITNESS")
            bad += 1
            continue
        assert H.is_schema_valid(w) and H.reference_accepts(w), cid
        cand = H.runner(H.candidate_module(cid), True)
        try:
            diff = cand(w) != ref(w)
        except Exception:
            diff = True
        print(cid, "witness diverges" if diff else "WITNESS DOES NOT DIVERGE")
        bad += not diff
    print("label check:", "all labels confirmed" if bad == 0 else f"{bad} problems")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    verify() if "--verify" in sys.argv else main()
