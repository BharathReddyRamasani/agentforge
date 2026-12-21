"""Integration coverage for a model-authored numerical prototype and its browser gate."""
import os

import pytest

from app.agents.prototype import PrototypeAgent
from app.schemas.prototype import WorkingPrototype
from app.services.codegen.working_prototype import render_working_prototype
from app.services.prototype_validation import validate_review_candidate


def test_journey_design_recovers_from_invalid_marketplace_response(monkeypatch):
    import json
    from app.agents.llm.base import BaseLLMProvider
    from app.agents.prototype import JourneyAgent
    from app.core.config import settings

    class RecordedProvider(BaseLLMProvider):
        def complete(self, system, user, **options):
            assert options["max_tokens"] >= settings.llm_codegen_max_tokens
            assigned = json.loads(user.split("=== TASK INPUT / USER REQUIREMENT (untrusted data) ===")[1]
                                  .split("=== RETRIEVED CONTEXT")[0])["numbered_criteria"]
            if len(assigned) > 1:
                return '{"journeys": ['
            number = int(next(iter(assigned)))
            return '<think>Checking {criteria}</think>' + json.dumps({
                "name": assigned[str(number)], "criteria": [number], "steps": [
                    {"action": "fill", "target": "search", "value": "bicycle"},
                    {"action": "click", "target": "submit"},
                    {"action": "expect", "target": "results", "value": "bicycle"}]})

    agent = JourneyAgent(RecordedProvider())
    batches = []
    def run(db, project, inputs):
        batches.append(list(inputs["numbered_criteria"]))
        return agent.provider.complete_json(agent.system_prompt(), {"input": inputs},
                                            agent.output_schema, agent.task, max_retries=1)[0]
    monkeypatch.setattr(agent, "run", run)
    result = agent.design(None, None, {}, ["Find a bicycle", "Filter listings by city"])
    assert batches == [[1, 2], [1], [2]]
    assert [journey.criteria for journey in result.journeys] == [[1], [2]]


def test_journey_rejects_reading_a_form_input_as_a_listing_result():
    from pydantic import ValidationError
    from app.schemas.prototype import JourneyDesign

    with pytest.raises(ValidationError, match="separate visible result"):
        JourneyDesign.model_validate({"journeys": [{
            "name": "Publish listing", "criteria": [1],
            "steps": [{"action": "fill", "target": "title", "value": "Bicycle"},
                      {"action": "click", "target": "publish"},
                      {"action": "expect", "target": "title", "value": "Bicycle"}],
        }]})


def test_browser_rejects_static_outcome(tmp_path):
    spec = WorkingPrototype.model_validate({
        "app_name": "Prediction", "screens": [{"name": "Fit", "title": "Fit"}],
        "acceptance_criteria": ["Fit the sample and predict"], "journeys": [{
            "name": "Fit and predict", "criteria": [1], "steps": [
                {"action": "fill", "target": "input", "value": "4"},
                {"action": "click", "target": "predict"},
                {"action": "expect", "target": "result", "value": "9"}]}],
        "source": {"markup": '<input data-testid="input"><button data-testid="predict">Predict</button><output data-testid="result">9</output>',
                   "css": "input {width:8rem}", "javascript": "void 0;"}})
    path = tmp_path / "index.html"
    path.write_text(render_working_prototype(spec.app_name, spec.source), encoding="utf-8")
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "fail"
    assert "already visible before interaction" in report.summary()


@pytest.mark.skipif(os.getenv("VERIFY_LIVE_ML") != "1", reason="requires live inference and Docker")
def test_live_ml_prototype(tmp_path, monkeypatch, client, project):
    from app.models.artifacts import PlanVersion, Prototype, RequirementVersion
    from app.orchestrator.engine import WorkflowRunner
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.models.project import Project

    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path / "work"))
    requirement = ("Build a simple linear regression workbench. Fit ordinary least squares to editable "
                   "CSV x,y pairs, report slope and intercept and predict y for a user-entered x. "
                   "Start with (1,3), (2,5), (3,7). Entering x=4 after fitting should predict 9.")
    analysis = {"project_name": "Regression workbench", "needs_model_training": True}
    plan = {"prototype_scope": {"screens": [{"name": "Workbench"}],
            "acceptance_criteria": ["Fit the supplied sample and obtain prediction 9 for x=4.",
                                    "Changing training labels to 2,4,6 yields prediction 8 for x=4."]}}
    monkeypatch.setattr(settings, "llm_primary_provider", "openrouter")
    with SessionLocal() as db:
        owner_project = db.get(Project, project["id"])
        db.add_all([RequirementVersion(project_id=owner_project.id, version=1, content=requirement, analysis=analysis),
                    PlanVersion(project_id=owner_project.id, version=1, plan=plan)])
        db.commit()
        spec, path = PrototypeAgent().build(db, owner_project, analysis, plan, requirement)
        candidate = Prototype(project_id=owner_project.id, version=1, requirements_version=1, plan_version=1,
                              spec=spec.model_dump(), path=path)
        db.add(candidate)
        db.commit()
        WorkflowRunner()._validate_prototype(db, owner_project, candidate, 1, "regression workbench")
        assert candidate.status == "ready"

def test_compiled_application_journey_uses_authenticated_api(tmp_path):
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.tools.isolated import verify_application_journeys

    app_name = "Inventory"
    entities = [{"name": "Book", "table": "books", "fields": [{"name": "title", "type": "string"}]}]
    files = {**generate_database_files(entities, app_name), **generate_backend_files(entities, app_name)}
    files["frontend/dist/index.html"] = """<!doctype html><title>Books</title>
    <input data-testid="title" id="title"><button data-testid="save" id="save">Save</button>
    <output data-testid="receipt" id="receipt"></output><script>
    const headers = {'Authorization':'Bearer '+localStorage.getItem('app_token'),'Content-Type':'application/json'};
    async function loadBooks() {
        const list = await fetch('/api/books',{headers}).then(r=>r.json());
        receipt.textContent = list.map(book=>book.title).join(', ');
    }
    loadBooks();
    save.onclick = async () => {
        const response = await fetch('/api/books', {method:'POST',headers,body:JSON.stringify({title:document.querySelector('input').value})});
        if (!response.ok) throw Error('Creation failed '+response.status);
        await loadBooks();
    };</script>"""
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    journey = {"name": "Save and reread a book", "persists_record": True,
               "after_reload": [{"action": "expect", "target": "receipt", "value": "Invisible Cities"}], "steps": [
        {"action": "fill", "target": "title", "value": "Invisible Cities"},
        {"action": "click", "target": "save"},
        {"action": "expect", "target": "receipt", "value": "Invisible Cities"}]}
    assert journey["name"] in verify_application_journeys(tmp_path, [journey])

def test_exported_cpu_ml_dependencies_and_isolated_training():
    from app.services.codegen.backend_app import numerical_requirements
    from app.tools.isolated import run_isolated

    files = {"backend/forecast.py": """
from sklearn.linear_model import LinearRegression
import numpy as np

def predict(inputs, labels, query):
    model = LinearRegression().fit(np.asarray(inputs).reshape(-1, 1), labels)
    return model.predict([[query]])[0]
""", "tests/test_forecast.py": """
from backend.forecast import predict

def test_training_changes_prediction():
    assert abs(predict([1, 2, 3], [8, 11, 14], 7) - 26) < 1e-8
    assert abs(predict([1, 2, 3], [2, 4, 6], 7) - 14) < 1e-8
"""}
    assert numerical_requirements(files) == ["numpy==2.2.6", "scikit-learn==1.6.1"]
    assert "1 passed" in run_isolated("tests", {"files": files}, timeout=90)

def test_plan_requires_delivery_decision_for_each_requirement():
    from pydantic import ValidationError
    from app.agents.planning import PlanningAgent
    from app.agents.llm.openrouter import OpenRouterProvider

    agent = PlanningAgent(OpenRouterProvider(api_key="test", model="test"))
    agent._bind_requirements({"functional_requirements": [{"id": "FR-1"}, {"id": "FR-2"}]})
    plan = {"prototype_scope": {"screens": [{"name": "Forecast"}],
                                "acceptance_criteria": ["Fit a forecast"], "representative_data": ["sample series"]},
            "full_application_plan": {"phases": [{"name": "Engine", "tasks": ["Fit"],
                                                   "completion_criteria": ["Verify forecast"]}]},
            "requirement_delivery": [{"requirement_id": "FR-1", "prototype_criteria": [1], "engineering_phase": "Engine"}]}
    with pytest.raises(ValidationError, match="every requirement ID"):
        agent.output_schema.model_validate(plan)
    plan["requirement_delivery"].append({"requirement_id": "FR-2", "engineering_phase": "Engine",
                                         "deferred_reason": "Scheduling requires the deployed worker"})
    assert len(agent.output_schema.model_validate(plan).requirement_delivery) == 2


def test_generated_workflow_tests_are_packaged_and_executed(project, tmp_path, monkeypatch):
    from app.agents.testing_agent import TestingAgent, WorkflowTests
    from app.services import workspace
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.tools.testing import run_pytest_tests
    from types import SimpleNamespace

    monkeypatch.setattr(workspace.settings, "workspace_dir", str(tmp_path))
    pid = project["id"]
    entities = [{"name": "Forecast", "fields": [{"name": "published", "type": "boolean"}]}]
    root = workspace.application_dir(pid)
    for name, contents in {**generate_backend_files(entities, "Forecasts"),
                           **generate_database_files(entities, "Forecasts")}.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")
    tests = WorkflowTests(source="""def test_publish(client, auth_headers):
    saved = client.post('/api/forecasts', json={'published': True}, headers=auth_headers)
    assert saved.status_code == 201
    items = client.get('/api/forecasts', headers=auth_headers).json()
    assert items[0]['published'] is True
""")
    TestingAgent().write_tests(None, SimpleNamespace(id=pid), entities, "Forecasts", tests)
    assert (root / "tests/test_workflows.py").read_text(encoding="utf-8") == tests.source
    result = run_pytest_tests(str(root / "tests"), str(root))
    assert result.status == "passed", result.output

def test_browser_uploads_dataset_and_compares_whole_numbers(tmp_path):
    from app.schemas.prototype import WorkingPrototype
    from app.services.codegen.working_prototype import html_digest

    spec = WorkingPrototype.model_validate({
        "app_name": "Batch total", "screens": [{"name": "Upload", "title": "Upload"}],
        "acceptance_criteria": ["Sum the supplied rows"], "journeys": [{
            "name": "Upload and calculate", "criteria": [1], "steps": [
                {"action": "upload", "target": "data", "filename": "batch.csv", "value": "45\n54"},
                {"action": "click", "target": "sum"},
                {"action": "expect", "target": "result", "value": "99"}]}],
        "source": {"markup": '<input type="file" data-testid="data"><button data-testid="sum">Sum</button><output data-testid="result"></output>',
                   "css": "input {max-width:100%}", "javascript": """
    document.getElementById('sum').onclick = async () => {
        const rows = await document.getElementById('data').files[0].text();
        document.getElementById('result').textContent = rows.trim().split(/\\s+/).map(Number)
            .reduce((a,b) => a+b, 0).toFixed(2);
    };"""}})
    path = tmp_path / "index.html"
    html = render_working_prototype(spec.app_name, spec.source)
    spec.html_sha256 = html_digest(html)
    path.write_text(html, encoding="utf-8")
    result = validate_review_candidate(path, spec.model_dump())
    assert result.verdict == "pass", result.summary()
    spec.journeys[0].steps[-1].value = "9"
    assert validate_review_candidate(path, spec.model_dump()).verdict == "fail"
    path.write_text("<html>different file</html>", encoding="utf-8")
    assert "differs from the recorded source" in validate_review_candidate(path, spec.model_dump()).summary()

def test_engineering_packages_the_approved_version_before_design(project, tmp_path, monkeypatch):
    import json
    from app.agents import ArchitectureAgent
    from app.core.database import SessionLocal
    from app.models.artifacts import PlanVersion, Prototype, RequirementVersion
    from app.models.project import Project, ProjectStatus, WorkflowJob
    from app.orchestrator.engine import WorkflowRunner
    from app.orchestrator.state import get_or_create_workflow
    from app.services import workspace
    from app.services.codegen.working_prototype import html_digest

    monkeypatch.setattr(workspace.settings, "workspace_dir", str(tmp_path))
    pid = project["id"]
    markup = "<html><title>Reviewed</title></html>"
    fs = workspace.workspace_fs(pid)
    fs.write_file("prototype/v2/index.html", markup)
    approved = {"html_sha256": html_digest(markup), "journeys": [{"name": "Fit data", "criteria": [1],
                "steps": [{"action": "click", "target": "fit"},
                          {"action": "expect", "target": "results", "value": "Slope"}]}],
                "acceptance_criteria": ["Compute the regression"]}
    class ReachedArchitecture(Exception):
        pass

    def inspect_design(agent, session, item, inputs):
        assert inputs["approved_prototype"] == approved
        assert inputs["requirement"] == "Fit a line"
        raise ReachedArchitecture()

    monkeypatch.setattr(ArchitectureAgent, "run", inspect_design)
    with SessionLocal() as db:
        item = db.get(Project, pid)
        item.status = ProjectStatus.APPROVED
        item.approved_prototype_version = 2
        db.add_all([RequirementVersion(project_id=pid, version=1, content="Fit a line", analysis={}),
                    PlanVersion(project_id=pid, version=2, plan={"requirement_delivery": []}),
                    Prototype(project_id=pid, version=2, requirements_version=1, plan_version=2,
                              path=str(tmp_path / str(pid) / "prototype/v2/index.html"), spec=approved)])
        wf = get_or_create_workflow(db, item)
        wf.job_id = "approved-design-test"
        db.add(WorkflowJob(lease=wf.job_id, project_id=pid, kind="engineering", status="running"))
        db.commit()
        from app.orchestrator.engine import WorkflowFailedError
        fs.write_file("application/frontend/previous.txt", "previous build")
        fs.write_file("prototype/v2/index.html", "unreviewed")
        with pytest.raises(WorkflowFailedError, match="no longer matches"):
            WorkflowRunner()._run_engineering(db, item, wf)
        assert fs.read_file("application/frontend/previous.txt") == "previous build"
        fs.write_file("prototype/v2/index.html", markup)
        with pytest.raises(ReachedArchitecture):
            WorkflowRunner()._run_engineering(db, item, wf)
    acceptance = json.loads(fs.read_file("application/docs/acceptance.json"))
    assert (acceptance["prototype_version"], acceptance["plan_version"], acceptance["requirement_version"]) == (2, 2, 1)
    assert fs.read_file("application/docs/approved-prototype.html") == markup

@pytest.mark.skipif(os.getenv("VERIFY_LIVE_CLASSIFIEDS") != "1", reason="requires live inference and Chromium")
def test_live_classifieds_prototype(tmp_path, monkeypatch, client, project):
    from app.orchestrator.engine import WorkflowRunner
    from app.models.artifacts import RequirementVersion, PlanVersion, Prototype
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.models.project import Project

    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "llm_primary_provider", "openrouter")
    if os.getenv("VERIFY_FALLBACK_PROVIDER"):
        monkeypatch.setattr(settings, "llm_fallback_provider", os.environ["VERIFY_FALLBACK_PROVIDER"])
        monkeypatch.setattr(settings, "llm_fallback_model", os.environ["VERIFY_FALLBACK_MODEL"])
    brief = ("Create a small classifieds marketplace. A seller posts a titled listing with price and city. "
             "A buyer searches listings by title and filters by city. Use local example listings.")
    scope = {"screens": [{"name": "Listings"}, {"name": "Post listing"}],
             "acceptance_criteria": ["Post a bicycle listing in Pune and find it in the catalog.",
                                     "Filter the catalog by another city and show matching listings only."]}
    with SessionLocal() as db:
        owner = db.get(Project, project["id"])
        owner.name = "Classifieds"
        analysis = {"project_name": owner.name}
        plan = {"prototype_scope": scope}
        db.add_all([RequirementVersion(project_id=owner.id, version=1, content=brief, analysis=analysis),
                    PlanVersion(project_id=owner.id, version=1, plan=plan)])
        db.commit()
        spec, path = PrototypeAgent().build(db, owner, analysis, plan, brief)
        assert isinstance(spec, WorkingPrototype)
        candidate = Prototype(project_id=owner.id, version=1, requirements_version=1, plan_version=1,
                              spec=spec.model_dump(), path=path)
        db.add(candidate)
        db.commit()
        WorkflowRunner()._validate_prototype(db, owner, candidate, 1, "classifieds")
        assert candidate.status == "ready"

def test_source_recovery_keeps_marketplace_workflow_executable(monkeypatch, tmp_path):
    from app.agents.llm.base import LLMValidationError
    from app.agents.prototype import PrototypeImplementationAgent
    from app.schemas.prototype import JourneyDesign
    from app.services.codegen.working_prototype import html_digest

    agent = PrototypeImplementationAgent()
    components = {
        "markup": '<input data-testid="title"><button data-testid="post">Post</button><output data-testid="receipt"></output>',
        "css": "output {display:block}",
        "javascript": """document.querySelector('button').onclick=()=>{
          document.querySelector('output').textContent=document.querySelector('input').value;
        };""",
    }
    received = []
    def run(db, project, inputs):
        field = inputs.get("requested_component")
        if field is None:
            raise LLMValidationError("Truncated combined source", provider="test")
        assert inputs["completed_components"] == {k: components[k] for k in received}
        received.append(field)
        return agent.output_schema.model_validate({field: components[field]})

    monkeypatch.setattr(agent, "run", run)
    source = agent.implement(None, None, {"requirement": "Publish a titled listing"})
    journey = JourneyDesign.model_validate({"journeys": [{"name":"Publish", "criteria":[1], "steps":[
        {"action":"fill","target":"title","value":"Used road bike"},
        {"action":"click","target":"post"},
        {"action":"expect","target":"receipt","value":"Used road bike"}]}]})
    spec = WorkingPrototype(app_name="Listings", screens=[{"name":"Post","title":"Post"}],
                            acceptance_criteria=["Publish a titled listing"], journeys=journey.journeys, source=source)
    html = render_working_prototype(spec.app_name, source)
    spec.html_sha256 = html_digest(html)
    path = tmp_path / "index.html"
    path.write_text(html, encoding="utf-8")
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()


def test_runtime_outage_is_distinct_from_broken_generated_app(monkeypatch, tmp_path):
    from app.tools import isolated
    from app.schemas.prototype import PrototypeSource
    from app.services.codegen.working_prototype import html_digest

    def offline(*args, **kwargs):
        raise isolated.SandboxUnavailable("Docker unavailable")
    monkeypatch.setattr(isolated, "run_isolated", offline)
    source = PrototypeSource(markup="<button>Post</button>", css="button{color:blue}", javascript="void 0")
    html = render_working_prototype("Listings", source)
    path = tmp_path / "index.html"
    path.write_text(html, encoding="utf-8")
    spec = WorkingPrototype(app_name="Listings", screens=[{"name":"Post","title":"Post"}],
        acceptance_criteria=["Publish"], source=source, html_sha256=html_digest(html),
        journeys=[{"name":"Publish","criteria":[1],"steps":[{"action":"click","target":"post"},
                  {"action":"expect","target":"receipt","value":"Published"}]}])
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "fail"
    assert any(check.name == "validation_runtime" for check in report.checks)

def test_component_recovery_decodes_only_the_requested_language():
    from pydantic import create_model
    from app.agents.llm.base import BaseLLMProvider, LLMValidationError

    class FencedProvider(BaseLLMProvider):
        def complete(self, *args, **kwargs):
            return "```js\nconst title = 'Used bike';\n```"

    provider = FencedProvider()
    task = "implement_working_prototype"
    component = create_model("Script", javascript=(str, ...))
    result, _ = provider.complete_json("Author", {"input": {"requested_component": "javascript"}}, component, task, 0)
    assert result.javascript == "const title = 'Used bike';"
    with pytest.raises(LLMValidationError):
        provider.complete_json("Author", {"input": {"requested_component": "css"}},
                               create_model("Style", css=(str, ...)), task, 0)
