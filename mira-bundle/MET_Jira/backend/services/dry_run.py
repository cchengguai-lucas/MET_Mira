"""Delivery I1: rollback-only previews and settlement of frozen issue intents."""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import event, func, literal, select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import NoResultFound, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import SingletonThreadPool, StaticPool
from sqlalchemy.sql import Delete, Insert, Select, Update
from sqlalchemy.sql.elements import (
    ReleaseSavepointClause,
    RollbackToSavepointClause,
    SavepointClause,
)

from ..config import get_settings
from ..db import (
    delivery_runner_scope,
    reject_delivery_escape,
    utcnow,
)
from ..deps import get_issue, require_writable_issue
from ..models import (
    AgentAction,
    ApprovalRequest,
    Issue,
    Notification,
    OutboxEvent,
    Project,
    ProjectMember,
    Status,
    User,
    Watcher,
)
from . import (
    alerts,
    approvals,
    issues,
    permissions,
    profiles,
    schedule_cascade,
    scheme,
    sla,
    software_jira,
    workflow,
)
from .canonical import cjson, utc_text
from .issues import IssueError

VERSION = "mira-world-v1"
UNSUPPORTED = {"apply_workflow", "apply_cascade", "create_issue", "update_issue"}


def _unsafe() -> IssueError:
    return IssueError("无法安全预演或结算此操作", 503, "PREVIEW_UNSAFE")


def _unsupported() -> IssueError:
    return IssueError("此操作不支持 Agent 安全预演，请使用原操作入口", 409, "PREVIEW_UNSUPPORTED")


def _drift() -> IssueError:
    return IssueError("世界状态已变化，请重新预演", 409, "world_state_drifted")


def _required() -> IssueError:
    return IssueError("需要有效预演回执，请重新发起操作", 409, "receipt_required")


def _decided() -> IssueError:
    return IssueError("该操作已处理", 409, "action_already_decided")


class _RunnerSession(Session):
    @property
    def bind(self):
        # The coordinator may bind the session, but the runner must not be handed the
        # Connection/DBAPI proxy through Session.bind (which bypasses ORM SQL hooks).
        if getattr(self, "info", {}).get("delivery_runner"):
            reject_delivery_escape(self)
        return self._delivery_bind

    @bind.setter
    def bind(self, value):
        if getattr(self, "info", {}).get("delivery_runner"):
            reject_delivery_escape(self)
        self._delivery_bind = value

    def get_bind(self, mapper=None, *, clause=None, bind=None, **kwargs):
        if self.info.get("delivery_runner"):
            if bind is not None or (mapper is None and clause is None):
                reject_delivery_escape(self)
            return self._delivery_bind
        return super().get_bind(mapper, clause=clause, bind=bind, **kwargs)

    def commit(self):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().commit()

    def rollback(self):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().rollback()

    def close(self):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().close()

    def reset(self):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().reset()

    def invalidate(self):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().invalidate()

    def connection(self, *args, **kwargs):
        if self.info.get("delivery_runner"):
            reject_delivery_escape(self)
        return super().connection(*args, **kwargs)


def _engine(source_db: Session) -> Engine:
    bind = source_db.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    if not isinstance(engine, Engine) or isinstance(engine.pool, (SingletonThreadPool, StaticPool)):
        raise _unsafe()
    if engine.dialect.name == "sqlite" and engine.url.database in (None, "", ":memory:"):
        raise _unsafe()
    return engine


@contextmanager
def _protected(db: _RunnerSession, *, preview: bool) -> Iterator[None]:
    """Guard audited runners; this is not an execution environment for untrusted Python."""
    conn = db.connection()
    db.info["delivery_runner"] = True
    db.info["delivery_dialect"] = conn.dialect.name
    if preview:
        db.info["delivery_preview"] = True

    def root_end(_conn):
        reject_delivery_escape(db)

    def check_sql(_conn, _cursor, _statement, _params, context, _many):
        compiled = context.compiled.statement if context.compiled is not None else None
        if not isinstance(
            compiled,
            (
                Select,
                Insert,
                Update,
                Delete,
                SavepointClause,
                RollbackToSavepointClause,
                ReleaseSavepointClause,
            ),
        ):
            reject_delivery_escape(db)
        if isinstance(compiled, (Insert, Update, Delete)):
            # A programming error may not use an unrelated business writer (including ledger).
            if compiled.table.name not in {
                "issues",
                "comments",
                "activity_logs",
                "watchers",
                "notifications",
                "outbox_events",
                "approval_requests",
            }:
                reject_delivery_escape(db)

    def authorize_sqlite(op, _arg1, _arg2, _database, _trigger):
        if op in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
            db.info["delivery_isolation_failed"] = True
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    event.listen(conn, "commit", root_end)
    event.listen(conn, "rollback", root_end)
    event.listen(conn, "before_cursor_execute", check_sql)
    sqlite = conn.connection.driver_connection if conn.dialect.name == "sqlite" else None
    try:
        if sqlite is not None:
            sqlite.set_authorizer(authorize_sqlite)
        with delivery_runner_scope(db):
            yield
    finally:
        event.remove(conn, "before_cursor_execute", check_sql)
        event.remove(conn, "rollback", root_end)
        event.remove(conn, "commit", root_end)
        db.info.pop("delivery_runner", None)
        db.info.pop("delivery_dialect", None)
        if sqlite is not None:
            try:
                sqlite.set_authorizer(None)
            except sqlite3.Error:
                conn.invalidate()
                raise _unsafe() from None
    if db.info.pop("delivery_isolation_failed", False):
        raise _unsafe()


@contextmanager
def _physical_session(engine: Engine, *, settle: bool = False) -> Iterator[_RunnerSession]:
    """Detach both connection and identity map from the request. Never adopt its transaction."""
    dialect = engine.dialect.name
    if dialect not in {"sqlite", "postgresql"}:
        raise _unsupported()
    with engine.connect() as conn:
        if dialect == "postgresql":
            # Settlement serializes through explicit project/issue row locks, so it
            # needs read-committed visibility after waiting. Previews take one
            # repeatable snapshot and always roll back.
            level = "READ COMMITTED" if settle else "REPEATABLE READ"
            conn = conn.execution_options(isolation_level=level)
        root = conn.begin()
        try:
            if dialect == "sqlite":
                conn.exec_driver_sql("BEGIN IMMEDIATE" if settle else "BEGIN")
                if not conn.connection.driver_connection.in_transaction:
                    raise _unsafe()
            else:
                conn.execute(select(literal(1)))  # ensure a physical root before SAVEPOINT
            with _RunnerSession(
                bind=conn,
                autoflush=False,
                expire_on_commit=False,
                join_transaction_mode="control_fully" if settle else "rollback_only",
            ) as db:
                try:
                    yield db
                finally:
                    db.info.clear()
        finally:
            if root.is_active:
                try:
                    root.rollback()
                except Exception:
                    conn.invalidate()
                    raise _unsafe() from None


@contextmanager
def _savepoint(db: _RunnerSession, *, preview: bool) -> Iterator[None]:
    if preview:
        db.info["delivery_preview"] = True
    savepoint = db.begin_nested()
    # Force acquisition of the nested connection even for a runner that doesn't flush.
    db.connection()
    try:
        with _protected(db, preview=preview):
            yield
        if not savepoint.is_active:
            raise _unsafe()
        if not preview:
            savepoint.commit()
    finally:
        if savepoint.is_active:
            savepoint.rollback()
        if preview:
            db.info.pop("delivery_preview", None)


@contextmanager
def rollback_session(source_db: Session) -> Iterator[Session]:
    """Independent rollback-only root plus SAVEPOINT; never copy request ORM state."""
    try:
        with _physical_session(_engine(source_db)) as db, _savepoint(db, preview=True):
            yield db
    except IssueError:
        raise
    except Exception:
        raise _unsafe() from None


class _IssueArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    key: str = Field(min_length=1, max_length=48)


class _CommentArgs(_IssueArgs):
    body: str = Field(min_length=1, max_length=20000)


class _AssignArgs(_IssueArgs):
    assignee: str | None = Field(min_length=1, max_length=200)


class _TransitionArgs(_IssueArgs):
    status: str = Field(min_length=1, max_length=100)
    reopen_reason: str | None = Field(default=None, max_length=1000)


@dataclass(frozen=True)
class _Intent:
    actor: User
    issue: Issue
    roles: set[str]
    args: dict[str, Any]

    @property
    def project(self) -> Project:
        return self.issue.project


def _actor(db: Session, user_id: int) -> User:
    actor = db.get(User, user_id)
    if actor is None or not actor.enabled:
        raise IssueError("账号不可用", 401, "AUTH_REQUIRED")
    return actor


def _reference() -> IssueError:
    return IssueError("对象不存在或已不可用", 404, "NOT_FOUND")


def _forbidden() -> IssueError:
    return IssueError("没有权限执行此操作", 403, "FORBIDDEN")


def _resolve_person(db: Session, name: str) -> User:
    username = name.lstrip("@")
    row = db.scalar(select(User).where(User.username == username))
    if row is None:
        matches = list(db.scalars(select(User).where(User.display_name == username).limit(2)))
        row = matches[0] if len(matches) == 1 else None
    if row is None or not row.enabled:
        raise _reference()
    return row


def _normalize_comment(_db: Session, _issue: Issue, args: _CommentArgs) -> dict:
    if "\x00" in args.body:
        raise IssueError("参数无效", 422, "INVALID_INPUT")
    return {"body": args.body}


def _normalize_assign(db: Session, _issue: Issue, args: _AssignArgs) -> dict:
    return {"assignee_id": _resolve_person(db, args.assignee).id if args.assignee else None}


def _normalize_transition(db: Session, issue: Issue, args: _TransitionArgs) -> dict:
    status = db.scalar(
        select(Status).where(
            Status.project_id == issue.project_id,
            Status.name == args.status,
        )
    )
    if status is None:
        raise _reference()
    return {"status_id": status.id, "reopen_reason": args.reopen_reason or None}


def _guard_comment(_db: Session, _intent: _Intent) -> None:
    pass  # The original comment route requires only writable issue access.


def _guard_assign(db: Session, intent: _Intent) -> None:
    uid = intent.args["assignee_id"]
    if uid is None:
        return  # Shared runner enforces the project's assignment requirement when clearing.
    target = db.get(User, uid)
    if target is None or not target.enabled:
        raise _reference()
    if not _can_receive(db, intent, target):
        raise _forbidden()


def _target(db: Session, intent: _Intent) -> Status:
    target = db.get(Status, intent.args["status_id"])
    if target is None or target.project_id != intent.project.id:
        raise _reference()
    return target


def _guard_transition(db: Session, intent: _Intent) -> None:
    issue, project, actor = intent.issue, intent.project, intent.actor
    target = _target(db, intent)
    statuses = workflow.project_statuses(db, project.id)
    if target.id == issue.status_id or not workflow.can_transition(
        project, issue, target, statuses
    ):
        raise IssueError("不存在可执行的工作流状态边", 409, "INVALID_TRANSITION")
    if workflow.requires_assignee_accept(project, issue.status, target) and not (
        permissions.is_project_admin(actor, intent.roles) or issue.assignee_id == actor.id
    ):
        raise _forbidden()
    if workflow.is_verification_status(project, target) and not permissions.may_enter_verification(
        actor, project, issue, intent.roles
    ):
        raise _forbidden()
    if project.key.upper() == "METROLOGY":
        raise _unsupported()
    if issue.type == "subtask" and target.category == "doing" and issue.parent_id:
        parent = db.get(Issue, issue.parent_id)
        if parent is None or parent.project_id != project.id:
            raise _unsupported()
        if parent.status.category == "todo" and target in workflow.allowed_targets(
            project,
            parent.type,
            parent.status,
            statuses,
        ):
            raise _unsupported()
    # These variants would compare live clock-derived changes to persisted SLA durations, for
    # which this adapter does not yet define a stable effect equivalence rule.
    if (
        issue.sla_paused_at is not None
        or target.name in sla.paused_statuses(project)
        or (issue.sla_state == "completed" and target.category != "done")
    ):
        raise _unsupported()


def _run_comment(db: Session, intent: _Intent, _now: datetime) -> dict:
    comment = issues.add_comment(db, intent.issue, intent.actor, intent.args["body"])
    if comment.body != intent.args["body"]:
        raise _unsafe()
    return {"key": intent.issue.key}


def _run_assign(db: Session, intent: _Intent, now: datetime) -> dict:
    changed = issues.update_issue(
        db, intent.issue, intent.actor, dict(intent.args), evaluated_at=now
    )
    return {"key": intent.issue.key, "changed": changed}


def _run_transition(db: Session, intent: _Intent, now: datetime) -> dict:
    issue, project = intent.issue, intent.project
    target = _target(db, intent)
    approvals.check_fields(issue, target, statuses=workflow.project_statuses(db, project.id))
    if issue.involves_software is True and (
        workflow.is_dev_complete(project, target)
        or target.name == (project.settings or {}).get("test_status", "测试中")
    ):
        # A mandatory local blocker above is authoritative even without sampling. A local pass
        # cannot stand in for a fresh, validated Relay sample.
        raise _unsupported()
    changed = issues.update_issue(db, issue, intent.actor, dict(intent.args), evaluated_at=now)
    return {"key": issue.key, "changed": changed}


@dataclass(frozen=True)
class _Adapter:
    schema: type[BaseModel]
    field: str | None
    summary: str
    normalize: Any
    guard: Any
    run: Any


_ADAPTERS = {
    "add_comment": _Adapter(
        _CommentArgs, None, "添加评论", _normalize_comment, _guard_comment, _run_comment
    ),
    "assign_issue": _Adapter(
        _AssignArgs, "assignee_id", "更改负责人", _normalize_assign, _guard_assign, _run_assign
    ),
    "transition_issue": _Adapter(
        _TransitionArgs,
        "status_id",
        "变更状态",
        _normalize_transition,
        _guard_transition,
        _run_transition,
    ),
}


def _authorize(db: Session, actor: User, issue: Issue, tool: str) -> set[str]:
    try:
        roles = require_writable_issue(db, issue, actor)
    except HTTPException:
        raise _forbidden() from None
    field = _ADAPTERS[tool].field
    if field is not None and permissions.forbidden_fields(actor, issue, roles, {field}):
        raise _forbidden()
    return roles


def _identity(row: Issue | Project) -> list:
    return [row.id, row.key, utc_text(row.created_at)]


def _new_intent(db: Session, actor_id: int, tool: str, args: dict, context: str | None) -> _Intent:
    adapter = _ADAPTERS[tool]
    actor = _actor(db, actor_id)
    try:
        parsed = adapter.schema.model_validate(args)
        issue = get_issue(db, parsed.key, actor)
    except ValidationError:
        raise IssueError("参数无效", 422, "INVALID_INPUT") from None
    except HTTPException as error:
        raise (_reference() if error.status_code == 404 else _forbidden()) from None
    roles = _authorize(db, actor, issue, tool)
    if context and issue.project.key != context.upper():
        raise _forbidden()
    intent = _Intent(actor, issue, roles, adapter.normalize(db, issue, parsed))
    adapter.guard(db, intent)
    return intent


def _can_receive(db: Session, intent: _Intent, user: User) -> bool:
    return permissions.can_view_issue(
        user,
        intent.issue,
        intent.project,
        permissions.project_roles(
            db,
            intent.project.id,
            user,
        ),
    )


@dataclass(frozen=True)
class _Channel:
    mail: bool
    public_url: str = ""


def _channel(*, real: bool = False) -> _Channel:
    enabled = alerts.mail_configured()  # Boundary resolves only the capability before the scope.
    return _Channel(enabled, get_settings().public_url if enabled and real else "")


def _normalize(value: Any) -> Any:
    if isinstance(value, datetime):
        return utc_text(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        if not math.isfinite(value):
            raise _unsafe()
        return format(Decimal(str(value)), "f")
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_normalize(item) for item in value]
    return value


def _digest(domain: bytes, value: Any) -> str:
    return hashlib.sha256(domain + b"\0" + cjson(_normalize(value))).hexdigest()


def _columns(row, names: tuple[str, ...] | None = None) -> dict:
    return {name: getattr(row, name) for name in (names or tuple(row.__table__.columns.keys()))}


_USER_FIELDS = (
    "id",
    "username",
    "display_name",
    "created_at",
    "enabled",
    "is_admin",
    "email",
    "native_name",
    "preferences",
)


def _audience(db: Session, intent: _Intent) -> tuple[list, dict[int, bool]]:
    issue = intent.issue
    ids = issues.watcher_ids(db, issue) | {intent.actor.id}
    if "body" in intent.args:
        names = set(issues.MENTION_RE.findall(intent.args["body"]))
        ids.update(db.scalars(select(User.id).where(User.username.in_(names))))
    else:
        if intent.args.get("assignee_id"):
            ids.add(intent.args["assignee_id"])
        if scheme.applies(issue):
            ids.update(scheme.recipient_ids(db, issue))
        if software_jira.due_conflict(issue):
            snapshot = issue.software_jira_snapshot or {}
            person = software_jira.match_directory_user(db, snapshot.get("assignee"))
            if person is not None:
                ids.add(person.id)
    rows = list(db.scalars(select(User).where(User.id.in_(ids)).order_by(User.id)))
    safe = {user.id: user.enabled and _can_receive(db, intent, user) for user in rows}
    return [_columns(row, _USER_FIELDS) for row in rows], safe


@dataclass(frozen=True)
class _Forecast:
    material: dict
    target: str | None
    dates: dict[int, str | None]


def _forecast(db: Session, intent: _Intent, now: datetime) -> _Forecast | None:
    project = intent.project
    if permissions.is_ongoing(project) or not permissions.can_view_project(
        intent.actor, project, intent.roles
    ):
        return None
    open_issues = schedule_cascade._open_issues(db, project.id)
    ids = {item.id for item in open_issues}
    edges = schedule_cascade._block_edges(db, ids)
    baseline, _, _ = schedule_cascade._baseline_state(db, project, open_issues)
    slipped = schedule_cascade._due_slips(
        db,
        ids,
        since=now - timedelta(days=schedule_cascade.SLIP_LOOKBACK_DAYS),
    )
    material = {
        "open": [
            _columns(
                item,
                (
                    "id",
                    "created_at",
                    "key",
                    "status_id",
                    "lock_version",
                    "type",
                    "due_date",
                    "planned_start_date",
                    "priority",
                    "sla_state",
                    "labels",
                ),
            )
            for item in sorted(open_issues, key=lambda item: item.id)
        ],
        "edges": [_columns(edge) for edge in sorted(edges, key=lambda edge: edge.id)],
        "baseline": _columns(baseline) if baseline is not None else None,
        "slipped": sorted(slipped),
    }
    if baseline is None or any(item.due_date is None for item in open_issues):
        return _Forecast(material, None, {})
    predicted: dict[str, date | None] = {}
    result = schedule_cascade.suggest_cascade(
        db, project, as_of=now, issue_rows=open_issues, node_forecasts=predicted,
    )
    if result["data_quality"]["cycles"] or any(
        predicted.get(item.key) is None for item in open_issues
    ):
        return _Forecast(material, None, {})
    return _Forecast(
        material,
        result["forecast_target_date"],
        {item.id: _normalize(predicted[item.key]) for item in open_issues},
    )


def _schedule_impact(project: Project, before: _Forecast | None, after: _Forecast | None) -> dict:
    mode = permissions.work_mode(project)
    empty = {"target_before": None, "target_after": None, "slip_days": None, "impacted_count": None}
    if mode == "ongoing":
        return {"work_mode": mode, "status": "not_applicable", **empty}
    if before is None or after is None or not before.target or not after.target:
        return {"work_mode": mode, "status": "unavailable", **empty}
    return {
        "work_mode": mode,
        "status": "comparable",
        "target_before": before.target,
        "target_after": after.target,
        "slip_days": schedule_cascade._workday_distance(
            date.fromisoformat(before.target),
            date.fromisoformat(after.target),
            schedule_cascade._calendar(project),
        ),
        "impacted_count": sum(
            before.dates.get(key) != after.dates.get(key)
            for key in before.dates.keys() | after.dates.keys()
        ),
    }


def _approvals(db: Session, issue_id: int) -> list[ApprovalRequest]:
    return list(
        db.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.issue_id == issue_id)
            .order_by(ApprovalRequest.id)
        )
    )


def _watchers(db: Session, issue_id: int) -> list[int]:
    return list(
        db.scalars(
            select(Watcher.user_id).where(Watcher.issue_id == issue_id).order_by(Watcher.user_id)
        )
    )


def _world(
    db: Session,
    tool: str,
    intent: _Intent,
    now: datetime,
    channel: _Channel,
    audience: list,
    planning: _Forecast | None,
) -> dict:
    issue, project = intent.issue, intent.project
    policy = {
        "version": 1,
        "project": _columns(project, ("settings", "archived", "lead_id", "target_date")),
        "statuses": [
            _columns(row)
            for row in sorted(
                workflow.project_statuses(db, project.id),
                key=lambda row: row.id,
            )
        ],
        "members": [
            list(row)
            for row in db.execute(
                select(ProjectMember.user_id, ProjectMember.role)
                .where(ProjectMember.project_id == project.id)
                .order_by(ProjectMember.user_id, ProjectMember.role)
            )
        ],
        "parent": (
            _columns(parent)
            if issue.parent_id
            and (parent := db.get(Issue, issue.parent_id)) is not None
            and parent.project_id == project.id
            else None
        ),
        "children": [
            list(row)
            for row in db.execute(
                select(Issue.id, Issue.status_id, Issue.project_id)
                .where(Issue.parent_id == issue.id)
                .order_by(Issue.id)
            )
        ],
        "approvals": [_columns(row) for row in _approvals(db, issue.id)],
    }
    return {
        "action": tool,
        "actor": intent.actor.id,
        "target": {"project": _identity(project), "issue": _identity(issue)},
        "args": intent.args,
        "issue": {
            **_columns(issue),
            "machines": sorted(link.machine_id for link in issue.machine_links),
        },
        "relay": None,
        "planning": planning.material if planning else None,
        "policy": policy,
        "audience": {
            "users": audience,
            "watchers": _watchers(db, issue.id),
            "email_enabled": channel.mail,
        },
        "rule_time": {"utc_day": now.date().isoformat()},
    }


_GATES = {
    "transition_gate": ("TRANSITION_FIELDS_REQUIRED", "流转前需补齐必填项"),
    "software_pending": ("SOFTWARE_NOT_READY", "软件尚未到待上机验证"),
    "approval_required": ("APPROVAL_REQUIRED", "流转前需完成审批"),
    "open_subtasks": ("OPEN_SUBTASKS", "仍有未完成的子任务"),
    "reopen_reason": ("REOPEN_REASON_REQUIRED", "重新打开前需填写原因"),
}
_GATE_FIELDS = {
    "type",
    "priority",
    "sprint_id",
    "parent_id",
    "epic_id",
    "labels",
    "story_points",
    "machine_ids",
    "title",
    "description",
    *issues.FIELD_LABELS.keys(),
}


def _blocked(error: IssueError, project: Project) -> dict | None:
    if error.code not in _GATES:
        return None
    code, reason = _GATES[error.code]
    custom = {f"custom_fields.{field.key}" for field in profiles.profile_of(project).custom_fields}
    fields = set(error.fields) & (_GATE_FIELDS | custom)
    if error.code == "software_pending":
        fields.add("software_ready")
    if error.code == "reopen_reason":
        fields.add("reopen_reason")
    return {"allowed": False, "code": code, "reason": reason, "missing_items": sorted(fields)}


def _safe_name(name: str, fallback: str = "已授权人员") -> str:
    return name if not re.search(r"[@/\x00-\x1f\x7f]", name) else fallback


_DIFF_FIELDS = {
    "assignee_id": "负责人",
    "status_id": "状态",
    "software_owner_id": "软件负责人",
    "test_passed": "是否通过",
    "software_ready": "软件就绪",
    "update_date": "更新日期",
    "scheme_locked": "方案锁定",
    "scheme_confirmed_note": "确认稿",
    "sla_state": "SLA 状态",
    "sla_due_at": "SLA 截止时间",
    "sla_notified_level": "SLA 通知级别",
    "electrical_scheme_ok": "电气签票",
    "process_scheme_ok": "工艺签票",
    "software_scheme_ok": "软件签票",
    "electrical_scheme_by_id": "电气签票人",
    "process_scheme_by_id": "工艺签票人",
    "software_scheme_by_id": "软件签票人",
    "resolved_at": "完成状态",
}


def _display(db: Session, field: str, value: Any) -> Any:
    if field == "scheme_confirmed_note":
        return "已存在" if value else None
    if field == "resolved_at":
        return bool(value)
    if value is not None and field.endswith("_id"):
        if field == "status_id":
            return _safe_name(db.get(Status, value).name, "已授权状态")
        user = db.get(User, value)
        return _safe_name(user.display_name) if user else "已授权人员"
    return _normalize(value)


def _diffs(db: Session, before: dict, after: dict, *, tool: str) -> tuple[list, dict]:
    ignore = {"updated_at", "lock_version"}  # system bookkeeping, not a display effect
    delta = {
        key: [before[key], after[key]]
        for key in sorted(before)
        if key not in ignore and before[key] != after[key]
    }
    if "resolved_at" in delta:
        delta["resolved_at"] = [bool(value) for value in delta["resolved_at"]]
    extras = delta.pop("extra", None)
    flags = {
        software_jira.WAIT_KEY: ("software_waiting", "软件等待状态"),
        software_jira.DUE_CONFLICT_KEY: ("software_due_conflict", "软件交期冲突标记"),
    }
    public = []
    if extras is not None:
        old, new = (item or {} for item in extras)
        for key in old.keys() | new.keys():
            if old.get(key) == new.get(key):
                continue
            if key not in flags:
                raise _unsupported()
            field, label = flags[key]
            delta[field] = [old.get(key), new.get(key)]
            public.append(
                {
                    "field": field,
                    "label": label,
                    "old": bool(old.get(key)),
                    "new": "已更新" if new.get(key) else False,
                }
            )
    for field, (old, new) in delta.items():
        if field in _DIFF_FIELDS:
            public.append(
                {
                    "field": field,
                    "label": _DIFF_FIELDS[field],
                    "old": _display(db, field, old),
                    "new": _display(db, field, new),
                }
            )
        elif field not in {pair[0] for pair in flags.values()}:
            raise _unsupported()
    if tool == "add_comment":
        public.append(
            {"field": "comment", "label": "评论", "old": None, "new": "新增一条纯文本评论"}
        )
    return sorted(public, key=lambda row: row["field"]), delta


def _max_id(db: Session, model) -> int:
    return db.scalar(select(func.coalesce(func.max(model.id), 0)))


def _planned_notifications(
    db: Session,
    intent: _Intent,
    starts: tuple[int, int],
    events: dict,
    visible_before: dict[int, bool],
) -> tuple[list, list]:
    note_start, outbox_start = starts
    notes = db.execute(
        select(Notification.user_id, Notification.kind, Notification.issue_id).where(
            Notification.id > note_start,
        )
    ).all()
    if any(issue_id != intent.issue.id for _, _, issue_id in notes):
        raise _unsafe()
    outbox = dict(
        db.execute(
            select(OutboxEvent.id, OutboxEvent.kind).where(
                OutboxEvent.id > outbox_start,
            )
        )
        .all()
    )
    if outbox != {event_id: "mail" for event_id in events}:
        raise _unsafe()
    effective = sorted(
        {("in_app", uid, kind) for uid, kind, _ in notes}
        | {("email", uid, kind) for rows in events.values() for uid, kind in rows}
    )
    public = []
    for channel, uid, kind in effective:
        person = db.get(User, uid)
        if not visible_before.get(uid) or person is None or not _can_receive(db, intent, person):
            raise _unsupported()
        public.append({"recipient": "1 位已授权接收人", "channel": channel, "summary": kind})
    return public, [list(item) for item in effective]


@dataclass(frozen=True)
class _Evaluation:
    receipt: dict
    effect: str
    result: dict | None


def _evaluate(
    db: Session,
    tool: str,
    intent: _Intent,
    now: datetime,
    channel: _Channel,
    *,
    fingerprint: str | None = None,
) -> _Evaluation:
    planning = _forecast(db, intent, now)
    audience, visible = _audience(db, intent)
    world = _world(db, tool, intent, now, channel, audience, planning)
    current = _digest(b"mira.world/v1", world)
    if fingerprint is not None and fingerprint != current:
        raise _drift()
    starts = _max_id(db, Notification), _max_id(db, OutboxEvent)
    watch_before = _watchers(db, intent.issue.id)
    approvals_before = {row.id: row.status for row in _approvals(db, intent.issue.id)}
    events: dict[int, list] = {}
    db.info["delivery_mail"] = {
        "enabled": channel.mail,
        "public_url": channel.public_url,
        "events": events,
    }
    try:
        result = _ADAPTERS[tool].run(db, intent, now)
    except IssueError as error:
        verdict = _blocked(error, intent.project)
        if verdict is None:
            if error.code in {"PREVIEW_UNSUPPORTED", "PREVIEW_UNSAFE"}:
                raise
            if error.status_code == 403:
                raise _forbidden() from None
            if error.status_code in {400, 422}:
                raise IssueError("参数不符合问题模板规则", 422, "INVALID_INPUT") from None
            raise _unsafe() from None
        result, public, notices, delta, effective = None, [], [], {}, []
        watchers, approval_changes = [], []
        impact = _schedule_impact(intent.project, None, None)
    else:
        db.flush()
        public, delta = _diffs(
            db,
            world["issue"],
            _columns(intent.issue)
            | {
                "machines": sorted(link.machine_id for link in intent.issue.machine_links),
            },
            tool=tool,
        )
        notices, effective = _planned_notifications(db, intent, starts, events, visible)
        watchers = sorted(set(_watchers(db, intent.issue.id)) - set(watch_before))
        approval_changes = [
            row.id
            for row in _approvals(db, intent.issue.id)
            if approvals_before.get(row.id) != row.status
        ]
        if watchers:
            public.append(
                {
                    "field": "watchers",
                    "label": "关注者",
                    "old": None,
                    "new": f"新增 {len(watchers)} 位关注者",
                }
            )
        if approval_changes:
            public.append(
                {
                    "field": "approvals",
                    "label": "审批请求",
                    "old": "待审批",
                    "new": f"取消 {len(approval_changes)} 条请求",
                }
            )
        impact = _schedule_impact(intent.project, planning, _forecast(db, intent, now))
        verdict = {"allowed": True, "code": "OK", "reason": "可以确认", "missing_items": []}
    finally:
        db.info.pop("delivery_mail", None)
    receipt = {
        "simulated_at": utc_text(now),
        "fingerprint_version": VERSION,
        "world_fingerprint": current,
        "status": "ready" if verdict["allowed"] else "blocked",
        "can_confirm": verdict["allowed"],
        "field_diffs": sorted(public, key=lambda row: row["field"]),
        "gate_verdict": verdict,
        "planned_notifications": notices,
        "schedule_impact": impact,
    }
    effect = _digest(
        b"mira.effect/v1",
        {
            "gate": [verdict["code"], verdict["missing_items"]],
            "delta": delta,
            "notifications": effective,
            "watchers": watchers,
            "approvals": approval_changes,
            "schedule": impact,
            "result": result,
        },
    )
    return _Evaluation(receipt, effect, result)


@dataclass(frozen=True)
class _Draft:
    frozen: dict
    summary: str
    evaluation: _Evaluation


def _draft(tool: str, intent: _Intent, result: _Evaluation) -> _Draft:
    return _Draft(
        {
            "target": {"issue": _identity(intent.issue), "project": _identity(intent.project)},
            "_delivery_scope": {"project_id": intent.project.id, "issue_id": intent.issue.id},
            "args": intent.args,
        },
        f"{_ADAPTERS[tool].summary}：{intent.issue.key}",
        result,
    )


def _store(db: Session, actor_id: int, tool: str, draft: _Draft) -> AgentAction:
    action = AgentAction(
        user_id=actor_id,
        tool=tool,
        args=draft.frozen,
        status="pending",
        summary=draft.summary,
        result={"receipt": draft.evaluation.receipt, "effect_digest": draft.evaluation.effect},
    )
    db.add(action)
    db.flush()
    return action


def propose(
    source: Session, actor_id: int, tool: str, args: dict, context: str | None
) -> AgentAction:
    if tool not in _ADAPTERS or _engine(source).dialect.name not in {"sqlite", "postgresql"}:
        raise _unsupported()
    channel = _channel()
    with rollback_session(source) as db:
        intent = _new_intent(db, actor_id, tool, args, context)
        draft = _draft(tool, intent, _evaluate(db, tool, intent, utcnow(), channel))
    with _decision_session(source) as db:
        action = _store(db, actor_id, tool, draft)
        frozen_intent(db, action, actor_id)  # recheck authorization before publishing a card
        db.commit()
        db.expunge(action)
        return action


def frozen_intent(db: Session, action: AgentAction, actor_id: int) -> _Intent:
    receipt = (action.result or {}).get("receipt")
    effect = (action.result or {}).get("effect_digest")
    if (
        action.tool not in _ADAPTERS
        or not isinstance(receipt, dict)
        or receipt.get("fingerprint_version") != VERSION
        or not isinstance(effect, str)
        or re.fullmatch(r"[a-f0-9]{64}", effect) is None
        or not isinstance(receipt.get("world_fingerprint"), str)
        or re.fullmatch(r"[a-f0-9]{64}", receipt["world_fingerprint"]) is None
    ):
        raise _required()
    try:
        scope = action.args["target"]
        issue_id, _, _ = scope["issue"]
        args = action.args["args"]
    except (KeyError, TypeError, ValueError):
        raise _required() from None
    actor = _actor(db, actor_id)
    issue = db.get(Issue, issue_id)
    if (
        issue is None
        or _identity(issue) != scope["issue"]
        or _identity(issue.project) != scope["project"]
    ):
        raise _reference()
    roles = _authorize(db, actor, issue, action.tool)
    return _Intent(actor, issue, roles, args)


def _pick(value: dict, keys: str) -> dict:
    return {key: value[key] for key in keys.split() if key in value}


def card_receipt(action: AgentAction) -> dict:
    stored = action.result["receipt"]
    receipt = _pick(stored, "simulated_at fingerprint_version world_fingerprint status can_confirm")
    receipt["field_diffs"] = [_pick(item, "field label old new") for item in stored["field_diffs"]]
    receipt["gate_verdict"] = _pick(stored["gate_verdict"], "allowed code reason missing_items")
    receipt["planned_notifications"] = [
        _pick(item, "recipient channel summary") for item in stored["planned_notifications"]
    ]
    receipt["schedule_impact"] = _pick(
        stored["schedule_impact"],
        "work_mode status target_before target_after slip_days impacted_count",
    )
    return receipt


def card_result(action: AgentAction) -> dict | None:
    bag = action.result or {}
    if action.status == "done" and isinstance(output := bag.get("output"), dict):
        return _pick(output, "key changed")
    if action.status == "failed" and bag.get("decision") == "gate_blocked":
        return {"error": "gate_blocked"}
    return None


def _ledger(db: Session, action: AgentAction, intent: _Intent, outcome: str, code: str) -> None:
    from .ledger import append

    event_type = {
        "confirmed": "agent_confirmed",
        "rejected": "agent_rejected",
        "denied": "gate_denied",
    }
    append(
        db,
        intent.project,
        event_type[outcome],
        {
            "kind": "product",
            "action": action.tool,
            "outcome": outcome,
            "code": code,
            "action_id": action.id,
            "receipt_digest": hashlib.sha256(cjson(card_receipt(action))).hexdigest(),
        },
        issue_key=intent.issue.key,
        actor_name=_safe_name(intent.actor.display_name, "已授权操作者"),
    )


@contextmanager
def _decision_session(source: Session) -> Iterator[_RunnerSession]:
    try:
        with _physical_session(_engine(source), settle=True) as db:
            yield db
    except IssueError:
        raise
    except OperationalError as error:
        if getattr(error.orig, "sqlite_errorcode", 0) & 0xFF in {5, 6}:
            raise _drift() from None
        if getattr(error.orig, "sqlstate", None) in {"40001", "40P01", "55P03"}:
            raise _drift() from None
        raise _unsafe() from None
    except Exception:
        raise _unsafe() from None


def _fence_decision(db: Session, action: AgentAction, actor_id: int) -> AgentAction:
    """Serialize PostgreSQL settlement on project -> issue -> action rows."""
    bind = db.get_bind()
    dialect = bind.engine.dialect.name if isinstance(bind, Connection) else bind.dialect.name
    if dialect != "postgresql":
        return action
    scope = action.args.get("_delivery_scope") if isinstance(action.args, dict) else None
    ids = (scope.get("project_id"), scope.get("issue_id")) if isinstance(scope, dict) else ()
    if not (len(ids) == 2 and all(type(value) is int for value in ids)):
        try:
            target = action.args["target"]
            ids = (target["project"][0], target["issue"][0])
        except (KeyError, TypeError, IndexError):
            raise _required() from None
    project_id, issue_id = ids
    from .ledger import lock_project_write

    try:
        lock_project_write(db, project_id)
    except NoResultFound:
        raise _reference() from None
    issue = db.scalar(
        select(Issue)
        .where(Issue.id == issue_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if issue is None or issue.project_id != project_id:
        raise _reference()
    locked = db.scalar(
        select(AgentAction)
        .where(AgentAction.id == action.id, AgentAction.user_id == actor_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None:
        raise IssueError("操作不存在", 404, "NOT_FOUND")
    return locked


def owned_action(db: Session, action_id: int, actor_id: int) -> AgentAction:
    action = db.get(AgentAction, action_id)
    if action is None or action.user_id != actor_id:
        raise IssueError("操作不存在", 404, "NOT_FOUND")
    return action


class _GateBlocked(Exception):
    def __init__(self, fields: list[str]):
        self.fields = fields


def decide(
    source: Session, action_id: int, actor_id: int, command: str
) -> tuple[AgentAction, dict | None]:
    channel = _channel(real=command == "confirm") if command != "reject" else _Channel(False)
    with _decision_session(source) as db:
        action = owned_action(db, action_id, actor_id)
        action = _fence_decision(db, action, actor_id)
        intent = frozen_intent(db, action, actor_id)
        previous = action.result
        if command == "confirm" and action.status == "done":
            return action, card_result(action)
        if command == "reject" and action.status == "rejected":
            return action, None
        now = utcnow()
        if command == "repreview":
            if next_id := previous.get("superseded_by"):
                replacement = owned_action(db, next_id, actor_id)
                frozen_intent(db, replacement, actor_id)
                return replacement, None
            if not (action.status == "pending" or previous.get("decision") == "gate_blocked"):
                raise _decided()
            with _savepoint(db, preview=True):
                _ADAPTERS[action.tool].guard(db, intent)
                draft = _draft(
                    action.tool, intent, _evaluate(db, action.tool, intent, now, channel)
                )
            replacement = _store(db, actor_id, action.tool, draft)
            action.result = {**previous, "superseded_by": replacement.id}
            action.status = "failed"
            action.decided_at = now
            db.commit()
            return replacement, None
        if action.status != "pending":
            raise _decided()
        if command == "reject":
            action.status = "rejected"
            action.decided_at = now
            _ledger(db, action, intent, "rejected", "USER_REJECTED")
            db.commit()
            return action, None
        if command != "confirm":
            raise _unsafe()
        try:
            with _savepoint(db, preview=previous["receipt"]["status"] == "blocked"):
                try:
                    _ADAPTERS[action.tool].guard(db, intent)
                except IssueError as error:
                    if error.status_code in {403, 404}:
                        raise
                    raise _drift() from None
                try:
                    outcome = _evaluate(
                        db,
                        action.tool,
                        intent,
                        now,
                        channel,
                        fingerprint=previous["receipt"]["world_fingerprint"],
                    )
                except IssueError as error:
                    if error.code == "PREVIEW_UNSUPPORTED":
                        raise _drift() from None
                    raise
                if outcome.effect != previous["effect_digest"]:
                    raise _drift()
                if not outcome.receipt["can_confirm"]:
                    raise _GateBlocked(outcome.receipt["gate_verdict"]["missing_items"])
        except _GateBlocked as blocked:
            action.status = "failed"
            action.result = {**previous, "decision": "gate_blocked"}
            action.decided_at = now
            _ledger(db, action, intent, "denied", previous["receipt"]["gate_verdict"]["code"])
            db.commit()
            raise IssueError(
                "流转仍受门禁阻塞", 409, "gate_blocked", fields=blocked.fields
            ) from None
        action.status = "done"
        action.result = {**previous, "output": outcome.result}
        action.decided_at = now
        _ledger(db, action, intent, "confirmed", "OK")
        db.commit()
        return action, outcome.result
