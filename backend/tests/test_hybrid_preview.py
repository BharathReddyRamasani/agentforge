"""Hybrid renderer integration with real opaque-origin browser checks."""
from types import SimpleNamespace

import pytest

from app.agents.prototype import PrototypeImplementationAgent
from app.schemas.prototype import WorkingPrototype, JourneyDesign
from app.services.codegen.working_prototype import html_digest, render_working_prototype
from app.services.prototype_validation import validate_review_candidate


def build(tmp_path, custom=False):
    screens = [{"name": "Tasks"}, {"name": "Find tasks"}]
    criteria = ["Add an item", "Search records"]
    journeys = []
    for i, (operation, field, button, result, expected) in enumerate([
            ("add", "title", "create", "receipt", "Saved Bicycle"),
            ("search", "query", "find", "matches", "1 result: Book appointment")]):
        journeys.append(dict(name=criteria[i], screen=screens[i]["name"], criteria=[i + 1],
                             local_actions=[] if custom and i == 0 else [
                                 dict(operation=operation, fields=[field], button=button, result=result)],
                             steps=[dict(action="fill", target=field, value="Bicycle" if i == 0 else "Book"),
                                    dict(action="click", target=button),
                                    dict(action="expect", target=result, value=expected)]))
    journeys = JourneyDesign(journeys=journeys).model_dump()["journeys"]
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    called = []

    def run(db, project, inputs):
        called.append(inputs["custom_buttons"])
        assert inputs["requested_component"] == "javascript"
        assert "window.preview" in author.system_prompt()
        return author.output_schema(javascript="""
          preview.get("create").onclick = () => {
            const title = preview.get("title").value;
            preview.records.push(title);
            preview.get("receipt").textContent = "Saved " + title;
          };
        """)

    author.run = run
    scope = dict(screens=screens, representative_data=["Book appointment", "</script><script>alert(1)</script>"])
    source = author.implement(None, None, dict(project_name="Today", prototype_scope=scope, journeys=journeys))
    assert called == ([["create"]] if custom else [])
    assert "</script>" not in source.javascript
    spec = WorkingPrototype(app_name="Today", screens=[dict(name=s["name"], title=s["name"]) for s in screens],
                            journeys=journeys, acceptance_criteria=criteria, source=source)
    html = render_working_prototype(spec.app_name, source)
    spec.html_sha256 = html_digest(html)
    path = tmp_path / "index.html"
    path.write_text(html, encoding="utf8")
    return path, spec


@pytest.mark.parametrize("custom", [False, True])
def test_hybrid_interactions(tmp_path, custom):
    path, spec = build(tmp_path, custom)
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()


def test_broken_navigation_blocks_approval(tmp_path):
    path, spec = build(tmp_path)
    spec.source.markup = spec.source.markup.replace('data-testid="af-internal-nav-1"', 'disabled')
    html = render_working_prototype(spec.app_name, spec.source)
    path.write_text(html, encoding="utf8")
    spec.html_sha256 = html_digest(html)
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "fail"
    assert "af-internal-nav-1" in report.summary()


def test_marketplace_uses_plan_data_and_checks_compatibility():
    from app.services.codegen.marketplace import marketplace
    scope = {"screens": [{"name": name} for name in
                         ("Register", "Feed", "Item detail", "Seller portal", "Moderation")],
             "representative_data": ["Listing: Travel bag, Gear, Denver, $39, Used, Morgan"]}
    inputs = {"prototype_scope": scope}
    sections, config = marketplace(inputs, {"listing-card-travel-bag", "category-filter"})
    assert len(sections) == 5
    assert config["listings"][0]["seller"] == "Morgan"
    assert config["listings"][0]["price"] == 39
    assert marketplace(inputs, {"unknown-payment-widget"}) is None
    assert marketplace({**inputs, "prototype_scope": {**scope, "representative_data": []}}, {}) is None



def test_cross_domain_workflows_without_inference(tmp_path):
    screens = ["Weather", "Peaks", "Spread", "Inventory", "Expenses", "Grades", "Orders"]
    journeys = []
    for i, (screen, operation, values, outcome) in enumerate([
        ("Weather", "minimum", ["4", "-7"], "-7"),
        ("Peaks", "maximum", ["-6", "-2"], "-2"),
        ("Spread", "range", ["2.5", "9"], "6.5"),
        ("Inventory", "update", ["Camera", "12"], "Updated Camera · 12"),
        ("Expenses", "sum", ["12.5", "16.25"], "28.75"),
        ("Grades", "average", ["60", "84"], "72"),
        ("Orders", "delete", ["Camera"], "Deleted Camera · pending"),
    ]):
        fields = [f"field-{i}-{n}" for n in range(len(values))]
        steps = [dict(action="fill", target=k, value=v) for k, v in zip(fields, values)]
        button, result = f"submit-{i}", f"result-{i}"
        steps.extend([dict(action="click", target=button), dict(action="expect", target=result, value=outcome)])
        journeys.append(dict(name=screen, screen=screen, criteria=[i + 1], steps=steps,
                             local_actions=[dict(button=button, result=result, operation=operation,
                                                 fields=fields, collection=screen)]))
    journeys = JourneyDesign(journeys=journeys).model_dump()["journeys"]
    scope = dict(screens=[dict(name=name, title=name) for name in screens],
                 representative_data=["Inventory: Camera · 4", "Orders: Camera · pending"])
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    source = author.implement(None, None, dict(project_name="Studio", prototype_scope=scope, journeys=journeys))
    html = render_working_prototype("Studio", source)
    path = tmp_path / "index.html"
    path.write_text(html, encoding="utf8")
    spec = WorkingPrototype(app_name="Studio", screens=scope["screens"], journeys=journeys,
                            acceptance_criteria=screens, source=source, html_sha256=html_digest(html))
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()


def test_conflicting_button_bindings_rejected(tmp_path):
    _, spec = build(tmp_path)
    second = spec.journeys[1]
    second.local_actions[0].button = "create"
    with pytest.raises(ValueError, match="Conflicting actions"):
        JourneyDesign(journeys=spec.journeys)


def test_interrupted_custom_modules_resume_without_repeating_completed_work(tmp_path):
    _, spec = build(tmp_path)
    journeys = spec.model_dump()["journeys"]
    for journey in journeys:
        journey["local_actions"] = []
    inputs = dict(project_name="Calendar", prototype_scope={"screens": spec.model_dump()["screens"]},
                  journeys=journeys)
    job = SimpleNamespace(params={"timeout_recovered": True})
    db = SimpleNamespace(commit=lambda: None)
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    calls = []

    def generate(db, project, payload):
        assert len(payload["journeys"]) == 1
        key, = payload["custom_buttons"]
        calls.append(key)
        if len(calls) == 2:
            raise TimeoutError()
        return author.output_schema(javascript=f'preview.get("{key}").onclick = () => {{}};')

    author.run = generate
    with pytest.raises(TimeoutError):
        author.implement(db, None, inputs, job=job)
    source = author.implement(db, None, inputs, job=job)
    assert calls == ["create", "find", "find"]
    assert source.javascript.count('preview.get("create")') == 1
    assert source.javascript.count('preview.get("find")') == 1


@pytest.mark.parametrize("target, expected", [("inventory-list", "Amber"), ("inventory-results-summary", "Found 1: Amber")])
def test_feedback_list_renderer_updates_actual_output(tmp_path, target, expected):
    journeys = JourneyDesign(journeys=[dict(name="Filter inventory", screen="Inventory", criteria=[1],
        steps=[dict(action="click", target="filter"), dict(action="expect", target=target, value=expected)])])
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    def run(db, project, inputs):
        assert inputs["list_result_targets"] == {"filter": target}
        return author.output_schema(javascript="""
          preview.get("filter").onclick = () => {
            const rows = preview.records.filter(v => v.startsWith("A"));
            if (preview.get("TARGET") && "TARGET".endsWith("summary"))
              preview.get("TARGET").textContent = "Found " + rows.length + ": " + rows.join(", ");
            preview.render(rows);
          };
        """.replace("TARGET", target))
    author.run = run
    scope = dict(screens=[dict(name="Inventory")], representative_data=["Amber", "Blue"])
    source = author.implement(None, None, dict(project_name="Stock", prototype_scope=scope,
        journeys=journeys.model_dump()["journeys"], feedback="Make filtered stock visible"))
    spec = WorkingPrototype(app_name="Stock", screens=[dict(name="Inventory", title="Inventory")],
        journeys=journeys.journeys, acceptance_criteria=["Filter stock"], source=source)
    path = tmp_path / "index.html"
    path.write_text(render_working_prototype(spec.app_name, source), encoding="utf8")
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()
    spec.source.javascript = source.javascript.replace('startsWith("A")', 'startsWith("B")')
    path.write_text(render_working_prototype(spec.app_name, spec.source), encoding="utf8")
    assert validate_review_candidate(path, spec.model_dump()).verdict == "fail"


@pytest.mark.parametrize("failure", ["ValueError: Step 3: expect target='matches' expected/input='Book'",
                                     "Browser errors: preview module find: term is not defined"])
def test_targeted_repair_keeps_successful_group(tmp_path, failure):
    _, spec = build(tmp_path)
    journeys = spec.model_dump()["journeys"]
    for journey in journeys:
        journey["local_actions"] = []
    parts = {"create": "/* saved create */", "find": "/* faulty lookup */"}
    job = SimpleNamespace(params={"behavior_parts": parts.copy()})
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    calls = []
    def run(db, project, payload):
        calls.append(payload["custom_buttons"])
        assert payload["previous_source"]["javascript"] == parts["find"]
        return author.output_schema(javascript='preview.get("find").onclick = () => {};')
    author.run = run
    result = author.implement(SimpleNamespace(commit=lambda: None), None, dict(
        project_name="Inventory", prototype_scope={"screens":spec.model_dump()["screens"]},
        journeys=journeys, previous_source=spec.source.model_dump(),
        browser_failure=failure, feedback="Improve filtering"), job=job)
    assert calls == [["find"]]
    assert parts["create"] in result.javascript and parts["find"] not in result.javascript


def test_model_control_recovery_in_browser(tmp_path):
    from app.agents.prototype import normalize_generated_targets
    screens = [dict(name="Welcome", title="Welcome"), dict(name="Stock", title="Stock")]
    journey = dict(name="Add item", criteria=[1], steps=[
        dict(action="click", target="af-internal-nav-1"),
        dict(action="fill", target="1 item name", value="Lantern"),
        dict(action="click", target="#save-item"),
        dict(action="expect", target='[data-testid="status"]', value="Saved Lantern")],
        local_actions=[dict(operation="add", fields=["1 item name"], button="save-item", result="status")])
    design = JourneyDesign.model_validate(normalize_generated_targets({"journeys":[journey]}, screens))
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    source = author.implement(None, None, dict(project_name="Inventory", prototype_scope={"screens":screens},
                                              journeys=design.model_dump()["journeys"]))
    spec = WorkingPrototype(app_name="Inventory", screens=screens, journeys=design.journeys,
                            acceptance_criteria=["Save items"], source=source)
    path = tmp_path / "index.html"
    path.write_text(render_working_prototype(spec.app_name, source), encoding="utf8")
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()
