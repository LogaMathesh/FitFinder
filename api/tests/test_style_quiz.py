"""Style quiz answers, Style DNA, onboarding status, and taste-aware recommendations."""
import pytest

from conftest import DEFAULT_PASSWORD

STREET_ANSWERS = {
    "shop_for": "menswear",
    "duel_shoes": "sneakers",
    "duel_fit": "oversized",
    "duel_print": "solids",
    "vibes": ["street_hype", "athleisure"],
    "palettes": ["monochrome", "brights"],
    "occasions": ["campus", "parties"],
    "fit_sliders": {"comfy_sharp": 20, "relaxed_tailored": 30},
    "budget": "luxury",
    "feel": ["confident"],
    "climate": "hot",
    "use_location": False,
}


def save_quiz(client, user, answers, complete=True):
    return client.post("/profile/quiz", headers=user.headers,
                       json={"answers": answers, "complete": complete})


# --- Style DNA -------------------------------------------------------------------
def test_style_dna_is_deterministic_and_traits_add_up_to_100():
    from services.taste_profile import compute_style_dna

    first = compute_style_dna(STREET_ANSWERS)
    second = compute_style_dna(dict(STREET_ANSWERS))

    assert first == second
    assert first["archetype_id"] == "street"
    assert first["archetype"] == "Street Maverick"
    assert len(first["traits"]) == 3
    assert sum(t["percent"] for t in first["traits"]) == 100
    assert first["palette"][:2] == ["#0f172a", "#475569"]


def test_style_dna_without_answers_is_the_explorer():
    from services.taste_profile import compute_style_dna

    dna = compute_style_dna({})

    assert dna["archetype_id"] == "explorer"
    assert dna["traits"] == []


@pytest.mark.parametrize("answers,expected", [
    ({"vibes": ["clean_minimal"], "feel": ["low_key"], "duel_print": "solids"}, "minimal"),
    ({"vibes": ["festive_desi"], "palettes": ["jewel_tones"]}, "festive"),
    ({"fit_sliders": {"comfy_sharp": 100, "relaxed_tailored": 100}, "duel_shoes": "loafers"}, "polished"),
    ({"vibes": ["boho_sunset"], "duel_fit": "oversized", "duel_print": "bold_prints"}, "boho"),
])
def test_style_dna_follows_the_answers(answers, expected):
    from services.taste_profile import compute_style_dna

    assert compute_style_dna(answers)["archetype_id"] == expected


# --- Validation --------------------------------------------------------------------
@pytest.mark.parametrize("answers", [
    [],
    {"favourite_food": "pizza"},
    {"duel_shoes": "boots"},
    {"vibes": "street_hype"},
    {"vibes": ["street_hype", "street_hype"]},
    {"palettes": ["neutrals", "pastels", "brights", "monochrome"]},
    {"fit_sliders": {"comfy_sharp": 101}},
    {"fit_sliders": {"comfy_sharp": True}},
    {"fit_sliders": {"loud_quiet": 50}},
    {"use_location": "yes"},
], ids=["not-object", "unknown-question", "unknown-option", "multi-not-list", "duplicates",
        "too-many", "slider-range", "slider-bool", "unknown-slider", "boolean-type"])
def test_invalid_quiz_answers_are_rejected_without_saving(client, db, alice, answers):
    res = save_quiz(client, alice, answers)

    assert res.status_code == 400
    assert db.query("SELECT count(*) FROM user_profiles") == [(0,)]


# --- Saving and reading ------------------------------------------------------------------
def test_completing_the_quiz_stores_answers_dna_and_profile_fields(client, alice):
    res = save_quiz(client, alice, STREET_ANSWERS)

    assert res.status_code == 200
    body = res.get_json()
    assert body["onboarding_status"] == "completed"
    assert body["style_dna"]["archetype"] == "Street Maverick"

    profile = client.get("/profile", headers=alice.headers).get_json()
    assert profile["quiz_answers"] == STREET_ANSWERS
    assert profile["style_dna"] == body["style_dna"]
    assert profile["onboarding_status"] == "completed"
    assert profile["gender"] == "Male"
    assert profile["budget_level"] == "Luxury (Above ₹10000)"


def test_partial_save_keeps_onboarding_pending_and_never_undoes_completion(client, alice):
    partial = save_quiz(client, alice, {"duel_shoes": "loafers"}, complete=False)
    assert partial.get_json()["onboarding_status"] == "pending"

    save_quiz(client, alice, STREET_ANSWERS)
    later_edit = save_quiz(client, alice, {"duel_shoes": "loafers"}, complete=False)

    assert later_edit.get_json()["onboarding_status"] == "completed"
    assert client.get("/profile", headers=alice.headers).get_json()["quiz_answers"] == {"duel_shoes": "loafers"}


def test_quiz_keeps_free_text_profile_fields(client, alice):
    client.post("/profile", headers=alice.headers, json={"sizes": "M", "style_preferences": "linen"})

    save_quiz(client, alice, {"duel_fit": "fitted"})

    profile = client.get("/profile", headers=alice.headers).get_json()
    assert (profile["sizes"], profile["style_preferences"]) == ("M", "linen")


def test_quiz_is_per_user(client, alice, bob):
    save_quiz(client, alice, STREET_ANSWERS)

    assert client.get("/profile", headers=bob.headers).get_json()["quiz_answers"] == {}


def test_quiz_requires_auth(client):
    assert client.post("/profile/quiz", json={"answers": {}}).status_code == 401
    assert client.post("/profile/quiz/skip").status_code == 401


# --- Onboarding status across sign-in --------------------------------------------------
def test_signup_starts_onboarding_pending(client, db):
    body = client.post("/signup", json={"username": "newbie", "password": DEFAULT_PASSWORD}).get_json()

    assert body["onboarding_status"] == "pending"
    assert body["onboarding_completed"] is False


def test_login_reports_onboarding_status(client, alice):
    def login_status():
        return client.post("/login", json={"username": alice.username, "password": alice.password}).get_json()

    assert login_status()["onboarding_status"] == "pending"

    skipped = client.post("/profile/quiz/skip", headers=alice.headers)
    assert skipped.get_json()["onboarding_status"] == "skipped"
    assert login_status()["onboarding_status"] == "skipped"

    save_quiz(client, alice, STREET_ANSWERS)
    assert login_status()["onboarding_status"] == "completed"
    assert login_status()["onboarding_completed"] is True


def test_people_who_answered_the_old_questions_count_as_onboarded(client, db, alice):
    import init_db

    db.query(
        """INSERT INTO user_profiles (username, onboarding_preferences)
           VALUES (%s, '{"style_aesthetics": ["Casual"]}'::jsonb)""",
        (alice.username,),
    )
    init_db.init_db()

    assert client.get("/profile", headers=alice.headers).get_json()["onboarding_status"] == "completed"


# --- Taste-aware recommendations ----------------------------------------------------------
def test_chatbot_sends_the_users_taste_to_the_stylist(client, db, alice, external_services):
    db.create_upload(alice.username, "https://res.cloudinary.com/demo/image/upload/a.jpg")
    save_quiz(client, alice, STREET_ANSWERS)

    client.post("/chatbot/query", headers=alice.headers, json={"query": "party look"})

    taste = external_services.taste[-1]
    assert "Street Maverick" in taste
    assert "Street Hype" in taste


def test_idea_search_fallback_query_uses_the_budget_answer(client, db, alice):
    save_quiz(client, alice, {"budget": "luxury"})

    client.post("/search-ideas", headers=alice.headers,
                json={"idea": "rooftop party", "debug_no_serpapi": True})

    generated = db.search_logs_of(alice.username)[0][1]
    assert "luxury" in generated


def test_quiz_palette_boosts_matching_results(app_modules):
    from services.taste_profile import compute_style_dna, taste_keywords

    taste = {"answers": {"palettes": ["earth_tones"]}, "style_dna": compute_style_dna({"palettes": ["earth_tones"]})}
    summary = {"liked_keywords": taste_keywords(taste), "liked_clusters": {}, "disliked_keywords": [],
               "disliked_clusters": []}
    results = [{"title": "Men's Navy Shirt"}, {"title": "Men's Olive Rust Shirt"}]

    ranked = app_modules.idea_search.rerank_results(results, "shirt", summary)

    assert ranked[0]["title"] == "Men's Olive Rust Shirt"
