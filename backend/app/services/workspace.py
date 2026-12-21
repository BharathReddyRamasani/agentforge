"""Workspace service: isolated per-project workspaces and artifact staging."""

from pathlib import Path

from app.core.config import settings
from app.tools.filesystem import WorkspaceFS


def project_root(project_id: int) -> Path:
    path = Path(settings.workspace_dir) / str(project_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def prototype_dir(project_id: int) -> Path:
    path = project_root(project_id) / "prototype"
    path.mkdir(parents=True, exist_ok=True)
    return path


def prototype_version_dir(project_id: int, version: int) -> Path:
    path = prototype_dir(project_id) / f"v{version}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def application_dir(project_id: int) -> Path:
    path = project_root(project_id) / "application"
    path.mkdir(parents=True, exist_ok=True)
    return path


def artifacts_dir(project_id: int) -> Path:
    path = project_root(project_id) / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir(project_id: int) -> Path:
    path = project_root(project_id) / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def tests_dir(project_id: int) -> Path:
    path = project_root(project_id) / "tests"
    path.mkdir(parents=True, exist_ok=True)
    return path


def docs_dir(project_id: int) -> Path:
    path = project_root(project_id) / "documentation"
    path.mkdir(parents=True, exist_ok=True)
    return path


def deployment_dir(project_id: int) -> Path:
    path = project_root(project_id) / "deployment"
    path.mkdir(parents=True, exist_ok=True)
    return path


def workspace_fs(project_id: int) -> WorkspaceFS:
    return WorkspaceFS(project_root(project_id))


def purge_project_files(project_id: int) -> None:
    """Remove only direct children of the configured storage roots."""
    import shutil
    import stat
    if type(project_id) is not int or project_id < 1:
        raise ValueError("Invalid project ID")
    work = Path(settings.workspace_dir).resolve() / str(project_id)
    index = Path(settings.rag_dir).resolve() / f"project_{project_id}.json"
    for path in (work, index):
        if path.is_symlink() or path.resolve() != path:
            raise OSError("Unsafe project storage path")

    def retry_readonly(func, filename, error):
        path = Path(filename)
        if (not isinstance(error[1], PermissionError) or path.is_symlink()
                or not path.resolve().is_relative_to(work) or not path.is_file()):
            raise error[1]
        path.chmod(stat.S_IWRITE | stat.S_IREAD)
        func(filename)

    if work.exists():
        shutil.rmtree(work, onerror=retry_readonly)
    index.unlink(missing_ok=True)
