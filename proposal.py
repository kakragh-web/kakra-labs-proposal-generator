from config import LLM_PROVIDER, MAX_RETRIES
from llm_client import call_gemini, call_openai
from prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from utils import detect_currency, validate_json


def _call_llm_with_retry(user_prompt: str) -> str:
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            if LLM_PROVIDER == "gemini":
                return call_gemini(SYSTEM_PROMPT, user_prompt)
            if LLM_PROVIDER == "openai":
                return call_openai(SYSTEM_PROMPT, user_prompt)
            raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                import time
                time.sleep(1 * (attempt + 1))
    raise RuntimeError(f"LLM proposal generation failed after {MAX_RETRIES} retries: {last_error}")


def build_proposal(brief: str, location: str = "") -> dict:
    currency = detect_currency(location + " " + brief)
    user_prompt = USER_PROMPT_TEMPLATE.format(brief=brief, client_name="", location=location)
    raw = _call_llm_with_retry(user_prompt)
    try:
        data = validate_json(raw)
    except Exception as e:
        print("Raw LLM output:", raw)
        raise RuntimeError(f"Invalid JSON from LLM: {e}")
    data["currency"] = currency
    data["detected_location"] = (
        "South Africa" if currency == "ZAR" else "Ghana" if currency == "GHS" else "International"
    )
    return data
