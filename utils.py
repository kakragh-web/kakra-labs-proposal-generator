import json
import re
import os
from datetime import datetime
from config import MAX_RETRIES


def detect_currency(location_hint: str) -> str:
    h = (location_hint or "").lower()
    if "ghana" in h or "accra" in h or "kumasi" in h:
        return "GHS"
    if "south africa" in h or "johannesburg" in h or "soweto" in h or "sandton" in h or "cape town" in h or "durban" in h:
        return "ZAR"
    # R is the ZAR currency symbol; an R amount means South African rand.
    if "zar" in h or re.search(r"\br\s?\d", h):
        return "ZAR"
    return "USD"


def validate_json(raw: str) -> dict:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def save_proposal(data: dict, filepath: str) -> str:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return filepath
