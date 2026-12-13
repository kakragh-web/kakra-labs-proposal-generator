import json
import re
import sys

from config import (
    LLM_PROVIDER,
    GEMINI_API_KEY,
    OPENAI_API_KEY,
    GEMINI_MODEL,
    OPENAI_MODEL,
)
from prompt import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE, detect_currency


def call_gemini(user_prompt: str) -> str:
    import google.generativeai as genai

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=SYSTEM_PROMPT)
    resp = model.generate_content(user_prompt)
    return resp.text


def call_openai(user_prompt: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)
    resp = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
    )
    return resp.choices[0].message.content


def extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def generate(brief: str, client_name: str = "", location: str = "") -> str:
    user_prompt = USER_PROMPT_TEMPLATE.format(
        brief=brief, client_name=client_name, location=location
    )
    if LLM_PROVIDER == "gemini":
        return call_gemini(user_prompt)
    if LLM_PROVIDER == "openai":
        return call_openai(user_prompt)
    raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")


def main():
    print("Client name (optional):")
    client_name = sys.stdin.readline().strip()
    print("Location hint (optional):")
    location = sys.stdin.readline().strip()
    print("Paste client brief:")
    brief = sys.stdin.readline().strip()
    if not brief:
        print("Empty brief.")
        return
    currency = detect_currency(location + " " + brief)
    print(f"Detected currency: {currency}")
    raw = generate(brief, client_name, location)
    try:
        data = extract_json(raw)
    except Exception:
        print("First parse failed, retrying...")
        raw = generate(brief, client_name, location)
        try:
            data = extract_json(raw)
        except Exception as e:
            print("Parse error:", e)
            print("Raw:", raw)
            return
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
