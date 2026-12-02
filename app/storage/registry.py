"""Storage registry and repository factory for JSON collections."""

from pathlib import Path

from app.config import DATA_COLLECTIONS
from app.storage.backup_service import BackupService
from app.storage.json_store import JsonStore
from app.storage.recovery_service import RecoveryService
from app.storage.repositories.base import BaseEntity, JsonRepository


class StorageManager:
    """Centralized coordinator for JSON stores, repositories, backups, and recovery."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path
        self.backup_service = BackupService(data_path)
        self.recovery_service = RecoveryService(data_path)

    def get_store(self, collection_name: str, schema_version: int = 1) -> JsonStore:
        """Return a JsonStore for the given collection."""
        if collection_name not in DATA_COLLECTIONS or collection_name == "backups":
            raise ValueError(f"Unknown storage collection: {collection_name}")
        return JsonStore(
            collection_dir=self.data_path / collection_name,
            collection_name=collection_name,
            schema_version=schema_version,
        )

    def get_repository[T: BaseEntity](
        self,
        collection_name: str,
        model_cls: type[T],
        id_prefix: str = "rec",
        schema_version: int = 1,
    ) -> JsonRepository[T]:
        """Instantiate a typed JsonRepository for a domain entity."""
        store = self.get_store(collection_name, schema_version=schema_version)
        return JsonRepository(store=store, model_cls=model_cls, id_prefix=id_prefix)

    def initialize_collections(self) -> None:
        """Ensure every collection has a valid records.json without overwriting existing data."""
        for col in DATA_COLLECTIONS:
            if col == "backups":
                (self.data_path / "backups").mkdir(parents=True, exist_ok=True)
                continue
            self.get_store(col).ensure_initialized()
