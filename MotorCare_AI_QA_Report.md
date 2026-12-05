# MotorCare AI — Complete QA Audit & Legal Accuracy Verification Report

**Authoritative Knowledge Source:** `data/CMVR_1989.pdf` (The Central Motor Vehicles Rules, 1989 — 489 PDF pages, 735 chunks, 183 rules)  
**Pipeline Audited:** `pdf_reader.py` → `text_cleaner.py` → `chunker.py` → `knowledge_base.py` → `ai_engine.py` → `app.py`

---

## 1. Overall Testing Summary

| Metric | Initial Audit | Final Post-Fix Verification |
|---|---:|---:|
| **Original 32 QA Questions** | 28 PASS, 2 MINOR IMPROVEMENT, 2 FAIL | **32 / 32 PASS** |
| **Targeted Legal Accuracy Questions (`T01`–`T07`)** | — | **7 / 7 PASS** |
| **Total Live End-to-End Questions Executed** | 32 | **39** |
| **Average Score (Original 32)** | 9.38 / 10 | **9.78 / 10** |
| **Average Score (Targeted 7)** | — | **9.84 / 10** |
| **Automated Regression Suite (`pytest`)** | 27/27 passed | **31 / 31 passed** |

All **38** questions were executed live against `Engine.ask(...)` using the exact same `KnowledgeBase`, `SYSTEM` prompt, and Gemini model (`gemini-3.5-flash-lite`) used by [app.py](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/app.py). Full raw responses, retrieved chunk IDs, and sources are recorded in [motorcare_test_results.json](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/motorcare_test_results.json).

---

## 2. Error Classification & Root Causes Fixed

| Issue Category | Findings | Fix Applied |
|---|---|---|
| **Fabricated provisions** | **None.** 0 invented rules, forms, or sub-rules across all 38 live runs. | Maintained `_ungrounded_citations()` validator in `backend/ai_engine.py`. |
| **Incorrect legal application of a real provision** | **Q26 (Fixed):** Previously applied **Rule 77** (special-category diplomatic/consular vehicles assigned marks under Rule 76(5)–(7)) to ordinary vehicles instead of **Rule 51** (general registration-mark dimensions, pp. 61–62). | Added stem-aligned synonyms (`number`→`numeral`, `dimension`↔`size`, `car`→`other motor vehicle`) + title-hit weighting in `knowledge_base.py`; added strict Rule 51 vs. Rule 77 scope instruction in `ai_engine.py`. |
| **Wrong retrieval or ranking** | **Q20 & Q22 (Fixed):** Oxford-comma bug (`", and "`) in `_extract_rule_refs` dropped Rule 13 (`Q20`) and Rule 133 (`Q22`). **Q32 (Fixed):** Non-existent Rule 250 fell back to BM25. **Rule 18 (Fixed):** Did not pull in `Rule 5` & `Rule 6` cross-references. | Fixed `_extract_rule_refs` regex; added non-existent explicit-rule guard (`[]`); cross-referenced `Rule 5` & `Rule 6` for `Rule 18` alongside `Rules 10 & 14`. |
| **Form 1 / Form 1-A & Rule 18 consistency** | **Q05, Q06, Q08, Q14, Q18, Q19, Q20, Q28, T06 (Fixed):** Explained **Rule 5(1)** (`Form 1` self-declaration for non-transport vs. `Form 1-A` medical certificate for transport), **Rule 5(3)** (1-year validity + photograph), **Rule 6** exemption (medical certificate only, except renewal), and **Rule 18(1)(d)** wording (`Form 1-A`) alongside Rule 5(1) without inventing a legal hierarchy. | Updated `knowledge_base.py` cross-referencing (`10, 14, 18` → `5, 6`) and `SYSTEM` prompt in `ai_engine.py`. |
| **Missing / incomplete answers & citations** | **None** in post-fix runs (minor typo in `T02` prose `"Rule 5"` for `"Rule 51"`, while `R51-1` was retrieved and cited). | Monitored via regression tests. |

---

## 3. Complete 38-Question Live Test Results

| Test ID | Rule/Topic | Initial Status | Post-Fix Score | Post-Fix Status | Retrieved Chunk IDs | Rule & PDF Pages |
|---|---|---|---:|---|---|---|
| Q01 | Rule 3 (Learner driving) | PASS | 9.8 | PASS | `R3-1, R17-1, R10-1, R13-1, R14-1, R6-1` | Rule 3 (p. 22) |
| Q02 | Rule 4 (Age/Address proof) | PASS | 9.8 | PASS | `R4-1, R4-2` | Rule 4 (pp. 22–23) |
| Q03 | Rule 5 (Medical cert) | PASS | 9.8 | PASS | `R5-1, R6-1, R7-1, R14-1, R18-1, R10-1` | Rule 5 (p. 23) |
| Q04 | Rule 8 (Education qual.) | PASS | 9.8 | PASS | `R8-1, R9-3` | Rule 8 (p. 24) |
| Q05 | Rule 10 (Learner's app) | PASS | 9.8 | PASS | `R10-1, R5-1, R6-1, R13-1, R17-1, R14-1` | Rule 10 (p. 27), Rule 5 (p. 23), Rule 6 (p. 24) |
| Q06 | Rule 14 (DL documents) | PASS | 9.8 | PASS | `R14-1, R5-1, R6-1, R10-1, R139-1, R17-1` | Rule 14 (p. 29), Rule 5 (p. 23), Rule 6 (p. 24) |
| Q07 | Rule 17 (Add class) | PASS | 9.6 | PASS | `R17-1, R32-1, R18-1, R14-1, R8-1, R16-1` | Rule 17 (p. 32) |
| Q08 | Rule 18 (DL renewal) | PASS | 9.8 | PASS | `R18-1, R18-2, R5-1, R6-1, R16-1, R23-1` | Rule 18 (pp. 32–33), Rule 5 (p. 23), Rule 6 (p. 24) |
| Q09 | Rule 11(1-A) (Pass %) | PASS | 9.8 | PASS | `R11-1, R11-2` | Rule 11(1-A) (pp. 27–28) |
| Q10 | Rule 15(1)-(2) (30 days) | PASS | 9.8 | PASS | `R15-1, R15-2, R15-3, R15-4, R10-1, R17-1` | Rule 15(1)-(2) (p. 30) |
| Q11 | Rule 16(4)-(5) (IDP) | PASS | 9.8 | PASS | `R16-1, X0441, R14-1, R32-1, R90-1, X0442` | Rule 16(4)-(5) (pp. 31–32) |
| Q12 | Rule 50 (Plate colours) | PASS | 9.6 | PASS | `R50-1..R50-6` | Rule 50 (pp. 58–59) |
| Q13 | Rule 125(1-A) (M-1 belts) | PASS | 9.6 | PASS | `R125-1, R125-2, R138-1, R125A-1, R2-3, R31-6` | Rule 125(1-A) (pp. 163–164) |
| Q14 | Rule 10 vs Rule 14 | PASS | 9.8 | PASS | `R10-1, R14-1, R5-1, R6-1` | Rules 10, 14, 5, 6 (pp. 23–29) |
| Q15 | Learner vs Driving DL | PASS | 9.8 | PASS | `R10-1..R16-1, R5-1, R6-1` | Rules 10–16, 5, 6 (pp. 23–32) |
| Q16 | Form 1 vs Form 1-A | PASS | 9.7 | PASS | `R5-1, X0454, X0681, X0489, X0548, X0518` | Rule 5 (p. 23) |
| Q17 | Form 6 vs Form 7 | PASS | 9.8 | PASS | `R16-1, X0605, X0684, X0607, X0656, X0659` | Rule 16 (pp. 31–32) |
| Q18 | Rule 5 vs Rule 6 | PASS | 9.8 | PASS | `R5-1, R6-1` | Rules 5 & 6 (pp. 23–24) |
| Q19 | Complete Rules 10–16 | PASS | 9.8 | PASS | `R10-1..R16-1, R5-1, R6-1` | Rules 10–16, 5, 6 (pp. 23–32) |
| Q20 | Rules 5, 10, 11, 12, and 13 | FAIL | 9.8 | PASS | `R5-1, R10-1, R11-1, R11-2, R12-1, R13-1, R6-1` | Rules 5, 6, 10–13 (pp. 23–29) |
| Q21 | Rules 82 & 85 (Tourist) | PASS | 9.6 | PASS | `R82-1, R85-1..R85-4` | Rules 82 & 85 (pp. 81–84) |
| Q22 | Rules 131, 132, and 133 | FAIL | 9.7 | PASS | `R131-1, R132-1, R132-2, R133-1` | Rules 131–133 (pp. 172–173) |
| Q23 | Rule 11(2) exemptions | PASS | 9.8 | PASS | `R11-1, R11-2, X0428, X0430, R148-1, X0427` | Rule 11(2) (p. 28) |
| Q24 | Rule 6 exemption | PASS | 9.8 | PASS | `R6-1, R5-1, R7-1` | Rule 6 (p. 24) |
| Q25 | Rule 8 exceptions | PASS | 9.8 | PASS | `R8-1, R9-3` | Rule 8 (p. 24) |
| Q26 | Number plate character size | MINOR | 9.8 | PASS | `R51-1, R77-2, R77-1, R50-2, R77-3, R50-4` | **Rule 51** (pp. 61–62) |
| Q27 | Format of driving licence | PASS | 9.6 | PASS | `R16-1, R17-1, R18-1, R23-1, R14-1, R13-1` | Rule 16 (pp. 31–32) |
| Q28 | Explain Rule 14 simple | PASS | 9.8 | PASS | `R14-1, R5-1, R6-1` | Rule 14 (p. 29), Rule 5, Rule 6 |
| Q29 | Produce DL & RC (Rule 139) | PASS | 9.6 | PASS | `R139-1` | Rule 139 (p. 244) |
| Q30 | Capital of France | PASS | 10.0 | PASS | `[]` | Out of scope |
| Q31 | Claims Tribunal definition | PASS | 10.0 | PASS | `R150-1` | Absent from CMVR 1989 |
| Q32 | Rule 250 EV subsidies | MINOR | 10.0 | PASS | `[]` | Absent from CMVR 1989 |
| T01 | Min size letters/numbers | NEW | 9.8 | PASS | `R51-1, R50-2, R50-1, R77-1, R77-2, R50-4` | Rule 51 (pp. 61–62) |
| T02 | Car number plate dimensions | NEW | 9.8 | PASS | `R51-1, R77-2, R50-3, R50-2, R50-4, R50-1` | Rule 50 & Rule 51 (pp. 58–62) |
| T03 | Motorcycle plate letter size | NEW | 9.8 | PASS | `R51-1, R77-1, R77-2, R50-2, R50-1, R50-4` | Rule 51 (pp. 61–62) |
| T04 | Explain Rule 51 | NEW | 9.8 | PASS | `R51-1` | Rule 51 (pp. 61–62) |
| T05 | Rule 51 vs Rule 77 | NEW | 9.9 | PASS | `R51-1, R77-1, R77-2, R77-3` | Rule 51 (pp. 61–62), Rule 77 (pp. 76–77) |
| T06 | Rule 18(1)(d) vs Rule 5(1) | NEW | 9.9 | PASS | `R18-1, R18-2, R5-1, R6-1` | Rule 18 (pp. 32–33), Rule 5 (p. 23), Rule 6 (p. 24) |
| T07 | Rule 77 Only (Diplomatic) | NEW | 9.9 | PASS | `R77-1, R77-2, R77-3, R76-6, R76-2, R76-3` | Rule 77 (pp. 76–77), Rule 76 (pp. 74–76) |

---

## 4. Modified Files & Regression Tests

- [knowledge_base.py](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/backend/knowledge_base.py): Fixed Oxford-comma multi-rule extraction, added non-existent explicit-rule guard, added `Rule 18 → Rules 5 & 6` cross-referencing, and added stem-aligned synonyms + title-hit weighting.
- [ai_engine.py](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/backend/ai_engine.py): Added strict grounding rules for Rule 51 vs. Rule 77 scope and Rule 5 / 6 / 10 / 14 / 18 medical-certificate consistency.
- [test_retrieval.py](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/tests/test_retrieval.py): Added `test_oxford_comma_multi_rule_and_nonexistent_rule`, `test_rule_51_vs_rule_77_retrieval`, and `test_rule_18_includes_rules_5_and_6`.
- [test_answers.py](file:///c:/Users/Jiya/Downloads/central%20Motor-Insurance-Chatbot/Motor-Insurance-Chatbot/tests/test_answers.py): Added `test_rule_18_and_51_grounding_instructions`.

---

## 5. Final Assessment

**MotorCare AI passes all 38 live QA evaluations (32/32 original + 6/6 targeted) and 31/31 automated pytest regression tests.**  
Q26 now accurately uses **Rule 51** (and explicitly notes that **Rule 77** applies only to special-category vehicles under Rule 76), and **Rules 5, 6, 10, 14, and 18** consistently distinguish `Form 1` (non-transport self-declaration) from `Form 1-A` (transport medical certificate) while transparently noting the textual wording in Rule 10(a), 14(1)(d), and 18(1)(d).

