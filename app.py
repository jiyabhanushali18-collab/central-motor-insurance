"""MotorCare AI - Streamlit front end. All secrets/limits live in the backend modules."""
import hmac, json, uuid
import streamlit as st
from backend import config
from backend.ai_engine import Engine, SUPPORTED_LANGUAGES, get_kb
from backend.i18n import get_ui_strings, translate_text
from backend.usage_tracker import UsageTracker

st.set_page_config(page_title="MotorCare AI", page_icon="🚗", layout="wide")

CSS = """<style>
.stApp{background:radial-gradient(1200px 600px at 10% -10%,#2a1b5e55,transparent),linear-gradient(160deg,#0b1020,#0e1530 60%,#12102e);}
[data-testid=stSidebar]{background:rgba(19,26,51,.72);backdrop-filter:blur(14px);border-right:1px solid #8b5cf633;}
.brand{font-size:1.5rem;font-weight:700;background:linear-gradient(90deg,#c4b5fd,#8b5cf6);-webkit-background-clip:text;color:transparent;}
.glass{background:rgba(255,255,255,.05);border:1px solid rgba(139,92,246,.25);border-radius:18px;padding:16px 20px;backdrop-filter:blur(12px);}
[data-testid=stChatMessage]{background:rgba(255,255,255,.045);border:1px solid rgba(139,92,246,.18);border-radius:20px;padding:14px 18px;margin-bottom:10px;}
.stButton>button{border-radius:14px;border:1px solid #8b5cf655;background:rgba(139,92,246,.12);color:#e8eaf6;}
.stButton>button:hover{border-color:#a78bfa;background:rgba(139,92,246,.28);}
[data-testid=stChatInput]{border-radius:18px;}
.small{color:#9aa3c7;font-size:.82rem;}
</style>"""
st.markdown(CSS, unsafe_allow_html=True)

@st.cache_resource
def services():
    kb = get_kb()
    tracker = UsageTracker()
    return kb, tracker, Engine(kb, tracker)

def init_state():
    ss = st.session_state
    ss.setdefault("uid", uuid.uuid4().hex)          # per-browser-session identity (see README for production auth)
    if "chats" not in ss:
        cid = uuid.uuid4().hex[:8]
        ss.chats, ss.current = {cid: {"title": "New chat", "messages": []}}, cid
    ss.setdefault("pending", None)

def _copy_button(text: str, idx: int):
    payload = json.dumps(text).replace("</", "<\\/")
    st.html(
        f"""<div style="display:flex;justify-content:flex-end;margin:-4px 0 4px 0;">
          <button type="button" title="Copy" style="cursor:pointer;background:rgba(139,92,246,.14);border:1px solid rgba(139,92,246,.35);color:#c4b5fd;border-radius:8px;padding:3px 9px;font-size:13px;line-height:1.2;">📋</button>
        </div>
        <script type="application/json">{payload}</script>
        <script>
          (() => {{
            const s = document.currentScript;
            const dataEl = s && s.previousElementSibling;
            const wrap = dataEl && dataEl.previousElementSibling;
            const btn = wrap && wrap.querySelector("button");
            if (!btn || !dataEl || btn.dataset.bound) return;
            btn.dataset.bound = "1";
            const txt = JSON.parse(dataEl.textContent);
            btn.addEventListener("click", async () => {{
              let ok = false;
              if (navigator.clipboard && window.isSecureContext) {{
                try {{ await navigator.clipboard.writeText(txt); ok = true; }} catch (e) {{}}
              }}
              if (!ok) {{
                const a = document.createElement("textarea");
                a.value = txt;
                a.setAttribute("readonly", "");
                a.style.cssText = "position:fixed;left:-9999px;top:0;";
                document.body.appendChild(a);
                a.focus();
                a.select();
                a.setSelectionRange(0, txt.length);
                try {{ ok = document.execCommand("copy"); }} catch (e) {{}}
                a.remove();
              }}
              btn.textContent = ok ? "✓" : "!";
              setTimeout(() => {{ btn.textContent = "📋"; }}, 1400);
            }});
          }})();
        </script>""",
        unsafe_allow_javascript=True,
    )

def render_message(m, i, ui, lang):
    content = m["content"] if m.get("lang") == lang or lang in ("Auto", "English") else translate_text(m["content"], lang)
    with st.chat_message(m["role"], avatar="🧑" if m["role"] == "user" else "🚗"):
        st.markdown(content)
        if m["role"] == "assistant" and m.get("status") in ("ok", "cached"):
            _copy_button(content, i)
            with st.expander(ui["view_sources"]):
                for s in m.get("sources", []):
                    st.markdown(f"**{s['label']}** · chunk `{s['id']}` · {ui['pdf_page']} {s['pages']}  \n"
                                f"<span class='small'>{s['chapter']}</span>", unsafe_allow_html=True)
                    st.caption(s["excerpt"])
                st.caption(ui["page_note"])

def sidebar(ui, lang):
    ss = st.session_state
    with st.sidebar:
        st.markdown(f"<div class='brand'>🚗 MotorCare AI</div><div class='small'>{ui['subtitle']}</div>", unsafe_allow_html=True)
        if st.button(ui["new_chat_btn"], width='stretch'):
            cid = uuid.uuid4().hex[:8]
            ss.chats[cid] = {"title": "New chat", "messages": []}; ss.current = cid; st.rerun()
        if st.button(ui["clear_chat_btn"], width='stretch'):
            ss.chats[ss.current] = {"title": "New chat", "messages": []}; st.rerun()
        st.markdown(f"**{ui['language_label']}**")
        st.selectbox("Response language", SUPPORTED_LANGUAGES, key="lang", label_visibility="collapsed")
        st.markdown(f"**{ui['chat_history']}**")
        for cid, c in reversed(list(ss.chats.items())):
            raw_title = ui["new_chat_title"] if c["title"] == "New chat" else (
                c["title"] if lang in ("Auto", "English") else translate_text(c["title"], lang)
            )
            label = ("● " if cid == ss.current else "") + raw_title[:34]
            if st.button(label, key=f"h{cid}", width='stretch'):
                ss.current = cid; st.rerun()

def chat_page():
    _, _, engine = services()
    init_state()
    ss = st.session_state
    lang = ss.get("lang", "Auto")
    ui = get_ui_strings(lang)
    sidebar(ui, lang)
    chat = ss.chats[ss.current]
    if not chat["messages"]:
        st.markdown(f"<div class='glass'><h3>{ui['welcome_title']}</h3>{ui['welcome_body']}</div>", unsafe_allow_html=True)
        st.markdown("&nbsp;")
        cols = st.columns(2)
        for i, q in enumerate(ui["suggested"]):
            if cols[i % 2].button(q, key=f"s{i}", width='stretch'):
                ss.pending = q; st.rerun()
    for i, m in enumerate(chat["messages"]):
        render_message(m, i, ui, lang)
    typed = st.chat_input(ui["input_placeholder"], max_chars=config.MAX_QUESTION_CHARS)
    question, ss.pending = typed or ss.pending, None
    if question:
        history = [{"role": m["role"], "content": m["content"]} for m in chat["messages"] if m.get("status") in (None, "ok", "cached")]
        chat["messages"].append({"role": "user", "content": question, "lang": lang})
        if chat["title"] == "New chat":
            chat["title"] = question[:40]
        with st.chat_message("user", avatar="🧑"):
            st.markdown(question)
        with st.chat_message("assistant", avatar="🚗"):
            with st.spinner(ui["spinner"]):
                r = engine.ask(ss.uid, question, history, language=lang)
        chat["messages"].append({"role": "assistant", "content": r["text"], "status": r["status"], "sources": r["sources"], "lang": lang})
        st.rerun()

def admin_page():
    st.markdown("<div class='brand'>MotorCare AI · Admin</div>", unsafe_allow_html=True)
    if not config.ADMIN_PASSWORD:
        st.error("Admin dashboard is disabled. Set ADMIN_PASSWORD in .env and restart."); return
    if not st.session_state.get("admin_ok"):
        pw = st.text_input("Admin password", type="password")
        if pw:
            if hmac.compare_digest(pw.encode(), config.ADMIN_PASSWORD.encode()):
                st.session_state.admin_ok = True; st.rerun()
            else:
                st.error("Incorrect password.")
        return
    _, tracker, _ = services(); s = config.load_settings(); u = tracker.summary(s)
    st.subheader("Provider-reported usage (from Gemini responses)")
    a = st.columns(4)
    a[0].metric("Questions asked", u["questions"]); a[1].metric("Gemini API requests", u["api_requests"])
    a[2].metric("Input tokens", f"{u['input_tokens']:,}"); a[3].metric("Output tokens", f"{u['output_tokens']:,}")
    b = st.columns(4)
    b[0].metric("Cached answers", u["cached"]); b[1].metric("Failed requests", u["failed"])
    b[2].metric("Quota (429) errors", u["quota_errors"]); b[3].metric("Blocked by our limits", u["blocked_by_limits"])
    st.subheader("Estimated cost (calculated, NOT a bill)")
    st.metric("Estimated API cost (USD)", f"${u['est_cost_usd']:.4f}")
    st.caption("= reported tokens × the prices below. Prices are your own settings; check Google's current pricing page. "
               f"{u['requests_with_reported_tokens']} of {u['api_requests']} requests reported token counts.")
    st.subheader("Usage by date (UTC)")
    rows = tracker.by_date()
    st.dataframe([{"Date": r[0], "Questions": r[1], "API requests": r[2] or 0, "Cached": r[3] or 0,
                   "Input tokens": r[4] or 0, "Output tokens": r[5] or 0, "Errors": r[6] or 0} for r in rows], width='stretch')
    st.subheader("Limits & price settings")
    with st.form("limits"):
        c = st.columns(3)
        v = {"per_user_per_hour": c[0].number_input("Per user / hour", 1, 1000, int(s["per_user_per_hour"])),
             "per_user_per_day": c[1].number_input("Per user / day", 1, 10000, int(s["per_user_per_day"])),
             "global_per_day": c[2].number_input("All users / day", 1, 1000000, int(s["global_per_day"])),
             "price_in_per_million_usd": c[0].number_input("USD per 1M input tokens", 0.0, 100.0, float(s["price_in_per_million_usd"])),
             "price_out_per_million_usd": c[1].number_input("USD per 1M output tokens", 0.0, 100.0, float(s["price_out_per_million_usd"]))}
        if st.form_submit_button("Save"):
            config.save_settings(v); st.success("Saved."); st.rerun()
    with st.expander("Rate limits vs billing"):
        st.write("Rate limits/quotas (HTTP 429) are caps Google applies per project (requests or tokens per minute/day); hitting one "
                 "means calls are refused, not charged. Billing is what you pay for tokens on a paid tier. The free tier is limited, not unlimited, "
                 "and paid usage can incur charges. The limits above are YOUR extra safety caps and do not change Google's limits.")
    if st.button("Log out"):
        st.session_state.admin_ok = False; st.rerun()

try:
    if st.query_params.get("page") == "admin":
        admin_page()
    else:
        chat_page()
except FileNotFoundError:
    st.error("The knowledge base has not been built yet. Run `python build_knowledge.py` first.")
except Exception:
    st.error("Something went wrong. Please refresh the page and try again.")
