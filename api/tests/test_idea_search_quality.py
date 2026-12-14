"""Idea search: results suit the user's gender and do not repeat."""
import pytest

from services import search_quality as sq


def search(client, user, idea="rooftop party"):
    res = client.post("/search-ideas", headers=user.headers,
                      json={"idea": idea, "debug_no_serpapi": True})
    assert res.status_code == 200
    return res.get_json()


def titles(body):
    return [item["title"] for item in body["results"]]


# --- Gender ------------------------------------------------------------------
@pytest.mark.parametrize("idea, profile, expected", [
    ("rooftop party", "Male", "male"),
    ("rooftop party", "Female", "female"),
    ("rooftop party", "Unisex", None),
    ("rooftop party", "", None),
    ("a gown for my wife's birthday", "Male", "female"),
    ("men's kurta for diwali", "Female", "male"),
    ("something nice for her", "Male", "female"),
    ("matching outfits for me and my husband and my daughter", "Female", None),
    ("Spider-Man inspired streetwear", "Female", "female"),
])
def test_target_gender(idea, profile, expected):
    assert sq.resolve_target_gender(idea, profile) == expected


@pytest.mark.parametrize("title, gender, ok", [
    ("Men's Slim Fit Blazer", "male", True),
    ("Women's Tailored Blazer", "male", False),
    ("Floral Maxi Dress", "male", False),
    ("Embroidered Lehenga Choli", "male", False),
    ("Unisex Oversized Hoodie", "male", True),
    ("Men's Slim Fit Blazer", "female", False),
    ("Silk Sherwani Set", "female", False),
    ("Women's Linen Shirt", "female", True),
    ("Spider-Man Graphic Tee", "female", True),
    ("Floral Maxi Dress", None, True),
])
def test_matches_gender(title, gender, ok):
    assert sq.matches_gender(title, gender) is ok


def test_gender_query_drops_other_gender_alternatives_and_names_the_gender():
    query = sq.gender_query("blazer OR satin dress OR linen shirt OR saree", "male")
    assert query == "men's blazer OR linen shirt"
    assert sq.gender_query("women's satin dress OR sherwani", "female") == "women's satin dress"
    assert sq.gender_query("blazer OR dress", None) == "blazer OR dress"


def test_male_profile_gets_only_menswear(client, db, alice):
    db.create_profile(alice.username, gender="Male")

    body = search(client, alice)

    assert body["query_used"].lower().startswith("men's")
    assert body["results"]
    for title in titles(body):
        assert "women" not in title.lower() and "lehenga" not in title.lower()


def test_female_profile_gets_only_womenswear(client, db, alice):
    db.create_profile(alice.username, gender="Female")

    body = search(client, alice)

    assert body["query_used"].lower().startswith("women's")
    assert body["results"]
    for title in titles(body):
        assert not title.lower().startswith("men's")


def test_idea_naming_a_gender_overrides_the_profile(client, db, alice):
    db.create_profile(alice.username, gender="Male")

    body = search(client, alice, "party outfit for my girlfriend")

    assert all(not t.lower().startswith("men's") for t in titles(body))


# --- Repeats -----------------------------------------------------------------
def test_dedupe_keeps_one_of_each_colour_variant_product_and_image():
    results = [
        {"title": "Men's Slim Fit Party Blazer - Black", "thumbnail": "a.jpg"},
        {"title": "Men's Slim Fit Party Blazer - Navy", "thumbnail": "b.jpg"},
        {"title": "Linen Shirt", "thumbnail": "c.jpg", "product_id": "42"},
        {"title": "Relaxed Linen Shirt", "thumbnail": "d.jpg", "product_id": "42"},
        {"title": "Bomber Jacket", "thumbnail": "c.jpg"},
        {"title": "Chinos", "thumbnail": "e.jpg"},
    ]

    kept = [r["title"] for r in sq.dedupe_results(results)]

    assert kept == ["Men's Slim Fit Party Blazer - Black", "Linen Shirt", "Chinos"]


def test_search_returns_no_duplicate_products(client, db, alice):
    body = search(client, alice)

    families = [sq.family_key(t) for t in titles(body)]
    assert len(families) == len(set(families))


def test_disliked_products_are_not_shown_again(client, db, alice):
    db.create_interaction(alice.username, "Men's Satin Party Shirt - Emerald Green", "dislike")

    body = search(client, alice)

    assert all("satin party shirt" not in t.lower() for t in titles(body))


def test_results_shown_recently_rank_lower_next_time(client, db, alice):
    first = titles(search(client, alice))
    second = titles(search(client, alice))

    # The debug catalogue has a few more products than one page holds: the
    # second search must bring in ones the first did not show, and lead with one.
    assert [t for t in second if t not in first]
    assert second[0] not in first
    shown = db.query("SELECT shown_items FROM search_logs WHERE username = %s ORDER BY id",
                     (alice.username,))
    assert len(shown) == 2 and shown[0][0]


def test_recently_shown_are_demoted_in_ranking(app_modules):
    results = [{"title": "Men's Party Blazer"}, {"title": "Men's Party Shirt"}]
    summary = {"liked_keywords": [], "liked_clusters": {}, "disliked_keywords": [], "disliked_clusters": []}

    ranked = app_modules.idea_search.rerank_results(
        results, "party blazer shirt", summary, recently_shown={sq.family_key("Men's Party Blazer")})

    assert ranked[0]["title"] == "Men's Party Shirt"
