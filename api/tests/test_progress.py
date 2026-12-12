"""Streaks, XP and badges (services/progress.py and GET /me/progress)."""
import datetime

import pytest

from test_style_quiz import STREET_ANSWERS, save_quiz

D = datetime.date


def img(n):
    return f"https://res.cloudinary.com/demo/image/upload/v1/piece{n}.jpg"


def utc_today():
    return datetime.datetime.now(datetime.timezone.utc).date()


def add_activity(db, username, day, kind="upload", xp=10):
    db.query(
        "INSERT INTO user_activity (username, activity_date, kind, count, xp) VALUES (%s, %s, %s, 1, %s)",
        (username, day, kind, xp),
    )


def progress_of(client, user, **headers):
    res = client.get("/me/progress", headers={**user.headers, **headers})
    assert res.status_code == 200
    return res.get_json()


# --- streak maths ------------------------------------------------------------------
@pytest.mark.parametrize("dates,day,expected", [
    (set(), D(2026, 5, 10), (0, 0)),
    ({D(2026, 5, 10)}, D(2026, 5, 10), (1, 1)),
    ({D(2026, 5, 8), D(2026, 5, 9)}, D(2026, 5, 10), (2, 2)),   # alive until today ends
    ({D(2026, 5, 7), D(2026, 5, 8)}, D(2026, 5, 10), (0, 2)),   # missed yesterday
    ({D(2026, 5, 1), D(2026, 5, 2), D(2026, 5, 3), D(2026, 5, 9), D(2026, 5, 10)},
     D(2026, 5, 10), (2, 3)),
    ({D(2025, 12, 31), D(2026, 1, 1)}, D(2026, 1, 1), (2, 2)),  # across a year
])
def test_streaks(dates, day, expected):
    from services.progress import streaks

    assert streaks(dates, day) == expected


# --- awarding ------------------------------------------------------------------------
def test_new_user_progress_is_empty(client, alice):
    data = progress_of(client, alice)

    assert data["xp"] == 0
    assert data["level"] == 1
    assert data["streak"] == 0
    assert data["today_done"] is False
    assert len(data["week"]) == 7
    assert all(not badge["earned"] for badge in data["badges"])


def test_progress_requires_auth(client):
    assert client.get("/me/progress").status_code == 401


def test_upload_awards_xp_and_first_piece_badge(client, alice):
    res = client.post("/classify", headers=alice.headers, json={"image_url": img(1)})

    assert res.status_code == 200
    awards = res.get_json()["awards"]
    assert {"type": "xp", "xp": 10, "label": "Wardrobe upload"} in awards
    assert [a["badge"] for a in awards if a["type"] == "badge"] == ["first_piece"]

    data = progress_of(client, alice)
    assert data["xp"] == 10
    assert data["streak"] == 1
    assert data["today_done"] is True
    assert data["week"][-1]["active"] is True
    assert next(b for b in data["badges"] if b["id"] == "first_piece")["earned"] is True


def test_upload_xp_is_capped_per_day_and_badge_is_given_once(client, alice):
    xp = []
    badges = []
    for n in range(5):
        awards = client.post("/classify", headers=alice.headers, json={"image_url": img(n)}).get_json()["awards"]
        xp.append(sum(a.get("xp", 0) for a in awards))
        badges += [a["badge"] for a in awards if a["type"] == "badge"]

    assert xp == [10, 10, 10, 0, 0]
    assert badges == ["first_piece"]
    assert progress_of(client, alice)["xp"] == 30


def test_duplicate_upload_earns_nothing(client, alice):
    client.post("/classify", headers=alice.headers, json={"image_url": img(1)})
    again = client.post("/classify", headers=alice.headers, json={"image_url": img(1)}).get_json()

    assert "awards" not in again
    assert progress_of(client, alice)["xp"] == 10


def test_quiz_xp_only_the_first_time(client, alice):
    first = save_quiz(client, alice, STREET_ANSWERS).get_json()["awards"]
    second = save_quiz(client, alice, STREET_ANSWERS).get_json()["awards"]
    partial = save_quiz(client, alice, STREET_ANSWERS, complete=False).get_json()["awards"]

    assert {"type": "xp", "xp": 50, "label": "Style quiz complete"} in first
    assert any(a.get("badge") == "style_explorer" for a in first)
    assert second == []
    assert partial == []
    assert progress_of(client, alice)["xp"] == 50


def test_likes_and_saves_award_xp_but_dislikes_do_not(client, alice):
    like = client.post("/interact", headers=alice.headers, json={"type": "like", "item": {"title": "A"}})
    dislike = client.post("/interact", headers=alice.headers, json={"type": "dislike", "item": {"title": "B"}})
    save = client.post("/interact", headers=alice.headers, json={"type": "save", "item": {"title": "C"}})

    assert like.get_json()["awards"][0] == {"type": "xp", "xp": 2, "label": "Idea rated"}
    assert dislike.get_json()["awards"] == []
    assert save.get_json()["awards"][0]["xp"] == 2
    assert progress_of(client, alice)["xp"] == 4


def test_first_action_of_the_day_continues_the_streak(client, db, alice):
    today = utc_today()
    for back in (2, 1):
        add_activity(db, "alice", today - datetime.timedelta(days=back))

    awards = client.post("/classify", headers=alice.headers, json={"image_url": img(1)}).get_json()["awards"]
    assert {"type": "streak", "streak": 3, "label": "3-day streak"} in awards

    later = client.post("/classify", headers=alice.headers, json={"image_url": img(2)}).get_json()["awards"]
    assert not any(a["type"] == "streak" for a in later)


def test_seven_day_streak_badge(client, db, alice):
    today = utc_today()
    for back in range(1, 7):
        add_activity(db, "alice", today - datetime.timedelta(days=back))

    awards = client.post("/classify", headers=alice.headers, json={"image_url": img(1)}).get_json()["awards"]

    assert "streak_7" in [a.get("badge") for a in awards]
    data = progress_of(client, alice)
    assert data["streak"] == 7
    assert data["best_streak"] == 7


def test_progress_is_per_user(client, db, alice, bob):
    client.post("/classify", headers=alice.headers, json={"image_url": img(1)})

    data = progress_of(client, bob)
    assert data["xp"] == 0
    assert all(not badge["earned"] for badge in data["badges"])


def test_level_up_every_100_xp(client, db, alice):
    add_activity(db, "alice", utc_today() - datetime.timedelta(days=40), xp=130)

    data = progress_of(client, alice)
    assert data["level"] == 2
    assert data["level_xp"] == 30


# --- client date ---------------------------------------------------------------------
def test_client_date_within_a_day_is_used(client, db, alice):
    tomorrow = utc_today() + datetime.timedelta(days=1)
    headers = {**alice.headers, "X-Client-Date": tomorrow.isoformat()}

    client.post("/classify", headers=headers, json={"image_url": img(1)})

    assert db.query("SELECT activity_date FROM user_activity WHERE username = 'alice'") == [(tomorrow,)]


@pytest.mark.parametrize("value", ["2001-01-01", "not-a-date", "", "2026-13-45"])
def test_implausible_client_date_falls_back_to_utc(client, db, alice, value):
    headers = {**alice.headers, "X-Client-Date": value}

    client.post("/classify", headers=headers, json={"image_url": img(1)})

    assert db.query("SELECT activity_date FROM user_activity WHERE username = 'alice'") == [(utc_today(),)]


def test_award_failure_does_not_fail_the_action(client, db, alice, monkeypatch):
    from services import progress

    def broken(cur, username, kind):
        cur.execute("SELECT * FROM table_that_does_not_exist")

    monkeypatch.setattr(progress, "_award", broken)

    res = client.post("/classify", headers=alice.headers, json={"image_url": img(1)})

    assert res.status_code == 200
    assert res.get_json()["awards"] == []
    assert len(db.uploads_of("alice")) == 1
