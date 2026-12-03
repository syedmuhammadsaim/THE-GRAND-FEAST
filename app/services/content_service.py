"""Content service for blogs, gallery, reviews, inquiries, and website settings."""

from fastapi import status

from app.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.content import (
    BlogPost,
    BlogStatus,
    ContactInquiry,
    GalleryItem,
    InquiryStatus,
    Review,
    ReviewStatus,
    WebsiteSettings,
)
from app.schemas.content import (
    BlogCreateRequest,
    BlogUpdateRequest,
    ContactInquiryRequest,
    GalleryCreateRequest,
    ReviewCreateRequest,
    ReviewModerateRequest,
    WebsiteSettingsUpdateRequest,
)
from app.services.catalog_service import slugify
from app.storage.json_store import generate_record_id
from app.storage.registry import StorageManager
from app.storage.repositories.base import PaginatedResult


class ContentService:
    """Manages blogs, gallery items, reviews, contact inquiries, and website settings."""

    def __init__(self, settings: Settings) -> None:
        manager = StorageManager(settings.data_path)
        self.blog_repo = manager.get_repository("blogs", BlogPost, id_prefix="blog")
        self.gallery_repo = manager.get_repository("gallery", GalleryItem, id_prefix="gal")
        self.review_repo = manager.get_repository("reviews", Review, id_prefix="rev")
        self.inquiry_repo = manager.get_repository("inquiries", ContactInquiry, id_prefix="inq")
        self.settings_repo = manager.get_repository("settings", WebsiteSettings, id_prefix="set")

    # --- Blogs ---
    def create_post(self, payload: BlogCreateRequest) -> BlogPost:
        slug = slugify(payload.title)
        if any(b.slug == slug for b in self.blog_repo.list_all()):
            slug = f"{slug}-{generate_record_id('b')[-4:]}"
        post = BlogPost(
            id=generate_record_id("blog"),
            title=payload.title.strip(),
            slug=slug,
            category=payload.category.strip(),
            excerpt=payload.excerpt.strip(),
            body=payload.body,
            cover_image=payload.cover_image,
            author=payload.author.strip(),
            status=payload.status,
            seo_title=payload.seo_title,
            seo_description=payload.seo_description,
        )
        return self.blog_repo.create(post)

    def list_posts(
        self,
        *,
        published_only: bool = True,
        search: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 12,
    ) -> PaginatedResult[BlogPost]:
        def _predicate(post: BlogPost) -> bool:
            if published_only and post.status != BlogStatus.PUBLISHED:
                return False
            if category and post.category.lower() != category.strip().lower():
                return False
            return True

        return self.blog_repo.query(
            predicate=_predicate,
            search=search,
            search_fields=("title", "excerpt", "category"),
            sort_key=lambda p: p.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def get_post_by_slug(self, slug: str, *, published_only: bool = True) -> BlogPost:
        for post in self.blog_repo.list_all():
            if post.slug == slug:
                if published_only and post.status != BlogStatus.PUBLISHED:
                    break
                return post
        raise NotFoundError("Blog article not found.")

    def update_post(self, post_id: str, payload: BlogUpdateRequest) -> BlogPost:
        updates = payload.model_dump(exclude_none=True)
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        return self.blog_repo.update(post_id, updates)

    def delete_post(self, post_id: str) -> bool:
        return self.blog_repo.delete(post_id)

    # --- Gallery ---
    def create_gallery_item(self, payload: GalleryCreateRequest) -> GalleryItem:
        item = GalleryItem(
            id=generate_record_id("gal"),
            title=payload.title.strip(),
            category=payload.category.strip().lower(),
            caption=payload.caption.strip(),
            image_url=payload.image_url,
            display_order=payload.display_order,
            is_active=payload.is_active,
        )
        return self.gallery_repo.create(item)

    def list_gallery_items(self, *, active_only: bool = True) -> list[GalleryItem]:
        items = self.gallery_repo.list_all()
        if active_only:
            items = [i for i in items if i.is_active]
        items.sort(key=lambda i: (i.display_order, i.created_at))
        return items

    def delete_gallery_item(self, item_id: str) -> bool:
        return self.gallery_repo.delete(item_id)

    # --- Reviews ---
    def submit_review(
        self,
        payload: ReviewCreateRequest,
        *,
        customer_id: str | None = None,
        is_verified_order: bool = False,
    ) -> Review:
        review = Review(
            id=generate_record_id("rev"),
            customer_id=customer_id,
            customer_name=payload.customer_name.strip(),
            rating=payload.rating,
            comment=payload.comment.strip(),
            is_verified_order=is_verified_order,
            order_id=payload.order_id,
            status=ReviewStatus.PENDING,
        )
        return self.review_repo.create(review)

    def list_reviews(
        self,
        *,
        approved_only: bool = True,
        status_filter: ReviewStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[Review]:
        def _predicate(r: Review) -> bool:
            if approved_only and r.status != ReviewStatus.APPROVED:
                return False
            if status_filter is not None and r.status != status_filter:
                return False
            return True

        return self.review_repo.query(
            predicate=_predicate,
            sort_key=lambda r: r.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def moderate_review(self, review_id: str, payload: ReviewModerateRequest) -> Review:
        updates: dict = {"status": payload.status}
        if payload.admin_reply is not None:
            updates["admin_reply"] = payload.admin_reply.strip()
        return self.review_repo.update(review_id, updates)

    def delete_review(self, review_id: str) -> bool:
        return self.review_repo.delete(review_id)

    # --- Contact Inquiries ---
    def submit_inquiry(self, payload: ContactInquiryRequest) -> ContactInquiry:
        inquiry = ContactInquiry(
            id=generate_record_id("inq"),
            full_name=payload.full_name.strip(),
            email=payload.email.strip().lower(),
            phone=payload.phone.strip() if payload.phone else None,
            subject=payload.subject.strip(),
            message=payload.message.strip(),
            status=InquiryStatus.PENDING,
        )
        return self.inquiry_repo.create(inquiry)

    def list_inquiries(
        self,
        *,
        status_filter: InquiryStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[ContactInquiry]:
        def _predicate(inq: ContactInquiry) -> bool:
            if status_filter is not None and inq.status != status_filter:
                return False
            return True

        return self.inquiry_repo.query(
            predicate=_predicate,
            sort_key=lambda i: i.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )

    def update_inquiry_status(
        self, inquiry_id: str, new_status: InquiryStatus
    ) -> ContactInquiry:
        return self.inquiry_repo.update(inquiry_id, {"status": new_status})

    def delete_inquiry(self, inquiry_id: str) -> bool:
        return self.inquiry_repo.delete(inquiry_id)

    # --- Website Settings ---
    def get_website_settings(self) -> WebsiteSettings:
        existing = self.settings_repo.list_all()
        if existing:
            return existing[0]
        try:
            return self.settings_repo.create(WebsiteSettings(id="site_settings"))
        except AppError as exc:
            if exc.status_code == status.HTTP_409_CONFLICT:
                return self.settings_repo.get_or_raise("site_settings")
            raise

    def update_website_settings(
        self, payload: WebsiteSettingsUpdateRequest
    ) -> WebsiteSettings:
        current = self.get_website_settings()
        updates = payload.model_dump(exclude_none=True)
        return self.settings_repo.update(current.id, updates)
