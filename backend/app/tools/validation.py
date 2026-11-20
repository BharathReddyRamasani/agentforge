"""Validation tool: agent output schema validation and safe-path checks."""

import json
import re
from pathlib import PurePosixPath

from pydantic import BaseModel, ValidationError

UNSAFE_PATH_RE = re.compile(r"(\.\.|~|\^|\0)")


def validate_output(raw: str, schema: type[BaseModel]) -> tuple[BaseModel | None, str]:
    """Validate an LLM/agent JSON output against a schema.

    Returns (validated_model, error_message). error_message is empty on success.
    """
    data = extract_json(raw)
    if data is None:
        return None, "Output does not contain a valid JSON object"
    try:
        return schema.model_validate(data), ""
    except ValidationError as exc:
        errors = []
        for err in exc.errors()[:10]:
            loc = ".".join(str(p) for p in err.get("loc", []))
            errors.append(f"{loc or 'root'}: {err.get('msg', 'invalid')}")
        return None, "Schema validation failed: " + "; ".join(errors)


def extract_json(raw: str) -> dict | None:
    """Extract the first valid JSON object from an LLM response, tolerating markdown fences,
    reasoning blocks, and preamble/postamble text."""
    if not raw or not raw.strip():
        return None
    text = raw.strip()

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
