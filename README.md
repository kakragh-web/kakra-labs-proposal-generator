# Kakra Labs Proposal Generator

Turn a client brief into a structured, priced proposal — in the client's currency — and deliver it as a PDF on WhatsApp.

**WhatsApp brief → structured proposal → PDF.** A client messages a short brief ("salon in Johannesburg, booking website"). The bot replies with a price range and timeline in under a minute. The client replies `YES` and receives a branded PDF proposal.

## Demo flow

1. Client sends a brief on WhatsApp
2. Bot replies with a text summary: price range, timeline, next step
3. Client replies `YES`
4. Bot sends a professional PDF proposal as a WhatsApp document

## Day 7 Demo

Loom: https://www.loom.com/share/f7b7b89a2a714ad0b23e4b7d4e428608

What it shows: brief → proposal → YES → PDF, ZAR, R12,000. Church in Pretoria, budget R12,000, website with service times, sermon videos, events calendar, online giving, and WhatsApp prayer requests. PDF opens in WhatsApp with ZAR / R12,000 / line items / no column overlap.

## Install

```bash
git clone https://github.com/kakragh-web/kakra-labs-proposal-generator.git
cd kakra-labs-proposal-generator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and fill in your keys (never commit `.env`):

```ini
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_key
WHATSAPP_VERIFY_TOKEN=your_webhook_verify_token
WHATSAPP_ACCESS_TOKEN=your_meta_access_token
WHATSAPP_PHONE_ID=your_phone_number_id
```

**Persistence** — lead state lives in SQLite (`lead_state.db` by default). On Render the filesystem is wiped on every redeploy, so mount a Render persistent disk and set `LEAD_STATE_DB` to a path on it (e.g. `/var/data/lead_state.db` with the disk mounted at `/var/data`). Without this, brief → YES state is lost on each deploy.

## Run

**CLI** (interactive — prints the proposal JSON and its token cost):

```bash
python main.py
```

**API server** (FastAPI):

```bash
uvicorn api:app --reload
```

- `POST /generate-proposal` — body `{"brief": "...", "location": "..."}` → full proposal JSON
- `GET /webhook` — WhatsApp verification handshake
- `POST /webhook` — receives WhatsApp messages, replies automatically

**WhatsApp (live):** point your Meta webhook at `https://<your-domain>/webhook`, set `WHATSAPP_PHONE_ID` to your WhatsApp Business phone-number ID and `WHATSAPP_ACCESS_TOKEN` to a Meta access token, then subscribe to the `messages` field. The app is deployed on Render (free tier); set the same env vars in Render's Environment tab.

## Examples

| Brief | Currency | Price range | Timeline |
|---|---|---|---|
| Salon in Johannesburg, booking website with price list + WhatsApp booking | ZAR | **R15,000 – R30,000** | 2–3 weeks |
| Boutique in Accra, e-commerce for 40 products with Mobile Money checkout | GHS | **GHS 22,000 – GHS 45,000** | 3–5 weeks |
| Law firm in London, AI chatbot for FAQ + lead capture | USD | **$1,200 – $2,800** setup (+ $120–$280/mo) | 2–3 weeks |

## Pricing logic

Currency is detected from the brief/location hint: Ghana/Accra/Kumasi → **GHS**; South Africa/Johannesburg/Soweto/Sandton/Cape Town/Durban → **ZAR**; anything else → **USD**.

Prices come from a fixed guide in `prompt.py` (the model picks the matching band, and code re-checks the range — out-of-guide prices are retried once):

| Project | ZAR | GHS | USD |
|---|---|---|---|
| Landing Page | R6,000 – R12,000 | GHS 4,500 – GHS 9,000 | $500 – $1,000 |
| Small Business Website | R15,000 – R30,000 | GHS 10,000 – GHS 22,000 | $1,200 – $2,500 |
| Booking / E-commerce | R30,000 – R60,000 | GHS 22,000 – GHS 45,000 | $2,500 – $5,000 |
| Custom Web App / SaaS MVP | R50,000 – R150,000 | GHS 40,000 – GHS 110,000 | $4,500 – $12,000 |
| AI Chatbot | R15,000 – R35,000 | GHS 12,000 – GHS 28,000 | $1,200 – $2,800 |
| AI Agent | R35,000 – R80,000 | GHS 28,000 – GHS 65,000 | $2,800 – $6,500 |

Generation uses two calls at different temperatures: structured JSON at **0.2** (accurate prices/schema), then the friendly WhatsApp `proposal_message` at **0.7** (natural copy). Payment terms are always 50% upfront / 50% on launch.

## Cost

~**R0.01 per proposal** (measured: 5,132 tokens, $0.0006 at 18.5 ZAR/USD). Every run appends `date, brief, prompt_tokens, response_tokens, cost_usd, cost_zar` to `cost_log.csv` (gitignored). Token counts are estimates (`len(text)//4`). Rates live in `config.py` (`USD_TO_ZAR`, per-million-token prices).

## Project structure

| File | What it does |
|---|---|
| `main.py` | CLI: collects brief, prints proposal + cost, saves JSON |
| `api.py` | FastAPI app — `/generate-proposal` + WhatsApp webhook endpoints |
| `proposal.py` | Orchestration: prompts → LLM calls → validation → Pydantic response; token/cost tracking |
| `models.py` | Pydantic models (`ProposalRequest`, `ProposalResponse`, `LineItem`) with price validation |
| `pdf.py` | Builds branded PDF proposal bytes (fpdf2) |
| `whatsapp.py` | WhatsApp Cloud API: verify, parse, send text/document; `YES` → PDF flow |
| `prompt.py` | System prompt (pricing guide + few-shot examples) and currency detection |
| `llm_client.py` | Gemini/OpenAI call wrappers with retry + backoff |
| `config.py` | All env-loaded settings (keys, models, temperatures, prices, FX rate) |
| `utils.py` | JSON validation (strips code fences) + proposal file saving |

## Tech

Python · FastAPI · Pydantic · Google Gemini (OpenAI optional) · fpdf2 · httpx · WhatsApp Cloud API · Render
