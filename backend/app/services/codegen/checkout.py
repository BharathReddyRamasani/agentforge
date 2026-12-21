"""Recognize simple two-field checkout workflows from controls, never expected answers."""
import json
import re


def _slug(value):
    return re.sub(r"[\W_]+", "-", value.casefold()).strip("-")


def _sample(row):
    try:
        data = json.loads(row)
    except ValueError:
        if pair := re.fullmatch(r"([\w.-]+),\s*borrower:\s*(.+)", row.strip(), re.I):
            return [pair[1], pair[2].strip()]
        item = re.fullmatch(r"([\w.-]+)\s+(?:\||[-\u2013\u2014])\s+(.+)", row.strip())
        if item:
            tag, detail = item.groups()
            if "|" in detail and re.fullmatch(r"available|borrowed by .+|checked[ -]out to .+", detail.rsplit("|",1)[1].strip(), re.I):
                detail = detail.rsplit("|",1)[1].strip()
            if detail.casefold() == "available":
                return [tag, ""]
            if match := re.fullmatch(r"(?:checked[ -]out to|borrowed by) (.+)", detail, re.I):
                return [tag, match[1].strip()]
            if match := re.fullmatch(r"([^|]+)\s*\|\s*checked[ -]out(?: at)?\s+(\d\d?:\d\d)", detail, re.I):
                return [tag, match[1].strip(), match[2]]
            if re.fullmatch(r"[^\W\d_][\w .'-]{0,50}", detail) and not re.search(
                    r"\b(unknown|active|checked|out|borrowed|missing|unavailable|returned|lost|pending)\b", detail, re.I):
                return [tag, detail.strip()]
        parts = [part.partition(":") for part in row.split(",")]
        if any(not sep for _, sep, _ in parts):
            return None
        data = {key.strip(): value.strip() for key, _, value in parts}
    if not isinstance(data, dict) or len(data) != 2:
        return None
    if not all(isinstance(v, (str, int)) and str(v).strip() for v in data.values()):
        return None
    identifier = [k for k in data if re.search(r"(?:^|-)(tag|id|code|serial|sku|barcode)$", _slug(k))]
    if len(identifier) != 1:
        return None
    key = identifier[0]
    return [str(data[key]).strip(), str(next(v for k, v in data.items() if k != key)).strip()]


def checkout(inputs, controls):
    """Decline ambiguous or more complex plans so custom authoring still handles them."""
    screens = inputs["prototype_scope"]["screens"]
    pages = {_slug(screen["name"]): i for i, screen in enumerate(screens)}
    bindings, nav, used, new_keys = {}, {}, set(), set()
    for journey in inputs["journeys"]:
        for steps in (journey["steps"], journey.get("after_reload", [])):
            fields = []
            for i, step in enumerate(steps):
                target = step["target"]
                if step["action"] == "fill":
                    fields.append(step)
                    continue
                if step["action"] != "click":
                    continue
                slug = _slug(target)
                if slug.startswith("nav-") and slug[4:] in pages:
                    nav[target] = pages[slug[4:]]
                    continue
                verb = re.sub(r"-(?:button|btn)$", "", slug)
                if verb in {"lend", "check-out", "checkout", "borrow", "issue"}:
                    op = "checkout"
                elif verb in {"lookup", "search", "find"}:
                    op = "lookup"
                elif verb in {"return", "check-in", "checkin"}:
                    op = "return"
                else:
                    return None
                if i + 1 >= len(steps) or steps[i + 1]["action"] != "expect":
                    return None
                if op in {"lookup", "return"} and not fields and "lookup" in bindings:
                    ids = bindings["lookup"]["fields"]
                else:
                    ids = [f["target"] for f in fields]
                if len(ids) != (2 if op == "checkout" else 1):
                    return None
                if op == "checkout":
                    if not re.search(r"(?:^|-)(tag|id|code|serial|sku|barcode)(?:-|$)", _slug(ids[0])):
                        return None
                    new_keys.add(fields[0].get("value", "").strip().casefold())
                binding = dict(button=target, fields=ids, result=steps[i + 1]["target"])
                if bindings.setdefault(op, binding) != binding:
                    return None
                used.update([target, *ids, binding["result"]])
                fields = []
    if set(bindings) != {"checkout", "lookup", "return"} or used | set(nav) != set(controls):
        return None
    if any("password" in target.lower() for target in controls):
        return None
    records, available, examples = {}, {}, []
    for sample in inputs["prototype_scope"].get("representative_data", []):
        row = _sample(sample)
        if not row:
            # Free-form illustrative text is never used as live loan state. Only
            # independent journeys creating their own data may use this path.
            if not new_keys or any(step["action"] == "fill" and step["target"] in {
                bindings["lookup"]["fields"][0], bindings["return"]["fields"][0]
            } and step.get("value", "").strip().casefold() not in new_keys
                    for j in inputs["journeys"] for step in j["steps"] + j.get("after_reload", [])):
                return None
            examples.append(sample)
            continue
        if row[0].casefold() in records or row[0].casefold() in available:
            return None
        if not row[1]:
            available[row[0].casefold()] = row[0]
        elif row[0].casefold() not in new_keys:
            records[row[0].casefold()] = row
    return dict(bindings=bindings, nav=nav, initial=list(records.values()), available=list(available.values()), examples=examples)

def checkout_design(inputs, criteria):
    """Compile acceptance steps only for the supported two-field lending workflow."""
    from app.schemas.prototype import JourneyDesign

    scope = inputs["prototype_scope"]
    screens = scope["screens"]
    if not screens or inputs.get("feedback") or inputs.get("previous_journeys"):
        return None
    text = " ".join([inputs["requirement"], *criteria, *scope.get("include", []),
                     *(s.get("purpose", "") for s in screens)]).lower()
    if not all(re.search(pattern, text) for pattern in (
        r"\b(tag|tags|barcode|serial)\b", r"\bborrower", r"\b(lend|loan|checkout|check.out)",
        r"\breturn", r"\b(search|find|lookup|look.up)", r"\b(duplicate|second|double|already|prevent|block)",
    )):
        return None
    if re.search(r"\b(date|due|fees?|fine|payment|email|phone|login|password|auth\w*|admin|role|"
                 r"reserv\w*|history|report|export|scan|qr|location|notification|quantity|approv\w*|"
                 r"sync|tabs?|concurrent|edit|renew|overdue|upload|category|address|condition|delete|filter|sort)\b", text):
        return None
    if any(not re.search(r"tag|lend|loan|borrow|checkout|check.out|return|duplicate|persist|reload|available|search|lookup|refresh", c, re.I)
           for c in criteria):
        return None
    pages = [_slug(s["name"]) for s in screens]
    if len(set(pages)) != len(pages) or any(not re.fullmatch("[a-z0-9-]{1,60}", s) for s in pages):
        return None
    def page(pattern, default):
        return next((name for name in pages if re.search(pattern, name)), default)
    issue = page("lend|checkout|check-out|issue|new-loan", pages[0])
    search = page("search|lookup|find|return", pages[-1])
    back = page("return|check-in", search)
    def nav(name):
        return dict(action="click", target="nav-" + name)
    def action(button, result, expected, **fields):
        return [*(dict(action="fill", target=k.replace("_", "-"), value=v) for k,v in fields.items()),
                dict(action="click", target=button), dict(action="expect", target=result, value=expected)]
    tag = "EQ-8347"
    if any(tag.lower() in s.lower() for s in scope.get("representative_data", [])):
        return None
    lend = action("lend", "loan-status", "Saved " + tag, asset_tag=tag, borrower="Ari")
    lookup = [nav(search), *action("search", "search-result", tag + " - Ari", search_tag=tag)]
    steps = [nav(issue), *lend,
             *action("lend", "loan-status", "Already exists", asset_tag=tag.lower(), borrower="Sam"),
             *lookup, nav(back), *action("return", "return-status", "Available", return_tag=tag),
             nav(issue), *action("lend", "loan-status", "Saved " + tag + " Sam", asset_tag=tag, borrower="Sam")]
    validations = []
    if re.search(r"blank|empty (?:tag|borrower|input)|whitespace", text):
        validations.extend([nav(issue), *action("lend", "loan-status", "Complete all fields",
                                               asset_tag=" ", borrower="Ari")])
    if re.search(r"not.found|unknown tag", text):
        validations.extend([nav(search), *action("search", "search-result", "0 results", search_tag="UNKNOWN-392")])
    journeys = [dict(name="Lend, reject duplicates, find, return and reissue",
        screen=screens[0]["name"], criteria=list(range(1, len(criteria)+1)), steps=steps, persists_record=True,
        after_reload=[nav(search), *action("search", "search-result", tag + " - Sam", search_tag=tag)])]
    if validations:
        journeys.append(dict(name="Reject invalid input and report missing records",
                             criteria=[n for n,c in enumerate(criteria,1) if re.search(
                                 r"blank|empty|whitespace|not.found|unknown", c, re.I)] or [1], steps=validations))
    design = JourneyDesign(journeys=journeys)
    controls = {s["target"] for s in steps + validations}
    # Never select a template that cannot represent the plan's initial records.
    compiled = checkout({**inputs, **design.model_dump()}, controls)
    if not compiled or (compiled["examples"] and any(re.search(r"seed|sample|preload", c, re.I) for c in criteria)):
        return None
    return design
