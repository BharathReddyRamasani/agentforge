"""Compare total serial request time and payload size with disposable test data."""
import os
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi.testclient import TestClient


def measure(client, headers, paths):
    size = 0
    start = perf_counter()
    for path in paths:
        response = client.get(path, headers=headers)
        response.raise_for_status()
        size += len(response.content)
    return (perf_counter() - start) * 1000, size


def run(root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    database = root / "bench.sqlite"
    os.environ.update(DATABASE_URL="sqlite:///" + database.as_posix(), APP_ENV="test",
                      WORKER_MODE="sync", REDIS_URL="fakeredis://", WORKSPACE_DIR=str(root / "work"),
                      RAG_DIR=str(root / "rag"), LLM_PROVIDER="mock", LLM_PRIMARY_PROVIDER="mock",
                      LLM_FREE_ONLY="false", OPENCODE_ENABLED="false", LLM_FALLBACK_PROVIDER="")
    from app.core.database import engine, SessionLocal
    from app.core.config import settings
    from app.main import app
    from app.models.artifacts import Artifact
    from app.models.events import ProjectEvent
    from app.models.execution import AgentTask
    from app.models.project import Project, ProjectStatus

    if (engine.dialect.name != "sqlite" or Path(engine.url.database).resolve() != database
            or database.exists() or Path(settings.workspace_dir) != root / "work"):
        raise RuntimeError("An empty, isolated test database and workspace are required")
    try:
        with TestClient(app) as client:
            response = client.post("/api/auth/register", json={
                "name": "Bench", "email": "bench@example.com", "password": "testpass123"})
            response.raise_for_status()
            headers = {"Authorization": "Bearer " + response.json()["access_token"]}
            ids = []
            with SessionLocal() as db:
                for i in range(50):
                    project = Project(name=f"Example {i}", owner_id=response.json()["user"]["id"],
                                      description="A" * 2000, status=ProjectStatus.COMPLETED)
                    db.add(project)
                    db.flush()
                    ids.append(project.id)
                    for _ in range(12):
                        db.add(ProjectEvent(project_id=project.id, message="Done"))
                        db.add(AgentTask(project_id=project.id, stage="plan", agent="Planning"))
                        db.add(Artifact(project_id=project.id, name="item", artifact_type="test"))
                db.commit()
            base = ["/api/projects?limit=500"]
            latest = ids[::-1][:6]
            queries = {
                "Old overview": base + [f"/api/projects/{pid}/{resource}"
                    for resource in ("logs?limit=20", "agents", "artifacts")
                    for pid in (latest[:4] if resource == "artifacts" else latest)],
                "New overview": ["/api/workspace/overview"],
                "Old downloads": base + [f"/api/projects/{pid}/downloads" for pid in ids],
                "New downloads": [f"/api/workspace/downloads?offset={n}" for n in (0, 20, 40)],
            }
            for name, paths in queries.items():
                samples = [measure(client, headers, paths) for _ in range(3)]
                print(name, len(paths), "requests", round(median(t for t, _ in samples), 1),
                      "ms serial", samples[0][1], "bytes")
    finally:
        engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory(prefix="af_workspace_") as scratch:
        run(Path(scratch).resolve())
