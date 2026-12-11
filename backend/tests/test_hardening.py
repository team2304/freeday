"""Limits and headers that protect the small free host (task 1.7)."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import security
from app.config import get_settings
from app.main import create_app

PASSWORD = "correct-horse-battery"


def register(client, number=0, headers=None, **overrides):
    body = {"email": f"user{number}@example.com", "password": PASSWORD, **overrides}
    return client.post("/api/auth/register", json=body, headers=headers)


# --- Rate limits and the client address (D37) ---


def test_changing_x_forwarded_for_does_not_reset_the_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "CF-Connecting-IP")

    statuses = [
        register(
            client,
            number,
            {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": f"10.0.0.{number}"},
        ).status_code
        for number in range(6)
    ]

    assert statuses == [201] * 5 + [429]


def test_the_configured_header_separates_clients(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "CF-Connecting-IP")
    for number in range(5):
        register(client, number, {"CF-Connecting-IP": "203.0.113.7"})

    assert register(client, 5, {"CF-Connecting-IP": "203.0.113.8"}).status_code == 201


def test_requests_without_the_configured_header_share_one_key(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "CF-Connecting-IP")

    statuses = [
        register(client, number, {"X-Forwarded-For": f"10.0.0.{number}"}).status_code
        for number in range(6)
    ]

    assert statuses[-1] == 429


def test_without_the_setting_headers_are_ignored(client):
    statuses = [
        register(client, number, {"CF-Connecting-IP": f"10.0.0.{number}"}).status_code
        for number in range(6)
    ]

    assert statuses[-1] == 429


def test_the_container_does_not_trust_proxy_headers():
    root = Path(__file__).parents[2]
    start = (root / "backend" / "start.sh").read_text(encoding="utf-8")

    assert "--no-proxy-headers" in start
    assert "--forwarded-allow-ips" not in start
    assert "CF-Connecting-IP" in (root / "render.yaml").read_text(encoding="utf-8")


# --- Argon2 memory (D38) ---


class CountingHasher:
    """Stands in for argon2 and records how many calls overlap."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = 0
        self.peak = 0

    def _work(self, *args):
        with self.lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
        time.sleep(0.02)
        with self.lock:
            self.running -= 1
        return "hash"

    hash = verify = _work


def test_at_most_two_password_hashes_run_at_once(monkeypatch):
    hasher = CountingHasher()
    monkeypatch.setattr(security, "_hasher", hasher)

    def work(number):
        if number % 2:
            security.hash_password(PASSWORD)
        else:
            security.verify_password(PASSWORD, None)

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(work, range(24)))

    assert hasher.peak == 2


# --- Validation errors ---


@pytest.mark.parametrize("path", ["register", "login"])
def test_a_surrogate_in_the_password_is_422_not_500(client, path):
    # JSON allows a lone surrogate escape; UTF-8 cannot encode it.
    body = rb'{"email": "ops@example.com", "password": "\ud800aaaaaaaaaaaa"}'

    response = client.post(
        f"/api/auth/{path}", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422


def test_a_surrogate_in_a_field_name_is_422_not_500(client):
    body = rb'{"email": 1, "\ud800": 1}'

    response = client.post(
        "/api/auth/register", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"email": "ops@example.com", "password": "hunter2"},
        {"password": "super-secret-password"},
        {"email": "not-an-email", "password": "super-secret-password"},
    ],
)
def test_validation_errors_do_not_echo_the_input(client, body):
    response = client.post("/api/auth/register", json=body)

    assert response.status_code == 422
    assert body["password"] not in response.text
    for error in response.json()["detail"]:
        assert set(error) == {"loc", "msg", "type"}


# --- Request size ---


def test_a_large_body_is_413(client):
    response = register(client, password="a" * 70_000)

    assert response.status_code == 413


def test_a_large_body_without_a_length_is_413(client):
    chunks = (b"a" * 10_000 for _ in range(10))

    response = client.post(
        "/api/auth/login", content=chunks, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 413


def test_a_body_under_the_limit_is_read(client):
    assert register(client, password="a" * 60_000).status_code == 422


BIG = b"a" * 70_000
JSON_TYPE = {"Content-Type": "application/json"}


@pytest.mark.parametrize(
    "method, path, headers, content",
    [
        ("POST", "/api/auth/register", JSON_TYPE, BIG),  # a route that reads the body
        ("POST", "/api/auth/register", JSON_TYPE, (b"a" * 10_000 for _ in range(10))),  # chunked
        ("POST", "/api/auth/logout", JSON_TYPE, BIG),  # a route that never reads it
        ("GET", "/api/health", {}, BIG),
        ("POST", "/api/nope", JSON_TYPE, BIG),
        ("POST", "/api/auth/register", {**JSON_TYPE, "X-FreeDay-CSRF": ""}, BIG),  # no CSRF
    ],
)
def test_every_413_is_json_with_the_security_headers(client, method, path, headers, content):
    if "X-FreeDay-CSRF" in headers:
        del client.headers["X-FreeDay-CSRF"]
        headers = JSON_TYPE

    response = client.request(method, path, content=content, headers=headers)

    assert response.status_code == 413
    assert response.headers["content-type"] == "application/json"
    assert isinstance(response.json()["detail"], str)
    assert SECURITY_HEADERS.items() <= dict(response.headers).items()


def test_a_413_on_a_page_address_is_json_too(site):
    response = site.post("/some/page", content=BIG, headers={"X-FreeDay-CSRF": "1"})

    assert response.status_code == 413
    assert response.headers["content-type"] == "application/json"
    assert SECURITY_HEADERS.items() <= dict(response.headers).items()


# --- Static files and headers ---


@pytest.fixture
def site(tmp_path):
    (tmp_path / "index.html").write_text("<title>FreeDay</title>", encoding="utf-8")
    return TestClient(create_app(static_dir=tmp_path), raise_server_exceptions=False)


@pytest.mark.parametrize(
    "path", ["/" + "a" * 300, "/assets/" + "a" * 300 + ".js", "/" + "a/" * 3000]
)
def test_a_very_long_page_path_is_404(site, path):
    assert site.get(path, headers={"Accept": "text/html"}).status_code == 404


SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "SAMEORIGIN",
    "referrer-policy": "same-origin",
}


@pytest.mark.parametrize("path", ["/api/health", "/", "/api/nope"])
def test_every_response_has_security_headers(site, path):
    response = site.get(path, headers={"Accept": "text/html"})

    assert SECURITY_HEADERS.items() <= dict(response.headers).items()


def test_rejections_have_security_headers_too(client):
    too_large = register(client, password="a" * 70_000)
    del client.headers["X-FreeDay-CSRF"]
    forbidden = register(client)

    for response in (too_large, forbidden):
        assert SECURITY_HEADERS.items() <= dict(response.headers).items()
