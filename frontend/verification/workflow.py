"""Exercise the production UI against disposable FastAPI storage and explicit test inference."""
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from contextlib import ExitStack
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

frontend = Path(__file__).resolve().parents[1]

def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()

def ready(url, proc):
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError("Verification server exited")
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(.3)
    raise RuntimeError("Verification server did not become ready")

with ExitStack() as stack:
    scratch = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    api_port, ui_port = port(), port()
    ui = f"http://127.0.0.1:{ui_port}"
    api = f"http://127.0.0.1:{api_port}"
    env = dict(os.environ, APP_ENV="test", LLM_FREE_ONLY="false", OPENCODE_ENABLED="false", LLM_PROVIDER="mock", LLM_PRIMARY_PROVIDER="mock",
               LLM_FALLBACK_PROVIDER="", WORKER_MODE="thread", REDIS_URL="fakeredis://",
               DATABASE_URL="sqlite:///" + (scratch/"check.db").as_posix(), RAG_DIR=str(scratch/"rag"),
               WORKSPACE_DIR=str(scratch/"work"), CORS_ORIGINS=ui, SECRET_KEY=secrets.token_hex(32))
    for cmd, cwd, url in [
        ([sys.executable, "-B", "-m", "uvicorn", "app.main:app", "--port", str(api_port)], Path(os.getenv("FRONTEND_TEST_BACKEND", frontend.parent/"backend")), api+"/ready"),
        ([shutil.which("node"), "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", str(ui_port)], frontend, ui),
    ]:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stack.callback(stop, proc)
        ready(url, proc)
    pw = stack.enter_context(sync_playwright())
    browser = pw.chromium.launch(channel=os.getenv("FRONTEND_TEST_BROWSER"), args=["--no-proxy-server", f"--host-resolver-rules=MAP localhost:8000 127.0.0.1:{api_port}"])
    stack.callback(browser.close)
    page = browser.new_page()
    errors = []
    console_errors = []
    failed_resources = set()
    failed_requests = set()
    page.on("requestfailed", lambda req: failed_requests.add((req.resource_type, urlsplit(req.url).path, req.failure)))
    page.on("response", lambda response: failed_resources.add((response.status, urlsplit(response.url).path)) if response.status >= 400 else None)
    page.on("console", lambda m: console_errors.append(m.text.split("?")[0][:160]) if m.type=="error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(30000)
    page.set_default_navigation_timeout(60000)
    def go(path):
        print("Visiting",path,flush=True)
        page.goto(ui+path,wait_until="commit")
    def click(name):
        print("Checking",name,flush=True)
        page.get_by_role("button",name=name,exact=True).click()
    go("/")
    page.wait_for_function("document.querySelector('.mission-art') && getComputedStyle(document.querySelector('.mission-art')).backgroundImage.includes('stack.svg')", timeout=120000)
    expect(page.get_by_role("heading",name="Inside the workflow")).to_be_visible()
    for width in (320,390,768,1024,1440):
        page.set_viewport_size({"width":width,"height":850})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width,page.evaluate("Array.from(document.querySelectorAll('*')).filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,7).map(e=>[e.tagName,e.className,e.getBoundingClientRect().right])"))
    if os.environ.get("FRONTEND_CAPTURE"):
        page.screenshot(path=str(frontend/"verification"/"landing.png"))
        page.screenshot(path=str(frontend/"verification"/"landing-tour.png"), full_page=True)
    print("Landing height at 1440px:", page.evaluate("document.documentElement.scrollHeight"), flush=True)
    expect(page.locator(".mission-hero .mission-art")).to_have_count(1)
    expect(page.get_by_text("Workflow study · 1 / 3", exact=True)).to_be_visible()
    expect(page.get_by_role("heading",name="Requirement analysis")).to_be_visible()
    click("Next workflow stage")
    expect(page.get_by_role("heading",name="Prototype review",exact=True)).to_be_visible()
    click("Next workflow stage")
    expect(page.get_by_role("heading",name="Application engineering")).to_be_visible()
    click("Previous workflow stage")
    for domain, action, outcome in [
        ("Field operations", "Assign inspection", "Assigned to · Alex Chen"),
        ("Forecasting", "Calculate forecast", "Estimated orders · 108"),
        ("Creative tools", "Route revision", "Sent to · Sound desk"),
    ]:
        click(domain)
        click(action)
        expect(page.locator(".sample-result")).to_have_text(outcome)
    page.get_by_text("Can I change the prototype?", exact=True).click()
    expect(page.locator(".tour-faq details[open] p")).to_be_visible()
    for path in ("/login", "/register"):
        go(path)
        for width in (320, 768, 1440):
            page.set_viewport_size({"width":width,"height":850})
            expect(page.locator(".entry-panel form")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        click("Show password")
        expect(page.locator("#account-password")).to_have_attribute("type","text")
        click("Hide password")
        if os.environ.get("FRONTEND_CAPTURE"):
            page.screenshot(path=str(frontend/"verification"/(path[1:]+".png")))
    go("/register")
    inputs=page.locator("form input")
    inputs.nth(0).fill("Review Tester")
    inputs.nth(1).fill("review@example.org")
    inputs.nth(2).fill("Test-reviews-12345")
    page.locator("button[type=submit]").click()
    page.wait_for_url("**/dashboard")
    print("Authenticated in browser",flush=True)
    for path in ("/projects","/templates","/downloads","/settings","/projects/new"):
        go(path)
        expect(page.locator("h1").first).to_be_visible()
        for width in (320, 768, 1440):
            page.set_viewport_size({"width":width,"height":850})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path,width)
        if os.environ.get("FRONTEND_CAPTURE") and path=="/templates":
            page.locator(".ws-cover img").evaluate_all("(images) => Promise.all(images.map(image => { image.loading = 'eager'; return image.decode(); }))")
            page.screenshot(path=str(frontend/"verification"/"workspace-templates.png"))
    go("/templates")
    page.get_by_role("link",name="Use prompt starter").nth(1).click()
    expect(page.get_by_label("Project Name")).to_have_value("PredictX ML Valuation Studio")
    field = page.get_by_role("search").get_by_label("Search projects")
    page.keyboard.press("Control+k")
    expect(field).to_be_focused()
    field.fill("Library")
    field.press("Enter")
    expect(page.get_by_label("Search all projects")).to_have_value("Library")
    go("/projects/new")
    for field in [page.get_by_label("Project Name"), page.locator("textarea")]:
        field.focus()
        expect(field).to_have_css("background-color","rgb(21, 24, 39)")
        expect(field).to_have_css("color","rgb(245, 246, 255)")
    click("Local tracker")
    click("Check this brief")
    expect(page.get_by_text("Local build available.", exact=False)).to_be_visible()
    page.locator("textarea").fill("Build a catalog and process card payments")
    click("Check this brief")
    expect(page.get_by_text("This brief requires AI-assisted generation.", exact=False)).to_be_visible()
    page.get_by_label("Project Name").fill("x" * 201)
    page.locator("textarea").fill("Track library book arrivals, inventory and member loans.")
    page.get_by_role("button",name=re.compile("Analyze Requirements")).click()
    expect(page.get_by_role("alert").filter(has_text="200 characters")).to_be_visible()
    page.get_by_label("Project Name").fill("Library intake")
    page.locator("textarea").fill("Track library book arrivals, inventory and member loans.")
    page.get_by_role("button",name=re.compile("Analyze Requirements")).click()
    page.wait_for_url(re.compile(r"/projects/\d+$"))
    pid=page.url.split("/")[-1]
    token=page.evaluate("localStorage.getItem('agentforge_token')")
    headers={"Authorization":"Bearer "+token}
    project_api=api+"/api/projects/"+pid
    def wait_state(expected):
        for _ in range(180):
            state=httpx.get(project_api+"/workflow",headers=headers).json()
            if state["status"]=="FAILED":
                raise RuntimeError(state["last_error"])
            if state["status"]==expected and not state.get("active_job"):
                return
            time.sleep(1)
        raise RuntimeError("Timed out waiting for "+expected)
    wait_state("PLANNING")
    go("/projects/"+pid)
    with page.expect_download() as report:
        page.get_by_role("link",name="Download project handoff").click()
    assert "Library intake" in Path(report.value.path()).read_text(encoding="utf-8")
    expect(page.get_by_role("button", name="Requirements", exact=True)).to_have_attribute("aria-pressed", "true")
    click("Requirements")
    page.get_by_role("button",name=re.compile("Proceed to Planning")).click()
    wait_state("PROTOTYPE_BUILDING")
    expect(page.get_by_role("button", name="Planning", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("button", name="Resume Workflow")).to_have_count(0)
    click("Planning")
    click("Full Application Plan")
    click("Prototype Plan")
    page.get_by_role("button",name=re.compile("Generate Prototype")).click()
    wait_state("AWAITING_REVIEW")
    go("/projects/"+pid)
    expect(page.get_by_title("Prototype preview",exact=True)).to_be_visible()
    frame=page.frame_locator('iframe[title="Prototype preview"]')
    expect(frame.locator(".screen.active")).to_be_visible()
    nav=frame.locator(".navbar .nav-btn:visible")
    nav.nth(1).click()
    assert frame.locator(".screen.active").get_attribute("data-screen")==nav.nth(1).get_attribute("data-screen")
    for label in ("Mobile preview width","Tablet preview width","Desktop preview width","Refresh prototype preview"):
        click(label)
    page.get_by_label("Revision request").fill("Include a screen showing returned books.")
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/prototype/feedback") and r.request.method=="POST") as sent:
        click("Request Changes")
    assert sent.value.status==202
    wait_state("AWAITING_REVIEW")
    go("/projects/"+pid)
    select=page.get_by_label("Select prototype version")
    select.select_option("1")
    expect(page.get_by_role("button",name=re.compile("^Approve Prototype"))).to_be_disabled()
    select.select_option("2")
    if os.environ.get("FRONTEND_CAPTURE"):
        page.locator(".review-studio").screenshot(path=str(frontend/"verification"/"prototype-review.png"))
    click("Approve Prototype v2")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    click("Approve Prototype v2")
    click("Approve This Version")
    wait_state("APPROVED")
    expect(page.get_by_role("button",name="Start Autonomous Engineering")).to_be_enabled()
    click("Start Autonomous Engineering")
    wait_state("COMPLETED")
    go("/projects/"+pid)
    for label in ("Engineering","Agents","Memory","Tests","Debugging","Review","Security","Documentation","Deployment","Artifacts","Logs","Result"):
        click(label)
    with page.expect_download() as report:
        click("Download evidence JSON")
    import json
    evidence = json.loads(Path(report.value.path()).read_text(encoding="utf8"))
    assert evidence["status"] == "COMPLETED"
    assert evidence["approved_prototype"] == 2
    assert any(row["provider"] == "mock" for row in evidence["agent_history"])
    assert "full" in evidence["latest_engineering"]["packages"]
    download=page.locator('a[href*="/download?"]').first
    with page.expect_download() as event:
        download.click()
    assert event.value.suggested_filename.endswith(".zip")
    with page.expect_popup() as popup:
        page.get_by_label("Open application preview in a new tab").click()
    popup.value.wait_for_load_state("domcontentloaded")
    popup.value.on("pageerror", lambda exc: errors.append(str(exc)[:200]))
    sandbox = popup.value.frame_locator('iframe[title="Isolated application"]')
    expect(popup.value.get_by_role("status")).to_contain_text("Live sandbox", timeout=45000)
    expect(sandbox.get_by_role("link", name="Register")).to_be_visible(timeout=15000)
    assert "token=" not in popup.value.url
    sandbox.get_by_role("link", name="Register").click()
    fields = sandbox.locator("form input")
    fields.nth(0).fill("Demo Librarian")
    fields.nth(1).fill("librarian@example.org")
    fields.nth(2).fill("Example-demo-1234")
    sandbox.get_by_role("button", name="Create Account").click()
    try:
        expect(sandbox.locator("aside")).to_be_visible(timeout=20000)
    except AssertionError:
        print("Generated page:", sandbox.locator("body").inner_text()[:400], flush=True)
        raise
    assert sandbox.locator("body").evaluate("() => localStorage.getItem('agentforge_token')") is None
    assert sandbox.locator("body").evaluate("() => !!localStorage.getItem('app_token')")
    assert sandbox.locator("body").evaluate("() => Array.from(document.querySelectorAll('link[rel=stylesheet]')).some(link => Boolean(link.sheet))")
    # Exercise data changes across real generated API calls inside this session.
    sandbox.locator("aside nav a").nth(1).click()
    sandbox.get_by_role("button", name=re.compile("^Add ")).first.click()
    form = sandbox.locator("label input, label textarea")
    assert form.count() > 0
    for n in range(form.count()):
        field = form.nth(n)
        kind = field.get_attribute("type")
        field.fill("12" if kind == "number" else "2026-01-15" if kind == "date" else "Library demo")
    sandbox.get_by_role("button", name="Save", exact=True).click()
    expect(sandbox.locator("tbody tr").first).to_be_visible(timeout=15000)
    sandbox.locator("aside nav a").first.click()
    sandbox.locator("aside nav a").nth(1).click()
    expect(sandbox.locator("tbody")).to_contain_text("Library demo")
    print("Isolated generated app registration, login, create and reread passed", flush=True)
    popup.value.close()
    for width in (320,390,768,1024,1440):
        page.set_viewport_size({"width":width,"height":850})
        click("Prototype")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width,page.evaluate("Array.from(document.querySelectorAll('*')).filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,7).map(e=>[e.tagName,e.className,e.getBoundingClientRect().right])"))
    go("/projects")
    search = page.get_by_placeholder("Search all projects…")
    search.fill("missing project")
    expect(page.get_by_text("No matching projects",exact=True)).to_be_visible()
    search.fill("Library")
    expect(page.get_by_role("link",name="Library intake",exact=True)).to_be_visible()
    go("/downloads")
    expect(page.get_by_text("Library intake", exact=True).first).to_be_visible()
    expect(page.get_by_role("link", name="Download ZIP").first).to_be_visible()
    go("/dashboard")
    expect(page.get_by_role("link",name="Library intake").first).to_be_visible()
    if os.environ.get("FRONTEND_CAPTURE"):
        page.screenshot(path=str(frontend/"verification"/"workspace-overview.png"))
    go("/settings")
    page.get_by_role("main").get_by_role("button",name="Logout").click()
    page.wait_for_url("**/login")
    page.locator("input[type=email]").fill("review@example.org")
    page.locator("input[type=password]").fill("Test-reviews-12345")
    page.locator("button[type=submit]").click()
    page.wait_for_url("**/dashboard")
    page.set_viewport_size({"width":390,"height":830})
    click("Open navigation")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button",name="Open navigation")).to_be_visible()
    assert not [(status,path) for status,path in failed_resources if status == 404 and path.rsplit("/",1)[-1] in {"analysis","plan","prototype"}], failed_resources
    assert not errors, errors
    print("Browser console error categories:", sorted(set(console_errors)), flush=True)
    print("Network interruptions:", sorted(failed_requests), flush=True)
    print("HTTP errors by path:", sorted(failed_resources), flush=True)
    print("Passed landing, responsive widths, registration, workspace routes, intake, planning, versioned feedback, approval, engineering, evidence tabs and ZIP download.")
