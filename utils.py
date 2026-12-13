import json
import os
import re


def detect_currency(location_hint: str) -> str:
    h = (location_hint or "").lower()
    if "ghana" in h or "accra" in h or "kumasi" in h:
        return "GHS"
    if any(k in h for k in ["south africa", "johannesburg", "soweto", "sandton", "cape town", "durban"]):
        return "ZAR"
    return "USD"


def validate_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def save_proposal(data: dict, filename: str) -> str:
    os.makedirs("outputs", exist_ok=True)
    path = os.path.join("outputs", filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path
