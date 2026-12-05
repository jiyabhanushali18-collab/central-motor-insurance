"""Lightweight UI & message translation helper with in-memory caching."""
import json, re
from . import config

UI_EN = {
    "subtitle": "Ask questions about the Motor Vehicle Rules",
    "new_chat_btn": "➕ New Chat",
    "clear_chat_btn": "🗑️ Clear Chat",
    "language_label": "Language",
    "chat_history": "Chat history",
    "new_chat_title": "New chat",
    "welcome_title": "Welcome 👋",
    "welcome_body": (
        "Ask me anything about the Central Motor Vehicles Rules, 1989 — "
        "licensing, registration, permits, vehicle standards and more. "
        "I answer from the document and show my sources."
    ),
    "input_placeholder": "Ask about the Motor Vehicles Rules…",
    "spinner": "Searching the Rules…",
    "copy_answer": "Copy answer",
    "view_sources": "View Sources",
    "pdf_page": "PDF page",
    "page_note": "Page numbers are PDF page numbers (the printed page numbers in the document differ).",
    "suggested": [
        "What documents are accepted as proof of age and address?",
        "What is the minimum educational qualification for driving a transport vehicle?",
        "How do I renew my driving licence?",
        "What size should registration mark letters be?",
        "What are the rules for tourist permits?",
        "What does Rule 150 say about furnishing reports to a Claims Tribunal?",
    ],
}

_UI_CACHE = {"Auto": UI_EN, "English": UI_EN}
_TEXT_CACHE = {}

def _call_gemini(system: str, content: str, max_tokens: int = 1000) -> str:
    if not config.GEMINI_API_KEY:
        return ""
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    cfg = types.GenerateContentConfig(
        system_instruction=system,
        max_output_tokens=max_tokens,
        thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
    )
    r = client.models.generate_content(model=config.GEMINI_MODEL, contents=content, config=cfg)
    return (r.text or "").strip()

def get_ui_strings(language: str) -> dict:
    """Return all UI strings translated into `language` (cached in memory)."""
    if language in _UI_CACHE:
        return _UI_CACHE[language]
    try:
        raw = _call_gemini(
            f"Translate all string values in the following JSON object into {language}. "
            "Keep JSON keys unchanged, keep emojis (➕, 🗑️, 👋), and return ONLY valid JSON.",
            json.dumps(UI_EN, ensure_ascii=False),
            max_tokens=1200,
        )
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            parsed = json.loads(m.group(0))
            if isinstance(parsed, dict) and isinstance(parsed.get("suggested"), list) and len(parsed["suggested"]) == len(UI_EN["suggested"]):
                merged = {**UI_EN, **parsed}
                _UI_CACHE[language] = merged
                return merged
    except Exception:
        pass
    return UI_EN

def translate_text(text: str, language: str) -> str:
    """Translate an existing chat message into `language` (cached in memory)."""
    if not text or language in ("Auto", "English"):
        return text
    key = (language, text)
    if key in _TEXT_CACHE:
        return _TEXT_CACHE[key]
    try:
        out = _call_gemini(
            f"Translate the following text into {language}. Preserve markdown formatting, bullet points, "
            "and exact identifiers like Form 4, Form 1-A, Rule 14, and PDF page numbers. Output ONLY the translation.",
            text,
            max_tokens=2048,
        )
        if out:
            _TEXT_CACHE[key] = out
            return out
    except Exception:
        pass
    return text
