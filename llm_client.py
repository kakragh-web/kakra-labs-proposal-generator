import logging
import os

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    TEMPERATURE,
)

logger = logging.getLogger(__name__)

LLM_MOCK = os.getenv("LLM_MOCK", "0") == "1"

# Canned proposal used when LLM_MOCK=1 (no API calls, no credits).
_MOCK_RESPONSE = """{
  "client_type": "Restaurant",
  "detected_location": "South Africa",
  "currency": "ZAR",
  "project_type": "Small Business Website",
  "summary": "A mobile-responsive restaurant website with menu, table booking, WhatsApp ordering and a photo gallery for a Johannesburg restaurant.",
  "features_list": ["Digital menu", "Table booking form", "WhatsApp ordering", "Photo gallery", "Mobile-responsive design"],
  "estimated_price_range": "R15,000 - R30,000",
  "price_min": 15000,
  "price_max": 30000,
  "timeline_weeks": "2 weeks",
  "tech_stack": ["Next.js", "Tailwind CSS", "WhatsApp API"],
  "what_is_included": ["Custom responsive design", "Website development", "Menu and booking setup", "WhatsApp integration", "Basic SEO"],
  "what_is_not_included": ["Logo design", "Content writing", "Paid marketing"],
  "next_questions": ["Do you want booking confirmations by SMS or WhatsApp?", "Do you have photos ready for upload?"],
  "proposal_message": "Mock proposal for a 5-page restaurant website with booking, R15,000, 2 weeks."
}"""


# Status codes that are prompt problems: retrying with Gemini would fail too,
# so re-raise immediately instead of burning a fallback call.
_NON_FALLBACK_STATUS_CODES = {400}


def _should_fallback(exc: Exception) -> bool:
    """Return True if this exception should trigger a Gemini fallback.

    Any OpenAI exception falls back except 400 Bad Request (prompt problem:
    Gemini would fail identically). 401/403/404/429/5xx/timeout all fall back.
    """
    status = getattr(exc, "status_code", None)
    if status in _NON_FALLBACK_STATUS_CODES:
        return False
    msg = str(exc).lower()
    if "400" in msg or "bad request" in msg:
        return False
    return True


def call_openai(system_prompt: str, user_prompt: str, temperature: float = TEMPERATURE) -> str:
    """Call OpenAI chat completions with a 20s timeout."""
    from openai import OpenAI

    logger.info("LLM attempt provider=openai model=%s", OPENAI_MODEL)
    client = OpenAI(api_key=OPENAI_API_KEY, timeout=20.0)
    resp = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
    )
    content = resp.choices[0].message.content or ""
    logger.info("LLM success provider=openai model=%s chars=%d", OPENAI_MODEL, len(content))
    return content


def call_gemini(system_prompt: str, user_prompt: str, temperature: float = TEMPERATURE) -> str:
    """Call Gemini via the google.genai SDK (not google.generativeai)."""
    from google import genai

    logger.info("LLM attempt provider=gemini model=%s", GEMINI_MODEL)
    client = genai.Client(api_key=GEMINI_API_KEY)
    resp = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=user_prompt,
        config=genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
        ),
    )
    content = resp.text or ""
    logger.info("LLM success provider=gemini model=%s chars=%d", GEMINI_MODEL, len(content))
    return content


def call_llm(system_prompt: str, user_prompt: str, temperature: float = TEMPERATURE) -> str:
    """Explicit fallback LLM client.

    Primary: OpenAI. Falls back to Gemini on any exception except 400.
    LLM_MOCK=1 returns a canned proposal without calling any provider.
    Raises only when both providers fail; both errors are logged.
    """
    if LLM_MOCK:
        logger.info("LLM success provider=mock (LLM_MOCK=1, no API call)")
        return _MOCK_RESPONSE

    openai_error = None
    try:
        return call_openai(system_prompt, user_prompt, temperature=temperature)
    except Exception as exc:
        openai_error = exc
        logger.error("LLM openai failure reason=%s", exc)
        if not _should_fallback(exc):
            raise

    gemini_error = None
    try:
        return call_gemini(system_prompt, user_prompt, temperature=temperature)
    except Exception as exc:
        gemini_error = exc
        logger.error("LLM gemini failure reason=%s", exc)

    logger.error(
        "LLM both providers failed openai=%s gemini=%s", openai_error, gemini_error
    )
    raise RuntimeError(
        f"LLM both providers failed. openai={openai_error}; gemini={gemini_error}"
    )
