"""Domain models for blogs, gallery, reviews, inquiries, and website settings."""

from enum import StrEnum

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class BlogStatus(StrEnum):
    """Publication status for blog articles."""

    DRAFT = "draft"
    PUBLISHED = "published"


class ReviewStatus(StrEnum):
    """Moderation status for customer reviews."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class InquiryStatus(StrEnum):
    """Workflow status for customer contact inquiries."""

    PENDING = "pending"
    READ = "read"
    REPLIED = "replied"
    ARCHIVED = "archived"


class BlogPost(BaseEntity):
    """Blog article persisted in JSON storage."""

    title: str = Field(min_length=3, max_length=180)
    slug: str = Field(min_length=3, max_length=200)
    category: str = Field(default="Culinary Stories", max_length=80)
    excerpt: str = Field(default="", max_length=500)
    body: list[str] = Field(default_factory=list)
    cover_image: str | None = None
    author: str = Field(default="THE GRAND FEAST Team", max_length=80)
    status: BlogStatus = BlogStatus.DRAFT
    seo_title: str | None = Field(default=None, max_length=180)
    seo_description: str | None = Field(default=None, max_length=320)


class GalleryItem(BaseEntity):
    """Gallery image metadata persisted in JSON storage."""

    title: str = Field(min_length=2, max_length=120)
    category: str = Field(default="food", max_length=40)
    caption: str = Field(default="", max_length=300)
    image_url: str
    display_order: int = 0
    is_active: bool = True


class Review(BaseEntity):
    """Customer review persisted in JSON storage."""

    customer_id: str | None = None
    customer_name: str = Field(min_length=2, max_length=100)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=5, max_length=1000)
    is_verified_order: bool = False
    order_id: str | None = None
    status: ReviewStatus = ReviewStatus.PENDING
    admin_reply: str | None = Field(default=None, max_length=600)


class ContactInquiry(BaseEntity):
    """Customer contact inquiry persisted in JSON storage."""

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    phone: str | None = Field(default=None, max_length=30)
    subject: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=5, max_length=2000)
    status: InquiryStatus = InquiryStatus.PENDING


class WebsiteSettings(BaseEntity):
    """Single-record restaurant website configuration persisted in JSON storage."""

    restaurant_name: str = "THE GRAND FEAST"
    tagline: str = "One Destination. Every Craving."
    logo_url: str = "/static/icons/logo.svg"
    phone: str = ""
    email: str = ""
    address: str = ""
    opening_hours: str = ""
    currency: str = "PKR"
    default_delivery_charge_pkr: int = Field(default=150, ge=0)
    free_delivery_threshold_pkr: int = Field(default=3000, ge=0)
    tax_rate_percent: float = Field(default=0.0, ge=0.0, le=50.0)
    whatsapp_number: str = ""
    facebook_url: str = ""
    instagram_url: str = ""
    seo_description: str = (
        "THE GRAND FEAST — One Destination. Every Craving. Multi-cuisine restaurant."
    )
