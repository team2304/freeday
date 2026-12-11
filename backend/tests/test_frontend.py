"""In production FastAPI also serves the built React app."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

NAVIGATION = {"Accept": "text/html"}


@pytest.fixture
def site(tmp_path):
    (tmp_path / "index.html").write_text("<title>FreeDay</title>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("do not serve", encoding="utf-8")
    return TestClient(create_app(static_dir=tmp_path))


@pytest.mark.parametrize("path", ["/", "/login", "/some/deep/page"])
def test_page_addresses_return_the_react_app(site, path):
    response = site.get(path, headers=NAVIGATION)

    assert response.status_code == 200
    assert "<title>FreeDay</title>" in response.text


def test_assets_are_served(site):
    assert site.get("/assets/app.js").text == "console.log(1)"


def test_a_missing_asset_is_404_not_the_page(site):
    assert site.get("/assets/missing.js", headers={"Accept": "*/*"}).status_code == 404


def test_the_api_still_wins(site):
    assert site.get("/api/health").json() == {"status": "ok"}


@pytest.mark.parametrize("headers", [NAVIGATION, {"Accept": "application/json"}])
def test_unknown_api_paths_are_404_json(site, headers):
    response = site.get("/api/nope", headers=headers)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_files_outside_the_build_are_not_served(site):
    response = site.get("/%2e%2e/secret.txt", headers=NAVIGATION)

    assert "do not serve" not in response.text


def test_without_a_build_only_the_api_is_served():
    client = TestClient(create_app(static_dir=None))

    assert client.get("/", headers=NAVIGATION).status_code == 404
    assert client.get("/api/health").status_code == 200
