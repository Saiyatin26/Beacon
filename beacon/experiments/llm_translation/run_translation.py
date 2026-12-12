"""Requests the translations and stores the raw responses unmodified.
Usage: GEMINI_API_KEY=... python run_translation.py --model NAME --runs 5"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prompt import build_prompt, prompt_sha256  # noqa: E402

RAW = Path(__file__).resolve().parent / "raw"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--runs", type=int, default=5)
    a = ap.parse_args()
    key = os.environ["GEMINI_API_KEY"]
    RAW.mkdir(exist_ok=True)
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": build_prompt()}]}],
                       "generationConfig": {"temperature": 1.0}}).encode()
    now = lambda: dt.datetime.now(dt.timezone.utc).isoformat()  # noqa: E731
    for run in range(1, a.runs + 1):
        out = RAW / f"{a.model}_run{run}.json"
        for attempt in range(1, 7):
            if out.exists():
                break
            t0 = time.time()
            try:
                req = urllib.request.Request(URL.format(a.model), data=body, method="POST",
                                             headers={"Content-Type": "application/json", "x-goog-api-key": key})
                with urllib.request.urlopen(req, timeout=600) as r:
                    resp = json.loads(r.read())
            except Exception as e:  # HTTP or network error: log, wait, retry
                msg = e.read().decode("utf-8", "replace")[:300] if isinstance(e, urllib.error.HTTPError) else type(e).__name__
                print(a.model, run, attempt, getattr(e, "code", ""), msg[:160].replace("\n", " "), flush=True)
                with (RAW / "errors.log").open("a", encoding="utf-8") as f:
                    f.write(f"{now()} {a.model} run{run} {getattr(e, 'code', '')} {msg}\n")
                if getattr(e, "code", 0) in (400, 403, 404):
                    return
                time.sleep(45 * attempt)
                continue
            out.write_text(json.dumps({"model": a.model, "run": run, "temperature": 1.0, "prompt_sha256": prompt_sha256(),
                                       "requested_utc": now(), "latency_seconds": round(time.time() - t0, 2),
                                       "response": resp}, indent=1), encoding="utf-8")
            print(a.model, run, "ok", resp.get("modelVersion"), resp.get("usageMetadata", {}).get("totalTokenCount"), flush=True)
            time.sleep(15)


if __name__ == "__main__":
    main()
