from config import LLM_PROVIDER, MAX_RETRIES, PROPOSAL_TEMPERATURE, MESSAGE_TEMPERATURE
from llm_client import call_gemini, call_openai
from prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from utils import detect_currency, validate_json


PRICING_GUIDE = {
    ("ZAR", "Landing Page"): (6000, 12000),
    ("ZAR", "Small Business Website"): (15000, 30000),
    ("ZAR", "Business Website + Booking / E-commerce"): (30000, 60000),
    ("ZAR", "Custom Web App / Dashboard / SaaS MVP"): (50000, 150000),
    ("ZAR", "AI Chatbot"): (15000, 35000),
    ("ZAR", "AI Agent"): (35000, 80000),
    ("GHS", "Landing Page"): (4500, 9000),
    ("GHS", "Small Business Website"): (10000, 22000),
    ("GHS", "Business Website + Booking / E-commerce"): (22000, 45000),
    ("GHS", "Custom Web App / SaaS MVP"): (40000, 110000),
    ("GHS", "AI Chatbot"): (12000, 28000),
    ("GHS", "AI Agent"): (28000, 65000),
    ("USD", "Landing Page"): (500, 1000),
    ("USD", "Small Business Website"): (1200, 2500),
    ("USD", "Business Website + Booking / E-commerce"): (2500, 5000),
    ("USD", "Custom Web App / SaaS MVP"): (4500, 12000),
    ("USD", "AI Chatbot"): (1200, 2800),
    ("USD", "AI Agent"): (2800, 6500),
}


def _llm(system_prompt: str, user_prompt: str, temperature: float) -> str:
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            if LLM_PROVIDER == "gemini":
                return call_gemini(system_prompt, user_prompt, temperature=temperature)
            if LLM_PROVIDER == "openai":
                return call_openai(system_prompt, user_prompt, temperature=temperature)
            raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                import time
                time.sleep(1 * (attempt + 1))
    raise RuntimeError(f"LLM call failed after {MAX_RETRIES} retries: {last_error}")


def _price_in_range(currency: str, project_type: str, price_min: int, price_max: int) -> bool:
    key = (currency, project_type)
    if key not in PRICING_GUIDE:
        return True
    lo, hi = PRICING_GUIDE[key]
    return lo <= price_min and price_max <= hi


def _friendly_message(structured: dict) -> str:
    user_prompt = (
        "Here is a structured proposal JSON:\n"
        + json_dumps(structured)
        + "\n\nRewrite only the proposal_message field to be warm, friendly and WhatsApp-ready. "
        "Return valid JSON with the SAME structure but an improved proposal_message."
    )
    import json

    raw = _llm(SYSTEM_PROMPT, user_prompt, temperature=MESSAGE_TEMPERATURE)
    try:
        data = validate_json(raw)
        return data.get("proposal_message", structured.get("proposal_message", ""))
    except Exception:
        return structured.get("proposal_message", "")


def json_dumps(data: dict) -> str:
    import json

    return json.dumps(data, indent=2, ensure_ascii=False)


def build_proposal(brief: str, location: str = "") -> dict:
    currency = detect_currency(location + " " + brief)
    user_prompt = USER_PROMPT_TEMPLATE.format(brief=brief, client_name="", location=location)

    # Call 1: structured proposal at low temperature (accurate)
    raw = _llm(SYSTEM_PROMPT, user_prompt, temperature=PROPOSAL_TEMPERATURE)
    try:
        data = validate_json(raw)
    except Exception as e:
        print("Raw LLM output:", raw)
        raise RuntimeError(f"Invalid JSON from LLM: {e}")

    data["currency"] = currency
    data["detected_location"] = (
        "South Africa" if currency == "ZAR" else "Ghana" if currency == "GHS" else "International"
    )

    # Price validation against pricing guide -> PRICE_WARNING + 1 retry
    project_type = data.get("project_type", "")
    price_min = data.get("price_min", 0)
    price_max = data.get("price_max", 0)
    if not _price_in_range(currency, project_type, price_min, price_max):
        data["_price_warning"] = "PRICE_WARNING"
        raw = _llm(SYSTEM_PROMPT, user_prompt, temperature=PROPOSAL_TEMPERATURE)
        try:
            data = validate_json(raw)
            data["currency"] = currency
            data["detected_location"] = (
                "South Africa" if currency == "ZAR" else "Ghana" if currency == "GHS" else "International"
            )
        except Exception as e:
            print("Raw LLM output:", raw)
            raise RuntimeError(f"Invalid JSON from LLM on retry: {e}")

    # Call 2: friendly proposal_message at higher temperature
    friendly = _friendly_message(data)
    data["proposal_message"] = friendly

    data.pop("_price_warning", None)
    return data
