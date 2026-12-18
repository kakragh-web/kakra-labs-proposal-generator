import os
from dotenv import load_dotenv

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))
TEMPERATURE_PROPOSAL = float(os.getenv("TEMPERATURE_PROPOSAL", "0.2"))
TEMPERATURE_MESSAGE = float(os.getenv("TEMPERATURE_MESSAGE", "0.7"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", os.getenv("VERIFY_TOKEN", ""))
WHATSAPP_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", os.getenv("WHATSAPP_TOKEN", ""))
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID", "")

# --- Cost tracking (Week 1) ---
USD_TO_ZAR = float(os.getenv("USD_TO_ZAR", "18.5"))
GEMINI_INPUT_PRICE_PER_MILLION = float(os.getenv("GEMINI_INPUT_PRICE_PER_MILLION", "0.10"))
GEMINI_OUTPUT_PRICE_PER_MILLION = float(os.getenv("GEMINI_OUTPUT_PRICE_PER_MILLION", "0.40"))
OPENAI_INPUT_PRICE_PER_MILLION = float(os.getenv("OPENAI_INPUT_PRICE_PER_MILLION", "0.15"))
OPENAI_OUTPUT_PRICE_PER_MILLION = float(os.getenv("OPENAI_OUTPUT_PRICE_PER_MILLION", "0.60"))
