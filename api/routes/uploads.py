import hashlib
import json
import logging
from flask import Blueprint, current_app, jsonify
import rate_limit
from database import get_connection
from request_utils import cloudinary_image_url, json_object, parse_id
from security import get_current_user, require_auth
from services import progress
from services.gemini_service import GeminiError, analyze_dress_image_url

logger = logging.getLogger(__name__)

uploads_bp = Blueprint('uploads_bp', __name__)


def _close(conn, cur):
    if cur:
        cur.close()
    if conn:
        conn.close()


@uploads_bp.route('/classify', methods=['POST'])
@require_auth
def classify():
    data = json_object()
    if data is None:
        return jsonify({'error': 'Missing JSON body'}), 400

    raw_url = data.get('image_url')
    username = get_current_user().username

    if not isinstance(raw_url, str) or not raw_url.strip():
        return jsonify({'error': 'image_url missing'}), 400
    image_url = cloudinary_image_url(raw_url, current_app.config.get('CLOUDINARY_CLOUD_NAME'))
    if image_url is None:
        return jsonify({'error': 'image_url must be an image uploaded to FitFinder\'s Cloudinary'}), 400

    # MD5 hash of URL to check for duplicate (since we don't have file bytes)
    image_hash = hashlib.md5(image_url.encode('utf-8')).hexdigest()

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT image_path, position, style, color FROM uploads WHERE username = %s AND md5_hash = %s",
            (username, image_hash)
        )
        existing = cur.fetchone()
    except Exception:
        logger.exception("Classify duplicate check failed")
        return jsonify({'error': 'Unable to save this image. Please try again.'}), 500
    finally:
        # Do not hold a database connection while the image is downloaded and analyzed.
        _close(conn, cur)
        conn = cur = None

    if existing:
        return jsonify({
            'position': existing[1], 'style': existing[2], 'color': existing[3],
            'message': 'Duplicate image already uploaded.', 'image_url': existing[0]
        })

    limited, _usage = rate_limit.consume("classify")
    if limited:
        return limited

    try:
        metadata = analyze_dress_image_url(image_url)
    except GeminiError:
        logger.warning("Image analysis failed for an upload")
        return jsonify({'error': 'We could not analyze this image. Please try again.'}), 502

    position = _clean_tag(metadata.get("category"), "upper")
    style = _clean_tag(metadata.get("style"), "casual")
    color = _clean_tag(metadata.get("primary_color"), "black")

    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO uploads (username, image_path, position, style, color, md5_hash, gemini_metadata)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (username, image_url, position, style, color, image_hash, json.dumps(metadata))
        )
        upload_id = cur.fetchone()[0]
        awards = progress.award(cur, username, 'upload')
        conn.commit()
        return jsonify({'id': upload_id, 'position': position, 'style': style, 'color': color,
                        'image_url': image_url, 'awards': awards})
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Classify failed")
        return jsonify({'error': 'Unable to save this image. Please try again.'}), 500
    finally:
        _close(conn, cur)


def _clean_tag(value, default):
    """A short lower-case tag from Gemini output (the columns are VARCHAR(100))."""
    if not isinstance(value, str) or not value.strip():
        return default
    return value.strip().lower()[:100]


@uploads_bp.route('/history', methods=['GET'])
@require_auth
def get_history():
    username = get_current_user().username
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()

        cur.execute(
            """
            SELECT id, image_path, position, style, color,
                   uploaded_at, favorite
            FROM uploads
            WHERE username = %s
            ORDER BY uploaded_at DESC NULLS LAST, id DESC
            """,
            (username,)
        )

        uploads = cur.fetchall()

        results = [{
            'id': u[0],
            'image_url': u[1],
            'position': u[2],
            'style': u[3],
            'color': u[4],
            'uploaded_at': u[5].isoformat() if u[5] else None,
            'favorite': u[6] if u[6] is not None else False
        } for u in uploads]

        return jsonify(results)

    except Exception:
        logger.exception("Loading history failed")
        return jsonify({
            'status': 'error',
            'message': 'Could not load your history. Please try again.'
        }), 500
    finally:
        _close(conn, cur)


@uploads_bp.route('/delete_upload', methods=['POST'])
@require_auth
def delete_upload():
    data = json_object()
    upload_id = parse_id(data.get('upload_id')) if data is not None else None
    if upload_id is None:
        return jsonify({'status': 'error', 'message': 'A valid upload_id is required'}), 400
    username = get_current_user().username

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM uploads WHERE id = %s AND username = %s", (upload_id, username))
        deleted = cur.rowcount
        conn.commit()
        if deleted == 0:
            # Not found and not owned look the same, so ids of other users' uploads are not revealed.
            return jsonify({'status': 'error', 'message': 'Upload not found'}), 404
        return jsonify({'status': 'success'})
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Deleting upload failed")
        return jsonify({'status': 'error', 'message': 'Could not delete the upload. Please try again.'}), 500
    finally:
        _close(conn, cur)


@uploads_bp.route('/get-suggestions', methods=['POST'])
@require_auth
def get_suggestions():
    data = json_object()
    destination = data.get('destination') if data is not None else None
    if not isinstance(destination, str) or not destination.strip() or len(destination) > 100:
        return jsonify({'error': 'destination is required'}), 400
    destination = destination.strip().lower()
    username = get_current_user().username

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        # Match the style tag or any occasion Gemini gave the item, ignoring case.
        cur.execute("""
            SELECT image_path, uploaded_at, style, position FROM (
                SELECT DISTINCT ON (md5_hash) image_path, uploaded_at, style, position, id
                FROM uploads
                WHERE username = %s
                  AND (LOWER(style) = %s
                       OR EXISTS (
                           SELECT 1 FROM jsonb_array_elements_text(
                               CASE WHEN jsonb_typeof(gemini_metadata->'occasion') = 'array'
                                    THEN gemini_metadata->'occasion' ELSE '[]'::jsonb END
                           ) AS occasion
                           WHERE LOWER(occasion) = %s))
                ORDER BY md5_hash, uploaded_at DESC NULLS LAST
            ) matches
            ORDER BY uploaded_at DESC NULLS LAST, id DESC
        """, (username, destination, destination))

        results = cur.fetchall()
    except Exception:
        logger.exception("Loading suggestions failed")
        return jsonify({'error': 'Could not load suggestions. Please try again.'}), 500
    finally:
        _close(conn, cur)

    suggestions = [{
        'image_url': r[0],
        'uploaded_at': r[1].isoformat() if r[1] else None, 'style': r[2], 'position': r[3]
    } for r in results]

    return jsonify({'suggestions': suggestions})


@uploads_bp.route('/toggle_favorite', methods=['POST'])
@require_auth
def toggle_favorite():
    data = json_object()
    upload_id = parse_id(data.get('upload_id')) if data is not None else None
    if upload_id is None:
        return jsonify({'status': 'error', 'message': 'A valid upload_id is required'}), 400
    username = get_current_user().username

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT favorite FROM uploads WHERE id = %s AND username = %s", (upload_id, username))
        result = cur.fetchone()

        if not result:
            return jsonify({'status': 'error', 'message': 'Upload not found'}), 404

        current_favorite = result[0] if result[0] is not None else False
        new_favorite = not current_favorite

        cur.execute("UPDATE uploads SET favorite = %s WHERE id = %s AND username = %s",
                   (new_favorite, upload_id, username))
        conn.commit()

        return jsonify({'status': 'success', 'favorite': new_favorite})
    except Exception:
        if conn:
            conn.rollback()
        logger.exception("Toggling favorite failed")
        return jsonify({'status': 'error', 'message': 'Could not update the favorite. Please try again.'}), 500
    finally:
        _close(conn, cur)
