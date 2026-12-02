from __future__ import annotations

from datetime import date

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..db import utcnow
from ..models import ActivityLog, AgentAudit, Issue, User
from . import approvals, permissions, profiles, scheme, software_jira, workflow
from . import schedule_cascade as cascade
from .canonical import utc_text
from .delivery_sim import visible_open_issues

SCHEME, HANDOFF, RISK = "stage_2_scheme", "stage_3_software_handoff", "stage_4_schedule_risk"
VOTES = {
    "electrical": "electrical_scheme_ok",
    "process": "process_scheme_ok",
    "software": "software_scheme_ok",
}
MESSAGES = {
    "FLOW_UNSUPPORTED": "当前工作流未配置所需状态或流转边",
    "SCHEME_NOTE_REQUIRED": "请填写方案说明",
    "SCHEME_NOT_SUBMITTED": "请先发起方案会签",
    "SCHEME_UNLOCKED": "方案尚未锁定",
    "SCHEME_ELECTRICAL_UNSIGNED": "缺少电气签核",
    "SCHEME_PROCESS_UNSIGNED": "缺少工艺签核",
    "SCHEME_SOFTWARE_UNSIGNED": "缺少软件签核",
    "SCHEME_SOFTWARE_OWNER_REQUIRED": "请指定软件负责人",
    "SOFTWARE_LINK_REQUIRED": "请先关联软件 Jira 单号",
    "SOFTWARE_SCOPE_UNSET": "请确认是否涉及软件",
    "SOFTWARE_SNAPSHOT_MISSING": "尚无软件 Jira 快照",
    "SOFTWARE_SNAPSHOT_ERROR": "软件快照不可用",
    "SOFTWARE_NOT_READY": "软件尚未到待上机验证",
    "SOFTWARE_READY_REQUIRED": "请确认软件已准备好",
    "DEVELOPMENT_NOT_COMPLETE": "请先通过原工作流标记开发完成",
    "TRANSITION_FIELDS_REQUIRED": "进入目标状态前请补齐必填字段",
    "APPROVAL_REQUIRED": "进入目标状态前需要审批",
    "TEST_FIELDS_REQUIRED": "请补齐测试资料",
    "PROJECT_ARCHIVED": "归档项目不可修改",
    "ISSUE_WRITE_FORBIDDEN": "没有权限修改此问题",
    "COMMENT_FORBIDDEN": "没有权限评论此问题",
    "FIELD_WRITE_FORBIDDEN": "没有权限修改状态",
    "TEST_ROLE_REQUIRED": "只有授权测试人员可以转测",
    "ASSIGNEE_ACCEPT_REQUIRED": "只有负责人可接手",
    "LEGACY_WAIT_ACTIVE": "旧工作流已在等待同步，请使用原入口处理",
    "PARENT_TRANSITION_REQUIRED": "此步骤会推进父任务，请使用原工作流",
    "NO_ELIGIBLE_SIGNERS": "没有可接收提醒的签核人员",
    "REMINDER_DEDUPED": "近期已提醒",
    "NO_SUPPORTED_TRANSITION": "当前状态没有受支持的推进动作",
    "ALREADY_COMPLETE": "此步骤已完成",
    "NOT_APPLICABLE": "此动作不适用于当前问题",
    "OPEN_SUBTASKS": "子任务尚未全部完成",
}
LABELS = {
    "remind_missing_signers": "提醒缺签人员",
    "advance_status": "预检并推进",
    "sync_software_and_handoff": "同步软件 Jira 并尝试转测交接",
    "view_schedule_cascade": "查看级联改期建议",
}


def reason(code, fields=()):
    return {"code": code, "message": MESSAGES.get(code, code), "fields": sorted(set(fields))}


def anchors(db, issue, statuses=None):
    project = issue.project
    statuses = statuses if statuses is not None else workflow.project_statuses(db, project.id)
    flow = workflow.flow_statuses(project, issue.type, statuses)
    settings = project.settings or {}
    names = (
        scheme.STATUS,
        scheme.DEV_STATUS,
        workflow.dev_complete_name(project),
        settings.get("test_status", "测试中"),
    )
    found = [[s for s in flow if s.name == name] for name in names]
    return statuses, flow, *(rows[0] if len(rows) == 1 else None for rows in found)


def edge(issue, start, end):
    rules = workflow.transition_rules(issue.project, issue.type) or {}
    return bool(start and end and end.name in (rules.get(start.name) or []))


def state_rows(db, issue):
    return list(
        db.scalars(
            select(ActivityLog)
            .where(
                ActivityLog.issue_id == issue.id,
                ActivityLog.action == "transition",
                ActivityLog.field == "status_id",
            )
            .order_by(ActivityLog.created_at, ActivityLog.id)
        )
    )


def retained(issue, rows, statuses):
    by_id = {status.id: status for status in statuses}
    end = issue.status_id
    for row in reversed(rows):
        if row.new_ref != end or row.old_ref not in by_id or row.old_ref == end:
            return
        yield by_id[row.old_ref], by_id[end]
        end = row.old_ref


def crossed_scheme(issue, rows, states):
    statuses, _, start, dev, _, _ = states
    if dev and issue.status_id == dev.id:
        return True
    for old, new in retained(issue, rows, statuses):
        if new.name in {scheme.STATUS, "待评估", "已驳回"}:
            return False
        if old == start and new == dev:
            return True
    return False


def crossed_test(issue, rows, states):
    statuses, _, start, dev, complete, test = states
    if not test:
        return False
    if issue.status_id == test.id:
        return True
    if not (
        workflow.is_pass_status(issue.project, issue.status) or workflow.is_completed(issue.status)
    ):
        return False
    for old, new in retained(issue, rows, statuses):
        if (
            new in (start, dev, complete)
            or new.name == workflow.REOPENED
            or workflow.is_fail_status(
                issue.project,
                new,
            )
        ):
            return False
        if old == test:
            return True
    return False


def denied(db, issue, actor, action, target=None):
    roles = permissions.project_roles(db, issue.project_id, actor)
    if issue.project.archived:
        return reason("PROJECT_ARCHIVED")
    if not permissions.can_mutate_issue(actor, issue, issue.project, roles):
        code = (
            "COMMENT_FORBIDDEN" if action == "remind_missing_signers" else "ISSUE_WRITE_FORBIDDEN"
        )
        return reason(code)
    if action == "remind_missing_signers":
        return None
    if permissions.forbidden_fields(actor, issue, roles, {"status_id"}):
        return reason("FIELD_WRITE_FORBIDDEN", ["status_id"])
    if (
        action == "sync_software_and_handoff"
        or (target is not None and workflow.is_verification_status(issue.project, target))
    ) and not permissions.may_enter_verification(actor, issue.project, issue, roles):
        return reason("TEST_ROLE_REQUIRED")
    if (
        target
        and workflow.requires_assignee_accept(issue.project, issue.status, target)
        and not (permissions.is_project_admin(actor, roles) or issue.assignee_id == actor.id)
    ):
        return reason("ASSIGNEE_ACCEPT_REQUIRED")
    return None


def target_gaps(issue, target, statuses, pending=None):
    result = []
    fields = approvals.missing_fields(issue, target, pending, statuses)
    if fields:
        result.append(reason("TRANSITION_FIELDS_REQUIRED", fields))
    if approvals.approval_requirements(issue, target):
        result.append(reason("APPROVAL_REQUIRED"))
    return result


def scheme_gaps(issue):
    result = []
    if not (issue.scheme_note or "").strip():
        result.append(reason("SCHEME_NOTE_REQUIRED", ["scheme_note"]))
    if not scheme.submitted(issue):
        result.append(reason("SCHEME_NOT_SUBMITTED"))
    if not issue.scheme_locked:
        result.append(reason("SCHEME_UNLOCKED"))
    for domain, field in VOTES.items():
        if domain == "software":
            if issue.involves_software is not True:
                continue
            if issue.software_owner_id is None:
                result.append(reason("SCHEME_SOFTWARE_OWNER_REQUIRED", ["software_owner_id"]))
        if getattr(issue, field) is not True:
            result.append(reason(f"SCHEME_{domain.upper()}_UNSIGNED", [field]))
    return result


def handoff_gaps(issue, target, statuses, snapshot, *, ready):
    profile = profiles.profile_of(issue.project)
    result = []
    if (
        profiles.form_has_field(profile, "involves_software", issue.type)
        and issue.involves_software is None
    ):
        result.append(reason("SOFTWARE_SCOPE_UNSET", ["involves_software"]))
    if issue.involves_software is True:
        if not (issue.software_jira_key or "").strip():
            result.append(reason("SOFTWARE_LINK_REQUIRED", ["software_jira_key"]))
        code = (
            "SOFTWARE_SNAPSHOT_MISSING"
            if not snapshot
            else "SOFTWARE_SNAPSHOT_ERROR"
            if snapshot.get("error")
            else "SOFTWARE_NOT_READY"
            if not software_jira.snapshot_is_complete(snapshot)
            else None
        )
        if code:
            result.append(reason(code))
        if profiles.form_has_field(profile, "software_ready", issue.type) and ready is not True:
            result.append(reason("SOFTWARE_READY_REQUIRED", ["software_ready"]))
    pending = {"software_ready": ready}
    fields = approvals.test_entry_gaps(issue, pending, ready=False)
    if fields:
        result.append(reason("TEST_FIELDS_REQUIRED", fields))
    return result + target_gaps(issue, target, statuses, pending)


def _name(db, user_id):
    user = db.get(User, user_id) if user_id is not None else None
    return user.display_name if user and user.enabled else None


def _next(db, issue, actor, action, target=None, *, href=None, blocked=None):
    if action is None:
        return None
    problem = (denied(db, issue, actor, action, target) or blocked) if href is None else None
    return {
        "action": action,
        "label": LABELS[action],
        "allowed": problem is None,
        "reason": problem,
        "href": href,
    }


def _stage(
    key, title, status, details, *, codes=(), owner=(None, None), action=None, applicable=True
):
    return {
        "id": key,
        "title": title,
        "status": status,
        "applicable": applicable,
        "owner_role": owner[0],
        "owner_name": owner[1],
        "blockers": list(codes),
        "evidence": [MESSAGES.get(code, code) for code in codes],
        "next_action": action,
        "details": details,
    }


def _ai_events(db, issue, actor):
    rows = db.scalars(
        select(AgentAudit)
        .where(
            AgentAudit.kind.in_(("draft", "triage")),
            AgentAudit.user_id == actor.id,
            AgentAudit.ok.is_(True),
        )
        .order_by(AgentAudit.created_at.desc(), AgentAudit.id.desc())
    )
    scope = {"name": "delivery_scope", "project_id": issue.project_id, "issue_id": issue.id}
    result = []
    for row in rows:
        if scope not in (row.tool_calls or []):
            continue
        result.append(
            {
                "source": "agent",
                "id": row.id,
                "at": utc_text(row.created_at),
                "kind": f"ai_{row.kind}",
                "actor_name": actor.display_name,
                "code": None,
                "message": "已关联 AI 审计",
                "from_status_id": None,
                "to_status_id": None,
            }
        )
        if len(result) == 10:
            break
    return result


def _intake(db, issue, ai):
    due_required = not permissions.is_ongoing(issue.project)
    scope_required = profiles.form_has_field(
        profiles.profile_of(issue.project), "update_scope", issue.type
    )
    assignee = _name(db, issue.assignee_id)
    checks = [
        (not (issue.title or "").strip(), "TITLE"),
        (not (issue.description or "").strip(), "DESCRIPTION"),
        (assignee is None, "ASSIGNEE"),
        (due_required and issue.due_date is None, "DUE"),
        (
            scope_required and not any(str(val or "").strip() for val in issue.update_scope or []),
            "SCOPE",
        ),
    ]
    codes = [f"INTAKE_{part}_REQUIRED" for missing, part in checks if missing]
    return _stage(
        "stage_1_intake",
        "需求起草与分诊",
        "blocked" if codes else "done",
        {
            "due_required": due_required,
            "scope_required": scope_required,
            "ai_evidence": "verified" if ai else "unverified",
        },
        codes=codes,
        owner=(None, assignee or _name(db, issue.reporter_id)),
    )


def _review(row):
    meta = row.meta or {}
    kind = meta.get("kind")
    changed = meta.get("changed")
    if meta.get("reason") == "status_reset":
        return {
            "source": "workflow_reset",
            "kind": "status_reset",
            "changed": None,
            "reason": "状态回退，签核已重置",
            "at": utc_text(row.created_at),
            "affected_domains": [],
            "interface_changes": [],
        }
    summaries = {
        "wording": "仅措辞变化",
        "scheme": "方案有实质变化",
        "logic": "逻辑有实质变化",
        "failed": "无法确认变更范围，需重新签核",
    }
    if kind not in summaries or type(changed) is not bool or changed != (kind != "wording"):
        return None
    domains, interfaces = (), ()
    if changed and "affected_domains" in meta and "interface_changes" in meta:
        domains, interfaces = scheme._safe_annotations(
            meta["affected_domains"], meta["interface_changes"]
        )
    return {
        "source": "llm_compare",
        "kind": kind,
        "changed": changed,
        "reason": summaries[kind],
        "at": utc_text(row.created_at),
        "affected_domains": list(domains),
        "interface_changes": list(interfaces),
    }


def _scheme(db, issue, actor, rows, states):
    statuses, flow, start, dev, _, _ = states
    applies = scheme.applies(issue)
    votes = {k: getattr(issue, v) if applies else None for k, v in VOTES.items()}
    review = None
    if applies:
        row = db.scalar(
            select(ActivityLog)
            .where(
                ActivityLog.issue_id == issue.id,
                ActivityLog.action == "updated",
                ActivityLog.field == "scheme_review",
            )
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
            .limit(1)
        )
        review = _review(row) if row else None
    missing = [
        "software_owner_id" if k == "software" else k
        for k, v in votes.items()
        if applies and v is not True and (k != "software" or issue.involves_software is True)
    ]
    details = {
        "submitted": applies and scheme.submitted(issue),
        "locked": applies and issue.scheme_locked,
        "missing_roles": missing,
        "votes": votes,
        "review": review,
    }
    title = "方案会签"
    if not applies:
        return _stage(SCHEME, title, "done", details, applicable=False)
    owner = (
        (missing[0], None)
        if missing and missing[0] != "software_owner_id"
        else (None, _name(db, issue.software_owner_id if missing else issue.assignee_id))
    )
    if issue.status not in flow or not edge(issue, start, dev):
        return _stage(SCHEME, title, "blocked", details, codes=["FLOW_UNSUPPORTED"], owner=owner)
    if issue.status != start and not crossed_scheme(issue, rows, states):
        return _stage(
            SCHEME, title, "pending", details, codes=["SCHEME_WINDOW_NOT_REACHED"], owner=owner
        )
    gaps = scheme_gaps(issue)
    if issue.status == start:
        gaps += target_gaps(issue, dev, statuses)
    action = None
    if issue.status == start:
        if details["submitted"] and details["locked"] and missing:
            action = _next(db, issue, actor, "remind_missing_signers")
        elif not gaps:
            action = _next(db, issue, actor, "advance_status", dev)
    status = "blocked" if gaps else "ready" if issue.status == start else "done"
    return _stage(
        SCHEME, title, status, details, codes=[r["code"] for r in gaps], owner=owner, action=action
    )


def _handoff(db, issue, actor, rows, states):
    statuses, flow, _, dev, complete, test = states
    title = "软件联调与转测"
    snapshot = issue.software_jira_snapshot or {}
    available = bool(snapshot.get("status") and not snapshot.get("error"))
    due = cascade._parse_date(snapshot.get("due_date")) if available else None
    comparable = (
        due is not None
        and issue.due_date is not None
        and issue.involves_software is True
        and issue.status.category != "done"
    )
    details = {
        "involves_software": issue.involves_software,
        "software_ready": issue.software_ready,
        "software_jira_key": issue.software_jira_key,
        "snapshot_status": snapshot.get("status") if available else None,
        "snapshot_due_date": due.isoformat() if due else None,
        "snapshot_fetched_at": snapshot.get("fetched_at") if available else None,
        "snapshot_available": available,
        "due_conflict": due > issue.due_date if comparable else None,
        "test_status_id": test.id if test else None,
        "missing_fields": [],
        "legacy_wait": bool((issue.extra or {}).get("_software_test_wait")),
    }
    test_name = (issue.project.settings or {}).get("test_status", "测试中")
    rules = workflow.transition_rules(issue.project, issue.type) or {}
    needs_test = test or test_name in rules or any(test_name in values for values in rules.values())
    if (
        not needs_test
        and issue.involves_software is not True
        and not profiles.form_has_field(
            profiles.profile_of(issue.project),
            "involves_software",
            issue.type,
        )
    ):
        return _stage(HANDOFF, title, "done", details, applicable=False)
    software = issue.involves_software is True
    owner = (
        None,
        _name(db, issue.software_owner_id if software and not available else issue.tester_id),
    )
    if (
        issue.status not in flow
        or not edge(issue, complete, test)
        or (dev is not None and issue.status == dev and not edge(issue, dev, complete))
    ):
        return _stage(HANDOFF, title, "blocked", details, codes=["FLOW_UNSUPPORTED"], owner=owner)
    if crossed_test(issue, rows, states):
        return _stage(HANDOFF, title, "done", details, owner=owner)
    if issue.status not in (dev, complete):
        return _stage(
            HANDOFF, title, "pending", details, codes=["TEST_WINDOW_NOT_REACHED"], owner=owner
        )
    gaps = handoff_gaps(issue, test, statuses, snapshot, ready=issue.software_ready)
    details["missing_fields"] = sorted({field for gap in gaps for field in gap["fields"]})
    action = (
        "sync_software_and_handoff"
        if software
        else "advance_status"
        if issue.status == complete
        else None
    )
    result = "blocked" if gaps else "ready" if issue.status == complete else "pending"
    codes = [r["code"] for r in gaps] or (
        ["DEVELOPMENT_NOT_COMPLETE"] if result == "pending" else []
    )
    return _stage(
        HANDOFF,
        title,
        result,
        details,
        codes=codes,
        owner=owner,
        action=_next(
            db,
            issue,
            actor,
            action,
            test,
            blocked=reason("SOFTWARE_LINK_REQUIRED", ["software_jira_key"])
            if software and not issue.software_jira_key
            else None,
        ),
    )


def schedule(db, issue, actor, roles):
    project = issue.project
    title = "基线与级联风控"
    details = dict.fromkeys(
        (
            "baseline_version",
            "baseline_due",
            "forecast_due",
            "variance_workdays",
            "target_impact_workdays",
            "blocked_downstream_count",
            "suggestion_count",
            "is_delay_source",
        )
    )
    if permissions.is_ongoing(project):
        return _stage(
            RISK,
            title,
            "not_applicable",
            {**details, "baseline_mode": "disabled"},
            applicable=False,
        )
    owner = ("admin", _name(db, project.lead_id))
    visible = visible_open_issues(db, project, actor, roles)
    baseline, published, _ = cascade._baseline_state(db, project, visible)
    details.update(
        baseline_mode="locked" if baseline else "shadow",
        baseline_version=baseline.version if baseline else None,
    )
    status, code, action = "pending", "SCHEDULE_OUT_OF_SCOPE", None
    if issue in visible:
        days: dict[str, date | None] = {}
        try:
            calendar = cascade._calendar(project)
            result = cascade.suggest_cascade(
                db, project, as_of=utcnow(), issue_rows=visible, node_forecasts=days
            )
        except (ValueError, TypeError, OverflowError, RecursionError):
            return _stage(RISK, title, "blocked", details, codes=["FLOW_UNSUPPORTED"], owner=owner)
        forecast = days.get(issue.key)
        if any(issue.key in cycle for cycle in result["data_quality"]["cycles"]):
            status, code = "blocked", "SCHEDULE_CYCLE"
        elif forecast is None:
            code = "SCHEDULE_DATES_MISSING"
        else:
            due = (
                cascade._parse_date(published.get(issue.id, {}).get("due_date"))
                if baseline
                else None
            )
            target = cascade._parse_date(result["target_date"])
            variance = cascade._workday_distance(due, forecast, calendar) if due else None
            impact = (
                max(0, cascade._workday_distance(target, forecast, calendar)) if target else None
            )
            source = any(row["key"] == issue.key for row in result["delay_sources"])
            relevant = [
                row
                for row in result["suggestions"]
                if issue.key == row["key"]
                or issue.key in row["delay_sources"]
                or issue.key in row["constraining_predecessors"]
            ]
            suggestions = sum(row["suggested_due"] is not None for row in relevant)
            details.update(
                baseline_due=due.isoformat() if due else None,
                forecast_due=forecast.isoformat(),
                variance_workdays=variance,
                target_impact_workdays=impact,
                is_delay_source=source,
                blocked_downstream_count=sum(row["key"] != issue.key for row in relevant),
                suggestion_count=suggestions,
            )
            if suggestions:
                status, code = "ready", None
                action = _next(
                    db,
                    issue,
                    actor,
                    "view_schedule_cascade",
                    href=f"/projects/{project.key}/timeline?cascade=1&focus={issue.key}",
                )
            elif source or relevant or (variance or 0) > 0 or (impact or 0) > 0:
                status, code = "blocked", "SCHEDULE_RISK_DETECTED"
            elif not baseline:
                code = "SCHEDULE_BASELINE_MISSING"
            elif not due:
                code = "SCHEDULE_BASELINE_ISSUE_MISSING"
            else:
                status, code = "done", None
    return _stage(
        RISK, title, status, details, codes=[code] if code else [], owner=owner, action=action
    )


def _events(db, issue, statuses, ai):
    fields = {
        "scheme_locked": "scheme_submit_or_unlock",
        "scheme_review": "scheme_review",
        **dict.fromkeys(VOTES.values(), "scheme_vote"),
        "software_ready": "software_ready",
    }
    actions = ["delivery_handoff"]
    if not permissions.is_ongoing(issue.project):
        actions.extend(("cascade_apply", "schedule_risk_decision"))
    valid = {status.id for status in statuses}
    rows = db.scalars(
        select(ActivityLog)
        .where(
            ActivityLog.issue_id == issue.id,
            or_(
                and_(ActivityLog.action == "transition", ActivityLog.field == "status_id"),
                and_(ActivityLog.action == "updated", ActivityLog.field.in_(fields)),
                ActivityLog.action.in_(actions),
            ),
        )
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(10)
    )
    result = list(ai)
    for row in rows:
        before, after, code = row.old_ref, row.new_ref, None
        if row.action == "delivery_handoff":
            meta = row.meta or {}
            kind = (
                "gate_block"
                if meta.get("outcome") == "blocked"
                else {
                    "remind_missing_signers": "signers_reminded",
                    "advance_status": "status_advanced",
                    "sync_software_and_handoff": "software_sync",
                }.get(meta.get("action"))
            )
            if not kind:
                continue
            codes = meta.get("blocker_codes") or []
            code = codes[0] if codes and codes[0] in MESSAGES else None
            before, after = meta.get("from_status_id"), meta.get("to_status_id")
        else:
            kind = {
                "transition": "status_transition",
                "cascade_apply": "cascade_applied",
                "schedule_risk_decision": "schedule_risk_decision",
            }.get(row.action, fields.get(row.field))
        labels = {
            "status_transition": "状态已流转",
            "scheme_submit_or_unlock": "方案锁定状态变化",
            "scheme_review": "方案已复核",
            "scheme_vote": "方案签核状态变化",
            "software_ready": "软件就绪状态变化",
            "gate_block": "交接被门禁阻止",
            "signers_reminded": "已提醒签核人员",
            "software_sync": "已同步软件 Jira",
            "status_advanced": "已推进交接状态",
            "cascade_applied": "已应用排期建议",
            "schedule_risk_decision": "已处理排期风险",
        }
        result.append(
            {
                "source": "activity",
                "id": row.id,
                "at": utc_text(row.created_at),
                "kind": kind,
                "actor_name": _name(db, row.actor_id),
                "code": code,
                "message": labels[kind],
                "from_status_id": before if before in valid else None,
                "to_status_id": after if after in valid else None,
            }
        )
    result.sort(key=lambda x: (x["at"], x["source"] == "activity", x["id"]), reverse=True)
    return result[:10]


def project_loop(db: Session, issue: Issue, actor: User, roles: set[str]) -> dict:
    states = anchors(db, issue)
    rows = state_rows(db, issue)
    ai = _ai_events(db, issue, actor)
    stages = [
        _intake(db, issue, ai),
        _scheme(db, issue, actor, rows, states),
        _handoff(db, issue, actor, rows, states),
        schedule(db, issue, actor, roles),
    ]
    current = next(
        (stage for stage in stages if stage["applicable"] and stage["status"] != "done"), None
    )
    return {
        "issue_key": issue.key,
        "project_key": issue.project.key,
        "issue_version": issue.lock_version,
        "work_mode": permissions.work_mode(issue.project),
        "current_stage": current["id"] if current else None,
        "overall_status": current["status"] if current else "done",
        "stages": stages,
        "recent_handoffs": _events(db, issue, states[0], ai),
    }
