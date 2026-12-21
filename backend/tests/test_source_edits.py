import pytest

from app.schemas.engineering import SourceEdit
from app.services.codegen.source_edits import apply_edits


def test_edit_changes_only_the_unique_source_match():
    original = {"backend/rules.py": "def limit():\n    return 1\n"}
    edits = [SourceEdit(path="backend/rules.py", before="return 1", after="return 3")]
    assert "return 3" in apply_edits(original, edits, "backend")["backend/rules.py"]
    assert "return 1" in original["backend/rules.py"]


@pytest.mark.parametrize("path", ["backend/../tests/test_app.py", "/backend/main.py", "backend/main.py:stream"])
def test_edit_cannot_escape_source_boundary(path):
    with pytest.raises(ValueError):
        apply_edits({}, [SourceEdit(path=path, before="", after="x = 1")], "backend")


def test_ambiguous_match_does_not_publish_partial_changes():
    original = {"backend/rules.py": "x = 1\ny = 1\n"}
    with pytest.raises(ValueError):
        apply_edits(original, [SourceEdit(path="backend/rules.py", before="1", after="2")], "backend")
    assert original["backend/rules.py"] == "x = 1\ny = 1\n"


def test_complete_module_can_replace_existing_file_with_empty_before():
    original = {
        "frontend/src/pages/Demo.tsx": "export function Demo() {\n  return <div>Old</div>;\n}\n"
    }
    edits = [
        SourceEdit(
            path="frontend/src/pages/Demo.tsx",
            before="",
            after="import React from 'react';\nexport default function Demo() {\n  return <div>New</div>;\n}\n",
        )
    ]
    result = apply_edits(original, edits, "frontend/src")
    assert "New" in result["frontend/src/pages/Demo.tsx"]


def test_partial_fragment_with_empty_before_cannot_clobber_existing_file():
    original = {"backend/rules.py": "def limit():\n    return 1\n"}
    with pytest.raises(ValueError):
        apply_edits(original, [SourceEdit(path="backend/rules.py", before="", after="x = 2\n")], "backend")


def test_duplicate_fastapi_route_shapes_are_rejected():
    original = {
        "backend/main.py": (
            "from fastapi import FastAPI\napp = FastAPI()\n"
            "@app.delete('/api/items/{item_id}')\ndef del_item(item_id: int):\n    return None\n"
        )
    }
    dupe_edit = SourceEdit(
        path="backend/main.py",
        before="def del_item(item_id: int):\n    return None",
        after=(
            "def del_item(item_id: int):\n    return None\n\n"
            "@app.delete('/api/items/{listing_id}')\ndef del_by_listing(listing_id: int):\n    return None"
        ),
    )
    with pytest.raises(ValueError, match="Duplicate API route"):
        apply_edits(original, [dupe_edit], "backend")


def test_duplicate_data_testid_in_layout_is_rejected():
    original = {"frontend/src/components/Layout.tsx": "export default function Layout() { return <div />; }\n"}
    bad_layout = SourceEdit(
        path="frontend/src/components/Layout.tsx",
        before="",
        after=(
            "import React from 'react';\n"
            "export default function Layout() {\n"
            '  return (<div><aside><a data-testid="login-nav-btn">L</a></aside>'
            '<header><a data-testid="login-nav-btn">L</a></header></div>);\n'
            "}\n"
        ),
    )
    with pytest.raises(ValueError, match="Duplicate data-testid"):
        apply_edits(original, [bad_layout], "frontend/src")


def test_extract_journey_seed_users():
    from app.services.codegen.database_sql import extract_journey_seed_users

    users = extract_journey_seed_users([
        {
            "name": "Login Flow",
            "session": "anonymous",
            "steps": [
                {"action": "fill", "target": "email-input", "value": "buyer@example.com"},
                {"action": "fill", "target": "password-input", "value": "pass123"},
                {"action": "select", "target": "role-select", "value": "Buyer"},
            ],
        }
    ])
    assert len(users) == 1
    assert users[0]["email"] == "buyer@example.com"
    assert users[0]["password"] == "pass123"
    assert users[0]["role"] == "Buyer"


def test_detect_shared_read_tables_ignores_auth_param_and_response_keys():
    from app.agents.testing_agent import _detect_shared_read_tables

    main_py = '''
@app.get("/api/doctors")
def list_doctors(db=None, user_id: int = Depends(require_auth)):
    items = db.query(Doctor).all()
    return [{"id": i.id, "user_id": i.user_id} for i in items]

@app.put("/api/doctors/{item_id}")
def update_doctor(item_id: int, db=None, user_id: int = Depends(require_auth)):
    item = db.query(Doctor).filter_by(id=item_id, owner_id=user_id).first()
    return item

@app.delete("/api/doctors/{item_id}")
def delete_doctor(item_id: int, db=None, user_id: int = Depends(require_auth)):
    item = db.query(Doctor).filter_by(id=item_id, owner_id=user_id).first()
    return item

@app.get("/api/messages")
def list_messages(db=None, user_id: int = Depends(require_auth)):
    return db.query(Message).all()

@app.put("/api/messages/{item_id}")
def update_message(item_id: int, db=None, user_id: int = Depends(require_auth)):
    return db.query(Message).filter_by(id=item_id, owner_id=user_id).first()

@app.delete("/api/messages/{item_id}")
def delete_message(item_id: int, db=None, user_id: int = Depends(require_auth)):
    return db.query(Message).filter_by(id=item_id, owner_id=user_id).first()
'''
    entities = [{"name": "Doctor", "table": "doctors"}, {"name": "Message", "table": "messages"}]
    assert _detect_shared_read_tables(main_py, entities) == {"doctors"}


def test_seed_db_resolves_lowercase_plural_table_names(tmp_path, monkeypatch):
    import importlib, sys
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.backend_app import generate_security_py

    entities = [
        {"name": "User", "table": "users", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Doctor", "table": "doctors", "fields": [("user_id", "integer"), ("specialty", "string"), ("bio", "text")]},
    ]
    seed_records = [
        {"entity": "users", "records": [{"email": "smith@clinic.com", "full_name": "Dr. John Smith", "role": "Doctor"}]},
        {"entity": "doctors", "records": [{"user_id": 1, "specialty": "Cardiology", "bio": "Heart specialist"}]},
    ]
    files = generate_database_files(entities, "Clinic", seed_records=seed_records)
    assert "INSERT INTO doctors" in files["database/seed.sql"]
    assert "model_map" in files["backend/database.py"]
    bdir = tmp_path / "backend"
    bdir.mkdir()
    (bdir / "models.py").write_text(files["backend/models.py"], encoding="utf-8")
    (bdir / "database.py").write_text(files["backend/database.py"], encoding="utf-8")
    (bdir / "security.py").write_text(generate_security_py("Clinic"), encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    monkeypatch.setenv("AGENTFORGE_SANDBOX_SEED", "1")
    sys.path.insert(0, str(bdir))
    for mod in ("models", "database", "security"):
        sys.modules.pop(mod, None)
    try:
        db_mod = importlib.import_module("database")
        models_mod = importlib.import_module("models")
        db_mod.init_db()
        s = db_mod.SessionLocal()
        try:
            assert s.query(models_mod.User).filter_by(email="smith@clinic.com").count() == 1
            assert s.query(models_mod.Doctor).filter_by(specialty="Cardiology").count() == 1
        finally:
            s.close()
    finally:
        sys.path.remove(str(bdir))
        for mod in ("models", "database", "security"):
            sys.modules.pop(mod, None)
