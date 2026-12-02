"""I4: the declared gate matrix, diffed against both write paths.

Every row starts from an issue where every other condition is satisfied, breaks
exactly one declared field, and asserts the direct PATCH gate and the previewed
advance gate agree on the returned field set.  A declared difference would show
up here as a red test, not as a prose claim.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from test_software_readiness import (
    VERIFY,
    _confirm_scheme,
    _ids,
    _issue,
    _through_dev,
    _to,
)

from backend.db import session_factory
from backend.models import Issue

VERIFY_ORDER = [
    "tester_id",
    "verify_method",
    "verify_criteria",
    "software_owner_id",
    "software_ready",
]


def _me(admin) -> int:
    return admin.get("/api/auth/me").json()["user"]["id"]


def _set(key: str, **columns) -> None:
    with session_factory()() as db:
        row = db.scalar(select(Issue).where(Issue.key == key))
        for name, value in columns.items():
            setattr(row, name, value)
        db.commit()


def _software(admin, *, dev: bool) -> tuple[str, dict[str, int]]:
    actor = _me(admin)
    ids = _ids(admin)
    issue = _issue(
        admin,
        involves_software=True,
        software_owner_id=actor,
        software_jira_key="SW-GATE-1",
        tester_id=actor,
        **VERIFY,
    )
    key = issue["key"]
    _to(admin, key, "方案讨论", ids=ids)
    _confirm_scheme(admin, key)
    if dev:
        _to(admin, key, "研发中", ids=ids)
        _through_dev(admin, key, ids)
        assert admin.get(f"/api/issues/{key}").json()["status"]["name"] == "开发完成"
        assert admin.patch(f"/api/issues/{key}", json={"software_ready": True}).status_code == 200
    return key, ids


def _hardware(admin, *, dev: bool) -> tuple[str, dict[str, int]]:
    ids = _ids(admin)
    issue = _issue(admin, tester_id=_me(admin), **VERIFY)
    key = issue["key"]
    _to(admin, key, "方案讨论", ids=ids)
    _confirm_scheme(admin, key)
    if dev:
        _to(admin, key, "研发中", ids=ids)
        _through_dev(admin, key, ids)
        assert admin.get(f"/api/issues/{key}").json()["status"]["name"] == "开发完成"
    return key, ids


def _break(admin, key: str, field: str) -> None:
    if field == "scheme_note":
        _set(key, scheme_note="")
    elif field == "scheme_locked":
        unlocked = admin.patch(f"/api/issues/{key}", json={"scheme_action": "unlock"})
        assert unlocked.status_code == 200
    elif field in {"electrical_scheme_ok", "process_scheme_ok", "software_scheme_ok"}:
        _set(key, **{field: None})
    elif field == "software_jira_key":
        _set(key, software_jira_key="")
    elif field == "software_owner_id":
        cleared = admin.patch(f"/api/issues/{key}", json={"software_owner_id": None})
        assert cleared.status_code == 200
    elif field == "tester_id":
        assert admin.patch(f"/api/issues/{key}", json={"tester_id": None}).status_code == 200
    elif field in {"verify_method", "verify_criteria"}:
        assert admin.patch(f"/api/issues/{key}", json={field: ""}).status_code == 200
    elif field == "software_ready":
        assert admin.patch(f"/api/issues/{key}", json={"software_ready": None}).status_code == 200
    else:  # pragma: no cover - a typo in the matrix, not a product state
        raise AssertionError(field)


CASES = [
    # (state, field, patch fields, advance code, advance missing fields)
    ("scheme", "scheme_note", ["scheme_note"], "SCHEME_NOTE_REQUIRED", ["scheme_note"]),
    ("scheme", "scheme_locked", ["scheme_locked"], "SCHEME_UNLOCKED", []),
    ("scheme", "electrical_scheme_ok", ["electrical_scheme_ok"],
     "SCHEME_ELECTRICAL_UNSIGNED", ["electrical_scheme_ok"]),
    ("scheme", "process_scheme_ok", ["process_scheme_ok"],
     "SCHEME_PROCESS_UNSIGNED", ["process_scheme_ok"]),
    ("scheme_soft", "software_jira_key", ["software_jira_key"],
     "SOFTWARE_LINK_REQUIRED", ["software_jira_key"]),
    ("scheme_soft", "software_owner_id", ["software_owner_id"],
     "SCHEME_SOFTWARE_OWNER_REQUIRED", ["software_owner_id"]),
    ("scheme_soft", "software_scheme_ok", ["software_scheme_ok"],
     "SCHEME_SOFTWARE_UNSIGNED", ["software_scheme_ok"]),
    ("test", "tester_id", ["tester_id"], "TEST_FIELDS_REQUIRED", ["tester_id"]),
    ("test", "verify_method", ["verify_method"], "TEST_FIELDS_REQUIRED", ["verify_method"]),
    ("test", "verify_criteria", ["verify_criteria"], "TEST_FIELDS_REQUIRED", ["verify_criteria"]),
    ("test", "software_owner_id", ["software_owner_id"],
     "TEST_FIELDS_REQUIRED", ["software_owner_id"]),
    ("test", "software_ready", ["software_ready"],
     "SOFTWARE_READY_REQUIRED", ["software_ready"]),
]


@pytest.mark.parametrize(
    ("state", "field", "patch_fields", "advance_code", "advance_fields"),
    CASES,
    ids=[case[1] for case in CASES],
)
def test_declared_gate_matrix_is_the_same_on_both_paths(
    admin, state, field, patch_fields, advance_code, advance_fields
):
    if state == "scheme":
        key, ids = _hardware(admin, dev=False)
        target = ids["研发中"]
    elif state == "scheme_soft":
        key, ids = _software(admin, dev=False)
        target = ids["研发中"]
    else:
        key, ids = _software(admin, dev=True)
        target = ids["测试中"]
    _break(admin, key, field)
    direct = admin.patch(f"/api/issues/{key}", json={"status_id": target})
    assert direct.status_code == 409, direct.text
    assert direct.json()["code"] == "transition_gate"
    assert direct.json()["fields"] == patch_fields
    route = f"/api/issues/{key}/delivery-loop/advance"
    action = "advance_status"
    preview = admin.post(route, json={"action": action, "dry_run": True})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["outcome"] == "preview"
    reasons = body["reasons"]
    assert body["receipt"]["status"] == "blocked"
    assert body["receipt"]["gate_verdict"]["missing_items"] == advance_fields
    assert reasons[0]["code"] == advance_code, reasons
    confirm = admin.post(
        route,
        json={
            "action": action,
            "dry_run": False,
            "receipt_token": body["receipt_token"],
            "expected_version": body["issue_version"],
        },
    )
    assert confirm.status_code == 409, confirm.text
    assert confirm.json()["code"] == advance_code
    current = admin.get(f"/api/issues/{key}").json()
    assert current["status"]["id"] != target
