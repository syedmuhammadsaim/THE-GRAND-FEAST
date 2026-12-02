"""Backup and restore service for server-side JSON storage."""

import hashlib
import json
import os
import tempfile
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import DATA_COLLECTIONS
from app.storage.file_lock import file_lock
from app.storage.json_store import JsonStore, StorageError


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupValidationError(StorageError):
    """Raised when a backup archive fails structural or checksum validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=400, code="BACKUP_VALIDATION_ERROR")


class BackupService:
    """Manages manual/scheduled backups, validation, and safe restoration."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path
        self.backups_dir = data_path / "backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def _backup_collections(self) -> tuple[str, ...]:
        return tuple(c for c in DATA_COLLECTIONS if c != "backups")

    def create_backup(self, label: str = "manual") -> dict[str, Any]:
        """Create a validated ZIP backup of all JSON collections with a SHA-256 manifest."""
        safe_label = "".join(ch for ch in label if ch.isalnum() or ch in ("-", "_")) or "manual"
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        filename = f"backup_{safe_label}_{timestamp}_{uuid.uuid4().hex[:6]}.zip"
        archive_path = self.backups_dir / filename

        manifest: dict[str, Any] = {
            "backup_version": 1,
            "label": safe_label,
            "created_at": datetime.now(UTC).isoformat(),
            "collections": {},
        }

        tmp_archive = self.backups_dir / f".{filename}.tmp"
        try:
            with zipfile.ZipFile(tmp_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for col in self._backup_collections():
                    records_file = self.data_path / col / "records.json"
                    if not records_file.exists():
                        continue
                    with file_lock(records_file):
                        raw_bytes = records_file.read_bytes()
                    parsed = json.loads(raw_bytes.decode("utf-8"))
                    arcname = f"{col}/records.json"
                    zf.writestr(arcname, raw_bytes)
                    manifest["collections"][col] = {
                        "file": arcname,
                        "sha256": _sha256_bytes(raw_bytes),
                        "record_count": len(parsed.get("records", [])),
                        "schema_version": parsed.get("schema_version", 1),
                    }
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            os.replace(tmp_archive, archive_path)
        finally:
            if tmp_archive.exists():
                tmp_archive.unlink()

        return {
            "filename": filename,
            "path": str(archive_path),
            "size_bytes": archive_path.stat().st_size,
            "created_at": manifest["created_at"],
            "collections_count": len(manifest["collections"]),
        }

    def list_backups(self) -> list[dict[str, Any]]:
        """Return backup archive metadata sorted newest first."""
        if not self.backups_dir.exists():
            return []
        items: list[dict[str, Any]] = []
        for path in sorted(self.backups_dir.glob("*.zip"), reverse=True):
            stat = path.stat()
            items.append(
                {
                    "filename": path.name,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                }
            )
        return items

    def validate_backup(self, archive_path: Path) -> dict[str, Any]:
        """Validate archive structure, manifest, SHA-256 checksums, and JSON envelopes."""
        if not archive_path.exists() or not zipfile.is_zipfile(archive_path):
            raise BackupValidationError("Backup file does not exist or is not a valid ZIP archive.")

        with zipfile.ZipFile(archive_path, "r") as zf:
            names = set(zf.namelist())
            if "manifest.json" not in names:
                raise BackupValidationError("Backup archive is missing manifest.json.")

            try:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise BackupValidationError("Backup manifest.json is corrupted.") from exc

            collections = manifest.get("collections")
            if not isinstance(collections, dict):
                raise BackupValidationError("Backup manifest has invalid 'collections' metadata.")

            for col, meta in collections.items():
                if col not in self._backup_collections():
                    raise BackupValidationError(f"Unexpected collection '{col}' in backup.")
                arcname = meta.get("file")
                if not arcname or arcname not in names:
                    raise BackupValidationError(f"Missing collection file '{arcname}' in archive.")
                raw_bytes = zf.read(arcname)
                if _sha256_bytes(raw_bytes) != meta.get("sha256"):
                    raise BackupValidationError(f"Checksum mismatch for collection '{col}'.")
                try:
                    envelope = json.loads(raw_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise BackupValidationError(f"Invalid JSON in '{col}'.") from exc
                if not isinstance(envelope, dict) or not isinstance(envelope.get("records"), list):
                    raise BackupValidationError(f"Invalid JSON envelope in '{col}'.")

        return manifest

    def restore_backup(self, filename: str) -> dict[str, Any]:
        """Validate backup, create a pre-restore backup, and atomically restore collections."""
        if "/" in filename or "\\" in filename or ".." in filename:
            raise BackupValidationError("Invalid backup filename.")
        archive_path = self.backups_dir / filename
        manifest = self.validate_backup(archive_path)

        # Create pre-restore safety backup before modifying any live data
        pre_restore = self.create_backup(label="pre_restore")

        with (
            tempfile.TemporaryDirectory() as tmp_dir,
            zipfile.ZipFile(archive_path, "r") as zf,
        ):
            tmp_root = Path(tmp_dir)
            for col, meta in manifest["collections"].items():
                raw_bytes = zf.read(meta["file"])
                staged = tmp_root / f"{col}_records.json"
                staged.write_bytes(raw_bytes)

            restored: list[str] = []
            for col in manifest["collections"]:
                staged = tmp_root / f"{col}_records.json"
                data = json.loads(staged.read_text(encoding="utf-8"))
                store = JsonStore(self.data_path / col, col)
                store.write_all(data["records"])
                restored.append(col)

        return {
            "restored_from": filename,
            "pre_restore_backup": pre_restore["filename"],
            "restored_collections": restored,
        }
