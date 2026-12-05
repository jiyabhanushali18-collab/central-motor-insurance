import pytest
from backend import config
from backend.knowledge_base import KnowledgeBase

@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase()

def rules(kb, q):
    return [h["rule"] for h in kb.search(q)]

def test_direct_fact_proof_of_age(kb):
    assert "4" in rules(kb, "What documents are accepted as proof of age and address?")

def test_education_qualification(kb):
    assert "8" in rules(kb, "What is the minimum educational qualification for driving a transport vehicle?")

def test_section_specific_rule_pinned(kb):
    h = kb.search("Explain rule 5")
    assert h and h[0]["rule"] == "5" and len(h) == 1

def test_different_wording_same_provision(kb):
    a = rules(kb, "size of registration mark letters")
    b = rules(kb, "how big should the number plate characters be")
    assert "51" in a and ("51" in b or "50" in b)

def test_follow_up_style_short_query(kb):
    assert kb.search("renewal of driving licence")

def test_out_of_scope_returns_nothing(kb):
    assert kb.search("best pizza in Mumbai") == []
    assert kb.search("What is the capital of France?") == []

def test_top_k_and_metadata(kb):
    hits = kb.search("tourist permits")
    assert 1 <= len(hits) <= config.TOP_K
    for h in hits:
        assert h["id"] and h["page_start"] >= 1 and h["text"]

def test_page_numbers_valid(kb):
    assert all(1 <= c["page_start"] <= c["page_end"] <= 489 for c in kb.chunks)

def test_chunk_size_and_unique_ids(kb):
    ids = [c["id"] for c in kb.chunks]
    assert len(ids) == len(set(ids))
    assert max(len(c["text"]) for c in kb.chunks) <= 1900

def test_rules_10_to_16_present_with_accurate_pages(kb):
    expected_pages = {"10": 27, "11": 27, "12": 28, "13": 28, "14": 29, "15": 30, "16": 31}
    for r, p in expected_pages.items():
        cs = [c for c in kb.chunks if c["rule"] == r]
        assert cs, f"Rule {r} missing from chunks"
        assert cs[0]["page_start"] == p

def test_cmvr_8_questions_retrieval(kb):
    # Test 1: Procedure for obtaining a driving licence
    r1 = rules(kb, "What is the procedure for obtaining a driving licence under the Central Motor Vehicles Rules, 1989?")
    assert "10" in r1 and "14" in r1

    # Test 2: Documents required under Rule 14
    hits2 = kb.search("What documents are required when applying for a driving licence under Rule 14?")
    assert hits2 and hits2[0]["rule"] == "14"
    t2 = hits2[0]["text"]
    for kw in ("Form 4", "learner", "rule 32", "photograph", "Form 1-A", "Form 5", "proof of residence", "proof of age"):
        assert kw.lower() in t2.lower()

    # Test 3: Preliminary test for learner's licence
    hits3 = kb.search("What is the preliminary test for obtaining a learner's licence?")
    assert "11" in [h["rule"] for h in hits3]
    assert any("traffic signs" in h["text"].lower() for h in hits3 if h["rule"] == "11")

    # Test 4: 30 days holding learner's licence before driving competence test
    hits4 = kb.search("How many days must an applicant hold a learner's licence before appearing for the driving competence test?")
    assert hits4 and hits4[0]["rule"] == "15"
    assert "thirty days" in hits4[0]["text"].lower()

    # Test 5: Requirements for issuing a learner's licence
    r5 = rules(kb, "What are the requirements for issuing a learner's licence?")
    assert "10" in r5 and "13" in r5

    # Test 6: Format of a driving licence
    hits6 = kb.search("What is the format of a driving licence?")
    assert hits6 and hits6[0]["rule"] == "16"
    assert "Form 6" in hits6[0]["text"]

    # Test 7: Explain Rule 14 in simple language (tests Rule + two-letter word bug)
    hits7 = kb.search("Explain Rule 14 in simple language.")
    assert hits7 and hits7[0]["rule"] == "14"

    # Test 8: What does Rule 15 say about the driving test?
    hits8 = kb.search("What does Rule 15 say about the driving test?")
    assert [h["rule"] for h in hits8[:4]] == ["15", "15", "15", "15"]

    # Additional: Rule 10 explicit query
    hits10 = kb.search("Explain the requirements of Rule 10.")
    assert hits10 and hits10[0]["rule"] == "10"

    # Multi-rule range query: Rules 10 to 16 must return all 11 chunks R10-1..R16-1
    hits_range = kb.search("Explain the complete procedure for obtaining a driving licence under Rules 10 to 16")
    ids_range = [h["id"] for h in hits_range]
    for expected_id in ("R10-1", "R11-1", "R11-2", "R12-1", "R13-1", "R14-1", "R15-1", "R15-2", "R15-3", "R15-4", "R16-1"):
        assert expected_id in ids_range

def test_rule_16_matches_pdf_pages_31_32(kb):
    r16 = [c for c in kb.chunks if c["rule"] == "16"]
    assert len(r16) == 1
    assert r16[0]["page_start"] == 31 and r16[0]["page_end"] == 32
    txt = r16[0]["text"]
    for marker in ("(1)", "(2)", "(3)", "(4)", "(5)", "Form 6", "Form 7", "Form 6-A"):
        assert marker in txt

def test_rule_10_vs_14_includes_rules_5_and_6(kb):
    hits = kb.search("Compare Rule 10 and Rule 14, including the medical certificate requirements.")
    rids = [h["rule"] for h in hits]
    for r in ("10", "14", "5", "6"):
        assert r in rids

def test_oxford_comma_multi_rule_and_nonexistent_rule(kb):
    r_learner = rules(kb, "What are the requirements for issuing a learner's licence across Rules 5, 10, 11, 12, and 13?")
    for r in ("5", "10", "11", "12", "13"):
        assert r in r_learner

    r_haz = rules(kb, "What are the responsibilities of the consignor, transporter, and driver for dangerous or hazardous goods under Rules 131, 132, and 133?")
    for r in ("131", "132", "133"):
        assert r in r_haz

    assert kb.search("What does Rule 250 say about electric vehicle subsidies?") == []
    plate_rules = rules(kb, "How big should the number plate characters be?")
    assert "51" in plate_rules

def test_rule_51_vs_rule_77_retrieval(kb):
    for q in (
        "How big should the number plate characters be?",
        "What is the minimum size of letters and numbers on a vehicle registration plate?",
        "What are the dimensions of a car number plate registration mark?",
        "What is the required size for motorcycle number plate letters?",
        "Explain Rule 51.",
    ):
        assert "51" in rules(kb, q), f"Rule 51 missing for: {q}"

    diff = rules(kb, "What is the difference between Rules 51 and 77?")
    assert "51" in diff and "77" in diff

    q26_hits = kb.search("How big should the number plate characters be?")
    assert q26_hits[0]["id"] == "R51-1"

    dip = rules(kb, "What are the registration mark requirements for a diplomatic or consular vehicle under Rule 77?")
    assert dip[:3] == ["77", "77", "77"]

def test_rule_18_includes_rules_5_and_6(kb):
    hits = kb.search("What are the medical certificate requirements for renewing a driving licence under Rule 18?")
    rids = [h["rule"] for h in hits]
    for r in ("18", "5", "6"):
        assert r in rids
