"""Shared controls and start conditions. Never compile assertion values into production code."""
import json
import re


def interaction_contract(journeys, screens=(), samples=()):
    controls, entries, actions = {}, [], {}
    for index, journey in enumerate(journeys):
        for binding in journey.get("local_actions", []):
            actions[binding["button"]] = binding
        steps = journey["steps"]
        reload_steps = journey.get("after_reload", [])
        screen = journey.get("screen") or (screens[0]["name"] if screens else "Home")
        entries.append(dict(journey=index, screen=screen, session=journey.get("session", "authenticated"),
                            start_path=journey.get("start_path", "/"), first=steps[0]["target"],
                            prerequisites=journey.get("prerequisites", []),
                            sequence=[s["target"] for s in steps],
                            outcomes=[i for i, s in enumerate(steps) if s["action"] == "expect"],
                            requires_write=bool(journey.get("persists_record")),
                            reload=[s["target"] for s in reload_steps]))
        for step in [*steps, *reload_steps]:
            target, action = step["target"], step["action"]
            field = controls.setdefault(target, dict(action=action, choices=[]))
            if field["action"] != action:
                raise ValueError(f"Conflicting control types for {target}")
            if action == "select":
                field["choices"] = sorted(set(field["choices"] + [step["value"]] + (step.get("choices") or [])))
    return dict(version=1, actions=actions, entries=entries, controls=controls, representative_data=list(samples),
                acceptance_source="approved_prototype.journeys (zero-based indices)")


def preview_inputs(contract):
    fields = contract["controls"]
    return ({k: {v["action"]} for k, v in fields.items()},
            [e["first"] for e in contract["entries"]],
            {k: set(v["choices"]) for k, v in fields.items() if v["action"] == "select"})


def react_controls(contract):
    from app.services.codegen.hybrid import control
    result = {}
    for target, field in contract["controls"].items():
        html = control(target, {field["action"]}, field["choices"])
        html = html.replace("{", "&#123;").replace("}", "&#125;")
        html = html.replace('class="af-result"', 'className="af-result"').replace('rows="3"', 'rows={3}')
        html = html.replace('autocomplete="off"', 'autoComplete="off"')
        result[target] = re.sub(r"<input ([^>]+)>", r"<input \1 />", html)
    return result


TAG = re.compile(r'<(input|select|textarea|button|output)\b(?:[^<>{}]|\{[^{}]*\})*>', re.S)
ATTR = re.compile(r"""(?:^|\s)(data-testid|id|name|type)\s*=\s*(?:\{\s*)?["']([\w-]+)["']""")
TEST_ID = re.compile(r"""data-testid\s*=\s*(?:\{\s*)?["']([\w-]+)["']""")


def compatible(action, tag, attrs):
    if action == "fill":
        return tag == "textarea" or (tag == "input" and attrs.get("type") not in
                                     ("file", "hidden", "checkbox", "radio", "submit", "button"))
    if action == "upload":
        return tag == "input" and attrs.get("type") == "file"
    if action == "select":
        return tag == "select"
    if action == "expect":
        return tag not in ("input", "select", "textarea")
    return tag in ("input", "button")


def preflight(files, contract, *, bind=False):
    """Bind only unique native controls. Chromium verifies dynamic components."""
    controls = contract["controls"]
    if not controls:
        return []
    if bind:
        mount_calculations(files, contract)
    sources = {k: v for k, v in files.items() if k.startswith("frontend/src/") and k.endswith((".tsx", ".jsx"))}
    literals = {key for text in sources.values() for key in TEST_ID.findall(text)}
    dynamic = any(re.search(r"""data-testid\s*=\s*\{(?!\s*["'][\w-]+["']\s*\})|dataset\.testid""", t)
                  for k, t in sources.items() if not k.endswith(("/Layout.tsx", "/EntityPage.tsx")))
    candidates, wrong, issues = {}, {}, []
    for path, text in sources.items():
        for match in TAG.finditer(text):
            attrs = dict(ATTR.findall(match[0]))
            current = attrs.get("data-testid")
            if current in controls:
                if not compatible(controls[current]["action"], match[1], attrs):
                    wrong[current] = path
                continue
            keys = {attrs.get("name"), attrs.get("id")} & controls.keys()
            if len(keys) != 1 or ("data-testid" in match[0] and not current):
                continue
            key = keys.pop()
            if key in literals or not compatible(controls[key]["action"], match[1], attrs):
                continue
            if current and (current.startswith("af-") or sum(t.count(current) for t in sources.values()) != 1):
                continue
            candidates.setdefault(key, []).append((path, match, current))
    routes = sources.get("frontend/src/App.tsx", "")
    if routes and "<Route" in routes and "path={" not in routes:
        paths = re.findall(r"""<Route\b[^>]*?\bpath\s*=\s*["']([^"']+)["']""", routes)
        for entry in contract["entries"]:
            path = entry["start_path"]
            if path != "/" and "/" not in path[1:] and paths and not any(
                    p.startswith(":") or p.startswith("/:") or "/" + p.lstrip("/") == path for p in paths):
                issues.append(f"Missing entry route {path} for {entry['session']} session")
    edits = {}
    for key, field in controls.items():
        if key in wrong:
            issues.append(f"{wrong[key]} incompatible {field['action']} control {key}")
        if key in literals:
            continue
        options = candidates.get(key, [])
        if bind and len(options) == 1:
            path, match, current = options[0]
            if current:
                attr = TEST_ID.search(match[0])
                edits.setdefault(path, []).append((match.start()+attr.start(1), match.start()+attr.end(1), key))
            else:
                edits.setdefault(path, []).append((match.end(1), match.end(1), f' data-testid="{key}"'))
        elif not dynamic or len(options) > 1:
            issues.append(f"Missing or ambiguous {field['action']} data-testid={key}")
    for path, changes in edits.items():
        for a, b, replacement in sorted(changes, reverse=True):
            files[path] = files[path][:a] + replacement + files[path][b:]
    return issues


def repair_strategy(failure, attempt):
    if attempt >= 3:
        return "Regenerate the affected component as a complete replacement. Preserve API, permissions and outcomes."
    if attempt == 2:
        return "Trace route, session guard and component mount. Change the wiring or handler. Keep assertions."
    if "Timeout" in failure and "target=" in failure:
        return "Check entry path and session against visible controls. Restore the missing control or navigation."
    if "API write" in failure or "after_reload" in failure:
        return "Trace persistence through the authenticated API and reload from the database."
    return "Trace the failed action and compute the result from real input. Preserve all checks."


def mount_calculations(files, contract):
    """Promote self-contained preview computations only when the whole widget is absent."""
    actions = contract["actions"]
    controls = contract["controls"]
    page = "frontend/src/pages/Dashboard.tsx"
    anchor = '<div className="animate-fade-up">'
    if any(key in {"constructor", "toString", "valueOf", "hasOwnProperty"} for key in controls):
        return
    if not actions or files.get(page, "").count(anchor) != 1:
        return
    if any(e["session"] != "authenticated" or e["start_path"] != "/" or e["requires_write"]
           or e["reload"] for e in contract["entries"]):
        return
    if any(set(TEST_ID.findall(text)) & controls.keys() for text in files.values()):
        return
    expressions = {
        "sum": "xs.reduce((a,b) => a+b)",
        "average": "xs.reduce((a,b) => a+b) / xs.length",
        "product": "xs.reduce((a,b) => a*b)",
        "minimum": "Math.min(...xs)", "maximum": "Math.max(...xs)",
        "range": "Math.max(...xs) - Math.min(...xs)",
    }
    covered, nodes = set(), react_controls(contract)
    for key, binding in actions.items():
        op, fields, result = binding["operation"], binding["fields"], binding["result"]
        if op not in expressions or not fields or key not in nodes or result not in nodes:
            return
        covered.update([key, *fields, result])
        handler = "calculate(" + json.dumps(fields) + ", " + json.dumps(result) + ", xs => " + expressions[op] + ")"
        nodes[key] = nodes[key].replace("<button ", "<button onClick={() => " + handler + "} ")
    if covered != set(controls):
        return
    for key, field in controls.items():
        if field["action"] in ("select", "fill"):
            nodes[key] = nodes[key].replace('data-testid=', 'name="' + key + '" data-testid=')
        if field["action"] == "expect":
            nodes[key] = nodes[key].replace("</output>", "{answers[" + json.dumps(key) + "]}</output>")
    component = """
function ApprovedCalculations() {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [values, setValues] = useState<Record<string, string>>({});
  function calculate(keys: string[], result: string, compute: (xs: number[]) => number) {
    const inputs = keys.map(k => (values[k] || "").trim());
    const numbers = inputs.map(Number);
    const value = compute(numbers);
    const text = inputs.includes("") ? "Complete all fields"
      : !numbers.every(Number.isFinite) ? "Enter valid numbers"
      : Number.isFinite(value) ? String(Number(value.toFixed(2))) : "Result out of range";
    setAnswers(old => ({...old, [result]: text}));
  }
  return <section className="grid gap-3 p-4" onChange={event => {
    const input = event.target;
    if (input instanceof HTMLInputElement || input instanceof HTMLSelectElement || input instanceof HTMLTextAreaElement) {
      const {name, value} = input;
      setValues(old => ({...old, [name]: value}));
    }
  }}>
""" + "\n".join(nodes.values()) + """
  </section>;
}
"""
    if "useState" in files[page] and "ApprovedCalculations" not in files[page]:
        files[page] = files[page].replace(anchor, anchor + "\n      <ApprovedCalculations />") + component
