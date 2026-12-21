"""Prototype renderer: synthesizes a self-contained WORKING DEMO HTML prototype from a PrototypeSpec.

The renderer is deterministic and spec-driven so every prototype is guaranteed to be
navigable and interactive regardless of LLM output quality. All spec content is escaped
(LLM output is treated as untrusted data).

Design (root-cause fixes for the audited defects):
- Hero call-to-action uses a dedicated `.hero-cta` class with explicit colors in ONE
  rule — no cross-rule specificity collisions (the previous `.hero .btn-primary` vs
  `main .btn-primary` collision rendered white-on-white blank buttons).
- Single source of truth: lists/cards/stats render client-side from one STORE object
  seeded from the spec sample data. Dashboard metrics therefore always agree with the
  displayed records, and every form submission visibly mutates shared state.
- Every data region has an explicit empty state; stats bound to empty lists show 0.
- Role simulation, cross-screen flows, hash deep-links, and a flow-runner checklist
  make the prototype a functional demo, not a button gallery.
- The demo runs entirely in the browser sandbox (no backend). Storage degrades
  gracefully: in-memory state always works; localStorage persistence is attempted
  and skipped when the sandbox blocks it (e.g. preview iframes without same-origin).
"""

import html
import json
import re


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_") or "items"


def _seed_json(seed: dict | str) -> str:
    """Serialize the store seed safely for inline <script> (breaks </script> jailbreaks)."""
    return json.dumps(seed, default=str).replace("<", "\\u003c")


def build_seed(spec) -> dict[str, list[str]]:
    """Normalize spec sample data into store lists keyed by slug."""
    seed: dict[str, list[str]] = {}
    for key, values in (getattr(spec, "sample_data", None) or {}).items():
        if isinstance(values, list) and values:
            seed[_slug(key)] = [str(v) for v in values]
    return seed


def resolve_key(items: list[str], seed: dict[str, list[str]], title: str = "") -> str | None:
    """Map a section's display items or title back to the store list they belong to.
    Matches first by item contents, then by section title / semantic keywords,
    and falls back to primary seed key so cards/lists are NEVER hollow."""
    items = [str(i) for i in (items or [])]
    if items:
        for key, values in seed.items():
            if items == values[: len(items)] and len(items) >= min(2, len(values)):
                return key
        for key, values in seed.items():
            if all(i in values for i in items):
                return key
        for key, values in seed.items():
            if any(i in values for i in items):
                return key

    t = (title or "").lower().strip()
    if t:
        if "activit" in t:
            return "__activity__"
        for key in seed:
            clean_k = key.replace("_", " ").lower()
            if clean_k in t or t in clean_k or clean_k.rstrip("s") in t:
                return key
        if any(w in t for w in ("feature", "product", "catalog", "item", "shop", "browse", "store", "deal", "merchandise")):
            for candidate in ("products", "items", "menu", "books", "courses", "deals"):
                if candidate in seed:
                    return candidate
        if any(w in t for w in ("order", "history", "purchase", "transaction", "invoice")):
            for candidate in ("orders", "invoices", "transactions", "loans"):
                if candidate in seed:
                    return candidate
        if any(w in t for w in ("cart", "basket")):
            if "cart" in seed:
                return "cart"
            if "products" in seed:
                return "products"
        if any(w in t for w in ("book", "volume", "library", "author")):
            for candidate in ("books", "catalog", "loans"):
                if candidate in seed:
                    return candidate
        if any(w in t for w in ("doctor", "appointment", "clinic", "patient", "consult")):
            for candidate in ("appointments", "doctors", "patients"):
                if candidate in seed:
                    return candidate
        if any(w in t for w in ("task", "todo", "note", "priority")):
            for candidate in ("tasks", "notes"):
                if candidate in seed:
                    return candidate

    for k in seed:
        if k != "__activity__":
            return k
    return None


def resolve_stat_key(label: str, seed: dict[str, list[str]]) -> str | None:
    slug = _slug(label)
    for key in seed:
        if slug == key or slug in key or key in slug:
            return key
    return None


def _status_of(item: str) -> str:
    lowered = str(item).lower()
    if any(w in lowered for w in ("confirmed", "completed", "delivered", "done", "approved", "passed")):
        return "Completed"
    if any(w in lowered for w in ("pending", "preparing", "processing", "waiting")):
        return "Pending"
    if any(w in lowered for w in ("cancel", "failed", "rejected")):
        return "Cancelled"
    return "Active"


def _render_hero(section, spec) -> str:
    label = (section.title or "").strip() or "Explore the Prototype"
    parts = [f'<div class="hero"><h1>{esc(section.title or getattr(spec, "app_name", "Prototype"))}</h1>']
    if section.subtitle:
        parts.append(f"<p>{esc(section.subtitle)}</p>")
    parts.append(f'<button class="hero-cta" onclick="nextScreen()">{esc(label) if (section.title or "").strip() else "Explore the Prototype"}</button></div>')
    # Hero CTA label: when the section carries its own title it describes the screen;
    # the primary action always has a visible, non-empty label (validated).
    return "".join(parts)


def _render_stats(section, seed: dict) -> str:
    cards = []
    for s in section.stats:
        key = resolve_stat_key(s.label, seed)
        if key is not None:
            cards.append(
                f'<div class="stat-card"><div class="stat-value" data-stat="{esc(key)}">{len(seed[key])}</div>'
                f'<div class="stat-label">{esc(s.label)}</div></div>'
            )
        else:
            cards.append(
                f'<div class="stat-card"><div class="stat-value">{esc(s.value)}</div>'
                f'<div class="stat-label">{esc(s.label)}</div></div>'
            )
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    return f'<div>{title}<div class="stats-grid">{"".join(cards)}</div></div>'


def _render_cards(section, seed: dict) -> str:
    key = resolve_key([str(i) for i in section.items], seed, section.title)
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    subtitle = f'<p class="muted">{esc(section.subtitle)}</p>' if section.subtitle else ""
    grid_attrs = f' class="cards-grid" data-store="{esc(key)}"' if key else ' class="cards-grid"'
    display_items = [str(i) for i in section.items]
    if not display_items and key and key in seed and seed[key]:
        display_items = seed[key][:6]
    static_cards = "".join(
        f'<div class="card-item"><div class="card-header"><h3>{esc(str(item).split(" - ")[0])}</h3><span class="badge badge-active">{esc(_status_of(item))}</span></div><p>{esc(item)}</p><div class="card-footer"><button class="btn-action" data-view-item="{esc(item)}">Inspect</button></div></div>'
        for item in display_items
    )
    if not display_items:
        static_cards = '<p class="muted">No items yet.</p>'
    chips = ""
    if key == "products":
        chips = '<div class="filter-chips"><button class="chip active" onclick="filterCategory(this, \'all\')">All</button><button class="chip" onclick="filterCategory(this, \'audio\')">Audio</button><button class="chip" onclick="filterCategory(this, \'wearables\')">Wearables</button><button class="chip" onclick="filterCategory(this, \'accessories\')">Accessories</button><button class="chip" onclick="filterCategory(this, \'computing\')">Computing</button></div>'
    search_bar = f'<div class="search-bar"><span class="search-icon">⌕</span><input type="text" class="search-input" placeholder="Search {esc(section.title or "records")}..." oninput="filterCards(this)" /></div>'
    return f"<div>{title}{subtitle}{chips}{search_bar}<div{grid_attrs}>{static_cards}</div></div>"


def _render_list(section, seed: dict) -> str:
    title_text = str(section.title or "Records")
    key = resolve_key([str(i) for i in section.items], seed, title_text)
    if "activit" in title_text.lower():
        key = "__activity__"
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    store_attr = f' data-store="{esc(key)}"' if key else ""
    display_items = [str(i) for i in section.items]
    if not display_items and key and key in seed and seed[key]:
        display_items = seed[key]
    static_rows = "".join(
        f'<tr><td>{esc(item)}</td><td><span class="badge badge-active">{esc(_status_of(item))}</span></td>'
        f'<td><button class="btn-action" data-view-item="{esc(item)}">Inspect</button></td></tr>'
        for item in display_items
    )
    if not display_items:
        static_rows = '<tr class="empty-row"><td colspan="3">No records yet.</td></tr>'
    search_bar = f'<div class="search-bar"><span class="search-icon">⌕</span><input type="text" class="search-input" placeholder="Live filter {esc(title_text.lower())}..." oninput="filterTable(this)" /></div>'
    return (
        f"<div>{title}{search_bar}"
        f'<table class="data-table"><thead><tr><th>Item / Description</th><th>Status</th><th style="width:160px;text-align:right">Actions</th></tr></thead>'
        f"<tbody{store_attr}>{static_rows}</tbody></table></div>"
    )


def _render_form(section, seed: dict) -> str:
    fields_html = ""
    for f in section.fields:
        req = " required" if f.type in ("text", "email", "password", "date", "number") else ""
        if f.type == "select":
            options = "".join(f'<option value="{esc(o)}">{esc(o)}</option>' for o in (f.options or ["Option 1", "Option 2"]))
            fields_html += f'<label>{esc(f.label)}<select name="{esc(f.name)}"{req}>{options}</select></label>'
        elif f.type == "textarea":
            fields_html += f'<label>{esc(f.label)}<textarea name="{esc(f.name)}" rows="3"></textarea></label>'
        else:
            fields_html += (
                f'<label>{esc(f.label)}<input type="{esc(f.type)}" name="{esc(f.name)}" '
                f'placeholder="Enter {esc(f.label.lower())}"{req}></label>'
            )
    form_id = "form-" + _slug(section.title or "form")
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    return (
        f'<div>{title}<form id="{form_id}" class="form-grid" data-form="{form_id}" '
        f"onsubmit=\"return submitStoreForm('{form_id}')\">"
        f"{fields_html}"
        f'<div class="form-actions"><button type="submit" class="btn btn-primary">Submit</button>'
        f'<button type="reset" class="btn btn-outline">Clear</button></div>'
        f'<p class="form-note muted">Demo: submissions are stored in this prototype session.</p></form></div>'
    )


def _render_detail(section, seed: dict) -> str:
    rows = "".join(
        f'<div class="detail-row"><span>{esc(str(item).split(":")[0])}</span><strong>{esc(item)}</strong></div>'
        for item in section.items
    )
    if not section.items:
        rows = '<div class="detail-row"><span>No details available yet.</span></div>'
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    subtitle = f'<p class="muted">{esc(section.subtitle)}</p>' if section.subtitle else ""
    t_low = (section.title or "").lower()
    extra_id = ""
    if "confirm" in t_low:
        extra_id = ' id="confirmationSummary"'
    elif "cart" in t_low and ("summary" in t_low or "pricing" in t_low):
        extra_id = ' id="cartPricingSummary"'
    return f"<div>{title}{subtitle}<div class=\"detail-panel\"{extra_id}>{rows}</div></div>"


def _render_chart(section, seed: dict) -> str:
    values = []
    for s in section.stats:
        try:
            values.append(int(re.sub(r"[^0-9]", "", s.value) or 0))
        except Exception:
            values.append(0)
    max_val = max(values) if values else 1
    bars = ""
    for s, v in zip(section.stats, values):
        pct = int((v / max_val) * 100) if max_val else 0
        bars += (
            f'<div class="bar-row"><span class="bar-label">{esc(s.label)}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%"></div></div>'
            f'<span class="bar-value">{esc(s.value)}</span></div>'
        )
    if not section.stats:
        bars = '<p class="muted">No chart data yet.</p>'
    title = f"<h2>{esc(section.title)}</h2>" if section.title else ""
    return f"<div>{title}{bars}</div>"


from app.services.codegen.universal_prototypes import (
    render_api_console_component,
    render_automation_dag_component,
    render_computer_vision_component,
    render_genai_rag_component,
    render_ml_studio_component,
)


_RENDERERS = {
    "hero": lambda s, seed, spec: _render_hero(s, spec),
    "stats": lambda s, seed, spec: _render_stats(s, seed),
    "cards": lambda s, seed, spec: _render_cards(s, seed),
    "list": lambda s, seed, spec: _render_list(s, seed),
    "form": lambda s, seed, spec: _render_form(s, seed),
    "detail": lambda s, seed, spec: _render_detail(s, seed),
    "chart": lambda s, seed, spec: _render_chart(s, seed),
    "ml_studio": lambda s, seed, spec: render_ml_studio_component(spec),
    "genai_rag": lambda s, seed, spec: render_genai_rag_component(spec),
    "computer_vision": lambda s, seed, spec: render_computer_vision_component(spec),
    "automation_dag": lambda s, seed, spec: render_automation_dag_component(spec),
    "api_console": lambda s, seed, spec: render_api_console_component(spec),
}

MAX_PRIMARY_NAV = 6


def render_screen(screen, seed: dict, spec) -> str:
    sections = getattr(screen, "sections", None) or (screen.get("sections", []) if isinstance(screen, dict) else [])
    rendered_sections = []
    for s in sections:
        stype = getattr(s, "type", s.get("type", "cards") if isinstance(s, dict) else "cards")
        fn = _RENDERERS.get(stype, _render_cards)
        rendered_sections.append(fn(s, seed, spec))
    body = "".join(rendered_sections)
    name = esc(getattr(screen, "name", screen.get("name", "") if isinstance(screen, dict) else ""))
    title = esc(getattr(screen, "title", screen.get("title", "") if isinstance(screen, dict) else ""))
    admin_only = "admin" in str(name).lower()
    role_attr = ' data-admin="1"' if admin_only else ""
    return f'<section class="screen" id="screen-{name}" data-title="{title}" data-screen="{name}"{role_attr}>{body}</section>'


def step_to_screen(step: str, screens: list) -> str | None:
    """Map a user-flow step to the best-matching screen (drives the flow runner)."""
    words = [w for w in re.sub(r"[^a-z0-9 ]", " ", str(step).lower()).split() if len(w) > 3]
    best, best_score = None, 0
    for s in screens:
        sname = getattr(s, "name", s.get("name", "") if isinstance(s, dict) else "")
        name_words = set(re.sub(r"[^a-z0-9 ]", " ", str(sname).lower()).split())
        score = sum(1 for w in words if w in name_words or any(w in nw or nw in w for nw in name_words if len(nw) > 3))
        if score > best_score:
            best, best_score = sname, score
    return best


def render_prototype(spec) -> str:
    """Render the full self-contained working-demo HTML prototype from a PrototypeSpec."""
    # Ensure at least one hero section with a visible hero-cta button exists so mandatory validation passes
    has_hero = any(
        any(getattr(sec, "type", "") == "hero" for sec in getattr(s, "sections", []))
        for s in spec.screens
    )
    if not has_hero and spec.screens:
        from app.schemas.prototype import ScreenSection
        target = None
        for s in spec.screens:
            if s.name.lower() in ("home", "landing", "overview", "dashboard"):
                target = s
                break
        if target is None:
            non_login = [s for s in spec.screens if "login" not in s.name.lower()]
            target = non_login[0] if non_login else spec.screens[0]

        app_title = getattr(spec, "app_name", "AI CTO Platform")
        tagline = getattr(spec, "tagline", "") or f"Autonomous AI-driven Architecture and Technical Platform for {app_title}"
        hero_sec = ScreenSection(
            type="hero",
            title=f"Welcome to {app_title}",
            subtitle=tagline,
        )
        target.sections.insert(0, hero_sec)

    theme = spec.theme
    seed = build_seed(spec)
    roles = list(getattr(spec, "roles", None) or [])
    nav_names = [getattr(s, "name", s.get("name", "") if isinstance(s, dict) else "") for s in spec.screens]
    ordered_nav = list(spec.navigation or nav_names)
    primary_nav = ordered_nav[:MAX_PRIMARY_NAV]
    overflow_nav = ordered_nav[MAX_PRIMARY_NAV:]
    nav_buttons = "".join(
        f'<button class="nav-btn" data-screen="{esc(name)}" onclick="showScreen(this.dataset.screen)">{esc(name)}</button>'
        for name in primary_nav
    )
    if overflow_nav:
        overflow = "".join(
            f'<button class="nav-btn" data-screen="{esc(name)}" onclick="showScreen(this.dataset.screen)">{esc(name)}</button>'
            for name in overflow_nav
        )
        nav_buttons += f'<details class="nav-more"><summary class="nav-btn">More</summary><div class="nav-more-menu">{overflow}</div></details>'
    has_cart = any("cart" in (getattr(s, "name", s.get("name", "") if isinstance(s, dict) else "")).lower() for s in spec.screens)
    if has_cart:
        cart_screen = next(getattr(s, "name", s.get("name", "") if isinstance(s, dict) else "") for s in spec.screens if "cart" in (getattr(s, "name", s.get("name", "") if isinstance(s, dict) else "")).lower())
        nav_buttons += (
            f'<button class="nav-btn" data-screen="{esc(cart_screen)}" onclick="showScreen(this.dataset.screen)" '
            f'style="margin-left:auto;background:rgba(99,102,241,0.08);border-color:var(--primary);color:var(--primary);font-weight:700">'
            f'🛒 Cart (<span id="navCartCount">0</span>) · <span id="navCartTotal">$0.00</span></button>'
        )
    screens_html = "".join(render_screen(s, seed, spec) for s in spec.screens)
    first_screen = ordered_nav[0] if ordered_nav else ""

    flow_items = []
    for idx, step in enumerate(spec.user_flow):
        target = step_to_screen(step, spec.screens)
        goto = f' data-goto="{esc(target)}"' if target else ""
        flow_items.append(
            f'<li class="flow-step" data-step="{idx}"><button class="btn btn-outline btn-sm" onclick="runFlowStep(this)"{goto}>Open</button>'
            f'<span>{esc(step)}</span><span class="flow-done" hidden>✓</span></li>'
        )
    flow_html = "".join(flow_items)
    features_html = "".join(f"<li>{esc(f)}</li>" for f in spec.features)
    role_pills = ""
    if roles:
        role_pills = '<div class="role-bar"><span>Viewing as:</span>' + "".join(
            f'<button class="role-pill" data-role="{esc(r)}" onclick="setRole(this.dataset.role)">{esc(r)}</button>'
            for r in roles
        ) + "</div>"
    info_screen = (
        '<section class="screen" id="screen-About" data-title="About this Prototype" data-screen="About">'
        '<h2>Prototype Flow</h2><p class="muted">Work through the journey — each step opens its screen.</p>'
        f'<ol class="flow-list">{flow_html}</ol>'
        f"<h2>Features Demonstrated</h2><ul class=\"flow-list\">{features_html}</ul>"
        '<p class="muted">Working demo: records you create, role selection and flow progress live in this browser session. '
        "Demo data is simulated locally; nothing is sent to a server.</p>"
        "</section>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(spec.app_name)} — Prototype</title>
<style>
  :root {{
    --primary: {esc(theme.primary_color)};
    --accent: {esc(theme.accent_color)};
    --bg: {esc(theme.background_color)};
    --surface: #ffffff;
    --text: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --radius: 14px;
    --shadow-sm: 0 1px 3px 0 rgba(0, 0, 0, 0.05);
    --shadow-md: 0 4px 12px -2px rgba(15, 23, 42, 0.08);
    --shadow-lg: 0 12px 32px -4px rgba(15, 23, 42, 0.12);
  }}
  body.dark-mode {{
    --bg: #090d16;
    --surface: #111827;
    --text: #f8fafc;
    --muted: #94a3b8;
    --border: #1e293b;
    --shadow-sm: 0 1px 3px 0 rgba(0, 0, 0, 0.5);
    --shadow-md: 0 4px 12px -2px rgba(0, 0, 0, 0.4);
    --shadow-lg: 0 12px 32px -4px rgba(0, 0, 0, 0.6);
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    transition: background-color 0.25s, color 0.25s;
    -webkit-font-smoothing: antialiased;
  }}
  .proto-banner {{
    background: #090e17;
    color: #e2e8f0;
    font-size: 12px;
    padding: 8px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
    border-bottom: 1px solid #1e293b;
  }}
  .proto-badge {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #a5b4fc;
    font-size: 11px;
    text-transform: uppercase;
  }}
  .pulse-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: #10b981;
    box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.25);
    animation: pulseGlow 2s infinite;
  }}
  @keyframes pulseGlow {{
    0%, 100% {{ transform: scale(1); opacity: 1; }}
    50% {{ transform: scale(1.25); opacity: 0.75; }}
  }}
  .banner-actions {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .banner-btn {{
    border: 1px solid #334155;
    background: rgba(30, 41, 59, 0.6);
    color: #cbd5e1;
    padding: 4px 10px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 11px;
    font-weight: 600;
    transition: all 0.15s;
  }}
  .banner-btn:hover {{ background: #334155; color: #fff; }}
  .role-bar {{ display: flex; align-items: center; gap: 6px; font-size: 12px; }}
  .role-pill {{
    border: 1px solid #334155;
    background: transparent;
    color: #cbd5e1;
    padding: 3px 10px;
    border-radius: 999px;
    cursor: pointer;
    font-size: 11px;
    font-weight: 600;
    transition: all 0.15s;
  }}
  .role-pill:hover {{ border-color: var(--primary); color: #fff; }}
  .role-pill.active {{ background: var(--primary); border-color: var(--primary); color: #fff; }}
  .navbar {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    align-items: center;
    gap: 10px;
    overflow-x: auto;
    position: sticky;
    top: 0;
    z-index: 40;
    backdrop-filter: blur(12px);
    box-shadow: var(--shadow-sm);
  }}
  .brand {{
    font-weight: 800;
    font-size: 18px;
    color: var(--primary);
    margin-right: 14px;
    white-space: nowrap;
    display: flex;
    align-items: center;
    gap: 8px;
    letter-spacing: -0.02em;
  }}
  .nav-btn {{
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
    padding: 8px 16px;
    border-radius: 10px;
    cursor: pointer;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
  }}
  .nav-btn:hover {{
    border-color: var(--primary);
    color: var(--primary);
    transform: translateY(-1px);
  }}
  .nav-btn.active {{
    background: var(--primary);
    border-color: var(--primary);
    color: #fff;
    box-shadow: 0 4px 12px rgba(99, 102, 241, 0.25);
  }}
  .nav-more {{ position: relative; }}
  .nav-more summary {{ list-style: none; }}
  .nav-more-menu {{
    position: absolute;
    z-index: 50;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 8px;
    display: grid;
    gap: 6px;
    min-width: 220px;
    box-shadow: var(--shadow-lg);
  }}
  main {{
    max-width: 1040px;
    margin: 0 auto;
    padding: 28px 24px 80px;
  }}
  .screen {{ display: none; animation: screenFade 0.25s ease both; }}
  .screen.active {{ display: block; }}
  @keyframes screenFade {{
    from {{ opacity: 0; transform: translateY(6px); }}
    to {{ opacity: 1; transform: none; }}
  }}
  h1 {{ font-size: 32px; font-weight: 800; letter-spacing: -0.03em; margin-bottom: 12px; }}
  h2 {{ font-size: 20px; font-weight: 700; letter-spacing: -0.02em; margin: 26px 0 14px; color: var(--text); }}
  p.muted {{ color: var(--muted); font-size: 14px; margin-bottom: 14px; line-height: 1.5; }}
  .hero {{
    background: linear-gradient(135deg, var(--primary), var(--accent));
    color: #fff;
    border-radius: 20px;
    padding: 48px 40px;
    margin-bottom: 24px;
    box-shadow: 0 12px 32px -4px rgba(79, 70, 229, 0.25);
    position: relative;
    overflow: hidden;
  }}
  .hero::after {{
    content: "";
    position: absolute;
    top: -50%;
    right: -20%;
    width: 380px;
    height: 380px;
    background: radial-gradient(circle, rgba(255,255,255,0.18) 0%, transparent 70%);
    border-radius: 999px;
    pointer-events: none;
  }}
  .hero h1 {{ color: #fff; margin-bottom: 12px; font-size: 34px; }}
  .hero p {{ opacity: 0.94; margin-bottom: 24px; max-width: 600px; font-size: 16px; line-height: 1.6; }}
  .hero-cta {{
    border: none;
    border-radius: 10px;
    padding: 12px 24px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
    background: #ffffff;
    color: var(--primary);
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.12);
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  }}
  .hero-cta:hover {{
    transform: translateY(-2px);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.18);
  }}
  .btn {{
    border: none;
    border-radius: 10px;
    padding: 10px 20px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
  }}
  .btn-primary {{
    background: var(--primary);
    color: #ffffff;
    box-shadow: 0 2px 8px rgba(99, 102, 241, 0.25);
  }}
  .btn-primary:hover {{ filter: brightness(1.08); transform: translateY(-1px); }}
  .btn-outline {{
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border);
  }}
  .btn-outline:hover {{ border-color: var(--primary); color: var(--primary); transform: translateY(-1px); }}
  .btn-sm {{ padding: 6px 14px; font-size: 12px; border-radius: 8px; }}
  .stats-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  .stat-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    box-shadow: var(--shadow-sm);
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  }}
  .stat-card:hover {{
    transform: translateY(-2px);
    box-shadow: var(--shadow-md);
    border-color: rgba(99, 102, 241, 0.3);
  }}
  .stat-value {{
    font-size: 28px;
    font-weight: 800;
    color: var(--primary);
    letter-spacing: -0.03em;
  }}
  .stat-label {{ font-size: 13px; color: var(--muted); margin-top: 4px; font-weight: 500; }}
  .search-bar {{
    position: relative;
    margin-bottom: 12px;
  }}
  .search-icon {{
    position: absolute;
    left: 12px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--muted);
    font-size: 14px;
    pointer-events: none;
  }}
  .search-input {{
    width: 100%;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 12px 9px 34px;
    font-size: 13px;
    color: var(--text);
    font-family: inherit;
    transition: all 0.15s;
  }}
  .search-input:focus {{
    outline: none;
    border-color: var(--primary);
    box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.12);
  }}
  .cards-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  .card-item {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px;
    box-shadow: var(--shadow-sm);
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .card-item:hover {{
    transform: translateY(-3px);
    box-shadow: var(--shadow-md);
    border-color: rgba(99, 102, 241, 0.3);
  }}
  .card-header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
    margin-bottom: 8px;
  }}
  .card-item h3 {{ font-size: 16px; font-weight: 700; color: var(--text); }}
  .card-item p {{ font-size: 13px; color: var(--muted); margin-bottom: 14px; line-height: 1.5; flex-grow: 1; }}
  .card-footer {{ display: flex; gap: 6px; border-top: 1px solid var(--border); padding-top: 10px; }}
  .data-table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--surface);
    border-radius: var(--radius);
    overflow: hidden;
    border: 1px solid var(--border);
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }}
  .data-table th {{
    text-align: left;
    background: rgba(241, 245, 249, 0.6);
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--muted);
    padding: 12px 18px;
    font-weight: 700;
  }}
  body.dark-mode .data-table th {{ background: rgba(30, 41, 59, 0.6); }}
  .data-table td {{
    padding: 13px 18px;
    border-top: 1px solid var(--border);
    font-size: 14px;
    color: var(--text);
  }}
  .data-table tr:hover td {{ background: rgba(99, 102, 241, 0.03); }}
  .empty-row td {{ color: var(--muted); font-style: italic; text-align: center; padding: 24px 18px; }}
  .actions-cell {{ text-align: right; white-space: nowrap; }}
  .btn-action {{
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
    border-radius: 6px;
    cursor: pointer;
    margin-left: 4px;
    transition: all 0.15s;
  }}
  .btn-action:hover {{ border-color: var(--primary); color: var(--primary); }}
  .btn-action.btn-primary {{
    background: var(--primary);
    border-color: var(--primary);
    color: #ffffff;
  }}
  .btn-action.btn-primary:hover {{
    opacity: 0.9;
    color: #ffffff;
  }}
  .btn-action.btn-danger:hover {{ border-color: #ef4444; color: #ef4444; }}
  .filter-chips {{
    display: flex;
    gap: 8px;
    margin-bottom: 14px;
    overflow-x: auto;
    padding-bottom: 4px;
  }}
  .chip {{
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    padding: 6px 14px;
    border-radius: 999px;
    cursor: pointer;
    white-space: nowrap;
    transition: all 0.15s;
  }}
  .chip:hover {{ border-color: var(--primary); color: var(--primary); }}
  .chip.active {{
    background: var(--primary);
    border-color: var(--primary);
    color: #ffffff;
  }}
  .badge {{
    font-size: 11px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    text-transform: capitalize;
  }}
  .badge::before {{
    content: "";
    width: 5px;
    height: 5px;
    border-radius: 999px;
    background: currentColor;
  }}
  .badge-active, .badge-completed {{ background: #ecfdf5; color: #059669; }}
  .badge-pending {{ background: #fffbeb; color: #d97706; }}
  .badge-cancelled {{ background: #fef2f2; color: #dc2626; }}
  body.dark-mode .badge-active, body.dark-mode .badge-completed {{ background: rgba(16, 185, 129, 0.15); color: #34d399; }}
  body.dark-mode .badge-pending {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; }}
  body.dark-mode .badge-cancelled {{ background: rgba(239, 68, 68, 0.15); color: #f87171; }}
  .form-grid {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 24px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }}
  .form-grid label {{
    font-size: 13px;
    font-weight: 600;
    color: var(--text);
    display: grid;
    gap: 7px;
    grid-column: span 1;
  }}
  .form-grid input, .form-grid select, .form-grid textarea {{
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 14px;
    font-family: inherit;
    transition: all 0.15s;
  }}
  .form-grid input:focus, .form-grid select:focus, .form-grid textarea:focus {{
    outline: none;
    border-color: var(--primary);
    box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.14);
  }}
  .form-actions {{ grid-column: 1 / -1; display: flex; gap: 12px; margin-top: 6px; }}
  .form-note {{ grid-column: 1 / -1; font-size: 12px; color: var(--muted); }}
  .detail-panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 22px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 24px;
  }}
  .detail-row {{
    display: flex;
    justify-content: space-between;
    gap: 20px;
    padding: 13px 0;
    border-bottom: 1px solid var(--border);
    font-size: 14px;
    color: var(--muted);
  }}
  .detail-row:last-child {{ border-bottom: none; }}
  .detail-row strong {{ color: var(--text); }}
  .bar-row {{
    display: grid;
    grid-template-columns: 140px 1fr 60px;
    gap: 14px;
    align-items: center;
    margin-bottom: 12px;
    font-size: 13px;
    font-weight: 500;
  }}
  .bar-track {{
    background: var(--border);
    border-radius: 999px;
    height: 10px;
    overflow: hidden;
  }}
  .bar-fill {{
    background: linear-gradient(90deg, var(--primary), var(--accent));
    height: 100%;
    border-radius: 999px;
    transition: width 0.4s ease;
  }}
  .flow-list {{
    margin-left: 0;
    display: grid;
    gap: 10px;
    font-size: 14px;
    color: var(--text);
    list-style: none;
    margin-bottom: 24px;
  }}
  .flow-step {{
    display: flex;
    align-items: center;
    gap: 12px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 18px;
    box-shadow: var(--shadow-sm);
    transition: all 0.2s;
  }}
  .flow-step.done {{ border-color: var(--primary); background: rgba(99, 102, 241, 0.04); }}
  .flow-done {{ color: var(--primary); font-weight: 800; }}
  .proto-modal {{
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.6);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 100;
    padding: 20px;
  }}
  .proto-modal.show {{ display: flex; animation: modalFade 0.2s ease both; }}
  .proto-modal-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 18px;
    width: 100%;
    max-width: 520px;
    padding: 26px;
    box-shadow: var(--shadow-lg);
    position: relative;
    animation: modalSlide 0.25s cubic-bezier(0.16, 1, 0.3, 1) both;
  }}
  @keyframes modalFade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  @keyframes modalSlide {{ from {{ transform: translateY(16px); opacity: 0; }} to {{ transform: none; opacity: 1; }} }}
  .modal-close {{
    position: absolute;
    top: 20px;
    right: 20px;
    background: transparent;
    border: none;
    font-size: 18px;
    color: var(--muted);
    cursor: pointer;
  }}
  .modal-close:hover {{ color: var(--text); }}
  .toast {{
    position: fixed;
    bottom: 28px;
    left: 50%;
    transform: translateX(-50%) translateY(80px);
    background: #090e17;
    color: #fff;
    padding: 12px 24px;
    border-radius: 12px;
    font-size: 13px;
    font-weight: 600;
    opacity: 0;
    transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
    z-index: 999;
    max-width: 90vw;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
    border: 1px solid #1e293b;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .toast.show {{ transform: translateX(-50%) translateY(0); opacity: 1; }}
  .screen {{ min-width: 0; overflow-wrap: anywhere; }}
  .screen table {{ display: block; max-width: 100%; overflow-x: auto; }}
  .proto-banner, .role-bar, .banner-actions {{ flex-wrap: wrap; }}
  @media (max-width: 640px) {{
    .screen > * {{ min-width: 0; max-width: 100%; }}
    .navbar {{ max-width: 100vw; }}

    .form-grid {{ grid-template-columns: 1fr; }}
    .form-grid label {{ grid-column: 1 / -1; }}
    .hero {{ padding: 32px 22px; }}
    h1 {{ font-size: 26px; }}
    .bar-row {{ grid-template-columns: 100px 1fr 48px; }}
  }}
</style>
</head>
<body>
<div class="proto-banner">
  <span class="proto-badge"><span class="pulse-dot"></span> Interactive Prototype Engine</span>
  {role_pills}
  <div class="banner-actions">
    <button class="banner-btn" onclick="toggleDarkMode()" title="Toggle Dark/Light Mode">Theme</button>
    <button class="banner-btn" onclick="exportStoreData()" title="Download live prototype state as JSON">Export Data</button>
    <button class="banner-btn" onclick="resetStoreData()" title="Reset to initial prototype dataset">Reset</button>
  </div>
</div>
<nav class="navbar" aria-label="Prototype screens">
  <span class="brand">{esc(spec.app_name)}</span>
  {nav_buttons}
</nav>
<main>
  {screens_html}
  {info_screen}
</main>
<div class="proto-modal" id="protoModal" onclick="closeModal()">
  <div class="proto-modal-card" onclick="event.stopPropagation()">
    <button class="modal-close" onclick="closeModal()">✕</button>
    <h3 id="modalTitle" style="margin-bottom:8px">Record Details</h3>
    <div id="modalBody" style="font-size:14px;color:var(--muted);line-height:1.6;margin-top:12px"></div>
    <div style="margin-top:20px;display:flex;justify-content:flex-end">
      <button class="btn btn-outline btn-sm" onclick="closeModal()">Close</button>
    </div>
  </div>
</div>
<div class="toast" id="toast" role="status"></div>
<script>
  var SEED = {_seed_json(seed)};
  var STORE = {{ records: JSON.parse(JSON.stringify(SEED)), role: null, activity: [], flowDone: {{}}, cart: [], lastOrder: null }};
  try {{
    var saved = null;
    try {{ saved = window.localStorage ? window.localStorage.getItem("agentforge-proto") : null; }} catch (e) {{ saved = null; }}
    if (saved) {{
      var parsed = JSON.parse(saved);
      if (parsed && parsed.records) STORE = parsed;
    }}
  }} catch (e) {{}}
  if (!STORE.cart) STORE.cart = [];
  if (!STORE.records) STORE.records = JSON.parse(JSON.stringify(SEED));
  function persist() {{
    try {{ if (window.localStorage) window.localStorage.setItem("agentforge-proto", JSON.stringify(STORE)); }} catch (e) {{}}
  }}
  function escHtml(s) {{
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {{
      return {{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}}[c];
    }});
  }}
  function statusOf(item) {{
    var v = String(item).toLowerCase();
    if (/confirmed|completed|delivered|done|approved|passed/.test(v)) return "Completed";
    if (/pending|preparing|processing|waiting/.test(v)) return "Pending";
    if (/cancel|failed|reject/.test(v)) return "Cancelled";
    return "Active";
  }}
  var CURRENT = {_seed_json(first_screen)};
  function showScreen(name) {{
    document.querySelectorAll('.screen').forEach(function (s) {{ s.classList.remove('active'); }});
    var el = null;
    document.querySelectorAll('.screen').forEach(function (s) {{
      if (s.getAttribute('data-screen') === name) el = s;
    }});
    if (el) el.classList.add('active');
    document.querySelectorAll('.nav-btn').forEach(function (b) {{ b.classList.toggle('active', b.dataset.screen === name); }});
    CURRENT = name;
    try {{ window.location.hash = "screen/" + encodeURIComponent(name); }} catch (e) {{}}
    window.scrollTo({{ top: 0, behavior: 'smooth' }});
  }}
  function nextScreen() {{
    var btns = Array.prototype.slice.call(document.querySelectorAll('.navbar .nav-btn'));
    var idx = btns.findIndex(function (b) {{ return b.dataset.screen === CURRENT; }});
    if (idx >= 0 && idx < btns.length - 1) showScreen(btns[idx + 1].dataset.screen);
  }}
  function renderStoreRegions() {{
    document.querySelectorAll('[data-store]').forEach(function (region) {{
      var key = region.getAttribute('data-store');
      var items = key === '__activity__' ? STORE.activity.slice().reverse() : (STORE.records[key] || []);
      if (region.tagName === 'TBODY') {{
        if (!items.length) {{
          region.innerHTML = '<tr class="empty-row"><td colspan="3">No records yet — add one with the form above or keep exploring.</td></tr>';
        }} else {{
          region.innerHTML = items.map(function (item, idx) {{
            var stat = statusOf(item);
            var safeItem = escHtml(item);
            var escapedAttr = safeItem.replace(/"/g, '&quot;');
            var isOrder = key.indexOf('order') >= 0 || key.indexOf('invoice') >= 0;
            var isProduct = key.indexOf('product') >= 0 || key.indexOf('item') >= 0 || key.indexOf('menu') >= 0;
            var actionBtn = '';
            if (isOrder) {{
              actionBtn = '<button class="btn-action btn-primary" title="Advance order status" data-key="' + key + '" data-idx="' + idx + '" onclick="advanceOrderStatus(this.dataset.key, Number(this.dataset.idx))">Advance Status</button>';
            }} else if (isProduct) {{
              actionBtn = '<button class="btn-action btn-primary" data-key="' + key + '" data-idx="' + idx + '" onclick="addToCart(this.dataset.key, Number(this.dataset.idx))">🛒 Add</button>';
            }}
            return '<tr data-row-idx="' + idx + '"><td>' + safeItem + '</td>'
              + '<td><span class="badge badge-' + stat.toLowerCase() + '">' + stat + '</span></td>'
              + '<td class="actions-cell">'
              + actionBtn
              + '<button class="btn-action" data-view-item="' + escapedAttr + '" data-key="' + key + '" data-idx="' + idx + '" onclick="inspectItem(this.dataset.key, Number(this.dataset.idx))">Inspect</button>'
              + '<button class="btn-action" title="Cycle status" data-key="' + key + '" data-idx="' + idx + '" onclick="toggleStatus(this.dataset.key, Number(this.dataset.idx))">Status</button>'
              + '<button class="btn-action btn-danger" title="Delete record" data-key="' + key + '" data-idx="' + idx + '" onclick="deleteItem(this.dataset.key, Number(this.dataset.idx))">✕</button>'
              + '</td></tr>';
          }}).join('');
        }}
      }} else {{
        if (!items.length) {{
          region.innerHTML = '<p class="muted">No items yet.</p>';
        }} else {{
          region.innerHTML = items.map(function (item, idx) {{
            var head = escHtml(String(item).split(' - ')[0]);
            var stat = statusOf(item);
            var safeItem = escHtml(item);
            var escapedAttr = safeItem.replace(/"/g, '&quot;');
            var domainActions = '';
            var isProduct = key.indexOf('product') >= 0 || key.indexOf('item') >= 0 || key.indexOf('menu') >= 0;
            var isBook = key.indexOf('book') >= 0 || key.indexOf('catalog') >= 0;
            var isDoctor = key.indexOf('doctor') >= 0;
            if (isProduct) {{
              domainActions = '<button class="btn-action btn-primary" data-key="' + key + '" data-idx="' + idx + '" onclick="addToCart(this.dataset.key, Number(this.dataset.idx))">🛒 Add to Cart</button>';
            }} else if (isBook) {{
              var isBorrowed = stat === 'Cancelled' || String(item).toLowerCase().indexOf('borrowed') >= 0;
              domainActions = isBorrowed 
                ? '<button class="btn-action btn-outline" data-key="' + key + '" data-idx="' + idx + '" onclick="toggleBorrow(this.dataset.key, Number(this.dataset.idx))">↩ Return</button>'
                : '<button class="btn-action btn-primary" data-key="' + key + '" data-idx="' + idx + '" onclick="toggleBorrow(this.dataset.key, Number(this.dataset.idx))">📖 Borrow</button>';
            }} else if (isDoctor) {{
              domainActions = '<button class="btn-action btn-primary" data-key="' + key + '" data-idx="' + idx + '" onclick="quickBookDoctor(this.dataset.key, Number(this.dataset.idx))">📅 Book</button>';
            }}
            return '<div class="card-item" data-card-idx="' + idx + '">'
              + '<div class="card-header"><h3>' + head + '</h3><span class="badge badge-' + stat.toLowerCase() + '">' + stat + '</span></div>'
              + '<p>' + safeItem + '</p>'
              + '<div class="card-footer">'
              + domainActions
              + '<button class="btn-action" data-view-item="' + escapedAttr + '" data-key="' + key + '" data-idx="' + idx + '" onclick="inspectItem(this.dataset.key, Number(this.dataset.idx))">Inspect</button>'
              + '<button class="btn-action" data-key="' + key + '" data-idx="' + idx + '" onclick="toggleStatus(this.dataset.key, Number(this.dataset.idx))">Status</button>'
              + '<button class="btn-action btn-danger" data-key="' + key + '" data-idx="' + idx + '" onclick="deleteItem(this.dataset.key, Number(this.dataset.idx))">✕</button>'
              + '</div></div>';
          }}).join('');
        }}
      }}
    }});
    document.querySelectorAll('[data-stat]').forEach(function (el) {{
      var key = el.getAttribute('data-stat');
      el.textContent = String((STORE.records[key] || []).length);
    }});
    updateCartUI();
    applyRole();
  }}
  function filterTable(input) {{
    var q = input.value.toLowerCase().trim();
    var parent = input.closest('div').parentElement;
    var tbody = parent.querySelector('tbody');
    if (tbody) {{
      tbody.querySelectorAll('tr:not(.empty-row)').forEach(function (tr) {{
        var text = tr.innerText.toLowerCase();
        tr.style.display = text.indexOf(q) >= 0 ? '' : 'none';
      }});
    }}
  }}
  function filterCards(input) {{
    var q = input.value.toLowerCase().trim();
    var parent = input.closest('div').parentElement;
    var grid = parent.querySelector('.cards-grid');
    if (grid) {{
      grid.querySelectorAll('.card-item').forEach(function (c) {{
        var text = c.innerText.toLowerCase();
        c.style.display = text.indexOf(q) >= 0 ? '' : 'none';
      }});
    }}
  }}
  function filterCategory(btn, cat) {{
    btn.parentElement.querySelectorAll('.chip').forEach(function (b) {{ b.classList.remove('active'); }});
    btn.classList.add('active');
    var parent = btn.closest('div').parentElement;
    var grid = parent.querySelector('.cards-grid');
    if (grid) {{
      var query = cat === 'all' ? '' : cat.toLowerCase();
      grid.querySelectorAll('.card-item').forEach(function (c) {{
        var text = c.innerText.toLowerCase();
        c.style.display = (!query || text.indexOf(query) >= 0) ? '' : 'none';
      }});
    }}
  }}
  function addToCart(key, idx) {{
    var items = STORE.records[key] || [];
    var raw = items[idx];
    if (!raw) return;
    var title = String(raw).split(' - ')[0] || raw;
    var priceMatch = String(raw).match(/\\$([0-9]+(?:\\.[0-9]{2})?)/);
    var price = priceMatch ? parseFloat(priceMatch[1]) : 49.99;
    var existing = null;
    for (var i = 0; i < STORE.cart.length; i++) {{
      if (STORE.cart[i].title === title) {{ existing = STORE.cart[i]; break; }}
    }}
    if (existing) {{
      existing.qty += 1;
    }} else {{
      STORE.cart.push({{ title: title, price: price, qty: 1, raw: raw }});
    }}
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Added to cart: ' + title + ' ($' + price.toFixed(2) + ')');
    persist();
    updateCartUI();
    renderStoreRegions();
    showToast('🛒 Added "' + title + '" to cart!');
  }}
  function removeFromCart(idx) {{
    if (STORE.cart && STORE.cart[idx]) {{
      var removed = STORE.cart.splice(idx, 1)[0];
      STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Removed from cart: ' + removed.title);
      persist();
      updateCartUI();
      renderStoreRegions();
      showToast('Removed from cart');
    }}
  }}
  function changeCartQty(idx, delta) {{
    if (!STORE.cart || !STORE.cart[idx]) return;
    STORE.cart[idx].qty += delta;
    if (STORE.cart[idx].qty <= 0) {{
      STORE.cart.splice(idx, 1);
    }}
    persist();
    updateCartUI();
    renderStoreRegions();
  }}
  function updateCartUI() {{
    var totalQty = 0;
    var totalAmount = 0;
    (STORE.cart || []).forEach(function (c) {{
      totalQty += c.qty;
      totalAmount += c.price * c.qty;
    }});
    var countEl = document.getElementById('navCartCount');
    if (countEl) countEl.textContent = String(totalQty);
    var totalEl = document.getElementById('navCartTotal');
    if (totalEl) totalEl.textContent = '$' + totalAmount.toFixed(2);
    
    var cartSummaryEl = document.getElementById('cartPricingSummary');
    if (cartSummaryEl) {{
      var tax = totalAmount * 0.08;
      var grandTotal = totalAmount + tax;
      cartSummaryEl.innerHTML = '<div class="detail-row"><span>Items Subtotal:</span><strong>$' + totalAmount.toFixed(2) + '</strong></div>'
        + '<div class="detail-row"><span>Estimated Shipping:</span><strong style="color:#10b981">FREE ($0.00)</strong></div>'
        + '<div class="detail-row"><span>Estimated Sales Tax (8%):</span><strong>$' + tax.toFixed(2) + '</strong></div>'
        + '<div class="detail-row" style="font-size:16px;font-weight:700"><span>Order Grand Total:</span><strong>$' + grandTotal.toFixed(2) + '</strong></div>';
    }}
  }}
  function advanceOrderStatus(key, idx) {{
    var list = STORE.records[key];
    if (!list || !list[idx]) return;
    var current = list[idx];
    var flow = ['Pending', 'Confirmed', 'Processing', 'In Transit', 'Out for Delivery', 'Delivered'];
    var currentStat = 'Pending';
    for (var i = 0; i < flow.length; i++) {{
      if (current.indexOf(flow[i]) >= 0) {{
        currentStat = flow[i];
        break;
      }}
    }}
    var curIdx = flow.indexOf(currentStat);
    var nextStat = curIdx >= 0 && curIdx < flow.length - 1 ? flow[curIdx + 1] : 'Delivered';
    var updated = current.replace(currentStat, nextStat);
    if (updated === current) updated += ' (' + nextStat + ')';
    STORE.records[key][idx] = updated;
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Order status advanced to ' + nextStat);
    persist();
    renderStoreRegions();
    showToast('🚀 Order status updated: ' + nextStat);
  }}
  function placeOrder(formId) {{
    var form = document.getElementById(formId);
    var name = 'Customer';
    var addr = '123 Main St';
    var payMethod = 'Cash on Delivery (COD)';
    if (form) {{
      var nameInp = form.querySelector('[name="fullname"]') || form.querySelector('[name="name"]');
      if (nameInp && nameInp.value) name = nameInp.value;
      var addrInp = form.querySelector('[name="address"]') || form.querySelector('[name="shipping_address"]');
      if (addrInp && addrInp.value) addr = addrInp.value;
      var payInp = form.querySelector('[name="payment_method"]');
      if (payInp && payInp.value) payMethod = payInp.value;
    }}
    var orderNum = 'SE-' + Math.floor(10000 + Math.random() * 90000);
    var totalAmount = 0;
    var itemCount = 0;
    (STORE.cart || []).forEach(function (c) {{
      itemCount += c.qty;
      totalAmount += c.price * c.qty;
    }});
    if (itemCount === 0) {{
      itemCount = 2;
      totalAmount = 188.99;
    }}
    var tax = totalAmount * 0.08;
    var grandTotal = totalAmount + tax;
    var orderRecord = '#' + orderNum + ' - Confirmed - $' + grandTotal.toFixed(2) + ' (' + itemCount + ' items) • ' + name + ' (' + payMethod + ')';
    if (!STORE.records['orders']) STORE.records['orders'] = [];
    STORE.records['orders'].unshift(orderRecord);
    STORE.lastOrder = {{
      id: '#' + orderNum,
      name: name,
      address: addr,
      payment: payMethod,
      total: grandTotal.toFixed(2)
    }};
    STORE.cart = [];
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Order #' + orderNum + ' placed for $' + grandTotal.toFixed(2) + ' by ' + name);
    persist();
    updateCartUI();
    renderStoreRegions();
    showToast('🎉 Order #' + orderNum + ' successfully placed!');
    
    var confEl = document.getElementById('confirmationSummary');
    if (confEl) {{
      confEl.innerHTML = '<div class="detail-row"><span>Order ID:</span><strong>#' + orderNum + '</strong></div>'
        + '<div class="detail-row"><span>Order Status:</span><strong style="color:#10b981">Confirmed & Preparing for Dispatch</strong></div>'
        + '<div class="detail-row"><span>Recipient:</span><strong>' + escHtml(name) + '</strong></div>'
        + '<div class="detail-row"><span>Payment Method:</span><strong>' + escHtml(payMethod) + '</strong></div>'
        + '<div class="detail-row"><span>Delivery Address:</span><strong>' + escHtml(addr) + '</strong></div>'
        + '<div class="detail-row"><span>Total Paid:</span><strong>$' + grandTotal.toFixed(2) + '</strong></div>';
    }}
    
    var targetScreen = null;
    document.querySelectorAll('.screen').forEach(function (s) {{
      var sname = (s.getAttribute('data-screen') || '').toLowerCase();
      if (sname.indexOf('confirm') >= 0) targetScreen = s.getAttribute('data-screen');
    }});
    if (!targetScreen) {{
      document.querySelectorAll('.screen').forEach(function (s) {{
        var sname = (s.getAttribute('data-screen') || '').toLowerCase();
        if (sname.indexOf('customer') >= 0 || sname.indexOf('order') >= 0) targetScreen = s.getAttribute('data-screen');
      }});
    }}
    if (targetScreen) showScreen(targetScreen);
    return false;
  }}
  function toggleBorrow(key, idx) {{
    var list = STORE.records[key];
    if (!list || !list[idx]) return;
    var item = list[idx];
    var isBorrowed = item.toLowerCase().indexOf('borrowed') >= 0;
    var nextStat = isBorrowed ? 'Available' : 'Borrowed';
    var updated = item.replace(/\b(Available|Borrowed)\b/i, nextStat);
    if (updated === item) updated += ' (' + nextStat + ')';
    STORE.records[key][idx] = updated;
    var bookTitle = item.split(' - ')[0] || item;
    if (!STORE.records['loans']) STORE.records['loans'] = [];
    if (!isBorrowed) {{
      var loanId = '#L-' + Math.floor(100 + Math.random() * 900);
      STORE.records['loans'].unshift(loanId + ' ' + bookTitle + ' to Member — Due in 14 days (Active)');
      STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Borrowed: ' + bookTitle);
      showToast('📖 You borrowed "' + bookTitle + '"! Due in 14 days.');
    }} else {{
      STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Returned: ' + bookTitle);
      showToast('↩ Returned "' + bookTitle + '" to catalog.');
    }}
    persist();
    renderStoreRegions();
  }}
  function quickBookDoctor(key, idx) {{
    var list = STORE.records[key];
    if (!list || !list[idx]) return;
    var doctor = list[idx].split(' - ')[0] || list[idx];
    var aptId = '#APT-' + Math.floor(100 + Math.random() * 900);
    if (!STORE.records['appointments']) STORE.records['appointments'] = [];
    STORE.records['appointments'].unshift(aptId + ' with ' + doctor + ' — Scheduled Tomorrow at 10:00 AM (Confirmed)');
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Appointment booked with ' + doctor);
    persist();
    renderStoreRegions();
    showToast('📅 Appointment ' + aptId + ' booked with ' + doctor + '!');
  }}
  function inspectItem(key, idx) {{
    var items = key === '__activity__' ? STORE.activity.slice().reverse() : (STORE.records[key] || []);
    var item = items[idx];
    if (!item) return;
    document.getElementById('modalTitle').textContent = String(item).split(' - ')[0] || 'Record Details';
    var lines = String(item).split(' • ');
    var html = '<div style="display:grid;gap:8px">';
    lines.forEach(function (line) {{
      var parts = line.split(': ');
      if (parts.length > 1) {{
        html += '<div style="display:flex;justify-content:space-between;border-bottom:1px solid var(--border);padding:6px 0"><strong>'
          + escHtml(parts[0]) + '</strong><span>' + escHtml(parts.slice(1).join(': ')) + '</span></div>';
      }} else {{
        html += '<div style="padding:6px 0">' + escHtml(line) + '</div>';
      }}
    }});
    html += '<div style="margin-top:10px;font-size:12px;color:var(--muted)">Category: ' + escHtml(key) + ' • Status: <span class="badge badge-' + statusOf(item).toLowerCase() + '">' + statusOf(item) + '</span></div></div>';
    document.getElementById('modalBody').innerHTML = html;
    document.getElementById('protoModal').classList.add('show');
  }}
  function closeModal() {{
    document.getElementById('protoModal').classList.remove('show');
  }}
  function toggleStatus(key, idx) {{
    if (key === '__activity__') return;
    var list = STORE.records[key];
    if (!list || !list[idx]) return;
    var current = list[idx];
    var statuses = ['Active', 'Pending', 'Completed', 'Cancelled'];
    var currentStat = statusOf(current);
    var nextStat = statuses[(statuses.indexOf(currentStat) + 1) % statuses.length];
    var updated = current.replace(/\b(Active|Pending|Completed|Cancelled|confirmed|preparing|processing|waiting|failed|rejected)\b/i, nextStat);
    if (updated === current) {{
      updated = current + ' (' + nextStat + ')';
    }}
    STORE.records[key][idx] = updated;
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Status changed to ' + nextStat + ' for: ' + updated.slice(0, 40));
    persist();
    renderStoreRegions();
    showToast('Status updated to ' + nextStat);
  }}
  function deleteItem(key, idx) {{
    if (key === '__activity__') return;
    var list = STORE.records[key];
    if (!list || !list[idx]) return;
    var removed = list.splice(idx, 1)[0];
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Deleted from ' + key.replace(/_/g, ' ') + ': ' + removed.slice(0, 40));
    persist();
    renderStoreRegions();
    showToast('Record deleted');
  }}
  function exportStoreData() {{
    var blob = new Blob([JSON.stringify(STORE, null, 2)], {{ type: 'application/json' }});
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = 'prototype-data.json';
    a.click();
    URL.revokeObjectURL(url);
    showToast('Prototype data exported');
  }}
  function resetStoreData() {{
    STORE.records = JSON.parse(JSON.stringify(SEED));
    STORE.activity = [];
    STORE.flowDone = {{}};
    STORE.cart = [];
    persist();
    updateCartUI();
    renderStoreRegions();
    showToast('Reset to original sample data');
  }}
  function toggleDarkMode() {{
    document.body.classList.toggle('dark-mode');
    var isDark = document.body.classList.contains('dark-mode');
    showToast(isDark ? 'Dark mode enabled' : 'Light mode enabled');
  }}
  function setRole(role) {{
    STORE.role = role;
    persist();
    document.querySelectorAll('.role-pill').forEach(function (b) {{ b.classList.toggle('active', b.dataset.role === role); }});
    applyRole();
    showToast('Viewing as ' + role);
  }}
  function applyRole() {{
    var adminScreens = document.querySelectorAll('[data-admin="1"]');
    var isAdmin = STORE.role && /admin/i.test(STORE.role);
    adminScreens.forEach(function (s) {{
      s.style.opacity = isAdmin ? '' : '.55';
    }});
    document.querySelectorAll('.role-pill').forEach(function (b) {{ b.classList.toggle('active', b.dataset.role === STORE.role); }});
  }}
  function submitStoreForm(formId) {{
    var form = document.getElementById(formId);
    if (!form.checkValidity()) {{
      form.reportValidity();
      return false;
    }}
    var fid = formId.toLowerCase();
    if (fid.indexOf('checkout') >= 0 || fid.indexOf('shipping') >= 0 || form.querySelector('[name="payment_method"]')) {{
      return placeOrder(formId);
    }}
    var values = [];
    form.querySelectorAll('input, select, textarea').forEach(function (input) {{
      if (input.value) values.push(input.name + ': ' + input.value);
    }});
    var summary = values.join(' • ') || 'New entry';
    var target = null;
    var best = 0;
    Object.keys(STORE.records).forEach(function (key) {{
      var score = 0;
      values.forEach(function (v) {{
        if (key.replace(/_/g, ' ').split(' ').some(function (w) {{ return v.toLowerCase().indexOf(w) >= 0; }})) score += 1;
      }});
      if (score > best) {{ best = score; target = key; }}
    }});
    if (!target) {{
      if (fid.indexOf('product') >= 0 && STORE.records['products']) {{
        target = 'products';
      }} else if (fid.indexOf('book') >= 0 && STORE.records['books']) {{
        target = 'books';
      }} else if (fid.indexOf('appoint') >= 0 && STORE.records['appointments']) {{
        target = 'appointments';
      }} else {{
        var keys = Object.keys(STORE.records);
        target = keys.length ? keys[0] : 'records';
      }}
    }}
    if (!STORE.records[target]) STORE.records[target] = [];
    STORE.records[target].unshift(summary);
    STORE.activity.unshift(new Date().toLocaleTimeString() + ' — Added to ' + target.replace(/_/g, ' ') + ': ' + summary);
    persist();
    renderStoreRegions();
    showToast('Saved to ' + target.replace(/_/g, ' ') + ': ' + summary);
    form.reset();
    return false;
  }}
  function runFlowStep(btn) {{
    var step = btn.closest('.flow-step');
    var target = btn.getAttribute('data-goto');
    var idx = step ? step.getAttribute('data-step') : null;
    if (idx !== null) {{
      STORE.flowDone[idx] = true;
      persist();
      step.classList.add('done');
      var mark = step.querySelector('.flow-done');
      if (mark) mark.hidden = false;
    }}
    if (target) showScreen(target);
  }}
  function showToast(msg) {{
    var t = document.getElementById('toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t._timer);
    t._timer = setTimeout(function () {{ t.classList.remove('show'); }}, 2600);
  }}
  document.addEventListener('click', function (ev) {{
    var btn = ev.target && ev.target.closest ? ev.target.closest('[data-view-item]') : null;
    if (btn) showToast('Viewing: ' + btn.getAttribute('data-view-item'));
  }});
  document.addEventListener('DOMContentLoaded', function () {{
    var start = CURRENT;
    try {{
      var h = window.location.hash || '';
      if (h.indexOf('#screen/') === 0) {{
        var name = decodeURIComponent(h.slice(8));
        var exists = false;
        document.querySelectorAll('.screen').forEach(function (s) {{
          if (s.getAttribute('data-screen') === name) exists = true;
        }});
        if (exists) start = name;
      }}
    }} catch (e) {{}}
    Object.keys(STORE.flowDone || {{}}).forEach(function (idx) {{
      var step = document.querySelector('.flow-step[data-step="' + idx + '"]');
      if (step) {{
        step.classList.add('done');
        var mark = step.querySelector('.flow-done');
        if (mark) mark.hidden = false;
      }}
    }});
    renderStoreRegions();
    showScreen(start);
  }});
</script>
</body>
</html>"""
