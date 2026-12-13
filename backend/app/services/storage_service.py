"""
Enterprise Storage Service for Local File Uploads, Downloads, and Previews.
"""

import re
import shutil
from pathlib import Path
from typing import Tuple
from fastapi import UploadFile, HTTPException, status

BASE_DIR = Path(__file__).resolve().parent.parent.parent
STORAGE_ROOT = (BASE_DIR / "uploads" / "documents").resolve()
MAX_UPLOAD_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB hard cap per file
BLOCKED_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".sh", ".ps1", ".dll", ".msi", ".vbs", ".scr", ".com", ".jar",
}

# Ensure upload directory exists
STORAGE_ROOT.mkdir(parents=True, exist_ok=True)


def _sanitize_doc_segment(doc_id: str) -> str:
    safe_segment = re.sub(r"[^A-Za-z0-9._-]", "_", doc_id.strip())
    if not safe_segment or safe_segment in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document storage identifier.",
        )
    return safe_segment


def _resolve_safe_storage_path(storage_rel_path: str) -> Path:
    """Resolve storage path and block path traversal outside STORAGE_ROOT."""
    if not storage_rel_path or "\x00" in storage_rel_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path.",
        )
    resolved = (BASE_DIR / storage_rel_path).resolve()
    if not resolved.is_relative_to(STORAGE_ROOT):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: storage path escapes sandbox directory.",
        )
    return resolved


async def save_uploaded_file(file: UploadFile, doc_id: str) -> Tuple[str, int, str]:
    """
    Saves an uploaded file to local enterprise storage with size and extension checks.
    Returns: (file_path, file_size_bytes, mime_type)
    """
    safe_doc_id = _sanitize_doc_segment(doc_id)
    doc_dir = (STORAGE_ROOT / safe_doc_id).resolve()
    if not doc_dir.is_relative_to(STORAGE_ROOT):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload directory.")
    doc_dir.mkdir(parents=True, exist_ok=True)

    raw_name = Path(file.filename or "uploaded_file").name
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name) or "uploaded_file"
    ext = Path(safe_filename).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Executable file type '{ext}' is blocked by security policy.",
        )

    destination = (doc_dir / safe_filename).resolve()
    if not destination.is_relative_to(doc_dir):
        await file.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")

    bytes_written = 0
    try:
        with open(destination, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):  # 1MB chunks
                bytes_written += len(chunk)
                if bytes_written > MAX_UPLOAD_SIZE_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum allowed upload limit ({MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB).",
                    )
                buffer.write(chunk)
    except HTTPException:
        if destination.exists():
            destination.unlink(missing_ok=True)
        raise
    except Exception:
        if destination.exists():
            destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to write uploaded file to storage.",
        )
    finally:
        await file.close()

    mime_type = file.content_type or "application/octet-stream"
    rel_path = str(destination.relative_to(BASE_DIR)).replace("\\", "/")

    return rel_path, bytes_written, mime_type


def get_file_path(storage_rel_path: str) -> Path:
    """Resolve relative storage path to absolute Path safely within STORAGE_ROOT."""
    abs_path = _resolve_safe_storage_path(storage_rel_path)
    if not abs_path.exists() or not abs_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Physical file not found on server storage.",
        )
    return abs_path


def delete_stored_file(storage_rel_path: str):
    """Safely delete stored file within STORAGE_ROOT and its parent folder if empty."""
    try:
        abs_path = _resolve_safe_storage_path(storage_rel_path)
        if abs_path.exists() and abs_path.is_file():
            parent_dir = abs_path.parent
            abs_path.unlink()
            if parent_dir != STORAGE_ROOT and parent_dir.exists() and not any(parent_dir.iterdir()):
                shutil.rmtree(parent_dir, ignore_errors=True)
    except Exception:
        pass
