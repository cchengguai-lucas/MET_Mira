from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import select, text


def _append(db, outcome="confirmed"):
    from backend.models import Project
    from backend.services.ledger import append

    project = db.scalars(select(Project).where(Project.key == "ELEC")).one()
    return append(
        db, project, f"agent_{outcome}",
        {"kind": "product", "action": "add_comment", "outcome": outcome,
         "code": "OK", "action_id": 1, "receipt_digest": None},
        issue_key="ELEC-1", actor_name="演示使用者",
    )


def test_ledger_hash_is_independent_of_database_json_text():
    from backend.services.canonical import cjson

    assert cjson({"🚀": [True, None, -4], "a": "电\n/\t\"\\"}) == (
        '{"a":"电\\u000a/\\u0009\\\"\\\\","🚀":[true,null,-4]}'.encode()
    )
    with pytest.raises(ValueError):
        cjson({"number": 2.4})


def test_ledger_rolls_back_and_reports_first_modified_row(admin):
    from backend.db import session_factory

    url = "/api/projects/ELEC/ledger"
    assert admin.get(f"{url}/verify").json()["total"] == 0
    with session_factory()() as db:
        _append(db)
    assert admin.get(f"{url}/verify").json()["total"] == 0
    with session_factory()() as db:
        _append(db)
        _append(db, "rejected")
        db.commit()
    verified = admin.get(f"{url}/verify").json()
    assert (verified["valid"], verified["total"], verified["broken_seq"]) == (True, 2, None)
    with session_factory()() as db:
        db.execute(text("UPDATE delivery_ledger SET actor_name = 'changed' WHERE seq = 1"))
        db.commit()
    verified = admin.get(f"{url}/verify").json()
    assert (verified["valid"], verified["broken_seq"], verified["broken_reason"]) == (
        False, 1, "ENTRY_HASH_MISMATCH",
    )


def test_ledger_preview_rejected_before_write(admin):
    from backend.db import session_factory

    with session_factory()() as db:
        db.info["delivery_preview"] = True
        with pytest.raises(RuntimeError):
            _append(db)
        db.commit()
    assert admin.get("/api/projects/ELEC/ledger/verify").json()["total"] == 0


def test_ledger_cursor_preserves_head_and_cannot_be_transferred(admin, make_user):
    from backend.db import session_factory

    viewer, _ = make_user("ledger-guest")
    url = "/api/projects/ELEC/ledger"
    with session_factory()() as db:
        _append(db)
        _append(db, "rejected")
        db.commit()
    response = admin.get(url, params={"limit": 1})
    assert response.headers["cache-control"] == "private, no-store"
    first = response.json()
    assert [entry["seq"] for entry in first["entries"]] == [2]
    assert first["snapshot"]["head_hash"] == first["entries"][0]["entry_hash"]
    with session_factory()() as db:
        _append(db)
        db.commit()
    page = admin.get(url, params={"cursor": first["next_cursor"]}).json()
    assert [entry["seq"] for entry in page["entries"]] == [1]
    assert page["snapshot"] == first["snapshot"]
    assert viewer.get(url, params={"cursor": first["next_cursor"]}).status_code == 403


def test_ledger_digest_covers_exact_genesis_bytes():
    from backend.services.ledger import entry_hash

    row = {
        "seq": 1, "project_id": 7, "project_created_at": "2026-12-02T06:00:00.000000Z",
        "project_key": "DEMO", "issue_key": None, "event_type": "agent_confirmed",
        "actor_name": None,
        "payload_json": {"kind": "product", "action": "create_issue", "outcome": "confirmed",
                         "code": "OK", "action_id": 8, "receipt_digest": None},
        "created_at": "2026-12-02T06:01:00.000000Z",
    }
    expected = hashlib.sha256(bytes(32) + b'mira.ledger/v1\0' + (
        b'{"actor_name":null,"created_at":"2026-12-02T06:01:00.000000Z",'
        b'"event_type":"agent_confirmed","issue_key":null,"payload_json":'
        b'{"action":"create_issue","action_id":8,"code":"OK","kind":"product",'
        b'"outcome":"confirmed","receipt_digest":null},'
        b'"project_created_at":"2026-12-02T06:00:00.000000Z","project_id":7,'
        b'"project_key":"DEMO","seq":1}'
    )).hexdigest()
    assert entry_hash("0" * 64, row) == expected
