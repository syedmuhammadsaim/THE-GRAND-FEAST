"""Repository abstraction and Pydantic-validated JSON repository implementation."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import UTC, datetime
from math import ceil
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import NotFoundError
from app.storage.json_store import (
    JsonStore,
    StorageError,
    generate_record_id,
    validate_record_id,
)


class BaseEntity(BaseModel):
    """Base domain entity persisted in JSON storage."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    id: str = Field(default_factory=lambda: generate_record_id("rec"))
    schema_version: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PaginatedResult[T: BaseEntity](BaseModel):
    """Standard paginated query result."""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class BaseRepository[T: BaseEntity](ABC):
    """Storage-agnostic repository interface for future database portability."""

    @abstractmethod
    def create(self, entity: T) -> T:
        """Persist a new entity."""

    @abstractmethod
    def get_by_id(self, record_id: str) -> T | None:
        """Fetch an entity by its unique ID, or return None."""

    @abstractmethod
    def get_or_raise(self, record_id: str) -> T:
        """Fetch an entity by ID or raise NotFoundError."""

    @abstractmethod
    def list_all(self) -> list[T]:
        """Return all entities in the collection."""

    @abstractmethod
    def query(
        self,
        *,
        predicate: Callable[[T], bool] | None = None,
        search: str | None = None,
        search_fields: tuple[str, ...] = (),
        sort_key: Callable[[T], Any] | None = None,
        descending: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[T]:
        """Filter, search, sort, and paginate entities."""

    @abstractmethod
    def update(self, record_id: str, mutator: Callable[[T], T] | dict[str, Any]) -> T:
        """Atomically update an existing entity."""

    @abstractmethod
    def delete(self, record_id: str) -> bool:
        """Delete an entity by ID. Returns True if deleted, False if not found."""

    @abstractmethod
    def count(self, predicate: Callable[[T], bool] | None = None) -> int:
        """Count entities matching an optional predicate."""


class JsonRepository[T: BaseEntity](BaseRepository[T]):
    """JSON-backed repository with Pydantic v2 validation and atomic concurrency control."""

    def __init__(
        self,
        store: JsonStore,
        model_cls: type[T],
        id_prefix: str = "rec",
    ) -> None:
        self.store = store
        self.model_cls = model_cls
        self.id_prefix = id_prefix

    def _to_model(self, raw: dict[str, Any]) -> T:
        return self.model_cls.model_validate(raw)

    def _to_dict(self, entity: T) -> dict[str, Any]:
        return entity.model_dump(mode="json")

    def create(self, entity: T) -> T:
        if not entity.id:
            entity.id = generate_record_id(self.id_prefix)
        validate_record_id(entity.id)
        now = datetime.now(UTC)
        entity.created_at = now
        entity.updated_at = now
        entity.schema_version = self.store.schema_version

        def _mutator(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], T]:
            if any(r.get("id") == entity.id for r in records):
                raise StorageError(
                    f"Record with id '{entity.id}' already exists.",
                    status_code=409,
                    code="DUPLICATE_RECORD",
                )
            records.append(self._to_dict(entity))
            return records, entity

        return self.store.atomic_update(_mutator)

    def get_by_id(self, record_id: str) -> T | None:
        validate_record_id(record_id)
        for raw in self.store.read_all():
            if raw.get("id") == record_id:
                return self._to_model(raw)
        return None

    def get_or_raise(self, record_id: str) -> T:
        entity = self.get_by_id(record_id)
        if entity is None:
            raise NotFoundError(f"{self.store.collection_name} record '{record_id}' not found.")
        return entity

    def list_all(self) -> list[T]:
        return [self._to_model(raw) for raw in self.store.read_all()]

    def query(
        self,
        *,
        predicate: Callable[[T], bool] | None = None,
        search: str | None = None,
        search_fields: tuple[str, ...] = (),
        sort_key: Callable[[T], Any] | None = None,
        descending: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[T]:
        page = max(1, page)
        page_size = max(1, min(page_size, 200))
        items = self.list_all()

        if predicate is not None:
            items = [item for item in items if predicate(item)]

        if search and search.strip() and search_fields:
            needle = search.strip().lower()
            filtered: list[T] = []
            for item in items:
                for field_name in search_fields:
                    val = getattr(item, field_name, "")
                    if val is not None and needle in str(val).lower():
                        filtered.append(item)
                        break
            items = filtered

        if sort_key is not None:
            items.sort(key=sort_key, reverse=descending)

        total = len(items)
        total_pages = max(1, ceil(total / page_size)) if total > 0 else 1
        start = (page - 1) * page_size
        end = start + page_size
        return PaginatedResult(
            items=items[start:end],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def update(self, record_id: str, mutator: Callable[[T], T] | dict[str, Any]) -> T:
        validate_record_id(record_id)

        def _mutator(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], T]:
            for idx, raw in enumerate(records):
                if raw.get("id") == record_id:
                    current = self._to_model(raw)
                    if callable(mutator):
                        updated = mutator(current)
                    else:
                        merged = current.model_dump()
                        merged.update(mutator)
                        updated = self.model_cls.model_validate(merged)
                    updated.id = record_id
                    updated.created_at = current.created_at
                    updated.updated_at = datetime.now(UTC)
                    updated.schema_version = self.store.schema_version
                    records[idx] = self._to_dict(updated)
                    return records, updated
            raise NotFoundError(f"{self.store.collection_name} record '{record_id}' not found.")

        return self.store.atomic_update(_mutator)

    def delete(self, record_id: str) -> bool:
        validate_record_id(record_id)

        def _mutator(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
            remaining = [r for r in records if r.get("id") != record_id]
            if len(remaining) == len(records):
                return records, False
            return remaining, True

        return self.store.atomic_update(_mutator)

    def count(self, predicate: Callable[[T], bool] | None = None) -> int:
        items = self.list_all()
        if predicate is None:
            return len(items)
        return sum(1 for item in items if predicate(item))
