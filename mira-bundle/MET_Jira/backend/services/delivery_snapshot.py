from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session


@contextmanager
def read_snapshot(db: Session):
    bind = db.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    with engine.connect() as connection:
        if connection.dialect.name == "postgresql":
            connection.execution_options(isolation_level="REPEATABLE READ")
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql("SET LOCAL statement_timeout = '5000ms'")
        else:
            connection.exec_driver_sql("BEGIN")
        with Session(bind=connection, autoflush=False) as reader:
            yield reader
