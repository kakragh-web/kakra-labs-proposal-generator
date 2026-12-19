import logging
import os
import re
from datetime import datetime

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    TEMPERATURE,
)
from utils import detect_currency

logger = logging.getLogger(__name__)

LLM_MOCK = os.getenv("LLM_MOCK", "0") == "1"

# City -> country hints for the mock's detected_location. A named city wins;
# otherwise the country is used.
_CITY_COUNTRY = {
    "johannesburg": "South Africa",
    "soweto": "South Africa",
    "sandton": "South Africa",
    "cape town": "South Africa",
    "durban": "South Africa",
    "pretoria": "South Africa",
    "accra": "Ghana",
    "kumasi": "Ghana",
    "london": "International",
    "new york": "International",
}

_BOOKING_HINTS = ("booking", "book", "menu", "reservation", "table", "restaurant")


def detect_country(text: str) -> str:
    low = (text or "").lower()
    if "ghana" in low or "accra" in low or "kumasi" in low:
        return "Ghana"
    if "south africa" in low or any(c in low for c in _CITY_COUNTRY if _CITY_COUNTRY[c] == "South Africa"):
        return "South Africa"
    return "International"


def _extract_location(brief: str) -> tuple[str, str]:
    """Return (city_or_country, country). A named city wins; else the country."""
    low = (brief or "").lower()
    for city, country in _CITY_COUNTRY.items():
        if city in low:
            return city.title(), country
    country = detect_country(brief or "")
    return country, country


def _extract_budget(brief: str) -> int | None:
    """Parse an R amount from the brief (R12000, R 12,000, R12,000, R12.000)."""
    m = re.search(r"R\s?(\d[\d.,\s]*)", brief or "", re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1).replace(" ", "").replace(",", "")
    if "." in raw:
        head, _, tail = raw.rpartition(".")
        if len(tail) == 2:
            raw = head  # cents -> whole rand
        else:
            raw = head + tail  # dot as thousands separator
    try:
        return int(raw)
    except ValueError:
        return None


def _fmt_price(amount: int, currency: str) -> str:
    if currency == "ZAR":
        return f"R{amount:,}"
    if currency == "GHS":
        return f"GHS {amount:,}"
    return f"${amount:,}"


def mock_proposal(brief: str, location: str = "", client_name: str = "", currency: str | None = None) -> dict:
    """Build a ProposalResponse dict from the actual brief (LLM_MOCK=1).

    Never returns a hardcoded restaurant: summary is the brief, the client type
    is generic, line items are generic unless the brief mentions booking/menu,
    and the price comes from the brief budget (else R15,000).
    """
    text = (brief or "").strip()
    city, country = _extract_location(text)
    detected_location = city or country or "South Africa"
    if currency is None:
        country = detect_country(text)
        if country == "South Africa":
            currency = "ZAR"
        elif country == "Ghana":
            currency = "GHS"
        else:
            currency = detect_currency((location or "") + " " + text)

    budget = _extract_budget(text)
    if budget is None or budget <= 0:
        budget = 15000

    low = text.lower()

    included = [
        "Custom responsive design",
        "Website development",
        "Mobile responsive design",
        "WhatsApp integration",
        "Basic SEO",
        "1 month post-launch support",
    ]

    base_items = [("Website development", "Custom pages and responsive build")]

    is_ecommerce = any(k in low for k in (
        "ecommerce", "e-commerce", "online store", "catalogue", "catalog",
        "cart", "checkout", "sell online", "products", "marketplace",
    ))
    is_church = any(k in low for k in (
        "church", "donation", "tithe", "sermon", "ministry", "congregation",
    ))
    is_school = any(k in low for k in (
        "school", "course", "learn", "education", "class", "enrolment",
        "enrollment", "student", "tuition",
    ))
    is_health = any(k in low for k in (
        "dentist", "dental", "clinic", "health", "patient", "doctor", "medical",
    ))
    is_restaurant = any(k in low for k in (
        "restaurant", "food", "menu", "cafe", "catering", "takeaway",
    ))

    if is_ecommerce:
        base_items.extend([
            ("Product catalogue", "Online product catalogue with categories"),
            ("Shopping cart & checkout", "Add to cart and secure checkout"),
            ("Delivery tracking", "Order and delivery tracking"),
        ])
        included.extend(["Product catalogue", "Shopping cart & checkout", "Delivery tracking"])
    elif is_church:
        base_items.extend([
            ("Online giving", "Secure donations and tithes"),
            ("Events calendar", "Church events and sermon archive"),
        ])
        included.extend(["Online giving", "Events calendar"])
    elif is_school:
        base_items.extend([
            ("Course catalogue", "Course and programme listing"),
            ("Enrolment", "Student enrolment and payments"),
        ])
        included.extend(["Course catalogue", "Enrolment"])
    elif is_health:
        base_items.extend([
            ("Patient booking", "Appointment scheduling"),
            ("Services", "Service and pricing information"),
        ])
        included.extend(["Patient booking", "Services"])
    else:
        base_items.extend([
            ("Mobile responsive design", "Mobile-optimized layout and testing"),
            ("WhatsApp integration", "Click-to-chat and WhatsApp enquiries"),
            ("Basic SEO", "On-page SEO and metadata"),
        ])

    # "Menu" only for restaurant/food/menu briefs — never for school/church/etc.
    if is_restaurant:
        base_items.append(("Menu", "Online menu and food items"))
        included.append("Menu")
    elif any(k in low for k in ("booking", "appointment", "reserve", "reservation", "table")):
        base_items.append(("Online booking", "Appointment and booking scheduling"))
        included.append("Online booking")

    n = len(base_items)
    base_amt = budget // n
    remainder = budget % n
    line_items = []
    for i, (name, desc) in enumerate(base_items):
        amt = base_amt + (remainder if i == n - 1 else 0)
        line_items.append({
            "name": name,
            "description": desc,
            "price_min": amt,
            "price_max": amt,
        })

    price_range = _fmt_price(budget, currency)
    proposal_message = (
        f"Hi! Thanks for reaching out to Kakra Labs. Based on your brief — "
        f"{text[:160]} — we can help with a website for {price_range} in about "
        f"2 weeks (50% upfront, 50% on launch). Want me to send the full proposal in 24h?"
    )

    return {
        "client_type": "Small Business",
        "detected_location": detected_location,
        "currency": currency,
        "project_type": "Small Business Website",
        "summary": text or "A small business website built by Kakra Labs.",
        "features_list": [
            "Custom responsive design",
            "Website development",
            "Mobile responsive design",
            "WhatsApp integration",
            "Basic SEO",
        ],
        "estimated_price_range": price_range,
        "price_min": budget,
        "price_max": budget,
        "timeline_weeks": "2 weeks",
        "tech_stack": ["Next.js", "Tailwind CSS", "WhatsApp API"],
        "what_is_included": included,
        "what_is_not_included": ["Logo design", "Content writing", "Paid marketing"],
        "next_questions": [
            "Do you have brand assets ready?",
            "Do you need booking or online payments?",
        ],
        "proposal_message": proposal_message,
        "line_items": line_items,
        "generated_at": datetime.now().isoformat(),
    }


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
    LLM_MOCK is handled in proposal.build_proposal (builds from the brief);
    this function only calls real providers.
    Raises only when both providers fail; both errors are logged.
    """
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
