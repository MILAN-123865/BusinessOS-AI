"""
Automated Database Backup & Restore Utility for BusinessOS AI.

Supports:
  - SQLite (`sqlite://` / `sqlite+aiosqlite://`): Online consistent hot backup via
    Python's `sqlite3.Connection.backup()`, integrity verification, gzip compression,
    and N-file retention rotation.
  - PostgreSQL (`postgresql://` / `postgresql+asyncpg://`): Native `pg_dump` /
    `pg_restore` execution using `PGPASSWORD` environment variable.

Usage:
    python scripts/db_backup.py backup --keep 7
    python scripts/db_backup.py restore --file backups/businessos_backup_YYYYMMDD_HHMMSS.sqlite.gz
"""

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_BACKUP_DIR = BACKEND_DIR / "backups"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _resolve_database_url(override_url: Optional[str] = None) -> str:
    if override_url:
        return override_url.strip()
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url.strip()
    try:
        from app.config.settings import settings
        return str(settings.DATABASE_URL)
    except Exception:
        return f"sqlite:///{(BACKEND_DIR / 'businessos.db_ai').as_posix()}"


def _sqlite_path_from_url(db_url: str) -> Path:
    raw = db_url.replace("sqlite+aiosqlite:///", "sqlite:///")
    if raw.startswith("sqlite:///"):
        rel_or_abs = unquote(raw[len("sqlite:///"):])
        candidate = Path(rel_or_abs)
        return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()
    raise ValueError(f"Unsupported SQLite URL format: {db_url}")


def _prune_old_backups(output_dir: Path, keep: int) -> list[Path]:
    if keep <= 0:
        return []
    files = sorted(
        [
            p
            for p in output_dir.iterdir()
            if p.is_file() and p.name.startswith("businessos_backup_")
        ],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: list[Path] = []
    for stale in files[keep:]:
        stale.unlink(missing_ok=True)
        removed.append(stale)
    return removed


def backup_sqlite(source_path: Path, output_dir: Path, keep: int = 7) -> Path:
    if not source_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {source_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw_snapshot = output_dir / f"businessos_backup_{stamp}.sqlite"
    gz_snapshot = output_dir / f"businessos_backup_{stamp}.sqlite.gz"

    src_conn = sqlite3.connect(str(source_path), timeout=30.0)
    dst_conn = sqlite3.connect(str(raw_snapshot))
    try:
        src_conn.backup(dst_conn)
        integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {integrity}")
    finally:
        dst_conn.close()
        src_conn.close()

    with open(raw_snapshot, "rb") as f_in, gzip.open(gz_snapshot, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_snapshot.unlink(missing_ok=True)

    _prune_old_backups(output_dir, keep)
    return gz_snapshot


def restore_sqlite(backup_file: Path, target_path: Path) -> None:
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup archive not found: {backup_file}")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    temp_restore = target_path.with_suffix(".restore.tmp")

    try:
        if backup_file.suffix == ".gz":
            with gzip.open(backup_file, "rb") as f_in, open(temp_restore, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
        else:
            shutil.copy2(backup_file, temp_restore)

        verify_conn = sqlite3.connect(str(temp_restore))
        try:
            integrity = verify_conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError(f"Backup file failed integrity check: {integrity}")
        finally:
            verify_conn.close()

        shutil.move(str(temp_restore), str(target_path))
    finally:
        temp_restore.unlink(missing_ok=True)


def _pg_env_and_args(db_url: str) -> tuple[dict[str, str], list[str]]:
    normalized = db_url.replace("postgresql+asyncpg://", "postgresql://")
    parsed = urlparse(normalized)
    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = unquote(parsed.password)
    args = [
        "-h", parsed.hostname or "localhost",
        "-p", str(parsed.port or 5432),
        "-U", unquote(parsed.username or "postgres"),
        "-d", (parsed.path or "/businessos").lstrip("/"),
    ]
    return env, args


def backup_postgres(db_url: str, output_dir: Path, keep: int = 7) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dump_path = output_dir / f"businessos_backup_{stamp}.dump"
    env, conn_args = _pg_env_and_args(db_url)
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", "--file", str(dump_path), *conn_args],
        env=env,
        check=True,
    )
    _prune_old_backups(output_dir, keep)
    return dump_path


def restore_postgres(db_url: str, backup_file: Path) -> None:
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")
    env, conn_args = _pg_env_and_args(db_url)
    subprocess.run(
        ["pg_restore", "--clean", "--if-exists", "--no-owner", *conn_args, str(backup_file)],
        env=env,
        check=True,
    )


def run_backup(database_url: Optional[str] = None, output_dir: Path = DEFAULT_BACKUP_DIR, keep: int = 7) -> Path:
    url = _resolve_database_url(database_url)
    if url.startswith("sqlite"):
        return backup_sqlite(_sqlite_path_from_url(url), output_dir, keep=keep)
    if url.startswith("postgresql"):
        return backup_postgres(url, output_dir, keep=keep)
    raise ValueError(f"Unsupported DATABASE_URL dialect for backup: {url}")


def run_restore(backup_file: Path, database_url: Optional[str] = None) -> None:
    url = _resolve_database_url(database_url)
    if url.startswith("sqlite"):
        restore_sqlite(backup_file, _sqlite_path_from_url(url))
        return
    if url.startswith("postgresql"):
        restore_postgres(url, backup_file)
        return
    raise ValueError(f"Unsupported DATABASE_URL dialect for restore: {url}")


def main() -> int:
    parser = argparse.ArgumentParser(description="BusinessOS AI Database Backup & Restore CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    b_cmd = sub.add_parser("backup", help="Create verified compressed database snapshot")
    b_cmd.add_argument("--output-dir", type=Path, default=DEFAULT_BACKUP_DIR)
    b_cmd.add_argument("--keep", type=int, default=7, help="Number of recent backups to retain")
    b_cmd.add_argument("--database-url", type=str, default=None)

    r_cmd = sub.add_parser("restore", help="Restore database from a snapshot")
    r_cmd.add_argument("--file", type=Path, required=True)
    r_cmd.add_argument("--database-url", type=str, default=None)

    args = parser.parse_args()
    if args.command == "backup":
        path = run_backup(database_url=args.database_url, output_dir=args.output_dir, keep=args.keep)
        print(f"[SUCCESS] Verified database backup saved to: {path} ({path.stat().st_size} bytes)")
        return 0
    if args.command == "restore":
        run_restore(args.file, database_url=args.database_url)
        print(f"[SUCCESS] Database restored cleanly from: {args.file}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
