from types import SimpleNamespace as Obj
import subprocess

import pytest

from app.agents.llm import local_repair
from app.agents.llm.base import LLMTimeoutError
from app.core.config import settings
from app.orchestrator.generation import generate
from app.schemas.engineering import BackendImplementationResult, DebugDiagnosis, SourceEdit
from app.services.codegen.source_edits import apply_edits


def test_two_batches_reuse_first_after_outage():
    path = "backend/main.py"
    seed = {path: "a = 0\nb = 0\n"}
    journeys = [{"name": x} for x in "ab"]
    data = {"source_files": seed, "approved_prototype": {"journeys": journeys}, "requirement": "r" * 25000}
    calls = []
    cache = Obj(job=Obj(params={"timeout_progress": "backend"}), db=Obj(commit=lambda: None),
                harness=Obj(checkpoint=lambda: None))

    def run(db, project, inputs):
        journey, = inputs["approved_prototype"]["journeys"]
        name = journey["name"]
        calls.append(name)
        if name == "b":
            assert "a = 1" in inputs["source_files"][path]
            if len(calls) == 2:
                raise LLMTimeoutError("interrupted")
        return BackendImplementationResult(edits=[SourceEdit(path=path, before=name + " = 0", after=name + " = 1")])

    agent = Obj(task="design_backend", stage="backend", provider=Obj(name="free_pool"),
                output_schema=BackendImplementationResult, run=run)
    with pytest.raises(LLMTimeoutError):
        generate(cache, agent, None, data, seed, "v1")
    cache.job.params["timeout_progress"] = ["backend", "v1"]
    merged = generate(cache, agent, None, data, seed, "v1")
    assert calls == ["a", "b", "b"]
    assert apply_edits(seed, merged.edits, "backend")[path] == "a = 1\nb = 1\n"
    assert len(data["approved_prototype"]["journeys"]) == 2


def test_optional_local_repair(tmp_path, monkeypatch):
    model = tmp_path / "test.gguf"
    model.touch()
    monkeypatch.setattr(settings, "local_repair_gguf", str(model))
    monkeypatch.setattr(local_repair, "_retry_at", 0)
    path = "backend/main.py"
    payload = {"input": {"source_files": {path: "a = 1"}}}
    diagnosis = DebugDiagnosis(root_cause="wrong value", edits=[SourceEdit(path=path, before="1", after="2")])

    def run(args, **kwargs):
        assert kwargs["timeout"] <= 25 and "-I" in args
        return Obj(stdout=diagnosis.model_dump_json().encode())

    monkeypatch.setattr(subprocess, "run", run)
    assert local_repair.try_repair("fix", payload, DebugDiagnosis)[0] == diagnosis
    diagnosis.edits.clear()
    assert local_repair.try_repair("fix", payload, DebugDiagnosis) is None

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("model", 25)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert local_repair.try_repair("fix", payload, DebugDiagnosis) is None
    assert local_repair._retry_at > 0
