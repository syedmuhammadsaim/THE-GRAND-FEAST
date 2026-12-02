"""Phase 2 tests: public website pages, menu filtering, static assets, SEO, and error pages."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_env="testing",
        app_debug=True,
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings))


@pytest.mark.parametrize(
    "path,expected_text",
    [
        ("/", "THE GRAND FEAST"),
        ("/about", "About THE GRAND FEAST"),
        ("/menu", "Our Complete Menu"),
        ("/deals", "Special Deals"),
        ("/blog", "Culinary Journal"),
        ("/blog/art-of-charcoal-bbq", "The Art of Charcoal BBQ"),
        ("/reviews", "Guest Reviews"),
        ("/contact", "Contact THE GRAND FEAST"),
        ("/gallery", "Restaurant &amp; Culinary Gallery"),
        ("/faq", "Frequently Asked Questions"),
        ("/help", "Help Centre"),
        ("/privacy-policy", "Privacy Policy"),
        ("/terms", "Terms &amp; Conditions"),
        ("/refund-policy", "Refund Policy"),
        ("/delivery-policy", "Delivery Policy"),
    ],
)
def test_public_pages_render(tmp_path: Path, path: str, expected_text: str) -> None:
    """All public pages render 200 OK with expected HTML content."""
    with _make_client(tmp_path) as client:
        response = client.get(path)
        assert response.status_code == 200
        assert "text/html" in response.headers.get("content-type", "")
        assert expected_text in response.text


def test_menu_filtering_and_pkr_display(tmp_path: Path) -> None:
    """Menu supports category, search, max_price, and sorting with PKR prices."""
    with _make_client(tmp_path) as client:
        res_cat = client.get("/menu", params={"category": "Biryani & Rice"})
        assert res_cat.status_code == 200
        assert "Special Mutton Dum Biryani" in res_cat.text
        assert "PKR 1,450" in res_cat.text

        res_search = client.get("/menu", params={"q": "Karahi"})
        assert res_search.status_code == 200
        assert "Peshawari Mutton Karahi" in res_search.text

        res_price = client.get("/menu", params={"max_price": 1000, "sort": "price_asc"})
        assert res_price.status_code == 200
        assert "Classic Molten Lava Cake" in res_price.text


def test_static_assets_served(tmp_path: Path) -> None:
    """CSS, JS, SVG logo, and placeholder image are served cleanly."""
    with _make_client(tmp_path) as client:
        for asset in (
            "/static/css/grand-feast.css",
            "/static/js/main.js",
            "/static/icons/logo.svg",
            "/static/images/food-placeholder.svg",
        ):
            response = client.get(asset)
            assert response.status_code == 200


def test_seo_routes(tmp_path: Path) -> None:
    """robots.txt and sitemap.xml are served with valid content."""
    with _make_client(tmp_path) as client:
        robots = client.get("/robots.txt")
        assert robots.status_code == 200
        assert "Disallow: /admin" in robots.text

        sitemap = client.get("/sitemap.xml")
        assert sitemap.status_code == 200
        assert "application/xml" in sitemap.headers.get("content-type", "")
        assert "<urlset" in sitemap.text
        assert "/menu</loc>" in sitemap.text


def test_404_html_and_api_json(tmp_path: Path) -> None:
    """Browser 404 renders HTML error page while /api/* 404 returns JSON."""
    with _make_client(tmp_path) as client:
        html_404 = client.get("/this-page-does-not-exist")
        assert html_404.status_code == 404
        assert "text/html" in html_404.headers.get("content-type", "")
        assert "Page Not Found" in html_404.text

        api_404 = client.get("/api/this-endpoint-does-not-exist")
        assert api_404.status_code == 404
        assert "application/json" in api_404.headers.get("content-type", "")
        assert api_404.json()["success"] is False
