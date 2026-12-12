"""Where job records live: SQLite by default, Postgres (e.g. Supabase) when DATABASE_URL is set.

One table holds each job as a JSON document plus the columns we filter on. That keeps the
schema trivial; move to proper columns if you ever need to query inside a job."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import Column, Float, MetaData, String, Table, Text, create_engine, delete, select
from sqlalchemy.dialects import postgresql, sqlite

metadata = MetaData()
jobs_table = Table(
    "jobs", metadata,
    Column("id", String(32), primary_key=True),
    Column("user_id", String(64), nullable=False, index=True),
    Column("status", String(16), nullable=False),
    Column("created", Float, nullable=False),
    Column("data", Text, nullable=False),
)


def make_url(database_url: str | None, data_dir: Path) -> str:
    if not database_url:
        return f"sqlite:///{(data_dir / 'clipper.db').resolve()}"
    # Supabase / Heroku style URLs start with postgres://; SQLAlchemy wants the driver spelled out
    for prefix in ("postgres://", "postgresql://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url[len(prefix):]
    return database_url


class JobStore:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url, pool_pre_ping=True, future=True)
        metadata.create_all(self.engine)

    def save(self, job_id: str, user_id: str, status: str, created: float, data: dict) -> None:
        values = {"id": job_id, "user_id": user_id, "status": status, "created": created,
                  "data": json.dumps(data, ensure_ascii=False)}
        dialect = self.engine.dialect.name
        insert = (postgresql if dialect == "postgresql" else sqlite).insert(jobs_table).values(**values)
        upsert = insert.on_conflict_do_update(index_elements=["id"], set_={k: v for k, v in values.items() if k != "id"})
        with self.engine.begin() as conn:
            conn.execute(upsert)

    def load_all(self) -> list[tuple[str, dict]]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(jobs_table.c.user_id, jobs_table.c.data)).all()
        return [(r.user_id, json.loads(r.data)) for r in rows]

    def delete(self, job_id: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(jobs_table).where(jobs_table.c.id == job_id))
