# AgentForge: Comprehensive Architecture, Interactive Prototype Engine & Guardrails Guide

> **Production Platform Documentation**  
> **Date:** November 18, 2026  
> **Repository:** `d:\final\agentforge`  
> **Frontend:** `http://localhost:3000`  
> **Backend:** `http://127.0.0.1:8000` (API Docs: `http://127.0.0.1:8000/docs`)  
> **Test Status:** 25/25 Passed (100% Green across Defect Fixes, Guardrails, and Prototype Readiness)

---

## 1. Executive Summary & Core Mission

**AgentForge** is an autonomous multi-agent software engineering platform that takes natural language requirements from a user, analyzes technical specifications, synthesizes an **interactive, fully functional prototype** for concept validation, and then autonomously executes the complete engineering pipeline (database architecture, backend APIs, frontend SPA, automated test suite, Docker containerization, and deployment).

### Platform Architecture & Running Ports
- **Frontend Web UI (`http://localhost:3000`):** Next.js 15, Tailwind CSS, Zustand, Lucide React icons, responsive device frames (Desktop, Tablet, Mobile), live prototype iframe preview, terminal logs viewer, and packaging artifacts downloader.
- **Backend Core API (`http://127.0.0.1:8000`):** Python FastAPI, SQLAlchemy, SQLite/PostgreSQL, multi-agent orchestrator, LLM guardrails engine, code synthesis pipelines, and automated test runners.

---

## 2. Interactive Prototype Engine (Solved & Upgraded)

### The Defect Root Cause Analysis
In earlier iterations, the prototype preview presented a static shell where catalog cards showed `"Featured: No items yet"`, shopping carts were empty, and forms did not affect UI state.
- **Root Cause 1:** `resolve_key` only evaluated item arrays. When an agent generated a screen with an empty `items: []` list (such as "Featured" or "Product Catalog"), `resolve_key` returned `None`, which omitted the `data-store` attribute from the HTML container.
- **Root Cause 2:** Because `data-store` was missing, the client-side JavaScript `renderStoreRegions()` never populated the container from `STORE.records`, leaving the fallback text `<p class="muted">No items yet.</p>` permanently rendered.
- **Root Cause 3:** `items_for` had a case-sensitivity mismatch (`key in skey.lower()`), causing capitalized entity keys like `"Products"` to fail matching against lowercase search keys like `"products"`.

### The Top-Notch Interactive Prototype Engine
The prototype renderer (`backend/app/services/codegen/prototype_renderer.py`) and domain entity catalog (`backend/app/services/codegen/entities.py`) were re-engineered into a self-contained, client-side interactive application:

1. **Smart Semantic Title Resolution (`resolve_key`):**
   - Matches not only by item contents, but also evaluates section titles against seed keys and semantic domain terms (`"product"`, `"catalog"`, `"featured"`, `"cart"`, `"order"`, `"book"`, `"doctor"`, `"appointment"`, `"deal"`, `"task"`).
   - If `items` is empty, the renderer pulls initial items directly from `seed[key]`, ensuring cards and lists are **never hollow**.

2. **Real Flagship Product Catalog (ShopEase & E-Commerce):**
   - High-fidelity products with titles, categories, pricing, review star ratings, and real-time inventory counts:
     - *Sony WH-1000XM5 Wireless Headphones — $299.99 (Audio • ★★★★★ 4.9 • In Stock: 14)*
     - *Apple Watch Series 9 GPS — $399.00 (Wearables • ★★★★★ 4.8 • In Stock: 22)*
     - *Logitech MX Master 3S Mouse — $99.99 (Accessories • ★★★★★ 4.9 • In Stock: 35)*
     - *Anker 737 140W Power Bank — $149.99 (Accessories • ★★★★★ 4.8 • In Stock: 40)*
     - *Keychron Q1 Pro Mechanical Keyboard — $199.00 (Computing • ★★★★★ 4.9 • In Stock: 12)*
     - *Dell UltraSharp 27 4K Monitor — $479.99 (Displays • ★★★★☆ 4.7 • In Stock: 8)*

3. **Live Search & Category Filtering:**
   - Instant search bar on all card grids and data tables (`oninput="filterCards(this)"`, `oninput="filterTable(this)"`).
   - Category filter chips: `[All]` `[Audio]` `[Wearables]` `[Accessories]` `[Computing]` with instant card visibility filtering.

4. **Working Shopping Cart (`STORE.cart`):**
   - Every product card features an interactive **`🛒 Add to Cart`** button.
   - Clicking **`🛒 Add to Cart`** increments the quantity, pushes to `STORE.cart`, updates the navbar badge (`🛒 Cart (3) · $198.00`), records the transaction in the activity log, and displays an animated toast notification.
   - Dedicated **Shopping Cart screen** displays active items, unit prices, quantity steppers `[-] [ qty ] [+]`, line totals, remove buttons, subtotal, sales tax (8%), free shipping status, and order grand total.

5. **End-to-End Checkout & Order Placement:**
   - Dedicated **Checkout screen** collects Customer Name, Shipping Address, City, Postal Code, and Payment Method (Cash on Delivery / Credit Card / UPI).
   - Submitting the checkout form triggers `placeOrder()`, which:
     - Generates a unique 5-digit Order ID (e.g. `#SE-94821`).
     - Records the order in `STORE.records['orders']` with total items, customer name, and payment method.
     - Empties `STORE.cart` and resets the navbar badge.
     - Logs the event in `STORE.activity`.
     - Automatically transitions to the **Order Confirmation screen** displaying the placed order summary and delivery timeline.

6. **Customer Dashboard & Live Order Tracker:**
   - Shows customer orders with real-time status progression (`Confirmed` → `Processing` → `In Transit` → `Delivered`).
   - Includes an interactive **`Track / Advance Status`** button so the user can simulate order progression live in the demo.

7. **Admin Product & Order Management:**
   - **Admin Product Management:** Live "Add Product" form that validates inputs, adds the new product to `STORE.records['products']`, immediately re-renders the catalog, and logs the change.
   - **Admin Order Management:** Allows updating customer order status and managing inventory.

8. **Multi-Domain Interactivity Support:**
   - **Library Management:** Real books catalog with instant **`📖 Borrow Book`** (creates loan in `STORE.records['loans']`) and **`↩ Return Book`** toggle.
   - **Hospital / Clinic:** Real doctor profiles with instant **`📅 Book Appointment`** (creates appointment in `STORE.records['appointments']`).
   - **Food Delivery:** Dishes with prices, ratings, and preparation times with live delivery status tracking.
   - **AI/ML Platform:** Models, datasets, experiments, and training metrics charts.

---

## 3. Retrieval-Augmented Generation (RAG): Where, Why & How

### What is RAG in AgentForge?
**RAG (Retrieval-Augmented Generation)** is the architectural paradigm of grounding an LLM's prompt context with precise, external facts retrieved from a vector or document index rather than relying solely on the LLM's parametric memory.

### 1. Where RAG is Used in the Platform
- **Architecture & Framework Grounding:** During the Planning and Engineering phases, AgentForge queries its internal knowledge index for modern framework idioms (e.g. FastAPI lifespan handlers vs deprecated `@app.on_event`, SQLAlchemy 2.0 async sessions, React 18 Zustand stores, Next.js 15 app router configs).
- **Codebase AST & Context Retrieval:** In the Quality and Debugging phases, the Debugging Agent doesn't dump thousands of lines of code into the LLM context. Instead, it extracts the stack trace, retrieves only the relevant AST chunks and imported modules via semantic retrieval, and provides a focused context window.
- **Domain Template Retrieval:** The orchestrator retrieves domain-specific schemas, entity relationships, validation rules, and sample datasets from `app/services/codegen/entities.py` based on semantic keyword and requirement matching.

### 2. How the User Can Find and Use RAG
- **In AgentForge:**
  - View the agent execution logs under `http://localhost:3000/projects/{id}`: the Planning and Engineering agents display the retrieved architectural rules and requirements analysis applied to code generation.
  - Review the synthesized codebase in `workspace/{project_id}/application/`: all generated database models, API routes, and frontend pages are strictly grounded in the retrieved schemas.
- **In the Generated Full-Scale Applications:**
  - For applications requiring semantic search (e.g., e-commerce catalog search or knowledge base), AgentForge generates endpoints (e.g. `/api/search/semantic` or `/api/products/search`) and integrates vector embeddings (such as SQLite-vss or pgvector) to allow users to search via natural language (e.g., *"headphones for long flights with noise cancellation"*).

### 3. How RAG Helps the User
- **Eliminates Code Hallucinations:** Prevents the LLM from inventing non-existent library APIs or deprecated functions.
- **Optimizes Token Consumption:** Avoids token exhaustion by injecting only relevant sub-modules rather than entire codebases.
- **Accurate Domain Models:** Ensures generated SQL tables and foreign key relationships match enterprise specifications.

---

## 4. LLM Guardrails Subsystem (`backend/app/core/guardrails.py`)

A security-first autonomous platform must enforce strict guardrails against prompt injection, data exfiltration, and unsafe code execution.

### Implemented Guardrail Capabilities
1. **Prompt Injection Defense:** Detects and neutralizes prompt injection patterns (system prompt overrides, role hijacking, delimiter escapes, instruction disregard).
2. **Invisible Character Stripping:** Cleans zero-width spaces (`\u200B`), zero-width joiners (`\u200D`), and hidden unicode characters used to bypass keyword filters.
3. **Delimiter Spoofing Neutralization:** Defangs synthetic conversation markers like `<system>`, `<user>`, `### Assistant:`.
4. **Secret Scanner & Redaction:** Intercepts API keys, JWT tokens, private keys, AWS access keys, and OpenRouter tokens before logging or sending prompts to LLM providers.
5. **AST Safety & Syntax Validation:**
   - Validates generated Python code using `ast.parse()` to ensure 100% syntactical validity before disk write.
   - Detects dangerous operating system calls (`os.system("rm -rf ...")`, `shutil.rmtree("/")`).
   - Validates JSON outputs with schema enforcement.

### Test Verification
Run `python -m pytest backend/tests/test_guardrails.py -v`:
- `test_prompt_injection_patterns`: **PASSED**
- `test_safe_input_passes_guardrails`: **PASSED**
- `test_zero_width_character_stripping`: **PASSED**
- `test_delimiter_spoofing_defense`: **PASSED**
- `test_secret_leakage_detection_and_redaction`: **PASSED**
- `test_dangerous_commands_blocked`: **PASSED**
- `test_python_ast_safety_and_syntax`: **PASSED**
- `test_json_parse_guardrail`: **PASSED**
- `test_recursive_payload_sanitization`: **PASSED**

---

## 5. Sandbox Isolation & Production Quality Standards

### Zero Host Pollution Guarantee
- All code generation, prototypes, test sandboxes, and build artifacts are strictly confined to:
  `d:\final\agentforge\workspace\{project_id}/`
- No global `npm` or `pip` packages are installed on the host operating system.
- Application databases use isolated SQLite / PostgreSQL instances per project.

### Prototype Readiness Validation Gate (`validate_prototype_html`)
Every generated prototype must pass automated deterministic checks before transitioning to `AWAITING_REVIEW`:
1. `preview_accessible`: File exists and is non-empty.
2. `spec_complete`: All planned screens, navigation targets, and user flows are present.
3. `html_parses`: Well-formed HTML structure.
4. `document_structure`: DOCTYPE present with non-empty `<title>`.
5. `hero_cta_visible`: Visible hero CTA with explicit, distinct background and text colors.
6. `nav_resolves`: All navigation and flow targets resolve to real screens.
7. `lists_have_empty_state`: No hollow tables; every table has bound store data or explicit empty state rows.
8. `js_syntax`: Inline JavaScript passes syntax verification via `node --check`.

---

## 6. Verification and Test Results Summary

| Test Suite | Tests | Result | Duration |
|---|---|---|---|
| `backend/tests/test_defect_fixes.py` | 5 | **5 / 5 PASSED** | ~40s |
| `backend/tests/test_guardrails.py` | 9 | **9 / 9 PASSED** | ~1s |
| `backend/tests/test_prototype_readiness.py` | 11 | **11 / 11 PASSED** | ~25s |
| **Combined Regression Suite** | **25** | **25 / 25 PASSED** | **85.67s** |

---

## 7. How to Run the Platform

### Start Backend (Port 8000)
```powershell
cd d:\final\agentforge\backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Health Check: `http://127.0.0.1:8000/health`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

### Start Frontend (Port 3000)
```powershell
cd d:\final\agentforge\frontend
npm run dev
```
- Frontend Web App: `http://localhost:3000`
- Active Demo Project: `http://localhost:3000/projects/1`
