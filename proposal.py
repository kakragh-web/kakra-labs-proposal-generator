import time

from config import LLM_PROVIDER, MAX_RETRIES
from llm_client import call_gemini, call_openai
from prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from utils import validate_json


def build_proposal(brief: str, location: str = "", client_name: str = "") -> dict:
    user_prompt = USER_PROMPT_TEMPLATE.format(
        brief=brief, client_name=client_name, location=location
    )
    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            if LLM_PROVIDER == "gemini":
                raw = call_gemini(SYSTEM_PROMPT, user_prompt)
            else:
                raw = call_openai(SYSTEM_PROMPT, user_prompt)
            return validate_json(raw)
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES:
                time.sleep(1)
    raise RuntimeError(f"Proposal generation failed after {MAX_RETRIES + 1} attempts: {last_error}")
