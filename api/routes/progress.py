import logging

from flask import Blueprint, jsonify

from database import get_connection
from security import get_current_user, require_auth
from services import progress

logger = logging.getLogger(__name__)

progress_bp = Blueprint('progress_bp', __name__)


@progress_bp.route('/me/progress', methods=['GET'])
@require_auth
def my_progress():
    """XP, level, streak, this week's active days and badges."""
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            data = progress.get_progress(cur, get_current_user().username)
        return jsonify(data), 200
    except Exception:
        logger.exception("Loading progress failed")
        return jsonify({'error': 'Could not load your progress.'}), 500
    finally:
        if conn:
            conn.close()
