import json
import os
import logging
import httpx
from config import VERIFY_TOKEN, WHATSAPP_TOKEN, WHATSAPP_PHONE_ID
from proposal import build_proposal, ProposalError
from models import ProposalResponse
from pdf import build_proposal_pdf
from agent import _mask_phone, clear_conversation, run_agent
from lead_state import get_lead, set_stage, upsert_lead

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CACHE_FILE = "proposals_cache.json"

# In-memory cache: phone -> ProposalResponse (file-backed for restart survival)
LAST_PROPOSALS = {}


def _load_proposals_cache() -> None:
    if not os.path.exists(CACHE_FILE):
        return
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        LAST_PROPOSALS.clear()
        for phone, data in raw.items():
            LAST_PROPOSALS[phone] = ProposalResponse(**data)
        logger.info(f"Loaded {len(LAST_PROPOSALS)} proposals from cache file")
    except Exception as e:
        logger.warning(f"Could not load proposals cache, starting empty: {e}")
        LAST_PROPOSALS.clear()


def _save_proposals_cache() -> None:
    try:
        data = {phone: p.model_dump(mode="json") for phone, p in LAST_PROPOSALS.items()}
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Could not save proposals cache: {e}")


_load_proposals_cache()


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


def send_whatsapp_document(to: str, pdf_bytes: bytes) -> bool:
    """Upload PDF via Meta media API, then send as document message."""
    logger.info(f"Uploading PDF media for to={_mask_phone(to)}, phone_id={WHATSAPP_PHONE_ID}")
    upload_url = f"https://graph.facebook.com/v19.0/{WHATSAPP_PHONE_ID}/media"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
    }
    files = {
        "file": ("proposal.pdf", pdf_bytes, "application/pdf"),
    }
    data = {
        "messaging_product": "whatsapp",
        "type": "document",
    }
    try:
        upload_resp = httpx.post(upload_url, headers=headers, files=files, data=data, timeout=30)
        media_id = None
        if upload_resp.status_code == 200:
            media_id = upload_resp.json().get("id")
        logger.info(
            f"[yes] media_upload status={upload_resp.status_code} "
            f"media_id_present={bool(media_id)}"
        )
        if upload_resp.status_code != 200 or not media_id:
            logger.error(f"[yes] media_upload FAILED body={upload_resp.text[:300]}")
            return False
    except Exception as e:
        logger.error(f"[yes] media_upload EXCEPTION type={type(e).__name__} message={e}")
        return False

    send_url = f"https://graph.facebook.com/v19.0/{WHATSAPP_PHONE_ID}/messages"
    headers_json = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "document",
        "document": {
            "id": media_id,
            "filename": "Kakra-Labs-Proposal.pdf",
            "caption": "Here is your full proposal from Kakra Labs",
        },
    }
    try:
        resp = httpx.post(send_url, json=payload, headers=headers_json, timeout=10)
        logger.info(f"[yes] document_send status={resp.status_code}")
        return resp.status_code == 200
    except Exception as e:
        logger.error(f"[yes] document_send EXCEPTION type={type(e).__name__} message={e}")
        return False


def handle_incoming_whatsapp(phone: str, brief: str) -> str:
    stripped = brief.strip().lower()
    if stripped == "yes":
        return _handle_yes(phone)
    return _handle_new_brief(phone, brief)


def log_state(phone: str, stage: str, prior: str = "none") -> None:
    logger.info(f"State phone={_mask_phone(phone)} stage={stage} (was {prior})")


def _handle_yes(phone: str) -> str:
    lead = get_lead(phone)
    prior_stage = lead["stage"] if lead else "none"
    log_state(phone, prior_stage)
    if not lead or lead["stage"] != "proposal_sent":
        return "Send me what you need first, then reply YES"
    try:
        proposal = ProposalResponse(**json.loads(lead["proposal_text"]))
    except Exception as e:
        logger.error(f"[yes] proposal parse EXCEPTION type={type(e).__name__} message={e}")
        return "PDF failed to send, please try YES again"
    try:
        pdf_bytes = build_proposal_pdf(proposal)
        logger.info(f"[yes] pdf_built bytes={len(pdf_bytes)}")
    except Exception as e:
        logger.error(f"[yes] pdf_built EXCEPTION type={type(e).__name__} message={e}")
        return "PDF failed to send, please try YES again"
    try:
        sent = send_whatsapp_document(phone, pdf_bytes)
    except Exception as e:
        logger.error(f"[yes] document_send EXCEPTION type={type(e).__name__} message={e}")
        return "PDF failed to send, please try YES again"
    if sent:
        set_stage(phone, "pdf_sent")
        return "PDF sent"
    return "PDF failed to send, please try YES again"


def _handle_new_brief(phone: str, brief: str) -> str:
    # Ensure a lead row exists for this phone (stage=new on first contact).
    existing = get_lead(phone)
    prior_stage = existing["stage"] if existing else "none"
    if not existing:
        upsert_lead(phone, brief=brief, stage="new", quote_amount=None)
        log_state(phone, "new")
    else:
        upsert_lead(phone, brief=brief)
        log_state(phone, prior_stage)

    # Wire the deterministic agent loop (run_agent). Handled actions:
    #   ask_follow_up   -> send question, no LLM
    #   generate_proposal -> existing proposal flow from joined brief, advance stage to proposal_sent
    #   handoff_human   -> notify human, no LLM, no invented price
    result = run_agent(phone, brief)

    if result["action"] == "ask_follow_up":
        send_whatsapp_message(phone, result["question"])
        return result["question"]

    if result["action"] == "handoff_human":
        logger.warning(f"Handoff to human: reason={result.get('reason')} phone={_mask_phone(phone)}")
        send_whatsapp_message(phone, "Let me get Kakra to look at this personally — he'll reply here shortly.")
        return "Let me get Kakra to look at this personally — he'll reply here shortly."

    # generate_proposal (check_brief already passed in run_agent)
    try:
        set_stage(phone, "brief_complete")
        data = build_proposal(brief=result["brief"], location=result["brief"])
        LAST_PROPOSALS[phone] = data
        _save_proposals_cache()
        upsert_lead(
            phone,
            brief=result["brief"],
            proposal_text=data.model_dump_json(),
            stage="proposal_sent",
            quote_amount=data.estimated_price_range,
        )
        log_state(phone, "proposal_sent", prior_stage)
        clear_conversation(phone)
        return format_proposal_for_whatsapp(data, result["brief"])
    except ProposalError:
        return "Sorry, we couldn't generate a proposal for that. Please try again with more details, or email us at info@kakralabs.com."
    except Exception:
        return "Sorry, something went wrong. Please try again later."
