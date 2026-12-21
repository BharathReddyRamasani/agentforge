from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import hash_password, verify_password


def test_production_rejects_distributed_signing_key():
    with pytest.raises(ValidationError, match="generated SECRET_KEY"):
        Settings(app_env="production", secret_key="change-me-to-a-long-random-string")


def test_long_password_suffix_is_significant():
    prefix = "å" * 40
    stored = hash_password(prefix + "one")
    assert verify_password(prefix + "one", stored)
    assert not verify_password(prefix + "two", stored)


def test_unavailable_revocation_service_blocks_authorization(client, user_headers):
    with patch("app.workers.queue.get_redis", side_effect=ConnectionError):
        assert client.get("/api/projects", headers=user_headers).status_code == 503
        assert client.get("/ready").status_code == 503


def test_persisted_job_survives_lost_queue_notification(client, user_headers, project):
    from app.workers.jobs import dispatch, pending_leases
    base = f"/api/projects/{project['id']}"
    with patch("app.workers.queue.JobQueue.enqueue", side_effect=ConnectionError):
        assert client.post(base + "/analyze", headers=user_headers).status_code == 202
        assert client.post(base + "/analyze", headers=user_headers).status_code == 409
    lease, = pending_leases()
    dispatch(lease)
    dispatch(lease)
    assert client.get(base + "/analysis", headers=user_headers).status_code == 200
    assert len(client.get(base + "/agents", headers=user_headers).json()) == 1


def test_docker_connection_denial_is_not_an_app_failure():
    from app.tools.isolated import SandboxUnavailable, run_isolated
    from subprocess import CompletedProcess
    denied = CompletedProcess([], 1, b"", b"permission denied while trying to connect to the docker API")
    with patch("app.tools.isolated.subprocess.run", return_value=denied):
        with pytest.raises(SandboxUnavailable):
            run_isolated("browser", {}, 5)
