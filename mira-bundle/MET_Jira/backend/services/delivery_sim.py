from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from ..db import utcnow
from ..models import Issue, Project, User
from ..serialize import iso
from . import permissions
from . import schedule_cascade as cascade
from .canonical import utc_text
from .delivery_snapshot import read_snapshot
from .issues import IssueError

PROJECT_KEY = re.compile(r"[A-Z][A-Z0-9]{1,9}")
ISSUE_KEY = re.compile(r"[A-Z][A-Z0-9]{1,9}-[1-9][0-9]{0,20}")
SOFTWARE_KEY = re.compile(r"[A-Z][A-Z0-9]{1,15}-[1-9][0-9]{0,11}")


class SimulationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_key: StrictStr | None = None
    software_jira_key: StrictStr | None = None
    shift_days: Annotated[StrictInt, Field(ge=-366, le=366)] | None = None
    new_due_date: StrictStr | None = None

    @field_validator("issue_key", "software_jira_key")
    @classmethod
    def validate_key(cls, value: str | None, info) -> str:
        if value is None:
            raise ValueError("Key cannot be null")
        is_issue = info.field_name == "issue_key"
        key = (value if is_issue else value.strip()).upper()
        if not (ISSUE_KEY if is_issue else SOFTWARE_KEY).fullmatch(key):
            raise ValueError("Invalid key")
        return key

    @field_validator("new_due_date")
    @classmethod
    def validate_date(cls, value: str | None) -> str:
        if value is None or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected an ISO date")
        return value

    @field_validator("shift_days")
    @classmethod
    def validate_shift(cls, value: int | None) -> int:
        if not value:
            raise ValueError("Expected a nonzero shift")
        return value

    @model_validator(mode="after")
    def validate_shape(self):
        if (self.issue_key is None) == (self.software_jira_key is None):
            raise ValueError("Select exactly one issue reference")
        if (self.shift_days is None) == (self.new_due_date is None):
            raise ValueError("Select exactly one due-date change")
        return self


def visible_open_issues(db: Session, project: Project, user: User, roles: set[str]) -> list[Issue]:
    return [
        issue
        for issue in cascade._open_issues(db, project.id)
        if permissions.can_view_issue(user, issue, project, roles)
    ]


def _distance(before: date | None, after: date | None, calendar) -> int | None:
    if before is None or after is None:
        return None
    return cascade._workday_distance(before, after, calendar)


def _issue(
    db: Session, project: Project, actor: User, roles: set[str], body: SimulationInput
) -> Issue:
    lookup = (
        Issue.key == body.issue_key
        if body.issue_key
        else (func.upper(func.trim(Issue.software_jira_key)) == body.software_jira_key)
    )
    rows = db.scalars(select(Issue).where(Issue.project_id == project.id, lookup))
    candidates = []
    for row in rows:
        if permissions.can_view_issue(actor, row, project, roles):
            candidates.append(row)
            if len(candidates) == 2:
                raise IssueError("关联软件单对应多个可见问题", 409, "SIMULATION_AMBIGUOUS")
    if not candidates:
        raise IssueError("问题不存在", 404, "ISSUE_NOT_FOUND")
    return candidates[0]


def _impacts(issue_key, before_nodes, after_nodes, after, cycle_keys, calendar):
    graph: dict[str, set[str]] = defaultdict(set)
    for edge in after["edges"]:
        start, end = edge["source_key"], edge["target_key"]
        if start not in cycle_keys and end not in cycle_keys:
            graph[start].add(end)
    reachable, queue = {issue_key}, [issue_key]
    while queue:
        for item in graph[queue.pop()] - reachable:
            reachable.add(item)
            queue.append(item)
    result = []
    for key in sorted(reachable - {issue_key}):
        first, second = before_nodes.get(key), after_nodes.get(key)
        if first != second:
            result.append(
                {
                    "issue_key": key,
                    "forecast_before": iso(first),
                    "forecast_after": iso(second),
                    "delta_days": _distance(first, second, calendar),
                }
            )
    return result


def _priorities(issue_key, impacted, after):
    rows = {row["key"]: row for row in after["suggestions"]}
    reasons = {}
    for item in impacted:
        key = item["issue_key"]
        if (item["delta_days"] or 0) > 0 and key in rows:
            for predecessor in rows[key]["constraining_predecessors"]:
                reasons[predecessor] = "CRITICAL_PREDECESSOR"
            reasons[issue_key] = "SHIFT_SOURCE"
    ordered = sorted(
        reasons,
        key=lambda key: (
            -rows.get(key, {}).get("urgency_score", 0),
            -rows.get(key, {}).get("depth", 0),
            key,
        ),
    )
    return [{"issue_key": key, "reason_code": reasons[key]} for key in ordered[:3]]


def simulate(db: Session, actor_id: int, project_key: str, body: SimulationInput) -> dict[str, Any]:
    if not PROJECT_KEY.fullmatch(project_key.upper()):
        raise IssueError("项目编号格式无效", 422, "INVALID_REQUEST", fields=["key"])
    with read_snapshot(db) as reader:
        actor = reader.get(User, actor_id)
        if actor is None or not actor.enabled:
            raise IssueError("账号不可用", 401, "UNAUTHENTICATED")
        project = reader.scalar(select(Project).where(Project.key == project_key.upper()))
        if project is None:
            raise IssueError("项目不存在", 404, "PROJECT_NOT_FOUND")
        roles = permissions.project_roles(reader, project.id, actor)
        if not permissions.can_view_project(actor, project, roles):
            raise IssueError("仅项目成员可以查看此项目", 403, "PROJECT_VIEW_FORBIDDEN")
        issue = _issue(reader, project, actor, roles, body)
        clock = utcnow()
        base = {
            "project_key": project.key,
            "issue_key": issue.key,
            "work_mode": permissions.work_mode(project),
            "scope": "visible_project_graph",
            "as_of": utc_text(clock),
        }
        if permissions.is_ongoing(project):
            return {
                **base,
                "status": "not_applicable",
                "baseline_mode": "disabled",
                "baseline_version": None,
                "project_target_date": None,
                "due_before": None,
                "due_after": None,
                "target_before": None,
                "target_after": None,
                "delta_days": None,
                "impacted_issues": [],
                "priority_options": [],
                "warning_codes": [],
            }

        visible = visible_open_issues(reader, project, actor, roles)
        if issue not in visible:
            raise IssueError("不支持模拟该问题", 409, "SIMULATION_UNSUPPORTED")
        old = issue.due_date
        if old is None:
            raise IssueError("请先填写计划截止日", 409, "SIMULATION_DUE_REQUIRED")
        try:
            new = (
                date.fromisoformat(body.new_due_date)
                if body.new_due_date is not None
                else old + timedelta(days=body.shift_days)
            )
        except OverflowError:
            raise IssueError("模拟截止日超出范围", 422, "INVALID_REQUEST") from None
        if new < clock.date() or abs((new - old).days) > 366:
            raise IssueError("模拟截止日超出范围", 422, "INVALID_REQUEST")
        before_nodes: dict[str, date | None] = {}
        after_nodes: dict[str, date | None] = {}
        try:
            calendar = cascade._calendar(project)
            before = cascade.suggest_cascade(
                reader,
                project,
                as_of=clock,
                issue_rows=visible,
                node_forecasts=before_nodes,
            )
            cycle_keys = {key for cycle in before["data_quality"]["cycles"] for key in cycle}
            if issue.key in cycle_keys:
                raise IssueError("所选问题处于依赖环中", 409, "SIMULATION_CYCLE")
            savepoint = reader.begin_nested()
            try:
                set_committed_value(issue, "due_date", new)
                after = cascade.suggest_cascade(
                    reader,
                    project,
                    as_of=clock,
                    issue_rows=visible,
                    node_forecasts=after_nodes,
                )
            finally:
                set_committed_value(issue, "due_date", old)
                savepoint.rollback()
            impacted = _impacts(issue.key, before_nodes, after_nodes, after, cycle_keys, calendar)
            start = cascade._parse_date(before["forecast_target_date"])
            end = cascade._parse_date(after["forecast_target_date"])
            delta = _distance(start, end, calendar)
        except (TypeError, ValueError, OverflowError, RecursionError) as error:
            raise IssueError("暂时无法完成排期模拟", 503, "SIMULATION_UNAVAILABLE") from error
        warnings = [
            code
            for code, enabled in (
                ("SHADOW_BASELINE", before["baseline_mode"] == "shadow"),
                ("GRAPH_HAS_CYCLES", bool(cycle_keys)),
                ("MISSING_PLAN_DATES", bool(before["data_quality"]["missing_due_keys"])),
                ("FORECAST_UNAVAILABLE", delta is None),
            )
            if enabled
        ]
        return {
            **base,
            "status": "simulated",
            "baseline_mode": before["baseline_mode"],
            "baseline_version": before["baseline_version"],
            "project_target_date": before["target_date"],
            "due_before": iso(old),
            "due_after": iso(new),
            "target_before": iso(start),
            "target_after": iso(end),
            "delta_days": delta,
            "impacted_issues": impacted,
            "priority_options": _priorities(issue.key, impacted, after),
            "warning_codes": warnings,
        }
