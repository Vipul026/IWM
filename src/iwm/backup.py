"""Backup/restore for local SQLite/journal files (spec §5.5, §11.3).

A backup that has never been restored is treated as no backup: every
backup writes a SHA-256 checksum manifest, ``verify_backup`` re-checks
it, and ``restore_backup`` refuses to write anything whose checksum
does not match. SQLite files are copied with the sqlite3 backup API
(consistent under WAL); other files are copied byte-for-byte.

Targets: paper RPO 5 min (journal/decisions), RTO 1 h (§11.3) — the
mechanism here is snapshots; scheduling/encryption/off-machine copy
are operator concerns documented in docs/OPERATIONS.md.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field


class BackupEntry(BaseModel):
    name: str
    sha256: str
    size_bytes: int


class BackupManifest(BaseModel):
    created_at: datetime
    entries: list[BackupEntry] = Field(default_factory=list)


class BackupError(RuntimeError):
    pass


def backup_dir_from_env() -> Path:
    return Path(os.environ.get("IWM_BACKUP_DIR", "data/backups"))


def default_sources() -> list[Path]:
    return [
        Path(os.environ.get("IWM_STATE_PATH", "").strip() or "data/paper-state.db"),
        Path(os.environ.get("IWM_SQLITE_PATH", "data/iwm.db")),
        Path(os.environ.get("IWM_JOURNAL_PATH", "data/journal.db")),
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_sqlite(source: Path, dest: Path) -> bool:
    try:
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        try:
            src.execute("PRAGMA schema_version").fetchone()
            dst = sqlite3.connect(str(dest))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return True
    except sqlite3.Error:
        return False


def create_backup(
    sources: list[Path] | None = None,
    backup_dir: Path | None = None,
    *,
    now: datetime | None = None,
) -> Path:
    """Snapshot existing sources into a timestamped dir; returns its path."""
    root = backup_dir or backup_dir_from_env()
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S%fZ")
    target = root / f"backup-{stamp}"
    target.mkdir(parents=True, exist_ok=False)
    entries: list[BackupEntry] = []
    for source in sources if sources is not None else default_sources():
        if not source.exists():
            continue
        dest = target / source.name
        if dest.exists():
            raise BackupError(f"duplicate source name in backup set: {source.name}")
        if not _copy_sqlite(source, dest):
            shutil.copy2(source, dest)
        entries.append(
            BackupEntry(name=source.name, sha256=_sha256(dest), size_bytes=dest.stat().st_size)
        )
    manifest = BackupManifest(created_at=now or datetime.now(UTC), entries=entries)
    (target / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return target


def load_manifest(backup_path: Path) -> BackupManifest:
    manifest_file = backup_path / "manifest.json"
    if not manifest_file.exists():
        raise BackupError(f"no manifest.json in {backup_path}")
    return BackupManifest.model_validate_json(manifest_file.read_text(encoding="utf-8"))


def verify_backup(backup_path: Path) -> BackupManifest:
    manifest = load_manifest(backup_path)
    for entry in manifest.entries:
        file = backup_path / entry.name
        if not file.exists():
            raise BackupError(f"missing file in backup: {entry.name}")
        if file.stat().st_size != entry.size_bytes or _sha256(file) != entry.sha256:
            raise BackupError(f"checksum mismatch: {entry.name}")
    return manifest


def restore_backup(backup_path: Path, dest_dir: Path, *, overwrite: bool = False) -> list[Path]:
    """Verify checksums first, then restore; never overwrite silently."""
    manifest = verify_backup(backup_path)
    dest_dir.mkdir(parents=True, exist_ok=True)
    restored: list[Path] = []
    for entry in manifest.entries:
        dest = dest_dir / entry.name
        if dest.exists() and not overwrite:
            raise BackupError(f"refusing to overwrite existing {dest} (pass overwrite=True)")
        shutil.copy2(backup_path / entry.name, dest)
        if _sha256(dest) != entry.sha256:
            raise BackupError(f"post-restore checksum mismatch: {entry.name}")
        restored.append(dest)
    return restored
