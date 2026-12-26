#!/usr/bin/env python3
"""Backup / verify / restore CLI (docs/OPERATIONS.md).

Usage:
    python scripts/backup.py backup [--dir DIR] [SOURCE ...]
    python scripts/backup.py verify BACKUP_PATH
    python scripts/backup.py restore BACKUP_PATH DEST_DIR [--force]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from iwm.backup import BackupError, create_backup, restore_backup, verify_backup  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="IWM$ local backup tooling")
    sub = parser.add_subparsers(dest="command", required=True)
    p_backup = sub.add_parser("backup")
    p_backup.add_argument("--dir", type=Path, default=None, help="backup root (env IWM_BACKUP_DIR)")
    p_backup.add_argument("sources", nargs="*", type=Path)
    p_verify = sub.add_parser("verify")
    p_verify.add_argument("backup_path", type=Path)
    p_restore = sub.add_parser("restore")
    p_restore.add_argument("backup_path", type=Path)
    p_restore.add_argument("dest_dir", type=Path)
    p_restore.add_argument("--force", action="store_true", help="overwrite existing files")
    args = parser.parse_args(argv)
    try:
        if args.command == "backup":
            path = create_backup(args.sources or None, args.dir)
            print(f"backup written: {path}")
        elif args.command == "verify":
            manifest = verify_backup(args.backup_path)
            print(f"ok: {len(manifest.entries)} file(s), created {manifest.created_at}")
        else:
            restored = restore_backup(args.backup_path, args.dest_dir, overwrite=args.force)
            print(f"restored {len(restored)} file(s) to {args.dest_dir}")
    except BackupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
