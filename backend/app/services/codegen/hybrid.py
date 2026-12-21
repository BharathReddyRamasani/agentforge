"""Compile the approved screen plan and interaction contracts into an offline preview."""
from html import escape
import json
from pathlib import Path
import re

from app.schemas.prototype import PrototypeSource
from app.services.codegen.working_prototype import prototype_styles


def asset(name):
    return Path(__file__).with_name(name).read_text(encoding="utf-8-sig")


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")


def label(target):
    text = re.sub(r"[-_](btn|input|select|button|output)$", "", target)
    return re.sub(r"[-_]+", " ", text).strip().capitalize()


def control(target, actions, options=(), title=None):
    title = escape(title or label(target))
    attr = f'data-testid="{escape(target)}"'
    if "click" in actions:
        return f'<button type="button" {attr}>{title}</button>'
    if "expect" in actions:
        return f'<div class="af-result"><small>{title}</small><output {attr} aria-live="polite"></output></div>'
    if "select" in actions:
        choices = "".join(f"<option>{escape(value)}</option>" for value in dict.fromkeys(options))
        element = f'<select {attr}><option value="">Choose…</option>{choices}</select>'
    elif re.search("description|message|notes", target) and "upload" not in actions:
        element = f'<textarea rows="3" {attr}></textarea>'
    else:
        kind = "file" if "upload" in actions else "password" if "password" in target else "text"
        element = f'<input type="{kind}" autocomplete="off" {attr}>'
    return f'<label>{title}{element}</label>'


def _screen_for(screens, text, fallback):
    for i, screen in enumerate(screens):
        if screen["name"].strip().casefold() == text.strip().casefold():
            return i
    words = set(re.findall(r"[^\W_]+", text.lower()))
    scores = [len(words.intersection(re.findall(r"[^\W_]+", s["name"].lower()))) for s in screens]
    return scores.index(max(scores)) if max(scores) else fallback


def _layout(inputs, screens, controls, choices, navigation):
    groups = [[] for _ in screens]
    assigned, actions = {}, {}
    collections = [set() for _ in screens]
    for i, journey in enumerate(inputs["journeys"]):
        index = _screen_for(screens, journey.get("screen") or journey["name"], i % len(screens))
        for step in journey["steps"] + journey.get("after_reload", []):
            key = step["target"]
            if key in navigation:
                index = navigation[key]
                continue
            if key in assigned:
                continue
            where = index if navigation or journey.get("screen") else _screen_for(screens, key, index)
            assigned[key] = where
            groups[where].append(control(key, controls[key], sorted(choices.get(key, []))))
        for item in journey.get("local_actions", []):
            actions[item["button"]] = item
    for key, item in actions.items():
        if item["operation"] not in {"sum", "average", "product", "minimum", "maximum", "range", "reserve", "cancel"}:
            collections[assigned[key]].add(item.get("collection", ""))
    samples = inputs["prototype_scope"].get("representative_data", [])
    for i, group in enumerate(groups):
        if not group:
            for section in screens[i].get("sections", []):
                group.append(f'<h3>{escape(section)}</h3>')
            collections[i].add("")
        for name in sorted(collections[i]):
            group.append(f'<div class="af-records" data-list="{escape(name)}"></div>')
    if not any(collections) and samples:
        groups[0].append('<div class="af-records"></div>')
    return ["".join(group) for group in groups], {"records": samples, "actions": actions}


def list_results(journeys):
    """Bind only unambiguous button-to-list relationships, never expected text."""
    outputs = {}
    for journey in journeys:
        button = None
        for step in journey["steps"]:
            if step["action"] == "click":
                button = step["target"]
            elif step["action"] == "expect" and button:
                outputs.setdefault(button, set()).add(step["target"])
            else:
                button = None
    result = {}
    for button, targets in outputs.items():
        if len(targets) == 1:
            target = next(iter(targets))
            if re.search(r"(?:^|[-_])(list|rows|results|matches|grid|table|directory)(?:$|[-_])", target, re.I):
                result[button] = target
    return result


def compile_preview(inputs, controls, choices):
    """Return a deterministic shell and the buttons that require custom behavior."""
    scope = inputs["prototype_scope"]
    screens = scope["screens"]
    if not screens or any(k.startswith("af-internal-") for k in controls):
        raise ValueError("Supply screens and reserve af-internal- for navigation")
    from app.services.codegen.marketplace import marketplace
    from app.services.codegen.checkout import checkout
    explicit = any(j.get("local_actions") for j in inputs["journeys"])
    revision = inputs.get("feedback") or inputs.get("browser_failure")
    pack = None if explicit or revision else marketplace(inputs, controls)
    loans = None if explicit or revision or pack else checkout(inputs, controls)
    if pack:
        sections, config = pack
        missing = []
    else:
        sections, config = _layout(inputs, screens, controls, choices, loans["nav"] if loans else {})
        if loans:
            if not any('class="af-records"' in section for section in sections):
                sections[-1] += '<div class="af-records"></div>'
            if loans["examples"]:
                examples = "".join(f"<li>{escape(row)}</li>" for row in loans["examples"])
                sections[-1] += f"<details><summary>Plan examples (reference only)</summary><ul>{examples}</ul></details>"
            config["checkout"] = loans
            config["records"] = []
            missing = []
        else:
            missing = [k for k, v in controls.items() if "click" in v and k not in config["actions"]]
    buttons, pages = [], []
    for i, (screen, body) in enumerate(zip(screens, sections)):
        name = escape(screen["name"])
        nav_label = name
        if loans:
            for target, destination in loans["nav"].items():
                if destination == i:
                    nav_label = f'<span data-testid="{escape(target)}">{nav_label}</span>'
        buttons.append(f'<button type="button" data-testid="af-internal-nav-{i}" aria-controls="af-page-{i}">{nav_label}</button>')
        description = config.get("descriptions", {}).get(i, screen.get("purpose", ""))
        pages.append(f'<section class="af-page" tabindex="-1" id="af-page-{i}" aria-labelledby="af-title-{i}">'
                     f'<h2 id="af-title-{i}">{name}</h2><p>{escape(description)}</p>'
                     f'<div class="af-content">{body}</div></section>')
    markup = (f'<div class="af-shell" data-af-hybrid="1"><aside><strong>{escape(inputs["project_name"])}</strong>'
              '<small>Interactive preview · Sample data</small><nav aria-label="Screens">' + "".join(buttons) +
              '</nav><button type="button" class="af-back" data-testid="af-internal-back" disabled>← Back</button>'
              '<output data-testid="af-internal-current" aria-live="polite"></output></aside>'
              '<main>' + "".join(pages) + '</main></div>')
    config["listResults"] = list_results(inputs["journeys"])
    runtime = asset("hybrid.js").replace("/*CONFIG*/", encode(config))
    if pack:
        runtime += "\n" + asset("marketplace.js")
    if loans:
        runtime += "\n" + asset("checkout.js")
    return PrototypeSource(markup=markup, css=prototype_styles(scope.get("theme")) + asset("hybrid.css"),
                           javascript=runtime), missing


def navigation_check(screens):
    steps = []
    for i, screen in enumerate(screens):
        steps.extend([{"action": "click", "target": f"af-internal-nav-{i}"},
                      {"action": "expect", "target": "af-internal-current", "value": screen["name"]}])
    if len(screens) > 1:
        steps.extend([{"action": "click", "target": "af-internal-back"},
                      {"action": "expect", "target": "af-internal-current", "value": screens[-2]["name"]}])
    return {"name": "Navigate every planned screen", "steps": steps}
