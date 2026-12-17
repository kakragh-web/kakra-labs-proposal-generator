# Week 3 Day 1 — Follow-up question agent (deterministic guardrail, no LLM call)
# Cheaper, faster, testable. Agent brains come Day 2-5.

import os
from datetime import date, datetime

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
}


def call_tool(name: str, **kwargs) -> dict:
    """Dispatch to a registered tool by name. Unknown tool -> {error: 'unknown_tool'}, no crash."""
    if name not in TOOLS:
        return {"error": "unknown_tool"}
    try:
        return TOOLS[name](**kwargs)
    except Exception as e:
        return {"error": str(e)}
