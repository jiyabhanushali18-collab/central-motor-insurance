"""Question -> retrieval -> Gemini -> grounded, cited answer. No API call is made unless
retrieval found something, the cache missed and the user is within limits."""
import re
import logging
from . import config, cache
from .knowledge_base import KnowledgeBase, best_excerpt, tokenize
from .usage_tracker import UsageTracker

NO_INFO = "I couldn't find sufficient information about this in the provided document."
SUPPORTED_LANGUAGES = [
    "Auto",
    "English",
    "Hindi (हिन्दी)",
    "Marathi (मराठी)",
    "Gujarati (ગુજરાતી)",
    "Tamil (தமிழ்)",
    "Telugu (తెలుగు)",
    "Kannada (ಕನ್ನಡ)",
    "Malayalam (മലയാളം)",
    "Bengali (বাংলা)",
    "Punjabi (ਪੰਜਾਬੀ)",
    "Urdu (اردو)",
    "Spanish (Español)",
    "French (Français)",
]
SYSTEM = f"""You are MotorCare AI. Answer ONLY from the numbered PDF excerpts supplied, which come from
{config.DOC_TITLE}. Rules:
- Clear, accurate, beginner-friendly explanation. Give a direct answer first.
- Respond in the requested output language (or match the language of the user's question when set to Auto).
- Keep exact legal identifiers (Rule numbers, sub-rule numbers, Form numbers like Form 4 / Form 1-A, section numbers, and PDF page numbers) strictly as they appear in the excerpts.
- Never invent or assume sub-rules, rules, numbers, fees, periods or form numbers that are not explicitly written in the supplied excerpts. Do not use outside knowledge.
- If the uploaded document excerpts do not contain a requested provision or sub-rule, explicitly state that it is not specified in the uploaded document.
- When explaining the driving licence procedure (Rules 10 to 16), follow the exact sequence: Rule 10 (application for learner's licence in Form 2) -> Rule 12 (parent/guardian consent for minors, where applicable) -> Rule 11 (preliminary test) -> Rule 13 (issuance of learner's licence in Form 3) -> Rule 15(1) (30-day learner's licence holding period) -> Rule 14 (application for driving licence in Form 4) -> Rule 15(2)-(3) (driving competence test) -> Rule 16 (form of driving licence). Include PDF page numbers.
- Preserve legal accuracy: distinguish mandatory requirements ("shall") from conditional ones ("save as otherwise provided", "where applicable", provisos, exceptions).
- When Rules 5, 6, 10, 14, or 18 are in the excerpts, accurately explain Rule 5(1)'s distinction: non-transport vehicle applications require a self-declaration of physical fitness in Form 1, whereas transport vehicle applications require a medical certificate in Form 1-A (valid for one year with a passport-size photograph under Rule 5(3)), subject to the Rule 6 exemption (which exempts from producing a medical certificate, except on renewal, and does not state it removes the Form 1 self-declaration). Do not claim Form 1-A is universally required for every non-transport application without addressing Rule 5(1); when Rules 10(a), 14(1)(d), or 18(1)(d) mention Form 1-A, explain their wording alongside Rule 5(1) and note any apparent textual inconsistency without inventing a legal hierarchy.
- When Rule 51 or Rule 77 appears in the excerpts, do NOT apply Rule 77 to ordinary vehicles: Rule 77 applies only to special-category vehicles assigned marks under Rule 76(5)-(7) or Rule 76-B (such as diplomatic/consular mission vehicles), whereas Rule 51 sets the general registration-mark character dimensions by vehicle category (motorcycles, three-wheelers, all other motor vehicles, power tillers). If the user does not specify a vehicle category for general number-plate dimensions, list the categories from Rule 51 or ask which vehicle type they mean.
- Only reply with "{NO_INFO}" if the supplied excerpts genuinely lack relevant information to answer the question. Do NOT refuse when relevant supporting rules or details are present in the excerpts.
- Earlier conversation is only context for what the user means; it is not a source of facts.
- Last line must ALWAYS be in English: SOURCES: <comma-separated excerpt ids you actually used>  (or SOURCES: NONE)."""
_PRON = re.compile(r"\b(it|this|that|they|them|those|these|its|their|he|she|there|same)\b", re.I)

def _has_non_ascii_letters(text: str) -> bool:
    return any(ord(ch) > 127 and ch.isalpha() for ch in text)

_kb = None
def get_kb():
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
    return _kb

def _is_followup(q, history):
    return bool(history) and (len(tokenize(q)) <= 2 or bool(_PRON.search(q)))

def _result(status, text, sources=None, **kw):
    return {"status": status, "text": text, "sources": sources or [], **kw}

def default_generate(prompt: str):
    """Real Gemini call via the current google-genai SDK. Returns (text, in_tokens|None, out_tokens|None)."""
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    cfg = types.GenerateContentConfig(
    system_instruction=SYSTEM,
    max_output_tokens=config.MAX_OUTPUT_TOKENS,
    thinking_config=types.ThinkingConfig(thinking_level="MINIMAL")
)
    r = client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt, config=cfg)
    u = getattr(r, "usage_metadata", None)
    return (r.text or ""), getattr(u, "prompt_token_count", None), getattr(u, "candidates_token_count", None)

def _parse(raw, retrieved):
    ids, text = [], raw.strip()
    m = re.search(r"\n?\s*SOURCES:\s*(.*)$", text, re.I | re.S)
    if m:
        text = text[: m.start()].strip()
        valid = {c["id"] for c in retrieved}
        ids = [i.strip() for i in re.split(r"[,\s]+", m.group(1)) if i.strip() in valid]
    return text, ids

def _ungrounded_citations(text: str, retrieved: list[dict]) -> list[str]:
    """Return any 'Rule N(sub)' or '[CHUNK_ID]' citations in `text` absent from retrieved chunks."""
    by_rule = {}
    valid_ids = {c["id"] for c in retrieved}
    all_text = "\n".join(c["text"] for c in retrieved)
    for c in retrieved:
        if c.get("rule"):
            by_rule.setdefault(c["rule"].upper(), []).append(c["text"])
    bad = []
    for m in re.finditer(r"\[(R\d+[A-Z]*-\d+|X\d+)\]", text):
        if m.group(1) not in valid_ids:
            bad.append(m.group(0))
    for m in re.finditer(r"\bRule\s+(\d{1,3}[A-Z]{0,2})\s*\(([^)\s]{1,6})\)", text, re.I):
        rid, sub = m.group(1).upper(), m.group(2)
        pool = "\n".join(by_rule.get(rid, ()))
        if pool:
            if f"({sub})" not in pool and f"({sub.lower()})" not in pool.lower():
                bad.append(m.group(0))
        elif not re.search(rf"\brule\s+{re.escape(rid)}\b", all_text, re.I):
            bad.append(m.group(0))
    return list(dict.fromkeys(bad))

def default_translate(query: str) -> str:
    """Translate a non-English user query into concise English search keywords for CMVR retrieval."""
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    cfg = types.GenerateContentConfig(
        system_instruction=(
            "Translate the user's question about Indian Motor Vehicles Rules into concise, accurate English "
            "for document search. Preserve any Rule numbers or Form numbers. Output ONLY the English translation."
        ),
        max_output_tokens=120,
        thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
    )
    r = client.models.generate_content(model=config.GEMINI_MODEL, contents=query, config=cfg)
    return (r.text or "").strip() or query

class Engine:
    def __init__(self, kb=None, tracker=None, generate_fn=None, cache_path=None, api_key=None, translate_fn=None):
        self.kb = kb or get_kb()
        self.tracker = tracker or UsageTracker()
        self.generate = generate_fn or default_generate
        self.translate = translate_fn or (default_translate if self.generate is default_generate else None)
        self.cache_path = cache_path or config.CACHE_PATH
        self.api_key = config.GEMINI_API_KEY if api_key is None else api_key

    def ask(self, user_id: str, question: str, history=None, language: str = "Auto"):
        history = history or []
        q = " ".join((question or "").split())
        if not q:
            return _result("invalid", "Please type a question first.")
        if len(q) > config.MAX_QUESTION_CHARS:
            return _result("invalid", f"Please keep your question under {config.MAX_QUESTION_CHARS} characters.")
        model, s = config.GEMINI_MODEL, config.load_settings()

        follow = _is_followup(q, history)
        prev_q = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        retrieval_q = f"{prev_q} {q}" if follow else q

        needs_translate = _has_non_ascii_letters(retrieval_q)
        hits = [] if needs_translate else self.kb.search(retrieval_q)
        if not hits and (needs_translate or language not in ("Auto", "English")) and self.translate:
            if (msg := self.tracker.check_limits(user_id, s)):
                self.tracker.record(user_id, "blocked", model=model)
                return _result("limit", msg)
            if not self.api_key and self.generate is default_generate:
                self.tracker.record(user_id, "error", model=model)
                return _result("error", "The assistant isn't configured yet (missing API key). Please contact the administrator.")
            try:
                en_q = self.translate(retrieval_q)
                hits = self.kb.search(en_q)
            except Exception:
                hits = self.kb.search(retrieval_q)

        if not hits:
            self.tracker.record(user_id, "noresult", model=model)
            return _result("no_result", NO_INFO)

        key = None if follow else cache.make_key(q, model, [h["id"] for h in hits], language=language)
        if key and (c := cache.get(key, self.cache_path)):
            self.tracker.record(user_id, "cache", model=model)
            return _result("cached", c["text"], c["sources"], cached=True)

        if (msg := self.tracker.check_limits(user_id, s)):
            self.tracker.record(user_id, "blocked", model=model)
            return _result("limit", msg)
        if not self.api_key and self.generate is default_generate:
            self.tracker.record(user_id, "error", model=model)
            return _result("error", "The assistant isn't configured yet (missing API key). Please contact the administrator.")

        prompt = self._prompt(q, hits, history if follow else [], language=language)
        
        try:
            raw, in_t, out_t = self.generate(prompt)
        except Exception as e:
            logging.exception("Gemini API request failed")

            code = getattr(e, "code", None) or getattr(e, "status_code", None)

            if code == 429 or "RESOURCE_EXHAUSTED" in str(getattr(e, "status", "")):
                self.tracker.record(user_id, "quota", True, model=model)
                return _result(
                    "quota",
                    "The AI service is busy or its quota is used up right now. Please try again in a minute."
                )

            self.tracker.record(user_id, "error", True, model=model)
            return _result(
                "error",
                "Sorry, I couldn't reach the AI service. Please try again shortly."
            )

        self.tracker.record(user_id, "api", True, in_t, out_t, model)



        text, ids = _parse(raw or "", hits)
        if not text or text.startswith(NO_INFO[:40]):
            return _result("no_result", NO_INFO)
        if (bad := _ungrounded_citations(text, hits)):
            fix_prompt = (
                f"{prompt}\n\nIMPORTANT CORRECTION: Your previous draft cited {bad}, which do NOT exist "
                "in the supplied PDF excerpts. Rewrite the answer using ONLY Rules and sub-rules that literally "
                "appear in the supplied PDF excerpts, and end with SOURCES: <ids>."
            )
            try:
                raw2, in2, out2 = self.generate(fix_prompt)
                self.tracker.record(user_id, "api", True, in2, out2, model)
                t2, ids2 = _parse(raw2 or "", hits)
                if t2 and not _ungrounded_citations(t2, hits):
                    text, ids = t2, ids2
            except Exception:
                pass
        used = [h for h in hits if h["id"] in ids] or hits   # fall back to all retrieved hits if model omitted SOURCES
        sources = [{"id": h["id"], "label": h["label"], "title": h["title"], "chapter": h["chapter"],
                    "pages": h["page_start"] if h["page_start"] == h["page_end"] else f"{h['page_start']}-{h['page_end']}",
                    "excerpt": best_excerpt(h["text"], q), "cited_by_model": h["id"] in ids} for h in used]
        if key:
            cache.put(key, {"text": text, "sources": sources}, self.cache_path)
        return _result("ok", text, sources)

    @staticmethod
    def _prompt(q, hits, history, language: str = "Auto"):
        def _pg(h):
            return f"PDF page {h['page_start']}" if h["page_start"] == h["page_end"] else f"PDF pages {h['page_start']}-{h['page_end']}"
        ctx = "\n\n".join(f"[{h['id']}] ({h['label']}, {_pg(h)})\n{h['text']}" for h in hits)
        hist = ""
        if history:
            hist = "Earlier conversation (context only):\n" + "\n".join(
                f"{m['role'].upper()}: {m['content'][:300]}" for m in history[-2 * config.HISTORY_TURNS:]) + "\n\n"
        lang_note = ("Match the language of the user's question." if language == "Auto"
                     else f"Respond in {language}.")
        return f"{hist}Output language: {lang_note}\n\nPDF excerpts:\n{ctx}\n\nQuestion: {q}"
