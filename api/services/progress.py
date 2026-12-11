"""Daily streaks, XP and badges.

Routes call award(cur, username, kind) inside their own transaction, after the
action itself succeeded. It records the day's activity, adds XP (up to a daily
cap per kind) and returns the awards the client should celebrate:

    [{"type": "xp", "xp": 10, "label": "Wardrobe upload"},
     {"type": "badge", "badge": "first_piece", "label": "First Piece", "emoji": "👕", ...},
     {"type": "streak", "streak": 3, "label": "3-day streak"}]

A failure here never fails the action: award() works in a savepoint and returns
[] on any error.

Days are the user's local calendar days. The client sends its date in the
X-Client-Date header (YYYY-MM-DD); it is used when within one day of the
server's UTC date, otherwise the UTC date is used.
"""
import datetime
import logging

from flask import has_request_context, request

logger = logging.getLogger(__name__)

XP_PER_LEVEL = 100

# kind -> XP per action, how many actions a day earn XP, label for the toast.
# once: XP only the first time ever (later ones still count for the streak).
KINDS = {
    "quiz": {"xp": 50, "daily_cap": 1, "label": "Style quiz complete", "once": True},
    "upload": {"xp": 10, "daily_cap": 3, "label": "Wardrobe upload"},
    "outfit_saved": {"xp": 20, "daily_cap": 3, "label": "Outfit saved"},
    "outfit_worn": {"xp": 15, "daily_cap": 1, "label": "Outfit worn"},
    "idea_like": {"xp": 2, "daily_cap": 10, "label": "Idea rated"},
    "daily_outfit": {"xp": 5, "daily_cap": 1, "label": "Checked today's outfit"},
}

# Shown in this order. Each badge's rule reads the stats from _stats().
BADGES = [
    {"id": "style_explorer", "label": "Style Explorer", "emoji": "🧭",
     "description": "Finished the style quiz."},
    {"id": "first_piece", "label": "First Piece", "emoji": "👕",
     "description": "Uploaded your first wardrobe piece."},
    {"id": "closet_10", "label": "Closet 10", "emoji": "🗄️",
     "description": "Uploaded 10 wardrobe pieces."},
    {"id": "lookbook_lover", "label": "Lookbook Lover", "emoji": "📸",
     "description": "Saved 5 outfits to your lookbook."},
    {"id": "streak_7", "label": "On Fire", "emoji": "🔥",
     "description": "Kept a 7-day style streak."},
    {"id": "streak_30", "label": "Style Legend", "emoji": "🏆",
     "description": "Kept a 30-day style streak."},
]
BADGES_BY_ID = {badge["id"]: badge for badge in BADGES}

BADGE_RULES = {
    "style_explorer": lambda s: s["quiz"] > 0,
    "first_piece": lambda s: s["uploads"] >= 1,
    "closet_10": lambda s: s["uploads"] >= 10,
    "lookbook_lover": lambda s: s["outfits_saved"] >= 5,
    "streak_7": lambda s: s["best_streak"] >= 7,
    "streak_30": lambda s: s["best_streak"] >= 30,
}


def today():
    """The user's local date (from X-Client-Date when plausible), else UTC."""
    utc_today = datetime.datetime.now(datetime.timezone.utc).date()
    if not has_request_context():
        return utc_today
    raw = request.headers.get("X-Client-Date", "")
    try:
        client = datetime.date.fromisoformat(raw.strip())
    except ValueError:
        return utc_today
    if abs((client - utc_today).days) <= 1:
        return client
    return utc_today


def streaks(dates, day):
    """(current, best) streak lengths from a set of active dates.

    The current streak is still alive on `day` if the user was active
    yesterday but not yet today.
    """
    if not dates:
        return 0, 0
    ordered = sorted(dates)
    best = run = 1
    for previous, current in zip(ordered, ordered[1:]):
        run = run + 1 if (current - previous).days == 1 else 1
        best = max(best, run)

    one_day = datetime.timedelta(days=1)
    cursor = day if day in dates else day - one_day
    current = 0
    while cursor in dates:
        current += 1
        cursor -= one_day
    return current, max(best, current)


def _active_dates(cur, username):
    cur.execute(
        "SELECT DISTINCT activity_date FROM user_activity WHERE username = %s",
        (username,),
    )
    return {row[0] for row in cur.fetchall()}


def _stats(cur, username, day):
    cur.execute(
        """SELECT kind, SUM(count) FROM user_activity
           WHERE username = %s AND kind IN ('quiz', 'outfit_saved') GROUP BY kind""",
        (username,),
    )
    counts = dict(cur.fetchall())
    cur.execute("SELECT count(*) FROM uploads WHERE username = %s", (username,))
    uploads = cur.fetchone()[0]
    current, best = streaks(_active_dates(cur, username), day)
    return {
        "quiz": int(counts.get("quiz") or 0),
        "outfits_saved": int(counts.get("outfit_saved") or 0),
        "uploads": int(uploads or 0),
        "streak": current,
        "best_streak": best,
    }


def _grant_badges(cur, username, stats):
    """Insert badges whose rule now holds; return the ones that are new."""
    earned = [badge_id for badge_id, rule in BADGE_RULES.items() if rule(stats)]
    if not earned:
        return []
    cur.execute(
        """INSERT INTO user_badges (username, badge)
           SELECT %s, unnest(%s::text[])
           ON CONFLICT DO NOTHING
           RETURNING badge""",
        (username, earned),
    )
    new = {row[0] for row in cur.fetchall()}
    return [badge_id for badge_id in earned if badge_id in new]


def _award(cur, username, kind):
    rule = KINDS[kind]
    day = today()

    had_today = bool(_active_dates_on(cur, username, day))

    per_action = rule["xp"]
    if rule.get("once"):
        cur.execute(
            "SELECT 1 FROM user_activity WHERE username = %s AND kind = %s AND xp > 0 LIMIT 1",
            (username, kind),
        )
        if cur.fetchone():
            per_action = 0

    cur.execute(
        """INSERT INTO user_activity (username, activity_date, kind, count, xp)
           VALUES (%s, %s, %s, 1, %s)
           ON CONFLICT (username, activity_date, kind) DO UPDATE
           SET count = user_activity.count + 1,
               xp = user_activity.xp + CASE WHEN user_activity.count < %s THEN %s ELSE 0 END
           RETURNING count""",
        (username, day, kind, per_action, rule["daily_cap"], per_action),
    )
    count = cur.fetchone()[0]
    xp = per_action if count <= rule["daily_cap"] else 0

    awards = []
    if xp:
        awards.append({"type": "xp", "xp": xp, "label": rule["label"]})

    stats = _stats(cur, username, day)
    if not had_today and stats["streak"] >= 2:
        awards.append({"type": "streak", "streak": stats["streak"],
                       "label": f"{stats['streak']}-day streak"})
    for badge_id in _grant_badges(cur, username, stats):
        awards.append({"type": "badge", "badge": badge_id, **_badge_fields(badge_id)})
    return awards


def _active_dates_on(cur, username, day):
    cur.execute(
        "SELECT 1 FROM user_activity WHERE username = %s AND activity_date = %s LIMIT 1",
        (username, day),
    )
    return cur.fetchone()


def _badge_fields(badge_id):
    badge = BADGES_BY_ID[badge_id]
    return {"label": badge["label"], "emoji": badge["emoji"], "description": badge["description"]}


def award(cur, username, kind):
    """Record an action and return the awards it earned (see module docstring)."""
    if kind not in KINDS:
        raise ValueError(f"unknown activity kind: {kind}")
    try:
        with cur.connection.transaction():
            return _award(cur, username, kind)
    except Exception:
        logger.exception("Recording %s activity failed", kind)
        return []


def get_progress(cur, username):
    day = today()
    cur.execute("SELECT COALESCE(SUM(xp), 0) FROM user_activity WHERE username = %s", (username,))
    xp = int(cur.fetchone()[0])
    dates = _active_dates(cur, username)
    current, best = streaks(dates, day)
    cur.execute("SELECT badge, earned_at FROM user_badges WHERE username = %s", (username,))
    earned = {badge: earned_at for badge, earned_at in cur.fetchall()}
    week = [day - datetime.timedelta(days=offset) for offset in range(6, -1, -1)]
    return {
        "xp": xp,
        "level": xp // XP_PER_LEVEL + 1,
        "level_xp": xp % XP_PER_LEVEL,
        "xp_per_level": XP_PER_LEVEL,
        "streak": current,
        "best_streak": best,
        "today_done": day in dates,
        "today": day.isoformat(),
        "week": [{"date": d.isoformat(), "active": d in dates} for d in week],
        "badges": [
            {
                "id": badge["id"],
                "label": badge["label"],
                "emoji": badge["emoji"],
                "description": badge["description"],
                "earned": badge["id"] in earned,
                "earned_at": earned[badge["id"]].isoformat() if badge["id"] in earned else None,
            }
            for badge in BADGES
        ],
    }
