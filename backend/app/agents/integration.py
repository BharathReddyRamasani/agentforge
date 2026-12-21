"""AGENT 8 — Integration Agent. Performs a REAL static contract check: extracts the API
targets from the generated frontend and the routes from the generated backend, and compares."""

import ast
import json
import re

from app.agents.base import BaseAgent
from app.agents.prompts.engineering_phase import INTEGRATION_PROMPT
from app.core.logging import get_logger
from app.services import workspace
from app.schemas.engineering import IntegrationCheck, IntegrationResult

logger = get_logger("agentforge.agents.integration")


class IntegrationAgent(BaseAgent):
    name = "Integration Agent"
    stage = "integration"
    task = "validate_integration"
    output_schema = IntegrationResult
    rag_types = ["architecture", "backend", "frontend", "database"]

    def system_prompt(self) -> str:
        return INTEGRATION_PROMPT

    def retrieval_query(self, payload_input: dict) -> str:
        return "frontend backend api endpoints integration auth flow"

    def check_contracts(self, project_id: int, entities: list[dict]) -> dict:
        """Real integration check: compare the React frontend's entity config + API
        targets with the generated backend routes."""
        fs = workspace.workspace_fs(project_id)
        issues: list[str] = []
        checks: list[dict] = []
        frontend_ok = fs.exists("application/frontend/src/App.tsx")
        entities_ok = fs.exists("application/frontend/src/entities.ts")
        backend_ok = fs.exists("application/backend/main.py")
        if not frontend_ok:
            issues.append("application/frontend/src/App.tsx is missing")
        if not entities_ok:
            issues.append("application/frontend/src/entities.ts is missing")
        if not backend_ok:
            issues.append("application/backend/main.py is missing")
        routes = set()
        if backend_ok:
            try:
                tree = ast.parse(fs.read_file("application/backend/main.py"))
            except SyntaxError:
                issues.append("Generated backend has invalid Python syntax")
            else:
                for node in tree.body:
                    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for dec in node.decorator_list:
                        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                                and isinstance(dec.func.value, ast.Name) and dec.func.value.id == "app"):
                            continue
                        path = dec.args[0] if dec.args else next(
                            (kw.value for kw in dec.keywords if kw.arg == "path"), None)
                        if isinstance(path, ast.Constant) and isinstance(path.value, str):
                            routes.add((dec.func.attr.upper(), re.sub(r"\{[^}]+\}", "{}", path.value)))
        views = []
        if entities_ok:
            source = fs.read_file("application/frontend/src/entities.ts")
            config = re.search(r"export const ENTITIES: EntityConfig\[\] = (\[.*?\]);", source, re.DOTALL)
            try:
                if not config:
                    raise ValueError
                views = [item["plural"] for item in json.loads(config[1])]
                if not all(isinstance(name, str) and name for name in views):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                issues.append("Invalid frontend ENTITIES configuration")
                views = []
        for plural in views:
            collection = "/api/" + plural
            for method, path in (("GET", collection), ("POST", collection),
                                 ("PUT", collection + "/{}"), ("DELETE", collection + "/{}")):
                if (method, path) not in routes:
                    issues.append(f"Missing backend route {method} {path}")

        auth_issues = []
        client = "application/frontend/src/api/client.ts"
        code = fs.read_file(client) if fs.exists(client) else ""
        for method, endpoint in (("POST", "login"), ("POST", "register"), ("GET", "me")):
            path = "/api/auth/" + endpoint
            if (method, path) not in routes:
                auth_issues.append(f"Missing backend route {method} {path}")
            if not re.search(r"""["'`]""" + re.escape(path) + r"""["'`]""", code):
                auth_issues.append(f"Missing client endpoint {path}")
        auth_ok = not auth_issues
        issues.extend(auth_issues)
        checks.append({"area": "API connectivity", "status": "pass" if not issues else "fail",
                       "detail": "; ".join(issues[:5]) or "Generated entity operations have matching backend routes."})
        checks.append({"area": "Authentication flow", "status": "pass" if auth_ok else "fail",
                       "detail": "; ".join(auth_issues) or "Login, registration and profile paths present."})
        return {"checks": checks, "issues": issues, "auth_ok": auth_ok}

    def _execute(self, db, project, task, payload_input):
        result, usage = super()._execute(db, project, task, payload_input)
        real = self.check_contracts(project.id, payload_input.get("entities", []))
        result.checks.extend(IntegrationCheck(**c) for c in real["checks"])
        if real["issues"]:
            result.api_connectivity = "fail"
        if not real["auth_ok"]:
            result.auth_flow = "fail"
        return result, usage
