from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Issue, Project
from ..services import permissions
from ..services.delivery_advance import AdvanceInput, advance
from ..services.delivery_loop import project_loop
from ..services.delivery_metrics import metrics
from ..services.delivery_sim import ISSUE_KEY, PROJECT_KEY, SimulationInput, simulate
from ..services.delivery_snapshot import read_snapshot
from ..services.issues import IssueError


def _response(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "private, no-store"})


def _error(status: int, code: str, detail: str, fields: list[str] | None = None) -> JSONResponse:
    return _response(
        {"detail": detail, "code": code, "fields": fields or [], "result": None}, status
    )


class DeliveryRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                fields = sorted(
                    {
                        str(item["loc"][1])
                        for item in error.errors()
                        if len(item["loc"]) > 1 and isinstance(item["loc"][1], str)
                    }
                )
                return _error(422, "INVALID_REQUEST", "请求格式无效", fields)
            except IssueError as error:
                return _error(
                    error.status_code, error.code or "DELIVERY_ERROR", error.message, error.fields
                )
            except HTTPException as error:
                code = {
                    401: "UNAUTHENTICATED",
                    403: "PROJECT_VIEW_FORBIDDEN",
                    404: "ISSUE_NOT_FOUND",
                }.get(error.status_code, "DELIVERY_ERROR")
                return _error(error.status_code, code, error.detail)
            except SQLAlchemyError:
                return _error(503, "DELIVERY_UNAVAILABLE", "暂时无法读取交付数据")

        return handle


router = APIRouter(prefix="/api", tags=["delivery"], route_class=DeliveryRoute)


@router.post("/projects/{key}/simulate-schedule")
def simulate_schedule(
    key: str, body: SimulationInput, request: Request, db: Session = Depends(get_db)
) -> JSONResponse:
    actor = current_user(request, db)
    try:
        return _response(simulate(db, actor.id, key, body))
    except SQLAlchemyError:
        return _error(503, "SIMULATION_UNAVAILABLE", "暂时无法完成排期模拟")


def _project(db, key, actor):
    project = db.scalar(select(Project).where(Project.key == key))
    if project is None:
        raise IssueError("项目不存在", 404, "PROJECT_NOT_FOUND")
    roles = permissions.project_roles(db, project.id, actor)
    if not permissions.can_view_project(actor, project, roles):
        raise IssueError("仅项目成员可以查看此项目", 403, "PROJECT_VIEW_FORBIDDEN")
    return project, roles


def _issue(db, key, actor):
    issue = db.scalar(select(Issue).where(Issue.key == key))
    if issue is None:
        raise IssueError("问题不存在", 404, "ISSUE_NOT_FOUND")
    roles = permissions.project_roles(db, issue.project_id, actor)
    if not permissions.can_view_issue(actor, issue, issue.project, roles):
        raise IssueError("没有权限查看此问题", 403, "ISSUE_VIEW_FORBIDDEN")
    if not permissions.can_view_project(actor, issue.project, roles):
        raise IssueError("仅项目成员可以查看此项目", 403, "PROJECT_VIEW_FORBIDDEN")
    return issue, roles


def _key(raw, pattern):
    value = raw.upper()
    if not raw.isascii() or not pattern.fullmatch(value):
        raise IssueError("编号格式无效", 422, "INVALID_REQUEST", fields=["key"])
    return value


def _read_request(request):
    if (
        request.query_params
        or request.headers.get("content-length", "0") != "0"
        or request.headers.get("transfer-encoding")
    ):
        raise IssueError("不接受查询参数或请求体", 422, "INVALID_REQUEST")


@router.get("/issues/{key}/delivery-loop")
def delivery_loop(key: str, request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    _read_request(request)
    key = _key(key, ISSUE_KEY)
    with read_snapshot(db) as reader:
        actor = current_user(request, reader)
        issue, roles = _issue(reader, key, actor)
        return _response(project_loop(reader, issue, actor, roles))


@router.post("/issues/{key}/delivery-loop/advance")
def advance_delivery(
    key: str, body: AdvanceInput, request: Request, db: Session = Depends(get_db)
) -> JSONResponse:
    if request.query_params:
        raise IssueError("不接受查询参数", 422, "INVALID_REQUEST")
    key = _key(key, ISSUE_KEY)
    if body.dry_run:
        with read_snapshot(db) as reader:
            actor = current_user(request, reader)
            issue, _ = _issue(reader, key, actor)
            result, status = advance(reader, issue, actor, body)
    else:
        actor = current_user(request, db)
        issue, _ = _issue(db, key, actor)
        result, status = advance(db, issue, actor, body)
    if status == 409:
        reason = result["reasons"][0]
        return _response(
            {
                "detail": reason["message"],
                "code": reason["code"],
                "fields": reason["fields"],
                "result": result,
            },
            status,
        )
    return _response(result, status)


@router.get("/projects/{key}/delivery-metrics")
def delivery_metrics(key: str, request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    _read_request(request)
    key = _key(key, PROJECT_KEY)
    with read_snapshot(db) as reader:
        actor = current_user(request, reader)
        project, roles = _project(reader, key, actor)
        return _response(metrics(reader, project, actor, roles))
