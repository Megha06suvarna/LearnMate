import json
import time
from typing import Any

try:
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None

from backend.config import (
    AI_PROVIDER,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    GEMINI_API_KEY,
    GEMINI_MODEL,
)


class AIServiceError(RuntimeError):
    status_code = 502


class AIConfigurationError(AIServiceError):
    status_code = 503


class AIRateLimitError(AIServiceError):
    status_code = 429


class AIUnavailableError(AIServiceError):
    status_code = 503


GEMINI_UNAVAILABLE_RETRIES = 1
GEMINI_UNAVAILABLE_RETRY_DELAY_SECONDS = 1


def generate_json(instructions: str, payload: dict[str, Any]) -> dict[str, Any]:
    provider = AI_PROVIDER or "openai"
    if provider == "gemini":
        return _generate_gemini(instructions, payload)
    return _generate_openai(instructions, payload)


def _generate_openai(instructions, payload):
    if not OPENAI_API_KEY:
        raise AIConfigurationError("AI is not configured. Add OPENAI_API_KEY to the backend .env file.")
    client_factory = globals().get("OpenAI")
    if client_factory is None:
        try:
            from openai import OpenAI as _OpenAI
            client_factory = _OpenAI
        except Exception:
            raise AIConfigurationError("OpenAI SDK is not installed.")
    client = client_factory(api_key=OPENAI_API_KEY, timeout=60, max_retries=1)
    try:
        response = client.responses.create(
            model=OPENAI_MODEL,
            instructions=instructions,
            input=f"Return a json object for this request:\n{json.dumps(payload, ensure_ascii=False)}",
            store=False,
            max_output_tokens=4000,
            text={"format": {"type": "json_object"}},
        )
    except Exception as error:
        raise AIServiceError(str(error)) from error
    try:
        result = json.loads(response.output_text)
    except (json.JSONDecodeError, TypeError) as error:
        raise AIServiceError("OpenAI returned an unreadable response.") from error
    if not isinstance(result, dict):
        raise AIServiceError("OpenAI returned an unexpected response shape.")
    return result


def _generate_gemini_response(contents: Any, response_mime_type: str) -> Any:
    if not GEMINI_API_KEY:
        raise AIConfigurationError("AI is not configured. Add GEMINI_API_KEY to the backend .env file.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as error:
        raise AIConfigurationError("Gemini SDK is not installed.") from error
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        return _generate_gemini_content_with_retry(
            client,
            model=GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(response_mime_type=response_mime_type),
        )
    except Exception as error:
        if isinstance(error, AIServiceError):
            raise
        msg = str(error)
        if "429" in msg or "quota" in msg.lower() or "rate" in msg.lower():
            raise AIRateLimitError("Gemini quota or rate limit reached.") from error
        if "401" in msg or "403" in msg or "api key" in msg.lower() or "unauthorized" in msg.lower():
            raise AIServiceError("Gemini rejected the configured API key.") from error
        if "404" in msg or "not found" in msg.lower() or "unsupported" in msg.lower():
            raise AIServiceError(f"Gemini model '{GEMINI_MODEL}' is unavailable or unsupported.") from error
        raise AIUnavailableError(f"Could not reach Gemini: {msg}") from error


def _generate_gemini(instructions, payload):
    response = _generate_gemini_response(
        f"{instructions}\n\nReturn a JSON object for this request:\n{json.dumps(payload, ensure_ascii=False)}",
        "application/json",
    )
    text = getattr(response, "text", None)
    if not text:
        raise AIServiceError("Gemini returned an empty response.")
    try:
        result = json.loads(text)
    except (json.JSONDecodeError, TypeError) as error:
        raise AIServiceError("Gemini returned an unreadable response.") from error
    if not isinstance(result, dict):
        raise AIServiceError("Gemini returned an unexpected response shape.")
    return result


def extract_material_text(content: bytes, media_type: str) -> str:
    if AI_PROVIDER != "gemini":
        raise AIConfigurationError(
            "Image and scanned-PDF extraction requires AI_PROVIDER=gemini. "
            "Your uploaded file was not processed."
        )
    try:
        from google.genai import types
    except ImportError as error:
        raise AIConfigurationError(
            "Gemini material extraction requires the google-genai package."
        ) from error

    prompt = (
        "Extract the readable educational text from the attached study resource. "
        "Preserve headings, equations, lists, and meaningful reading order. "
        "Do not answer questions or add facts that are not present. "
        "Return JSON with one string field named extracted_text. "
        "If no readable text is present, return an empty string."
    )
    response = _generate_gemini_response(
        [
            prompt,
            types.Part.from_bytes(data=content, mime_type=media_type),
        ],
        "application/json",
    )
    text = getattr(response, "text", None)
    if not text:
        raise AIServiceError(
            "Gemini returned an empty extraction response. The file was not saved."
        )
    try:
        result = json.loads(text)
    except (json.JSONDecodeError, TypeError) as error:
        raise AIServiceError(
            "Gemini could not return readable extracted text. The file was not saved."
        ) from error
    extracted_text = result.get("extracted_text") if isinstance(result, dict) else None
    if not isinstance(extracted_text, str):
        raise AIServiceError(
            "Gemini returned an invalid extraction result. The file was not saved."
        )
    return extracted_text.strip()[:500_000]


def _is_gemini_temporarily_unavailable(error: Exception) -> bool:
    code = getattr(error, "code", None)
    status = getattr(error, "status", None)
    message = str(error).lower()
    return (
        code == 503
        or status == "UNAVAILABLE"
        or ("503" in message and "unavailable" in message)
    )


def _generate_gemini_content_with_retry(
    client: Any,
    *,
    model: str,
    contents: Any,
    config: Any,
) -> Any:
    for attempt in range(GEMINI_UNAVAILABLE_RETRIES + 1):
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except Exception as error:
            if not _is_gemini_temporarily_unavailable(error):
                raise
            if attempt < GEMINI_UNAVAILABLE_RETRIES:
                time.sleep(GEMINI_UNAVAILABLE_RETRY_DELAY_SECONDS)
                continue
            raise AIUnavailableError(
                "Gemini is temporarily busy (503 UNAVAILABLE). LearnMate retried once; "
                "please wait a minute and try again. Your saved material and learning data are unchanged."
            ) from error
