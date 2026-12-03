"""Pydantic v2 schemas for blogs, gallery, reviews, inquiries, and website settings."""

from pydantic import BaseModel, Field

from app.models.content import BlogStatus, InquiryStatus, ReviewStatus


class BlogCreateRequest(BaseModel):
    """Create a blog post."""

    title: str = Field(min_length=3, max_length=180)
    category: str = Field(default="Culinary Stories", max_length=80)
    excerpt: str = Field(default="", max_length=500)
    body: list[str] = Field(default_factory=list)
    cover_image: str | None = None
    author: str = Field(default="THE GRAND FEAST Team", max_length=80)
    status: BlogStatus = BlogStatus.DRAFT
    seo_title: str | None = Field(default=None, max_length=180)
    seo_description: str | None = Field(default=None, max_length=320)


class BlogUpdateRequest(BaseModel):
    """Update a blog post."""

    title: str | None = Field(default=None, min_length=3, max_length=180)
    category: str | None = Field(default=None, max_length=80)
    excerpt: str | None = Field(default=None, max_length=500)
    body: list[str] | None = None
    cover_image: str | None = None
    author: str | None = Field(default=None, max_length=80)
    status: BlogStatus | None = None
    seo_title: str | None = None
    seo_description: str | None = None


class GalleryCreateRequest(BaseModel):
    """Create a gallery entry."""

    title: str = Field(min_length=2, max_length=120)
    category: str = Field(default="food", max_length=40)
    caption: str = Field(default="", max_length=300)
    image_url: str
    display_order: int = 0
    is_active: bool = True


class ReviewCreateRequest(BaseModel):
    """Submit a customer review for moderation."""

    customer_name: str = Field(min_length=2, max_length=100)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=5, max_length=1000)
    order_id: str | None = None


class ReviewModerateRequest(BaseModel):
    """Moderate a review (approve/reject + optional admin reply)."""

    status: ReviewStatus
    admin_reply: str | None = Field(default=None, max_length=600)


class ContactInquiryRequest(BaseModel):
    """Submit a customer contact inquiry."""

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    phone: str | None = Field(default=None, max_length=30)
    subject: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=5, max_length=2000)


class InquiryStatusUpdateRequest(BaseModel):
    """Update inquiry workflow status."""

    status: InquiryStatus


class WebsiteSettingsUpdateRequest(BaseModel):
    """Update website settings."""

    restaurant_name: str | None = None
    tagline: str | None = None
    logo_url: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    opening_hours: str | None = None
    default_delivery_charge_pkr: int | None = Field(default=None, ge=0)
    free_delivery_threshold_pkr: int | None = Field(default=None, ge=0)
    tax_rate_percent: float | None = Field(default=None, ge=0.0, le=50.0)
    whatsapp_number: str | None = None
    facebook_url: str | None = None
    instagram_url: str | None = None
    seo_description: str | None = None
