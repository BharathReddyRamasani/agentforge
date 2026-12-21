"""Validation tool: agent output schema validation and safe-path checks."""

import json
import re
from pathlib import PurePosixPath
from typing import get_args, get_origin

from pydantic import BaseModel, ValidationError

UNSAFE_PATH_RE = re.compile(r"(\.\.|~|\^|\0)")


def _omit_empty_default(data, schema, path):
    """Only omit an invalid null at a known model field with an empty default.

    Never walk arbitrary dictionaries (sample data), drop list entries, or
    substitute values for required fields, flags, counts or verdicts.
    """
    for key in path:
        if isinstance(key, int) and isinstance(data, list) and get_origin(schema) is list:
            if not 0 <= key < len(data) or not get_args(schema):
                return False
            data, schema = data[key], get_args(schema)[0]
            continue
        if not isinstance(data, dict) or not isinstance(schema, type) or not issubclass(schema, BaseModel):
            return False
        field = schema.model_fields.get(key)
        if field is None or key not in data:
            return False
        if data[key] is None:
            if not field.is_required() and (
                field.default in ("", [], {}) or field.default_factory in (list, dict)
            ):
                del data[key]
                return True
            return False
        data, schema = data[key], field.annotation
    return False


def validate_output(raw: str, schema: type[BaseModel]) -> tuple[BaseModel | None, str]:
    """Validate an LLM/agent JSON output against a schema.

    Returns (validated_model, error_message). error_message is empty on success.
    """
    data = extract_json(raw)
    if data is None:
        if not raw or not raw.strip():
            return None, "Empty completion; return the requested JSON object"
        if raw.lstrip().startswith("{"):
            try:
                json.loads(raw)
            except json.JSONDecodeError as exc:
                if exc.pos >= len(raw.rstrip()) or exc.msg.startswith("Unterminated string"):
                    return None, f"Incomplete JSON at line {exc.lineno}, column {exc.colno}. Return a complete compact object."
                return None, f"Incomplete or malformed JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}. Return a complete compact object."
        return None, "Output does not contain a valid JSON object"
    try:
        return schema.model_validate(data), ""
    except ValidationError as exc:
        issues = exc.errors(include_url=False)
        repaired = False
        for issue in issues:
            if issue.get("input") is None and issue["type"] in {"string_type", "list_type", "dict_type"}:
                repaired |= _omit_empty_default(data, schema, issue["loc"])
        if repaired:
            try:
                return schema.model_validate(data), ""
            except ValidationError as remaining:
                issues = remaining.errors(include_url=False)

        # Keep the first actionable index and count repeated errors without
        # exposing raw model values in logs, correction prompts or the UI.
        groups = {}
        for issue in issues:
            path = issue["loc"]
            key = (tuple("*" if isinstance(p, int) else p for p in path), issue["msg"])
            if key not in groups:
                groups[key] = [".".join(map(str, path)) or "root", 0]
            groups[key][1] += 1
        errors = [f"{loc}: {message}" + (f" ({count} occurrences)" if count > 1 else "")
                  for (_, message), (loc, count) in list(groups.items())[:10]]
        return None, "Schema validation failed: " + "; ".join(errors)


def extract_json(raw: str) -> dict | None:
    """Extract the first valid JSON object from an LLM response, tolerating markdown fences,
    reasoning blocks, and preamble/postamble text."""
    if not raw or not raw.strip():
        return None
    # Some local/reasoning models prefix their final JSON with a tagged scratchpad.
    # Remove only complete leading blocks; never change text inside JSON strings.
    text = re.sub(r"^(?:\s*<think>.*?</think>\s*)+", "", raw.strip(), flags=re.DOTALL)

    # 1. Direct parse attempt
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    # 2. Markdown code fences (find all ```json ... ``` blocks)
    for m in re.finditer(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL):
        block = m.group(1).strip()
        try:
            data = json.loads(block)
            if isinstance(data, dict):
                return data
        except Exception:
            s, e = block.find("{"), block.rfind("}")
            if s != -1 and e > s:
                try:
                    data = json.loads(block[s : e + 1])
                    if isinstance(data, dict):
                        return data
                except Exception:
                    pass

    # 3. Find outermost { ... } in the entire text
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            # Clean trailing commas: ,(\s*[}\]]) -> \1
            cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                data = json.loads(cleaned)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass

    return None


def validate_file_path(path: str) -> tuple[bool, str]:
    """Check a generated file path is safe (relative, no traversal, no absolute)."""
    if not path or not path.strip():
        return False, "Empty file path"
    if UNSAFE_PATH_RE.search(path):
        return False, f"Unsafe file path: {path}"
    pure = PurePosixPath(path)
    if pure.is_absolute() or path.startswith("/") or path.startswith("\\") or ":" in path.split("/")[0]:
        return False, f"Absolute file paths are not allowed: {path}"
    return True, ""
