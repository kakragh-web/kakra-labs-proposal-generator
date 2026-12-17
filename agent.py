# Week 3 Day 1 — Follow-up question agent (deterministic guardrail, no LLM call)
# Cheaper, faster, testable. Agent brains come Day 2-5.

import json
import logging
import os
from datetime import date, datetime

logger = logging.getLogger(__name__)

LOCATION_KEYWORDS = [
    "johannesburg", "soweto", "sandton", "cape town", "durban",
    "pretoria", "cape town", "london", "accra", "kumasi", "ghana",
    "south africa", "nigeria", "lagos", "nairobi", "kenya", "uganda",
    "cairo", "egypt", "casablanca", "morocco", "cape town", "gauteng",
]


SERVICE_KEYWORDS = [
    "website", "web", "site", "landing page",
    "booking", "reservation", "calendar",
    "chatbot", "chat", "bot", "faq",
    "e-commerce", "ecommerce", "store", "shop", "products",
    "menu", "restaurant", "food",
    "app", "web app", "saas",
]


QUESTION_MISSING_LOCATION = (
    "Love it — which city are you based in? That helps me price in the right currency."
)
QUESTION_MISSING_SERVICE = (
    "Got it — what do you need most: a website, online booking, or a chatbot?"
)


def _load_pricing_guide_text() -> str:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pricing_guide.md")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


PRICING_GUIDE_TEXT = _load_pricing_guide_text()


def _location_to_currency(location: str) -> str | None:
    t = (location or "").lower()
    zar_kws = ["johannesburg", "soweto", "sandton", "cape town", "durban", "pretoria", "south africa"]
    ghs_kws = ["accra", "kumasi", "ghana"]
    usd_kws = ["london", "international", "new york", "usa", "united kingdom", "uk"]
    if any(k in t for k in ghs_kws):
        return "GHS"
    if any(k in t for k in zar_kws):
        return "ZAR"
    if any(k in t for k in usd_kws):
        return "USD"
    return None


def _parse_pricing_tables(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or all(c == "" or set(c) == set("-") for c in cells):
            continue
        rows.append(cells)
    return rows


_PRICING_TABLES = _parse_pricing_tables(PRICING_GUIDE_TEXT)


def _currency_col_index(currency: str) -> int:
    return {"ZAR": 1, "GHS": 2, "USD": 3}[currency]


def _service_matches(service: str, service_name: str) -> bool:
    service_words = [w for w in service.lower().split() if len(w) > 2]
    service_name_l = service_name.lower()
    return any(w in service_name_l for w in service_words)


def get_pricing(location: str, service: str) -> dict:
    """
    Look up pricing from pricing_guide.md.
    Returns: {location, service, currency, price_range, found: bool}
    Never invents a price — found=False if location or service not recognized.
    """
    currency = _location_to_currency(location)
    if currency is None:
        return {
            "location": location,
            "service": service,
            "currency": None,
            "price_range": None,
            "found": False,
        }

    col = _currency_col_index(currency)
    for cells in _PRICING_TABLES:
        if len(cells) < 4:
            continue
        service_name = cells[0]
        if _service_matches(service, service_name):
            price_range = cells[col].replace("**", "").strip()
            return {
                "location": location,
                "service": service,
                "currency": currency,
                "price_range": price_range,
                "found": True,
            }

    return {
        "location": location,
        "service": service,
        "currency": currency,
        "price_range": None,
        "found": False,
    }


def _has_location(text: str) -> bool:
    t = text.lower()
    return any(kw in t for kw in LOCATION_KEYWORDS)


def _has_service(text: str) -> bool:
    t = text.lower()
    return any(kw in t for kw in SERVICE_KEYWORDS)


def check_brief(brief: str) -> dict:
    """
    Deterministic brief completeness check.
    Returns: {complete: bool, missing: list, follow_up_question: str | None}
    """
    t = brief.strip().lower() if brief else ""

    has_location = _has_location(brief) if brief else False
    has_service = _has_service(brief) if brief else False

    missing = []
    if not has_location:
        missing.append("location")
    if not has_service:
        missing.append("service")

    if not missing:
        return {"complete": True, "missing": [], "follow_up_question": None}

    if len(missing) == 2:
        # Ask service first, one question only
        return {
            "complete": False,
            "missing": ["service", "location"],
            "follow_up_question": QUESTION_MISSING_SERVICE,
        }

    if "service" in missing:
        return {
            "complete": False,
            "missing": ["service"],
            "follow_up_question": QUESTION_MISSING_SERVICE,
        }

    return {
        "complete": False,
        "missing": ["location"],
        "follow_up_question": QUESTION_MISSING_LOCATION,
    }


CONVERSATIONS_FILE = "conversations.json"

# In-memory conversation state: phone -> {brief_parts: [], missing: [], updated_at}
CONVERSATIONS = {}


def _load_conversations() -> None:
    """Load conversations.json. Corrupt/missing -> start empty, never crash."""
    if not os.path.exists(CONVERSATIONS_FILE):
        return
    try:
        with open(CONVERSATIONS_FILE, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as e:
        logger.warning(f"Could not load conversations, starting empty: {e}")
        CONVERSATIONS.clear()
        return

    if not isinstance(raw, dict):
        logger.warning("conversations.json not an object, starting empty")
        CONVERSATIONS.clear()
        return

    CONVERSATIONS.clear()
    for phone, data in raw.items():
        if not isinstance(data, dict):
            continue
        parts = data.get("brief_parts", [])
        if not isinstance(parts, list):
            parts = []
        CONVERSATIONS[phone] = {
            "brief_parts": [str(p) for p in parts],
            "missing": data.get("missing", []) or [],
            "updated_at": data.get("updated_at"),
        }


def _save_conversations() -> None:
    try:
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(CONVERSATIONS, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"Could not save conversations: {e}")


def get_conversation(phone: str) -> dict:
    """Return conversation state for a phone, creating empty state if needed."""
    if phone not in CONVERSATIONS:
        CONVERSATIONS[phone] = {"brief_parts": [], "missing": [], "updated_at": None}
        _save_conversations()
    return CONVERSATIONS[phone]


def add_message(phone: str, text: str) -> dict:
    """Merge text into the phone's brief_parts, re-run check_brief on the joined brief.

    Returns {brief_parts, joined, complete, missing, follow_up_question}.
    """
    conv = get_conversation(phone)
    stripped = (text or "").strip()
    if stripped:
        conv["brief_parts"].append(stripped)
    joined = " ".join(conv["brief_parts"])
    check = check_brief(joined) if joined.strip() else {
        "complete": False,
        "missing": ["location", "service"],
        "follow_up_question": QUESTION_MISSING_LOCATION,
    }
    conv["missing"] = check.get("missing", [])
    conv["updated_at"] = date.today().isoformat()
    _save_conversations()
    return {
        "brief_parts": list(conv["brief_parts"]),
        "joined": joined,
        "complete": check.get("complete", False),
        "missing": conv["missing"],
        "follow_up_question": check.get("follow_up_question"),
    }


def clear_conversation(phone: str) -> None:
    """Remove a phone's conversation state (called after a proposal is generated)."""
    CONVERSATIONS.pop(phone, None)
    _save_conversations()


def check_availability(date_str: str) -> dict:
    """
    Fake calendar tool (deterministic).
    Weekdays Mon-Fri: available with slots ["09:00","11:00","14:00"]
    Saturday: available with slots ["10:00"]
    Sunday: unavailable, no slots
    Invalid/past date: unavailable, no slots, error set.
    Returns: {date, available, slots, error: None | str}
    """
    try:
        parsed = datetime.strptime(date_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return {"date": date_str, "available": False, "slots": [], "error": "invalid_date"}

    today = date.today()
    if parsed < today:
        return {"date": date_str, "available": False, "slots": [], "error": "past_date"}

    weekday = parsed.weekday()  # 0=Mon, 6=Sun
    if weekday >= 5:  # 5=Sat, 6=Sun
        if weekday == 6:
            return {"date": date_str, "available": False, "slots": [], "error": None}
        return {"date": date_str, "available": True, "slots": ["10:00"], "error": None}

    return {"date": date_str, "available": True, "slots": ["09:00", "11:00", "14:00"], "error": None}


TOOLS = {
    "get_pricing": get_pricing,
    "check_availability": check_availability,
    "check_brief": check_brief,
    "add_message": add_message,
    "get_conversation": get_conversation,
    "clear_conversation": clear_conversation,
}


def call_tool(name: str, **kwargs) -> dict:
    """Dispatch to a registered tool by name. Unknown tool -> {error: 'unknown_tool'}, no crash."""
    if name not in TOOLS:
        return {"error": "unknown_tool"}
    try:
        return TOOLS[name](**kwargs)
    except Exception as e:
        return {"error": str(e)}


# Load persisted conversations on import (corrupt/missing -> empty, never crash)
_load_conversations()


def _mask_phone(phone: str) -> str:
    """Mask a phone number for logs: keep only the last 4 digits."""
    if not phone:
        return "****"
    if len(phone) <= 4:
        return "*" * len(phone)
    return "*" * (len(phone) - 4) + phone[-4:]


# Ordered most-specific-first so "booking"/"chatbot" beat generic "web"/"site".
_SERVICE_PRIORITY = [
    "booking", "chatbot", "e-commerce", "ecommerce", "web app",
    "landing page", "saas", "store", "shop", "chat", "website", "web", "site",
]


def _extract_location(text: str) -> str | None:
    t = (text or "").lower()
    for kw in LOCATION_KEYWORDS:
        if kw in t:
            return kw
    return None


def _extract_service(text: str) -> str | None:
    t = (text or "").lower()
    for kw in _SERVICE_PRIORITY:
        if kw in t:
            return kw
    return None


def run_agent(phone: str, message: str, max_steps: int = 3) -> dict:
    """
    Deterministic agent loop (no LLM). Guardrailed, never invents prices.

    Flow:
      1. add_message/check_brief — if incomplete -> ask_follow_up
      2. get_pricing on extracted location/service — if not found -> handoff_human (pricing_not_found)
      3. if found -> generate_proposal (brief=joined, pricing)

    Guardrails:
      - Hard cap max_steps tool calls; exceeding -> handoff_human (max_steps)
      - Unknown tool / tool exception -> handoff_human (tool_error), no crash
      - Logs each step: [agent] step N tool=X result=Y, phone masked to last 4
    """
    steps_used = 0
    masked = _mask_phone(phone)

    def log_step(n: int, tool: str, result: str) -> None:
        print(f"[agent] step {n} tool={tool} result={result} phone=****{masked[-4:]}")

    if max_steps <= 0:
        log_step(0, "run_agent", "max_steps<=0 handoff_human")
        return {"action": "handoff_human", "reason": "max_steps", "steps_used": 0}

    # Step 1: record message + check brief completeness
    steps_used += 1
    try:
        conv = add_message(phone, message)
    except Exception as e:
        log_step(steps_used, "add_message", f"error={type(e).__name__}")
        return {"action": "handoff_human", "reason": "tool_error", "steps_used": steps_used}

    log_step(steps_used, "check_brief", f"complete={conv['complete']}")
    if not conv["complete"]:
        return {
            "action": "ask_follow_up",
            "question": conv["follow_up_question"],
            "steps_used": steps_used,
        }

    # Step 2: pricing lookup (hard cap check before the tool call)
    if steps_used >= max_steps:
        log_step(steps_used, "get_pricing", "skipped max_steps")
        return {"action": "handoff_human", "reason": "max_steps", "steps_used": steps_used}

    location = _extract_location(conv["joined"]) or ""
    service = _extract_service(conv["joined"]) or ""
    steps_used += 1
    try:
        pricing = call_tool("get_pricing", location=location, service=service)
    except Exception as e:
        log_step(steps_used, "get_pricing", f"error={type(e).__name__}")
        return {"action": "handoff_human", "reason": "tool_error", "steps_used": steps_used}

    # call_tool also returns {"error": ...} on unknown tool / internal exception
    if isinstance(pricing, dict) and "error" in pricing and "found" not in pricing:
        log_step(steps_used, "get_pricing", f"error={pricing['error']}")
        return {"action": "handoff_human", "reason": "tool_error", "steps_used": steps_used}

    log_step(steps_used, "get_pricing", f"found={pricing.get('found')}")

    if not pricing.get("found"):
        return {
            "action": "handoff_human",
            "reason": "pricing_not_found",
            "steps_used": steps_used,
            "pricing": pricing,
        }

    if steps_used >= max_steps:
        return {"action": "handoff_human", "reason": "max_steps", "steps_used": steps_used}

    return {
        "action": "generate_proposal",
        "brief": conv["joined"],
        "pricing": pricing,
        "steps_used": steps_used,
    }
