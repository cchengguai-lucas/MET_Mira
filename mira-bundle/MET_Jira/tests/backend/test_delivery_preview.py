from __future__ import annotations

import hashlib
import json
import re

import pytest
from sqlalchemy import func, select, text

from backend.db import session_factory
from backend.models import (
    ActivityLog,
    AgentAction,
    Comment,
    Issue,
    Notification,
    OutboxEvent,
    Project,
    Status,
    User,
    Watcher,
)
from backend.services import agent_tools, alerts, live, schedule_cascade, search
from backend.services.agent import TOOL_ROUTES, classify_intent
from backend.services.canonical import cjson
from backend.services.software_jira import WAIT_KEY


def _issue(admin, project="ELEC", **fields):
    response = admin.post(
        "/api/issues",
        json={
            "project": project,
            "type": "task",
            "title": "Synthetic preview target",
            "due_date": "2099-12-31",
            **fields,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["key"]


def _offer(tool, args, username="admin", project=None):
    with session_factory()() as db:
        actor = db.scalar(select(User).where(User.username == username))
        return agent_tools.run_tool(agent_tools.AgentContext(db, actor, project), tool, args)


def _action(admin, state="pending"):
    response = admin.get(f"/api/agent/actions?state={state}")
    assert response.status_code == 200, response.text
    return response.json()["actions"][0]


def _counts():
    with session_factory()() as db:
        return tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (
                Comment,
                Watcher,
                ActivityLog,
                Notification,
                OutboxEvent,
            )
        )


def _issue_row(db, key):
    return db.scalar(select(Issue).where(Issue.key == key))


def test_comment_preview_rolls_back_and_does_not_disclose_comment(admin, make_user, monkeypatch):
    _, uid = make_user("preview_reader")
    key = _issue(admin, assignee_id=uid)
    with session_factory()() as db:
        db.get(User, uid).email = "synthetic-preview@example.invalid"
        row = _issue_row(db, key)
        version, updated_at = row.lock_version, row.updated_at
        db.commit()
    before = _counts()
    monkeypatch.setattr(alerts, "mail_configured", lambda: True)
    body = "Synthetic-private-comment @preview_reader"
    proposal = _offer("add_comment", {"key": key, "body": body})
    assert set(proposal) == {"pending_action_id", "summary", "note"}
    card = _action(admin)
    assert card["args"] == {"key": key}
    receipt = card["receipt"]
    assert receipt["status"] == "ready" and receipt["can_confirm"] is True
    assert receipt["fingerprint_version"] == "mira-world-v1"
    assert re.fullmatch(r"[0-9a-f]{64}", receipt["world_fingerprint"])
    assert [item["field"] for item in receipt["field_diffs"]] == ["comment"]
    assert {item["channel"] for item in receipt["planned_notifications"]} == {"in_app", "email"}
    for secret in (body, "example.invalid", "effect_digest", "private"):
        assert secret not in json.dumps(card)
    assert _counts() == before
    with session_factory()() as db:
        row = _issue_row(db, key)
        assert (row.lock_version, row.updated_at) == (version, updated_at)

    url = f"/api/agent/actions/{card['id']}/confirm"
    first = admin.post(url)
    again = admin.post(url, json={})
    assert first.status_code == again.status_code == 200, first.text
    assert first.json() == again.json()
    assert first.json()["result"] == {"key": key}
    assert first.json()["action"]["receipt"] == receipt
    adoption = admin.get("/api/projects/ELEC/delivery-metrics").json()["ai_adoption"]
    assert adoption["numerator"] == adoption["denominator"] == 1
    assert _counts() == tuple(a + b for a, b in zip(before, (1, 0, 1, 1, 1), strict=True))


def test_assignment_readable_diff_preview_and_drift_then_repreview(admin, make_user):
    _, target = make_user("frozen_target", "Frozen Target")
    key = _issue(admin)
    before = _counts()
    proposal = _offer("assign_issue", {"key": key, "assignee": "Frozen Target"})
    assert proposal["pending_action_id"]
    card = _action(admin)
    assert card["receipt"]["field_diffs"] == [
        {"field": "assignee_id", "label": "负责人", "old": None, "new": "Frozen Target"},
        {"field": "watchers", "label": "关注者", "old": None, "new": "新增 1 位关注者"},
    ]
    assert _counts() == before
    with session_factory()() as db:
        assert _issue_row(db, key).assignee_id is None
        db.get(User, target).display_name = "Renamed Target"
        db.commit()
    _, replacement_user = make_user("replacement", "Frozen Target")
    uri = f"/api/agent/actions/{card['id']}"
    drift = admin.post(f"{uri}/confirm")
    assert drift.status_code == 409 and drift.json()["code"] == "world_state_drifted"
    assert _action(admin)["id"] == card["id"] and _counts() == before
    previews = [admin.post(f"{uri}/repreview", json={}) for _ in range(2)]
    assert [item.status_code for item in previews] == [200, 200]
    refreshed = previews[0].json()["action"]
    assert previews[1].json()["action"]["id"] == refreshed["id"] != card["id"]
    assert refreshed["receipt"]["field_diffs"][0]["new"] == "Renamed Target"
    assert admin.post(f"/api/agent/actions/{refreshed['id']}/confirm").status_code == 200
    with session_factory()() as db:
        assert _issue_row(db, key).assignee_id == target != replacement_user


def test_blocked_transition_rolls_back_wait_flag_even_on_confirm(admin):
    key = _issue(admin, type="requirement")
    with session_factory()() as db:
        row = _issue_row(db, key)
        row.status_id = db.scalar(
            select(Status.id).where(
                Status.project_id == row.project_id,
                Status.name == "研发中",
            )
        )
        row.involves_software = True
        row.software_jira_key = "SYNTH-1"
        row.software_jira_snapshot = {"status": "开发中"}
        row.extra = {}
        project = db.get(Project, row.project_id)
        project.settings = {**project.settings, "work_mode": "ongoing"}
        db.commit()
    before = _counts()
    proposal = _offer("transition_issue", {"key": key, "status": "开发完成"})
    assert proposal["pending_action_id"]
    card = _action(admin)
    receipt = card["receipt"]
    assert receipt["status"] == "blocked" and receipt["can_confirm"] is False
    assert receipt["gate_verdict"]["code"] == "SOFTWARE_NOT_READY"
    assert receipt["planned_notifications"] == receipt["field_diffs"] == []
    assert receipt["schedule_impact"]["status"] == "not_applicable"
    with session_factory()() as db:
        assert WAIT_KEY not in _issue_row(db, key).extra
    url = f"/api/agent/actions/{card['id']}/confirm"
    result = admin.post(url)
    assert result.status_code == 409 and result.json()["code"] == "gate_blocked"
    assert _action(admin, "failed")["receipt"] == receipt
    assert admin.post(url).json()["code"] == "action_already_decided"
    with session_factory()() as db:
        row = _issue_row(db, key)
        assert WAIT_KEY not in row.extra and row.status.name == "研发中"
    assert _counts() == before


def test_transition_preview_preserves_service_behavior_and_publishes_only_on_confirm(
    admin,
    monkeypatch,
):
    key = _issue(admin, type="requirement")
    events = []
    monkeypatch.setattr(live.hub, "publish", lambda **event: events.append(event))
    proposal = _offer("transition_issue", {"key": key, "status": "方案讨论"})
    assert proposal["pending_action_id"]
    card = _action(admin)
    diff = next(x for x in card["receipt"]["field_diffs"] if x["field"] == "status_id")
    assert (diff["old"], diff["new"]) == ("待评估", "方案讨论")
    assert not events
    with session_factory()() as db:
        assert _issue_row(db, key).status.name == "待评估"
    result = admin.post(f"/api/agent/actions/{card['id']}/confirm")
    assert result.status_code == 200, result.text
    assert len(events) == 1 and events[0]["issue_key"] == key
    with session_factory()() as db:
        assert _issue_row(db, key).status.name == "方案讨论"


def test_comparable_delivery_uses_the_same_clock_and_per_issue_engine_output(admin, monkeypatch):
    plan = {"plan_start_date": "2099-01-01", "target_date": "2099-12-31"}
    assert admin.put("/api/projects/ELEC", json=plan).status_code == 200
    key = _issue(admin, planned_start_date="2099-01-01")
    baseline = admin.post("/api/projects/ELEC/schedule-baseline", json={})
    assert baseline.status_code == 200, baseline.text
    calls = []
    real_engine = schedule_cascade.suggest_cascade

    def observe(*args, **kwargs):
        result = real_engine(*args, **kwargs)
        calls.append((kwargs.get("as_of"), dict(kwargs.get("node_forecasts", {}))))
        return result

    monkeypatch.setattr(schedule_cascade, "suggest_cascade", observe)
    assert _offer("add_comment", {"key": key, "body": "example"})["pending_action_id"]
    impact = _action(admin)["receipt"]["schedule_impact"]
    assert impact == {
        "work_mode": "delivery", "status": "comparable",
        "target_before": "2099-12-31", "target_after": "2099-12-31",
        "slip_days": 0, "impacted_count": 0,
    }
    assert len(calls) == 2 and calls[0] == calls[1]
    assert calls[0][0] is not None and calls[0][1][key].isoformat() == "2099-12-31"


@pytest.mark.parametrize(
    "tool", ["apply_workflow", "apply_cascade", "create_issue", "update_issue"]
)
def test_unadmitted_writes_have_no_fallback_runner(admin, tool):
    with session_factory()() as db:
        actor = db.scalar(select(User).where(User.username == "admin"))
        stale = AgentAction(
            user_id=actor.id, tool=tool, args={}, summary="synthetic", status="pending"
        )
        db.add(stale)
        db.commit()
        stale_id = stale.id
    result = _offer(tool, {"project": "ELEC"})
    assert result["code"] == "PREVIEW_UNSUPPORTED" and "pending_action_id" not in result
    response = admin.post(f"/api/agent/actions/{stale_id}/confirm")
    assert response.status_code == 409 and response.json()["code"] == "receipt_required"
    assert admin.get("/api/agent/actions").json()["actions"] == []


def test_unwritable_target_and_unknown_fields_do_not_create_cards(admin, make_user):
    _, uid = make_user("preview_nonmember")
    key = _issue(admin)
    assert (
        _offer("add_comment", {"key": key, "body": "test"}, "preview_nonmember")["code"]
        == "FORBIDDEN"
    )
    assert (
        _offer("assign_issue", {"key": key, "assignee": None, "assignee_id": uid})["code"]
        == "INVALID_INPUT"
    )
    assert (
        _offer("transition_issue", {"key": key, "status": "方案讨论", "enforce": False})["code"]
        == "INVALID_INPUT"
    )
    assert admin.get("/api/agent/actions").json()["actions"] == []


def test_body_injection_and_ownership_and_revocation(admin, make_user):
    member, uid = make_user("preview_member")
    key = _issue(admin, assignee_id=uid)
    offered = _offer("add_comment", {"key": key, "body": "synthetic"}, "preview_member")
    url = f"/api/agent/actions/{offered['pending_action_id']}"
    for command in ("confirm", "reject", "repreview"):
        assert member.post(f"{url}/{command}", json={"actor_id": uid}).status_code == 422
        assert admin.post(f"{url}/{command}").status_code == 404
    with session_factory()() as db:
        _issue_row(db, key).assignee_id = None
        db.commit()
    assert member.get("/api/agent/actions").json()["actions"] == []
    assert member.post(f"{url}/confirm").status_code == 403


def test_rollback_session_never_publishes_nested_sse_or_invalidates_cache(admin, monkeypatch):
    from backend.services.dry_run import rollback_session
    from backend.services.outbox import enqueue

    key = _issue(admin)
    noise = []
    monkeypatch.setattr(live.hub, "publish", lambda **event: noise.append(event))
    monkeypatch.setattr(search, "clear_facet_cache", lambda: noise.append("cache"))
    before = _counts()
    with session_factory()() as source:
        original = _issue_row(source, key)
        with rollback_session(source) as sandbox:
            assert sandbox.info["delivery_preview"] is True
            issue = sandbox.get(Issue, original.id)
            assert issue is not original
            issue.title = "Never committed"
            live.queue(sandbox, project_key="ELEC", kind="test")
            enqueue(sandbox, "synthetic", {}, dedupe_key="synthetic")
        assert original.title != "Never committed"
    assert _counts() == before
    with session_factory()() as db:
        assert _issue_row(db, key).title == "Synthetic preview target"
    assert not noise


@pytest.mark.parametrize(
    "attempt", ["commit", "rollback", "close", "sql", "connection", "raw", "new_session"],
)
def test_rollback_session_refuses_transaction_escape(admin, attempt):
    from backend.services.dry_run import rollback_session
    from backend.services.issues import IssueError

    key = _issue(admin)
    with (
        session_factory()() as source,
        pytest.raises(IssueError) as error,
        rollback_session(source) as sandbox,
    ):
        row = _issue_row(sandbox, key)
        row.title = "must not persist"
        sandbox.flush()
        if attempt == "sql":
            sandbox.execute(text("COMMIT"))
        elif attempt == "connection":
            sandbox.connection().commit()
        elif attempt == "raw":
            sandbox.bind.connection.driver_connection.commit()
        elif attempt == "new_session":
            session_factory()()
        else:
            getattr(sandbox, attempt)()
    assert error.value.code == "PREVIEW_UNSAFE"
    with session_factory()() as db:
        assert _issue_row(db, key).title == "Synthetic preview target"


def test_receipt_projection_never_serializes_internal_receipt_fields(admin):
    key = _issue(admin)
    offered = _offer("add_comment", {"key": key, "body": "synthetic"})
    with session_factory()() as db:
        row = db.get(AgentAction, offered["pending_action_id"])
        receipt = {**row.result["receipt"], "relay_sample": "synthetic snapshot not for wire"}
        receipt["gate_verdict"] = {**receipt["gate_verdict"], "private": "do not serialize"}
        row.result = {**row.result, "receipt": receipt}
        db.commit()
    public = _action(admin)["receipt"]
    assert "relay_sample" not in public
    assert "private" not in public["gate_verdict"]
    response = admin.post(f"/api/agent/actions/{offered['pending_action_id']}/confirm")
    assert response.status_code == 200
    entry = admin.get("/api/projects/ELEC/ledger").json()["entries"][0]
    assert entry["payload_json"]["receipt_digest"] == hashlib.sha256(cjson(public)).hexdigest()


def test_simulation_dispatch_is_read_only_and_does_not_fall_back_on_invalid_project(admin):
    key = _issue(admin)
    with session_factory()() as db:
        project = _issue_row(db, key).project
        project.settings = {**project.settings, "work_mode": "ongoing"}
        db.commit()
    before = _counts()
    args = {"issue_key": key, "shift_days": 1}
    result = _offer("simulate_schedule", args, project="ELEC")
    assert result["status"] == "not_applicable" and result["issue_key"] == key
    assert _offer("simulate_schedule", {**args, "project": ""}, project="ELEC")["code"] == (
        "INVALID_REQUEST"
    )
    assert _offer("simulate_schedule", {**args, "project": "ABSENT"}, project="ELEC")["code"] == (
        "PROJECT_NOT_FOUND"
    )
    assert _offer("simulate_schedule", {**args, "confirm": True}, project="ELEC")["code"] == (
        "INVALID_REQUEST"
    )
    assert admin.get("/api/agent/actions").json()["actions"] == []
    assert _counts() == before


def test_simulate_schedule_is_routed_and_declared_for_pm_risk():
    assert classify_intent("模拟如果 SWJIRA-2048 延期 5 天对 DELIVER 交期的影响") == "pm_risk"
    names = {
        tool["function"]["name"]
        for tool in agent_tools.openai_tools(TOOL_ROUTES["pm_risk"])
    }
    assert "simulate_schedule" in names


def test_parallel_confirmations_apply_once(admin):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    key = _issue(admin)
    action_id = _offer("add_comment", {"key": key, "body": "synthetic"})["pending_action_id"]
    barrier = Barrier(2, timeout=5)

    def confirm():
        barrier.wait()
        return admin.post(f"/api/agent/actions/{action_id}/confirm")

    with ThreadPoolExecutor(max_workers=2) as workers:
        a, b = list(workers.map(lambda _: confirm(), range(2)))
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json()
    assert admin.get(f"/api/issues/{key}/comments").json()["comments"][0]["body"] == "synthetic"
    assert len(admin.get(f"/api/issues/{key}/comments").json()["comments"]) == 1
    entries = admin.get("/api/projects/ELEC/ledger").json()["entries"]
    assert [row["event_type"] for row in entries] == ["agent_confirmed"]


def test_only_authoritative_settlement_touches_ledger(admin):
    key = _issue(admin)
    action_id = _offer("add_comment", {"key": key, "body": "synthetic"})["pending_action_id"]
    ledger = "/api/projects/ELEC/ledger"
    assert admin.get(ledger).json()["entries"] == []
    res = admin.post(f"/api/agent/actions/{action_id}/repreview")
    assert res.status_code == 200, res.text
    assert admin.get(ledger).json()["entries"] == []
    replacement = res.json()["action"]["id"]
    path = f"/api/agent/actions/{replacement}"
    assert admin.post(f"{path}/reject").status_code == 200
    assert admin.post(f"{path}/reject").status_code == 200
    assert admin.post(f"{path}/confirm").json()["code"] == "action_already_decided"
    entries = admin.get(ledger).json()["entries"]
    assert [row["event_type"] for row in entries] == ["agent_rejected"]
