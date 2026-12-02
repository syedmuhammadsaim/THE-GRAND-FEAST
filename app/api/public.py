"""Public customer-facing web pages and SEO routes."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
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

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def _ctx(request: Request, active_page: str, page_title: str, **extra: object) -> dict:
    return {
        "request": request,
        "active_page": active_page,
        "page_title": f"{page_title} | THE GRAND FEAST",
        "canonical_url": str(request.url).split("?")[0],
        **extra,
    }


@router.get("/", response_class=HTMLResponse)
async def home_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "public/home.html",
        _ctx(
            request,
            "home",
            "One Destination. Every Craving.",
            categories=MENU_CATEGORIES,
            featured_items=SHOWCASE_MENU_ITEMS[:3],
        ),
    )


@router.get("/about", response_class=HTMLResponse)
async def about_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/about.html", _ctx(request, "about", "About Us")
    )


@router.get("/menu", response_class=HTMLResponse)
async def menu_page(
    request: Request,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=0),
    sort: str = Query(default="featured"),
) -> HTMLResponse:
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
            categories=MENU_CATEGORIES,
            menu_items=items,
            search_query=q or "",
            selected_category=category or "",
            max_price=max_price if max_price is not None else "",
            sort_by=sort,
        ),
    )


@router.get("/deals", response_class=HTMLResponse)
async def deals_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/deals.html", _ctx(request, "deals", "Special Deals", deals=SHOWCASE_DEALS)
    )


@router.get("/blog", response_class=HTMLResponse)
async def blog_page(
    request: Request,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
) -> HTMLResponse:
    posts = list(SHOWCASE_BLOG_POSTS)
    if q:
        needle = q.strip().lower()
        posts = [p for p in posts if needle in p["title"].lower() or needle in p["excerpt"].lower()]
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
            posts=posts,
            blog_categories=blog_categories,
            search_query=q or "",
            selected_category=category or "",
        ),
    )


@router.get("/blog/{slug}", response_class=HTMLResponse)
async def blog_detail_page(request: Request, slug: str) -> HTMLResponse:
    post = next((p for p in SHOWCASE_BLOG_POSTS if p["slug"] == slug), None)
    if post is None:
        raise HTTPException(status_code=404, detail="Article not found.")
    related = [p for p in SHOWCASE_BLOG_POSTS if p["slug"] != slug][:2]
    return templates.TemplateResponse(
        request,
        "public/blog_detail.html",
        _ctx(request, "blog", post["title"], post=post, related_posts=related),
    )


@router.get("/reviews", response_class=HTMLResponse)
async def reviews_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/reviews.html", _ctx(request, "reviews", "Guest Reviews")
    )


@router.get("/contact", response_class=HTMLResponse)
async def contact_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/contact.html", _ctx(request, "contact", "Contact Us")
    )


@router.get("/gallery", response_class=HTMLResponse)
async def gallery_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "public/gallery.html",
        _ctx(request, "gallery", "Gallery", gallery_items=SHOWCASE_GALLERY),
    )


@router.get("/faq", response_class=HTMLResponse)
async def faq_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "public/faq.html", _ctx(request, "faq", "FAQ", faqs=FAQ_ITEMS)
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
async def legal_and_support_page(request: Request, page_slug: str) -> HTMLResponse:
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
            heading=page["title"],
            subtitle=page["subtitle"],
            sections=page["sections"],
        ),
    )
