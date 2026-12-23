"""Read one standalone prototype from stdin. Exit nonzero on a failed browser assertion."""
import json
import re
from decimal import Decimal
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def inspect(page, path, required):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("requestfailed", lambda request: errors.append("asset request failed"))
    page.on("console", lambda entry: errors.append(entry.text) if entry.type == "error" else None)
    page.goto(path.as_uri(), wait_until="networkidle")
    active = page.locator(".screen.active")
    active.first.wait_for()
    for name in required:
        buttons = page.locator(".navbar .nav-btn")
        target = next((b for b in buttons.all() if b.get_attribute("data-screen") == name), None)
        if target is None:
            raise ValueError(f"Missing navigation target: {name}")
        if not target.is_visible() and target.locator("xpath=ancestor::details").count():
            target.locator("xpath=ancestor::details").locator("summary").click()
        target.click(timeout=3000)
        if active.count() != 1 or active.get_attribute("data-screen") != name:
            raise ValueError(f"Navigation failed: {name}")
    if page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"):
        raise ValueError("Layout overflows viewport")
    if errors:
        raise ValueError("Browser errors: " + str(errors[:3])[:400])


def expected_text(value):
    # Treat a standalone expected number as a whole number token, allowing trailing zeroes.
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
        return value
    number = format(Decimal(value), "f")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    suffix = r"0*" if "." in number else r"(?:\.0+)?"
    return re.compile(r"(?<![\w.+-])" + re.escape(number) + suffix + r"(?![\w.])")


def _run_step(app, step):
    from playwright.sync_api import expect

    target = app.get_by_test_id(step["target"])
    action = step["action"]
    if action == "click":
        target.click()
    elif action == "fill":
        target.fill(step["value"])
    elif action == "select":
        target.select_option(label=step["value"])
    elif action == "upload":
        filename = step["filename"]
        media = {"csv": "text/csv", "json": "application/json", "txt": "text/plain"}
        target.set_input_files({"name": filename, "mimeType": media[filename.rsplit(".", 1)[1]],
                                "buffer": step["value"].encode("utf-8")})
    elif action == "expect":
        expect(target).to_be_visible()
        expect(target).to_contain_text(expected_text(step["value"]))
    else:
        raise ValueError(f"Unsupported action: {action}")


def run_steps(app, steps):
    for index, step in enumerate(steps, 1):
        try:
            _run_step(app, step)
        except Exception as exc:
            visible = app.locator("[data-testid]:visible").evaluate_all(
                "(nodes) => nodes.slice(0,40).map(n => n.getAttribute('data-testid'))"
            )
            raise ValueError(
                f"Step {index}: {step['action']} target={step['target']!r} "
                + (f"expected={step.get('value', '')[:100]!r}. " if step["action"] == "expect" else "") +
                f"Visible targets: {', '.join(visible)[:460]}. Browser: {str(exc)[:220]}"
            ) from None


def exercise(app, journey):

    steps = journey["steps"]
    outcome = steps[-1]
    result = app.get_by_test_id(outcome["target"])
    app.locator("body").wait_for()
    if result.count() and result.first.is_visible():
        visible = result.first.inner_text()
        expected = expected_text(outcome["value"])
        if (expected in visible if isinstance(expected, str) else expected.search(visible)):
            raise ValueError(f"{journey['name']}: outcome already visible before interaction")
    run_steps(app, steps)
    if app.locator("html").evaluate("(el) => el.scrollWidth > el.clientWidth + 2"):
        raise ValueError("Generated app overflows viewport")


def main():
    payload = json.load(sys.stdin)
    path = Path("/tmp/prototype.html")
    path.write_text(payload["html"], encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for width in (1280, 390):
            for journey in payload.get("journeys") or [None]:
                page = browser.new_page(viewport={"width": width, "height": 820})
                page.set_default_timeout(3500)
                if journey:
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.on("console", lambda entry: errors.append(entry.text) if entry.type == "error" else None)
                    if payload.get("preview_policy"):
                        url = "https://prototype.invalid/project/preview"
                        page.route(url, lambda route: route.fulfill(status=200, body=payload["html"],
                                   headers={"content-type": "text/html; charset=utf-8",
                                            "content-security-policy": payload["preview_policy"],
                                            "referrer-policy": "no-referrer"}))
                        page.goto(url)
                    else:
                        page.goto(path.as_uri())
                    if errors:
                        raise ValueError("Browser errors: " + str(errors[:3])[:400])
                    exercise(page.frame_locator("iframe[sandbox='allow-scripts']"), journey)
                    if errors:
                        raise ValueError("Browser errors: " + str(errors[:3])[:400])
                else:
                    inspect(page, path, payload["screens"])
                page.close()
        browser.close()
    print("Passed desktop and mobile checks for", ", ".join(
        j["name"] for j in payload.get("journeys", [])) or "screen navigation")


if __name__ == "__main__":
    main()
