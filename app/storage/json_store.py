"""Atomic JSON file storage engine with schema versioning and safe identifiers."""

import json
import os
import re
import shutil
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.exceptions import AppError
from app.storage.file_lock import file_lock

SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,80}$")


class StorageError(AppError):
    """Base storage layer exception."""

    def __init__(self, message: str, status_code: int = 500, code: str = "STORAGE_ERROR") -> None:
        super().__init__(message=message, status_code=status_code, code=code)


class CorruptedStorageError(StorageError):
    """Raised when a JSON storage file is corrupted or fails envelope validation."""

    def __init__(self, message: str = "Storage file is corrupted.") -> None:
        super().__init__(message=message, status_code=500, code="CORRUPTED_STORAGE")


def generate_record_id(prefix: str = "rec") -> str:
    """Generate a unique, path-safe record identifier."""
    clean_prefix = re.sub(r"[^A-Za-z0-9_-]", "", prefix) or "rec"
    return f"{clean_prefix}_{uuid.uuid4().hex[:16]}"


def validate_record_id(record_id: str) -> str:
    """Validate record ID format to prevent path traversal or injection."""
    if not isinstance(record_id, str) or not SAFE_ID_PATTERN.match(record_id):
        raise StorageError(
            "Invalid record identifier format.",
            status_code=400,
            code="INVALID_RECORD_ID",
        )
    return record_id


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


class JsonStore:
    """Thread-safe, process-safe atomic JSON collection store."""

    def __init__(
        self,
        collection_dir: Path,
        collection_name: str,
        schema_version: int = 1,
        filename: str = "records.json",
    ) -> None:
        self.collection_dir = collection_dir
        self.collection_name = collection_name
        self.schema_version = schema_version
        self.file_path = collection_dir / filename
        self.backup_path = collection_dir / f"{filename}.bak"
        self.collection_dir.mkdir(parents=True, exist_ok=True)

    def _default_envelope(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "collection": self.collection_name,
            "updated_at": utc_now_iso(),
            "records": [],
        }

    def _validate_envelope(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise CorruptedStorageError(f"{self.collection_name}: root JSON must be an object.")
        if "records" not in data or not isinstance(data["records"], list):
            raise CorruptedStorageError(f"{self.collection_name}: missing or invalid 'records'.")
        if "schema_version" not in data or not isinstance(data["schema_version"], int):
            raise CorruptedStorageError(
                f"{self.collection_name}: missing or invalid 'schema_version'."
            )
        return data

    def _read_unlocked(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return self._default_envelope()
        try:
            raw = self.file_path.read_text(encoding="utf-8")
            if not raw.strip():
                raise CorruptedStorageError(f"{self.collection_name}: storage file is empty.")
            parsed = json.loads(raw)
            return self._validate_envelope(parsed)
        except json.JSONDecodeError as exc:
            raise CorruptedStorageError(
                f"{self.collection_name}: invalid JSON ({exc.msg})."
            ) from exc

    def _write_unlocked(self, envelope: dict[str, Any]) -> None:
        envelope["schema_version"] = self.schema_version
        envelope["collection"] = self.collection_name
        envelope["updated_at"] = utc_now_iso()

        # Keep rolling .bak of last known-good file before replacing
        if self.file_path.exists():
            try:
                shutil.copy2(self.file_path, self.backup_path)
            except OSError:
                pass

        serialized = json.dumps(envelope, indent=2, ensure_ascii=False, default=str)
        tmp_path = self.collection_dir / f".{self.file_path.name}.{uuid.uuid4().hex}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                fh.write(serialized)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self.file_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def ensure_initialized(self) -> None:
        """Create the collection file only if it does not already exist."""
        with file_lock(self.file_path):
            if not self.file_path.exists():
                self._write_unlocked(self._default_envelope())

    def read_envelope(self) -> dict[str, Any]:
        """Read and validate the full JSON envelope."""
        with file_lock(self.file_path):
            return self._read_unlocked()

    def read_all(self) -> list[dict[str, Any]]:
        """Read all raw record dictionaries."""
        return list(self.read_envelope()["records"])

    def write_all(self, records: list[dict[str, Any]]) -> None:
        """Atomically overwrite all records in the collection."""
        with file_lock(self.file_path):
            envelope = self._default_envelope()
            envelope["records"] = records
            self._write_unlocked(envelope)

    def atomic_update(
        self, mutator: Callable[[list[dict[str, Any]]], tuple[list[dict[str, Any]], Any]]
    ) -> Any:
        """Execute a read-modify-write cycle under a single exclusive file lock."""
        with file_lock(self.file_path):
            envelope = self._read_unlocked()
            updated_records, result = mutator(list(envelope["records"]))
            envelope["records"] = updated_records
            self._write_unlocked(envelope)
            return result
