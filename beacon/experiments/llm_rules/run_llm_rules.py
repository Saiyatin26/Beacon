"""E4 step 1: request rules from Gemini and store the raw responses unmodified.

Usage: python run_llm_rules.py --model gemini-2.5-flash --runs 5
The API key is read from the environment variable GEMINI_API_KEY (never stored here).
Existing successful runs are skipped, so the script can be restarted after rate limits.
"""

from __future__ import annotations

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
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TEMPERATURE = 1.0


def call(model: str, prompt: str, key: str) -> dict:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": TEMPERATURE, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        URL.format(model=model), data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--pause", type=float, default=20.0)
    a = ap.parse_args()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY not set")
    RAW.mkdir(exist_ok=True)
    prompt = build_prompt()
    psha = prompt_sha256()
    for run in range(1, a.runs + 1):
        out = RAW / f"{a.model}_run{run}.json"
        if out.exists():
            print("skip", out.name, flush=True)
            continue
        for attempt in range(1, 9):
            t0 = time.time()
            try:
                resp = call(a.model, prompt, key)
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:500]
                wait = min(60 * attempt, 600)
                print(f"{a.model} run{run} attempt{attempt}: HTTP {e.code}; waiting {wait}s; {msg[:200]}", flush=True)
                (RAW / "errors.log").open("a", encoding="utf-8").write(
                    f"{dt.datetime.now(dt.timezone.utc).isoformat()} {a.model} run{run} HTTP {e.code} {msg}\n")
                time.sleep(wait)
                continue
            except Exception as e:  # network
                print(f"{a.model} run{run} attempt{attempt}: {type(e).__name__}; retry in 60s", flush=True)
                time.sleep(60)
                continue
            rec = {
                "model": a.model, "run": run, "temperature": TEMPERATURE,
                "prompt_sha256": psha, "requested_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "latency_seconds": round(time.time() - t0, 2), "response": resp,
            }
            out.write_text(json.dumps(rec, indent=1), encoding="utf-8")
            usage = resp.get("usageMetadata", {})
            print(f"{a.model} run{run}: ok {rec['latency_seconds']}s tokens={usage.get('totalTokenCount')} "
                  f"modelVersion={resp.get('modelVersion')}", flush=True)
            break
        else:
            print(f"{a.model} run{run}: gave up after 8 attempts", flush=True)
        time.sleep(a.pause)


if __name__ == "__main__":
    main()
