import os
from dotenv import load_dotenv

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "onefast").lower()
DATABASE_URL = os.getenv("DATABASE_URL", "")

# OneFast (replaces OpenAI + Gemini direct providers)
ONEFAST_API_KEY = os.getenv("ONEFAST_API_KEY", "")
ONEFAST_MODEL = os.getenv("ONEFAST_MODEL", "gemini-2.5-flash")
ONEFAST_BASE_URL = os.getenv("ONEFAST_BASE_URL", "https://api.onefast.ai/v1")

# Legacy (kept for backwards compat, unused by new code)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))
TEMPERATURE_PROPOSAL = float(os.getenv("TEMPERATURE_PROPOSAL", "0.2"))
TEMPERATURE_MESSAGE = float(os.getenv("TEMPERATURE_MESSAGE", "0.7"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
# Both WHATSAPP_TOKEN and WHATSAPP_ACCESS_TOKEN are Meta access-token names.
# NEVER fall back to WHATSAPP_VERIFY_TOKEN (that is a webhook verify secret).
# Pick whichever candidate is a valid EAA token; never silently use a verify token.
_candidates = [t for t in (os.getenv("WHATSAPP_TOKEN"), os.getenv("WHATSAPP_ACCESS_TOKEN")) if t]
WHATSAPP_TOKEN = next((t for t in _candidates if t.startswith("EAA")), _candidates[0] if _candidates else "")
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID", "")

# WhatsApp sending token MUST be a Meta access token (starts with EAA...).
# Accept either WHATSAPP_TOKEN or WHATSAPP_ACCESS_TOKEN (both Meta access tokens).
# NEVER fall back to WHATSAPP_VERIFY_TOKEN (that is a webhook verify secret).
# Validation is lazy: config imports cleanly even if WhatsApp is misconfigured.
# Call validate_whatsapp_token() before sending to fail with a clear error.


def validate_whatsapp_token() -> tuple[bool, str]:
    """Return (ok, error_message). Raises nothing; safe to call at import."""
    if not WHATSAPP_TOKEN:
        return False, "WHATSAPP_TOKEN / WHATSAPP_ACCESS_TOKEN is missing"
    if not WHATSAPP_TOKEN.startswith("EAA"):
        return False, "WHATSAPP_TOKEN / WHATSAPP_ACCESS_TOKEN must be a Meta access token starting with 'EAA'"
    return True, ""

# --- Cost tracking (Week 1) ---
USD_TO_ZAR = float(os.getenv("USD_TO_ZAR", "18.5"))
GEMINI_INPUT_PRICE_PER_MILLION = float(os.getenv("GEMINI_INPUT_PRICE_PER_MILLION", "0.10"))
GEMINI_OUTPUT_PRICE_PER_MILLION = float(os.getenv("GEMINI_OUTPUT_PRICE_PER_MILLION", "0.40"))
OPENAI_INPUT_PRICE_PER_MILLION = float(os.getenv("OPENAI_INPUT_PRICE_PER_MILLION", "0.15"))
OPENAI_OUTPUT_PRICE_PER_MILLION = float(os.getenv("OPENAI_OUTPUT_PRICE_PER_MILLION", "0.60"))
