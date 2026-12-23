"""Plan incremental native implementations before inference. Only publish complete designs."""
import json

from app.orchestrator.events import emit_event
from app.schemas.engineering import SourceEdit
from app.services.codegen.interactions import interaction_contract, mount_calculations, preflight
from app.services.codegen.source_edits import apply_edits

MAX_GROUPS = 4
MAX_CHECKPOINT_BYTES = 512000


def groups_for(journeys):
    """Keep journey ordering, prerequisites and reload assertions intact."""
    if len(journeys) == 1:
        journey = journeys[0]
        steps = journey.get("steps", [])
        # A long interactive flow can have several complete action/outcome pairs.
        cuts = [i for i in range(1, len(steps)) if steps[i-1]["action"] == "expect"
                and steps[i]["action"] != "expect"]
        if len(steps) >= 8 and cuts and not journey.get("local_actions"):
            cut = min(cuts, key=lambda i: abs(len(steps) / 2 - i))
            return [[{**journey, "steps": steps[:cut], "after_reload": []}],
                    [{**journey, "steps": steps[cut:], "continuation": True}]]
    # Keep adjacent examples of the same component together. A validation
    # case with different input values should not force a second rewrite.
    units = []
    last = None
    for journey in journeys:
        actions = tuple((s["action"], s.get("target")) for s in journey.get("steps", []) if s["action"] != "expect")
        identity = (journey.get("start_path", "/"), journey.get("screen"), journey.get("session"), actions)
        if not actions or last != identity:
            units.append([])
        units[-1].append(journey)
        last = identity
    count = min(len(units), MAX_GROUPS)
    return [[journey for unit in units[i * len(units) // count:(i + 1) * len(units) // count]
             for journey in unit] for i in range(count)]


def local_widget(agent, group, files):
    """Compile exact, self-contained approved calculations on the existing dashboard."""
    if agent.stage != "frontend" or not all(j.get("local_actions") and j.get("steps") for j in group):
        return None
    updated = dict(files)
    mount_calculations(updated, interaction_contract(group))
    if updated == files:
        return None
    path = "frontend/src/pages/Dashboard.tsx"
    return agent.output_schema(edits=[SourceEdit(path=path, before=files[path], after=updated[path])],
                               components=["ApprovedCalculations"], notes="Compiled approved calculation controls")


def scoped_input(inputs, group, index, count, files):
    approved = inputs["approved_prototype"]
    scoped = {**inputs, "approved_prototype": {**approved, "journeys": group},
              "implementation_scope": (
                  f"Increment {index + 1}/{count}. Implement only these actions and required shared infrastructure. "
                  "Use separate components or route modules. Connect them to the running app. "
                  "For a continuation, extend the existing flow in place. Preserve all previous behavior. "
                  "Return incremental edits against the supplied current files."
              )}
    targets = {s["target"] for j in group for key in ("steps", "after_reload") for s in j.get(key, [])}
    if "approved_controls" in scoped:
        scoped["approved_controls"] = {k: v for k, v in inputs["approved_controls"].items() if k in targets}
    # Retain the requirements, actual API signatures, schema and delivery decisions.
    # The scaffold already owns authentication and request transport.
    hidden = {"frontend/src/context/AuthContext.tsx", "frontend/src/api/client.ts"}
    scoped["source_files"] = {k: v for k, v in files.items() if k not in hidden}
    scoped["existing_scaffold_files"] = sorted(set(inputs.get("existing_scaffold_files", [])) | files.keys())
    if "frontend/src/api/client.ts" in files:
        scoped["shared_api"] = "import { apiFetch } from '../api/client' in pages. apiFetch<T>(path, RequestInit) supplies Bearer and JSON headers. Use JSON.stringify for bodies."
    if inputs.get("architecture"):
        scoped["architecture"] = {k: v for k, v in inputs["architecture"].items()
                                  if k != "deployment_architecture" and not (k == "api_endpoints" and inputs.get("backend_routes"))}
    if inputs.get("backend_routes") and inputs.get("backend_contract"):
        # Retain semantics while dropping duplicated endpoint descriptions.
        scoped["backend_contract"] = [{k: v for k, v in ep.items() if k != "description"}
                                      for ep in inputs["backend_contract"]]
    return scoped


def validate_part(stage, files, value, group):
    updated = apply_edits(files, value.edits, "backend" if stage == "backend" else "frontend/src")
    if updated == files:
        raise ValueError("No source changes. Implement the missing component and connect it.")
    if stage == "frontend" and all(j.get("steps") for j in group):
        contract = interaction_contract(group)
        issues = preflight(updated, contract, bind=True)
        if issues:
            raise ValueError("; ".join(issues[:5]))
    return updated


def generate(cache, agent, project, inputs, seed, fingerprint):
    if agent.task not in {"design_backend", "design_frontend"} or agent.provider.name != "free_pool" or not seed:
        return agent.run(cache.db, project, inputs)
    journeys = (inputs.get("approved_prototype") or {}).get("journeys") or []
    if not journeys or len(json.dumps(inputs, ensure_ascii=False).encode()) <= 24000:
        return agent.run(cache.db, project, inputs)
    groups = groups_for(journeys)
    part = cache.job.params.get("generation_part") or getattr(cache, "previous_part", {})
    saved = part.get("parts", []) if part.get("fingerprint") == fingerprint and part.get("version") == 2 else []
    files, results = seed, []
    for index, group in enumerate(groups):
        cache.harness.checkpoint()
        cumulative = [journey for batch in groups[:index + 1] for journey in batch]
        if index < len(saved):
            try:
                value = agent.output_schema.model_validate(saved[index])
                files = validate_part(agent.stage, files, value, cumulative)
            except (ValueError, KeyError, TypeError):
                saved = []
            else:
                results.append(value)
                if index + 1 == len(saved) and not cache.job.params.get("generation_part"):
                    cache.harness.checkpoint()
                    cache.job.params = {**cache.job.params, "generation_part": part}
                    cache.db.commit()
                continue

        current = {k: v for k, v in files.items() if k in inputs["source_files"] or seed.get(k) != v}
        scoped = scoped_input(inputs, group, index, len(groups), current)
        # Keep a final implementation pass for requirements beyond local controls.
        local = local_widget(agent, group, files) if index + 1 < len(groups) else None
        for attempt in range(3):
            cache.harness.checkpoint()
            value = local if local is not None and attempt == 0 else agent.run(cache.db, project, scoped)
            try:
                files = validate_part(agent.stage, files, value, cumulative)
                break
            except ValueError as error:
                if attempt == 2:
                    raise
                scoped = {**scoped, "edit_error": str(error)[:800] + " Correct only this increment using current files."}
        results.append(value)
        item = {"version": 2, "fingerprint": fingerprint, "stage": agent.stage,
                "parts": [v.model_dump(mode="json") for v in results]}
        # The existing stage acceptance gate saves the final result only
        # after materialization. A failed final build must never be replayed.
        if index + 1 < len(groups) and len(json.dumps(item).encode()) <= MAX_CHECKPOINT_BYTES:
            cache.harness.checkpoint()
            cache.job.params = {**cache.job.params, "generation_part": item}
            cache.db.commit()
            if project is not None:
                emit_event(cache.db, project.id, "component_saved", stage=agent.stage,
                           message=f"Saved {agent.stage} increment {index + 1}/{len(groups)} after source checks.")

    # Flatten against the original scaffold so corrections and control bindings
    # made in earlier increments survive the ordinary final build and test gates.
    changes = {"edits": [SourceEdit(path=k, before=seed.get(k, ""), after=v)
                         for k, v in files.items() if seed.get(k) != v],
               "notes": "\n".join(v.notes for v in results)}
    for key in ("endpoints", "pages", "components"):
        if hasattr(results[0], key):
            values = []
            for value in results:
                values.extend(v for v in getattr(value, key) if v not in values)
            changes[key] = values
    return results[-1].model_copy(update=changes)
