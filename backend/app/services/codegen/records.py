"""Closed record-management contract shared by planning, preview and delivery."""
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from app.schemas.analysis import RequirementAnalysisResult
from app.schemas.plan import TracedPlanningResult
from app.schemas.prototype import JourneyDesign, Theme

_BRIEF = re.compile(
    r"(?:(?:build|create|make) (?:me )?)?(?:a |an )?(?:simple |private )?"
    r"([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*){0,3}) (tracker|catalog|directory|register)"
    r"(?: (?:web )?app)? with (?:text )?fields?[: ]+(.+?)\.?", re.I | re.ASCII)
_UNSUPPORTED = re.compile(r"\b(?:public|shared|automatic|automated|real-time|realtime|multi-user|collaborative|"
                          r"ai|live|offline|encrypted|mobile|and|with|without|send|sync|notify|must|requires?)\b", re.I)


def _fields(raw):
    names = tuple(re.split(r"\s*,\s*(?:and )?|\s+and\s+", raw.lower()))
    if len(set(names)) != len(names) or not 1 <= len(names) <= 6:
        return ()
    if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", n) or n.endswith("_id")
           or n in {"id", "owner", "password", "token", "secret", "role", "metadata", "registry",
                    "schema", "model_config", "password_hash", "constructor", "prototype", "api_key"}
           or n.startswith(("model_", "password", "secret")) for n in names):
        return ()
    return names


def parse(brief):
    text = " ".join(brief.split())
    # Accept an explicit list of already implemented operations only.
    text = re.sub(r"[.;] (?:support |allow )?(?:add|create), (?:edit|update), delete,? and search records\.?$",
                  "", text, flags=re.I | re.ASCII)
    # Translate only explicit CRUD briefs. Never discard unmatched clauses.
    alt = re.fullmatch(r"(?:(?:build|create|make) (?:a )?crud app for |track |manage )"
                       r"([a-z0-9 -]{1,60}) (with (?:text )?fields?[: ]+.+)", text, re.I | re.ASCII)
    if alt:
        text = f"{alt[1]} tracker {alt[2]}"
    match = _BRIEF.fullmatch(text)
    if not match or _UNSUPPORTED.search(match[1]) or len(match[1]) > 60:
        return None
    fields = _fields(match[3])
    if len(fields) < 2:
        return None
    return RecordCompiler((match[1] + " " + match[2]).title(), fields)


def for_plan(db, req, plan=None):
    """Reconstruct only verified versions. Never infer capabilities from project metadata."""
    from app.models.artifacts import PlanVersion
    spec = parse(req.content)
    if not spec or req.analysis != spec.analysis().model_dump():
        return None
    if not plan:
        return spec
    versions = []
    while plan:
        versions.append(plan)
        if not plan.revision_of:
            break
        if plan.revision_of >= plan.version:
            return None
        plan = db.query(PlanVersion).filter_by(project_id=req.project_id, version=plan.revision_of).first()
        if plan is None:
            return None
    for item in reversed(versions):
        if item.revision_of:
            spec = spec.revise(item.feedback or "")
        if not spec or item.plan != spec.plan().model_dump():
            return None
    return spec


@dataclass(frozen=True)
class RecordCompiler:
    title: str
    fields: tuple[str, ...]
    name = "local"

    def revise(self, feedback):
        match = re.fullmatch(r"add (?:a )?(?:text )?fields?[: ]+(.+?)\.?", feedback.strip(), re.I)
        additions = _fields(match[1]) if match else ()
        if not additions or set(additions).intersection(self.fields) or len(self.fields + additions) > 6:
            return None
        return replace(self, fields=self.fields + additions)

    @property
    def criteria(self):
        return [f"Add a record with required text fields {', '.join(self.fields)}.",
                f"Update and delete by unique {self.fields[0]}.",
                "List and search records by text."]

    def analysis(self):
        return RequirementAnalysisResult(
            project_name=self.title, purpose=f"Maintain private records in {self.title}.",
            core_value_proposition="Search and maintain your records", target_users=["Account owners"],
            primary_user_flow=self.criteria, acceptance_criteria=self.criteria,
            functional_requirements=[dict(id=f"F{i}", title=c) for i, c in enumerate(self.criteria, 1)],
            non_functional_requirements=[dict(id="N1", title="Persist records separately per account")])

    def plan(self):
        return TracedPlanningResult(
            summary=f"Local record compiler. Required text fields (up to 255 characters) are {', '.join(self.fields)}. "
                    f"The first field, {self.fields[0]}, identifies a record per account. Preview data is temporary.",
            prototype_scope=dict(goal=self.title, screens=[dict(name=self.title)], include=self.criteria,
                                 acceptance_criteria=self.criteria, interactions=self.criteria,
                                 representative_data=[" · ".join(f"Example {i}" for i in range(len(self.fields)))]),
            full_application_plan=dict(phases=[
                dict(name="Build", tasks=self.criteria, completion_criteria=self.criteria),
                dict(name="Verify", tasks=["Check authentication, account isolation and persistence"],
                     depends_on=["Build"], completion_criteria=["API tests and approved journeys pass"])]),
            requirement_delivery=[dict(requirement_id=f"F{i}", prototype_criteria=[i], engineering_phase="Build")
                                  for i in range(1, 4)] + [dict(requirement_id="N1", engineering_phase="Verify",
                                  deferred_reason="Check persistence and isolation in the generated application")])

    def design(self):
        ids = ["field-" + f for f in self.fields]
        samples = ["Entry-42"] + [f"Sample {i}" for i in range(1, len(ids))]
        revised = [*samples[:-1], "Revised"]
        def step(action, target, value=""):
            return dict(action=action, target=target, value=value)
        def act(button, text):
            return [step("click", button), step("expect", "result", text)]
        search = [step("fill", "query", samples[0]), *act("search", "1 result: " + " · ".join(revised))]
        steps = [step("fill", key, value) for key, value in zip(ids, samples)]
        steps += act("add", "Saved " + " · ".join(samples))
        steps += [step("fill", ids[-1], revised[-1]), *act("update", "Updated " + " · ".join(revised))]
        steps += search + act("delete", "Deleted " + " · ".join(revised))
        steps += act("search", "0 results") + act("add", "Saved " + " · ".join(revised))
        bindings = [dict(button=op, operation=op, fields=fields, result="result", unique_key=op == "add")
                    for op, fields in [("add", ids), ("update", ids), ("delete", ids[:1]), ("search", ["query"])]]
        return JourneyDesign(journeys=[dict(name="Create, edit, search and remove records", criteria=[1, 2, 3],
            screen=self.title, steps=steps, local_actions=bindings, persists_record=True, after_reload=search)])

    @property
    def entities(self):
        return [dict(name="Entry", table="entries", fields=[
            dict(name="attr_" + field, unique_key=i == 0, nullable=False)
            for i, field in enumerate(self.fields)])]

    def backend_edits(self):
        from app.services.codegen.backend_app import generate_backend_files
        path = "backend/schemas.py"
        source = generate_backend_files(self.entities, self.title)[path]
        before, tail = source.split("class EntryCreate(BaseModel):")
        create, after = tail.split("class EntryOut(BaseModel):")
        constrained = create.replace('str = ""', 'Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]')
        return [dict(path=path, before="", after=before + "class EntryCreate(BaseModel):" + constrained
                     + "class EntryOut(BaseModel):" + after)]

    def frontend_edits(self):
        source = Path(__file__).with_name("records.tsx").read_text(encoding="utf8")
        return [dict(path="frontend/src/pages/Dashboard.tsx", before="",
                     after=source.replace("__FIELDS__", json.dumps(self.fields)).replace("__TITLE__", json.dumps(self.title)))]

    def complete_json(self, system, payload, schema, task_name, max_retries=0):
        data = payload["input"]
        endpoints = [dict(method=m, path="/api/" + p, auth_required=p not in ("auth/login", "auth/register"))
                     for m, p in (("POST","auth/register"), ("POST","auth/login"), ("GET","auth/me"),
                                  ("GET","entries"), ("POST","entries"), ("GET","entries/{item_id}"),
                                  ("PUT","entries/{item_id}"), ("DELETE","entries/{item_id}"))]
        if task_name == "analyze_requirement":
            result = self.analysis().model_dump()
        elif task_name in ("plan_application", "revise_plan"):
            result = self.plan().model_dump()
        elif task_name == "design_prototype_journeys":
            result = self.design().model_dump()
        elif task_name == "design_architecture":
            result = dict(summary=self.title + " with authenticated, private records.",
                          modules=["Authentication", "Record management"], api_endpoints=endpoints,
                          frontend_architecture="React forms and search", backend_architecture="FastAPI protected CRUD",
                          database_architecture="SQLAlchemy with owner-scoped uniqueness")
        elif task_name == "design_database":
            result = dict(entities=self.entities)
        elif task_name == "design_backend":
            result = dict(endpoints=endpoints, edits=self.backend_edits())
        elif task_name == "design_frontend":
            result = dict(pages=[self.title], edits=self.frontend_edits())
        elif task_name == "generate_tests":
            result = dict(source=self.tests())
        elif task_name in ("validate_integration", "review_project", "security_audit"):
            result = self.verify(task_name, data)
        else:
            raise ValueError(f"Unsupported local operation {task_name}")
        return schema.model_validate(result), {"provider": "local", "model": "record-compiler", "tokens": 0}

    def tests(self):
        keys = ["attr_" + field for field in self.fields]
        return f'''def test_required_fields_and_unique_key(client, auth_headers):
    from uuid import uuid4
    path = "/api/entries"
    fields = {keys!r}
    payload = dict.fromkeys(fields, uuid4().hex)
    assert client.get(path).status_code == 401
    for field in fields:
        assert client.post(path, json={{**payload, field: " "}}, headers=auth_headers).status_code == 422
    assert client.post(path, json=payload, headers=auth_headers).status_code == 201
    payload[fields[0]] = " " + payload[fields[0]].upper()
    assert client.post(path, json=payload, headers=auth_headers).status_code == 409
'''

    def verify(self, task, data):
        """Limit local review to exact artifacts from the maintained generators."""
        from app.services.codegen.backend_app import generate_backend_files
        from app.services.codegen.database_sql import generate_database_files
        from app.services.codegen.react_app import generate_frontend_files
        expected = {**generate_backend_files(self.entities, self.title),
                    **generate_database_files(self.entities, self.title),
                    **generate_frontend_files(self.entities, self.title, self.analysis().core_value_proposition, Theme().model_dump())}
        for edit in self.backend_edits() + self.frontend_edits():
            expected[edit["path"]] = edit["after"]
        files = data["source_files"]
        extensions = (".py", ".js", ".jsx", ".ts", ".tsx")
        if task != "validate_integration":
            extensions += (".html", ".json", ".css", ".svg")
        for path in set(files) | set(expected):
            if path.startswith(("backend/", "frontend/")) and path.endswith(extensions):
                if path not in expected or expected[path] != files.get(path):
                    raise ValueError("Unexpected executable source during local review: " + path)
        if task == "validate_integration":
            return dict(api_connectivity="pass", auth_flow="pass", data_flow="pass", checks=[
                dict(area="Record contract", status="pass", detail="API, database and form sources match the same schema.")])
        if task == "review_project":
            if data["approved_prototype"]["journeys"] != self.design().model_dump()["journeys"] or "status=passed" not in data["test_summary"]:
                raise ValueError("Missing approved interaction or test evidence")
            return dict(requirement_compliance="Approved record journeys passed",
                        architecture_consistency="Executable templates match", implementation_completeness=data["test_summary"],
                        code_quality="Local template and build checks only", verdict="approved")
        return dict(checks=[dict(area="Template integrity", status="pass",
                                 detail="Verified generated authentication and owner-scoped code against local templates.")],
                    critical_issues=0, verdict="pass")
