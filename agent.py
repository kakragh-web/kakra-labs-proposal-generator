# Week 3 Day 1 — Follow-up question agent (deterministic guardrail, no LLM call)
# Cheaper, faster, testable. Agent brains come Day 2-5.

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
