"""PostgreSQL storage for editable Nalanda project records.

CSV files remain the local fallback and the one-time import source. Set
DATABASE_URL in the environment or Streamlit secrets to activate PostgreSQL.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st
from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    delete,
    func,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert
from sqlalchemy.engine import Engine


_metadata = MetaData()
_records = Table(
    "nalanda_editable_records",
    _metadata,
    Column("dataset", String(64), primary_key=True),
    Column("record_key", String(512), primary_key=True),
    Column("ordinal", Integer, nullable=False, default=0),
    Column("payload", JSONB, nullable=False),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    ),
)
_migrations = Table(
    "nalanda_storage_migrations",
    _metadata,
    Column("dataset", String(64), primary_key=True),
    Column(
        "migrated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
)


def _database_url() -> str | None:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        try:
            url = str(st.secrets.get("DATABASE_URL", "")).strip()
        except Exception:
            url = ""
    if not url:
        return None

    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


@st.cache_resource(show_spinner=False)
def _engine_for(url: str) -> Engine:
    from sqlalchemy import create_engine

    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=10,
        # psycopg otherwise may wait a long time for a TCP connection when
        # the database endpoint or network path is unhealthy.
        connect_args={"connect_timeout": 10},
    )
    _metadata.create_all(engine)
    return engine


def postgres_enabled() -> bool:
    return _database_url() is not None


def _get_engine() -> Engine | None:
    url = _database_url()
    return _engine_for(url) if url else None


def _json_safe(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    return value


def _project_key(record: dict) -> str:
    division = str(record.get("division", "")).strip().casefold()
    ulb = str(record.get("ulb", "")).strip().casefold()
    capacity = pd.to_numeric(
        pd.Series([record.get("seating_capacity_clean")]),
        errors="coerce",
    ).iloc[0]
    capacity_key = "" if pd.isna(capacity) else f"{float(capacity):g}"
    return f"project:{division}|{ulb}|{capacity_key}"


def _record_key(dataset: str, record: dict, ordinal: int = 0) -> str:
    if dataset in {"project_updates", "project_admin_overrides", "deleted_projects"}:
        return _project_key(record)
    if dataset == "financial_transactions":
        transaction_id = str(record.get("transaction_id", "")).strip()
        if not transaction_id:
            transaction_id = uuid4().hex
            record["transaction_id"] = transaction_id
        return f"transaction:{transaction_id}"
    if dataset == "delete_audit":
        return f"audit:{ordinal:012d}:{uuid4().hex}"
    if dataset == "project_insights_config":
        return f"config:{ordinal:012d}"
    return f"row:{ordinal:012d}"


def _frame_records(frame: pd.DataFrame, columns: list[str]) -> list[dict]:
    normalized = frame.copy()
    for column in columns:
        if column not in normalized.columns:
            normalized[column] = None
    normalized = normalized[columns].astype(object)
    normalized = normalized.where(pd.notna(normalized), None)
    return [
        {key: _json_safe(value) for key, value in row.items()}
        for row in normalized.to_dict(orient="records")
    ]


def _legacy_records(csv_path: str | Path, columns: list[str]) -> list[dict]:
    path = Path(csv_path)
    if not path.exists():
        return []
    try:
        frame = pd.read_csv(path)
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError):
        return []
    return _frame_records(frame, columns)


def read_dataset(
    dataset: str,
    csv_path: str | Path,
    columns: list[str],
) -> pd.DataFrame | None:
    """Read a dataset from PostgreSQL, importing its CSV once on first use.

    Returns None when PostgreSQL is not configured, so callers can retain
    their current CSV behavior.
    """
    started_at = time.perf_counter()
    engine = _get_engine()
    if engine is None:
        return None
    engine_ready_at = time.perf_counter()

    with engine.begin() as connection:
        imported = connection.execute(
            pg_insert(_migrations)
            .values(dataset=dataset)
            .on_conflict_do_nothing(index_elements=["dataset"])
        )
        if imported.rowcount:
            legacy = _legacy_records(csv_path, columns)
            if legacy:
                connection.execute(
                    pg_insert(_records).on_conflict_do_nothing(
                        index_elements=["dataset", "record_key"]
                    ),
                    [
                        {
                            "dataset": dataset,
                            "record_key": _record_key(dataset, record, index),
                            "ordinal": index,
                            "payload": record,
                        }
                        for index, record in enumerate(legacy)
                    ],
                )

        rows = connection.execute(
            select(_records.c.payload)
            .where(_records.c.dataset == dataset)
            .order_by(_records.c.ordinal, _records.c.record_key)
        ).scalars().all()

    if dataset == "users":
        finished_at = time.perf_counter()
        print(
            "[performance] postgres users read: "
            f"engine_setup={engine_ready_at - started_at:.3f}s, "
            f"database_transaction={finished_at - engine_ready_at:.3f}s, "
            f"rows={len(rows)}"
        )

    return pd.DataFrame(rows, columns=columns)


def load_imported_dataset(dataset: str) -> pd.DataFrame | None:
    """Return an imported PostgreSQL dataset, or None before its first import."""
    engine = _get_engine()
    if engine is None:
        return None

    with engine.begin() as connection:
        imported = connection.execute(
            select(_migrations.c.dataset).where(
                _migrations.c.dataset == dataset
            )
        ).first()
        if imported is None:
            return None

        rows = connection.execute(
            select(_records.c.payload)
            .where(_records.c.dataset == dataset)
            .order_by(_records.c.ordinal, _records.c.record_key)
        ).scalars().all()

    return pd.DataFrame(rows)


def import_dataframe_once(dataset: str, frame: pd.DataFrame) -> None:
    """Persist a source DataFrame once, without overwriting later DB edits."""
    engine = _get_engine()
    if engine is None:
        return

    records = _frame_records(frame, list(frame.columns))
    with engine.begin() as connection:
        imported = connection.execute(
            pg_insert(_migrations)
            .values(dataset=dataset)
            .on_conflict_do_nothing(index_elements=["dataset"])
        )
        if not imported.rowcount or not records:
            return

        connection.execute(
            pg_insert(_records),
            [
                {
                    "dataset": dataset,
                    "record_key": f"{dataset}:{index:012d}",
                    "ordinal": index,
                    "payload": record,
                }
                for index, record in enumerate(records)
            ],
        )


def upsert_record(dataset: str, record: dict, record_key: str | None = None) -> None:
    engine = _get_engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    payload = {key: _json_safe(value) for key, value in record.items()}
    key = record_key or _record_key(dataset, payload)
    statement = pg_insert(_records).values(
        dataset=dataset,
        record_key=key,
        ordinal=0,
        payload=payload,
    )
    with engine.begin() as connection:
        connection.execute(
            statement.on_conflict_do_update(
                index_elements=["dataset", "record_key"],
                set_={
                    "payload": statement.excluded.payload,
                    "updated_at": func.now(),
                },
            )
        )


def append_record(dataset: str, record: dict) -> None:
    upsert_record(dataset, record, record_key=f"{dataset}:{uuid4().hex}")


def delete_record(dataset: str, record_key: str) -> None:
    engine = _get_engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    with engine.begin() as connection:
        connection.execute(
            delete(_records).where(
                _records.c.dataset == dataset,
                _records.c.record_key == record_key,
            )
        )


def delete_project_records(dataset: str, division, ulb, capacity) -> None:
    engine = _get_engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")

    if dataset != "financial_transactions":
        delete_record(dataset, _project_key({
            "division": division,
            "ulb": ulb,
            "seating_capacity_clean": capacity,
        }))
        return

    project = _project_key({
        "division": division,
        "ulb": ulb,
        "seating_capacity_clean": capacity,
    })
    with engine.begin() as connection:
        rows = connection.execute(
            select(_records.c.record_key, _records.c.payload)
            .where(_records.c.dataset == dataset)
        ).all()
        keys = [
            row.record_key
            for row in rows
            if _project_key(row.payload) == project
        ]
        if keys:
            connection.execute(
                delete(_records).where(
                    _records.c.dataset == dataset,
                    _records.c.record_key.in_(keys),
                )
            )


def replace_dataset(dataset: str, frame: pd.DataFrame, columns: list[str]) -> None:
    engine = _get_engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    records = _frame_records(frame, columns)
    values_by_key = {}
    for index, record in enumerate(records):
        record_key = _record_key(dataset, record, index)
        values_by_key[record_key] = {
            "dataset": dataset,
            "record_key": record_key,
            "ordinal": index,
            "payload": record,
        }
    values = list(values_by_key.values())
    with engine.begin() as connection:
        connection.execute(delete(_records).where(_records.c.dataset == dataset))
        if values:
            connection.execute(insert(_records), values)
