import logging

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from models import ProposalRequest, ProposalResponse
from proposal import build_proposal, ProposalError, get_cost_summary
from whatsapp import verify_webhook, parse_incoming_message, send_whatsapp_message, handle_incoming_whatsapp
from lead_state import count_leads, get_backend_info, is_wamid_processed, mark_wamid_processed
from config import LLM_PROVIDER, ONEFAST_API_KEY

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


app = FastAPI(title="Kakra Labs Proposal Generator", version="0.3.2")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"INCOMING {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"RESPONSE {request.method} {request.url.path} -> {response.status_code}")
    return response


@app.exception_handler(ProposalError)
async def proposal_error_handler(request: Request, exc: ProposalError):
    return JSONResponse(status_code=502, content={"error": "proposal_failed", "message": str(exc)})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "internal_error", "message": "An unexpected error occurred."})


@app.get("/")
async def health_check():
    return {"status": "ok", "service": "kakra-proposal-generator"}


@app.post("/generate-proposal", response_model=ProposalResponse)
async def generate_proposal(request: ProposalRequest):
    if not request.brief or not request.brief.strip():
        raise HTTPException(status_code=400, detail="Brief is required and cannot be empty.")
    return build_proposal(brief=request.brief, location=request.location)


@app.get("/webhook")
async def webhook_verify(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge"),
):
    logger.info(f"WEBHOOK VERIFY: mode={hub_mode}, token={hub_verify_token}, challenge={hub_challenge}")
    status, body = verify_webhook(hub_mode, hub_verify_token, hub_challenge)
    if status == 200:
        return PlainTextResponse(body, status_code=200)
    raise HTTPException(status_code=403, detail="Invalid verify token")


@app.post("/webhook")
async def webhook_receive(request: Request):
    logger.info("POST /webhook HIT - starting handler")
    try:
        payload = await request.json()
    except Exception as e:
        logger.error(f"Failed to parse JSON: {e}")
        return {"status": "acknowledged"}
    try:
        phone, brief, wamid = parse_incoming_message(payload)
        logger.info(f"Parsed phone={phone}, brief={brief}, wamid={wamid}")
        if not phone or not brief:
            logger.info("No message to process (status update or empty)")
            return {"status": "acknowledged"}
        if wamid and is_wamid_processed(wamid):
            logger.info(f"Dedupe hit wamid={wamid}")
            return {"status": "deduplicated"}
        reply = handle_incoming_whatsapp(phone, brief)
        if wamid:
            mark_wamid_processed(wamid)
        logger.info(f"Proposal reply: {reply}")
        if reply == "PDF sent":
            return {"status": "pdf_sent"}
        sent = send_whatsapp_message(phone, reply)
        logger.info(f"WhatsApp send result: {sent}")
        return {"status": "replied"}
    except Exception as e:
        logger.error(f"Webhook handler error: {e}")
        return {"status": "acknowledged"}


@app.get("/health")
async def health_live():
    # count_leads() exercises the active backend and refreshes _ACTIVE_BACKEND.
    leads = count_leads()
    backend, host = get_backend_info()
    return {
        "status": "ok",
        "provider": "onefast" if ONEFAST_API_KEY else LLM_PROVIDER,
        "backend": backend,
        "db_url_host": host,
        "leads_count": leads,
    }


@app.get("/cost-summary")
async def cost_summary():
    return get_cost_summary()
