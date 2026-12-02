from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select

from ..db import utcnow
from ..models import ActivityLog, ApprovalRequest, Comment, Issue, ProjectMember, User
from . import (
    alerts,
    approvals,
    ledger,
    live,
    notify_prefs,
    permissions,
    profiles,
    scheme,
    software_jira,
    workflow,
)
from . import delivery_loop as panel
from .canonical import cjson, utc_text
from .concurrency import lock_versioned
from .delivery_tokens import seal, unseal
from .issues import IssueError, log, notify, open_subtasks, update_issue

SYNC = "sync_software_and_handoff"
REMIND = "remind_missing_signers"
TOKEN_PURPOSE = "delivery-advance/v1"


class AdvanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["remind_missing_signers", "sync_software_and_handoff", "advance_status"]
    dry_run: bool
    expected_version: int | None = Field(default=None, gt=0, le=9_007_199_254_740_991)
    receipt_token: str | None = Field(default=None, min_length=1, max_length=2048)

    @field_validator("expected_version", "receipt_token")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("Omit this field instead of passing null")
        return value

    @model_validator(mode="after")
    def validate_intent(self):
        if self.dry_run and self.receipt_token is not None:
            raise ValueError("A receipt may only be used to confirm")
        return self


@dataclass
class Plan:
    target: int | None = None
    gaps: list[dict] = field(default_factory=list)
    no_op: str | None = None
    snapshot: dict | None = None
    ready: bool = False
    recipients: list[User] = field(default_factory=list)
    reminder_round: str | None = None
    roles: list[str] = field(default_factory=list)
    move: bool = False
    email_ids: list[int] = field(default_factory=list)
    cancelled_approvals: list[int] = field(default_factory=list)
    test_result: bool | None = None
    clear_wait: bool = False

    @property
    def intent(self):
        if self.no_op or (self.gaps and not (self.snapshot or self.ready)):
            return "none"
        return "sync_only" if self.gaps else "full"


def _digest(value):
    return hashlib.sha256(cjson(value)).hexdigest()


def _raise(problem, status):
    raise IssueError(problem["message"], status, problem["code"], fields=problem["fields"])


def _visible_roles(db, issue, actor):
    roles = permissions.project_roles(db, issue.project_id, actor)
    if not actor.enabled:
        raise IssueError("账号不可用", 401, "UNAUTHENTICATED")
    if not permissions.can_view_project(actor, issue.project, roles):
        raise IssueError("仅项目成员可以查看此项目", 403, "PROJECT_VIEW_FORBIDDEN")
    if not permissions.can_view_issue(actor, issue, issue.project, roles):
        raise IssueError("没有权限查看问题", 403, "ISSUE_VIEW_FORBIDDEN")
    return roles


def _authorization(db, issue, actor, action, states):
    _, _, start, dev, complete, test = states
    roles = _visible_roles(db, issue, actor)
    target = dev if issue.status == start else test if issue.status == complete else None
    problem = panel.denied(db, issue, actor, action, target)
    if problem:
        _raise(problem, 403)
    return roles


def _get_snapshot(key):
    try:
        payload = software_jira.client_from_settings().fetch(key)
    except software_jira.SoftwareJiraNotConfigured as error:
        raise IssueError("未配置软件 Jira Relay", 503, "RELAY_NOT_CONFIGURED") from error
    except software_jira.SoftwareJiraError as error:
        if isinstance(error.__cause__, software_jira.httpx.RequestError):
            raise IssueError("暂时无法访问软件 Jira Relay", 503, "RELAY_UNAVAILABLE") from error
        raise IssueError("软件 Jira Relay 响应无效", 502, "RELAY_UPSTREAM_ERROR") from error
    if (
        not isinstance(payload, dict)
        or payload.get("error")
        or any(
            payload.get(k) is not None and not isinstance(payload[k], str)
            for k in ("assignee", "tester", "status", "due_date", "dueDate")
        )
    ):
        raise IssueError("软件 Jira Relay 响应无效", 502, "RELAY_UPSTREAM_ERROR")
    snapshot = software_jira.parse_software_jira(payload)
    if not snapshot["status"] or any(
        len(snapshot[k] or "") > 200 for k in ("status", "assignee", "tester")
    ):
        raise IssueError("软件 Jira Relay 响应无效", 502, "RELAY_UPSTREAM_ERROR")
    snapshot["fetched_at"] = utc_text(utcnow())
    return snapshot


def _snapshot_values(snapshot):
    return {key: (snapshot or {}).get(key) for key in ("assignee", "tester", "status", "due_date")}


def _eligible(db, issue, actor, ids):
    ids = set(ids) - {None, actor.id}
    if not ids:
        return []
    members = set(
        db.scalars(
            select(ProjectMember.user_id).where(
                ProjectMember.project_id == issue.project_id,
                ProjectMember.user_id.in_(ids),
            )
        )
    ) | {issue.project.lead_id}
    users = db.scalars(
        select(User).where(User.id.in_(ids & members), User.enabled.is_(True)).order_by(User.id)
    )
    return [
        user
        for user in users
        if permissions.can_view_issue(
            user,
            issue,
            issue.project,
            permissions.project_roles(db, issue.project_id, user),
        )
    ]


def _reminder(db, issue, actor, states, now):
    _, flow, start, dev, _, _ = states
    plan = Plan()
    if not scheme.applies(issue):
        plan.gaps = [panel.reason("NOT_APPLICABLE")]
    elif issue.status not in flow or not panel.edge(issue, start, dev):
        plan.gaps = [panel.reason("FLOW_UNSUPPORTED")]
    elif issue.status != start:
        plan.gaps = [panel.reason("NO_SUPPORTED_TRANSITION")]
    elif not scheme.submitted(issue) or not issue.scheme_locked:
        plan.gaps = [
            gap
            for gap in panel.scheme_gaps(issue)
            if gap["code"]
            in (
                "SCHEME_NOTE_REQUIRED",
                "SCHEME_NOT_SUBMITTED",
                "SCHEME_UNLOCKED",
            )
        ]
    if plan.gaps:
        return plan
    plan.roles = [
        k if k != "software" else "software_owner_id"
        for k, v in panel.VOTES.items()
        if getattr(issue, v) is not True and (k != "software" or issue.involves_software is True)
    ]
    if not plan.roles:
        plan.no_op = "ALREADY_COMPLETE"
        return plan
    candidates = list(
        db.scalars(
            select(ProjectMember.user_id).where(
                ProjectMember.project_id == issue.project_id,
                ProjectMember.role.in_(plan.roles),
            )
        )
    )
    if "software_owner_id" in plan.roles:
        candidates.append(issue.software_owner_id)
    eligible = [u for u in _eligible(db, issue, actor, candidates) if notify_prefs.wants_in_app(u)]
    if not eligible:
        plan.gaps = [panel.reason("NO_ELIGIBLE_SIGNERS")]
        return plan
    locked = db.scalar(
        select(ActivityLog.id)
        .where(
            ActivityLog.issue_id == issue.id,
            ActivityLog.action == "updated",
            ActivityLog.field == "scheme_locked",
            ActivityLog.new_value == "是",
        )
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(1)
    )
    plan.reminder_round = str(locked) if locked else _digest(issue.scheme_confirmed_note or "")
    sent = set()
    for row in db.scalars(
        select(ActivityLog).where(
            ActivityLog.issue_id == issue.id,
            ActivityLog.action == "delivery_handoff",
        )
    ):
        meta = row.meta or {}
        if meta.get("action") != REMIND or meta.get("outcome") != "applied":
            continue
        same_round = (
            meta.get("reminder_round") == plan.reminder_round
            and meta.get("reminder_roles") == plan.roles
        )
        if same_round or utc_text(row.created_at) >= utc_text(now - timedelta(hours=24)):
            sent.update(meta.get("recipient_ids") or [])
    plan.recipients = [user for user in eligible if user.id not in sent]
    if not plan.recipients:
        plan.no_op = "REMINDER_DEDUPED"
    return plan


def _probe(db, issue, actor, action, states, snapshot, now):
    if action == REMIND:
        return _reminder(db, issue, actor, states, now)
    statuses, flow, start, dev, complete, test = states
    rows = panel.state_rows(db, issue)
    sync = action == SYNC
    plan = Plan()
    if issue.status not in flow:
        plan.gaps = [panel.reason("FLOW_UNSUPPORTED")]
        return plan
    if sync and issue.involves_software is not True:
        plan.gaps = [panel.reason("NOT_APPLICABLE")]
        return plan
    if panel.crossed_test(issue, rows, states) and panel.edge(issue, complete, test):
        plan.no_op = "ALREADY_COMPLETE"
        return plan
    if not sync and dev and issue.status == dev:
        plan.no_op = "ALREADY_COMPLETE"
        return plan
    if not sync and start and issue.status == start and scheme.applies(issue):
        if not panel.edge(issue, start, dev):
            plan.gaps = [panel.reason("FLOW_UNSUPPORTED")]
            return plan
        target = dev
        plan.gaps = panel.scheme_gaps(issue) + panel.target_gaps(issue, target, statuses)
    elif issue.status in (complete, dev) and (sync or issue.status == complete):
        if not panel.edge(issue, complete, test) or (
            issue.status == dev and not panel.edge(issue, dev, complete)
        ):
            plan.gaps = [panel.reason("FLOW_UNSUPPORTED")]
            return plan
        target = test
        stored = issue.software_jira_snapshot
        ready = issue.software_ready
        if snapshot is not None:
            if _snapshot_values(snapshot) != _snapshot_values(stored) or (stored or {}).get(
                "error"
            ):
                plan.snapshot = snapshot
            profile = profiles.profile_of(issue.project)
            plan.ready = (
                ready is not True
                and software_jira.snapshot_is_complete(snapshot)
                and profiles.form_has_field(profile, "software_ready", issue.type)
            )
        plan.gaps = panel.handoff_gaps(
            issue, target, statuses, snapshot or stored, ready=ready or plan.ready
        )
        if issue.status == dev:
            plan.gaps.append(panel.reason("DEVELOPMENT_NOT_COMPLETE"))
    else:
        plan.gaps = [panel.reason("NO_SUPPORTED_TRANSITION")]
        return plan
    plan.target = target.id
    if issue.status != dev and not workflow.can_transition(issue.project, issue, target, statuses):
        plan.gaps.insert(0, panel.reason("FLOW_UNSUPPORTED"))
    if (
        target == dev
        and issue.involves_software is True
        and approvals._software_jira_key_required(issue, None)
    ):
        plan.gaps.append(panel.reason("SOFTWARE_LINK_REQUIRED", ["software_jira_key"]))
    if issue.type == "subtask" and target.category == "doing" and issue.parent_id:
        parent = db.get(Issue, issue.parent_id)
        if parent.status.category == "todo" and target in workflow.allowed_targets(
            issue.project,
            parent.type,
            parent.status,
            statuses,
        ):
            plan.gaps.append(panel.reason("PARENT_TRANSITION_REQUIRED"))
    if workflow.is_completed(target) and open_subtasks(db, issue.id):
        plan.gaps.append(panel.reason("OPEN_SUBTASKS"))
    if plan.gaps and sync and (issue.extra or {}).get("_software_test_wait"):
        plan.gaps.insert(0, panel.reason("LEGACY_WAIT_ACTIVE"))
        plan.snapshot, plan.ready = None, False
    plan.move = not plan.gaps
    ids = {issue.assignee_id} if plan.ready else set()
    if plan.move and target == test:
        ids.add(issue.tester_id)
    plan.recipients = _eligible(db, issue, actor, ids)
    return plan


def _plan_effects(db, issue, actor, states, plan):
    if plan.recipients and alerts.mail_configured():
        plan.email_ids = [
            u.id for u in plan.recipients if u.email and notify_prefs.wants_email(u, issue, actor)
        ]
    if plan.move:
        target = next(status for status in states[0] if status.id == plan.target)
        plan.test_result = workflow.test_result_after_move(
            issue.project, issue.status, target, issue.test_passed
        )
        plan.clear_wait = bool((issue.extra or {}).get(software_jira.WAIT_KEY)) and (
            issue.involves_software is not True or target.name != "研发中"
        )
        plan.cancelled_approvals = list(db.scalars(
            select(ApprovalRequest.id)
            .where(ApprovalRequest.issue_id == issue.id, ApprovalRequest.status == "pending")
            .order_by(ApprovalRequest.id)
        ))


def _fingerprint(db, issue, actor, roles, action, states, plan, snapshot):
    project = issue.project
    settings = json.dumps(
        project.settings or {}, sort_keys=True, ensure_ascii=True, allow_nan=False
    )
    effect = {
        "target": plan.target,
        "intent": plan.intent,
        "move": plan.move,
        "ready": plan.ready,
        "snapshot": _snapshot_values(plan.snapshot),
        "gaps": plan.gaps,
        "noop": plan.no_op,
        "recipients": [[u.id, u.email, notify_prefs.of(u)] for u in plan.recipients],
        "emails": plan.email_ids,
        "cancelled_approvals": plan.cancelled_approvals,
        "test_result": [issue.test_passed, plan.test_result] if plan.move else None,
        "clear_wait": plan.clear_wait,
        "reminder_round": plan.reminder_round,
        "roles": plan.roles,
    }
    baseline = None
    if not permissions.is_ongoing(project):
        from .delivery_sim import visible_open_issues
        from .schedule_cascade import suggest_cascade

        visible = visible_open_issues(db, project, actor, roles)
        try:
            visible_plan = suggest_cascade(db, project, issue_rows=visible)
        except (ValueError, TypeError, OverflowError, RecursionError) as error:
            raise IssueError("暂时无法计算交接排期", 503, "DELIVERY_UNAVAILABLE") from error
        baseline = [
            visible_plan["analysis_token"],
            visible_plan["today"],
            visible_plan["target_date"],
        ]
    world = {
        "version": "mira-world-v1",
        "actor": actor.id,
        "roles": sorted(roles),
        "admin": actor.is_admin,
        "project": [
            project.id,
            project.key,
            utc_text(project.created_at),
            project.archived,
            settings,
        ],
        "issue": [
            issue.id,
            issue.key,
            issue.lock_version,
            issue.status_id,
            issue.software_jira_key,
            issue.software_jira_snapshot,
            issue.software_ready,
            issue.involves_software,
            bool((issue.extra or {}).get("_software_test_wait")),
        ],
        "flow": [[s.id, s.name, s.category] for s in states[1]],
        "schedule": baseline,
        "action": action,
        "relay": _snapshot_values(snapshot),
        "effects": _digest(effect),
    }
    return _digest(world), world["effects"]


def _receipt(issue, plan, fingerprint, now):
    ready = plan.intent != "none"
    problem = plan.gaps[0] if plan.gaps else panel.reason(plan.no_op or "OK")
    diffs = []
    if plan.move:
        diffs.append(
            {"field": "status_id", "label": "状态", "old": issue.status_id, "new": plan.target}
        )
    if plan.ready:
        diffs.append(
            {
                "field": "software_ready",
                "label": "软件已就绪",
                "old": issue.software_ready,
                "new": True,
            }
        )
    if plan.snapshot:
        diffs.append(
            {
                "field": "software_jira_snapshot",
                "label": "软件 Jira 快照",
                "old": (issue.software_jira_snapshot or {}).get("status"),
                "new": plan.snapshot["status"],
            }
        )
    if plan.move and plan.test_result != issue.test_passed:
        diffs.append({"field": "test_passed", "label": "测试结果",
                      "old": issue.test_passed, "new": plan.test_result})
    if plan.clear_wait:
        diffs.append(
            {"field": "software_waiting", "label": "旧待测标记", "old": True, "new": False}
        )
    if plan.cancelled_approvals:
        diffs.append({"field": "pending_approvals", "label": "待审批数量",
                      "old": len(plan.cancelled_approvals), "new": 0})
    count = sum(notify_prefs.wants_in_app(user) for user in plan.recipients)
    notifications = [
        {"recipient": f"{size} 人", "channel": channel, "summary": summary}
        for channel, size, summary in (
            ("email", len(plan.email_ids), "预计进入邮件队列"),
            ("in_app", count, "预计站内通知"),
        ) if ready and size
    ]
    mode = permissions.work_mode(issue.project)
    return {
        "simulated_at": utc_text(now),
        "fingerprint_version": "mira-world-v1",
        "world_fingerprint": fingerprint,
        "status": "ready" if ready else "blocked",
        "can_confirm": ready,
        "field_diffs": sorted(diffs, key=lambda d: d["field"]) if ready else [],
        "gate_verdict": {
            "allowed": ready,
            "code": "OK" if ready else problem["code"],
            "reason": "可执行此意图" if ready else problem["message"],
            "missing_items": []
            if ready
            else sorted({x for gap in plan.gaps for x in gap["fields"]}),
        },
        "planned_notifications": notifications,
        "schedule_impact": {
            "work_mode": mode,
            "status": "not_applicable" if mode == "ongoing" else "unavailable",
            "target_before": None,
            "target_after": None,
            "slip_days": None,
            "impacted_count": None,
        },
    }


def _effects():
    return {
        "snapshot_saved": False,
        "software_ready_changed": False,
        "status_changed": False,
        "comment_id": None,
        "notified_user_ids": [],
        "outbox_enqueued": False,
    }


def _result(
    db,
    issue,
    actor,
    roles,
    body,
    plan,
    source,
    outcome,
    effects,
    *,
    receipt=None,
    token=None,
    snapshot=None,
):
    preview = {
        "relay_status": snapshot.get("status") if snapshot else None,
        "would_save_snapshot": plan.snapshot is not None,
        "would_set_software_ready": plan.ready,
        "would_transition": plan.move,
        "reminder_recipient_count": len(plan.recipients) if body.action == REMIND else 0,
    }
    return {
        "action": body.action,
        "dry_run": body.dry_run,
        "issue_version": issue.lock_version,
        "outcome": outcome,
        "blocked": bool(plan.gaps),
        "reasons": [panel.reason(plan.no_op)] if plan.no_op else plan.gaps,
        "from_status_id": source,
        "target_status_id": plan.target,
        "resulting_status_id": issue.status_id,
        "effects": effects,
        "preview": preview if body.dry_run else None,
        "receipt": receipt,
        "preview_intent": plan.intent if body.dry_run else None,
        "receipt_token": token,
        "delivery_loop": panel.project_loop(db, issue, actor, roles),
    }


def _write(db, issue, actor, action, plan, effects):
    if plan.snapshot:
        issue.software_jira_snapshot = plan.snapshot
        effects["snapshot_saved"] = True
    if plan.ready:
        log(db, issue, actor, "updated", field="software_ready", old=issue.software_ready, new=True)
        issue.software_ready = True
        effects["software_ready_changed"] = True
    if plan.move:
        try:
            changed = update_issue(
                db, issue, actor, {"status_id": plan.target}, sync_jira=False, directed_handoff=True
            )
        except IssueError as error:
            raise IssueError("业务状态已改变，请重新预检", 409, "world_state_drifted") from error
        if "status_id" not in changed or issue.status_id != plan.target:
            raise IssueError("业务状态已改变，请重新预检", 409, "world_state_drifted")
        effects["status_changed"] = True
    elif plan.snapshot or plan.ready:
        issue.lock_version += 1
        issue.updated_at = utcnow()
        fields = ["software_jira_snapshot"] if plan.snapshot else []
        if plan.ready:
            fields.append("software_ready")
        live.queue(
            db,
            project_key=issue.project.key,
            kind="issue",
            issue_key=issue.key,
            actor_id=actor.id,
            fields=fields,
        )
    if action == REMIND:
        mentions = [user.id for user in plan.recipients]
        handles = " ".join(f"@{user.username}" for user in plan.recipients)
        text = f"{issue.key} 缺签：{'、'.join(plan.roles)}。{handles} 请查看方案并确认。"
        comment = Comment(issue_id=issue.id, author_id=actor.id, body=text, mentions=mentions)
        db.add(comment)
        db.flush()
        effects["comment_id"] = comment.id
        live.queue(
            db,
            project_key=issue.project.key,
            kind="comment",
            issue_key=issue.key,
            actor_id=actor.id,
        )
    if plan.recipients:
        message = (
            f"{issue.key} 等待你的方案签核"
            if action == REMIND
            else f"{issue.key} 已进入测试"
            if plan.move
            else f"{issue.key} 软件已准备好"
        )
        kind = (
            "scheme_review_requested"
            if action == REMIND
            else "to_test"
            if plan.move
            else "software_ready"
        )
        effects["outbox_enqueued"] = notify(
            db, [u.id for u in plan.recipients], actor, issue, kind, message
        )
        effects["notified_user_ids"] = [
            user.id for user in plan.recipients if notify_prefs.wants_in_app(user)
        ]


def _audit(db, issue, actor, action, outcome, plan, effects, version, source, receipt_digest):
    meta = {
        "action": action,
        "outcome": outcome,
        "blocker_codes": [g["code"] for g in plan.gaps],
        "issue_version_before": version,
        "from_status_id": source,
        "to_status_id": issue.status_id,
        "comment_id": effects["comment_id"],
        "recipient_ids": effects["notified_user_ids"],
    }
    if action == REMIND and outcome == "applied":
        meta.update(reminder_round=plan.reminder_round, reminder_roles=plan.roles)
    if outcome in ("blocked", "partial"):
        signature = [action, version, plan.target, sorted(meta["blocker_codes"])]
        denial = _digest(signature)
        recorded = any(
            (previous or {}).get("denial_digest") == denial
            for previous in db.scalars(
                select(ActivityLog.meta).where(
                    ActivityLog.issue_id == issue.id, ActivityLog.action == "delivery_handoff"
                )
            )
        )
        if not recorded:
            meta["denial_digest"] = denial
            ledger.append(
                db,
                issue.project,
                "gate_denied",
                {
                    "kind": "product",
                    "action": action,
                    "outcome": "denied",
                    "action_id": None,
                    "code": meta["blocker_codes"][0]
                    if meta["blocker_codes"]
                    else (plan.no_op or "NO_OP"),
                    "receipt_digest": receipt_digest,
                },
                issue_key=issue.key,
                actor_name=actor.display_name,
            )
        elif outcome == "blocked":
            return
    log(db, issue, actor, "delivery_handoff", meta=meta)
    payload = {
        "kind": "product",
        "action": action,
        "outcome": outcome,
        "issue_version": issue.lock_version,
    }
    if effects["snapshot_saved"] or effects["software_ready_changed"]:
        ledger.append(
            db,
            issue.project,
            "software_snapshot_synced",
            {
                **payload,
                "snapshot_digest": _digest(_snapshot_values(issue.software_jira_snapshot)),
                "ready": issue.software_ready,
            },
            issue_key=issue.key,
            actor_name=actor.display_name,
        )
    if effects["status_changed"] or (action == REMIND and effects["notified_user_ids"]):
        ledger.append(
            db,
            issue.project,
            "handoff_advanced",
            {
                **payload,
                "from_status_id": source if effects["status_changed"] else None,
                "to_status_id": issue.status_id if effects["status_changed"] else None,
            },
            issue_key=issue.key,
            actor_name=actor.display_name,
        )


def advance(db, issue, actor, body):
    action, now = body.action, utcnow()
    states = panel.anchors(db, issue)
    roles = _authorization(db, issue, actor, action, states)
    source, version = issue.status_id, issue.lock_version
    token = body.receipt_token
    if token is None and body.expected_version is not None and body.expected_version != version:
        raise IssueError("单据状态已变化，请刷新后重新预检", 409, "STALE_WRITE")
    binding = {"protocol": 1, "actor": actor.id, "issue": issue.key, "action": action, "v": version}
    claims = None
    if not body.dry_run:
        if token is None:
            raise IssueError("请先取得预检回执", 409, "receipt_required")
        try:
            claims = unseal(TOKEN_PURPOSE, token)
        except ValueError:
            raise IssueError("回执无效或世界状态已变化", 409, "world_state_drifted") from None
        if body.expected_version is not None and body.expected_version != claims.get("v"):
            raise IssueError("单据版本与预检回执不一致", 409, "STALE_WRITE")
        if (
            any(claims.get(k) != v for k, v in binding.items())
            or not ledger.is_hash(claims.get("receipt_digest"))
            or type(claims.get("iat")) is not int
            or type(claims.get("exp")) is not int
            or not claims["iat"] <= int(now.timestamp()) < claims["exp"] == claims["iat"] + 300
        ):
            raise IssueError("回执无效或世界状态已变化", 409, "world_state_drifted")
    _, flow, _, dev, complete, test = states
    jira_key = (issue.software_jira_key or "").strip()
    saved_at = (issue.software_jira_snapshot or {}).get("fetched_at")
    snapshot = None
    if (
        action == SYNC
        and jira_key
        and issue.involves_software is True
        and issue.status in flow
        and issue.status in (dev, complete)
        and panel.edge(issue, complete, test)
        and (issue.status != dev or panel.edge(issue, dev, complete))
    ):
        snapshot = _get_snapshot(jira_key)
    if not body.dry_run:
        issue_id, actor_id = issue.id, actor.id
        ledger.lock_project_write(db, issue.project_id)
        db.expire_all()
        issue = lock_versioned(db, Issue, issue_id)
        actor = db.get(User, actor_id)
        if actor is None or not actor.enabled:
            raise IssueError("账号不可用", 401, "UNAUTHENTICATED")
        states = panel.anchors(db, issue)
        roles = _authorization(db, issue, actor, action, states)
        if (
            issue.lock_version != version
            or (issue.software_jira_key or "").strip() != jira_key
            or (issue.software_jira_snapshot or {}).get("fetched_at") != saved_at
        ):
            raise IssueError("单据状态已变化，请刷新后重试", 409, "STALE_WRITE")
    plan = _probe(db, issue, actor, action, states, snapshot, now)
    _plan_effects(db, issue, actor, states, plan)
    fingerprint, effect = _fingerprint(db, issue, actor, roles, action, states, plan, snapshot)
    preflight_claims = {**binding, "world": fingerprint, "effect": effect, "intent": plan.intent}
    effects = _effects()
    if body.dry_run:
        receipt = _receipt(issue, plan, fingerprint, now)
        issued = int(now.timestamp())
        token = (
            None
            if plan.no_op
            else seal(
                TOKEN_PURPOSE,
                {
                    **preflight_claims,
                    "iat": issued,
                    "exp": issued + 300,
                    "receipt_digest": _digest(receipt),
                },
            )
        )
        result = _result(
            db,
            issue,
            actor,
            roles,
            body,
            plan,
            source,
            "noop" if plan.no_op else "preview",
            effects,
            receipt=receipt,
            token=token,
            snapshot=snapshot,
        )
        return result, 200
    if (
        any(claims.get(k) != v for k, v in preflight_claims.items())
        or int(utcnow().timestamp()) >= claims["exp"]
    ):
        raise IssueError("业务状态已变化，请重新预检", 409, "world_state_drifted")
    outcome = (
        "blocked"
        if plan.intent == "none"
        else "partial"
        if plan.intent == "sync_only"
        else "applied"
    )
    if outcome != "blocked":
        _write(db, issue, actor, action, plan, effects)
        if (
            effects["outbox_enqueued"] != bool(plan.email_ids)
            or (plan.move and issue.test_passed != plan.test_result)
            or (plan.clear_wait and bool((issue.extra or {}).get(software_jira.WAIT_KEY)))
            or any(
                db.get(ApprovalRequest, request_id).status != "cancelled"
                for request_id in plan.cancelled_approvals
            )
        ):
            raise IssueError("实际交接效果已变化，请重新预检", 409, "world_state_drifted")
    _audit(
        db, issue, actor, action, outcome, plan, effects, version, source, claims["receipt_digest"]
    )
    db.commit()
    roles = _visible_roles(db, issue, actor)
    return _result(
        db, issue, actor, roles, body, plan, source, outcome, effects
    ), 409 if outcome == "blocked" else 200
