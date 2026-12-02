from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import select

from ..db import utcnow
from ..models import ActivityLog, AgentAction, Issue, ScheduleRiskEvent
from . import delivery_loop as panel
from . import permissions, scheme, workflow
from .canonical import utc_text

GROUPS = ("scheme", "software_readiness", "testing")
WINDOWS = ("scheme_to_development", "development_complete_to_test")
AI_STATES = ("pending", "done", "rejected", "failed")
RISK_STATES = (
    "new",
    "worsening",
    "acknowledged",
    "snoozed",
    "accepted",
    "rejected",
    "resolved",
    "other",
)
SOFTWARE_CODES = {
    "SOFTWARE_LINK_REQUIRED",
    "SOFTWARE_SNAPSHOT_MISSING",
    "SOFTWARE_SNAPSHOT_ERROR",
    "SOFTWARE_NOT_READY",
    "SOFTWARE_READY_REQUIRED",
}


def _rate(details, positive):
    numerator = sum(details[k] for k in positive)
    denominator = sum(details.values())
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 4) if denominator else None,
        "details": details,
    }


def _hours(data):
    total, size = sum(data) / 3600, len(data)
    return {
        "numerator": round(total, 4),
        "denominator": size,
        "hours": round(total / size, 4) if size else None,
    }


def _group(eligible, blocked, denies, resigns):
    events = len(denies | resigns)
    return {
        "current": {"numerator": len(blocked), "denominator": len(eligible)},
        "history": {"numerator": events, "denominator": events},
        "blocked_issue_keys": sorted(blocked),
        "historical": {"blocked_events": len(denies), "resign_events": len(resigns)},
    }


def _at(row):
    return datetime.fromisoformat(utc_text(row.created_at))


def _correlate(rows, valid, window):
    if any(status is None for status in window):
        return []
    start, target = (status.id for status in window)
    completed, entered_at = [], None
    for row in rows:
        old, new = row.old_ref, row.new_ref
        if old not in valid or new not in valid or old == new:
            entered_at = None
            continue
        if entered_at is not None and old == start and new == target:
            seconds = (_at(row) - entered_at).total_seconds()
            if seconds >= 0:
                completed.append(seconds)
        entered_at = _at(row) if new == start else None
    return completed


def _classify(codes):
    return {
        name
        for name, blocked in (
            ("scheme", any(code.startswith("SCHEME_") for code in codes)),
            ("software_readiness", bool(SOFTWARE_CODES.intersection(codes))),
            ("testing", "TEST_FIELDS_REQUIRED" in codes),
        )
        if blocked
    }


def _current(issue, states):
    statuses, flow, start, dev, complete, test = states
    if issue.status not in flow or issue.status.category == "done":
        return {}
    groups = {}
    if (
        issue.status == start
        and scheme.applies(issue)
        and panel.edge(issue, start, dev)
        and workflow.can_transition(
            issue.project,
            issue,
            dev,
            statuses,
        )
    ):
        groups["scheme"] = bool(panel.scheme_gaps(issue))
    is_complete = (
        issue.status == complete
        and panel.edge(issue, complete, test)
        and workflow.can_transition(
            issue.project,
            issue,
            test,
            statuses,
        )
    )
    is_developing = (
        issue.status == dev
        and panel.edge(issue, dev, complete)
        and panel.edge(issue, complete, test)
        and workflow.can_transition(issue.project, issue, complete, statuses)
    )
    if is_complete or is_developing:
        gaps = panel.handoff_gaps(
            issue, test, statuses, issue.software_jira_snapshot, ready=issue.software_ready
        )
        codes = {row["code"] for row in gaps}
        missing_test = {
            field
            for row in gaps
            if row["code"] == "TEST_FIELDS_REQUIRED"
            for field in row["fields"]
        }
        if is_complete:
            groups["testing"] = bool(missing_test - {"software_owner_id"})
        if issue.involves_software is True:
            groups["software_readiness"] = bool(
                codes & SOFTWARE_CODES or "software_owner_id" in missing_test
            )
    return groups


def _adoption(db, project, issues):
    details = dict.fromkeys(AI_STATES, 0)
    for row in db.scalars(select(AgentAction).where(AgentAction.status.in_(AI_STATES))):
        scope = (row.args or {}).get("_delivery_scope")
        if (
            not isinstance(scope, dict)
            or type(scope.get("project_id")) is not int
            or scope["project_id"] != project.id
        ):
            continue
        issue_id = scope.get("issue_id")
        if type(issue_id) is int:
            issue = issues.get(issue_id)
            if issue is None or (row.args or {}).get("target") != {
                "issue": [issue.id, issue.key, utc_text(issue.created_at)],
                "project": [project.id, project.key, utc_text(project.created_at)],
            }:
                continue
        elif issue_id is None and row.tool in ("create_issue", "apply_workflow"):
            if row.tool == "create_issue" and row.status == "done":
                result = (row.result or {}).get("_delivery_scope")
                if (
                    not isinstance(result, dict)
                    or result.get("project_id") != project.id
                    or type(result.get("issue_id")) is not int
                    or result["issue_id"] not in issues
                ):
                    continue
        else:
            continue
        details[row.status] += 1
    return _rate(details, ("done",))


def metrics(db, project, actor, roles):
    issues = {
        issue.id: issue
        for issue in db.scalars(
            select(Issue).where(
                Issue.project_id == project.id,
                Issue.type != "epic",
            )
        )
        if permissions.can_view_issue(actor, issue, project, roles)
    }
    eligible, blocked, denies, resigns = ({name: set() for name in GROUPS} for _ in range(4))
    windows = {key: [] for key in WINDOWS}
    transition_rows = defaultdict(list)
    if issues:
        records = db.scalars(
            select(ActivityLog)
            .where(
                ActivityLog.issue_id.in_(issues),
                ActivityLog.action.in_(("updated", "transition", "delivery_handoff")),
            )
            .order_by(ActivityLog.created_at, ActivityLog.id)
        )
        for row in records:
            meta = row.meta or {}
            if row.action == "transition" and row.field == "status_id":
                transition_rows[row.issue_id].append(row)
            elif (
                row.action == "updated"
                and row.field == "scheme_review"
                and meta.get("changed") is True
                and meta.get("kind") in ("scheme", "logic", "failed")
            ):
                resigns["scheme"].add(row.id)
            elif row.action == "delivery_handoff" and meta.get("outcome") in ("blocked", "partial"):
                for group in _classify(meta.get("blocker_codes") or []):
                    denies[group].add(row.id)
    statuses = workflow.project_statuses(db, project.id)
    valid = {row.id for row in statuses}
    for issue in issues.values():
        states = panel.anchors(db, issue, statuses)
        for group, is_blocked in _current(issue, states).items():
            eligible[group].add(issue.key)
            if is_blocked:
                blocked[group].add(issue.key)
        transitions = transition_rows[issue.id]
        for key, pair in zip(WINDOWS, (states[2:4], states[4:6]), strict=True):
            windows[key].extend(_correlate(transitions, valid, pair))
    group_counts = {
        "details": {
            key: _group(eligible[key], blocked[key], denies[key], resigns[key]) for key in GROUPS
        },
        **_group(
            *(set().union(*mapping.values()) for mapping in (eligible, blocked, denies, resigns))
        ),
    }
    risk = None
    if not permissions.is_ongoing(project):
        details = dict.fromkeys(RISK_STATES, 0)
        if issues:
            for status in db.scalars(
                select(ScheduleRiskEvent.status).where(
                    ScheduleRiskEvent.project_id == project.id,
                    ScheduleRiskEvent.source_issue_id.in_(issues),
                )
            ):
                details[status if status in details else "other"] += 1
        risk = _rate(details, ("accepted", "rejected", "resolved"))
    return {
        "project_key": project.key,
        "work_mode": permissions.work_mode(project),
        "cohort": "visible_project_retained_history",
        "as_of": utc_text(utcnow()),
        "visible_issue_count": len(issues),
        "gate_blocks": group_counts,
        "ai_adoption": _adoption(db, project, issues),
        "risk_resolution": risk,
        "avg_handoff_hours": {
            **_hours([value for values in windows.values() for value in values]),
            "details": {k: _hours(v) for k, v in windows.items()},
        },
    }
