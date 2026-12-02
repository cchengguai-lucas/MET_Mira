"""Agent D acceptance: the ten frozen delivery-loop boundary classes."""

from __future__ import annotations

import json
from hashlib import sha256

from sqlalchemy import func, select, text
from test_software_readiness import (
    VERIFY,
    _confirm_scheme,
    _ids,
    _issue,
    _stamp_done,
    _to,
)

from backend.db import session_factory
from backend.models import (
    ActivityLog,
    AgentAction,
    ApprovalRequest,
    Comment,
    DeliveryLedgerEntry,
    Issue,
    Notification,
    OutboxEvent,
    ScheduleRiskEvent,
    User,
    Watcher,
)
from backend.services.canonical import cjson

ALL_DOMAINS = ["electrical", "process", "software"]


def _me(admin) -> int:
    return admin.get("/api/auth/me").json()["user"]["id"]


def _signed(admin, *, software=False, **fields) -> tuple[str, dict[str, int], int]:
    actor = _me(admin)
    ids = _ids(admin)
    extra: dict = {}
    if software:
        extra = {
            "involves_software": True,
            "software_owner_id": actor,
            "software_jira_key": "SW-QA-1",
        }
    issue = _issue(admin, **{**extra, **fields})
    key = issue["key"]
    _to(admin, key, "方案讨论", ids=ids)
    _confirm_scheme(admin, key)
    return key, ids, actor


def _counts() -> dict[str, int]:
    with session_factory()() as db:
        return {
            model.__name__: db.scalar(select(func.count()).select_from(model))
            for model in (
                Issue,
                Comment,
                Watcher,
                ActivityLog,
                Notification,
                OutboxEvent,
                ApprovalRequest,
                AgentAction,
                DeliveryLedgerEntry,
                ScheduleRiskEvent,
            )
        }


def _ledger(admin, key="ELEC") -> list[dict]:
    body = admin.get(f"/api/projects/{key}/ledger").json()
    return body["entries"]


def _ledger_total(admin, key="ELEC") -> int:
    return admin.get(f"/api/projects/{key}/ledger/verify").json()["total"]


def _comments(admin, key: str) -> list:
    return admin.get(f"/api/issues/{key}/comments").json()["comments"]


def _state(admin, key: str) -> dict:
    body = admin.get(f"/api/issues/{key}").json()
    return {
        field: body.get(field)
        for field in (
            "lock_version",
            "status",
            "updated_at",
            "software_ready",
            "software_jira_snapshot",
            "scheme_locked",
            "scheme_confirmed_note",
            "electrical_scheme_ok",
            "process_scheme_ok",
            "software_scheme_ok",
            "verify_criteria",
        )
    }


def _relay(monkeypatch, **responses):
    from backend.services import software_jira

    class Relay:
        def __init__(self):
            self.calls = 0
            self.status = responses.get("status", "待上机验证")

        def fetch(self, key):
            self.calls += 1
            return {
                "status": self.status,
                "due_date": responses.get("due_date", "2099-11-30"),
            }

    relay = Relay()
    monkeypatch.setattr(software_jira, "client_from_settings", lambda: relay)
    return relay


# 1. Receipt preview with zero database, outbox and ledger delta.
def test_preview_is_a_pure_receipt(admin, monkeypatch):
    from backend.services import alerts, live, search, software_jira

    key, ids, actor = _signed(admin, tester_id=_me(admin), **VERIFY)
    before, ledger_before, state_before = _counts(), _ledger_total(admin), _state(admin, key)
    noise: list = []
    monkeypatch.setattr(live.hub, "publish", lambda **event: noise.append(event))
    monkeypatch.setattr(search, "clear_facet_cache", lambda: noise.append("cache"))
    monkeypatch.setattr(alerts, "mail_configured", lambda: noise.append("mail") or False)

    def explode():
        raise AssertionError("advance_status must not call the software relay")

    monkeypatch.setattr(software_jira, "client_from_settings", explode)
    route = f"/api/issues/{key}/delivery-loop/advance"
    preview = admin.post(route, json={"action": "advance_status", "dry_run": True})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["outcome"] == "preview" and body["receipt_token"]
    receipt = body["receipt"]
    assert receipt["status"] == "ready" and receipt["can_confirm"] is True
    assert receipt["gate_verdict"] == {
        "allowed": True,
        "code": "OK",
        "reason": "可执行此意图",
        "missing_items": [],
    }
    assert receipt["field_diffs"]
    assert {item["channel"] for item in receipt["planned_notifications"]} <= {"in_app", "email"}
    assert receipt["schedule_impact"]["status"] == "unavailable"
    assert _counts() == before
    assert _ledger_total(admin) == ledger_before
    assert _state(admin, key) == state_before
    assert admin.get("/api/agent/actions").json()["actions"] == []
    assert noise == []
    # The preview link token is not a confirmable receipt.
    replay = admin.post(route, json={"action": "advance_status", "dry_run": True,
                                     "receipt_token": body["receipt_token"]})
    assert replay.status_code == 422


# 2. A red receipt cannot be confirmed; the denial is audited exactly once.
def test_red_receipt_is_unconfirmable_and_audited_once(admin, monkeypatch):
    monkeypatch.setattr("backend.services.alerts.mail_configured", lambda: False)
    key, ids, actor = _signed(
        admin, software=True, tester_id=_me(admin), verify_method="上机"
    )
    _stamp_done(key)
    _to(admin, key, "研发中", "开发完成", ids=ids)
    stated = admin.patch(
        f"/api/issues/{key}", json={"software_ready": False, "verify_criteria": ""}
    )
    assert stated.status_code == 200, stated.text
    route = f"/api/issues/{key}/delivery-loop/advance"
    preview = admin.post(route, json={"action": "advance_status", "dry_run": True}).json()
    assert preview["receipt"]["status"] == "blocked"
    assert preview["receipt_token"]
    assert preview["receipt"]["gate_verdict"]["allowed"] is False
    assert "software_ready" in preview["receipt"]["gate_verdict"]["missing_items"]
    before = _counts()
    ledger_before, comments_before = _ledger_total(admin), _comments(admin, key)
    body = {
        "action": "advance_status",
        "dry_run": False,
        "receipt_token": preview["receipt_token"],
        "expected_version": preview["issue_version"],
    }
    first = admin.post(route, json=body)
    assert first.status_code == 409, first.text
    refused = first.json()
    assert refused["code"] == refused["result"]["reasons"][0]["code"]
    assert refused["result"]["outcome"] == "blocked"
    after = _counts()
    assert after["Issue"] == before["Issue"]
    assert after["Comment"] == before["Comment"] == len(comments_before)
    assert after["Notification"] == before["Notification"]
    assert after["OutboxEvent"] == before["OutboxEvent"]
    assert _ledger_total(admin) == ledger_before + 1
    denied = _ledger(admin)[0]
    assert denied["event_type"] == "gate_denied"
    assert denied["payload_json"]["receipt_digest"] == sha256(cjson(preview["receipt"])).hexdigest()
    second = admin.post(route, json=body)
    assert second.status_code == 409
    assert _counts() == after
    assert _ledger_total(admin) == ledger_before + 1


# 3. Any world change invalidates the receipt; a fresh preview recovers.
def test_stale_receipts_are_rejected_and_repreview_recovers(admin):
    key, ids, actor = _signed(admin, tester_id=_me(admin), **VERIFY)
    other, _, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    route = f"/api/issues/{key}/delivery-loop/advance"
    action = {"action": "advance_status"}
    preview = admin.post(route, json={**action, "dry_run": True}).json()
    token, version = preview["receipt_token"], preview["issue_version"]

    def confirm(**extra):
        return admin.post(
            route,
            json={
                **action,
                "dry_run": False,
                "receipt_token": token,
                "expected_version": version,
                **extra,
            },
        )

    assert confirm(expected_version=version + 1).json()["code"] == "STALE_WRITE"
    foreign = admin.post(
        f"/api/issues/{other}/delivery-loop/advance",
        json={**action, "dry_run": False, "receipt_token": token,
              "expected_version": version},
    )
    assert foreign.status_code == 409
    assert foreign.json()["code"] == "world_state_drifted"
    assert admin.patch(f"/api/issues/{key}", json={"title": "标题变了"}).status_code == 200
    assert confirm().json()["code"] == "world_state_drifted"

    fresh = admin.post(route, json={**action, "dry_run": True}).json()
    assert fresh["receipt"]["status"] == "ready"
    assert fresh["receipt_token"] != token
    applied = admin.post(
        route,
        json={
            **action,
            "dry_run": False,
            "receipt_token": fresh["receipt_token"],
            "expected_version": fresh["issue_version"],
        },
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["resulting_status_id"] == ids["研发中"]
    assert confirm().json()["code"] == "world_state_drifted"


def test_scheme_and_project_setting_changes_drift_the_receipt(admin):
    key, _, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    route = f"/api/issues/{key}/delivery-loop/advance"
    action = {"action": "advance_status"}
    preview = admin.post(route, json={**action, "dry_run": True}).json()
    unlocked = admin.patch(f"/api/issues/{key}", json={"scheme_action": "unlock"})
    assert unlocked.status_code == 200, unlocked.text
    drifted = admin.post(
        route,
        json={
            **action,
            "dry_run": False,
            "receipt_token": preview["receipt_token"],
            "expected_version": preview["issue_version"],
        },
    )
    assert drifted.status_code == 409
    assert drifted.json()["code"] == "world_state_drifted"
    # Unlock keeps the earlier votes; re-submitting locks it again without a review.
    assert admin.patch(f"/api/issues/{key}", json={"scheme_action": "submit"}).status_code == 200
    fresh = admin.post(route, json={**action, "dry_run": True}).json()
    assert fresh["receipt"]["status"] == "ready"
    settings = admin.put("/api/projects/ELEC", json={"settings": {"sla_calendar": "business"}})
    assert settings.status_code == 200, settings.text
    stale = admin.post(
        route,
        json={
            **action,
            "dry_run": False,
            "receipt_token": fresh["receipt_token"],
            "expected_version": fresh["issue_version"],
        },
    )
    assert stale.status_code == 409 and stale.json()["code"] == "world_state_drifted"


# 4. Dangerous tools and preview sandbox escapes stay isolated.
def test_apply_tools_never_run_from_preview(admin):
    from backend.services import agent_tools

    with session_factory()() as db:
        actor = db.scalar(select(User).where(User.username == "admin"))
        context = agent_tools.AgentContext(db, actor, "ELEC")
        for tool in ("apply_workflow", "apply_cascade", "create_issue", "update_issue"):
            result = agent_tools.run_tool(context, tool, {"project": "ELEC"})
            assert result["code"] == "PREVIEW_UNSUPPORTED"
            assert "pending_action_id" not in result


# 5. One tampered row breaks verification at that exact row; tail deletion is visible only outside.
def test_single_row_tamper_breaks_verify_at_that_row(admin):
    from backend.models import Project
    from backend.services.ledger import append

    with session_factory()() as db:
        project = db.scalar(select(Project).where(Project.key == "ELEC"))
        for outcome in ("confirmed", "rejected", "confirmed"):
            append(
                db,
                project,
                f"agent_{outcome}",
                {
                    "kind": "product",
                    "action": "add_comment",
                    "outcome": outcome,
                    "code": "OK",
                    "action_id": 1,
                    "receipt_digest": None,
                },
                issue_key="ELEC-1",
                actor_name="演示使用者",
            )
        db.commit()
    url = "/api/projects/ELEC/ledger/verify"
    verified = admin.get(url).json()
    assert (verified["valid"], verified["total"], verified["broken_seq"]) == (True, 3, None)
    with session_factory()() as db:
        db.execute(text("UPDATE delivery_ledger SET actor_name = '篡改' WHERE seq = 2"))
        db.commit()
    broken = admin.get(url).json()
    assert broken["valid"] is False
    assert broken["broken_seq"] == 2
    assert broken["broken_reason"] == "ENTRY_HASH_MISMATCH"
    assert broken["head_seq"] == 3
    # A tail deletion cannot be detected from local rows alone; we state this limit openly.
    with session_factory()() as db:
        db.execute(text("DELETE FROM delivery_ledger WHERE seq = 3"))
        db.commit()
    tail = admin.get(url).json()
    assert tail["valid"] is False and tail["broken_seq"] == 2
    with session_factory()() as db:
        db.execute(text("DELETE FROM delivery_ledger WHERE seq = 2"))
        db.commit()
    assert admin.get(url).json()["valid"] is True


# 6. Meta-DELIVER handoffs share the product chain.
def test_meta_handoff_entries_are_chained_and_verified(admin):
    from backend.models import Project
    from backend.services.ledger import META_PATHS, META_PREFIX, append

    with session_factory()() as db:
        project = db.scalar(select(Project).where(Project.key == "ELEC"))
        append(
            db,
            project,
            "handoff_advanced",
            {
                "kind": "product",
                "action": "advance_status",
                "outcome": "applied",
                "issue_version": 1,
                "from_status_id": 1,
                "to_status_id": 2,
            },
            issue_key="ELEC-1",
            actor_name="演示使用者",
        )
        for role in META_PATHS:
            phase, path = META_PATHS[role]
            append(
                db,
                project,
                "meta_agent_handoff",
                {
                    "kind": "build",
                    "phase": phase,
                    "role": role,
                    "path": META_PREFIX + path,
                    "commit_sha": "a" * 40,
                    "upstream_commit_sha": "b" * 40,
                    "document_sha256": "c" * 64,
                    "upstream_document_sha256": "d" * 64,
                    "test_facts": [
                        {"check": "suite", "status": "passed", "summary": "全部通过"}
                    ],
                },
            )
        db.commit()
    url = "/api/projects/ELEC/ledger/verify"
    verified = admin.get(url).json()
    assert (verified["valid"], verified["total"]) == (True, 5)
    assert [row["event_type"] for row in _ledger(admin)][:4] == ["meta_agent_handoff"] * 4
    with session_factory()() as db:
        db.execute(text("UPDATE delivery_ledger SET actor_name = 'X' WHERE seq = 5"))
        db.commit()
    tampered = admin.get(url).json()
    assert tampered["broken_seq"] == 5
    assert tampered["broken_reason"] == "ENTRY_HASH_MISMATCH"


# 7. Scheme review fails closed without an LLM; a contradictory note is stopped earlier.
def test_scheme_change_fails_closed_when_the_model_is_offline(admin):
    key, ids, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    unlocked = admin.patch(f"/api/issues/{key}", json={"scheme_action": "unlock"})
    assert unlocked.status_code == 200
    changed_note = "改为无线方案，传感器直连网关。"
    assert admin.patch(f"/api/issues/{key}", json={"scheme_note": changed_note}).status_code == 200
    submitted = admin.patch(f"/api/issues/{key}", json={"scheme_action": "submit"})
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["scheme_locked"] is True
    assert body["scheme_confirmed_note"] == changed_note
    assert body["electrical_scheme_ok"] is None
    assert body["process_scheme_ok"] is None
    reviewed = next(
        row for row in _ledger(admin) if row["event_type"] == "scheme_reviewed"
    )
    assert reviewed["payload_json"]["review_kind"] == "failed"
    assert reviewed["payload_json"]["changed"] is True
    assert reviewed["payload_json"]["affected_domains"] == ALL_DOMAINS
    serialized = json.dumps(_ledger(admin), ensure_ascii=False)
    assert changed_note not in serialized
    panel = admin.get(f"/api/issues/{key}/delivery-loop").json()
    assert panel["stages"][1]["status"] == "blocked"
    preview = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "advance_status", "dry_run": True},
    ).json()
    assert preview["receipt"]["status"] == "blocked"
    codes = {reason["code"] for reason in preview["reasons"]}
    assert {"SCHEME_ELECTRICAL_UNSIGNED", "SCHEME_PROCESS_UNSIGNED"} <= codes
    confirmed = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={
            "action": "advance_status",
            "dry_run": False,
            "receipt_token": preview["receipt_token"],
            "expected_version": preview["issue_version"],
        },
    )
    assert confirmed.status_code == 409
    assert admin.get(f"/api/issues/{key}").json()["status"]["id"] != ids["研发中"]


def test_contradictory_interface_is_blocked_before_any_review(admin, monkeypatch):
    from backend.services import scheme

    def explode(*_args):
        raise AssertionError("contradiction must be detected without the model")

    monkeypatch.setattr(scheme, "compare_notes", explode)
    ids = _ids(admin)
    issue = _issue(admin)
    _to(admin, issue["key"], "方案讨论", ids=ids)
    note = "上位机采用 Modbus TCP，现场仪表采用 Modbus RTU。"
    assert admin.patch(f"/api/issues/{issue['key']}", json={"scheme_note": note}).status_code == 200
    blocked = admin.patch(f"/api/issues/{issue['key']}", json={"scheme_action": "submit"})
    assert blocked.status_code == 409, blocked.text
    body = blocked.json()
    assert body["code"] == "scheme_conflict"
    assert body["conflicts"] and all(item["summary"] for item in body["conflicts"])
    current = admin.get(f"/api/issues/{issue['key']}").json()
    assert current["scheme_locked"] is False
    assert current["scheme_confirmed_note"] == ""
    assert _ledger_total(admin) == 0


def test_subset_annotations_are_informational_not_a_gate(admin, monkeypatch):
    from backend.services.scheme import SchemeReview

    key, ids, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    assert admin.patch(f"/api/issues/{key}", json={"scheme_action": "unlock"}).status_code == 200
    assert (
        admin.patch(f"/api/issues/{key}", json={"scheme_note": "接口电平改为 NPN。"}).status_code
        == 200
    )
    monkeypatch.setattr(
        "backend.services.scheme.compare_notes",
        lambda old, new, title: SchemeReview(
            True, "scheme", "电气接口变化", ("electrical",), ("接口电平改为 NPN",)
        ),
    )
    submitted = admin.patch(f"/api/issues/{key}", json={"scheme_action": "submit"})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["electrical_scheme_ok"] is None
    assert submitted.json()["process_scheme_ok"] is None
    reviewed = next(row for row in _ledger(admin) if row["event_type"] == "scheme_reviewed")
    assert reviewed["payload_json"]["affected_domains"] == ["electrical"]
    meta = next(
        row["meta"]
        for row in _activity(admin, key)
        if row["field"] == "scheme_review"
    )
    assert meta["affected_domains"] == ["electrical"]
    assert meta["interface_changes"] == ["接口电平改为 NPN"]
    reset = admin.patch(
        f"/api/issues/{key}",
        json={"electrical_scheme_ok": True, "process_scheme_ok": True},
    )
    assert reset.status_code == 200, reset.text
    moved = admin.patch(f"/api/issues/{key}", json={"status_id": ids["研发中"]})
    assert moved.status_code == 200, moved.text


def _activity(admin, key: str) -> list:
    return admin.get(f"/api/issues/{key}/activity").json()["activity"]


# 8. Simulation and ongoing projects never touch schedule or history.
def test_simulation_is_counterfactual_and_ongoing_skips_schedule(admin, monkeypatch):
    from backend.services import schedule_cascade

    key, ids, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    before, ledger_before, state_before = _counts(), _ledger_total(admin), _state(admin, key)
    simulated = admin.post(
        "/api/projects/ELEC/simulate-schedule",
        json={"issue_key": key, "shift_days": 3},
    )
    assert simulated.status_code == 200, simulated.text
    forecast = simulated.json()
    assert forecast["status"] != "not_applicable"
    assert forecast["due_before"] != forecast["due_after"]
    assert _counts() == before
    assert _ledger_total(admin) == ledger_before
    assert _state(admin, key) == state_before

    def explode(*_args, **_kwargs):
        raise AssertionError("ongoing projects must not read the schedule engine")

    monkeypatch.setattr(schedule_cascade, "suggest_cascade", explode)
    mode = admin.put("/api/projects/ELEC", json={"settings": {"work_mode": "ongoing"}})
    assert mode.status_code == 200, mode.text
    panel = admin.get(f"/api/issues/{key}/delivery-loop").json()
    assert panel["stages"][3]["status"] == "not_applicable"
    metrics = admin.get("/api/projects/ELEC/delivery-metrics").json()
    assert metrics["work_mode"] == "ongoing"
    assert metrics["risk_resolution"] is None
    skipped = admin.post(
        "/api/projects/ELEC/simulate-schedule",
        json={"issue_key": key, "shift_days": 3},
    ).json()
    assert skipped["status"] == "not_applicable"
    assert skipped["due_after"] is None and skipped["impacted_issues"] == []
    preview = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "advance_status", "dry_run": True},
    ).json()
    assert preview["receipt"]["schedule_impact"]["status"] == "not_applicable"
    confirmed = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={
            "action": "advance_status",
            "dry_run": False,
            "receipt_token": preview["receipt_token"],
            "expected_version": preview["issue_version"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["resulting_status_id"] == ids["研发中"]


# 9. Project scope, tester scope and ledger admin scope return hard 403s.
def test_scope_403s_do_not_leak_results(admin, make_user):
    key, _, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    outsider, _ = make_user("qa_outsider", "外部")
    outsider_advance = outsider.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "advance_status", "dry_run": True},
    )
    assert outsider_advance.status_code == 403
    assert outsider_advance.json()["code"] == "ISSUE_WRITE_FORBIDDEN"
    assert outsider_advance.json()["result"] is None
    member, member_id = make_user("qa_process", "工艺")
    assert admin.post(
        "/api/projects/ELEC/members",
        json={"user_id": member_id, "role": "process"},
    ).status_code == 200
    assert member.get("/api/projects/ELEC/ledger").status_code == 403
    assert member.get("/api/projects/ELEC/ledger/verify").json()["code"] == "LEDGER_SCOPE_FORBIDDEN"
    _to(admin, key, "研发中", "开发完成", ids=_ids(admin))
    tester_gate = member.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "advance_status", "dry_run": True},
    )
    assert tester_gate.status_code == 403
    assert tester_gate.json()["code"] == "TEST_ROLE_REQUIRED"
    assert tester_gate.json()["result"] is None
    assert admin.put(
        "/api/projects/ELEC", json={"settings": {"visibility": "members"}}
    ).status_code == 200
    hidden = outsider.get(f"/api/issues/{key}/delivery-loop")
    assert hidden.status_code == 403
    assert hidden.json()["code"] == "ISSUE_VIEW_FORBIDDEN"
    assert outsider.get("/api/projects/ELEC/delivery-metrics").json()["code"] == (
        "PROJECT_VIEW_FORBIDDEN"
    )


# 10. Software handoff: legacy wait, relay failures and no-relay paths stay closed.
def test_legacy_wait_blocks_sync_without_feeding_the_snapshot(admin, monkeypatch):
    relay = _relay(monkeypatch)
    key, ids, _ = _signed(admin, software=True, tester_id=_me(admin), **VERIFY)
    _stamp_done(key)
    _to(admin, key, "研发中", "开发完成", ids=ids)
    with session_factory()() as db:
        row = db.scalar(select(Issue).where(Issue.key == key))
        row.extra = {**(row.extra or {}), "_software_test_wait": True}
        db.commit()
    assert admin.patch(f"/api/issues/{key}", json={"verify_criteria": ""}).status_code == 200
    state_before = _state(admin, key)
    ledger_before = _ledger_total(admin)
    preview = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "sync_software_and_handoff", "dry_run": True},
    ).json()
    assert preview["preview_intent"] == "none"
    assert preview["receipt"]["status"] == "blocked"
    assert preview["reasons"][0]["code"] == "LEGACY_WAIT_ACTIVE"
    assert preview["preview"]["would_save_snapshot"] is False
    confirmed = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={
            "action": "sync_software_and_handoff",
            "dry_run": False,
            "receipt_token": preview["receipt_token"],
            "expected_version": preview["issue_version"],
        },
    )
    assert confirmed.status_code == 409
    assert confirmed.json()["code"] == "LEGACY_WAIT_ACTIVE"
    assert relay.calls >= 2
    assert _state(admin, key) == state_before
    assert _ledger_total(admin) == ledger_before + 1
    assert _ledger(admin)[0]["event_type"] == "gate_denied"


def test_unconfigured_relay_only_affects_sync(admin, monkeypatch):
    from backend.services import software_jira

    key, ids, _ = _signed(admin, tester_id=_me(admin), **VERIFY)
    software_key, software_ids, _ = _signed(
        admin, software=True, tester_id=_me(admin), **VERIFY
    )
    _stamp_done(software_key)
    _to(admin, software_key, "研发中", "开发完成", ids=software_ids)
    ledger_before = _ledger_total(admin)

    def explode():
        raise AssertionError("hardware advance must not read software settings")

    monkeypatch.setattr(software_jira, "client_from_settings", explode)
    hardware = admin.post(
        f"/api/issues/{key}/delivery-loop/advance",
        json={"action": "advance_status", "dry_run": True},
    )
    assert hardware.status_code == 200, hardware.text

    def missing():
        raise software_jira.SoftwareJiraNotConfigured()

    monkeypatch.setattr(software_jira, "client_from_settings", missing)
    blocked = admin.post(
        f"/api/issues/{software_key}/delivery-loop/advance",
        json={"action": "sync_software_and_handoff", "dry_run": True},
    )
    assert blocked.status_code == 503
    assert blocked.json()["code"] == "RELAY_NOT_CONFIGURED"
    assert blocked.json()["result"] is None
    assert _ledger_total(admin) == ledger_before


# 11. The reminder path writes one comment per round and dedupes the next round.
def test_reminder_is_single_and_deduped(admin, make_user, monkeypatch):
    ids = _ids(admin)
    process, process_id = make_user("qa_reminder", "工艺提醒")
    assert admin.post(
        "/api/projects/ELEC/members",
        json={"user_id": process_id, "role": "process"},
    ).status_code == 200
    issue = _issue(admin)
    key = issue["key"]
    _to(admin, key, "方案讨论", ids=ids)
    assert admin.patch(f"/api/issues/{key}", json={"scheme_note": "三方案"}).status_code == 200
    assert admin.patch(f"/api/issues/{key}", json={"scheme_action": "submit"}).status_code == 200
    assert admin.patch(f"/api/issues/{key}", json={"electrical_scheme_ok": True}).status_code == 200
    route = f"/api/issues/{key}/delivery-loop/advance"
    action = {"action": "remind_missing_signers"}
    preview = admin.post(route, json={**action, "dry_run": True}).json()
    assert preview["receipt"]["status"] == "ready", preview
    assert preview["receipt"]["planned_notifications"] == [
        {"recipient": "1 人", "channel": "in_app", "summary": "预计站内通知"}
    ]
    confirmed = admin.post(
        route,
        json={
            **action,
            "dry_run": False,
            "receipt_token": preview["receipt_token"],
            "expected_version": preview["issue_version"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["effects"]["notified_user_ids"] == [process_id]
    assert confirmed.json()["effects"]["status_changed"] is False
    comments = _comments(admin, key)
    assert len(comments) == 1
    assert "@qa_reminder" in comments[0]["body"]
    notifications = process.get("/api/notifications").json()["notifications"]
    reminders = [
        item for item in notifications if item["message"] == f"{key} 等待你的方案签核"
    ]
    assert len(reminders) == 1
    again = admin.post(route, json={**action, "dry_run": True}).json()
    assert again["outcome"] == "noop"
    assert again["preview_intent"] == "none"
    assert "REMINDER_DEDUPED" in {
        reason["code"] for reason in again["reasons"]
    }
    assert len(_comments(admin, key)) == 1


# 2b. A blocked no-op has no gaps; the denial still carries a concrete code.
def test_noop_denial_records_code_when_gaps_are_empty(admin):
    from types import SimpleNamespace

    from backend.services import delivery_advance, ledger

    key, _, actor_id = _signed(admin)
    with session_factory()() as db:
        issue = db.scalar(select(Issue).where(Issue.key == key))
        actor = db.get(User, actor_id)
        plan = SimpleNamespace(gaps=[], no_op="ALREADY_COMPLETE", target=None)
        effects = delivery_advance._effects()
        delivery_advance._audit(
            db,
            issue,
            actor,
            "advance_status",
            "blocked",
            plan,
            effects,
            issue.lock_version,
            issue.status_id,
            "0" * 64,
        )
        db.commit()
        denied = db.scalar(
            select(DeliveryLedgerEntry)
            .where(DeliveryLedgerEntry.project_id == issue.project_id)
            .order_by(DeliveryLedgerEntry.seq.desc())
            .limit(1)
        )
        assert denied.event_type == "gate_denied"
        assert denied.payload_json["code"] == "ALREADY_COMPLETE"
        assert denied.payload_json["receipt_digest"] == "0" * 64
        assert ledger.verify(db, issue.project)["valid"] is True
