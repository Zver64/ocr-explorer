from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FileRecord
from app.schemas.api import FileSummary


def list_indexed_files(
    db: Session,
    file_type: str | None = None,
    limit: int = 50,
) -> list[FileSummary]:
    stmt = (
        select(FileRecord)
        .where(FileRecord.status == "indexed", FileRecord.deleted_at.is_(None))
        .order_by(FileRecord.file_name.asc(), FileRecord.updated_at.desc())
        .limit(limit)
    )
    if file_type:
        stmt = stmt.where(FileRecord.extension == file_type.lower().lstrip("."))

    return [_to_summary(row) for row in db.scalars(stmt).all()]


def _to_summary(row: FileRecord) -> FileSummary:
    return FileSummary(
        file_id=row.id,
        file_name=row.file_name,
        path=row.path,
        extension=row.extension,
        mime_type=row.mime_type,
        size_bytes=row.size_bytes,
        modified_at=row.modified_at,
    )
