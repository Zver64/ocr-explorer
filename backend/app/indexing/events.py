import asyncio
import json
import select as select_module
from collections.abc import AsyncIterator

import psycopg2
import psycopg2.extensions
from fastapi import Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import FileRecord, IndexingJob
from app.db.session import SessionLocal

INDEX_EVENTS_CHANNEL = "index_events"


def publish_index_event(db: Session) -> None:
    db.execute(text("SELECT pg_notify(:channel, 'changed')"), {"channel": INDEX_EVENTS_CHANNEL})
    db.commit()


async def index_event_stream(request: Request) -> AsyncIterator[str]:
    yield _sse_payload(_index_snapshot())

    connection = psycopg2.connect(_psycopg2_url())
    connection.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)
    cursor = connection.cursor()
    cursor.execute(f"LISTEN {INDEX_EVENTS_CHANNEL}")
    try:
        while not await request.is_disconnected():
            has_event = await asyncio.to_thread(_wait_for_notification, connection)
            if has_event:
                yield _sse_payload(_index_snapshot())
            else:
                yield ": keepalive\n\n"
    finally:
        cursor.close()
        connection.close()


def _wait_for_notification(connection: psycopg2.extensions.connection) -> bool:
    if not select_module.select([connection], [], [], 30)[0]:
        return False
    connection.poll()
    if not connection.notifies:
        return False
    connection.notifies.clear()
    return True


def _index_snapshot() -> dict:
    db = SessionLocal()
    try:
        job = db.scalars(select(IndexingJob).order_by(IndexingJob.started_at.desc())).first()
        failures = db.scalars(
            select(FileRecord).where(FileRecord.status == "failed").order_by(FileRecord.updated_at.desc()).limit(100)
        ).all()
        return {
            "status": _job_status(job),
            "failed_files": [
                {
                    "id": str(row.id),
                    "path": row.path,
                    "file_name": row.file_name,
                    "status": row.status,
                    "error_message": row.error_message,
                }
                for row in failures
            ],
        }
    finally:
        db.close()


def _job_status(job: IndexingJob | None) -> dict:
    if not job:
        return {
            "status": "idle",
            "total_files": 0,
            "processed_files": 0,
            "failed_files": 0,
            "current_file": None,
            "started_at": None,
            "finished_at": None,
            "error_message": None,
        }
    return {
        "status": job.status,
        "total_files": job.total_files,
        "processed_files": job.processed_files,
        "failed_files": job.failed_files,
        "current_file": job.current_file,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error_message": job.error_message,
    }


def _sse_payload(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _psycopg2_url() -> str:
    return settings.database_url.replace("postgresql+psycopg2://", "postgresql://", 1)
