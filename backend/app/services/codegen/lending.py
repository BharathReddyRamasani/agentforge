"""Compile the supported two-field active-loan contract into the standard application."""
from pathlib import Path

from app.services.codegen.checkout import checkout_design


def compiler_for(context, mode):
    if mode == "advanced":
        return None
    from app.agents.planning import local_plan
    plan, supported = local_plan(context["analysis"], context["requirement"])
    if not supported:
        return None
    from app.schemas.plan import TracedPlanningResult
    if TracedPlanningResult.model_validate(plan).model_dump() != context["plan"]:
        return None
    scope = plan["prototype_scope"]
    design = checkout_design(dict(requirement=context["requirement"], prototype_scope=scope),
                             scope["acceptance_criteria"])
    approved = context["approved_prototype"].get("journeys")
    expected = design.model_dump()["journeys"]
    if approved != expected:
        # Older approvals predate the optional choices field. Do not discard
        # any other difference in the approved interaction contract.
        for journey in expected:
            for step in journey["steps"] + journey["after_reload"]:
                if not step["choices"]:
                    del step["choices"]
    if approved != expected:
        return None
    return LendingCompiler()


ENDPOINTS = [dict(method=method, path="/api/" + path, auth_required=path not in ("auth/login", "auth/register"))
             for method, path in [("POST", "auth/login"), ("POST", "auth/register"), ("GET", "auth/me"),
                                  ("GET", "loans"), ("POST", "loans"), ("GET", "loans/{item_id}"),
                                  ("PUT", "loans/{item_id}"), ("DELETE", "loans/{item_id}")]]

TESTS = '''def test_loan_lifecycle(client, auth_headers):
    from uuid import uuid4
    tag = uuid4().hex
    def lend(code, borrower):
        return client.post("/api/loans", headers=auth_headers, json={"tag": code, "borrower": borrower})
    assert lend(tag, "  ").status_code == 422
    first = lend(tag, "Mira")
    assert first.status_code == 201
    assert lend(" " + tag.upper(), "Sam").status_code == 409
    path = "/api/loans/" + str(first.json()["id"])
    assert client.get(path, headers=auth_headers).json()["borrower"] == "Mira"
    assert client.delete(path, headers=auth_headers).status_code == 204
    assert lend(tag, "Sam").status_code == 201
'''


class LendingCompiler:
    name = "local"

    def complete_json(self, system, payload, schema, task_name, max_retries=0):
        if task_name == "design_architecture":
            result = dict(summary="Authenticated equipment desk with one active loan per normalized tag.",
                          modules=["Identity", "Active loans", "Search and return"], api_endpoints=ENDPOINTS,
                          frontend_architecture="React dashboard and record management",
                          backend_architecture="FastAPI owner-scoped writes and authenticated reads",
                          database_architecture="SQLAlchemy with a unique index on normalized asset tags")
        elif task_name == "design_database":
            result = dict(entities=[dict(name="Loan", table="loans", fields=[
                dict(name="tag", unique_key=True, nullable=False), dict(name="borrower", nullable=False)])])
        elif task_name == "design_backend":
            result = dict(endpoints=ENDPOINTS, edits=[
                dict(path="backend/schemas.py",
                     before='    borrower: str = ""\n\n\nclass LoanOut(BaseModel):',
                     after='    borrower: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]\n\n\nclass LoanOut(BaseModel):')])
        elif task_name == "design_frontend":
            result = dict(pages=["Lend equipment", "Search and return"], edits=[
                dict(path="frontend/src/pages/Dashboard.tsx", before="",
                     after=Path(__file__).with_name("loan_desk.tsx").read_text(encoding="utf8"))])
        elif task_name == "generate_tests":
            result = dict(source=TESTS)
        else:
            raise ValueError("Unsupported compiler operation")
        return schema.model_validate(result), {"provider": self.name, "tokens": 0}
