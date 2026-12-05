# MotorCare AI — PDF chatbot for the Central Motor Vehicles Rules, 1989

Streamlit + BM25 retrieval + Gemini (google-genai). Answers come only from `data/CMVR_1989.pdf`
and every answer has a **View Sources** panel (rule, chunk id, PDF page, excerpt).

> The document is the **Central Motor Vehicles Rules, 1989** (organised in numbered *Rules*, mainly
> licensing, registration, permits, vehicle standards, Chapter VII insurance procedure). It is NOT the
> Motor Vehicles Act 1988, so Sections 145–147 are not in it. It does not describe premiums or insurer policies.

## 1. Setup (Windows PowerShell)
```powershell
cd Motor-Insurance-Chatbot
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt
copy .env.example .env
notepad .env                         # set GEMINI_API_KEY and ADMIN_PASSWORD
```
Get a key at https://aistudio.google.com/apikey. `.env` is git-ignored; the key never reaches the browser.

## 2. Process the PDF (already done once; re-run if you change the PDF)
```powershell
python build_knowledge.py
```
Writes `data/policy_text.txt` (raw), `data/cleaned_policy.txt`, `data/policy_chunks.json`.

## 3. Run
```powershell
python -m streamlit run app.py
```
Admin dashboard: open `http://localhost:8501/?page=admin` (needs `ADMIN_PASSWORD`; disabled if empty).

## 4. Tests
```powershell
python -m pytest -q tests
```
Engine tests use a *fake* Gemini function, so they check our logic, not real answer quality.
After adding your key, try the questions in the table below and judge the answers yourself.

| Try | Expect |
|---|---|
| What documents are accepted as proof of age and address? | Rule 4 |
| What is the minimum educational qualification for driving a transport vehicle? | Rule 7 |
| Explain rule 5 | Rule 5 (medical certificate) |
| How big should the number plate characters be? | Rule 51 |
| What is the capital of France? | "I couldn't find sufficient information…", no API call |

## 5. Cost control and limits
Top 4 chunks only · ~40–80 word answers (prompted; max 350 output tokens) · history sent only for follow-ups ·
repeat questions served from `data/answer_cache.json` (7 days) · per-user/hour, per-user/day and global/day caps
(editable in the admin page) · 429s shown as friendly messages. **Rate limits** are Google's caps (calls refused);
**billing** is what you pay on a paid tier. The free tier is limited, not unlimited. Dashboard cost is an *estimate*
(reported tokens × prices you configure), never a bill.

## 6. Known limitations
- ~17 rule headings (e.g. Rule 8, 62, 82) were not detected as separate chunks; their text is still searchable inside neighbouring chunks.
- Amendment footnotes (G.S.R. notices) are removed from the searchable text. Tables are flattened.
- A "user" is a browser session (random id). Refreshing creates a new user, so per-user limits are soft; the global daily cap is the real budget guard.
- Chat history lives in memory and is lost on restart.
- Page numbers are physical PDF pages, not the printed numbers.

## 7. Production needs
Real login (OAuth/SSO) so limits follow a person; a database (Postgres/Redis) for chats, usage and cache;
HTTPS reverse proxy; secrets manager; per-IP rate limiting; log rotation; monitoring/alerts on spend; a billing budget alert in Google Cloud.

## Troubleshooting
- *Knowledge base not built* → `python build_knowledge.py`
- *Missing API key message* → check `.env` is in the project root, restart Streamlit.
- *Quota message* → wait, lower usage, or enable billing/another model via `GEMINI_MODEL`.
- *Port in use* → `python -m streamlit run app.py --server.port 8502`
