"""AGENT 8 — Integration Agent. Performs a REAL static contract check: extracts the API
targets from the generated frontend and the routes from the generated backend, and compares."""

import ast
import json
import re

from app.agents.base import BaseAgent
from app.agents.prompts.engineering_phase import INTEGRATION_PROMPT
from app.core.logging import get_logger
from app.services import workspace
from app.services.codegen.entities import normalize_entities
from app.schemas.engineering import IntegrationCheck, IntegrationResult

logger = get_logger("agentforge.agents.integration")


def _ownership(handler, model):
    """Report only direct bindings in this POST handler, never nearby functions."""
    if handler is None:
        return None
    args = handler.args
    positional = args.posonlyargs + args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
    auth = {arg.arg for arg, default in zip(positional + args.kwonlyargs, defaults + args.kw_defaults)
            if default and ast.unparse(default) == "Depends(require_auth)"}
    for statement in handler.body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
            continue
        call = statement.value
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != model:
            continue
        for kw in call.keywords:
            if kw.arg == "owner_id":
                if isinstance(kw.value, ast.Name) and kw.value.id in auth:
                    return "owner_id=" + kw.value.id + " from Depends(require_auth)"
                if isinstance(kw.value, ast.Attribute) and kw.value.attr == "owner_id":
                    if isinstance(kw.value.value, ast.Name) and kw.value.value.id in {
                        a.arg for a in positional + args.kwonlyargs if a.annotation
                        and ast.unparse(a.annotation) == model + "Create"
                    }:
                        return "client-controlled"
    return None


def _unchanged_application(files, scaffold):
    # Compare every integration input, including any extra custom modules.
    if not scaffold or not {"backend/models.py", "backend/main.py", "backend/schemas.py",
                            "backend/security.py", "frontend/src/api/client.ts",
                            "frontend/src/entities.ts", "frontend/src/App.tsx"} <= scaffold.keys():
        return False
    expected = {k: v for k, v in scaffold.items() if k.startswith(("backend/", "frontend/"))
                and k.endswith((".html", ".tsx", ".ts", ".jsx", ".js", ".json", ".css", ".py", ".svg"))}
    return files == expected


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
        routes = {}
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
                            key = dec.func.attr.upper(), re.sub(r"\{[^}]+\}", "{}", path.value)
                            if key in routes:
                                issues.append(f"Duplicate backend route {key[0]} {key[1]}")
                            routes[key] = node
        views = []
        configs = []
        if entities_ok:
            source = fs.read_file("application/frontend/src/entities.ts")
            config = re.search(r"export const ENTITIES: EntityConfig\[\] = (\[.*?\]);", source, re.DOTALL)
            try:
                if not config:
                    raise ValueError
                configs = json.loads(config[1])
                views = [item["plural"] for item in configs]
                if not all(isinstance(name, str) and name for name in views):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                issues.append("Invalid frontend ENTITIES configuration")
                configs = []
                views = []
        evidence = []
        data_issues = []
        schemas = {}
        schema_path = "application/backend/schemas.py"
        if fs.exists(schema_path):
            try:
                declarations = ast.parse(fs.read_file(schema_path)).body
            except SyntaxError:
                data_issues.append("Generated backend/schemas.py has invalid Python syntax")
            else:
                for cls in declarations:
                    if isinstance(cls, ast.ClassDef):
                        schemas[cls.name] = {f.target.id: f for f in cls.body if isinstance(f, ast.AnnAssign)
                                             and isinstance(f.target, ast.Name)}
        expected = {e["name"].lower(): e for e in normalize_entities(entities) if e["name"] != "User"}
        for config in configs:
            key = config.get("key")
            entity = expected.get(key) if isinstance(key, str) else None
            if not entity:
                continue  # Custom views are reviewed against the supplied sources.
            model, table = entity["name"], entity["table"]
            if config["plural"] != table:
                issues.append(f"ENTITIES[{key}] maps to /api/{config['plural']}, expected /api/{table}")
                continue
            path = "/api/" + table
            handler = routes.get(("POST", path))
            owner = _ownership(handler, model)
            if owner == "client-controlled":
                data_issues.append(f"POST {path} reads owner_id from the request body instead of authentication")
            schema = model + "Create"
            fields = schemas.get(schema)
            uses_schema = handler and any(arg.annotation and ast.unparse(arg.annotation) == schema
                                          for arg in handler.args.args + handler.args.kwonlyargs)
            if uses_schema and fields and "owner_id" in fields and fields["owner_id"].value is None:
                data_issues.append(f"POST {path} requires client ownership in {schema}. Assign it from authentication.")
            evidence.append({"entity_key": key, "model": model, "collection": path,
                             "create_schema": schema if uses_schema else None,
                             "declared_body_fields": sorted(fields) if uses_schema and fields is not None else None,
                             "post_handler": handler.name if handler else None,
                             "owner_binding": owner or "custom or unresolved; inspect handler"})
        for plural in views:
            collection = "/api/" + plural
            for method, path in (("GET", collection), ("POST", collection), ("GET", collection + "/{}"),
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
        for item in evidence:
            if item["owner_binding"].startswith("owner_id="):
                checks.append({"area": "Server-assigned ownership", "status": "pass",
                               "detail": f"POST {item['collection']} constructs {item['model']} with {item['owner_binding']}."})
        for detail in data_issues:
            checks.append({"area": "Data flow", "status": "fail", "detail": detail})
        return {"checks": checks, "issues": issues + data_issues, "auth_ok": auth_ok,
                "api_ok": not issues, "data_ok": not data_issues, "evidence": evidence}

    def _execute(self, db, project, task, payload_input):
        real = self.check_contracts(project.id, payload_input.get("entities", []))
        checks = [IntegrationCheck(**c) for c in real["checks"]]
        unchanged = self.provider.name == "free_pool" and _unchanged_application(
            payload_input.get("source_files", {}), payload_input.get("scaffold"))
        if real["issues"] or unchanged:
            # Fail fast on proven defects. Only exact generator output can skip custom review.
            status = "pass" if unchanged and not real["issues"] else "unchecked"
            if status == "pass":
                checks.append(IntegrationCheck(area="Data flow", status="pass",
                              detail="Frontend, API and model sources match the generated contract."))
            return IntegrationResult(
                api_connectivity="pass" if real["api_ok"] else "fail",
                data_flow=status if real["data_ok"] else "fail",
                auth_flow=status if real["auth_ok"] else "fail", checks=checks
            ), {"provider": "local", "model": "contract-checker", "tokens": 0}
        result, usage = super()._execute(db, project, task, {
            **payload_input, "contract_evidence": real["evidence"],
            "entities": normalize_entities(payload_input.get("entities", [])),
        })
        result.checks.extend(checks)
        return result, usage
