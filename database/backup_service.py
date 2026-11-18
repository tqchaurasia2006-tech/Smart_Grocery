"""Database Backup and Disaster Recovery Service for Smart Grocery.

Employs SQLite's native online backup API (conn.backup), integrity verification,
timestamped archives, safety pre-restore snapshots, and WAL journal cleanup.
"""

from datetime import datetime
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any

from database.connection import DatabaseManager, get_default_db_path


def get_default_backups_directory() -> Path:
    """Resolve and create the backup storage directory in %LOCALAPPDATA%."""
    db_path = get_default_db_path()
    backups_dir = db_path.parent / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    return backups_dir


class DatabaseBackupService:
    """Manages atomic online database backups, verification, and recovery."""

    REQUIRED_TABLES = (
        "users",
        "categories",
        "products",
        "sales",
        "sale_items",
        "stock_movements",
        "app_settings",
    )

    def __init__(
        self,
        db_manager: DatabaseManager,
        backups_dir: Path | None = None,
    ) -> None:
        self.db_manager = db_manager
        if backups_dir:
            self.backups_dir = Path(backups_dir)
        else:
            if isinstance(self.db_manager.db_path, Path):
                self.backups_dir = self.db_manager.db_path.parent / "backups"
            else:
                self.backups_dir = get_default_backups_directory()

        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def create_backup(self, custom_path: str | Path | None = None, is_safety_snapshot: bool = False) -> Path:
        """Create an atomic, consistent SQLite backup using the online backup API."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "safety_prerestore_" if is_safety_snapshot else "smart_grocery_backup_"

        if custom_path:
            target_path = Path(custom_path)
        else:
            target_path = self.backups_dir / f"{prefix}{timestamp}.db"

        target_path.parent.mkdir(parents=True, exist_ok=True)

        # Open target backup database connection
        dest_conn = sqlite3.connect(str(target_path))

        # Perform atomic page-by-page online backup from live database
        with self.db_manager.read_only() as src_conn:
            src_conn.backup(dest_conn, pages=-1)  # -1 = copy all pages atomically

        dest_conn.close()
        return target_path

    def list_backups(self) -> list[dict[str, Any]]:
        """Scan backup directory and return structured metadata for existing archives."""
        if not self.backups_dir.exists():
            return []

        backup_files = list(self.backups_dir.glob("*.db"))
        # Sort newest first
        backup_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)

        results: list[dict[str, Any]] = []
        for f in backup_files:
            stat = f.stat()
            size_kb = stat.st_size / 1024
            size_str = f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb / 1024:.2f} MB"
            mod_time = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %I:%M:%S %p")

            # Quick format check
            is_valid, _ = self.verify_backup(f)

            results.append({
                "path": f,
                "filename": f.name,
                "size_bytes": stat.st_size,
                "size_formatted": size_str,
                "created_at": mod_time,
                "is_valid": is_valid,
                "is_safety_snapshot": "safety_prerestore_" in f.name,
            })

        return results

    def verify_backup(self, backup_path: str | Path) -> tuple[bool, str]:
        """Verify SQLite integrity and schema completeness of a backup file."""
        file_path = Path(backup_path)
        if not file_path.exists():
            return False, f"Backup file does not exist: {file_path}"

        if file_path.stat().st_size == 0:
            return False, "Backup file is empty (0 bytes)."

        try:
            conn = sqlite3.connect(str(file_path))
            cur = conn.cursor()

            # 1. Run low-level SQLite B-Tree and page integrity check
            cur.execute("PRAGMA integrity_check;")
            integrity_result = cur.fetchone()
            if not integrity_result or integrity_result[0].lower() != "ok":
                conn.close()
                return False, f"Integrity check failed: {integrity_result}"

            # 2. Verify all mandatory retail schema tables exist
            cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
            existing_tables = {row[0] for row in cur.fetchall()}

            missing = [t for t in self.REQUIRED_TABLES if t not in existing_tables]
            if missing:
                conn.close()
                return False, f"Backup is missing essential tables: {', '.join(missing)}"

            conn.close()
            return True, "Integrity verified: all tables and pages intact."

        except sqlite3.DatabaseError as exc:
            return False, f"Corrupt SQLite database file: {exc}"
        except Exception as exc:
            return False, f"Verification error: {exc}"

    def restore_backup(self, backup_path: str | Path) -> tuple[bool, str]:
        """Safely restore database from a verified backup archive.

        Follows strict disaster recovery sequence:
        1. Validates backup file integrity.
        2. Creates safety pre-restore backup of the live database.
        3. Copies verified backup file over live database file.
        4. Cleans up any stale WAL journal and shared-memory files (-wal, -shm).
        5. Validates restored live database.
        """
        source_path = Path(backup_path)

        # 1. Validate source backup
        is_valid, err_msg = self.verify_backup(source_path)
        if not is_valid:
            return False, f"Cannot restore invalid backup: {err_msg}"

        active_db_path = self.db_manager.db_path
        if not isinstance(active_db_path, Path):
            return False, "Cannot restore into purely in-memory SQLite URI."

        # 2. Take emergency safety snapshot of current active DB
        safety_snapshot = None
        if active_db_path.exists() and active_db_path.stat().st_size > 0:
            try:
                safety_snapshot = self.create_backup(is_safety_snapshot=True)
            except Exception as exc:
                return False, f"Failed to create pre-restore safety backup: {exc}"

        # 3. Replace live database file
        try:
            # Overwrite active database file
            shutil.copy2(source_path, active_db_path)

            # 4. Remove stale WAL and SHM files to ensure pristine reload
            wal_file = active_db_path.parent / (active_db_path.name + "-wal")
            shm_file = active_db_path.parent / (active_db_path.name + "-shm")
            if wal_file.exists():
                try:
                    wal_file.unlink()
                except OSError:
                    pass
            if shm_file.exists():
                try:
                    shm_file.unlink()
                except OSError:
                    pass

            # 5. Verify restored active database
            with self.db_manager.read_only() as conn:
                cur = conn.cursor()
                cur.execute("PRAGMA integrity_check;")
                res = cur.fetchone()
                if not res or res[0].lower() != "ok":
                    # Rollback to safety snapshot if possible
                    if safety_snapshot and safety_snapshot.exists():
                        shutil.copy2(safety_snapshot, active_db_path)
                    return False, "Restored database failed integrity check. Rolled back to safety snapshot."

            return True, f"Database restored successfully from {source_path.name}."

        except Exception as exc:
            # Rollback to safety snapshot if failure occurred
            if safety_snapshot and safety_snapshot.exists():
                try:
                    shutil.copy2(safety_snapshot, active_db_path)
                except Exception:
                    pass
            return False, f"Restore failed: {exc}"
