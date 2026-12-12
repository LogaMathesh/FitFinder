"""Security and correctness fixes: URL allowlist, Gemini failures, input caps, suggestions."""
import pytest

from conftest import FAKE_METADATA

GOOD_IMG = "https://res.cloudinary.com/demo/image/upload/v1/shirt.jpg"


def used(db, username, action):
    return db.query(
        "SELECT count(*) FROM api_usage WHERE username = %s AND action = %s", (username, action)
    )[0][0]


# --- /classify only fetches Cloudinary image URLs ---------------------------
@pytest.mark.parametrize("url", [
    "http://169.254.169.254/latest/meta-data/",
    "http://res.cloudinary.com/demo/image/upload/a.jpg",
    "https://localhost/demo/image/upload/a.jpg",
    "https://res.cloudinary.com.evil.example/demo/image/upload/a.jpg",
    "https://user:pass@res.cloudinary.com/demo/image/upload/a.jpg",
    "https://res.cloudinary.com:8443/demo/image/upload/a.jpg",
    "https://res.cloudinary.com/demo/raw/upload/a.jpg",
    "https://res.cloudinary.com//image/upload/a.jpg",
    "file:///etc/passwd",
    "https://res.cloudinary.com/demo/image/upload/" + "a" * 2100,
])
def test_classify_rejects_urls_outside_cloudinary(client, db, alice, external_services, url):
    res = client.post("/classify", headers=alice.headers, json={"image_url": url})

    assert res.status_code == 400
    assert external_services.analyzed == []
    assert db.uploads_of(alice.username) == []


def test_classify_requires_the_configured_cloud(client, app, db, alice, external_services):
    app.config["CLOUDINARY_CLOUD_NAME"] = "fitfinder"

    other = client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG})
    own = client.post("/classify", headers=alice.headers, json={
        "image_url": "https://res.cloudinary.com/fitfinder/image/upload/v1/shirt.jpg"})

    assert other.status_code == 400
    assert own.status_code == 200
    assert external_services.analyzed == ["https://res.cloudinary.com/fitfinder/image/upload/v1/shirt.jpg"]


def test_classify_stores_lowercased_tags_and_returns_the_new_id(client, db, alice, monkeypatch, app_modules):
    monkeypatch.setattr(app_modules.uploads, "analyze_dress_image_url",
                        lambda url: dict(FAKE_METADATA, style="Formal", primary_color=" Navy "))

    res = client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG})

    assert res.status_code == 200
    body = res.get_json()
    assert (body["style"], body["color"]) == ("formal", "navy")
    assert db.upload(body["id"])["username"] == alice.username


def test_classify_gemini_failure_is_502_stores_nothing_and_refunds(client, db, alice, monkeypatch, app_modules):
    from services.gemini_service import GeminiError

    def fail(url):
        raise GeminiError("boom")

    monkeypatch.setattr(app_modules.uploads, "analyze_dress_image_url", fail)

    res = client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG})

    assert res.status_code == 502
    assert "boom" not in res.get_data(as_text=True)
    assert db.uploads_of(alice.username) == []
    assert used(db, alice.username, "classify") == 0


def test_classify_uses_a_credit_but_duplicates_do_not(client, db, alice):
    assert client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG}).status_code == 200
    duplicate = client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG})

    assert duplicate.get_json()["message"] == "Duplicate image already uploaded."
    assert used(db, alice.username, "classify") == 1


def test_classify_is_rate_limited(client, app, alice):
    app.config["CLASSIFY_RATE_LIMIT"] = 1
    first = client.post("/classify", headers=alice.headers, json={"image_url": GOOD_IMG})
    second = client.post("/classify", headers=alice.headers, json={
        "image_url": "https://res.cloudinary.com/demo/image/upload/v1/other.jpg"})

    assert first.status_code == 200
    assert second.status_code == 429


# --- Image download guard ------------------------------------------------------
class FakeResponse:
    def __init__(self, status=200, headers=None, chunks=(b"x",)):
        self.status_code = status
        self.headers = headers or {}
        self._chunks = chunks

    def iter_content(self, size):
        yield from self._chunks

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_image_download_does_not_follow_redirects(monkeypatch):
    from services import gemini_service

    seen = {}

    def fake_get(url, **kwargs):
        seen.update(kwargs)
        return FakeResponse(status=302, headers={"Location": "http://169.254.169.254/"})

    monkeypatch.setattr(gemini_service.requests, "get", fake_get)

    with pytest.raises(gemini_service.GeminiError):
        gemini_service.analyze_dress_image_url(GOOD_IMG)
    assert seen["allow_redirects"] is False


def test_image_download_is_size_capped(monkeypatch):
    from services import gemini_service

    monkeypatch.setattr(gemini_service, "MAX_IMAGE_BYTES", 10)
    monkeypatch.setattr(gemini_service.requests, "get",
                        lambda url, **kw: FakeResponse(chunks=[b"x" * 6, b"x" * 6]))

    with pytest.raises(gemini_service.GeminiError):
        gemini_service.analyze_dress_image_url(GOOD_IMG)


# --- Chatbot -----------------------------------------------------------------
def test_chatbot_gemini_failure_is_502_and_refunded(client, db, alice, monkeypatch, app_modules):
    from services.gemini_service import GeminiError

    db.create_upload(alice.username, GOOD_IMG)

    def fail(*args, **kwargs):
        raise GeminiError("down")

    monkeypatch.setattr(app_modules.chatbot, "suggest_matching_items", fail)

    res = client.post("/chatbot/query", headers=alice.headers, json={"query": "something formal"})

    assert res.status_code == 502
    assert used(db, alice.username, "chatbot") == 0


@pytest.mark.parametrize("path,body", [
    ("/chatbot/query", {"query": "x" * 501}),
    ("/search-ideas", {"idea": "x" * 501, "debug_no_serpapi": True}),
])
def test_overlong_text_is_400_and_uses_no_credit(client, db, alice, path, body):
    res = client.post(path, headers=alice.headers, json=body)

    assert res.status_code == 400
    assert db.query("SELECT count(*) FROM api_usage") == [(0,)]


def test_debug_search_flag_is_ignored_for_regular_users_in_production(client, app, alice):
    app.config.update(TESTING=False, DEBUG=False, ADMIN_USERNAMES=[])

    res = client.post("/search-ideas", headers=alice.headers,
                      json={"idea": "rooftop party", "debug_no_serpapi": True})

    # Without the debug shortcut the real provider is needed, and none is configured.
    assert res.status_code == 500
    assert "results" not in res.get_json()


# --- Suggestions and history -------------------------------------------------------
def test_suggestions_match_style_case_insensitively_and_by_occasion(client, db, alice):
    blazer = db.create_upload(alice.username, "https://res.cloudinary.com/demo/image/upload/b.jpg",
                              style="Formal")
    kurta = db.create_upload(alice.username, "https://res.cloudinary.com/demo/image/upload/k.jpg",
                             style="traditional")
    db.query("""UPDATE uploads SET gemini_metadata = '{"occasion": ["Formal", "wedding"]}'
                WHERE id = %s""", (kurta,))
    db.create_upload(alice.username, "https://res.cloudinary.com/demo/image/upload/t.jpg", style="casual")
    db.query("UPDATE uploads SET uploaded_at = now() - interval '1 day' WHERE id = %s", (blazer,))

    res = client.post("/get-suggestions", headers=alice.headers, json={"destination": "FORMAL"})

    urls = [s["image_url"] for s in res.get_json()["suggestions"]]
    assert urls == ["https://res.cloudinary.com/demo/image/upload/k.jpg",
                    "https://res.cloudinary.com/demo/image/upload/b.jpg"]


def test_history_tolerates_missing_upload_time(client, db, alice):
    upload_id = db.create_upload(alice.username, GOOD_IMG)
    db.query("UPDATE uploads SET uploaded_at = NULL WHERE id = %s", (upload_id,))

    res = client.get("/history", headers=alice.headers)

    assert res.status_code == 200
    assert res.get_json()[0]["uploaded_at"] is None


# --- Schema -------------------------------------------------------------------
def test_init_db_applies_the_schema_file_idempotently(db):
    import init_db

    init_db.init_db()
    init_db.init_db()

    tables = {r[0] for r in db.query(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")}
    assert {"users", "uploads", "user_profiles", "api_usage", "auth_attempts"} <= tables
