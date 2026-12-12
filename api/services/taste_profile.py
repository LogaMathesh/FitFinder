"""The user's taste: style-quiz answers, the Style DNA computed from them, and
helpers that turn both into context for recommendations.

Quiz questions, options and scoring weights live in data/style_quiz.json,
which the frontend imports too, so both sides always agree on valid answers.

Stored in user_profiles.onboarding_preferences as
    {"version": 2, "answers": {...}, "style_dna": {...}}
Older rows hold the version-1 shape (lists of labels per field); they are
still understood everywhere a taste profile is read.
"""
import json
from pathlib import Path

QUIZ_FILE = Path(__file__).resolve().parent.parent / "data" / "style_quiz.json"
QUIZ = json.loads(QUIZ_FILE.read_text(encoding="utf-8"))
QUESTIONS = {question["id"]: question for question in QUIZ["questions"]}
AESTHETICS = QUIZ["aesthetics"]
PALETTES = QUIZ["palettes"]
QUIZ_VERSION = QUIZ["version"]

GENDER_FOR_SHOP_FOR = {"menswear": "Male", "womenswear": "Female", "both": "Unisex"}
EXPLORER_DNA = {
    "archetype_id": "explorer",
    "archetype": "Open Explorer",
    "emoji": "🧭",
    "tagline": "Still exploring, so every look is on the table.",
    "traits": [],
    "palette": PALETTES["neutrals"]["colors"][:2] + PALETTES["monochrome"]["colors"][:2],
}


# --- Validation ----------------------------------------------------------------
def validate_quiz_answers(answers):
    """(clean_answers, None) for a valid answers object, or (None, error message).

    Every question is optional; unanswered questions are simply left out.
    """
    if not isinstance(answers, dict):
        return None, "answers must be an object"
    unknown = set(answers) - set(QUESTIONS)
    if unknown:
        return None, "answers contains an unsupported question"

    clean = {}
    for question_id, value in answers.items():
        if value is None:
            continue
        question = QUESTIONS[question_id]
        kind = question["type"]
        if kind in ("single", "duel"):
            if not isinstance(value, str) or value not in question["options"]:
                return None, f"answers.{question_id} is not a valid option"
            clean[question_id] = value
        elif kind == "multi":
            if not isinstance(value, list):
                return None, f"answers.{question_id} must be a list"
            if len(value) > question["max"]:
                return None, f"answers.{question_id} allows at most {question['max']} picks"
            if any(not isinstance(v, str) or v not in question["options"] for v in value):
                return None, f"answers.{question_id} contains an unsupported option"
            if len(set(value)) != len(value):
                return None, f"answers.{question_id} must not contain duplicates"
            clean[question_id] = value
        elif kind == "sliders":
            if not isinstance(value, dict) or set(value) - set(question["sliders"]):
                return None, f"answers.{question_id} contains an unsupported slider"
            for slider_id, position in value.items():
                if isinstance(position, bool) or not isinstance(position, int) or not 0 <= position <= 100:
                    return None, f"answers.{question_id}.{slider_id} must be a whole number from 0 to 100"
            clean[question_id] = dict(value)
        elif kind == "boolean":
            if not isinstance(value, bool):
                return None, f"answers.{question_id} must be true or false"
            clean[question_id] = value
    return clean, None


# --- Style DNA -------------------------------------------------------------------
def _add(scores, weights, factor=1.0):
    for aesthetic, weight in (weights or {}).items():
        if aesthetic in scores:
            scores[aesthetic] += weight * factor


def aesthetic_scores(answers):
    """Raw score per aesthetic from the answers (deterministic)."""
    scores = {aesthetic: 0.0 for aesthetic in AESTHETICS}
    for question_id, value in (answers or {}).items():
        question = QUESTIONS.get(question_id)
        if not question:
            continue
        kind = question["type"]
        if kind in ("single", "duel"):
            _add(scores, question["options"].get(value, {}).get("scores"))
        elif kind == "multi":
            for option_id in value:
                _add(scores, question["options"].get(option_id, {}).get("scores"))
        elif kind == "sliders":
            for slider_id, position in value.items():
                slider = question["sliders"].get(slider_id)
                if not slider:
                    continue
                if position < 50:
                    _add(scores, slider["low_scores"], (50 - position) / 50)
                elif position > 50:
                    _add(scores, slider["high_scores"], (position - 50) / 50)
    return scores


def _percentages(values):
    """Whole-number percentages of `values` that add up to exactly 100."""
    total = sum(values)
    raw = [value * 100 / total for value in values]
    floors = [int(r) for r in raw]
    remainder = 100 - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - floors[i], reverse=True)
    for i in order[:remainder]:
        floors[i] += 1
    return floors


def compute_style_dna(answers):
    scores = aesthetic_scores(answers)
    ranked = sorted(
        (item for item in scores.items() if item[1] > 0),
        # Ties keep the order the aesthetics are listed in, so results never flicker.
        key=lambda item: (-item[1], list(AESTHETICS).index(item[0])),
    )
    palette = []
    for palette_id in (answers or {}).get("palettes", []):
        palette.extend(PALETTES[palette_id]["colors"][:2])
    if not ranked:
        dna = dict(EXPLORER_DNA)
        if palette:
            dna["palette"] = palette[:8]
        return dna

    top = ranked[:3]
    percents = _percentages([score for _, score in top])
    lead = AESTHETICS[top[0][0]]
    return {
        "archetype_id": top[0][0],
        "archetype": lead["archetype"],
        "emoji": lead["emoji"],
        "tagline": lead["tagline"],
        "traits": [
            {"id": aesthetic, "label": AESTHETICS[aesthetic]["label"], "percent": percent}
            for (aesthetic, _), percent in zip(top, percents)
        ],
        "palette": palette[:8] or EXPLORER_DNA["palette"],
    }


def profile_fields_from_answers(answers):
    """user_profiles columns the quiz also fills in (only for answered questions)."""
    fields = {}
    if answers.get("shop_for") in GENDER_FOR_SHOP_FOR:
        fields["gender"] = GENDER_FOR_SHOP_FOR[answers["shop_for"]]
    budget = QUESTIONS["budget"]["options"].get(answers.get("budget"))
    if budget:
        fields["budget_level"] = budget["profile_value"]
    return fields


def stored_preferences(answers):
    return {"version": QUIZ_VERSION, "answers": answers, "style_dna": compute_style_dna(answers)}


# --- Reading a stored profile -----------------------------------------------------
def quiz_answers(onboarding_preferences):
    prefs = onboarding_preferences or {}
    if prefs.get("version") == QUIZ_VERSION and isinstance(prefs.get("answers"), dict):
        return prefs["answers"]
    return {}


def style_dna(onboarding_preferences):
    prefs = onboarding_preferences or {}
    if prefs.get("version") == QUIZ_VERSION:
        return prefs.get("style_dna") or compute_style_dna(prefs.get("answers"))
    return None


def onboarding_status(completed_at, dismissed_at):
    if completed_at:
        return "completed"
    if dismissed_at:
        return "skipped"
    return "pending"


def fetch_onboarding_status(cur, username):
    cur.execute(
        "SELECT onboarding_completed_at, onboarding_dismissed_at FROM user_profiles WHERE username = %s",
        (username,),
    )
    row = cur.fetchone()
    return onboarding_status(*row) if row else "pending"


def load_taste_profile(cur, username):
    """Everything known about the user's taste, or None if they have no profile."""
    cur.execute(
        """SELECT gender, budget_level, sizes, style_preferences, onboarding_preferences
           FROM user_profiles WHERE username = %s""",
        (username,),
    )
    row = cur.fetchone()
    if not row:
        return None
    gender, budget, sizes, style, prefs = row
    return {
        "gender": gender or "",
        "budget_level": budget or "",
        "sizes": sizes or "",
        "style_preferences": style or "",
        "answers": quiz_answers(prefs),
        "style_dna": style_dna(prefs),
        "legacy_preferences": prefs if prefs and prefs.get("version") != QUIZ_VERSION else {},
    }


def _labels(question_id, option_ids):
    options = QUESTIONS[question_id]["options"]
    return [options[o]["label"] for o in option_ids if o in options]


def taste_summary(profile):
    """Human-readable taste lines, used in prompts and shown nowhere else."""
    if not profile:
        return []
    answers = profile.get("answers") or {}
    lines = []
    if profile.get("gender"):
        lines.append(f"Shops for: {profile['gender']}")
    if profile.get("budget_level"):
        lines.append(f"Budget: {profile['budget_level']}")
    if profile.get("sizes"):
        lines.append(f"Sizes: {profile['sizes']}")
    if profile.get("style_preferences"):
        lines.append(f"In their own words: {profile['style_preferences']}")
    dna = profile.get("style_dna")
    if dna and dna.get("traits"):
        traits = ", ".join(f"{t['label']} {t['percent']}%" for t in dna["traits"])
        lines.append(f"Style DNA: {dna['archetype']} ({traits})")
    for question_id, title in (
        ("vibes", "Vibes they like"), ("palettes", "Colour palettes"),
        ("occasions", "Dresses for"), ("feel", "Wants outfits to feel"),
    ):
        labels = _labels(question_id, answers.get(question_id, []))
        if labels:
            lines.append(f"{title}: {', '.join(labels)}")
    for question_id in ("duel_shoes", "duel_fit", "duel_print"):
        if answers.get(question_id):
            lines.append(f"Prefers {_labels(question_id, [answers[question_id]])[0].lower()}")
    if answers.get("climate"):
        lines.append(f"Usual weather: {_labels('climate', [answers['climate']])[0].lower()}")
    legacy = profile.get("legacy_preferences")
    if legacy:
        lines.append("Self-reported fashion preferences: " + json.dumps(legacy, ensure_ascii=False))
    return lines


def taste_prompt_text(profile):
    lines = taste_summary(profile)
    return "\n".join(f"- {line}" for line in lines)


def taste_keywords(profile):
    """Lower-case words that signal a good match in a product title."""
    if not profile:
        return []
    answers = profile.get("answers") or {}
    words = []
    for palette_id in answers.get("palettes", []):
        words.extend(PALETTES[palette_id]["keywords"])
    dna = profile.get("style_dna") or {}
    for trait in dna.get("traits", [])[:2]:
        words.append(trait["label"].lower())
    if answers.get("duel_shoes"):
        words.append(answers["duel_shoes"])
    return list(dict.fromkeys(words))


def budget_query_hint(profile):
    answers = (profile or {}).get("answers") or {}
    option = QUESTIONS["budget"]["options"].get(answers.get("budget"))
    return option["query_hint"] if option else ""
