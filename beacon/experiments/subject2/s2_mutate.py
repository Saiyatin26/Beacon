"""Mechanical source-level mutants of the CBTRN02C reference (second subject).

Every mutant is ONE edit of the reference source, produced automatically by a classic
mutation operator; no mutant is chosen or written by hand, and all generated mutants are
kept (no sampling), so the defect set does not reflect author choice.

Scope: the two business-logic functions that implement the CBTRN02C procedure division,
post_daily_transactions() and _post_transaction().  Calls to the progress logger are
excluded (they only write console lines).

Operators (Offutt et al.'s sufficient set, adapted to Python):
  ROR  relational operator replacement (<, <=, >, >=, ==, != each replaced by every other;
       `is None` <-> `is not None`)
  AOR  arithmetic operator replacement (+ <-> -)
  ASR  augmented assignment replacement (+= <-> -=)
  LCR  logical connector replacement (and <-> or)
  COI  conditional operator insertion (negate the test of an if / conditional expression)
  CRP  constant replacement (integer c -> c+1; non-empty string -> "")
  SDL  statement deletion (assignment / call statement -> pass)

Each mutant file is written to experiments/subject2/candidates/MUT_<nnn>.py with its
operator, function, line and the original and mutated code fragment recorded in
experiments/subject2/candidates/manifest.json.  Syntactically identical mutants
(same AST) are removed.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json

from s2_harness import CANDIDATE_DIR, REFERENCE_SOURCE

FUNCS = ("post_daily_transactions", "_post_transaction")
CMP = [ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq]


def _is_logger_call(node) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) \
        and isinstance(node.value.func, ast.Name) and node.value.func.id == "logger"


def _in_logger(node, parents) -> bool:
    p = parents.get(node)
    while p is not None:
        if _is_logger_call(p) or isinstance(p, ast.JoinedStr):
            return True
        p = parents.get(p)
    return False


def mutations(func: ast.FunctionDef):
    """Yields (operator, node_to_replace, replacement_node_or_'pass')."""
    parents = {c: p for p in ast.walk(func) for c in ast.iter_child_nodes(p)}
    for node in ast.walk(func):
        if _in_logger(node, parents) or _is_logger_call(node):
            continue
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = type(node.ops[0])
            if op in CMP:
                for alt in CMP:
                    if alt is not op:
                        m = copy.deepcopy(node); m.ops = [alt()]
                        yield "ROR", node, m
            elif op in (ast.Is, ast.IsNot):
                m = copy.deepcopy(node); m.ops = [ast.IsNot() if op is ast.Is else ast.Is()]
                yield "ROR", node, m
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            m = copy.deepcopy(node); m.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
            yield "AOR", node, m
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, (ast.Add, ast.Sub)):
            m = copy.deepcopy(node); m.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
            yield "ASR", node, m
        elif isinstance(node, ast.BoolOp):
            m = copy.deepcopy(node); m.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            yield "LCR", node, m
        elif isinstance(node, (ast.If, ast.IfExp)):
            m = ast.UnaryOp(op=ast.Not(), operand=copy.deepcopy(node.test))
            yield "COI", node.test, m
        elif isinstance(node, ast.Constant) and not isinstance(parents.get(node), ast.Expr):
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                yield "CRP", node, ast.Constant(node.value + 1)
            elif isinstance(node.value, str) and node.value:
                yield "CRP", node, ast.Constant("")
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)) or \
                (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and not _is_logger_call(node)):
            yield "SDL", node, "pass"


def apply(source: str, node, repl) -> str:
    lines = source.splitlines(keepends=True)
    # AST column offsets are UTF-8 byte offsets within the line
    def char_col(lineno: int, byte_col: int) -> int:
        return len(lines[lineno - 1].encode("utf-8")[:byte_col].decode("utf-8"))
    start = sum(len(l) for l in lines[: node.lineno - 1]) + char_col(node.lineno, node.col_offset)
    end = sum(len(l) for l in lines[: node.end_lineno - 1]) + char_col(node.end_lineno, node.end_col_offset)
    text = repl if repl == "pass" else ast.unparse(repl)
    if repl != "pass" and isinstance(repl, (ast.BinOp, ast.BoolOp, ast.UnaryOp, ast.Compare)):
        text = f"({text})"
    return source[:start] + text + source[end:]


def main() -> None:
    src = REFERENCE_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(src)
    ref_dump = ast.dump(ast.parse(src))
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    for f in CANDIDATE_DIR.glob("MUT_*.py"):
        f.unlink()
    seen, manifest, n = {ref_dump}, [], 0
    for func in (n_ for n_ in tree.body if isinstance(n_, ast.FunctionDef) and n_.name in FUNCS):
        for op, node, repl in mutations(func):
            mutated = apply(src, node, repl)
            try:
                d = ast.dump(ast.parse(mutated))
            except SyntaxError:
                continue
            if d in seen:
                continue
            seen.add(d)
            n += 1
            cid = f"MUT_{n:03d}"
            (CANDIDATE_DIR / f"{cid}.py").write_text(mutated, encoding="utf-8")
            orig_line = src.splitlines()[node.lineno - 1].strip()
            new_line = mutated.splitlines()[node.lineno - 1].strip() if repl != "pass" or node.lineno == node.end_lineno else "pass"
            manifest.append({
                "case_id": cid, "operator": op, "function": func.name, "line": node.lineno,
                "original": orig_line, "mutated": new_line,
                "sha256": hashlib.sha256(mutated.encode("utf-8")).hexdigest(),
            })
    (CANDIDATE_DIR / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    from collections import Counter
    print(n, "mutants", dict(Counter(m["operator"] for m in manifest)))


if __name__ == "__main__":
    main()
