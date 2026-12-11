import logging
from flask import Blueprint, request, jsonify
from database import get_connection
from request_utils import json_object, text_fields
from security import get_current_user, require_auth
from psycopg.types.json import Jsonb
from services import progress, taste_profile

logger = logging.getLogger(__name__)

profile_bp = Blueprint('profile_bp', __name__)

# Maximum lengths follow the user_profiles columns; the TEXT ones are capped here.
PROFILE_FIELDS = {'gender': 50, 'budget_level': 100, 'sizes': 500, 'style_preferences': 500}
PREFERENCE_OPTIONS = {
    'style_aesthetics': {
        'Casual', 'Streetwear', 'Ethnic', 'Formal', 'Minimal', 'Sporty', 'Vintage', 'Bohemian',
    },
    'occasions': {
        'Everyday', 'Work', 'Social events', 'Travel', 'Parties', 'Weddings',
        'Festive occasions', 'Date nights',
    },
    'preferred_colors': {
        'Neutrals', 'Earth tones', 'Pastels', 'Bright colors', 'Monochrome', 'Jewel tones',
    },
    'fit_priorities': {
        'Comfort', 'Relaxed fit', 'Tailored fit', 'Modest coverage', 'Easy layering',
    },
    'outfit_goals': {
        'Polished', 'Comfortable', 'Expressive', 'Understated', 'Stand out', 'Versatile',
    },
}
PREFERENCE_MAX_SELECTIONS = 5


def _validate_preferences(value):
    if not isinstance(value, dict):
        return None, 'preferences must be an object'
    if set(value) - set(PREFERENCE_OPTIONS):
        return None, 'preferences contains an unsupported field'

    preferences = {}
    for field, options in PREFERENCE_OPTIONS.items():
        selections = value.get(field, [])
        if not isinstance(selections, list):
            return None, f'preferences.{field} must be a list'
        if len(selections) > PREFERENCE_MAX_SELECTIONS:
            return None, f'preferences.{field} must contain at most {PREFERENCE_MAX_SELECTIONS} selections'
        if any(not isinstance(selection, str) or selection not in options for selection in selections):
            return None, f'preferences.{field} contains an unsupported selection'
        if len(set(selections)) != len(selections):
            return None, f'preferences.{field} must not contain duplicates'
        preferences[field] = selections
    return preferences, None


@profile_bp.route('/profile', methods=['GET', 'POST', 'OPTIONS'])
@require_auth
def handle_profile():
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    username = get_current_user().username

    if request.method == 'GET':
        conn = None
        cur = None
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("""
                SELECT gender, budget_level, sizes, style_preferences, onboarding_preferences,
                       onboarding_completed_at, onboarding_dismissed_at
                FROM user_profiles WHERE username = %s
            """, (username,))
            row = cur.fetchone() or ('', '', '', '', {}, None, None)
            prefs = row[4] or {}
            return jsonify({
                'gender': row[0] or '',
                'budget_level': row[1] or '',
                'sizes': row[2] or '',
                'style_preferences': row[3] or '',
                'preferences': prefs,
                'quiz_answers': taste_profile.quiz_answers(prefs),
                'style_dna': taste_profile.style_dna(prefs),
                'onboarding_status': taste_profile.onboarding_status(row[5], row[6]),
            }), 200
        except Exception:
            logger.exception("Fetching profile failed")
            return jsonify({'error': 'Failed to fetch profile'}), 500
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    elif request.method == 'POST':
        data = json_object()
        if data is None:
            return jsonify({'error': 'Missing JSON body'}), 400

        supplied_fields = {name: data[name] for name in PROFILE_FIELDS if name in data}
        fields, error = text_fields(
            supplied_fields,
            {name: PROFILE_FIELDS[name] for name in supplied_fields},
        )
        if error:
            return jsonify({'error': error}), 400
        fields = {name: fields.get(name) for name in PROFILE_FIELDS}

        preferences = None
        if 'preferences' in data:
            preferences, error = _validate_preferences(data['preferences'])
            if error:
                return jsonify({'error': error}), 400

        conn = None
        cur = None
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO user_profiles
                    (username, gender, budget_level, sizes, style_preferences, onboarding_preferences)
                VALUES (%s, %s, %s, %s, %s, COALESCE(%s, '{}'::jsonb))
                ON CONFLICT (username) DO UPDATE
                SET gender = COALESCE(EXCLUDED.gender, user_profiles.gender),
                    budget_level = COALESCE(EXCLUDED.budget_level, user_profiles.budget_level),
                    sizes = COALESCE(EXCLUDED.sizes, user_profiles.sizes),
                    style_preferences = COALESCE(EXCLUDED.style_preferences, user_profiles.style_preferences),
                    onboarding_preferences = COALESCE(
                        EXCLUDED.onboarding_preferences, user_profiles.onboarding_preferences
                    ),
                    updated_at = CURRENT_TIMESTAMP;
            """, (
                username, fields['gender'], fields['budget_level'], fields['sizes'],
                fields['style_preferences'], Jsonb(preferences) if preferences is not None else None,
            ))
            conn.commit()

            return jsonify({'message': 'Profile saved successfully'}), 200
        except Exception:
            if conn:
                conn.rollback()
            logger.exception("Saving profile failed")
            return jsonify({'error': 'Failed to save profile'}), 500
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()


@profile_bp.route('/profile/quiz', methods=['POST'])
@require_auth
def save_quiz():
    """Save style-quiz answers (all or some) and return the Style DNA they give.

    {"answers": {...}, "complete": true} also marks onboarding as finished.
    Answers replace the stored ones as a whole. Gender and budget answers are
    copied to the matching profile fields.
    """
    data = json_object()
    if data is None:
        return jsonify({'error': 'Missing JSON body'}), 400
    answers, error = taste_profile.validate_quiz_answers(data.get('answers'))
    if error:
        return jsonify({'error': error}), 400
    complete = data.get('complete') is True
    username = get_current_user().username

    stored = taste_profile.stored_preferences(answers)
    fields = taste_profile.profile_fields_from_answers(answers)

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO user_profiles (username, gender, budget_level, onboarding_preferences,
                                           onboarding_completed_at)
                VALUES (%s, %s, %s, %s, CASE WHEN %s THEN now() END)
                ON CONFLICT (username) DO UPDATE
                SET gender = COALESCE(EXCLUDED.gender, user_profiles.gender),
                    budget_level = COALESCE(EXCLUDED.budget_level, user_profiles.budget_level),
                    onboarding_preferences = EXCLUDED.onboarding_preferences,
                    onboarding_completed_at = COALESCE(user_profiles.onboarding_completed_at,
                                                       EXCLUDED.onboarding_completed_at),
                    updated_at = CURRENT_TIMESTAMP
                RETURNING onboarding_completed_at, onboarding_dismissed_at
            """, (username, fields.get('gender'), fields.get('budget_level'), Jsonb(stored), complete))
            completed_at, dismissed_at = cur.fetchone()
            awards = award_quiz(cur, username) if complete else []
        conn.commit()
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Saving quiz answers failed")
        return jsonify({'error': 'Could not save your answers. Please try again.'}), 500
    finally:
        if conn:
            conn.close()

    return jsonify({
        'style_dna': stored['style_dna'],
        'quiz_answers': answers,
        'onboarding_status': taste_profile.onboarding_status(completed_at, dismissed_at),
        'awards': awards,
    }), 200


@profile_bp.route('/profile/quiz/skip', methods=['POST'])
@require_auth
def skip_quiz():
    """Put the quiz off: the app stops sending the user to it and shows a reminder instead."""
    username = get_current_user().username
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO user_profiles (username, onboarding_dismissed_at) VALUES (%s, now())
                ON CONFLICT (username) DO UPDATE
                SET onboarding_dismissed_at = COALESCE(user_profiles.onboarding_dismissed_at, now())
                RETURNING onboarding_completed_at, onboarding_dismissed_at
            """, (username,))
            completed_at, dismissed_at = cur.fetchone()
        conn.commit()
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Skipping the quiz failed")
        return jsonify({'error': 'Could not update onboarding. Please try again.'}), 500
    finally:
        if conn:
            conn.close()
    return jsonify({'onboarding_status': taste_profile.onboarding_status(completed_at, dismissed_at)}), 200


def award_quiz(cur, username):
    """XP and badges for finishing the quiz (XP only the first time)."""
    return progress.award(cur, username, 'quiz')
