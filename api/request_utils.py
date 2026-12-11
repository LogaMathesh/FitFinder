"""Helpers for validating request input in route handlers."""
from flask import request


def json_object():
    """The request body if it is a JSON object, otherwise None (the caller answers 400).

    Uses silent=True so a missing or non-JSON body is a 400 from the route,
    not Flask's 415, and never an exception.
    """
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def parse_id(value):
    """A positive integer id from an int or a string of digits, otherwise None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isdigit():
        return int(value) or None
    return None


def text_fields(data, limits):
    """Read optional text fields from a JSON object.

    `limits` maps field name to its maximum length (None for unlimited).
    Missing fields become "", null stays None. Returns (values, error_message).
    """
    values = {}
    for name, max_length in limits.items():
        value = data.get(name, "")
        if value is not None and not isinstance(value, str):
            return None, f"{name} must be a string"
        if max_length is not None and value is not None and len(value) > max_length:
            return None, f"{name} must be at most {max_length} characters"
        values[name] = value
    return values, None


CLOUDINARY_HOST = "res.cloudinary.com"
MAX_URL_LENGTH = 2048


def cloudinary_image_url(value, cloud_name=None):
    """The URL if it is an https Cloudinary image delivery URL, otherwise None.

    Only these URLs are fetched server-side (for Gemini), so the API can never
    be pointed at internal hosts. When cloud_name is set, the URL must also
    belong to that Cloudinary cloud.
    """
    from urllib.parse import urlsplit

    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > MAX_URL_LENGTH:
        return None
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or parts.hostname != CLOUDINARY_HOST:
        return None
    if parts.username or parts.password or port not in (None, 443):
        return None
    segments = parts.path.split("/")
    # /<cloud>/image/upload/<...>
    if len(segments) < 5 or segments[0] != "" or segments[2:4] != ["image", "upload"]:
        return None
    if not segments[1] or (cloud_name and segments[1] != cloud_name):
        return None
    return value
