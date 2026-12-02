from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import check_project, current_user
from ..models import DeliveryLedgerEntry, Project, User
from ..services import delivery_tokens, ledger
from ..services.canonical import utc_text
from ..services.delivery_snapshot import read_snapshot

router = APIRouter(prefix="/api/projects/{key}/ledger", tags=["delivery ledger"])
_NO_STORE = {"Cache-Control": "private, no-store"}
_CURSOR = "mira.ledger-cursor/v1"
_PROJECT_KEY = re.compile(r"[A-Za-z][A-Za-z0-9]{1,15}")


def _response(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=_NO_STORE)


def _error(status: int, code: str, detail: str, fields: list[str] | None = None) -> JSONResponse:
    return _response(
        {"detail": detail, "code": code, "fields": fields or [], "result": None}, status
    )


def _scope(db: Session, request: Request, key: str) -> tuple[User, Project]:
    user = current_user(request, db)
    if not _PROJECT_KEY.fullmatch(key):
        raise HTTPException(422, "项目编号格式无效")
    project = db.scalar(select(Project).where(Project.key == key.upper()))
    if project is None:
        raise HTTPException(404, "项目不存在")
    check_project(db, project, user, need="view")
    check_project(db, project, user, need="admin")
    return user, project


def _scope_error(exc: HTTPException) -> JSONResponse:
    codes = {401: "UNAUTHENTICATED", 403: "LEDGER_SCOPE_FORBIDDEN", 404: "PROJECT_NOT_FOUND",
             422: "INVALID_REQUEST"}
    return _error(exc.status_code, codes[exc.status_code], exc.detail,
                  ["key"] if exc.status_code == 422 else None)


@router.get("")
def list_entries(
    request: Request,
    key: str,
    limit: Annotated[str, Query()] = "50",
    cursor: Annotated[str | None, Query()] = None,
    db: Session = Depends(get_db),
) -> JSONResponse:
    try:
        with read_snapshot(db) as reader:
            actor, project = _scope(reader, request, key)
            params = [name for name, _ in request.query_params.multi_items()]
            if set(params) - {"limit", "cursor"} or len(params) != len(set(params)):
                return _error(422, "INVALID_REQUEST", "分页参数无效")
            if (
                not limit.isascii()
                or not limit.isdecimal()
                or len(limit) > 3
                or not 1 <= int(limit) <= 100
            ):
                return _error(422, "INVALID_REQUEST", "分页参数无效", ["limit"])
            cap = int(limit)
            stmt = select(DeliveryLedgerEntry).where(*ledger.partition(project))
            identity = {
                "actor": actor.id,
                "project": project.id,
                "created": utc_text(project.created_at),
            }
            if cursor is None:
                last = ledger.head(reader, project)
                head_seq = last.seq if last else 0
                head_hash = last.entry_hash if last else ledger.GENESIS
            else:
                try:
                    claims = delivery_tokens.unseal(_CURSOR, cursor)
                    if any(claims.get(field) != expected for field, expected in identity.items()):
                        raise ValueError("Cursor belongs to another scope")
                    head_seq, head_hash, anchor = claims["seq"], claims["hash"], claims["anchor"]
                    if (
                        type(anchor) is not int
                        or type(head_seq) is not int
                        or not 0 < anchor <= head_seq
                        or not ledger.is_hash(head_hash)
                    ):
                        raise ValueError("Invalid cursor boundary")
                except (ValueError, KeyError):
                    return _error(422, "INVALID_REQUEST", "分页游标无效", ["cursor"])
                last = reader.scalar(stmt.where(DeliveryLedgerEntry.seq == head_seq))
                if last is None or last.entry_hash != head_hash:
                    return _error(409, "LEDGER_SNAPSHOT_CHANGED", "证据链快照已变化，请重新读取")
                stmt = stmt.where(DeliveryLedgerEntry.seq < anchor)
            if not ledger.is_hash(head_hash):
                return _error(409, "LEDGER_SNAPSHOT_CHANGED", "证据链头部无效，请校验证据链")
            rows = reader.scalars(
                stmt.where(DeliveryLedgerEntry.seq <= head_seq)
                .order_by(
                    DeliveryLedgerEntry.seq.desc(),
                )
                .limit(cap + 1)
            ).all()
            entries = [ledger.public_entry(row) for row in rows[:cap]]
            next_cursor = (
                delivery_tokens.seal(
                    _CURSOR,
                    {
                        **identity,
                        "seq": head_seq,
                        "hash": head_hash,
                        "anchor": rows[cap - 1].seq,
                    },
                )
                if len(rows) > cap
                else None
            )
            return _response(
                {
                    "project_key": project.key,
                    "snapshot": {"head_seq": head_seq, "head_hash": head_hash},
                    "entries": entries,
                    "next_cursor": next_cursor,
                }
            )
    except HTTPException as exc:
        return _scope_error(exc)
    except (SQLAlchemyError, ValueError):
        return _error(503, "LEDGER_VERIFY_UNAVAILABLE", "暂时无法读取证据链")


@router.get("/verify")
def verify_entries(request: Request, key: str, db: Session = Depends(get_db)) -> JSONResponse:
    try:
        with read_snapshot(db) as reader:
            _, project = _scope(reader, request, key)
            if request.query_params:
                return _error(422, "INVALID_REQUEST", "校验接口不接受查询参数")
            return _response(ledger.verify(reader, project))
    except HTTPException as exc:
        return _scope_error(exc)
    except (SQLAlchemyError, ValueError):
        return _error(503, "LEDGER_VERIFY_UNAVAILABLE", "暂时无法校验证据链")
