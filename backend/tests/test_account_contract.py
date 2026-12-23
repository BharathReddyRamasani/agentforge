import zipfile

import pytest

from app.schemas.engineering import SourceEdit
from app.services.codegen.react_app import generate_frontend_files, generate_main_tsx
from app.services.codegen.source_edits import apply_edits
from app.services.packaging import verified_runtime, verify_runtime_archive
from app.tools import isolated


@pytest.mark.parametrize("filename", ["main.tsx", "context/AuthContext.tsx", "api/client.ts",
                                      "pages/Login.tsx", "pages/Register.tsx"])
def test_account_contract_rejects_domain_replacement(filename):
    path = "frontend/src/" + filename
    files = generate_frontend_files([], "Studio")
    edit = SourceEdit(path=path, before=files[path], after="export default function Form() { return null; }")
    with pytest.raises(ValueError, match="reserved|platform-owned"):
        apply_edits(files, [edit], "frontend/src")


def test_only_approved_anonymous_paths_are_public():
    source = generate_main_tsx({"entries": [
        {"session": "anonymous", "start_path": "/browse"},
        {"session": "authenticated", "start_path": "/resources/new"},
    ]})
    assert 'publicPaths: string[] = ["/browse"]' in source
    assert "/resources/new" not in source


def test_archive_parity_and_old_sandbox(tmp_path, monkeypatch):
    files = {"frontend/dist/index.html": "html", "frontend/dist/main.js": "script", "backend/main.py": "api"}
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    manifest = verified_runtime(tmp_path)
    archive = tmp_path / "app.zip"
    for changed in (False, True):
        with zipfile.ZipFile(archive, "w") as bundle:
            for name, content in files.items():
                bundle.writestr("application/" + name, "stale" if changed and name.endswith(".js") else content)
        if changed:
            with pytest.raises(ValueError, match="differs"):
                verify_runtime_archive(archive, manifest)
        else:
            verify_runtime_archive(archive, manifest)
    monkeypatch.setattr(isolated, "run_isolated", lambda *a, **kw: "Verified journeys")
    with pytest.raises(isolated.SandboxUnavailable, match="Missing account"):
        isolated.verify_application_journeys(tmp_path, [])
