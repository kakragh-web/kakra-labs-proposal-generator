import os
import logging
import httpx
from config import VERIFY_TOKEN, WHATSAPP_TOKEN, WHATSAPP_PHONE_ID
from proposal import build_proposal, ProposalError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def verify_webhook(mode: str, token: str, challenge: str) -> tuple[int, str]:
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return 200, challenge
    return 403, "Invalid verify token"


def parse_incoming_message(payload: dict) -> tuple[str | None, str | None]:
    try:
        entry = payload["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]
        messages = value.get("messages", [])
        if not messages:
            return None, None
        msg = messages[0]
        phone = msg.get("from")
        text = msg.get("text", {}).get("body", "")
        return phone, text
    except (KeyError, IndexError, TypeError):
        return None, None


def format_proposal_for_whatsapp(data, brief: str) -> str:
    lines = [
        f"Hi! Thanks for reaching out to Kakra Labs.",
        f"We understood: {brief[:100]}",
        f"Price: {data.estimated_price_range}",
        f"Timeline: {data.timeline_weeks}",
    ]
    if data.line_items:
        for item in data.line_items[:3]:
            lines.append(f"• {item.name}: {item.price_min} - {item.price_max} {data.currency}")
    lines.append("Reply YES to get the full proposal PDF.")
    return "\n".join(lines)


def send_whatsapp_message(to: str, text: str) -> bool:
    logger.info(f"Sending WhatsApp to={to}, phone_id={WHATSAPP_PHONE_ID}, token_prefix={WHATSAPP_TOKEN[:10] if WHATSAPP_TOKEN else 'EMPTY'}...")
    url = f"https://graph.facebook.com/v19.0/{WHATSAPP_PHONE_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text[:4096]},
    }
    try:
        resp = httpx.post(url, json=payload, headers=headers, timeout=10)
        logger.info(f"WhatsApp API response: status={resp.status_code}, body={resp.text}")
        return resp.status_code == 200
    except Exception as e:
        logger.error(f"WhatsApp send exception: {e}")
        return False


def handle_incoming_whatsapp(phone: str, brief: str) -> str:
    try:
        data = build_proposal(brief=brief, location=brief)
        return format_proposal_for_whatsapp(data, brief)
    except ProposalError:
        return "Sorry, we couldn't generate a proposal for that. Please try again with more details, or email us at hello@kakralabs.com."
    except Exception:
        return "Sorry, something went wrong. Please try again later."
