from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from models import ProposalRequest, ProposalResponse
from proposal import build_proposal, ProposalError
from whatsapp import verify_webhook, parse_incoming_message, send_whatsapp_message, handle_incoming_whatsapp


app = FastAPI(title="Kakra Labs Proposal Generator", version="0.3.0")


@app.exception_handler(ProposalError)
async def proposal_error_handler(request: Request, exc: ProposalError):
    return JSONResponse(status_code=502, content={"error": "proposal_failed", "message": str(exc)})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "internal_error", "message": "An unexpected error occurred."})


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
    status, body = verify_webhook(hub_mode, hub_verify_token, hub_challenge)
    if status == 200:
        return PlainTextResponse(body, status_code=200)
    raise HTTPException(status_code=403, detail="Invalid verify token")


@app.post("/webhook")
async def webhook_receive(request: Request):
    payload = await request.json()
    phone, brief = parse_incoming_message(payload)
    if not phone or not brief:
        return {"status": "ignored"}
    reply = handle_incoming_whatsapp(phone, brief)
    send_whatsapp_message(phone, reply)
    return {"status": "replied"}
