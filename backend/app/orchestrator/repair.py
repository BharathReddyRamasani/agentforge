"""Versioned handoff and reversible source changes for the active engineering lease."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import tempfile

from app.services.codegen.entities import normalize_entities


def engineering_contract(entities, versions):
    return {
        "format": 1, "versions": dict(versions),
        "resources": [
            {"model": e["name"], "table": e["table"], "collection": "/api/" + e["table"],
             "request": e["name"] + "Create", "fields": dict(e["fields"]),
             "server_assigned": {"id": "database", "owner_id": "authenticated user"}}
            for e in normalize_entities(entities) if e["name"] != "User"
        ],
    }


@contextmanager
def candidate_checkpoint(root):
    """Keep source, generated tests and the last built bundle together on rejection."""
    folders = ("backend", "frontend", "tests")
    with tempfile.TemporaryDirectory(prefix="af-candidate-") as tmp:
        for name in folders:
            path = root / name
            if path.is_symlink() or path.resolve().parent != root.resolve():
                raise ValueError("Invalid snapshot path")
            if path.exists():
                shutil.copytree(path, Path(tmp) / name, symlinks=True)
        accepted = []
        try:
            yield lambda: accepted.append(True)
        finally:
            if not accepted:
                for name in folders:
                    path = root / name
                    saved = Path(tmp) / name
                    if path.exists():
                        shutil.rmtree(path)
                    if saved.exists():
                        shutil.copytree(saved, path, symlinks=True)
