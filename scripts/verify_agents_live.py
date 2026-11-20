"""Live agent verification on the RUNNING stack: drives a scratch project through
Requirement Analysis + Planning and asserts real structured outputs."""

import sys
import time
import uuid

import httpx

BASE = "http://127.0.0.1:8000"


def wait_status(c, pid, H, want, timeout_s):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        w = c.get(f"/api/projects/{pid}/workflow", headers=H).json()
        if w["status"] == want:
            return w
        if w["status"] in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"workflow went {w['status']}: {w.get('last_error')}")
        time.sleep(3)
    raise TimeoutError(f"never reached {want}")


def main():
    c = httpx.Client(base_url=BASE, timeout=30)
    email = f"verify_{uuid.uuid4().hex[:8]}@example.com"
    token = c.post("/api/auth/register", json={"email": email, "name": "Verifier", "password": "secret123"}).json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    pid = c.post("/api/projects", json={"name": "VerifyApp", "description": "Build a library system where members can borrow books, librarians manage catalog and loans."}, headers=H).json()["id"]
    c.post(f"/api/projects/{pid}/requirements", json={"description": "Build a library system where members can borrow books, librarians manage catalog and loans, and admins manage users."}, headers=H)

    t0 = time.time()
    c.post(f"/api/projects/{pid}/requirements/analyze", headers=H)
    wait_status(c, pid, H, "PLANNING", 180)
    analysis = c.get(f"/api/projects/{pid}/analysis", headers=H).json()["analysis"]
    t_analyze = round(time.time() - t0, 1)
    assert len(analysis["essential_features"]) >= 3, analysis
    assert len(analysis["primary_user_flow"]) >= 2
    assert analysis["user_roles"], "no roles extracted"
    agents = [a["agent"] for a in c.get(f"/api/projects/{pid}/agents", headers=H).json()]
    assert "Requirement Analysis Agent" in agents
    print(f"ANALYSIS AGENT OK ({t_analyze}s): {analysis['project_name']} | {len(analysis['essential_features'])} features | roles={analysis['user_roles']}")

    t0 = time.time()
    c.post(f"/api/projects/{pid}/planning", headers=H)
    wait_status(c, pid, H, "PROTOTYPE_BUILDING", 180)
    plan = c.get(f"/api/projects/{pid}/planning", headers=H).json()["plan"]
    t_plan = round(time.time() - t0, 1)
    assert len(plan["prototype_scope"]["screens"]) >= 2
    assert len(plan["full_application_plan"]["phases"]) >= 5
    agents = [a["agent"] for a in c.get(f"/api/projects/{pid}/agents", headers=H).json()]
    assert "Planning Agent" in agents
    print(f"PLANNING AGENT OK ({t_plan}s): {len(plan['prototype_scope']['screens'])} screens | {len(plan['full_application_plan']['phases'])} phases")

    logs = c.get(f"/api/projects/{pid}/logs", headers=H).json()
    assert any("Requirement Analysis Agent" in (l["agent"] + l["message"]) for l in logs)
    print(f"BOTH AGENTS VERIFIED LIVE on project {pid} (logs: {len(logs)} events)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"AGENT VERIFICATION FAILED: {exc}")
        sys.exit(1)
