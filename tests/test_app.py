import pytest

from app import create_app, validate_url

KEY = {"X-API-Key": "test-key"}


@pytest.fixture
def client(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "test.db"), "API_KEY": "test-key", "TESTING": True})
    return app.test_client()


def test_create_follow_and_count(client):
    r = client.post("/links", json={"url": "https://umair935.github.io", "code": "home"}, headers=KEY)
    assert r.status_code == 201
    assert r.json["short_url"].endswith("/home")
    for _ in range(2):
        r = client.get("/home")
        assert r.status_code == 302
        assert r.headers["Location"] == "https://umair935.github.io"
    assert client.get("/links/home", headers=KEY).json["clicks"] == 2


def test_random_codes(client):
    a = client.post("/links", json={"url": "https://example.com"}, headers=KEY).json["code"]
    b = client.post("/links", json={"url": "https://example.com"}, headers=KEY).json["code"]
    assert a != b and len(a) >= 4


def test_api_key_required(client):
    assert client.post("/links", json={"url": "https://example.com"}).status_code == 401
    assert client.post("/links", json={"url": "https://example.com"}, headers={"X-API-Key": "nope"}).status_code == 401
    assert client.get("/links/home").status_code == 401


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "data:text/html,hi", "ftp://example.com", "https://", "//example.com",
    "https://user:pass@example.com", "https://exa mple.com", "https://example.com/\r\nSet-Cookie:x", "",
    "https://example.com/" + "a" * 2100,
])
def test_rejects_unsafe_urls(client, url):
    assert client.post("/links", json={"url": url}, headers=KEY).status_code == 400
    assert validate_url(url) is not None


def test_duplicate_and_invalid_codes(client):
    client.post("/links", json={"url": "https://example.com", "code": "dup1"}, headers=KEY)
    assert client.post("/links", json={"url": "https://example.com", "code": "dup1"}, headers=KEY).status_code == 409
    assert client.post("/links", json={"url": "https://example.com", "code": "../x"}, headers=KEY).status_code == 400


def test_unknown_link(client):
    r = client.get("/nothing-here")
    assert r.status_code == 404
    assert r.json == {"error": "No such link"}


def test_security_headers(client):
    h = client.get("/health").headers
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in h["Content-Security-Policy"]


def test_body_size_limit(client):
    r = client.post("/links", data="x" * 20000, headers={**KEY, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_refuses_to_start_without_key(tmp_path):
    with pytest.raises(RuntimeError):
        create_app({"DATABASE": str(tmp_path / "x.db"), "API_KEY": ""})


def test_stats_for_unknown_code(client):
    assert client.get("/links/missing", headers=KEY).status_code == 404
