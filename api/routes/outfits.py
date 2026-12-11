"""Lookbook: outfits built from the user's own wardrobe pieces.

Every query is limited to the signed-in user's rows; another user's outfit
answers 404, the same as one that does not exist.
"""
import datetime
import logging

from flask import Blueprint, jsonify

from database import get_connection
from request_utils import json_object, parse_id
from security import get_current_user, require_auth
from psycopg.types.json import Jsonb

from services import daily_outfit, progress
from services.taste_profile import QUESTIONS, load_taste_profile, taste_keywords

logger = logging.getLogger(__name__)

outfits_bp = Blueprint('outfits_bp', __name__)

# Slots on the outfit board, in display order.
SLOTS = ('top', 'bottom', 'full', 'layer', 'shoes', 'accessory')
OCCASIONS = set(QUESTIONS['occasions']['options'])
MAX_NAME_LENGTH = 100
MAX_OUTFITS = 200
DEFAULT_NAME = 'My outfit'
CALENDAR_DAYS = 28


class BadRequest(Exception):
    pass


def _clean_name(value):
    if value is None:
        return DEFAULT_NAME
    if not isinstance(value, str):
        raise BadRequest('name must be a string')
    name = value.strip()
    if len(name) > MAX_NAME_LENGTH:
        raise BadRequest(f'name must be at most {MAX_NAME_LENGTH} characters')
    return name or DEFAULT_NAME


def _clean_occasion(value):
    if value in (None, ''):
        return None
    if value not in OCCASIONS:
        raise BadRequest('occasion is not supported')
    return value


def _clean_items(value):
    """{slot: upload_id} with known slots, at least one piece and no piece twice."""
    if not isinstance(value, dict) or not value:
        raise BadRequest('Add at least one piece to the outfit')
    items = {}
    for slot, raw_id in value.items():
        if slot not in SLOTS:
            raise BadRequest(f'Unknown slot: {slot}')
        upload_id = parse_id(raw_id)
        if upload_id is None:
            raise BadRequest(f'items.{slot} must be a piece id')
        items[slot] = upload_id
    if len(set(items.values())) != len(items):
        raise BadRequest('A piece can only be used once per outfit')
    return items


def _check_pieces_owned(cur, username, items):
    ids = list(set(items.values()))
    cur.execute("SELECT id FROM uploads WHERE username = %s AND id = ANY(%s)", (username, ids))
    if len(cur.fetchall()) != len(ids):
        raise BadRequest('That piece is not in your wardrobe')


def _write_items(cur, outfit_id, items):
    cur.execute("DELETE FROM outfit_items WHERE outfit_id = %s", (outfit_id,))
    for slot, upload_id in items.items():
        cur.execute(
            "INSERT INTO outfit_items (outfit_id, upload_id, slot) VALUES (%s, %s, %s)",
            (outfit_id, upload_id, slot),
        )


def load_outfits(cur, username, outfit_ids=None):
    """The user's outfits (newest first) with their pieces and wear history."""
    params = [username]
    only = ''
    if outfit_ids is not None:
        only = ' AND id = ANY(%s)'
        params.append(list(outfit_ids))
    cur.execute(
        f"""SELECT id, name, occasion, created_at FROM outfits
            WHERE username = %s{only} ORDER BY created_at DESC, id DESC""",
        params,
    )
    outfits = [
        {'id': row[0], 'name': row[1], 'occasion': row[2],
         'created_at': row[3].isoformat() if row[3] else None,
         'items': [], 'wear_count': 0, 'last_worn': None, 'worn_today': False}
        for row in cur.fetchall()
    ]
    if not outfits:
        return []
    by_id = {outfit['id']: outfit for outfit in outfits}
    ids = list(by_id)

    cur.execute(
        """SELECT oi.outfit_id, oi.slot, u.id, u.image_path, u.position, u.style, u.color
           FROM outfit_items oi JOIN uploads u ON u.id = oi.upload_id
           WHERE oi.outfit_id = ANY(%s) AND u.username = %s""",
        (ids, username),
    )
    order = {slot: index for index, slot in enumerate(SLOTS)}
    for outfit_id, slot, upload_id, image_url, position, style, color in cur.fetchall():
        by_id[outfit_id]['items'].append({
            'slot': slot, 'upload_id': upload_id, 'image_url': image_url,
            'position': position, 'style': style, 'color': color,
        })
    for outfit in outfits:
        outfit['items'].sort(key=lambda item: order.get(item['slot'], len(order)))

    today = progress.today()
    cur.execute(
        """SELECT outfit_id, count(*), max(worn_on), bool_or(worn_on = %s)
           FROM outfit_wears WHERE outfit_id = ANY(%s) GROUP BY outfit_id""",
        (today, ids),
    )
    for outfit_id, count, last_worn, worn_today in cur.fetchall():
        by_id[outfit_id].update({
            'wear_count': count,
            'last_worn': last_worn.isoformat() if last_worn else None,
            'worn_today': bool(worn_today),
        })
    return outfits


def _calendar(cur, username):
    today = progress.today()
    start = today - datetime.timedelta(days=CALENDAR_DAYS - 1)
    cur.execute(
        """SELECT w.worn_on, w.outfit_id FROM outfit_wears w
           JOIN outfits o ON o.id = w.outfit_id
           WHERE o.username = %s AND w.worn_on BETWEEN %s AND %s
           ORDER BY w.worn_on, w.created_at""",
        (username, start, today),
    )
    return [{'date': day.isoformat(), 'outfit_id': outfit_id} for day, outfit_id in cur.fetchall()]


def _owned(cur, username, outfit_id):
    cur.execute("SELECT 1 FROM outfits WHERE id = %s AND username = %s FOR UPDATE", (outfit_id, username))
    return cur.fetchone() is not None


def _not_found():
    return jsonify({'error': 'Outfit not found'}), 404


@outfits_bp.route('/outfits', methods=['GET'])
@require_auth
def list_outfits():
    username = get_current_user().username
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            return jsonify({
                'outfits': load_outfits(cur, username),
                'calendar': _calendar(cur, username),
                'today': progress.today().isoformat(),
                'slots': list(SLOTS),
            }), 200
    except Exception:
        logger.exception("Listing outfits failed")
        return jsonify({'error': 'Could not load your lookbook.'}), 500
    finally:
        if conn:
            conn.close()


@outfits_bp.route('/outfits', methods=['POST'])
@require_auth
def create_outfit():
    data = json_object()
    if data is None:
        return jsonify({'error': 'Missing JSON body'}), 400
    username = get_current_user().username
    try:
        name = _clean_name(data.get('name'))
        occasion = _clean_occasion(data.get('occasion'))
        items = _clean_items(data.get('items'))
    except BadRequest as error:
        return jsonify({'error': str(error)}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM outfits WHERE username = %s", (username,))
            if cur.fetchone()[0] >= MAX_OUTFITS:
                return jsonify({'error': f'Your lookbook is full ({MAX_OUTFITS} outfits). Delete one to add more.'}), 400
            _check_pieces_owned(cur, username, items)
            cur.execute(
                "INSERT INTO outfits (username, name, occasion) VALUES (%s, %s, %s) RETURNING id",
                (username, name, occasion),
            )
            outfit_id = cur.fetchone()[0]
            _write_items(cur, outfit_id, items)
            awards = progress.award(cur, username, 'outfit_saved')
            outfit = load_outfits(cur, username, [outfit_id])[0]
        conn.commit()
        return jsonify({'outfit': outfit, 'awards': awards}), 201
    except BadRequest as error:
        conn.rollback()
        return jsonify({'error': str(error)}), 400
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Creating an outfit failed")
        return jsonify({'error': 'Could not save the outfit. Please try again.'}), 500
    finally:
        if conn:
            conn.close()


@outfits_bp.route('/outfits/<int:outfit_id>', methods=['PATCH'])
@require_auth
def update_outfit(outfit_id):
    data = json_object()
    if data is None:
        return jsonify({'error': 'Missing JSON body'}), 400
    username = get_current_user().username
    try:
        changes = {}
        if 'name' in data:
            changes['name'] = _clean_name(data['name'])
        if 'occasion' in data:
            changes['occasion'] = _clean_occasion(data['occasion'])
        items = _clean_items(data['items']) if 'items' in data else None
    except BadRequest as error:
        return jsonify({'error': str(error)}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            if not _owned(cur, username, outfit_id):
                return _not_found()
            if items is not None:
                _check_pieces_owned(cur, username, items)
                _write_items(cur, outfit_id, items)
            if changes:
                assignments = ', '.join(f'{column} = %s' for column in changes)
                cur.execute(
                    f"UPDATE outfits SET {assignments}, updated_at = now() WHERE id = %s AND username = %s",
                    (*changes.values(), outfit_id, username),
                )
            outfit = load_outfits(cur, username, [outfit_id])[0]
        conn.commit()
        return jsonify({'outfit': outfit}), 200
    except BadRequest as error:
        conn.rollback()
        return jsonify({'error': str(error)}), 400
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Updating an outfit failed")
        return jsonify({'error': 'Could not update the outfit. Please try again.'}), 500
    finally:
        if conn:
            conn.close()


@outfits_bp.route('/outfits/<int:outfit_id>', methods=['DELETE'])
@require_auth
def delete_outfit(outfit_id):
    username = get_current_user().username
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM outfits WHERE id = %s AND username = %s", (outfit_id, username))
            deleted = cur.rowcount
        conn.commit()
        if not deleted:
            return _not_found()
        return jsonify({'deleted': outfit_id}), 200
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Deleting an outfit failed")
        return jsonify({'error': 'Could not delete the outfit. Please try again.'}), 500
    finally:
        if conn:
            conn.close()


@outfits_bp.route('/outfits/<int:outfit_id>/wear', methods=['POST'])
@require_auth
def wear_outfit(outfit_id):
    """Log that the outfit is worn today (the user's date). Once per day."""
    username = get_current_user().username
    today = progress.today()
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            if not _owned(cur, username, outfit_id):
                return _not_found()
            cur.execute(
                """INSERT INTO outfit_wears (outfit_id, worn_on) VALUES (%s, %s)
                   ON CONFLICT DO NOTHING RETURNING worn_on""",
                (outfit_id, today),
            )
            new = cur.fetchone() is not None
            awards = progress.award(cur, username, 'outfit_worn') if new else []
            outfit = load_outfits(cur, username, [outfit_id])[0]
        conn.commit()
        return jsonify({'outfit': outfit, 'worn_on': today.isoformat(),
                        'already_logged': not new, 'awards': awards}), 200
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Logging a wear failed")
        return jsonify({'error': 'Could not log that. Please try again.'}), 500
    finally:
        if conn:
            conn.close()


# --- Outfit of the Day ----------------------------------------------------------------
MAX_SHUFFLES = 3


def _wardrobe(cur, username):
    cur.execute(
        """SELECT id, image_path, position, style, color, favorite, gemini_metadata
           FROM uploads WHERE username = %s ORDER BY id""",
        (username,),
    )
    return [
        {'id': row[0], 'image_url': row[1], 'position': row[2], 'style': row[3],
         'color': row[4], 'favorite': bool(row[5]),
         'meta': row[6] if isinstance(row[6], dict) else {}}
        for row in cur.fetchall()
    ]


def _clean_weather(data):
    temp = data.get('temp_c')
    if temp is not None:
        if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not -60 <= temp <= 60:
            raise BadRequest('temp_c must be a number between -60 and 60')
        temp = round(float(temp), 1)
    condition = data.get('condition')
    if condition is not None and condition not in daily_outfit.CONDITIONS:
        raise BadRequest('condition is not supported')
    return temp, condition


def _daily_response(row, pieces_by_id, wardrobe, profile):
    """The stored pick, with its pieces as they are now."""
    items = [
        {'slot': item['slot'], 'upload_id': item['id'],
         **{k: pieces_by_id[item['id']][k] for k in ('image_url', 'position', 'style', 'color')}}
        for item in row['items'] if item['id'] in pieces_by_id
    ]
    dna = (profile or {}).get('style_dna') or {}
    return {
        'ready': True,
        'day': row['day'].isoformat(),
        'items': items,
        'weather': row['weather'],
        'note': row['note'],
        'shuffles_left': max(0, MAX_SHUFFLES - row['shuffles']),
        'worn': row['worn'],
        'wardrobe_count': len(wardrobe),
        'style': {'archetype': dna['archetype'], 'emoji': dna['emoji']} if dna.get('archetype') else None,
    }


def _stored_daily(cur, username, day, lock=False):
    cur.execute(
        f"""SELECT items, weather, note, shuffles, worn_at FROM daily_outfits
            WHERE username = %s AND day = %s{' FOR UPDATE' if lock else ''}""",
        (username, day),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {'day': day, 'items': row[0], 'weather': row[1], 'note': row[2],
            'shuffles': row[3], 'worn': row[4] is not None}


@outfits_bp.route('/outfits/daily', methods=['POST'])
@require_auth
def daily():
    """Today's outfit. {temp_c, condition} describe the weather (both optional);
    {shuffle: true} re-rolls it, up to MAX_SHUFFLES times a day."""
    data = json_object()
    if data is None:
        return jsonify({'error': 'Missing JSON body'}), 400
    try:
        temp_c, condition = _clean_weather(data)
    except BadRequest as error:
        return jsonify({'error': str(error)}), 400
    shuffle = data.get('shuffle') is True
    username = get_current_user().username
    day = progress.today()

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            wardrobe = _wardrobe(cur, username)
            pieces_by_id = {piece['id']: piece for piece in wardrobe}
            profile = load_taste_profile(cur, username)
            ready, missing = daily_outfit.readiness(wardrobe)
            if not ready:
                return jsonify({'ready': False, 'items': [], 'missing': missing,
                                'wardrobe_count': len(wardrobe), 'needed': daily_outfit.MIN_PIECES}), 200

            stored = _stored_daily(cur, username, day, lock=True)
            intact = stored and stored['items'] and all(item['id'] in pieces_by_id for item in stored['items'])
            # Live weather that arrives after a pick made without it updates the
            # pick for free (unless it was already worn).
            weather_arrived = (stored is not None and temp_c is not None and not stored['worn']
                               and stored['weather'].get('temp_c') is None)
            if stored and not shuffle and intact and not weather_arrived:
                return jsonify(_daily_response(stored, pieces_by_id, wardrobe, profile)), 200

            shuffles = stored['shuffles'] if stored else 0
            if shuffle and stored:
                if stored['worn']:
                    return jsonify({'error': "You've already worn today's pick."}), 400
                if shuffles >= MAX_SHUFFLES:
                    return jsonify({'error': 'No shuffles left today. Come back tomorrow!',
                                    'shuffles_left': 0}), 400
                shuffles += 1

            answers = (profile or {}).get('answers') or {}
            if temp_c is None and stored and not shuffle:
                # Keep the weather we had when only the pieces changed.
                temp_c = stored['weather'].get('temp_c')
                condition = stored['weather'].get('condition')
            band = daily_outfit.band_for(temp_c, answers.get('climate'))
            avoid = [item['id'] for item in stored['items']] if (stored and shuffle) else []
            items = daily_outfit.pick_outfit(
                wardrobe, band, seed=f"{username}:{day.isoformat()}:{shuffles}",
                keywords=taste_keywords(profile), avoid_ids=avoid,
            )
            dna = (profile or {}).get('style_dna') or {}
            note = daily_outfit.make_note(band, temp_c, condition, dna.get('archetype'))
            weather = {'temp_c': temp_c, 'condition': condition, 'band': band}
            cur.execute(
                """INSERT INTO daily_outfits (username, day, items, weather, note, shuffles)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (username, day) DO UPDATE
                   SET items = EXCLUDED.items, weather = EXCLUDED.weather, note = EXCLUDED.note,
                       shuffles = EXCLUDED.shuffles""",
                (username, day, Jsonb(items), Jsonb(weather), note, shuffles),
            )
            row = {'day': day, 'items': items, 'weather': weather, 'note': note,
                   'shuffles': shuffles, 'worn': bool(stored and stored['worn'])}
        conn.commit()
        return jsonify(_daily_response(row, pieces_by_id, wardrobe, profile)), 200
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Building the daily outfit failed")
        return jsonify({'error': "Could not build today's outfit."}), 500
    finally:
        if conn:
            conn.close()


@outfits_bp.route('/outfits/daily/wear', methods=['POST'])
@require_auth
def wear_daily():
    """Mark today's pick as worn (once a day)."""
    username = get_current_user().username
    day = progress.today()
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE daily_outfits SET worn_at = now()
                   WHERE username = %s AND day = %s AND worn_at IS NULL RETURNING 1""",
                (username, day),
            )
            if cur.fetchone():
                awards = progress.award(cur, username, 'outfit_worn')
            else:
                if not _stored_daily(cur, username, day):
                    return jsonify({'error': "There's no outfit picked for today yet."}), 404
                awards = []
        conn.commit()
        return jsonify({'worn': True, 'awards': awards}), 200
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Logging the daily outfit failed")
        return jsonify({'error': 'Could not log that. Please try again.'}), 500
    finally:
        if conn:
            conn.close()
