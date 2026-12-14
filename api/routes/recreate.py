"""Recreate a Look: dress like a character, celebrity or photo.

Two steps, so users can edit the breakdown before any shopping credit is used:

POST /recreate-look/analyze   (uses a "recreate" credit)
    {"description": "Peter Parker in Homecoming, school look",
     "image": "data:image/jpeg;base64,..." (optional),
     "gender": "male" | "female" | "any" (optional; default from the profile)}
    -> {"look": {"title", "summary", "pieces": [{"name", "color", "material",
        "fit", "details", "query"}]}, "gender", "usage"}

POST /recreate-look/shop      (uses an "idea_search" credit)
    {"title": "...", "pieces": [{"name": "Hoodie", "query": "red navy zip hoodie"}],
     "gender": "male" | "female" | "any"}
    -> {"pieces": [{"name", "query_used", "results": [...]}], "usage"}

Photos are only sent to Gemini for this request; they are never stored.
"""
import base64
import binascii
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import google.generativeai as genai
from flask import Blueprint, current_app, jsonify
from PIL import Image

import rate_limit
from config import Config
from database import get_connection
from prompts.gemini_prompts import RECREATE_LOOK_PROMPT
from request_utils import json_object
from routes import idea_search
from security import get_current_user, require_auth
from services import search_quality
from services.gemini_service import _clean_json_response
from services.taste_profile import budget_query_hint, load_taste_profile

logger = logging.getLogger(__name__)

recreate_bp = Blueprint('recreate_bp', __name__)

MAX_DESCRIPTION_LENGTH = 300
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_MAX_SIDE = 1024
IMAGE_DATA_URL = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,(.+)$", re.DOTALL)
MAX_PIECES = 6          # in a breakdown
MAX_SHOP_PIECES = 4     # shopped at once (one shopping search each)
RESULTS_PER_PIECE = 4
PIECE_TEXT_FIELDS = {"name": 60, "color": 60, "material": 60, "fit": 40, "details": 120, "query": 120}
GENDER_CHOICES = {"male": search_quality.MALE, "female": search_quality.FEMALE, "any": None}


class LookAnalysisError(RuntimeError):
    """Gemini could not break the look down."""


# --- Helpers ---------------------------------------------------------------------
def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def _decode_image(data_url):
    """A PIL image from a data URL, shrunk for Gemini; None plus an error message if invalid."""
    if not isinstance(data_url, str):
        return None, "image must be a data URL"
    match = IMAGE_DATA_URL.match(data_url.strip())
    if not match:
        return None, "image must be a JPEG, PNG or WebP data URL"
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError):
        return None, "image is not valid base64"
    if len(raw) > MAX_IMAGE_BYTES:
        return None, "image is too large (5 MB at most)"
    try:
        with Image.open(BytesIO(raw)) as img:
            img.load()
            image = img.convert("RGB")
    except Exception:
        return None, "image could not be read"
    image.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
    return image, None


def _load_taste(username):
    conn = get_connection()
    try:
        cur = conn.cursor()
        taste = load_taste_profile(cur, username)
        cur.close()
    finally:
        conn.close()
    return taste


def _requested_gender(value, description, taste):
    """(gender, error). An explicit choice wins, then the description, then the profile."""
    if value is not None:
        if value not in GENDER_CHOICES:
            return None, "gender must be male, female or any"
        return GENDER_CHOICES[value], None
    return search_quality.resolve_target_gender(description, (taste or {}).get("gender")), None


def clean_pieces(pieces, limit):
    """Keeps well-formed pieces (name and query required), trimmed, at most `limit`."""
    clean = []
    for piece in pieces if isinstance(pieces, list) else []:
        if not isinstance(piece, dict):
            continue
        item = {field: _clean_text(piece.get(field), size) for field, size in PIECE_TEXT_FIELDS.items()}
        if item["name"] and item["query"]:
            clean.append(item)
        if len(clean) >= limit:
            break
    return clean


def analyze_look(description, image, gender):
    """Gemini's breakdown of the look as a dict. Raises LookAnalysisError."""
    if not Config.GEMINI_API_KEY:
        raise LookAnalysisError("Gemini is not configured")
    source = ("A photo of an outfit (attached)." if image is not None
              else "A character, celebrity or style the user described in words.")
    prompt = RECREATE_LOOK_PROMPT.format(
        source=source,
        description=description or "(none)",
        target_gender=search_quality.gender_prompt_text(gender),
    )
    try:
        genai.configure(api_key=Config.GEMINI_API_KEY)
        model = genai.GenerativeModel(Config.GEMINI_MODEL)
        response = model.generate_content([prompt, image] if image is not None else prompt)
        parsed = json.loads(_clean_json_response(response.text or ""))
    except Exception as e:
        logger.warning("Look analysis failed: %s", e)
        raise LookAnalysisError("Look analysis failed") from e
    if not isinstance(parsed, dict):
        raise LookAnalysisError("Look analysis returned an unexpected shape")
    return parsed


def fallback_look(description):
    """Without Gemini, a described look can still be searched as one piece."""
    return {
        "title": description[:60],
        "summary": "We couldn't break this look into pieces right now, so it is searched as a whole.",
        "pieces": [{"name": "Full look", "query": f"{description} inspired outfit"}],
        "approximate": True,
    }


def debug_piece_results(piece_name):
    """Canned shopping results for tests and local development."""
    return [
        {"title": f"Men's {piece_name} - Black", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": f"Men's {piece_name} - Navy", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": f"Men's Classic {piece_name}", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": f"Women's {piece_name}", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": f"Women's Relaxed {piece_name}", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
        {"title": f"Unisex Everyday {piece_name}", "price": "Debug", "link": "", "thumbnail": "", "source": "Local Debug"},
    ]


def _debug_allowed(data, username):
    return data.get("debug_no_serpapi") is True and (
        current_app.testing or current_app.debug
        or username in current_app.config.get("ADMIN_USERNAMES", [])
    )


def _disliked_titles(username):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT title FROM user_interactions
               WHERE username = %s AND interaction_type = 'dislike'
               ORDER BY created_at DESC LIMIT 200""",
            (username,),
        )
        titles = [row[0] for row in cur.fetchall()]
        cur.close()
    finally:
        conn.close()
    return titles


def _log_search(username, title, queries):
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO search_logs (username, raw_prompt, generated_query) VALUES (%s, %s, %s)",
                (username, f"Recreate: {title}"[:500], " | ".join(queries)),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.exception("Failed to log recreate search")


# --- Routes ----------------------------------------------------------------------
@recreate_bp.route('/recreate-look/analyze', methods=['POST'])
@require_auth
def analyze():
    data = json_object()
    if data is None:
        return jsonify({'error': 'Invalid request'}), 400

    description = data.get('description') or ""
    if not isinstance(description, str):
        return jsonify({'error': 'description must be text'}), 400
    description = " ".join(description.split())
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return jsonify({'error': f'Please describe the look in at most {MAX_DESCRIPTION_LENGTH} characters'}), 400

    image = None
    if data.get('image') is not None:
        image, error = _decode_image(data['image'])
        if error:
            return jsonify({'error': error}), 400
    if not description and image is None:
        return jsonify({'error': 'Add a photo or describe the look'}), 400

    username = get_current_user().username
    taste = _load_taste(username)
    gender, error = _requested_gender(data.get('gender'), description, taste)
    if error:
        return jsonify({'error': error}), 400

    limited, usage = rate_limit.consume("recreate")
    if limited:
        return limited

    try:
        look = analyze_look(description, image, gender)
        pieces = clean_pieces(look.get("pieces"), MAX_PIECES)
        if not pieces:
            raise LookAnalysisError("No usable pieces")
        result = {
            "title": _clean_text(look.get("title"), 80) or (description[:60] or "Your look"),
            "summary": _clean_text(look.get("summary"), 240),
            "pieces": pieces,
            "approximate": False,
        }
    except LookAnalysisError:
        if image is not None or not description:
            return jsonify({
                'error': 'analysis_failed',
                'message': "We couldn't read the outfit in that photo. Try a clearer, full-length picture.",
            }), 502
        result = fallback_look(description)
        result["pieces"] = clean_pieces(result["pieces"], 1)

    return jsonify({
        'look': result,
        'gender': {search_quality.MALE: 'male', search_quality.FEMALE: 'female'}.get(gender, 'any'),
        'usage': usage,
    }), 200


@recreate_bp.route('/recreate-look/shop', methods=['POST'])
@require_auth
def shop():
    data = json_object()
    if data is None:
        return jsonify({'error': 'Invalid request'}), 400

    pieces = clean_pieces(data.get('pieces'), MAX_SHOP_PIECES + 1)
    if not pieces:
        return jsonify({'error': 'Pick at least one piece to shop'}), 400
    if len(pieces) > MAX_SHOP_PIECES:
        return jsonify({'error': f'Pick at most {MAX_SHOP_PIECES} pieces at a time'}), 400
    title = _clean_text(data.get('title'), 80) or "Recreated look"

    username = get_current_user().username
    taste = _load_taste(username)
    gender, error = _requested_gender(data.get('gender'), title, taste)
    if error:
        return jsonify({'error': error}), 400
    debug = _debug_allowed(data, username)

    limited, usage = rate_limit.consume("idea_search")
    if limited:
        return limited

    budget_hint = budget_query_hint(taste)
    queries = []
    for piece in pieces:
        query = piece["query"] + (f" {budget_hint}" if budget_hint else "")
        queries.append(search_quality.gender_query(query, gender))
    _log_search(username, title, queries)

    if debug:
        raw_by_piece = [debug_piece_results(piece["name"]) for piece in pieces]
    else:
        # One shopping search per piece, in parallel: a look should not take 4x as long.
        app = current_app._get_current_object()

        def search(query):
            with app.app_context():
                return idea_search.run_shopping_search(query)

        with ThreadPoolExecutor(max_workers=len(queries)) as pool:
            outcomes = list(pool.map(search, queries))
        errors = [error for _, error in outcomes if error]
        if len(errors) == len(outcomes):
            return errors[0]
        raw_by_piece = [results or [] for results, _ in outcomes]

    disliked = _disliked_titles(username)
    summary = {"liked_keywords": [], "liked_clusters": {}, "disliked_keywords": [], "disliked_clusters": []}
    seen = set()  # the same product must not show up under two pieces
    shopped = []
    for piece, query, raw in zip(pieces, queries, raw_by_piece):
        ranked = idea_search.prepare_results(raw, piece["query"], summary, {"boosts": {}, "penalties": {}},
                                             gender=gender, disliked_titles=disliked)
        results = []
        for item in ranked:
            key = search_quality.family_key(item.get("title", ""))
            if key in seen:
                continue
            seen.add(key)
            results.append(idea_search.clean_result(item))
            if len(results) >= RESULTS_PER_PIECE:
                break
        shopped.append({"name": piece["name"], "query_used": query, "results": results})

    return jsonify({'title': title, 'pieces': shopped, 'usage': usage}), 200
