"""Phase 3 tests: JSON storage CRUD, pagination, concurrency, backup/restore, and recovery."""

import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.core.exceptions import NotFoundError
from app.storage import (
    BackupValidationError,
    BaseEntity,
    CorruptedStorageError,
    StorageError,
    StorageManager,
    generate_record_id,
)


class SampleDish(BaseEntity):
    """Test entity for storage verification."""

    name: str
    category: str
    price_pkr: int
    stock: int = 10


def test_crud_and_safe_ids(tmp_path: Path) -> None:
    """Repository supports full CRUD, duplicate protection, and safe ID validation."""
    manager = StorageManager(tmp_path / "data")
    manager.initialize_collections()
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")

    created = repo.create(
        SampleDish(
            id=generate_record_id("dish"),
            name="Chicken Tikka",
            category="BBQ & Grill",
            price_pkr=650,
        )
    )
    assert created.id.startswith("dish_")
    assert repo.count() == 1

    fetched = repo.get_or_raise(created.id)
    assert fetched.name == "Chicken Tikka"

    updated = repo.update(created.id, {"price_pkr": 700})
    assert updated.price_pkr == 700
    assert updated.created_at == created.created_at

    # Duplicate ID rejected
    with pytest.raises(StorageError):
        repo.create(created)

    # Path traversal ID rejected
    with pytest.raises(StorageError):
        repo.get_by_id("../etc/passwd")

    assert repo.delete(created.id) is True
    assert repo.delete(created.id) is False
    with pytest.raises(NotFoundError):
        repo.get_or_raise(created.id)


def test_search_filter_sort_and_pagination(tmp_path: Path) -> None:
    """Repository query supports predicate filtering, text search, sorting, and pagination."""
    manager = StorageManager(tmp_path / "data")
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")

    dishes = [
        ("Mutton Biryani", "Biryani & Rice", 1450),
        ("Chicken Biryani", "Biryani & Rice", 950),
        ("Crown Pizza", "Pizza", 2150),
        ("Zinger Burger", "Burgers", 750),
        ("Beef Seekh Kebab", "BBQ & Grill", 1100),
    ]
    for name, cat, price in dishes:
        repo.create(
            SampleDish(id=generate_record_id("dish"), name=name, category=cat, price_pkr=price)
        )

    page1 = repo.query(
        search="biryani",
        search_fields=("name", "category"),
        sort_key=lambda d: d.price_pkr,
        descending=False,
        page=1,
        page_size=1,
    )
    assert page1.total == 2
    assert page1.total_pages == 2
    assert len(page1.items) == 1
    assert page1.items[0].name == "Chicken Biryani"

    expensive = repo.query(predicate=lambda d: d.price_pkr >= 1400)
    assert expensive.total == 2


def test_startup_never_overwrites_existing_data(tmp_path: Path) -> None:
    """Calling initialize_collections() must preserve existing records."""
    manager = StorageManager(tmp_path / "data")
    manager.initialize_collections()
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")
    repo.create(
        SampleDish(
            id=generate_record_id("dish"),
            name="Malai Boti",
            category="BBQ & Grill",
            price_pkr=1200,
        )
    )

    manager.initialize_collections()
    assert repo.count() == 1


def test_concurrent_writes_and_atomic_updates(tmp_path: Path) -> None:
    """Concurrent multi-threaded creates and atomic stock updates lose zero writes."""
    manager = StorageManager(tmp_path / "data")
    manager.initialize_collections()
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")

    counter_item = repo.create(
        SampleDish(
            id="dish_shared_stock",
            name="Shared Stock Item",
            category="Fast Food",
            price_pkr=500,
            stock=100,
        )
    )

    def _worker(idx: int) -> None:
        repo.create(
            SampleDish(
                id=f"dish_worker_{idx}",
                name=f"Dish {idx}",
                category="Fast Food",
                price_pkr=500 + idx,
            )
        )
        repo.update(
            counter_item.id,
            lambda entity: entity.model_copy(update={"stock": entity.stock - 1}),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_worker, range(20)))

    assert repo.count() == 21
    assert repo.get_or_raise(counter_item.id).stock == 80


def test_backup_validation_and_restore(tmp_path: Path) -> None:
    """BackupService creates validated archives, detects tampering, and restores safely."""
    manager = StorageManager(tmp_path / "data")
    manager.initialize_collections()
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")
    dish = repo.create(
        SampleDish(
            id=generate_record_id("dish"),
            name="Peshawari Karahi",
            category="Pakistani & Desi Food",
            price_pkr=2850,
        )
    )

    backup_meta = manager.backup_service.create_backup(label="phase3_test")
    assert len(manager.backup_service.list_backups()) == 1

    # Mutate live data after backup
    repo.delete(dish.id)
    assert repo.count() == 0

    # Restore from backup
    restore_info = manager.backup_service.restore_backup(backup_meta["filename"])
    assert "products" in restore_info["restored_collections"]
    assert repo.count() == 1
    assert repo.get_or_raise(dish.id).name == "Peshawari Karahi"

    # Tampered archive must fail validation
    bad_zip = tmp_path / "data" / "backups" / "tampered.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("products/records.json", "{}")
    with pytest.raises(BackupValidationError):
        manager.backup_service.validate_backup(bad_zip)


def test_corrupted_file_detection_and_recovery(tmp_path: Path) -> None:
    """RecoveryService detects corrupted JSON, quarantines it, and recovers from .bak."""
    manager = StorageManager(tmp_path / "data")
    manager.initialize_collections()
    repo = manager.get_repository("products", SampleDish, id_prefix="dish")
    repo.create(
        SampleDish(
            id=generate_record_id("dish"),
            name="Lahori Chargha",
            category="BBQ & Grill",
            price_pkr=1900,
        )
    )
    # Trigger a second write so .bak contains the valid previous snapshot
    repo.create(
        SampleDish(
            id=generate_record_id("dish"),
            name="Chapli Kebab",
            category="BBQ & Grill",
            price_pkr=850,
        )
    )

    # Corrupt live file
    store = manager.get_store("products")
    store.file_path.write_text("{corrupted-json", encoding="utf-8")

    with pytest.raises(CorruptedStorageError):
        store.read_all()

    report = manager.recovery_service.check_integrity()
    assert report["status"] == "corrupted_detected"
    assert report["corrupted"][0]["collection"] == "products"

    rec = manager.recovery_service.recover_collection("products")
    assert rec["recovered_from"] == "rolling_bak"
    assert rec["quarantined_file"] is not None
    assert repo.count() >= 1
