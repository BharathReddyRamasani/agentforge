"""Deployment Agent codegen: generates real deployment configuration for the generated app."""

from pathlib import Path

from app.tools.docker_tool import (
    compose_content,
    dockerfile_content,
    env_template_content,
    start_script_content,
)


def generate_deployment_files(app_name: str) -> dict[str, str]:
    return {
        "deployment/application-ci.yml": Path(__file__).with_name("application-ci.yml").read_text(encoding="utf-8"),
        "deployment/Dockerfile": dockerfile_content(app_name),
        "deployment/docker-compose.yml": compose_content(app_name),
        "deployment/.env.example": env_template_content(),
        "deployment/start.bat": start_script_content(),
        "deployment/start.sh": '#!/bin/sh\nset -eu\ncd "$(dirname "$0")/.."\npython -m pip install -r backend/requirements.txt\nexec python -m uvicorn main:app --app-dir backend --port 8001\n',
    }
