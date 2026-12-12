"""Per-IP limits for the sign-in endpoints, to slow down password guessing.

Each counted event is one row in auth_attempts, keyed by "<bucket>:<ip>".
Login counts only failed attempts; signup counts every account created.
Like rate_limit.py, the count lives in Postgres so every worker sees it.
"""
import logging
import math

from flask import current_app, jsonify, request

from database import get_connection

logger = logging.getLogger(__name__)

# bucket -> config key holding the limit
BUCKETS = {
    "login_failure": "LOGIN_FAILURE_LIMIT",
    "signup": "SIGNUP_LIMIT",
    "oauth_exchange_failure": "LOGIN_FAILURE_LIMIT",
}


def _key(bucket):
    return f"{bucket}:{request.remote_addr or 'unknown'}"


def _window_minutes():
    return int(current_app.config["AUTH_RATE_WINDOW_MINUTES"])


def blocked(bucket):
    """A 429 response if this client has used up `bucket`, otherwise None.

    Fails open (returns None) if the database cannot be reached, so an outage
    of the limiter never locks everyone out; the route's own query will fail anyway.
    """
    limit = int(current_app.config[BUCKETS[bucket]])
    window = _window_minutes()
    try:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                """SELECT count(*),
                          EXTRACT(EPOCH FROM (min(created_at) + make_interval(mins => %s) - now()))
                   FROM auth_attempts
                   WHERE key = %s AND created_at > now() - make_interval(mins => %s)""",
                (window, _key(bucket), window),
            )
            used, seconds_left = cur.fetchone()
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.exception("Auth throttle check failed")
        return None

    if used < limit:
        return None
    retry_after = max(1, math.ceil(float(seconds_left or 60)))
    minutes = max(1, math.ceil(retry_after / 60))
    response = jsonify({
        "error": "Too many attempts. Please wait "
                 f"{minutes} minute{'s' if minutes != 1 else ''} and try again.",
        "retry_after_seconds": retry_after,
    })
    response.status_code = 429
    response.headers["Retry-After"] = str(retry_after)
    return response


def record(bucket):
    """Count one event for this client, and prune rows that left the window."""
    window = _window_minutes()
    try:
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM auth_attempts WHERE key = %s AND created_at <= now() - make_interval(mins => %s)",
                (_key(bucket), window),
            )
            conn.execute("INSERT INTO auth_attempts (key) VALUES (%s)", (_key(bucket),))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.exception("Could not record auth attempt")
