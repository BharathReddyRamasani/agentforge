"""AGENT 9 — Testing Agent (generate + execute)."""

import ast

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.agents.prompts.quality_phase import TESTING_PROMPT
from app.core.logging import get_logger
from app.models.execution import TestRun
from app.models.project import Project
from app.schemas.engineering import CodeGenResult
from app.services import workspace
from app.services.codegen.tests_gen import generate_tests_files
from app.tools.testing import TestSuiteResult, run_pytest_tests

logger = get_logger("agentforge.agents.testing")


class WorkflowTests(BaseModel):
    source: str = Field(min_length=1)

    @field_validator("source")
    @classmethod
    def validate_module(cls, source):
        from app.services.codegen.source_edits import checked_python
        source, tree = checked_python(source, "tests/test_workflows.py")
        from app.core.guardrails import LLMGuardrails
        if not LLMGuardrails.validate_code_safety("tests/test_workflows.py", source).passed:
            raise ValueError("Generated tests failed static safety checks")
        tests = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
        if not any(isinstance(node, ast.Assert) for test in tests for node in ast.walk(test)):
            raise ValueError("Include an executable test function with a domain outcome assertion")
        return source


_STRICT_PRIVATE_TABLES = {
    "messages", "favorites", "wishlists", "orders", "carts", "cart_items", "order_items",
    "bookings", "appointments", "invoices", "payments", "notifications", "audit_logs", "profiles",
}


def _is_caller_filtered(body_src: str) -> bool:
    import re
    return bool(
        re.search(
            r"\bfilter_by\([^)]*\b(owner_id|user_id)\s*=|\b(owner_id|user_id)\s*==|==\s*(owner_id|user_id)\b",
            body_src,
        )
    )


def _detect_shared_read_tables(backend_main_src: str, entities: list[dict]) -> set[str]:
    """Identify catalog/shared resources whose GET endpoint intentionally omits owner_id filtering
    while PUT and DELETE strictly remain owner-protected."""
    if not backend_main_src.strip():
        return set()
    try:
        tree = ast.parse(backend_main_src)
    except SyntaxError:
        return set()

    handlers: dict[tuple[str, str], str] = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body_src = "\n".join(ast.get_source_segment(backend_main_src, stmt) or "" for stmt in node.body)
        for dec in node.decorator_list:
            if (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in {"get", "put", "delete"}
                and dec.args
                and isinstance(dec.args[0], ast.Constant)
                and isinstance(dec.args[0].value, str)
            ):
                handlers[(dec.func.attr.lower(), dec.args[0].value)] = body_src

    shared: set[str] = set()
    from app.services.codegen.backend_app import _plural
    for e in entities:
        if e.get("name") == "User":
            continue
        plural = (e.get("table") or _plural(e["name"])).lower()
        if plural in _STRICT_PRIVATE_TABLES:
            continue
        get_list = handlers.get(("get", f"/api/{plural}"), "")
        put_item = handlers.get(("put", f"/api/{plural}/{{item_id}}"), "")
        del_item = handlers.get(("delete", f"/api/{plural}/{{item_id}}"), "")
        if (
            get_list
            and not _is_caller_filtered(get_list)
            and _is_caller_filtered(put_item)
            and _is_caller_filtered(del_item)
        ):
            shared.add(plural)
    return shared


class TestingAgent(BaseAgent):
    name = "Testing Agent"
    stage = "testing"
    task = "generate_tests"
    output_schema = CodeGenResult
    rag_types = ["analysis", "architecture", "requirement", "database"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.provider.name != "mock":
            self.output_schema = WorkflowTests

    def system_prompt(self) -> str:
        if self.provider.name == "mock":
            return TESTING_PROMPT
        return """Write one pytest module exercising the approved business workflows against the actual
generated backend. Return its Python source in the source field. Use the supplied baseline module for
fixture and import conventions. Include concrete input values, expected outcomes and an edge case.
Keep each test isolated; use the real application routes and database. The baseline already covers
auth and generic CRUD. For ML assert that different inputs or training data produce correct results."""

    def retrieval_query(self, payload_input: dict) -> str:
        analysis = payload_input.get("analysis", {}) or {}
        return f"{analysis.get('project_name', '')} tests pytest auth CRUD entities"

    def write_tests(self, db: Session, project: Project, entities: list[dict], app_name: str, generated) -> dict[str, str]:
        fs = workspace.workspace_fs(project.id)
        try:
            backend_main = fs.read_file("application/backend/main.py")
        except Exception:
            backend_main = ""
        shared_reads = _detect_shared_read_tables(backend_main, entities)
        files = generate_tests_files(entities, app_name, shared_read_tables=shared_reads)
        if isinstance(generated, WorkflowTests):
            files["tests/test_workflows.py"] = generated.source
        namespaced = {f"application/{p}": c for p, c in files.items()}
        for rel_path, content in namespaced.items():
            fs.write_file(rel_path, content)
        return namespaced

    def run_tests(self, db: Session, project: Project, run_id: str, iteration: int) -> TestSuiteResult:
        """Execute the generated test suite in a sandboxed subprocess and record results."""
        app_root = workspace.application_dir(project.id)
        tests_path = app_root / "tests"
        result = run_pytest_tests(str(tests_path), cwd=str(app_root))
        run = TestRun(
            project_id=project.id,
            run_id=run_id,
            iteration=iteration,
            total=result.total,
            passed=result.passed,
            failed=result.failed,
            status=result.status,
            output=result.output[-8000:],
        )
        db.add(run)
        db.commit()
        return result
