from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class DeliveryLedgerEntry(Base):
    __tablename__ = "delivery_ledger"
    __table_args__ = (
        UniqueConstraint("project_id", "project_created_at", "seq", name="uq_ledger_project_seq"),
        CheckConstraint("seq > 0", name="ck_ledger_seq_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column()
    project_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    project_key: Mapped[str] = mapped_column(String(16))
    seq: Mapped[int] = mapped_column()
    issue_key: Mapped[str | None] = mapped_column(String(48))
    event_type: Mapped[str] = mapped_column(String(32))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
