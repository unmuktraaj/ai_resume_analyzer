import json
import logging
import time

from django.conf import settings
from google import genai
from google.genai import errors, types

logger = logging.getLogger(__name__)

RETRYABLE_CODES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


class AIError(Exception):
    """Raised when the AI service is unavailable or returns unusable output."""


def _client():
    if not settings.GEMINI_API_KEY or not settings.GEMINI_MODEL:
        raise AIError("AI is not configured. Set GEMINI_API_KEY and GEMINI_MODEL in .env.")
    return genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=settings.AI_TIMEOUT_SECONDS * 1000),
    )


def _generate(prompt, config):
    client = _client()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL, contents=prompt, config=config
            )
        except errors.APIError as exc:
            if exc.code in RETRYABLE_CODES and attempt < MAX_ATTEMPTS:
                time.sleep(2 ** attempt)
                continue
            logger.exception("Gemini request failed")
            raise AIError(f"The AI service returned an error (code {exc.code}).") from exc
        except Exception as exc:
            logger.exception("Unexpected AI failure")
            raise AIError("The AI request failed. Please try again.") from exc

        text = (response.text or "").strip()
        if not text:
            raise AIError("The AI returned an empty answer.")
        return text


def generate_text(prompt: str, system: str = "") -> str:
    config = types.GenerateContentConfig(
        system_instruction=system or None, temperature=0.4
    )
    return _generate(prompt, config)


def generate_json(prompt: str, system: str = "", schema=None) -> dict:
    config = types.GenerateContentConfig(
        system_instruction=system or None,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=schema,
    )
    text = _generate(prompt, config)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.error("AI returned invalid JSON: %s", text[:200])
        raise AIError("The AI returned an unreadable answer. Please try again.") from exc