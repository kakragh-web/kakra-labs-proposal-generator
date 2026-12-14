from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from models import ProposalRequest, ProposalResponse
from proposal import build_proposal, ProposalError


app = FastAPI(title="Kakra Labs Proposal Generator", version="0.2.0")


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
