from pathlib import Path, PurePosixPath
from shutil import rmtree

from fastapi import UploadFile

from app.files import SUPPORTED_EXTENSIONS


def safe_relative_path(value: str) -> Path:
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Invalid relative path: {value}")
    return Path(*path.parts)


def safe_directory_name(value: str) -> str:
    name = value.replace("\\", "/").strip().split("/")[-1]
    if not name or name in {".", ".."}:
        raise ValueError(f"Invalid directory name: {value}")
    return name


async def replace_synced_directory(
    root: Path,
    files: list[UploadFile],
    relative_paths: list[str],
) -> dict:
    if len(files) != len(relative_paths):
        raise ValueError("Files and relative paths count mismatch.")

    if root.exists():
        rmtree(root)
    root.mkdir(parents=True, exist_ok=True)

    saved = 0
    skipped = 0
    for upload, relative_path in zip(files, relative_paths, strict=True):
        target_relative_path = safe_relative_path(relative_path)
        if target_relative_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            skipped += 1
            continue

        target = root / target_relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as handle:
            while chunk := await upload.read(1024 * 1024):
                handle.write(chunk)
        saved += 1

    return {"path": str(root), "saved_files": saved, "skipped_files": skipped}
