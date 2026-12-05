"""Engine tests use a FAKE Gemini function: they verify our logic (limits, cache, errors,
source handling), NOT the quality of real Gemini answers."""
import pytest
from backend import config
from backend.ai_engine import Engine, NO_INFO
from backend.knowledge_base import KnowledgeBase
from backend.usage_tracker import UsageTracker

class Quota(Exception):
    code = 429
    status = "RESOURCE_EXHAUSTED"

@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase()

def make(kb, tmp_path, gen, **settings):
    config.SETTINGS_PATH = tmp_path / "settings.json"
    if settings:
        config.save_settings(settings)
    calls = []
    def g(prompt):
        calls.append(prompt)
        return gen(prompt)
    eng = Engine(kb, UsageTracker(tmp_path / "u.db"), g, tmp_path / "c.json", api_key="x")
    return eng, calls

def ok_gen(prompt):
    import re
    first = re.search(r"\[(R\d+[A-Z]*-\d+)\]", prompt).group(1)
    return f"Short answer.\nSOURCES: {first}, FAKE-99", 100, 20

def test_ok_answer_with_validated_sources(kb, tmp_path):
    eng, _ = make(kb, tmp_path, ok_gen)
    r = eng.ask("u1", "What is the minimum educational qualification for driving a transport vehicle?")
    assert r["status"] == "ok" and "SOURCES" not in r["text"]
    assert r["sources"] and all(s["id"] != "FAKE-99" for s in r["sources"])  # invented ids dropped
    assert all(s["pages"] for s in r["sources"])

def test_cache_avoids_second_api_call(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    q = "What documents are accepted as proof of age?"
    eng.ask("u1", q); r2 = eng.ask("u2", q.lower())
    assert len(calls) == 1 and r2["status"] == "cached"
    s = eng.tracker.summary(config.load_settings())
    assert s["cached"] == 1 and s["api_requests"] == 1 and s["input_tokens"] == 100

def test_empty_and_long_input(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    assert eng.ask("u", "   ")["status"] == "invalid"
    assert eng.ask("u", "x" * (config.MAX_QUESTION_CHARS + 100))["status"] == "invalid" and not calls

def test_out_of_scope_makes_no_api_call(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    r = eng.ask("u", "best pizza in Mumbai")
    assert r["status"] == "no_result" and r["text"] == NO_INFO and not calls

def test_model_says_insufficient(kb, tmp_path):
    eng, _ = make(kb, tmp_path, lambda p: (NO_INFO + "\nSOURCES: NONE", 50, 10))
    r = eng.ask("u", "What is the minimum educational qualification for driving a transport vehicle?")
    assert r["status"] == "no_result" and r["sources"] == []

def test_quota_error_friendly(kb, tmp_path):
    def boom(p): raise Quota("429")
    eng, _ = make(kb, tmp_path, boom)
    r = eng.ask("u", "What documents are accepted as proof of age?")
    assert r["status"] == "quota" and "Traceback" not in r["text"]
    assert eng.tracker.summary(config.load_settings())["quota_errors"] == 1

def test_network_error_hides_details(kb, tmp_path):
    def boom(p): raise ConnectionError("dns secret-host")
    eng, _ = make(kb, tmp_path, boom)
    r = eng.ask("u", "What documents are accepted as proof of age?")
    assert r["status"] == "error" and "secret-host" not in r["text"]

def test_per_user_limit_and_isolation(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen, per_user_per_hour=2, per_user_per_day=40, global_per_day=100)
    qs = ["What documents are accepted as proof of age?", "How do I renew my driving licence?",
          "What are the rules for tourist permits?"]
    assert [eng.ask("A", q)["status"] for q in qs] == ["ok", "ok", "limit"]
    assert eng.ask("B", qs[2])["status"] == "ok"      # other user unaffected

def test_global_limit(kb, tmp_path):
    eng, _ = make(kb, tmp_path, ok_gen, global_per_day=1, per_user_per_hour=9, per_user_per_day=9)
    assert eng.ask("A", "How do I renew my driving licence?")["status"] == "ok"
    assert eng.ask("B", "What are the rules for tourist permits?")["status"] == "limit"

def test_missing_api_key(kb, tmp_path):
    from backend import ai_engine
    config.SETTINGS_PATH = tmp_path / "s.json"
    eng = Engine(kb, UsageTracker(tmp_path / "u.db"), None, tmp_path / "c.json", api_key="")
    eng.generate = ai_engine.default_generate
    r = eng.ask("u", "What documents are accepted as proof of age?")
    assert r["status"] == "error" and "API key" in r["text"]

def test_follow_up_uses_history_not_cache(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    hist = [{"role": "user", "content": "How do I renew my driving licence?"},
            {"role": "assistant", "content": "Apply in Form 9."}]
    r = eng.ask("u", "What fee applies to it?", hist)
    assert "Earlier conversation" in calls[-1] and "renew" in calls[-1].lower()
    assert r["status"] == "ok"

def test_multilingual_translation_and_language_cache(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    eng.translate = lambda q: "What documents are required under Rule 14?"
    r_hi = eng.ask("u", "नियम 14 के तहत ड्राइविंग लाइसेंस के लिए कौन से दस्तावेज़ चाहिए?", language="Hindi (हिन्दी)")
    assert r_hi["status"] == "ok"
    assert "Output language: Respond in Hindi (हिन्दी)." in calls[-1]
    assert any(s["id"] == "R14-1" for s in r_hi["sources"])

    # Same question in different output language should not reuse the Hindi cache entry
    r_en = eng.ask("u", "What documents are required under Rule 14?", language="English")
    r_mr = eng.ask("u", "What documents are required under Rule 14?", language="Marathi (मराठी)")
    assert r_en["status"] == "ok" and r_mr["status"] == "ok"
    assert len(calls) == 3

def test_strict_grounding_no_invented_subrules(tmp_path):
    from backend.knowledge_base import KnowledgeBase
    from backend.ai_engine import SYSTEM, _ungrounded_citations
    fake_kb = KnowledgeBase(chunks=[{
        "id": "R16-1", "rule": "16", "label": "Rule 16", "title": "Form of driving licence",
        "chapter": "Chapter II", "page_start": 31, "page_end": 31,
        "text": "Rule 16. Form of driving licence\n(1) Every driving licence shall be in Form 6.\n(2) Smart Card shall be in Form 7.",
    }])
    assert "Never invent or assume sub-rules" in SYSTEM
    assert _ungrounded_citations("See Rule 16(3) and Rule 16(1).", fake_kb.chunks) == ["Rule 16(3)"]
    assert _ungrounded_citations("See [R18-3] and [R16-1].", fake_kb.chunks) == ["[R18-3]"]

    # Simulate model inventing Rule 16(3) on first call, then correcting on grounded retry
    responses = iter([
        ("Rule 16(1) uses Form 6, Rule 16(2) uses Form 7, and Rule 16(3) mandates Form 7.\nSOURCES: R16-1", 50, 20),
        ("Rule 16(1) uses Form 6 and Rule 16(2) uses Form 7.\nSOURCES: R16-1", 50, 15),
    ])
    eng, calls = make(fake_kb, tmp_path, lambda p: next(responses))
    r = eng.ask("u", "Explain Rule 16")
    assert r["status"] == "ok" and len(calls) == 2
    assert "Rule 16(3)" not in r["text"]
    assert "Rule 16(1)" in r["text"] and "Rule 16(2)" in r["text"]

def test_rule_10_vs_14_medical_certificate_context(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    r = eng.ask("u", "Compare Rule 10 and Rule 14, especially the medical certificate requirements.")
    assert r["status"] == "ok"
    prompt = calls[-1]
    assert "Rule 5. Medical certificate" in prompt
    assert "other than a transport vehicle shall be accompanied by a self- declaration as to the physical fitness as in Form 1" in prompt
    assert "Rule 6. Exemption from production of medical certificate" in prompt
    assert "Rule 10. Application for learner" in prompt
    assert "Rule 14. Application for a driving licence" in prompt

def test_rule_18_and_51_grounding_instructions(kb, tmp_path):
    eng, calls = make(kb, tmp_path, ok_gen)
    r18 = eng.ask("u", "Explain the renewal medical certificate wording under Rule 18 and Rule 5.")
    assert r18["status"] == "ok"
    assert "Rule 18. Renewal of driving licence" in calls[-1]
    assert "Rule 5. Medical certificate" in calls[-1]
    assert "Rule 6. Exemption from production of medical certificate" in calls[-1]

    r51 = eng.ask("u", "What are the dimensions of a car number plate registration mark?")
    assert r51["status"] == "ok"
    assert "Rule 51. Size of letters and numerals of the registration mark" in calls[-1]
