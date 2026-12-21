import zipfile

from app.services import packaging, workspace


def test_packages_exclude_runtime_secrets_and_databases(project, tmp_path, monkeypatch):
    monkeypatch.setattr(workspace.settings, "workspace_dir", str(tmp_path))
    root = workspace.application_dir(project["id"])
    root.joinpath("README.md").write_text("Installation instructions")
    root.joinpath(".env").write_text("PRIVATE_VALUE=credential")
    root.joinpath("runtime.db").write_bytes(b"private data")
    for name in (".env.production", "app.env", "session.sqlite", "app.db-wal", "tls.key", "client.pem"):
        root.joinpath(name).write_bytes(b"private")
    root.joinpath(".env.example").write_text("JWT_SECRET=")
    path = packaging.build_zip(project["id"], "application")
    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == {"application/README.md", "application/.env.example"}
        assert archive.testzip() is None


def test_download_requires_published_archive(client, user_headers, project, tmp_path, monkeypatch):
    monkeypatch.setattr(workspace.settings, "workspace_dir", str(tmp_path))
    base = f"/api/projects/{project['id']}"
    assert client.get(base + "/downloads", headers=user_headers).json() == []
    assert client.get(base + "/download?type=application", headers=user_headers).status_code == 409
