import csv
import logging
import os
from datetime import datetime
from config import (
    LLM_PROVIDER,
    TEMPERATURE_PROPOSAL,
    USD_TO_ZAR,
    GEMINI_INPUT_PRICE_PER_MILLION,
    GEMINI_OUTPUT_PRICE_PER_MILLION,
    OPENAI_INPUT_PRICE_PER_MILLION,
    OPENAI_OUTPUT_PRICE_PER_MILLION,
)
from llm_client import call_llm, LLM_MOCK, mock_proposal, detect_country, _extract_budget
from prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from utils import detect_currency, validate_json
from models import ProposalResponse


class ProposalError(Exception):
    """Raised when proposal generation fails cleanly — API turns this into an HTTP error."""


logger = logging.getLogger(__name__)


# --- Token counting (estimate: len(text)//4, no tokenizer) ---
_TOKEN_USAGE = {"prompt": 0, "response": 0}
LAST_USAGE = {"prompt_tokens": 0, "response_tokens": 0, "cost_usd": 0.0, "cost_zar": 0.0}


def _estimate_tokens(text: str) -> int:
    return len(text or "") // 4


def _record_usage(system_prompt: str, user_prompt: str, completion: str) -> None:
    _TOKEN_USAGE["prompt"] += _estimate_tokens((system_prompt or "") + (user_prompt or ""))
    _TOKEN_USAGE["response"] += _estimate_tokens(completion or "")


def _calculate_cost(prompt_tokens: int, response_tokens: int) -> tuple[float, float]:
    if LLM_PROVIDER == "openai":
        input_price = OPENAI_INPUT_PRICE_PER_MILLION
        output_price = OPENAI_OUTPUT_PRICE_PER_MILLION
    else:
        input_price = GEMINI_INPUT_PRICE_PER_MILLION
        output_price = GEMINI_OUTPUT_PRICE_PER_MILLION
    cost_usd = prompt_tokens / 1_000_000 * input_price + response_tokens / 1_000_000 * output_price
    return cost_usd, cost_usd * USD_TO_ZAR


def _log_cost(brief: str, prompt_tokens: int, response_tokens: int, cost_usd: float, cost_zar: float) -> None:
    path = "cost_log.csv"
    try:
        is_new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if is_new:
                writer.writerow(["date", "brief", "prompt_tokens", "response_tokens", "cost_usd", "cost_zar"])
            writer.writerow([
                datetime.now().isoformat(timespec="seconds"),
                brief,
                prompt_tokens,
                response_tokens,
                round(cost_usd, 6),
                round(cost_zar, 4),
            ])
    except Exception as e:
        print(f"Warning: could not write cost log: {e}")


def get_cost_summary() -> dict:
    """Read cost_log.csv and return summary. Safe against missing/corrupt file."""
    path = "cost_log.csv"
    total_proposals = 0
    total_cost_zar = 0.0
    if not os.path.exists(path):
        return {"total_proposals": 0, "total_cost_zar": 0.0, "avg_cost_zar": 0.0}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
        if not lines:
            return {"total_proposals": 0, "total_cost_zar": 0.0, "avg_cost_zar": 0.0}
        # Parse header
        import io
        header = lines[0].strip().split(',')
        for line in lines[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split(',')
            if len(parts) != len(header):
                continue
            row = dict(zip(header, parts))
            try:
                cost_zar = float(row.get("cost_zar", "0"))
                total_cost_zar += cost_zar
                total_proposals += 1
            except (ValueError, KeyError):
                continue
    except Exception:
        return {"total_proposals": 0, "total_cost_zar": 0.0, "avg_cost_zar": 0.0}
    avg_cost_zar = total_cost_zar / total_proposals if total_proposals else 0.0
    return {"total_proposals": total_proposals, "total_cost_zar": round(total_cost_zar, 4), "avg_cost_zar": round(avg_cost_zar, 4)}


def _load_pricing_guide() -> str:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pricing_guide.md")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


PRICING_GUIDE_TEXT = _load_pricing_guide()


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
    result = call_llm(system_prompt, user_prompt, temperature=temperature)
    _record_usage(system_prompt, user_prompt, result)
    return result


def _price_in_range(currency: str, project_type: str, price_min: int, price_max: int) -> bool:
    key = (currency, project_type)
    if key not in PRICING_GUIDE:
        return True
    lo, hi = PRICING_GUIDE[key]
    return lo <= price_min and price_max <= hi


def _format_budget(amount: int, currency: str) -> str:
    if currency == "ZAR":
        return f"R{amount:,}"
    if currency == "GHS":
        return f"GHS {amount:,}"
    return f"${amount:,}"


def _enforce_budget(data: dict, budget: int | None, currency: str) -> dict:
    """Force price_min/price_max/estimated_price_range and line items to equal
    the brief's budget so total == budget == sum(items). No-op if no budget."""
    if budget is None or budget <= 0:
        return data
    data["price_min"] = budget
    data["price_max"] = budget
    data["estimated_price_range"] = _format_budget(budget, currency)
    items = data.get("line_items") or []
    n = len(items)
    if n:
        base = budget // n
        remainder = budget % n
        for i, item in enumerate(items):
            amt = base + (remainder if i == n - 1 else 0)
            item["price_min"] = amt
            item["price_max"] = amt
    return data


def _fallback_message(data: dict) -> str:
    """Build a WhatsApp message from structured data without a second LLM call."""
    price = data.get("estimated_price_range") or "a custom quote"
    timeline = data.get("timeline_weeks") or "a few weeks"
    return (
        f"Hi! Thanks for reaching out to Kakra Labs. Based on your brief, we can help "
        f"with {data.get('project_type', 'a website')} for {price} in about {timeline} "
        f"(50% upfront, 50% on launch). Want me to send the full proposal in 24h?"
    )


def _generate_real(user_prompt: str, currency: str) -> dict:
    """Run the real LLM. Raises on any failure (caller falls back to mock)."""
    raw = _llm(SYSTEM_PROMPT, user_prompt, temperature=TEMPERATURE_PROPOSAL)
    data = validate_json(raw)
    data["currency"] = currency
    if not data.get("detected_location"):
        data["detected_location"] = (
            "South Africa" if currency == "ZAR" else "Ghana" if currency == "GHS" else "International"
        )

    project_type = data.get("project_type", "")
    price_min = data.get("price_min", 0)
    price_max = data.get("price_max", 0)
    is_custom_quote = (
        data.get("estimated_price_range") == "Custom quote - contact us"
        or (price_min == 0 and price_max == 0)
    )
    if not is_custom_quote and not _price_in_range(currency, project_type, price_min, price_max):
        raw = _llm(SYSTEM_PROMPT, user_prompt, temperature=TEMPERATURE_PROPOSAL)
        data = validate_json(raw)
        data["currency"] = currency
        if not data.get("detected_location"):
            data["detected_location"] = (
                "South Africa" if currency == "ZAR" else "Ghana" if currency == "GHS" else "International"
            )
    return data


def build_proposal(brief: str, location: str = "", client_name: str = "") -> ProposalResponse:
    _TOKEN_USAGE["prompt"] = 0
    _TOKEN_USAGE["response"] = 0
    currency = detect_currency(location + " " + brief)
    # Lock currency to the detected country so ZA briefs (Pretoria/Soweto/Cape Town)
    # always render ZAR, never USD, unless the brief explicitly indicates otherwise.
    country = detect_country(location + " " + brief)
    if country == "South Africa":
        currency = "ZAR"
    elif country == "Ghana":
        currency = "GHS"
    if LLM_MOCK:
        logger.info("LLM success provider=mock (LLM_MOCK=1, built from brief, no API call)")
        data = mock_proposal(brief, location, client_name, currency=currency)
        data["currency"] = currency
        data["proposal_message"] = data.get("proposal_message") or _fallback_message(data)
    else:
        user_prompt = USER_PROMPT_TEMPLATE.format(
            brief=brief, client_name=client_name, location=location
        )
        rag_context = (
            "PRICING GUIDE (use ONLY these prices, do NOT invent prices):\n"
            f"{PRICING_GUIDE_TEXT}\n\n"
            "If the brief asks for something NOT in the guide, set estimated_price_range to "
            "'Custom quote - contact us' and price_min/max to 0, do NOT guess a price.\n\n"
        )
        user_prompt = rag_context + user_prompt

        try:
            data = _generate_real(user_prompt, currency)
            items = data.get("line_items") or []
            if len(items) < 3:
                raise ValueError(f"Real LLM returned {len(items)} line_items (need >=3)")
            if location and location.lower() not in str(data.get("detected_location","")).lower():
                data["detected_location"] = f"{location}, {data.get('detected_location','')}".strip(", ")
        except Exception as e:
            logger.warning(f"Real LLM failed, falling back to mock: {e}")
            data = mock_proposal(brief, location, client_name, currency=currency)

        budget = _extract_budget(brief)
        data = _enforce_budget(data, budget, currency)
        data["proposal_message"] = data.get("proposal_message") or _fallback_message(data)

    prompt_tokens = _TOKEN_USAGE["prompt"]
    response_tokens = _TOKEN_USAGE["response"]
    cost_usd, cost_zar = _calculate_cost(prompt_tokens, response_tokens)
    LAST_USAGE.update({
        "prompt_tokens": prompt_tokens,
        "response_tokens": response_tokens,
        "cost_usd": cost_usd,
        "cost_zar": cost_zar,
    })
    _log_cost(brief, prompt_tokens, response_tokens, cost_usd, cost_zar)

    return ProposalResponse(**data)
