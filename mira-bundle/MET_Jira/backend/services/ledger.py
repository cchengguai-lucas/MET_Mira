from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import utcnow
from ..models.ledger import DeliveryLedgerEntry
from ..models.project import Project
from .canonical import cjson, utc_text

GENESIS = "0" * 64
_HEX = re.compile(r"[a-f0-9]{64}")
_SHA = re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}")
_CODE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
DOMAINS = ("electrical", "process", "software")
META_PATHS = {
    "A": ("1B", "01-prd-architecture.md"),
    "B": ("2", "02-backend-handoff.md"),
    "C": ("3", "03-frontend-handoff.md"),
    "D": ("4", "04-qa-delivery-report.md"),
}
META_PREFIX = "mira-bundle/MET_Jira/docs/deliver/"


def is_hash(value: object) -> bool:
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _positive(value: object) -> bool:
    return type(value) is int and 0 < value <= 9_007_199_254_740_991


def _code(value: object) -> bool:
    return isinstance(value, str) and _CODE.fullmatch(value) is not None


def _plain(value: object, limit: int) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value == value.strip()
        and all(not unicodedata.category(c).startswith("C") for c in value)
    )


def _day(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _meta_valid(payload: dict[str, Any]) -> bool:
    if (
        set(payload)
        != {
            "kind",
            "phase",
            "role",
            "path",
            "commit_sha",
            "upstream_commit_sha",
            "document_sha256",
            "upstream_document_sha256",
            "test_facts",
        }
        or payload["kind"] != "build"
    ):
        return False
    role = payload["role"]
    if not isinstance(role, str) or role not in META_PATHS:
        return False
    phase, path = META_PATHS[role]
    facts = payload["test_facts"]
    if not (
        payload["phase"] == phase
        and payload["path"] == META_PREFIX + path
        and all(
            isinstance(payload[k], str) and _SHA.fullmatch(payload[k])
            for k in ("commit_sha", "upstream_commit_sha")
        )
        and is_hash(payload["document_sha256"])
        and is_hash(payload["upstream_document_sha256"])
        and isinstance(facts, list)
        and 0 < len(facts) <= 24
    ):
        return False
    checks = []
    for fact in facts:
        if not (
            isinstance(fact, dict)
            and set(fact) == {"check", "status", "summary"}
            and _plain(fact["check"], 100)
            and _plain(fact["summary"], 200)
            and fact["status"] in ("passed", "failed", "not_run")
        ):
            return False
        checks.append(fact["check"])
    return checks == sorted(set(checks))


def _product_valid(event: str, payload: dict[str, Any], issue_key: str | None) -> bool:
    if payload.get("kind") != "product":
        return False
    action_fields = {"kind", "action", "outcome"}
    outcomes = {
        "agent_confirmed": "confirmed",
        "agent_rejected": "rejected",
        "gate_denied": "denied",
    }
    if event in outcomes:
        return (
            set(payload) == action_fields | {"code", "action_id", "receipt_digest"}
            and payload["outcome"] == outcomes[event]
            and _code(payload["code"])
            and _code(payload["action"])
            and (payload["action_id"] is None or _positive(payload["action_id"]))
            and (payload["receipt_digest"] is None or is_hash(payload["receipt_digest"]))
            and (issue_key is not None or payload["action"] == "create_issue")
        )
    if issue_key is None:
        return False
    if event in ("handoff_advanced", "software_snapshot_synced"):
        shared = action_fields | {"issue_version"}
        if not (
            _positive(payload.get("issue_version"))
            and _code(payload.get("action"))
            and payload.get("outcome") in ("applied", "partial")
        ):
            return False
        if event == "handoff_advanced":
            keys = ("from_status_id", "to_status_id")
            return set(payload) == shared | set(keys) and all(
                payload[k] is None or _positive(payload[k]) for k in keys
            )
        return (
            set(payload) == shared | {"snapshot_digest", "ready"}
            and is_hash(payload["snapshot_digest"])
            and (payload["ready"] is None or type(payload["ready"]) is bool)
        )
    if event == "scheme_reviewed":
        affected = payload.get("affected_domains")
        return (
            set(payload) == {"kind", "review_kind", "changed", "affected_domains"}
            and payload["review_kind"] in ("wording", "scheme", "logic", "failed")
            and type(payload["changed"]) is bool
            and payload["changed"] == (payload["review_kind"] != "wording")
            and isinstance(affected, list)
            and affected == [d for d in DOMAINS if d in affected]
        )
    if event == "cascade_applied":
        return (
            set(payload) == {"kind", "batch_id", "baseline_version", "due_date", "priority"}
            and isinstance(payload["batch_id"], str)
            and re.fullmatch(r"[a-f0-9]{32}", payload["batch_id"]) is not None
            and (payload["baseline_version"] is None or _positive(payload["baseline_version"]))
            and (payload["due_date"] is None or _day(payload["due_date"]))
            and (payload["priority"] is None or _code(payload["priority"]))
        )
    return False


def _validate(row: dict[str, Any]) -> None:
    event, payload, issue_key = row["event_type"], row["payload_json"], row["issue_key"]
    valid = (
        _positive(row["project_id"])
        and _positive(row["seq"])
        and _plain(row["project_key"], 16)
        and (issue_key is None or _plain(issue_key, 48))
        and (row["actor_name"] is None or _plain(row["actor_name"], 200))
        and isinstance(payload, dict)
        and len(cjson(payload)) <= 8192
        and (
            issue_key is None and _meta_valid(payload)
            if event == "meta_agent_handoff"
            else _product_valid(event, payload, issue_key)
        )
    )
    if not valid:
        raise ValueError("Invalid delivery ledger entry")


def entry_hash(previous: str, row: dict[str, Any]) -> str:
    if not is_hash(previous):
        raise ValueError("Invalid delivery ledger predecessor")
    return hashlib.sha256(bytes.fromhex(previous) + b"mira.ledger/v1\0" + cjson(row)).hexdigest()


def lock_project_write(db: Session, project_id: int) -> None:
    if db.info.get("delivery_preview"):
        raise RuntimeError("Delivery ledger is disabled during preview")
    conn = db.connection()
    stmt = select(Project.id).where(Project.id == project_id)
    if conn.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    elif conn.dialect.name == "sqlite":
        if not conn.connection.driver_connection.in_transaction:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            # A deferred transaction must obtain the write lock before reading the head.
            conn.exec_driver_sql("UPDATE projects SET id = id WHERE id = ?", (project_id,))
    else:
        raise RuntimeError("Unsupported ledger database")
    db.scalars(stmt).one()


def partition(project: Project):
    return (
        DeliveryLedgerEntry.project_id == project.id,
        DeliveryLedgerEntry.project_created_at == project.created_at,
    )


def head(db: Session, project: Project) -> DeliveryLedgerEntry | None:
    return db.scalar(
        select(DeliveryLedgerEntry)
        .where(*partition(project))
        .order_by(
            DeliveryLedgerEntry.seq.desc(),
        )
        .limit(1)
    )


def append(
    db: Session,
    project: Project,
    event_type: str,
    payload: dict[str, Any],
    *,
    issue_key: str | None = None,
    actor_name: str | None = None,
) -> DeliveryLedgerEntry:
    lock_project_write(db, project.id)
    previous = head(db, project)
    entry = DeliveryLedgerEntry(
        project_id=project.id,
        project_created_at=project.created_at,
        project_key=project.key,
        seq=previous.seq + 1 if previous else 1,
        issue_key=issue_key,
        event_type=event_type,
        actor_name=actor_name if _plain(actor_name, 200) else None,
        payload_json=payload,
        prev_hash=previous.entry_hash if previous else GENESIS,
        created_at=utcnow(),
    )
    record = _record(entry)
    _validate(record)
    entry.entry_hash = entry_hash(entry.prev_hash, record)
    db.add(entry)
    db.flush()
    return entry


def _record(row: DeliveryLedgerEntry) -> dict[str, Any]:
    return {
        "seq": row.seq,
        "project_id": row.project_id,
        "project_key": row.project_key,
        "project_created_at": utc_text(row.project_created_at),
        "issue_key": row.issue_key,
        "event_type": row.event_type,
        "actor_name": row.actor_name,
        "payload_json": row.payload_json,
        "created_at": utc_text(row.created_at),
    }


def public_entry(row: DeliveryLedgerEntry) -> dict[str, Any]:
    record = _record(row)
    _validate(record)
    if not is_hash(row.entry_hash) or not is_hash(row.prev_hash):
        raise ValueError("Invalid delivery ledger hash")
    del record["project_id"], record["project_created_at"]
    return {**record, "prev_hash": row.prev_hash, "entry_hash": row.entry_hash}


def verify(db: Session, project: Project) -> dict[str, Any]:
    total = db.scalar(
        select(func.count()).select_from(DeliveryLedgerEntry).where(*partition(project))
    )
    last = head(db, project)
    broken_seq, reason = None, None
    expected, previous = 1, GENESIS
    statement = (
        select(DeliveryLedgerEntry)
        .where(*partition(project))
        .order_by(
            DeliveryLedgerEntry.seq,
        )
        .execution_options(yield_per=200)
    )
    with db.scalars(statement) as rows:
        for row in rows:
            if row.seq != expected:
                broken_seq, reason = expected, "SEQ_GAP"
                break
            try:
                record = _record(row)
                _validate(record)
                if not is_hash(row.prev_hash) or not is_hash(row.entry_hash):
                    raise ValueError("Invalid delivery ledger hash")
            except (ValueError, TypeError, AttributeError, RecursionError, OverflowError):
                broken_seq, reason = expected, "INVALID_ENTRY"
                break
            if row.prev_hash != previous:
                broken_seq, reason = expected, "PREV_HASH_MISMATCH"
                break
            if entry_hash(previous, record) != row.entry_hash:
                broken_seq, reason = expected, "ENTRY_HASH_MISMATCH"
                break
            previous, expected = row.entry_hash, expected + 1
    head_hash = last.entry_hash if last else GENESIS
    return {
        "valid": reason is None,
        "total": total,
        "head_seq": last.seq if last else 0,
        "head_hash": head_hash if is_hash(head_hash) else None,
        "broken_seq": broken_seq,
        "broken_reason": reason,
    }


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if utc_text(parsed) != value:
        raise ValueError("Invalid canonical UTC timestamp")
    return parsed
