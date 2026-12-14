"""Recreate a Look: breaking a look into pieces, then shopping them."""
import base64
from io import BytesIO

import pytest
from PIL import Image

LOOK = {
    "title": "Friendly neighbourhood casual",
    "summary": "A colour-block hoodie over a tee with slim jeans.",
    "pieces": [
        {"name": "Hoodie", "color": "red and navy", "material": "fleece", "fit": "regular",
         "details": "zip front", "query": "red navy colour block zip hoodie"},
        {"name": "Jeans", "query": "slim dark wash jeans"},
        {"name": "", "query": "no name, dropped"},
        "not a piece",
    ],
}


@pytest.fixture
def gemini(monkeypatch, app_modules):
    """Fake Gemini breakdown; records what it was asked."""
    from routes import recreate

    calls = []

    def fake(description, image, gender):
        calls.append({"description": description, "image": image, "gender": gender})
        return dict(LOOK)

    monkeypatch.setattr(recreate, "analyze_look", fake)
    return calls


def photo_data_url(fmt="PNG"):
    buffer = BytesIO()
    Image.new("RGB", (1600, 1200), (200, 30, 30)).save(buffer, format=fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buffer.getvalue()).decode()


def analyze(client, user, **body):
    return client.post("/recreate-look/analyze", headers=user.headers, json=body)


def shop(client, user, pieces, **body):
    return client.post("/recreate-look/shop", headers=user.headers,
                       json={"pieces": pieces, "debug_no_serpapi": True, **body})


# --- Analyze -----------------------------------------------------------------
def test_text_description_is_broken_into_clean_pieces(client, alice, gemini):
    res = analyze(client, alice, description="Peter Parker in Homecoming, school look")

    assert res.status_code == 200
    look = res.get_json()["look"]
    assert look["title"] == "Friendly neighbourhood casual"
    assert [p["name"] for p in look["pieces"]] == ["Hoodie", "Jeans"]
    assert look["pieces"][1]["color"] == ""
    assert gemini[0]["image"] is None


def test_photo_is_shrunk_before_analysis(client, alice, gemini):
    res = analyze(client, alice, image=photo_data_url())

    assert res.status_code == 200
    image = gemini[0]["image"]
    assert max(image.size) == 1024


@pytest.mark.parametrize("body, message", [
    ({}, "Add a photo"),
    ({"description": "x" * 301}, "300"),
    ({"description": ["list"]}, "text"),
    ({"image": "https://example.com/a.jpg"}, "data URL"),
    ({"image": "data:image/png;base64,not-base64!"}, "base64"),
    ({"image": "data:image/png;base64," + base64.b64encode(b"not an image").decode()}, "could not be read"),
    ({"description": "Batman", "gender": "robot"}, "gender"),
])
def test_bad_analyze_requests_use_no_credit(client, db, alice, gemini, body, message):
    res = analyze(client, alice, **body)

    assert res.status_code == 400
    assert message in res.get_json()["error"]
    assert gemini == []
    assert db.query("SELECT count(*) FROM api_usage WHERE username = %s", (alice.username,))[0][0] == 0


def test_gender_comes_from_profile_unless_chosen(client, db, alice, gemini):
    db.create_profile(alice.username, gender="Female")

    first = analyze(client, alice, description="Peter Parker school look").get_json()
    second = analyze(client, alice, description="Peter Parker school look", gender="male").get_json()

    assert first["gender"] == "female" and gemini[0]["gender"] == "female"
    assert second["gender"] == "male" and gemini[1]["gender"] == "male"


def test_without_gemini_a_description_is_searched_as_one_piece(client, alice, app_modules):
    # GEMINI_API_KEY is empty in tests, so the real analyze_look fails.
    res = analyze(client, alice, description="Peter Parker school look")

    assert res.status_code == 200
    look = res.get_json()["look"]
    assert look["approximate"] is True
    assert look["pieces"] == [{"name": "Full look", "color": "", "material": "", "fit": "",
                               "details": "", "query": "Peter Parker school look inspired outfit"}]


def test_photo_that_cannot_be_analyzed_is_refunded(client, db, alice, app_modules):
    res = analyze(client, alice, image=photo_data_url("JPEG"))

    assert res.status_code == 502
    assert db.query("SELECT count(*) FROM api_usage WHERE username = %s", (alice.username,))[0][0] == 0


def test_analyze_has_its_own_credit_limit(client, app, alice, gemini):
    app.config["RECREATE_RATE_LIMIT"] = 1
    assert analyze(client, alice, description="Batman").status_code == 200
    res = analyze(client, alice, description="Batman")
    assert res.status_code == 429
    assert "look breakdowns" in res.get_json()["message"]


# --- Shop --------------------------------------------------------------------
PIECES = [{"name": "Hoodie", "query": "red navy zip hoodie"}, {"name": "Jeans", "query": "slim dark jeans"}]


def test_shop_returns_results_per_piece_for_the_chosen_gender(client, db, alice):
    res = shop(client, alice, PIECES, gender="male", title="Spidey casual")

    assert res.status_code == 200
    body = res.get_json()
    assert [p["name"] for p in body["pieces"]] == ["Hoodie", "Jeans"]
    for piece in body["pieces"]:
        assert piece["query_used"].startswith("men's")
        assert 0 < len(piece["results"]) <= 4
        assert all("women" not in r["title"].lower() for r in piece["results"])
        # Colour variants of one product appear once.
        assert sum("hoodie - " in r["title"].lower() for r in piece["results"]) <= 1
    assert body["usage"]["used"] == 1
    assert db.search_logs_of(alice.username)[0][0] == "Recreate: Spidey casual"


def test_shop_skips_disliked_products(client, db, alice):
    db.create_interaction(alice.username, "Men's Classic Hoodie", "dislike")

    body = shop(client, alice, PIECES[:1], gender="male").get_json()

    assert "Men's Classic Hoodie" not in [r["title"] for r in body["pieces"][0]["results"]]


@pytest.mark.parametrize("pieces, message", [
    ([], "at least one"),
    ([{"name": "Hoodie"}], "at least one"),
    ([{"name": f"P{i}", "query": "shirt"} for i in range(5)], "at most 4"),
])
def test_bad_shop_requests_use_no_credit(client, db, alice, pieces, message):
    res = shop(client, alice, pieces)

    assert res.status_code == 400
    assert message in res.get_json()["error"]
    assert db.query("SELECT count(*) FROM api_usage WHERE username = %s", (alice.username,))[0][0] == 0


def test_shop_uses_an_idea_search_credit(client, app, alice):
    app.config["IDEA_SEARCH_RATE_LIMIT"] = 1
    assert shop(client, alice, PIECES).status_code == 200
    assert shop(client, alice, PIECES).status_code == 429


def test_shop_runs_one_real_search_per_piece(client, alice, monkeypatch, app_modules):
    queries = []

    def fake_search(query):
        queries.append(query)
        return [{"title": f"Men's {query} item", "price": "₹999", "link": "", "thumbnail": "", "source": "Shop"}], None

    monkeypatch.setattr(app_modules.idea_search, "run_shopping_search", fake_search)
    res = client.post("/recreate-look/shop", headers=alice.headers, json={"pieces": PIECES, "gender": "male"})

    assert res.status_code == 200
    assert sorted(queries) == ["men's red navy zip hoodie", "men's slim dark jeans"]


def test_recreate_needs_login(client):
    assert client.post("/recreate-look/analyze", json={"description": "Batman"}).status_code == 401
    assert client.post("/recreate-look/shop", json={"pieces": PIECES}).status_code == 401
