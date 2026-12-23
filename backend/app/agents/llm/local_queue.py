"""One expiring Ollama lease for all workers sharing this database."""
from contextlib import contextmanager
import hashlib
import hmac
import secrets
import time

from sqlalchemy.exc import SQLAlchemyError

from app.agents.llm.capacity import locked_row
from app.core.config import settings
from app.core.database import SessionLocal
from app.orchestrator.cancellation import check


def _take(ticket, owner, wait, timeout, model):
    with SessionLocal.begin() as db:
        row = locked_row(db, "ollama:queue")
        health = locked_row(db, "ollama:" + model.rsplit(":", 1)[1])
        now = time.time()
        entries = [e for e in row.requests if e["until"] > now]
        if health.blocked_until > now:
            return "skip"
        if not any(e["id"] == ticket for e in entries):
            # FIFO with at most one outstanding request per owner.
            if len(entries) >= 8 or any(e["owner"] == owner for e in entries):
                return "skip"
            entries.append(dict(id=ticket, owner=owner, until=now + wait + 1))
        first = entries[0]["id"] == ticket
        if first:
            entries[0] = dict(entries[0], until=now + timeout + 5)
        row.requests = entries
        return "run" if first else "wait"


def _finish(ticket, model, outcome):
    with SessionLocal.begin() as db:
        row = locked_row(db, "ollama:queue")
        row.requests = [e for e in row.requests if e["id"] != ticket]
        if outcome in {"offline", "online"}:
            health = locked_row(db, "ollama:" + model.rsplit(":", 1)[1])
            now = time.time()
            recent = [t for t in health.requests if t > now - 600]
            health.requests = (recent + [now])[-4:] if outcome == "offline" else []
            base = 15 if model.endswith(":1.5b") else 30
            health.blocked_until = now + min(base * 4, base * 2 ** len(recent)) if outcome == "offline" else 0


@contextmanager
def gpu_slot(owner_id, model, timeout):
    ticket = secrets.token_hex(16)
    owner = hmac.new(settings.secret_key.encode(), str(owner_id).encode(), hashlib.sha256).hexdigest()
    wait = settings.ollama_queue_seconds
    end = time.monotonic() + wait
    state = {}
    queued = False
    try:
        while True:
            check()
            action = _take(ticket, owner, wait, timeout, model)
            if action == "skip":
                yield None
                return
            queued = True
            if action == "run":
                check()
                yield state
                return
            remaining = end - time.monotonic()
            if remaining <= 0:
                yield None
                return
            time.sleep(min(.25, remaining))
    finally:
        if queued:
            try:
                _finish(ticket, model, state.get("outcome"))
            except SQLAlchemyError:
                pass  # A crash or lost connection cannot retain a lease indefinitely.
