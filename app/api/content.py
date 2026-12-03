"""API endpoints for blogs, gallery, reviews, contact inquiries, settings, and uploads."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.core.permissions import UserRole
from app.dependencies import (
    get_content_service,
    get_optional_customer,
    get_upload_service,
    require_staff_roles,
)
from app.models.content import InquiryStatus, ReviewStatus
from app.models.customer import Customer
from app.models.staff import StaffUser
from app.schemas.content import (
    BlogCreateRequest,
    BlogUpdateRequest,
    ContactInquiryRequest,
    GalleryCreateRequest,
    InquiryStatusUpdateRequest,
    ReviewCreateRequest,
    ReviewModerateRequest,
    WebsiteSettingsUpdateRequest,
)
from app.services.content_service import ContentService
from app.services.upload_service import UploadService

router = APIRouter(prefix="/api", tags=["Content & Uploads"])

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)


# --- Blogs ---
@router.get("/blogs")
async def list_blogs(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    service: ContentService = Depends(get_content_service),
) -> dict:
    res = service.list_posts(
        published_only=True, search=q, category=category, page=page, page_size=page_size
    )
    return {
        "success": True,
        "items": [p.model_dump(mode="json") for p in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.get("/blogs/{slug}")
async def get_blog_post(
    slug: str,
    service: ContentService = Depends(get_content_service),
) -> dict:
    post = service.get_post_by_slug(slug, published_only=True)
    return {"success": True, "item": post.model_dump(mode="json")}


@router.post("/blogs", status_code=status.HTTP_201_CREATED)
async def create_blog_post(
    payload: BlogCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    created = service.create_post(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.patch("/blogs/{post_id}")
async def update_blog_post(
    post_id: str,
    payload: BlogUpdateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    updated = service.update_post(post_id, payload)
    return {"success": True, "item": updated.model_dump(mode="json")}


@router.delete("/blogs/{post_id}")
async def delete_blog_post(
    post_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    return {"success": True, "deleted": service.delete_post(post_id)}


# --- Gallery ---
@router.get("/gallery")
async def list_gallery(
    service: ContentService = Depends(get_content_service),
) -> dict:
    items = service.list_gallery_items(active_only=True)
    return {"success": True, "items": [i.model_dump(mode="json") for i in items]}


@router.post("/gallery", status_code=status.HTTP_201_CREATED)
async def create_gallery(
    payload: GalleryCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    created = service.create_gallery_item(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.delete("/gallery/{item_id}")
async def delete_gallery(
    item_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    return {"success": True, "deleted": service.delete_gallery_item(item_id)}


# --- Reviews ---
@router.get("/reviews")
async def list_approved_reviews(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: ContentService = Depends(get_content_service),
) -> dict:
    res = service.list_reviews(approved_only=True, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [r.model_dump(mode="json") for r in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
async def submit_review(
    payload: ReviewCreateRequest,
    customer: Customer | None = Depends(get_optional_customer),
    service: ContentService = Depends(get_content_service),
) -> dict:
    created = service.submit_review(
        payload,
        customer_id=customer.id if customer else None,
        is_verified_order=False,
    )
    return {
        "success": True,
        "message": "Review submitted and awaiting moderation.",
        "item": created.model_dump(mode="json"),
    }


@router.patch("/reviews/{review_id}/moderate")
async def moderate_review(
    review_id: str,
    payload: ReviewModerateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    updated = service.moderate_review(review_id, payload)
    return {"success": True, "item": updated.model_dump(mode="json")}


@router.delete("/reviews/{review_id}")
async def delete_review(
    review_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    return {"success": True, "deleted": service.delete_review(review_id)}


# --- Contact Inquiries ---
@router.post("/contact", status_code=status.HTTP_201_CREATED)
async def submit_contact_inquiry(
    payload: ContactInquiryRequest,
    service: ContentService = Depends(get_content_service),
) -> dict:
    created = service.submit_inquiry(payload)
    return {
        "success": True,
        "message": "Your inquiry has been received. Our team will respond shortly.",
        "inquiry_id": created.id,
    }


@router.get("/contact")
async def list_contact_inquiries(
    status_filter: InquiryStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    res = service.list_inquiries(status_filter=status_filter, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [i.model_dump(mode="json") for i in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.patch("/contact/{inquiry_id}")
async def update_inquiry_status(
    inquiry_id: str,
    payload: InquiryStatusUpdateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    updated = service.update_inquiry_status(inquiry_id, payload.status)
    return {"success": True, "item": updated.model_dump(mode="json")}


@router.delete("/contact/{inquiry_id}")
async def delete_inquiry(
    inquiry_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    return {"success": True, "deleted": service.delete_inquiry(inquiry_id)}


# --- Website Settings ---
@router.get("/settings")
async def get_public_settings(
    service: ContentService = Depends(get_content_service),
) -> dict:
    ws = service.get_website_settings()
    return {"success": True, "settings": ws.model_dump(mode="json")}


@router.patch("/settings")
async def update_settings(
    payload: WebsiteSettingsUpdateRequest,
    _staff: StaffUser = Depends(require_staff_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN)),
    service: ContentService = Depends(get_content_service),
) -> dict:
    updated = service.update_website_settings(payload)
    return {"success": True, "settings": updated.model_dump(mode="json")}


# --- Secure File Uploads ---
@router.post("/uploads", status_code=status.HTTP_201_CREATED)
async def upload_image(
    folder: str = Form("products"),
    file: UploadFile = File(...),
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    upload_service: UploadService = Depends(get_upload_service),
) -> dict:
    result = await upload_service.save_image(file, folder)
    return {"success": True, **result}


@router.delete("/uploads/{folder}/{filename}")
async def delete_uploaded_image(
    folder: str,
    filename: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    upload_service: UploadService = Depends(get_upload_service),
) -> dict:
    deleted = upload_service.delete_image(folder, filename)
    return {"success": True, "deleted": deleted}


# Keep ReviewStatus imported cleanly for potential future query usage
_ = ReviewStatus.APPROVED
