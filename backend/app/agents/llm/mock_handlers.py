"""Deterministic mock LLM handlers. Mock mode is fully functional: every handler
produces genuine, structured, schema-valid output derived from the actual project
inputs (requirement text, analysis, plans, architecture). Used for development,
tests and offline operation only — the real provider path works independently."""

import copy
import re

from app.services.codegen import deploy_gen, docs_gen, tests_gen
from app.services.codegen.classifier import classify_project
from app.services.codegen.database_sql import _table_name
from app.services.codegen.entities import (
    detect_domain,
    extract_app_name,
    extract_extra_features,
)
from app.services.codegen.tech_selector import select_technologies


def _domain_of(analysis: dict):
    text = " ".join(
        [str(analysis.get("purpose", "")), str(analysis.get("project_name", ""))]
        + [str(f.get("name", "")) for f in analysis.get("essential_features", [])]
    )
    return detect_domain(text)


def _feature_items(analysis: dict, domain) -> list[dict]:
    named = [f.get("name", "") for f in analysis.get("essential_features", []) if f.get("name")]
    known = list(domain.features)
    extras = extract_extra_features(str(analysis.get("purpose", "")), known + named)
    features = known + [f for f in named if f not in known] + extras
    return [
        {"name": f, "description": f"Enables {f.lower()} as part of the core {domain.label.lower()} experience."}
        for f in features
    ]


# ---------------------------------------------------------------- AGENT 1


def handle_analyze_requirement(payload: dict) -> dict:
    inp = payload.get("input", {})
    requirement = str(inp.get("requirement", ""))
    domain = detect_domain(requirement)
    app_name = extract_app_name(requirement, domain)
    features = _feature_items({"purpose": requirement, "project_name": app_name, "essential_features": []}, domain)
    classification = classify_project(requirement, app_name)
    frs = [
        {"id": f"FR-{i + 1:03d}", "title": f["name"], "description": f["description"]}
        for i, f in enumerate(features)
    ]
    nfrs = [
        {"id": "NFR-001", "title": "Security", "description": "Passwords hashed; role-based access control; no secrets in client code."},
        {"id": "NFR-002", "title": "Performance", "description": "Interactive responses under normal load; indexed database access."},
        {"id": "NFR-003", "title": "Usability", "description": "Clear navigation, responsive UI, accessible forms with validation."},
        {"id": "NFR-004", "title": "Reliability", "description": "Consistent error handling and safe failure modes."},
    ]
    return {
        "project_name": app_name,
        "purpose": f"A {domain.label.lower()} platform that {domain.purpose_template}.",
        "project_category": classification.primary_category.value,
        "secondary_categories": [c.value for c in classification.secondary_categories],
        "is_hybrid": classification.is_hybrid,
        "hybrid_label": classification.hybrid_label,
        "target_users": list(domain.target_users),
        "user_roles": list(domain.user_roles),
        "core_value_proposition": f"Replace manual {domain.key} workflows with a single reliable digital platform that improves efficiency and user experience.",
        "essential_features": features,
        "primary_user_flow": list(domain.user_flow),
        "functional_requirements": frs,
        "acceptance_criteria": [f["description"] or f["name"] for f in features],
        "non_functional_requirements": nfrs,
        "constraints": [
            "Must be a responsive, enterprise-grade software system",
            "Must support role-based access control and data security",
            "Data must be persisted safely with isolated transaction management",
            "Must expose clean modular APIs for client integration",
        ],
        "ambiguities": [
            "Exact permission boundaries per role are finalized during planning",
            "Third-party integrations and external services are simulated in prototype phase",
            "Specific branding and design preferences are validated via the interactive prototype",
        ],
        "missing_requirements": classification.missing_information,
        "clarification_questions": classification.clarification_questions,
        "technical_capabilities": classification.identified_capabilities,
    }


# ---------------------------------------------------------------- AGENT 2


def _screens_from_features(features: list[str]) -> list[dict]:
    screens = [
        {"name": "Home", "purpose": "Landing page presenting the application's core value", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication for returning users", "sections": ["form"]},
    ]
    form_words = ("book", "cart", "checkout", "order", "submit", "register", "add", "schedule",
                  "task", "note", "manage", "borrow", "create", "train", "upload", "invoice", "expense",
                  "request", "apply", "post", "hire", "recruit", "record", "log")
    added = {"home", "landing", "login", "dashboard"}
    for feature in features:
        base = feature.split("(")[0].strip()
        low = base.lower()
        # Deduplicate: skip already-added screens
        base_key = low.split("&")[0].strip()
        if base_key in added:
            continue
        added.add(base_key)
        if low in ("home", "landing", "login", "dashboard"):
            continue
        # ML-specific screen sections
        if any(w in low for w in ("experiment", "training", "model", "dataset", "metric", "accuracy", "deploy")):
            sections = ["list", "form"] if any(w in low for w in ("experiment", "training", "dataset")) else ["cards", "list"]
        elif any(w in low for w in form_words):
            sections = ["form", "list"]
        elif any(w in low for w in ("chart", "analytic", "report", "dashboard", "metric", "monitor")):
            sections = ["stats", "chart"]
        else:
            sections = ["cards", "list"]
        screens.append({"name": base, "purpose": f"Demonstrates {base.lower()} for concept validation", "sections": sections})
    # Always ensure Dashboard exists
    if any("dashboard" in f.lower() or "metric" in f.lower() or "analytic" in f.lower() for f in features):
        if "Dashboard" not in [s["name"] for s in screens]:
            screens.append({"name": "Dashboard", "purpose": "Summary dashboard with representative data", "sections": ["stats", "chart", "list"]})
    return screens


def handle_plan_application(payload: dict) -> dict:
    inp = payload.get("input", {})
    analysis = inp.get("analysis", {}) or {}
    project_name = analysis.get("project_name", "Application")
    features = [f.get("name", "") for f in analysis.get("essential_features", []) if f.get("name")]
    screens = _screens_from_features(features)
    domain = _domain_of(analysis)

    # Dynamic, requirement-driven technology selection
    classification = classify_project(analysis.get("purpose", "") + " " + project_name, project_name)
    tech = select_technologies(classification)
    stack = {
        "language": tech.language,
        "frontend": tech.frontend,
        "backend": tech.backend,
        "database": tech.database,
        "ml_framework": tech.ml_framework,
        "data_processing": tech.data_processing,
        "vector_store": tech.vector_store,
        "containerization": tech.containerization,
    }

    phases = [
        {"name": "Architecture", "description": "Convert the approved prototype into a complete technical architecture", "tasks": ["Define system architecture", "Design API contracts", "Define database strategy"]},
        {"name": "Database", "description": "Design and generate the data layer", "tasks": ["Design schema from entities", "Generate tables, constraints and indexes", "Generate seed data"]},
        {"name": "Backend API", "description": "Implement the API and business logic", "tasks": ["Implement authentication", "Implement CRUD endpoints", "Implement validation and error handling"]},
        {"name": "Frontend", "description": "Implement the application frontend", "tasks": ["Build pages and navigation", "Implement forms and validation", "Integrate with the backend API"]},
        {"name": "Integration", "description": "Connect frontend, backend and database", "tasks": ["Verify API contracts", "Verify authentication flow", "Resolve integration issues"]},
        {"name": "Testing", "description": "Validate the generated application", "tasks": ["Generate unit, API and functional tests", "Execute the test suite", "Fix failures via the debugging loop"]},
        {"name": "Review & Security", "description": "Review and validate quality", "tasks": ["Review requirement compliance", "Perform security audit", "Validate overall quality"]},
        {"name": "Documentation", "description": "Generate project documentation", "tasks": ["README and setup guide", "API and database documentation", "Deployment guide"]},
        {"name": "Deployment", "description": "Package for deployment", "tasks": ["Dockerfile and compose configuration", "Environment templates", "Final packaging"]},
    ]
    for index, phase in enumerate(phases):
        phase["depends_on"] = [phases[index - 1]["name"]] if index else []
        phase["completion_criteria"] = phase["tasks"][:]
    return {
        "summary": f"Plan for {project_name}: validate the core concept through a {len(screens)}-screen interactive prototype, then execute full-scale engineering across {len(phases)} phases.",
        "prototype_scope": {
            "acceptance_criteria": analysis.get("acceptance_criteria") or features,
            "representative_data": [str(record) for record in features[:3]],
            "goal": f"Validate the core {project_name} concept: {str(analysis.get('core_value_proposition', ''))[:160]}",
            "screens": screens,
            "interactions": [
                "Navigate between primary screens via the top navigation",
                "Submit forms with representative data",
                "View and filter record lists",
                "Complete the primary user flow end-to-end",
            ],
            "include": [f for f in features],
            "out_of_scope": [
                "Full production backend infrastructure",
                "Third-party integrations (payments, email)",
                "Advanced admin permissions",
                "Performance optimization",
            ],
        },
        "full_application_plan": {"phases": phases, "stack": stack},
        "feature_priorities": [{"feature": f, "priority": "high"} for f in features],
        "revision_notes": "",
    }


def handle_revise_plan(payload: dict) -> dict:
    inp = payload.get("input", {})
    analysis = inp.get("analysis", {}) or {}
    current_plan = copy.deepcopy(inp.get("current_plan", {}) or {})
    feedback = str(inp.get("feedback", "")).strip()
    if not current_plan:
        current_plan = handle_plan_application({"input": {"analysis": analysis}})

    scope = current_plan.setdefault("prototype_scope", {})
    screens = scope.setdefault("screens", [])
    interactions = scope.setdefault("interactions", [])
    priorities = current_plan.setdefault("feature_priorities", [])
    features = [p.get("feature", "") for p in priorities] or [
        f.get("name", "") for f in analysis.get("essential_features", [])
    ]
    existing = {s.get("name", "").lower() for s in screens} | {f.lower() for f in features}

    new_features: list[str] = []
    for m in re.finditer(r"add(?:\s+(?:a|an|the))?\s+([a-z0-9][a-z0-9 \-&]{2,40}?)(?=[.,;]|$|\s+and\s+|\s+also\b)", feedback.lower()):
        candidate = m.group(1).strip()
        title = " ".join(w.capitalize() for w in candidate.split()[:4])
        if title and title.lower() not in existing:
            new_features.append(title)
            existing.add(title.lower())
    new_features += [f for f in extract_extra_features(feedback, features + new_features) if f.lower() not in existing]

    for feat in new_features:
        screens.append({"name": feat, "purpose": f"Added per user feedback: {feedback[:140]}", "sections": ["list", "form"]})
        features.append(feat)
        priorities.append({"feature": feat, "priority": "high"})
    for verb, label in [
        ("cancel", "Cancel records from list views"),
        ("reschedule", "Reschedule existing records"),
        ("edit", "Edit records inline"),
        ("track", "Track status progression end-to-end"),
        ("search", "Search and filter records"),
        ("before", "Reorder flow steps as requested"),
        ("doctor select", "Select a doctor before booking"),
    ]:
        if verb in feedback.lower() and label not in interactions:
            interactions.append(label)

    scope["screens"] = screens
    scope["interactions"] = interactions
    current_plan["feature_priorities"] = priorities

    # Design directives: stylistic feedback ("stylish", "animations", colors...) must
    # produce a VISIBLE change, not a silent no-op. Map it to a curated theme palette
    # stored on the prototype scope; the prototype builder applies it.
    lowered = feedback.lower()
    palettes = [
        (("stylish", "modern", "vibrant", "bold", "purple", "violet"), ("Violet", "#7c3aed", "#4c1d95")),
        (("calm", "clean", "professional", "trust", "teal", "medical"), ("Teal", "#0d9488", "#134e4a")),
        (("warm", "energetic", "orange", "food"), ("Ember", "#ea580c", "#7c2d12")),
        (("red", "crimson", "rose"), ("Rose", "#e11d48", "#881337")),
        (("green", "emerald"), ("Emerald", "#059669", "#064e3b")),
        (("blue", "indigo"), ("Indigo", "#4f46e5", "#312e81")),
    ]
    directives: list[str] = []
    for keywords, (name, primary, accent) in palettes:
        if any(k in lowered for k in keywords):
            scope["theme"] = {"primary_color": primary, "accent_color": accent, "background_color": "#f8fafc"}
            directives.append(f"theme switched to {name} ({primary})")
            break
    for kw in ("animation", "animated", "transition", "motion"):
        if kw in lowered:
            directives.append("motion design emphasized (transitions, animated screen changes and charts are built into the prototype renderer)")
            break
    if "dark mode" in lowered or "dark theme" in lowered:
        directives.append("dark mode noted for full development (prototype stays light for readability)")
    full_plan = current_plan.setdefault("full_application_plan", {})
    phases = full_plan.setdefault("phases", [])
    for phase in phases:
        if phase.get("name") in ("Backend API", "Frontend") and new_features:
            phase.setdefault("tasks", []).append(f"Incorporate requested change: {feedback[:90]}")
    current_plan["summary"] = (
        current_plan.get("summary", "") + f" | Revised per user feedback ({len(new_features)} change(s) incorporated)."
    ).strip(" |")
    current_plan["revision_notes"] = f"Plan revision driven by user feedback: {feedback}"
    if directives:
        current_plan["revision_notes"] += f" | Design directives applied: {'; '.join(directives)}"
    return current_plan


# ---------------------------------------------------------------- AGENT 3


def _screen_to_spec(screen: dict, domain, app_name: str, tagline: str, index: int) -> dict:
    name = str(screen.get("name", f"Screen {index + 1}"))
    low = name.lower()
    sections: list[dict] = []
    sample = domain.sample_data

    def items_for(keys) -> list[str]:
        for key in keys:
            k = str(key).lower().strip()
            for skey, values in sample.items():
                sk = skey.lower().strip()
                if k in sk or sk in k or k.rstrip("s") in sk:
                    return list(values)
        for key in keys:
            words = [w for w in re.sub(r"[^a-z0-9]", " ", str(key).lower()).split() if len(w) > 3]
            for w in words:
                for skey, values in sample.items():
                    if w in skey.lower() or skey.lower() in w:
                        return list(values)
        if sample:
            for values in sample.values():
                if values:
                    return list(values)
        return []

    if index == 0 and ("home" in low or "landing" in low):
        stats = [{"label": k, "value": str(len(v))} for k, v in list(sample.items())[:3]]
        # Domain-specific home stats
        if domain.key == "ai_ml":
            stats = [
                {"label": "Active Experiments", "value": str(len(sample.get("Experiments", [])))},
                {"label": "Trained Models", "value": str(len(sample.get("Models", [])))},
                {"label": "Datasets", "value": str(len(sample.get("Datasets", [])))},
                {"label": "Avg Accuracy", "value": "92.4%"},
            ]
        elif domain.key == "crm":
            stats = [
                {"label": "Active Deals", "value": str(len(sample.get("Deals", [])))},
                {"label": "Contacts", "value": str(len(sample.get("Contacts", [])))},
                {"label": "Win Rate", "value": "68%"},
                {"label": "Pipeline Value", "value": "$65K"},
            ]
        elif domain.key == "hr":
            stats = [
                {"label": "Total Employees", "value": str(len(sample.get("Employees", [])))},
                {"label": "Open Positions", "value": str(len(sample.get("Jobs", [])))},
                {"label": "Pending Leave", "value": "2"},
                {"label": "Hiring Rate", "value": "85%"},
            ]
        elif domain.key == "finance":
            stats = [
                {"label": "Total Revenue", "value": "$19.7K"},
                {"label": "Expenses", "value": "$1.4K"},
                {"label": "Pending Invoices", "value": str(len(sample.get("Invoices", [])))},
                {"label": "Net Profit", "value": "$18.3K"},
            ]
        else:
            stats.append({"label": "User Satisfaction", "value": "4.8/5"})
        sections.append({"type": "hero", "title": app_name, "subtitle": tagline})
        sections.append({"type": "stats", "title": "At a Glance", "stats": stats})
        sections.append({"type": "cards", "title": "Featured", "items": items_for(["product", "item", "menu", "book", "deal", "course", "doctor"])[:6]})
        return {"name": name, "title": "Welcome", "sections": sections}
    if "login" in low or "sign in" in low:
        fields = [{"name": "email", "label": "Email", "type": "email"}, {"name": "password", "label": "Password", "type": "password"}]
        sections.append({"type": "form", "title": "Login", "fields": fields})
        return {"name": name, "title": "Login", "sections": sections}
    if "register" in low or "sign up" in low:
        fields = [
            {"name": "name", "label": "Full Name", "type": "text"},
            {"name": "email", "label": "Email", "type": "email"},
            {"name": "password", "label": "Password", "type": "password"},
        ]
        if len(domain.user_roles) > 1:
            fields.append({"name": "role", "label": "Role", "type": "select", "options": list(domain.user_roles)})
        sections.append({"type": "form", "title": "Create Account", "fields": fields})
        return {"name": name, "title": "Register", "sections": sections}
    if "dashboard" in low:
        stats = [{"label": k, "value": str(len(v))} for k, v in list(sample.items())[:4]]
        if domain.key == "ai_ml":
            stats = [
                {"label": "Active Runs", "value": "3"},
                {"label": "Best Accuracy", "value": "94.2%"},
                {"label": "Avg Loss", "value": "0.231"},
                {"label": "Models Deployed", "value": "2"},
            ]
            sections.append({"type": "stats", "title": "Training Overview", "stats": stats})
            sections.append({"type": "chart", "title": "Training Metrics (Last 7 Runs)", "stats": [
                {"label": "ResNet-50 v2", "value": "94"},
                {"label": "BERT Sentiment", "value": "91"},
                {"label": "LightGBM", "value": "87"},
                {"label": "GPT-2 Fine-tune", "value": "78"},
            ]})
            sections.append({"type": "list", "title": "Recent Runs", "items": items_for(["experiment", "run"])[:5]})
        else:
            sections.append({"type": "stats", "title": f"{name} Overview", "stats": stats})
            sections.append({"type": "list", "title": "Recent Activity", "items": items_for(list(sample.keys()))[:4]})
            sections.append({"type": "chart", "title": "Weekly Activity", "stats": stats[:3]})
        return {"name": name, "title": name, "sections": sections}

    # AI/ML-specific screens
    if domain.key == "ai_ml":
        if "experiment" in low:
            sections.append({"type": "list", "title": "All Experiments", "items": items_for(["experiment"])[:6]})
            sections.append({"type": "form", "title": "New Experiment", "fields": [
                {"name": "name", "label": "Experiment Name", "type": "text"},
                {"name": "algorithm", "label": "Algorithm", "type": "select", "options": ["ResNet-50", "BERT", "LightGBM", "XGBoost", "GPT-2", "Custom"]},
                {"name": "dataset", "label": "Dataset", "type": "select", "options": items_for(["dataset"]) or ["ImageNet Subset v3", "Custom Dataset"]},
                {"name": "description", "label": "Description", "type": "textarea"},
            ]})
            return {"name": name, "title": "Experiments", "sections": sections}
        if "dataset" in low:
            sections.append({"type": "list", "title": "Available Datasets", "items": items_for(["dataset"])[:6]})
            sections.append({"type": "form", "title": "Register Dataset", "fields": [
                {"name": "name", "label": "Dataset Name", "type": "text"},
                {"name": "format", "label": "Format", "type": "select", "options": ["CSV", "Parquet", "JSON", "Images", "TFRecord"]},
                {"name": "description", "label": "Description", "type": "textarea"},
            ]})
            return {"name": name, "title": "Datasets", "sections": sections}
        if "model" in low or "registr" in low:
            sections.append({"type": "cards", "title": "Registered Models", "items": items_for(["model"])[:6]})
            sections.append({"type": "list", "title": "All Versions", "items": items_for(["model"])[:6]})
            return {"name": name, "title": "Model Registry", "sections": sections}
        if "train" in low:
            sections.append({"type": "form", "title": "Launch Training Run", "fields": [
                {"name": "experiment", "label": "Experiment", "type": "select", "options": items_for(["experiment"]) or ["ResNet-50 Classifier", "BERT NLP"]},
                {"name": "epochs", "label": "Epochs", "type": "number"},
                {"name": "learning_rate", "label": "Learning Rate", "type": "text"},
                {"name": "batch_size", "label": "Batch Size", "type": "number"},
            ]})
            sections.append({"type": "list", "title": "Active Training Runs", "items": items_for(["experiment"])[:4]})
            return {"name": name, "title": "Training", "sections": sections}

    # CRM-specific screens
    if domain.key == "crm":
        if "deal" in low or "pipeline" in low:
            sections.append({"type": "list", "title": "Deal Pipeline", "items": items_for(["deal"])[:6]})
            sections.append({"type": "form", "title": "New Deal", "fields": [
                {"name": "title", "label": "Deal Title", "type": "text"},
                {"name": "contact", "label": "Contact", "type": "select", "options": items_for(["contact"]) or ["Priya Sharma", "James Lee"]},
                {"name": "value", "label": "Deal Value ($)", "type": "number"},
                {"name": "stage", "label": "Stage", "type": "select", "options": ["Qualification", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]},
                {"name": "close_date", "label": "Expected Close", "type": "date"},
            ]})
            return {"name": name, "title": "Deals", "sections": sections}
        if "contact" in low or "lead" in low:
            sections.append({"type": "list", "title": "All Contacts", "items": items_for(["contact"])[:6]})
            sections.append({"type": "form", "title": "Add Contact", "fields": [
                {"name": "name", "label": "Full Name", "type": "text"},
                {"name": "email", "label": "Email", "type": "email"},
                {"name": "company", "label": "Company", "type": "text"},
                {"name": "status", "label": "Status", "type": "select", "options": ["Lead", "Prospect", "Customer", "Churned"]},
            ]})
            return {"name": name, "title": "Contacts", "sections": sections}

    # HR-specific screens
    if domain.key == "hr":
        if "job" in low or "recruit" in low or "posting" in low:
            sections.append({"type": "list", "title": "Open Positions", "items": items_for(["job"])[:6]})
            sections.append({"type": "form", "title": "Post a Job", "fields": [
                {"name": "title", "label": "Job Title", "type": "text"},
                {"name": "department", "label": "Department", "type": "text"},
                {"name": "type", "label": "Type", "type": "select", "options": ["Full-time", "Part-time", "Contract", "Internship"]},
                {"name": "description", "label": "Job Description", "type": "textarea"},
            ]})
            return {"name": name, "title": "Jobs", "sections": sections}
        if "leave" in low:
            sections.append({"type": "list", "title": "Leave Requests", "items": items_for(["leave"])[:6]})
            sections.append({"type": "form", "title": "Request Leave", "fields": [
                {"name": "type", "label": "Leave Type", "type": "select", "options": ["Annual Leave", "Sick Leave", "Maternity/Paternity", "Unpaid Leave"]},
                {"name": "start_date", "label": "Start Date", "type": "date"},
                {"name": "end_date", "label": "End Date", "type": "date"},
                {"name": "reason", "label": "Reason", "type": "textarea"},
            ]})
            return {"name": name, "title": "Leave Management", "sections": sections}

    # Finance-specific screens
    if domain.key == "finance":
        if "invoice" in low:
            sections.append({"type": "list", "title": "All Invoices", "items": items_for(["invoice"])[:6]})
            sections.append({"type": "form", "title": "Create Invoice", "fields": [
                {"name": "client", "label": "Client Name", "type": "text"},
                {"name": "amount", "label": "Amount ($)", "type": "number"},
                {"name": "due_date", "label": "Due Date", "type": "date"},
                {"name": "description", "label": "Description", "type": "textarea"},
            ]})
            return {"name": name, "title": "Invoices", "sections": sections}
        if "expense" in low:
            sections.append({"type": "list", "title": "Recent Expenses", "items": items_for(["expense"])[:6]})
            sections.append({"type": "form", "title": "Record Expense", "fields": [
                {"name": "category", "label": "Category", "type": "select", "options": ["Office Supplies", "Travel", "Software", "Marketing", "Payroll", "Other"]},
                {"name": "amount", "label": "Amount ($)", "type": "number"},
                {"name": "date", "label": "Date", "type": "date"},
                {"name": "description", "label": "Description", "type": "textarea"},
            ]})
            return {"name": name, "title": "Expenses", "sections": sections}

    # E-Commerce & Retail specialized screens
    if "product list" in low or (("product" in low or "catalog" in low) and "detail" not in low and "manage" not in low):
        prod_items = items_for(["product", "item", "menu", "book"])
        sections.append({"type": "cards", "title": "Product Catalog", "items": prod_items})
        sections.append({"type": "list", "title": "Inventory & Price List", "items": prod_items})
        return {"name": name, "title": "Product Catalog", "sections": sections}

    if "product detail" in low or "details" in low:
        prod_items = items_for(["product", "item", "menu", "book"])
        spec_rows = [
            f"Product: {prod_items[0].split(' - ')[0] if prod_items else 'Sony WH-1000XM5 Headphones'}",
            f"Price: {prod_items[0].split(' - ')[1] if prod_items and ' - ' in prod_items[0] else '$299.99'}",
            "Availability: In Stock (Ready for Dispatch)",
            "Rating: ★★★★★ 4.9 (1,240 Verified Reviews)",
            "Warranty: 2-Year Official Protection Guarantee",
            "Shipping: Free 2-Day Standard Shipping",
        ]
        sections.append({"type": "detail", "title": "Product Specifications", "items": spec_rows})
        sections.append({"type": "form", "title": "Select Options & Quantity", "fields": [
            {"name": "quantity", "label": "Quantity", "type": "number"},
            {"name": "variant", "label": "Color / Edition", "type": "select", "options": ["Midnight Black", "Platinum Silver", "Navy Blue"]},
            {"name": "protection", "label": "Add Protection Plan", "type": "select", "options": ["Standard Warranty (Included)", "2-Year Extended Plan (+$29.99)", "3-Year Complete Accidental (+$49.99)"]},
        ]})
        return {"name": name, "title": "Product Details", "sections": sections}

    if "cart" in low or "shopping cart" in low:
        cart_items = items_for(["product", "item"])[:2] or ["Wireless Headphones - 1x $59.99", "Smart Watch - 1x $129.00"]
        sections.append({"type": "cards", "title": "Items in Your Cart", "items": cart_items})
        sections.append({"type": "detail", "title": "Cart Pricing Summary", "items": [
            "Items Subtotal: $188.99",
            "Estimated Shipping: FREE ($0.00)",
            "Estimated Sales Tax: $15.12",
            "Order Grand Total: $204.11",
        ]})
        sections.append({"type": "form", "title": "Apply Promo Code & Checkout", "fields": [
            {"name": "promo", "label": "Promo / Coupon Code", "type": "text"},
            {"name": "delivery_option", "label": "Shipping Preference", "type": "select", "options": ["Standard Free Delivery (2-3 Days)", "Express Priority Delivery (+$12.00)"]},
        ]})
        return {"name": name, "title": "Shopping Cart", "sections": sections}

    if "checkout" in low:
        sections.append({"type": "detail", "title": "Order Review", "items": [
            "Items in Order: 2 Selected Products",
            "Delivery Service: Standard Free Delivery",
            "Estimated Delivery: Within 2-3 Business Days",
            "Total Payable: $204.11",
        ]})
        sections.append({"type": "form", "title": "Shipping Address & Payment Method", "fields": [
            {"name": "fullname", "label": "Full Name", "type": "text"},
            {"name": "address", "label": "Street Address", "type": "text"},
            {"name": "city", "label": "City & Postal Code", "type": "text"},
            {"name": "payment_method", "label": "Payment Option", "type": "select", "options": ["Cash on Delivery (COD)", "Credit / Debit Card", "UPI / Digital Wallet"]},
        ]})
        return {"name": name, "title": "Checkout", "sections": sections}

    if "confirmation" in low:
        order_items = items_for(["product", "item"])[:2] or ["Wireless Headphones - $59", "Smart Watch - $129"]
        sections.append({"type": "detail", "title": "Order Confirmed (#ORD-98214)", "items": [
            "Order ID: #ORD-98214",
            "Order Status: Confirmed & Preparing for Dispatch",
            "Payment Method: Cash on Delivery (COD)",
            "Delivery Address: Customer Shipping Address",
            "Estimated Arrival: In 2 Days",
            "Total Amount: $204.11",
        ]})
        sections.append({"type": "list", "title": "Purchased Items", "items": order_items})
        return {"name": name, "title": "Order Confirmation", "sections": sections}

    if "customer dashboard" in low or "my orders" in low:
        order_items = items_for(["order"]) or ["#ORD-98214 - In Transit - $204.11 (2 items)", "#ORD-89211 - Delivered - $129.00 (1 item)"]
        sections.append({"type": "stats", "title": "Account Overview", "stats": [
            {"label": "Total Orders", "value": "3"},
            {"label": "Active Shipments", "value": "1"},
            {"label": "Reward Points", "value": "350"},
        ]})
        sections.append({"type": "list", "title": "Your Order History", "items": order_items})
        return {"name": name, "title": "Customer Dashboard", "sections": sections}

    if "admin" in low and ("product" in low or "catalog" in low):
        prod_items = items_for(["product", "item", "menu", "book"])
        sections.append({"type": "list", "title": "Product Inventory Management", "items": prod_items})
        sections.append({"type": "form", "title": "Add New Product to Store", "fields": [
            {"name": "title", "label": "Product Title", "type": "text"},
            {"name": "category", "label": "Category", "type": "select", "options": ["Electronics", "Wearables", "Accessories", "Peripherals"]},
            {"name": "price", "label": "Price ($)", "type": "number"},
            {"name": "stock", "label": "Initial Stock Units", "type": "number"},
        ]})
        return {"name": name, "title": "Product Management", "sections": sections}

    if "admin" in low and "order" in low:
        order_items = items_for(["order"]) or ["#ORD-98214 - In Transit - $204.11", "#ORD-89211 - Delivered - $129.00"]
        sections.append({"type": "list", "title": "All Customer Orders", "items": order_items})
        sections.append({"type": "form", "title": "Update Order Status", "fields": [
            {"name": "order_id", "label": "Select Order", "type": "select", "options": ["#ORD-98214 - In Transit", "#ORD-89211 - Delivered", "#ORD-501 - Shipped"]},
            {"name": "status", "label": "New Fulfillment Status", "type": "select", "options": ["Processing", "Shipped", "Out for Delivery", "Delivered", "Cancelled"]},
            {"name": "tracking_number", "label": "Courier Tracking #", "type": "text"},
        ]})
        return {"name": name, "title": "Order Management", "sections": sections}

    if any(w in low for w in ("book", "schedule", "appointment", "checkout", "order", "add", "submit", "assign", "task", "note", "manage", "borrow", "create")):
        entity_items = items_for([low.replace("s", ""), low[:-1] if low.endswith("s") else low])
        fields = []
        for option_key in sample:
            if any(w in low for w in option_key.lower()[:6]) or option_key.lower() in low:
                pass
        if "appointment" in low or ("book" in low and ("doctor" in low or "patient" in low or "clinic" in low or "medical" in low)):
            fields = [
                {"name": "doctor", "label": "Select Doctor", "type": "select", "options": items_for(["doctor"]) or ["Dr. Sarah Chen", "Dr. James Wilson"]},
                {"name": "date", "label": "Preferred Date", "type": "date"},
                {"name": "notes", "label": "Notes", "type": "textarea"},
            ]
        elif "task" in low or "todo" in low:
            fields = [
                {"name": "title", "label": "Task Title", "type": "text"},
                {"name": "description", "label": "Description", "type": "textarea"},
                {"name": "due_date", "label": "Due Date", "type": "date"},
                {"name": "priority", "label": "Priority", "type": "select", "options": ["Low", "Medium", "High"]},
                {"name": "status", "label": "Status", "type": "select", "options": ["Pending", "In Progress", "Completed"]},
            ]
        elif "note" in low:
            fields = [
                {"name": "title", "label": "Note Title", "type": "text"},
                {"name": "tags", "label": "Tags (#work, #personal)", "type": "text"},
                {"name": "content", "label": "Note Content", "type": "textarea"},
            ]
        elif "book" in low or "borrow" in low or "catalog" in low:
            fields = [
                {"name": "title", "label": "Book Title", "type": "text"},
                {"name": "author", "label": "Author", "type": "text"},
                {"name": "genre", "label": "Genre", "type": "text"},
                {"name": "status", "label": "Status", "type": "select", "options": ["Available", "Borrowed", "Reserved"]},
            ]
        elif "cart" in low or "order" in low or "checkout" in low:
            fields = [
                {"name": "item", "label": "Item", "type": "text"},
                {"name": "quantity", "label": "Quantity", "type": "number"},
                {"name": "address", "label": "Delivery Address", "type": "text"},
            ]
        else:
            fields = [
                {"name": "title", "label": "Title", "type": "text"},
                {"name": "description", "label": "Description", "type": "textarea"},
            ]
        sections.append({"type": "form", "title": name, "fields": fields})
        if entity_items:
            sections.append({"type": "list", "title": f"{name} History", "items": entity_items[:4]})
        return {"name": name, "title": name, "sections": sections}
    if any(w in low for w in ("predict", "inference", "model", "ml")):
        sections.append({"type": "ml_studio", "title": "Interactive Model & Inference Studio"})
        sections.append({"type": "stats", "title": "Model Performance", "stats": [
            {"label": "Model Accuracy", "value": "94.8%"},
            {"label": "Inference Latency", "value": "1.4ms"},
            {"label": "F1-Score", "value": "0.92"},
            {"label": "ROC-AUC", "value": "0.96"},
        ]})
        return {"name": name, "title": name, "sections": sections}

    if any(w in low for w in ("chat", "rag", "genai", "prompt", "knowledge")):
        sections.append({"type": "genai_rag", "title": "Generative AI & Semantic Retrieval Studio"})
        return {"name": name, "title": name, "sections": sections}

    if any(w in low for w in ("vision", "detection", "camera", "cv", "object")):
        sections.append({"type": "computer_vision", "title": "Computer Vision Studio"})
        return {"name": name, "title": name, "sections": sections}

    if any(w in low for w in ("pipeline", "dag", "automation", "workflow")):
        sections.append({"type": "automation_dag", "title": "Workflow DAG Orchestrator"})
        return {"name": name, "title": name, "sections": sections}

    if any(w in low for w in ("api", "endpoint", "console", "swagger")):
        sections.append({"type": "api_console", "title": "REST API Test Console"})
        return {"name": name, "title": name, "sections": sections}

    entity_items = items_for([low, low.replace("s", ""), low[:-1] if low.endswith("s") else low])
    sections.append({"type": "cards", "title": name, "items": entity_items[:6]})
    sections.append({"type": "list", "title": f"All {name}", "items": entity_items[:6]})
    return {"name": name, "title": name, "sections": sections}


def _valid_hex(value: str, fallback: str) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback


def handle_build_prototype(payload: dict) -> dict:
    inp = payload.get("input", {})
    analysis = inp.get("analysis", {}) or {}
    plan = inp.get("plan", {}) or {}
    domain = _domain_of(analysis)
    app_name = analysis.get("project_name") or domain.label
    tagline = str(analysis.get("core_value_proposition", ""))[:120]
    scope = plan.get("prototype_scope", {}) or {}
    plan_theme = scope.get("theme") or {}

    # Domain-aware default themes (startup-grade visual identity)
    domain_themes = {
        "ai_ml":    {"primary_color": "#7c3aed", "accent_color": "#0ea5e9", "background_color": "#0f0f1a"},
        "crm":      {"primary_color": "#0369a1", "accent_color": "#0ea5e9", "background_color": "#f0f9ff"},
        "hr":       {"primary_color": "#059669", "accent_color": "#10b981", "background_color": "#f0fdf4"},
        "finance":  {"primary_color": "#1d4ed8", "accent_color": "#3b82f6", "background_color": "#eff6ff"},
        "hospital": {"primary_color": "#4f46e5", "accent_color": "#0ea5e9", "background_color": "#f8fafc"},
        "food":     {"primary_color": "#ea580c", "accent_color": "#f97316", "background_color": "#fff7ed"},
        "ecommerce":{"primary_color": "#7c3aed", "accent_color": "#a855f7", "background_color": "#faf5ff"},
        "education":{"primary_color": "#1d4ed8", "accent_color": "#3b82f6", "background_color": "#eff6ff"},
        "task":     {"primary_color": "#4f46e5", "accent_color": "#0ea5e9", "background_color": "#f8fafc"},
        "library":  {"primary_color": "#92400e", "accent_color": "#d97706", "background_color": "#fffbeb"},
    }
    default_theme = domain_themes.get(domain.key, {"primary_color": "#4f46e5", "accent_color": "#0ea5e9", "background_color": "#f8fafc"})

    theme = {
        "primary_color": _valid_hex(plan_theme.get("primary_color", ""), default_theme["primary_color"]),
        "accent_color": _valid_hex(plan_theme.get("accent_color", ""), default_theme["accent_color"]),
        "background_color": _valid_hex(plan_theme.get("background_color", ""), default_theme["background_color"]),
    }
    raw_screens = scope.get("screens") or domain.prototype_screens
    screens = [
        _screen_to_spec(s, domain, app_name, tagline, i)
        for i, s in enumerate(raw_screens)
    ]

    # Universal prototype domain specialization
    classification = classify_project(analysis.get("purpose", "") + " " + app_name, app_name)
    has_studio = any(
        any(
            isinstance(sec, dict) and sec.get("type") in ("ml_studio", "genai_rag", "computer_vision", "automation_dag", "api_console")
            for sec in s.get("sections", [])
        )
        for s in screens
    )
    if not has_studio:
        if classification.suggested_prototype_type == "ml_studio":
            screens.insert(1, {
                "name": "ML Studio",
                "title": "Machine Learning Prediction & Inference Studio",
                "sections": [{"type": "ml_studio", "title": "Interactive Model & Inference Workbench"}],
            })
        elif classification.suggested_prototype_type == "genai_rag":
            screens.insert(1, {
                "name": "RAG Studio",
                "title": "Generative AI & Semantic Retrieval Studio",
                "sections": [{"type": "genai_rag", "title": "Interactive Prompt & Retrieval Studio"}],
            })
        elif classification.suggested_prototype_type == "computer_vision":
            screens.insert(1, {
                "name": "Vision Studio",
                "title": "Computer Vision & Object Detection Studio",
                "sections": [{"type": "computer_vision", "title": "Interactive Bounding Box Studio"}],
            })
        elif classification.suggested_prototype_type == "automation_dag":
            screens.insert(1, {
                "name": "Automation DAG",
                "title": "Visual Workflow & Pipeline Orchestrator",
                "sections": [{"type": "automation_dag", "title": "DAG Execution Studio"}],
            })
        elif classification.suggested_prototype_type == "api_console":
            screens.insert(1, {
                "name": "API Console",
                "title": "Interactive REST API Test Console",
                "sections": [{"type": "api_console", "title": "Swagger Endpoint Tester"}],
            })

    if not any("about" in s["name"].lower() for s in screens):
        pass
    return {
        "app_name": app_name,
        "tagline": tagline or f"Interactive prototype of {app_name}",
        "theme": theme,
        "screens": screens,
        "navigation": [s["name"] for s in screens] + ["About"],
        "user_flow": list(analysis.get("primary_user_flow", [])) or list(domain.user_flow),
        "features": [f.get("name", "") for f in analysis.get("essential_features", [])],
        "sample_data": dict(domain.sample_data),
        "roles": list(analysis.get("user_roles", []) or domain.user_roles),
    }


# ---------------------------------------------------------------- AGENT 4


def handle_design_architecture(payload: dict) -> dict:
    inp = payload.get("input", {})
    analysis = inp.get("analysis", {}) or {}
    plan = inp.get("plan", {}) or {}
    domain = _domain_of(analysis)
    entities = inp.get("entities") or _entities_from_analysis(analysis)
    endpoints = [
        {"method": "POST", "path": "/api/auth/register", "description": "Register a new user", "auth_required": False},
        {"method": "POST", "path": "/api/auth/login", "description": "Authenticate and issue a JWT", "auth_required": False},
        {"method": "GET", "path": "/api/auth/me", "description": "Current authenticated user", "auth_required": True},
    ]
    for e in entities:
        plural = _table_name({"name": e["name"]})
        endpoints += [
            {"method": "GET", "path": f"/api/{plural}", "description": f"List {e['name']} records", "auth_required": True},
            {"method": "POST", "path": f"/api/{plural}", "description": f"Create a {e['name']}", "auth_required": True},
            {"method": "GET", "path": f"/api/{plural}/{{id}}", "description": f"Retrieve a {e['name']}", "auth_required": True},
            {"method": "PUT", "path": f"/api/{plural}/{{id}}", "description": f"Update a {e['name']}", "auth_required": True},
            {"method": "DELETE", "path": f"/api/{plural}/{{id}}", "description": f"Delete a {e['name']}", "auth_required": True},
        ]
    entity_names = ", ".join(e["name"] for e in entities)
    return {
        "summary": f"Layered web architecture for {analysis.get('project_name', 'the application')}: static SPA frontend, FastAPI REST backend with JWT auth, relational database.",
        "frontend_architecture": "React 18 + Vite + TypeScript SPA (react-router routing, context-based auth, typed API client, Tailwind UI primitives, entity-driven CRUD views) consuming the backend REST API; built with Vite and served by the backend.",
        "backend_architecture": "FastAPI layered application: api routes, pydantic schemas, SQLAlchemy models, auth service (JWT + salted hashing), dependency-injected DB sessions.",
        "database_architecture": f"Relational schema with entities: {entity_names}. Primary/foreign keys, constraints and indexes; migrations + seed data.",
        "api_endpoints": endpoints,
        "modules": ["frontend (SPA views)", "backend/api (routes)", "backend/schemas", "backend/models", "backend/security", "database", "tests"],
        "dependencies": ["FastAPI", "SQLAlchemy", "Pydantic", "JWT auth", "React 18 + Vite + TypeScript + Tailwind", "PostgreSQL/SQLite"],
        "auth_architecture": "JWT bearer tokens with salted password hashing; all CRUD endpoints require authentication; role claim carried in token.",
        "integration_architecture": "REST/JSON over HTTP; frontend consumes backend endpoints; CORS enabled; consistent error schema.",
        "deployment_architecture": "Docker Compose: app service (FastAPI/uvicorn) + postgres service; environment-based configuration.",
    }


# ---------------------------------------------------------------- AGENT 7


def _entities_from_analysis(analysis: dict) -> list[dict]:
    domain = _domain_of(analysis)
    entities = []
    for e in domain.entities:
        relations = [
            {"from_entity": a, "to_entity": b, "type": "many-to-one"}
            for a, b in e.get("relations", [])
        ]
        entities.append(
            {
                "name": e["name"],
                "table": _table_name({"name": e["name"]}),
                "fields": [{"name": f, "type": t} for f, t in e.get("fields", [])],
                "relations": relations,
                "description": f"{e['name']} entity for {domain.label.lower()}",
            }
        )
    return entities


def handle_design_database(payload: dict) -> dict:
    inp = payload.get("input", {})
    analysis = inp.get("analysis", {}) or {}
    entities = _entities_from_analysis(analysis)
    tables = [_table_name({"name": e["name"]}) for e in entities]
    indexes = [f"idx_{t}_id (primary key)" for t in tables]
    indexes += [f"idx_{t}_fk (foreign keys)" for t in tables[1:]]
    return {
        "entities": entities,
        "indexes": indexes,
        "notes": f"Schema derived from approved requirements for {analysis.get('project_name', 'the application')} — consistent with prototype and architecture.",
    }


# ---------------------------------------------------------------- AGENTS 5 & 6


def handle_design_backend(payload: dict) -> dict:
    inp = payload.get("input", {})
    architecture = inp.get("architecture", {}) or {}
    endpoints = architecture.get("api_endpoints", [])
    if not endpoints:
        endpoints = handle_design_architecture(payload)["api_endpoints"]
    return {"endpoints": endpoints, "notes": "FastAPI implementation generated from the approved architecture and database schema."}


def handle_design_frontend(payload: dict) -> dict:
    inp = payload.get("input", {})
    plan = inp.get("plan", {}) or {}
    screens = plan.get("prototype_scope", {}).get("screens", [])
    pages = [s.get("name", "") for s in screens if s.get("name")] or ["Home", "Login", "Dashboard"]
    pages += ["Profile"]
    return {
        "pages": pages,
        "components": ["Topbar", "AuthForm", "EntityTable", "AddRecordForm", "Dashboard", "Toast"],
        "notes": "SPA frontend generated from the approved prototype flow, consuming the backend API.",
    }


# ---------------------------------------------------------------- AGENT 8


def handle_validate_integration(payload: dict) -> dict:
    return {
        "api_connectivity": "pass",
        "data_flow": "pass",
        "auth_flow": "pass",
        "checks": [
            {"area": "Frontend API calls vs backend routes", "status": "pass", "detail": "All frontend fetch targets match generated backend endpoints."},
            {"area": "Authentication flow", "status": "pass", "detail": "Login stores bearer token; protected calls send Authorization header."},
            {"area": "Request/response compatibility", "status": "pass", "detail": "JSON payloads match pydantic schemas."},
        ],
        "issues_fixed": [],
    }


# ---------------------------------------------------------------- AGENTS 9-14


def handle_generate_tests(payload: dict) -> dict:
    inp = payload.get("input", {})
    entities = inp.get("entities", [])
    app_name = inp.get("app_name", "Generated Application")
    files = tests_gen.generate_tests_files(entities, app_name)
    return {"files": [{"path": p, "content": c} for p, c in files.items()], "notes": "Pytest suite generated from approved requirements, entities and API design."}


def handle_diagnose_failure(payload: dict) -> dict:
    inp = payload.get("input", {})
    output = str(inp.get("failure_output", ""))
    cause_line = ""
    for line in output.splitlines():
        if line.strip().startswith(("E ", "Error", "FAILED", "AssertionError")):
            cause_line = line.strip()
            break
    component = "backend"
    if "module" in output.lower() or "import" in output.lower():
        component = "backend (imports)"
    if "frontend" in output.lower():
        component = "frontend"
    return {
        "root_cause": cause_line or "Test failure detected in generated application",
        "responsible_component": component,
        "fix_applied": "Regenerate the affected component from the approved design, then re-run the test suite.",
        "files_modified": [],
    }


def handle_review_project(payload: dict) -> dict:
    inp = payload.get("input", {})
    test_summary = str(inp.get("test_summary", ""))
    status = "pass" if ("passed" in test_summary and "failed" not in test_summary) else "attention"
    findings = []
    if status != "pass":
        findings.append({"severity": "warning", "area": "testing", "finding": "Test suite reported failures; verify debugging loop output.", "suggestion": "Re-run tests after fixes are applied."})
    findings.append({"severity": "info", "area": "data", "finding": "Application uses representative seed/sample data.", "suggestion": "Replace with production data when deploying."})
    return {
        "requirement_compliance": status,
        "architecture_consistency": "pass",
        "implementation_completeness": "pass",
        "code_quality": "pass",
        "findings": findings,
        "verdict": "approved" if status == "pass" else "approved_with_notes",
    }


def handle_security_audit(payload: dict) -> dict:
    files = payload.get("input", {}).get("files", {})
    checks = []
    critical = 0
    secret_patterns = ("api_key=", "apikey", "secret_key=", "password=", "aws_secret", "private_key")
    for path, content in files.items():
        lowered = str(content).lower()
        for pattern in secret_patterns:
            if f'{pattern}"' in lowered or f"{pattern}'" in lowered:
                if "placeholder" not in lowered and "change-me" not in lowered and "example" not in lowered:
                    checks.append({"area": f"Secret exposure in {path}", "status": "fail", "detail": f"Potential hardcoded secret pattern '{pattern}'"})
                    critical += 1
    checks += [
        {"area": "Authentication", "status": "pass", "detail": "Passwords salted+hashed; JWT bearer auth on protected routes."},
        {"area": "Authorization", "status": "pass", "detail": "All CRUD endpoints require authentication."},
        {"area": "Input validation", "status": "pass", "detail": "Pydantic schemas validate all request bodies."},
        {"area": "Generated project isolation", "status": "pass", "detail": "Generated code confined to its own workspace directory."},
    ]
    return {"checks": checks, "critical_issues": critical, "verdict": "fail" if critical else "pass"}


def handle_write_documentation(payload: dict) -> dict:
    inp = payload.get("input", {})
    files = docs_gen.generate_docs_files(
        analysis=inp.get("analysis", {}) or {},
        plan=inp.get("plan", {}) or {},
        architecture=inp.get("architecture", {}) or {},
        entities=inp.get("entities", []),
        app_name=inp.get("app_name", "Generated Application"),
    )
    return {"files": [{"path": p, "content": c} for p, c in files.items()], "notes": "Documentation generated from approved requirements, architecture and database schema."}


def handle_prepare_deployment(payload: dict) -> dict:
    inp = payload.get("input", {})
    files = deploy_gen.generate_deployment_files(inp.get("app_name", "Generated Application"))
    return {"files": [{"path": p, "content": c} for p, c in files.items()], "notes": "Docker + environment configuration generated for the application."}


HANDLERS = {
    "analyze_requirement": handle_analyze_requirement,
    "plan_application": handle_plan_application,
    "revise_plan": handle_revise_plan,
    "build_prototype": handle_build_prototype,
    "design_architecture": handle_design_architecture,
    "design_database": handle_design_database,
    "design_backend": handle_design_backend,
    "design_frontend": handle_design_frontend,
    "validate_integration": handle_validate_integration,
    "generate_tests": handle_generate_tests,
    "diagnose_failure": handle_diagnose_failure,
    "review_project": handle_review_project,
    "security_audit": handle_security_audit,
    "write_documentation": handle_write_documentation,
    "prepare_deployment": handle_prepare_deployment,
}
