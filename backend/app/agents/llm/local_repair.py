"""One bounded repair with a local GGUF file or loopback Ollama."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

_lock = threading.Lock()
_retry_at = 0.0


def ollama_response(prompt, schema, timeout, *, model="qwen2.5-coder:1.5b", output=768):
    from app.agents.llm.http import _bounded_post
    from app.orchestrator.cancellation import check

    check()
    contract = schema.model_json_schema()
    if schema.__name__ == "RequirementAnalysisResult":
        contract["required"] += ["purpose", "essential_features", "target_users"]
    if schema.__name__ in {"DebugDiagnosis", "BackendImplementationResult", "FrontendImplementationResult"}:
        if "edits" not in contract["required"]:
            contract["required"].append("edits")
        contract["properties"]["edits"].update(minItems=1, maxItems=3)
        edit = contract["$defs"]["SourceEdit"]["properties"]
        edit["before"].update(minLength=1, description="Exact nonempty range copied from the supplied source file")
        edit["after"].update(minLength=1)
    payload = {
        "model": model,
        "keep_alive": "10m",
        "messages": [{"role": "user", "content": prompt}],
        "format": contract,
        "stream": False,
        "options": {"num_ctx": 4096, "num_predict": output, "temperature": 0},
    }
    response = asyncio.run(_bounded_post("http://127.0.0.1:11434/api/chat", {}, payload,
                                         timeout, time.monotonic() + timeout, trust_env=False))
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("done") is not True or body.get("done_reason") == "length":
        raise ValueError("Incomplete local repair")
    message = body.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise ValueError("Missing local repair")
    return message["content"]


def try_repair(system, payload, schema):
    global _retry_at
    from app.agents.llm.base import render_prompt
    from app.core.config import settings
    from app.core.guardrails import LLMGuardrails
    from app.services.codegen.source_edits import apply_edits

    import httpx

    if not (settings.local_repair_gguf or settings.ollama_repair) or time.monotonic() < _retry_at:
        return None
    model = Path(settings.local_repair_gguf)
    if settings.local_repair_gguf and (
            not model.is_absolute() or model.suffix.lower() != ".gguf" or not model.is_file()):
        return None
    prompt = render_prompt(system, LLMGuardrails.sanitize_payload(payload), schema)
    sources = payload["input"].get("source_files", {})
    if not sources or len(prompt.encode()) > 9000 or not _lock.acquire(blocking=False):
        return None
    try:
        if settings.local_repair_gguf:
            result = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).resolve()), str(model), str(settings.local_repair_gpu_layers)],
                input=prompt.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=min(settings.llm_timeout, 25), check=True,
            )
            diagnosis = schema.model_validate_json(result.stdout)
        else:
            diagnosis = schema.model_validate_json(ollama_response(prompt, schema, min(settings.llm_timeout, 25)))
        files = sources
        for edit in diagnosis.edits:
            if edit.path not in sources:
                return None
            folder = "backend" if edit.path.startswith("backend/") else "frontend/src"
            files = apply_edits(files, [edit], folder)
        if files != sources:
            return diagnosis, {"provider": "local", "model": "gguf" if settings.local_repair_gguf else "qwen2.5-coder:1.5b", "attempt": 1}
    except (httpx.HTTPError, OSError, subprocess.SubprocessError, ValueError):
        _retry_at = time.monotonic() + 300
    finally:
        _lock.release()
    return None


if __name__ == "__main__":
    from llama_cpp import Llama

    llm = Llama(model_path=sys.argv[1], n_ctx=4096, n_gpu_layers=int(sys.argv[2]), verbose=False)
    prompt = sys.stdin.buffer.read().decode()
    if len(llm.tokenize(prompt.encode())) > 3100:
        sys.exit(2)
    result = llm.create_chat_completion(messages=[{"role": "user", "content": prompt}],
                                        max_tokens=768, temperature=0, response_format={"type": "json_object"})
    sys.stdout.buffer.write(json.dumps(json.loads(result["choices"][0]["message"]["content"])).encode())
