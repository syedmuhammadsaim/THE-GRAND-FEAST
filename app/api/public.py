"""Public customer-facing web pages and SEO routes backed by JSON services."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.templating import Jinja2Templates

from app.api.public_data import (
    FAQ_ITEMS,
    LEGAL_PAGES,
    MENU_CATEGORIES,
    SHOWCASE_BLOG_POSTS,
    SHOWCASE_DEALS,
    SHOWCASE_GALLERY,
    SHOWCASE_MENU_ITEMS,
)
from app.dependencies import (
    get_catalog_service,
    get_content_service,
    get_optional_customer,
)
from app.models.catalog import Product
from app.models.customer import Customer
from app.services.catalog_service import CatalogService
from app.services.content_service import ContentService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def _product_to_view(p: Product) -> dict:
    tag = "Best Seller" if p.is_best_seller else ("Featured" if p.is_featured else None)
    old_price = (
        p.regular_price_pkr
        if p.discounted_price_pkr is not None and p.discounted_price_pkr < p.regular_price_pkr
        else None
    )
    return {
        "id": p.id,
        "name": p.name,
        "category": p.category_name,
        "description": p.description,
        "price": p.effective_price_pkr,
        "old_price": old_price,
        "prep_time": p.prep_time_minutes,
        "is_veg": p.is_vegetarian,
        "is_available": p.is_available and p.stock_quantity > 0,
        "allergens": ", ".join(p.allergens) if p.allergens else None,
        "tag": tag,
        "image": p.image_url or "/static/images/food-placeholder.svg",
    }


def _ctx(
    request: Request,
    active_page: str,
    page_title: str,
    customer: Customer | None = None,
    **extra: object,
) -> dict:
    return {
        "request": request,
        "active_page": active_page,
        "page_title": f"{page_title} | THE GRAND FEAST",
        "canonical_url": str(request.url).split("?")[0],
        "current_customer": customer,
        **extra,
    }


@router.get("/", response_class=HTMLResponse)
async def home_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
    catalog: CatalogService = Depends(get_catalog_service),
) -> HTMLResponse:
    cats = [c.name for c in catalog.list_categories(active_only=True)] or list(MENU_CATEGORIES)
    live_products = catalog.list_products(available_only=True, page=1, page_size=6).items
    featured_items = (
        [_product_to_view(p) for p in live_products[:3]]
        if live_products
        else SHOWCASE_MENU_ITEMS[:3]
    )
    return templates.TemplateResponse(
        request,
        "public/home.html",
        _ctx(
            request,
            "home",
            "One Destination. Every Craving.",
            customer=customer,
            categories=cats,
            featured_items=featured_items,
        ),
    )


@router.get("/about", response_class=HTMLResponse)
async def about_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/about.html", _ctx(request, "about", "About Us", customer=customer)
    )


@router.get("/menu", response_class=HTMLResponse)
async def menu_page(
    request: Request,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=0),
    sort: str = Query(default="featured"),
    customer: Customer | None = Depends(get_optional_customer),
    catalog: CatalogService = Depends(get_catalog_service),
) -> HTMLResponse:
    live_cats = catalog.list_categories(active_only=True)
    cats = [c.name for c in live_cats] if live_cats else list(MENU_CATEGORIES)

    if catalog.product_repo.count() > 0:
        res = catalog.list_products(
            search=q,
            category_name=category,
            max_price=max_price,
            sort_by=sort,
            page=1,
            page_size=100,
        )
        items = [_product_to_view(p) for p in res.items]
    else:
        items = list(SHOWCASE_MENU_ITEMS)
        if q:
            needle = q.strip().lower()
            items = [
                i
                for i in items
                if needle in i["name"].lower()
                or needle in i["category"].lower()
                or needle in i["description"].lower()
            ]
        if category:
            items = [i for i in items if i["category"].lower() == category.strip().lower()]
        if max_price is not None:
            items = [i for i in items if i["price"] <= max_price]
        if sort == "price_asc":
            items.sort(key=lambda x: x["price"])
        elif sort == "price_desc":
            items.sort(key=lambda x: x["price"], reverse=True)
        elif sort == "name_asc":
            items.sort(key=lambda x: x["name"].lower())

    return templates.TemplateResponse(
        request,
        "public/menu.html",
        _ctx(
            request,
            "menu",
            "Menu",
            customer=customer,
            categories=cats,
            menu_items=items,
            search_query=q or "",
            selected_category=category or "",
            max_price=max_price if max_price is not None else "",
            sort_by=sort,
        ),
    )


@router.get("/deals", response_class=HTMLResponse)
async def deals_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
    catalog: CatalogService = Depends(get_catalog_service),
) -> HTMLResponse:
    live_deals = catalog.list_deals(active_only=True)
    if live_deals:
        deals_view = [
            {
                "title": d.title,
                "deal_type": f"{d.deal_type.value.title()} Deal",
                "discount_label": (
                    f"{d.discount_value}% OFF"
                    if d.discount_type.value == "percentage"
                    else f"PKR {d.discount_value:,} OFF"
                ),
                "description": d.description,
                "min_order": d.min_order_pkr,
                "coupon_code": d.coupon_code,
            }
            for d in live_deals
        ]
    else:
        deals_view = SHOWCASE_DEALS
    return templates.TemplateResponse(
        request,
        "public/deals.html",
        _ctx(request, "deals", "Special Deals", customer=customer, deals=deals_view),
    )


@router.get("/blog", response_class=HTMLResponse)
async def blog_page(
    request: Request,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    customer: Customer | None = Depends(get_optional_customer),
    content: ContentService = Depends(get_content_service),
) -> HTMLResponse:
    if content.blog_repo.count() > 0:
        res = content.list_posts(published_only=True, search=q, category=category)
        posts = [
            {
                "slug": p.slug,
                "title": p.title,
                "category": p.category,
                "author": p.author,
                "published_at": p.created_at.strftime("%Y-%m-%d"),
                "cover_image": p.cover_image or "/static/images/food-placeholder.svg",
                "excerpt": p.excerpt,
                "body": p.body,
            }
            for p in res.items
        ]
        blog_categories = sorted({p["category"] for p in posts})
    else:
        posts = list(SHOWCASE_BLOG_POSTS)
        if q:
            needle = q.strip().lower()
            posts = [
                p for p in posts if needle in p["title"].lower() or needle in p["excerpt"].lower()
            ]
        if category:
            posts = [p for p in posts if p["category"].lower() == category.strip().lower()]
        blog_categories = sorted({p["category"] for p in SHOWCASE_BLOG_POSTS})

    return templates.TemplateResponse(
        request,
        "public/blog.html",
        _ctx(
            request,
            "blog",
            "Blog",
            customer=customer,
            posts=posts,
            blog_categories=blog_categories,
            search_query=q or "",
            selected_category=category or "",
        ),
    )


@router.get("/blog/{slug}", response_class=HTMLResponse)
async def blog_detail_page(
    request: Request,
    slug: str,
    customer: Customer | None = Depends(get_optional_customer),
    content: ContentService = Depends(get_content_service),
) -> HTMLResponse:
    if content.blog_repo.count() > 0:
        live = content.get_post_by_slug(slug, published_only=True)
        post = {
            "slug": live.slug,
            "title": live.title,
            "category": live.category,
            "author": live.author,
            "published_at": live.created_at.strftime("%Y-%m-%d"),
            "cover_image": live.cover_image or "/static/images/food-placeholder.svg",
            "excerpt": live.excerpt,
            "body": live.body,
        }
        related = [
            {"slug": p.slug, "title": p.title, "category": p.category}
            for p in content.list_posts(published_only=True).items
            if p.slug != slug
        ][:2]
    else:
        post = next((p for p in SHOWCASE_BLOG_POSTS if p["slug"] == slug), None)
        if post is None:
            raise HTTPException(status_code=404, detail="Article not found.")
        related = [p for p in SHOWCASE_BLOG_POSTS if p["slug"] != slug][:2]

    return templates.TemplateResponse(
        request,
        "public/blog_detail.html",
        _ctx(request, "blog", post["title"], customer=customer, post=post, related_posts=related),
    )


@router.get("/reviews", response_class=HTMLResponse)
async def reviews_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
    content: ContentService = Depends(get_content_service),
) -> HTMLResponse:
    approved = content.list_reviews(approved_only=True).items
    return templates.TemplateResponse(
        request,
        "public/reviews.html",
        _ctx(request, "reviews", "Guest Reviews", customer=customer, approved_reviews=approved),
    )


@router.get("/contact", response_class=HTMLResponse)
async def contact_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/contact.html", _ctx(request, "contact", "Contact Us", customer=customer)
    )


@router.get("/gallery", response_class=HTMLResponse)
async def gallery_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
    content: ContentService = Depends(get_content_service),
) -> HTMLResponse:
    live_gallery = content.list_gallery_items(active_only=True)
    gallery_view = (
        [
            {
                "title": g.title,
                "category": g.category,
                "caption": g.caption,
                "image": g.image_url,
            }
            for g in live_gallery
        ]
        if live_gallery
        else SHOWCASE_GALLERY
    )
    return templates.TemplateResponse(
        request,
        "public/gallery.html",
        _ctx(request, "gallery", "Gallery", customer=customer, gallery_items=gallery_view),
    )


@router.get("/faq", response_class=HTMLResponse)
async def faq_page(
    request: Request,
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "public/faq.html",
        _ctx(request, "faq", "FAQ", customer=customer, faqs=FAQ_ITEMS),
    )


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt() -> str:
    return "User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /data\n"


@router.get("/sitemap.xml")
async def sitemap_xml(request: Request) -> Response:
    base = str(request.base_url).rstrip("/")
    paths = [
        "/",
        "/about",
        "/menu",
        "/deals",
        "/blog",
        "/reviews",
        "/contact",
        "/gallery",
        "/faq",
        "/help",
        "/privacy-policy",
        "/terms",
        "/refund-policy",
        "/delivery-policy",
    ]
    urls = "\n".join(f"  <url><loc>{base}{p}</loc></url>" for p in paths)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>"
    )
    return Response(content=xml, media_type="application/xml")


@router.get("/{page_slug}", response_class=HTMLResponse)
async def legal_and_support_page(
    request: Request,
    page_slug: str,
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse:
    page = LEGAL_PAGES.get(page_slug)
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return templates.TemplateResponse(
        request,
        "public/legal.html",
        _ctx(
            request,
            page_slug,
            page["title"],
            customer=customer,
            heading=page["title"],
            subtitle=page["subtitle"],
            sections=page["sections"],
        ),
    )
