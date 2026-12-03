"""Secure image upload service with extension, MIME, magic-byte, and size validation."""

import uuid
from pathlib import Path

from fastapi import UploadFile, status

from app.config import Settings
from app.core.exceptions import AppError, ValidationError

ALLOWED_UPLOAD_FOLDERS = frozenset({"products", "categories", "gallery", "blogs", "profiles"})
ALLOWED_EXTENSIONS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
ALLOWED_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})


def _verify_image_magic_bytes(data: bytes, ext: str) -> bool:
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


class UploadService:
    """Handles validated image uploads into app/static/uploads/<folder>/."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.upload_root = settings.upload_path.resolve()
        self.upload_root.mkdir(parents=True, exist_ok=True)

    async def save_image(self, file: UploadFile, folder: str) -> dict[str, str | int]:
        """Validate and persist an uploaded image with a safe UUID filename."""
        if folder not in ALLOWED_UPLOAD_FOLDERS:
            raise ValidationError(f"Invalid upload folder '{folder}'.")

        original_name = Path(file.filename or "").name
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValidationError(
                "Unsupported file extension. Only .jpg, .jpeg, .png, and .webp are allowed."
            )

        content_type = (file.content_type or "").lower()
        if content_type not in ALLOWED_MIME_TYPES:
            raise ValidationError("Unsupported MIME type. Only JPEG, PNG, and WEBP are allowed.")

        max_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        data = await file.read(max_bytes + 1)
        if not data:
            raise ValidationError("Uploaded file is empty.")
        if len(data) > max_bytes:
            raise AppError(
                message=(
                    f"File exceeds maximum allowed size of "
                    f"{self.settings.max_upload_size_mb} MB."
                ),
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                code="FILE_TOO_LARGE",
            )

        if not _verify_image_magic_bytes(data, ext):
            raise ValidationError("File content does not match the declared image format.")

        target_dir = (self.upload_root / folder).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_filename = f"{uuid.uuid4().hex}{ext}"
        target_path = (target_dir / safe_filename).resolve()

        if not target_path.is_relative_to(self.upload_root):
            raise ValidationError("Invalid upload destination path.")

        target_path.write_bytes(data)
        return {
            "filename": safe_filename,
            "folder": folder,
            "url": f"/static/uploads/{folder}/{safe_filename}",
            "size_bytes": len(data),
            "content_type": content_type,
        }

    def delete_image(self, folder: str, filename: str) -> bool:
        """Safely delete an uploaded image if it exists inside upload_root."""
        if folder not in ALLOWED_UPLOAD_FOLDERS:
            raise ValidationError("Invalid upload folder.")
        if "/" in filename or "\\" in filename or ".." in filename:
            raise ValidationError("Invalid filename.")
        target_path = (self.upload_root / folder / filename).resolve()
        if not target_path.is_relative_to(self.upload_root):
            raise ValidationError("Invalid file path.")
        if target_path.is_file():
            target_path.unlink()
            return True
        return False
