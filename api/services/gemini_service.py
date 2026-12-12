import os
import json
import logging
import google.generativeai as genai
from PIL import Image
import requests
from io import BytesIO
from dotenv import load_dotenv
from prompts.gemini_prompts import DRESS_ANALYSIS_PROMPT, WARDROBE_MATCHING_PROMPT

load_dotenv()

# Setup basic logging
logger = logging.getLogger(__name__)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

def _get_client():
    if not os.environ.get("GEMINI_API_KEY"):
        raise ValueError("GEMINI_API_KEY is not configured.")
    genai.configure(api_key=os.environ.get("GEMINI_API_KEY"))
    return genai

def _clean_json_response(text: str) -> str:
    """Removes markdown backticks and formatting from LLM response to parse JSON safely."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

def _analyze_image_object(img) -> dict:
    client = _get_client()
    model = genai.GenerativeModel(GEMINI_MODEL)
    response = model.generate_content([DRESS_ANALYSIS_PROMPT, img])

    if not response.text:
        raise ValueError("Empty response from Gemini API.")

    json_str = _clean_json_response(response.text)
    return json.loads(json_str)

class GeminiError(RuntimeError):
    """Gemini could not produce a usable answer. Routes answer 502 (and refund the credit)."""


MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_FETCH_TIMEOUT = 15


def _fetch_image_bytes(image_url: str) -> bytes:
    """Download an already-validated image URL: no redirects, size-capped."""
    with requests.get(image_url, timeout=IMAGE_FETCH_TIMEOUT, allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise GeminiError(f"Image download returned HTTP {response.status_code}")
        declared = response.headers.get("Content-Length")
        if declared and declared.isdigit() and int(declared) > MAX_IMAGE_BYTES:
            raise GeminiError("Image is too large")
        chunks, total = [], 0
        for chunk in response.iter_content(64 * 1024):
            total += len(chunk)
            if total > MAX_IMAGE_BYTES:
                raise GeminiError("Image is too large")
            chunks.append(chunk)
    return b"".join(chunks)


def analyze_dress_image_url(image_url: str) -> dict:
    """Analyze the image at a validated URL with Gemini Vision.

    Raises GeminiError on any failure, so callers never store made-up metadata.
    """
    try:
        data = _fetch_image_bytes(image_url)
        with Image.open(BytesIO(data)) as img:
            metadata = _analyze_image_object(img)
    except GeminiError:
        raise
    except Exception as e:
        logger.error(f"Error in analyze_dress_image_url: {e}")
        raise GeminiError("Image analysis failed") from e
    if not isinstance(metadata, dict):
        raise GeminiError("Image analysis returned an unexpected shape")
    return metadata


def suggest_matching_items(query: str, wardrobe_items: list, taste_text: str = "") -> list:
    """
    Given a user's text query and a list of wardrobe JSON dictionaries,
    ask Gemini to pick the top 3 items matching the query.
    Returns a list of URLs. Raises GeminiError when Gemini fails.
    """
    try:
        _get_client()
        wardrobe_json_str = json.dumps(wardrobe_items, indent=2)
        prompt = WARDROBE_MATCHING_PROMPT.format(
            query=query,
            wardrobe_items=wardrobe_json_str,
            taste=taste_text or "No saved style preferences.",
        )
        model = genai.GenerativeModel(GEMINI_MODEL)
        response = model.generate_content(prompt)
        if not response.text:
            raise GeminiError("Empty response from Gemini")
        urls = json.loads(_clean_json_response(response.text))
    except GeminiError:
        raise
    except Exception as e:
        logger.error(f"Error in suggest_matching_items: {e}")
        raise GeminiError("Wardrobe matching failed") from e
    if not isinstance(urls, list):
        raise GeminiError("Wardrobe matching returned an unexpected shape")
    return [url for url in urls if isinstance(url, str)][:3]
