"""Apply validated, exact source edits in memory before publishing generated files."""

import ast
import difflib
import io
import tokenize
import re
from pathlib import PurePosixPath

from app.core.guardrails import LLMGuardrails

_HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
_PATH_PARAM_RE = re.compile(r"\{[^}]+\}")
_TSX_TESTID_RE = re.compile(r"""data-testid=(["'])([^"']+)\1""")


def _check_duplicate_chrome_testids(tsx_source: str, filename: str) -> None:
    """Reject persistent layout/chrome TSX files that repeat the same data-testid string."""
    base = PurePosixPath(filename).name
    if base not in {"Layout.tsx", "Navbar.tsx", "Header.tsx", "Sidebar.tsx"}:
        return
    counts: dict[str, int] = {}
    for _, tid in _TSX_TESTID_RE.findall(tsx_source):
        counts[tid] = counts.get(tid, 0) + 1
    dupes = sorted(tid for tid, n in counts.items() if n > 1)
    if dupes:
        raise ValueError(
            f"Duplicate data-testid {', '.join(dupes)} in {filename}; keep each interactive control unique across sidebar and header."
        )


def _check_duplicate_fastapi_routes(tree: ast.AST, filename: str) -> None:
    """Reject FastAPI files where two handlers share the same HTTP method + normalized path."""
    seen: dict[tuple[str, str], str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in _HTTP_METHODS
                and dec.args
                and isinstance(dec.args[0], ast.Constant)
                and isinstance(dec.args[0].value, str)
            ):
                continue
            raw_path = dec.args[0].value.rstrip("/") or "/"
            norm_path = _PATH_PARAM_RE.sub("{_}", raw_path)
            key = (dec.func.attr.upper(), norm_path)
            if key in seen:
                raise ValueError(
                    f"Duplicate API route {key[0]} {raw_path} in {filename} collides with {seen[key]}. "
                    "Do not re-emit routes in edit.after unless they were inside edit.before."
                )
            seen[key] = raw_path


def _unique_fuzzy_block(existing: str, before: str) -> str | None:
    """Locate a unique high-similarity line span when an LLM drops blank lines or has a minor typo in a multi-line `before` block."""
    src_lines = existing.splitlines(keepends=True)
    pat_lines = before.splitlines(keepends=True)
    pat_nonempty = [l.strip() for l in pat_lines if l.strip()]
    if len(pat_nonempty) < 3:
        return None
    pat_norm = "\n".join(pat_nonempty)

    # 1. Anchor-pair span match (handles added/omitted blank lines or variable span length)
    start_indices = [i for i, l in enumerate(src_lines) if l.strip() == pat_nonempty[0]]
    end_indices = [i for i, l in enumerate(src_lines) if l.strip() == pat_nonempty[-1]]
    if len(start_indices) == 1 and end_indices:
        s_idx = start_indices[0]
        scored: list[tuple[float, int]] = []
        for e_idx in end_indices:
            if e_idx <= s_idx:
                continue
            span_nonempty = [l.strip() for l in src_lines[s_idx : e_idx + 1] if l.strip()]
            # Length sanity check before SequenceMatcher
            if abs(len(span_nonempty) - len(pat_nonempty)) > max(8, len(pat_nonempty) // 4):
                continue
            ratio = difflib.SequenceMatcher(None, pat_norm, "\n".join(span_nonempty)).ratio()
            scored.append((ratio, e_idx))
        scored.sort(reverse=True)
        if scored and scored[0][0] >= 0.90:
            if len(scored) == 1 or (scored[0][0] - scored[1][0]) >= 0.05:
                return "".join(src_lines[s_idx : scored[0][1] + 1])

    # 2. Sliding fixed-length fuzzy fallback when start line wasn't an exact match
    n = len(pat_lines)
    if len(src_lines) < n:
        return None
    pat_ws = "".join(l.rstrip() + "\n" for l in pat_lines)
    anchor_first = pat_lines[0].strip()
    anchor_last = pat_lines[-1].strip()
    best_ratio = 0.0
    second_ratio = 0.0
    best_span: tuple[int, int] | None = None
    for i in range(len(src_lines) - n + 1):
        first_ok = not anchor_first or src_lines[i].strip() == anchor_first
        last_ok = not anchor_last or src_lines[i + n - 1].strip() == anchor_last
        if not (first_ok or last_ok):
            continue
        window = "".join(l.rstrip() + "\n" for l in src_lines[i : i + n])
        ratio = difflib.SequenceMatcher(None, pat_ws, window).ratio()
        if ratio > best_ratio:
            second_ratio = best_ratio
            best_ratio = ratio
            best_span = (i, i + n)
        elif ratio > second_ratio:
            second_ratio = ratio
    if best_span is not None and best_ratio >= 0.94 and (best_ratio - second_ratio) >= 0.05:
        s, e = best_span
        return "".join(src_lines[s:e])
    return None


def _is_complete_module(suffix: str, text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if suffix == ".py":
        return any(tok in stripped for tok in ("def ", "class ", "import ", "from "))
    if suffix in {".ts", ".tsx"}:
        return "import " in stripped or "export " in stripped
    return len(stripped) >= 20


def checked_python(source, filename):
    """Close one unambiguous inline expression. Never execute candidate code."""
    try:
        tree = ast.parse(source, filename=filename)
        compile(tree, filename, "exec", dont_inherit=True)
        return source, tree
    except SyntaxError as exc:
        failure = ValueError(f"{filename}:{exc.lineno}:{exc.offset}: {exc.msg}")
        if "was never closed" not in exc.msg or not exc.lineno or not exc.offset:
            raise failure from exc
        lines = source.splitlines(keepends=True)
        line = lines[exc.lineno - 1]
        closing = {"{": "}", "[": "]", "(": ")"}.get(line[exc.offset - 1:exc.offset])
        if not closing:
            raise failure from exc
        # Only consider the end of the reported line, before any actual comment.
        end = len(line.rstrip())
        try:
            for token in tokenize.generate_tokens(io.StringIO(line).readline):
                if token.type == tokenize.COMMENT:
                    end = len(line[:token.start[1]].rstrip())
        except tokenize.TokenError:
            pass  # An unmatched opener causes EOF in a multi-line statement.
        except SyntaxError:
            raise failure from exc
        if end <= exc.offset or line[end-1] in ",:([{":
            raise failure from exc
        lines[exc.lineno - 1] = line[:end] + closing + line[end:]
        candidate = "".join(lines)
        try:
            tree = ast.parse(candidate, filename=filename)
            compile(tree, filename, "exec", dont_inherit=True)
        except SyntaxError:
            raise failure from exc
        return candidate, tree


def apply_edits(scaffold, edits, folder):
    files = dict(scaffold)
    touched = set()
    for edit in edits:
        path = PurePosixPath(edit.path)
        if (not path.is_relative_to(folder) or ".." in path.parts or "\\" in edit.path
                or ":" in edit.path or path.suffix not in {".py", ".tsx", ".ts", ".css"}):
            raise ValueError(f"Invalid generated source path: {edit.path}")
        name = path.as_posix()
        existing = files.get(name)
        if existing is None and not edit.before:
            updated = edit.after
        elif existing is not None and not edit.before and _is_complete_module(path.suffix, edit.after):
            updated = edit.after
            if updated == existing:
                continue
        elif existing is not None and edit.before and existing.count(edit.before) == 1:
            updated = existing.replace(edit.before, edit.after, 1)
        elif existing is not None and edit.before:
            matched = _unique_fuzzy_block(existing, edit.before)
            if matched is None:
                raise ValueError(f"Source edit has no unique match in {name}")
            updated = existing.replace(matched, edit.after, 1)
        else:
            raise ValueError(f"Source edit has no unique match in {name}")
        if not updated.strip():
            raise ValueError(f"Empty source edit in {name}")
        if updated == existing:
            continue
        files[name] = updated
        touched.add(name)
    # Edits to the same module may be individually incomplete.
    for name in sorted(touched):
        updated = files[name]
        path = PurePosixPath(name)
        if name in {"frontend/src/main.tsx", "frontend/src/context/AuthContext.tsx", "frontend/src/api/client.ts"}:
            raise ValueError(f"{name} is platform-owned. Put domain logic in a separate module using apiFetch.")
        if name in {"frontend/src/pages/Register.tsx", "frontend/src/pages/Login.tsx"}:
            action = "register" if name.endswith("/Register.tsx") else "login"
            if "useAuth(" not in updated or not re.search(r"\bawait\s+" + action + r"\s*\(", updated):
                raise ValueError(f"{name} is reserved for account {action}. Move business forms to protected resource routes.")
        if path.suffix == ".py":
            updated, tree = checked_python(updated, name)
            _check_duplicate_fastapi_routes(tree, name)
        if path.suffix == ".tsx":
            _check_duplicate_chrome_testids(updated, name)
        if not LLMGuardrails.validate_code_safety(name, updated).passed:
            raise ValueError(f"Generated source failed static safety checks in {name}")
        files[name] = updated
    return files
