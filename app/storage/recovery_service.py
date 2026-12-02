"""Data integrity verification and corrupted-file recovery service."""

import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import DATA_COLLECTIONS
from app.storage.file_lock import file_lock
from app.storage.json_store import CorruptedStorageError, JsonStore


class RecoveryService:
    """Checks JSON collection integrity and recovers corrupted collection files."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path
        self.backups_dir = data_path / "backups"

    def _collections(self) -> tuple[str, ...]:
        return tuple(c for c in DATA_COLLECTIONS if c != "backups")

    def check_integrity(self) -> dict[str, Any]:
        """Validate all JSON collection files and report any corrupted collections."""
        healthy: list[str] = []
        corrupted: list[dict[str, str]] = []
        missing: list[str] = []

        for col in self._collections():
            store = JsonStore(self.data_path / col, col)
            if not store.file_path.exists():
                missing.append(col)
                continue
            try:
                store.read_envelope()
                healthy.append(col)
            except CorruptedStorageError as exc:
                corrupted.append({"collection": col, "error": exc.message})

        return {
            "status": "ok" if not corrupted else "corrupted_detected",
            "healthy_count": len(healthy),
            "missing_count": len(missing),
            "corrupted": corrupted,
        }

    def recover_collection(self, collection_name: str) -> dict[str, Any]:
        """Quarantine a corrupted file and restore from .bak, latest ZIP backup, or empty."""
        store = JsonStore(self.data_path / collection_name, collection_name)
        quarantined_to: str | None = None

        with file_lock(store.file_path):
            if store.file_path.exists():
                stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
                quarantine_path = store.collection_dir / f"records.json.corrupt.{stamp}"
                store.file_path.replace(quarantine_path)
                quarantined_to = quarantine_path.name

            # 1. Try rolling .bak file
            if store.backup_path.exists():
                try:
                    raw = store.backup_path.read_text(encoding="utf-8")
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict) and isinstance(parsed.get("records"), list):
                        store.file_path.write_text(raw, encoding="utf-8")
                        return {
                            "collection": collection_name,
                            "recovered_from": "rolling_bak",
                            "quarantined_file": quarantined_to,
                            "record_count": len(parsed["records"]),
                        }
                except (OSError, json.JSONDecodeError):
                    pass

            # 2. Try latest valid ZIP backup
            if self.backups_dir.exists():
                for archive_path in sorted(self.backups_dir.glob("*.zip"), reverse=True):
                    try:
                        with zipfile.ZipFile(archive_path, "r") as zf:
                            arcname = f"{collection_name}/records.json"
                            if arcname in zf.namelist():
                                raw = zf.read(arcname).decode("utf-8")
                                parsed = json.loads(raw)
                                if isinstance(parsed, dict) and isinstance(
                                    parsed.get("records"), list
                                ):
                                    store.file_path.write_text(raw, encoding="utf-8")
                                    return {
                                        "collection": collection_name,
                                        "recovered_from": archive_path.name,
                                        "quarantined_file": quarantined_to,
                                        "record_count": len(parsed["records"]),
                                    }
                    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError):
                        continue

        # 3. Fallback: initialize clean empty envelope
        store.write_all([])
        return {
            "collection": collection_name,
            "recovered_from": "clean_empty_envelope",
            "quarantined_file": quarantined_to,
            "record_count": 0,
        }
