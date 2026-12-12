"""Extracts the Python block of every raw response to candidates/ (unchanged) and lists imports and calls."""
import ast
import json
import re
from pathlib import Path

H = Path(__file__).resolve().parent
(H / "candidates").mkdir(exist_ok=True)
for p in sorted((H / "raw").glob("*.json")):
    r = json.loads(p.read_text(encoding="utf-8"))["response"]["candidates"][0]
    text = "".join(x.get("text", "") for x in r["content"]["parts"] if not x.get("thought"))
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    code = max(blocks, key=len) if blocks else text
    (H / "candidates" / f"{p.stem}.py").write_bytes(code.encode("utf-8"))
    try:
        t = ast.parse(code)
    except SyntaxError as e:
        print(p.stem, "SYNTAX ERROR", e)
        continue
    imp = sorted({a.name for n in ast.walk(t) if isinstance(n, ast.Import) for a in n.names}
                 | {n.module for n in ast.walk(t) if isinstance(n, ast.ImportFrom)})
    risky = sorted({n.func.id for n in ast.walk(t) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
                   & {"open", "eval", "exec", "compile", "__import__", "input", "exit"})
    print(p.stem, r.get("finishReason"), len(blocks), "block(s)", len(code.splitlines()), "lines", imp, risky)
