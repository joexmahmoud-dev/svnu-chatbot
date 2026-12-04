import os
import datetime
import streamlit as st

st.set_page_config(page_title="مساعد المواد الدراسية", page_icon="🎓", layout="centered",
                   initial_sidebar_state="collapsed")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&display=swap');

:root{
  --bg:#07131a; --panel:#0d2230; --panel2:#10303f; --line:#1c4558;
  --green:#2dd4a0; --blue:#3b9eff; --gold:#f5b94a;
  --text:#e6f1f5; --muted:#8fb0bd;
}
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .stMarkdown, p, li, label, button, input, textarea, h1, h2, h3 {
  font-family: 'Cairo', 'Segoe UI', Tahoma, Arial, sans-serif !important;
}
html, body, .stApp {direction: rtl;}
.stApp{
  background:
    radial-gradient(900px 480px at 85% -8%, rgba(45,212,160,.16), transparent 60%),
    radial-gradient(800px 460px at 0% 0%, rgba(59,158,255,.13), transparent 55%),
    var(--bg);
  color: var(--text);
}
/* hide Streamlit chrome */
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], .stDeployButton, [data-testid="stAppDeployButton"], [data-testid="stSidebarCollapsedControl"] {display:none !important; visibility:hidden !important;}
[data-testid="stMainBlockContainer"], .block-container{
  max-width: 760px; padding: 1.2rem 1rem 7.5rem 1rem !important;
}
* {box-sizing: border-box;}
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {overflow-x: hidden !important; max-width: 100vw;}
::-webkit-scrollbar{width:8px} ::-webkit-scrollbar-thumb{background:#1c4558;border-radius:8px}

/* header card */
.hero{
  position:relative; overflow:hidden; border-radius:22px; padding:22px 22px 20px;
  background: linear-gradient(135deg, rgba(29,143,115,.92), rgba(36,104,181,.92));
  border:1px solid rgba(255,255,255,.14);
  box-shadow: 0 14px 40px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.18);
  margin-bottom: 14px;
}
.hero::after{content:""; position:absolute; inset-inline-start:-40px; top:-60px; width:200px; height:200px; border-radius:50%;
  background: radial-gradient(circle, rgba(245,185,74,.35), transparent 65%);}
.hero-row{display:flex; align-items:center; gap:14px; position:relative; z-index:1;}
.hero-logo{flex:0 0 auto; width:54px; height:54px; border-radius:16px; display:grid; place-items:center; font-size:28px;
  background: rgba(7,19,26,.45); border:1px solid rgba(255,255,255,.22);}
.hero h1{margin:0; padding:0; text-align:right; font-size:1.55rem; line-height:1.3; font-weight:800; color:#fff; letter-spacing:0;}
.hero p{margin:4px 0 0; font-size:.95rem; color:rgba(255,255,255,.88); line-height:1.6;}
.badge{display:inline-flex; align-items:center; gap:6px; margin-top:12px; padding:4px 12px; border-radius:999px; font-size:.78rem; font-weight:700;
  color:#1a1305; background: linear-gradient(135deg,#ffd27a,var(--gold)); position:relative; z-index:1;}
.badge.alt{color:#e6f1f5; background:rgba(7,19,26,.45); border:1px solid rgba(255,255,255,.22); margin-inline-start:6px;}

/* controls row */
.ctl-label{font-size:.8rem; color:var(--muted); margin:2px 4px 6px; font-weight:600;}
[data-testid="stRadio"] > label {display:none !important;}
[data-testid="stRadio"], [data-testid="stRadioGroup"], [data-testid="stElementContainer"]:has([data-testid="stRadio"]){width:100% !important;}
[data-testid="stRadioGroup"]{
  display:flex !important; flex-direction:row !important; gap:4px; background:var(--panel); border:1px solid var(--line);
  border-radius:16px; padding:4px;
}
[data-testid="stRadioGroup"] > div{flex:1 1 0 !important; min-width:0;}
[data-testid="stRadioOption"]{
  width:100%; display:flex; justify-content:center; margin:0; padding:9px 4px; border-radius:12px; cursor:pointer;
  color:var(--muted); font-weight:700; font-size:.92rem; text-align:center; transition: all .15s ease;
}
[data-testid="stRadioOption"] > div{display:flex; justify-content:center; width:100%;}
[data-testid="stRadioOption"] > div > div:first-child{display:none !important;}
[data-testid="stRadioOption"][data-selected="true"]{
  background: linear-gradient(135deg,#1d8f73,#2468b5); color:#fff; box-shadow:0 4px 14px rgba(36,104,181,.35);
}
[data-testid="stRadioOption"] p{margin:0; color:inherit !important;}

/* buttons (chips / options) */
[data-testid="stButton"]{width:100%;}
.stButton > button{
  width:100%; border-radius:14px; border:1px solid var(--line); background:var(--panel);
  color:var(--text); font-weight:600; padding:.55rem .9rem; line-height:1.5; transition: all .15s ease;
  white-space: normal; height:auto; min-height:44px;
}
.stButton > button:hover{border-color:var(--green); background:var(--panel2); color:#fff; transform: translateY(-1px);}
.stButton > button:active{transform:none;}
.stButton > button p{margin:0;}

/* welcome */
.welcome{margin:18px 4px 10px; text-align:center;}
.welcome h2{font-size:1.2rem; margin:0 0 6px; font-weight:800; color:#fff;}
.welcome p{margin:0; color:var(--muted); font-size:.95rem; line-height:1.7;}
.sect{font-size:.8rem; color:var(--muted); margin:14px 4px 8px; font-weight:700;}

/* chat bubbles */
[data-testid="stChatMessage"]{
  border-radius:20px; padding:12px 14px; margin:10px 0; gap:10px; max-width:92%;
  border:1px solid var(--line); box-shadow:0 8px 22px rgba(0,0,0,.28);
  background: var(--panel); direction: rtl;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label*="from user"]){
  margin-inline-start:0; margin-inline-end:auto;
  background: linear-gradient(135deg,#1d8f73,#2468b5); border-color:rgba(255,255,255,.18); border-start-start-radius:6px;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageContent"][aria-label*="from assistant"]){
  margin-inline-end:0; margin-inline-start:auto; border-start-end-radius:6px;
  background: linear-gradient(180deg,var(--panel),#0b1d29);
}
[data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li{line-height:1.9; font-size:1rem; margin-bottom:.4rem;}
[data-testid="stChatMessage"] > div:first-child{display:grid; place-items:center; width:34px; height:34px; border-radius:50%; flex:0 0 34px;
  background: rgba(7,19,26,.55); border:1px solid rgba(255,255,255,.2);}
[data-testid="stChatMessage"] table{display:block; overflow-x:auto; max-width:100%;}
[data-testid="stChatMessage"] pre, [data-testid="stChatMessage"] code{direction:ltr; text-align:left; white-space:pre-wrap; word-break:break-word;}
.meta{display:flex; gap:8px; align-items:center; margin-top:2px; font-size:.72rem; color:rgba(230,241,245,.6);}
.tag{padding:2px 9px; border-radius:999px; font-size:.72rem; font-weight:700; color:#06231b; background:var(--green);}
.tag.gov{background:var(--gold); color:#2b1d00;}
[data-testid="stExpander"]{border:1px solid var(--line) !important; border-radius:14px !important; background:rgba(7,19,26,.35);}
[data-testid="stExpander"] summary{font-size:.85rem; color:var(--muted);}
[data-testid="stExpander"] pre{max-height:320px; overflow:auto;}

/* alerts */
[data-testid="stAlert"]{border-radius:14px; border:1px solid rgba(245,185,74,.4); background:rgba(245,185,74,.1);}

/* input */
[data-testid="stBottom"], [data-testid="stBottom"] > div{background: linear-gradient(180deg, rgba(7,19,26,0), var(--bg) 40%) !important;}
[data-testid="stChatInput"]{
  background:var(--panel) !important; border:1px solid var(--line) !important; border-radius:18px !important;
  box-shadow:0 10px 30px rgba(0,0,0,.4);
}
[data-testid="stChatInput"]:focus-within{border-color:var(--green) !important;}
[data-testid="stChatInput"] textarea{direction:rtl; text-align:right; color:var(--text) !important; font-size:1rem !important;}
[data-testid="stChatInput"] button{background:linear-gradient(135deg,#1d8f73,#2468b5) !important; color:#fff !important; border-radius:12px !important;}
.foot{text-align:center; color:var(--muted); font-size:.72rem; margin:18px 0 4px;}

/* phones */
@media (max-width: 640px){
  [data-testid="stMainBlockContainer"], .block-container{padding:.7rem .6rem 7rem .6rem !important;}
  .hero{padding:16px 15px 15px; border-radius:18px;}
  .hero-logo{width:44px; height:44px; font-size:23px; border-radius:13px;}
  .hero h1{font-size:1.2rem;}
  .hero p{font-size:.85rem;}
  .badge{font-size:.72rem; margin-top:10px;}
  [data-testid="stRadioOption"]{font-size:.84rem; padding:8px 2px;}
  [data-testid="stChatMessage"]{max-width:100%; padding:10px 11px; border-radius:16px;}
  [data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li{font-size:.95rem; line-height:1.8;}
  .stButton > button{width:100%; font-size:.9rem; min-height:46px;}
  div[data-testid="stHorizontalBlock"]{flex-direction:column !important; gap:.5rem !important; row-gap:.5rem !important;}
  div[data-testid="stColumn"]{margin:0 !important;}
  div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]{width:100% !important; flex:1 1 100% !important; min-width:0 !important;}
  .welcome h2{font-size:1.05rem;}
}
@media (max-width: 380px){
  .hero h1{font-size:1.05rem;}
  .hero-row{gap:10px;}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

SYSTEM = ("You answer questions about university courses using ONLY the CONTEXT. "
          "Reply in the user's language (Egyptian Arabic if they write Arabic). Keep English course names/codes as written. "
          "If the context does not contain the answer, say you don't have it.")

EXAMPLES = ["مواد سنة اولى حاسبات الاهلية", "مواد اثار سنه تالته ترم اول", "اسنان سنه تالته", "ايه مواد الفرقة الثالثة في علوم الحاسب؟"]
UNI_LABELS = {"": "تلقائي", "ahli": "الأهلية", "gov": "الحكومية"}
LABEL_TO_UNI = {v: k for k, v in UNI_LABELS.items()}


@st.cache_resource(show_spinner="بحمّل البيانات والموديل (أول مرة بياخد دقيقة)...")
def load_api():
    import svnu_api
    return svnu_api


def get_key():
    try:
        k = st.secrets["GROQ_API_KEY"]
    except Exception:
        k = os.environ.get("GROQ_API_KEY", "")
    return (k or "").strip()


@st.cache_resource
def get_llm(key):
    from openai import OpenAI
    return OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")


def llm_answer(r, question):
    key = get_key()
    if not key:
        return "مفتاح GROQ_API_KEY مش متضاف في Secrets بتاعة التطبيق، فده السياق بس من غير إجابة الـ LLM."
    try:
        m = get_llm(key).chat.completions.create(model="openai/gpt-oss-120b", messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "UNIVERSITY: %s\nCONTEXT:\n%s\n\nQUESTION:\n%s" % (r["university_name"], r["context"] or "(empty)", question)}])
        return m.choices[0].message.content
    except Exception as e:
        return "خطأ في الـ LLM (تأكد من الـ key): %s" % str(e)[:200]


def now_hm():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Africa/Cairo")).strftime("%H:%M")
    except Exception:
        return datetime.datetime.utcnow().strftime("%H:%M")


ss = st.session_state
ss.setdefault("msgs", [])      # shown messages
ss.setdefault("history", [])   # user turns only, as the original page sent
ss.setdefault("uni", "")
ss.setdefault("pending", None)
ss.setdefault("uni_label", UNI_LABELS[""])
if "force_uni" in ss:          # set by option buttons / after an answer, applied before the control is drawn
    ss.uni_label = UNI_LABELS[ss.pop("force_uni")]

# ---------- header ----------
st.markdown("""
<div class="hero">
  <div class="hero-row">
    <div class="hero-logo">🎓</div>
    <div>
      <h1>مساعد المواد الدراسية</h1>
      <p>اسأل عن مواد أي كلية، المتطلبات السابقة والساعات المعتمدة، بإجابة فورية.</p>
    </div>
  </div>
  <span class="badge">🏛️ جامعة جنوب الوادي</span><span class="badge alt">الأهلية + قنا الحكومية</span>
</div>
""", unsafe_allow_html=True)

if not get_key():
    st.warning("مفتاح GROQ_API_KEY مش موجود. هيرجع السياق بس من غير إجابة LLM. ضيفه من Settings > Secrets.")

# ---------- controls ----------
st.markdown('<div class="ctl-label">الجامعة</div>', unsafe_allow_html=True)
st.radio("الجامعة", list(UNI_LABELS.values()), key="uni_label", horizontal=True, label_visibility="collapsed")
ss.uni = LABEL_TO_UNI[ss.uni_label]

# ---------- empty state ----------
if not ss.msgs:
    st.markdown("""
    <div class="welcome">
      <h2>أهلا بيك في مساعد المواد</h2>
      <p>اكتب سؤالك تحت، أو جرّب واحد من الأمثلة دي:</p>
    </div>""", unsafe_allow_html=True)
    ex_cols = st.columns(2)
    for i, ex in enumerate(EXAMPLES):
        if ex_cols[i % 2].button(ex, key="ex%d" % i, width="stretch"):
            ss.pending = (ex, ss.uni)
            st.rerun()

# ---------- conversation ----------
for i, m in enumerate(ss.msgs):
    with st.chat_message(m["role"], avatar=":material/person:" if m["role"] == "user" else ":material/school:"):
        if m.get("uni_name"):
            cls = "gov" if "public" in m["uni_name"].lower() else ""
            st.markdown('<span class="tag %s">%s</span>' % (cls, m["uni_name"]), unsafe_allow_html=True)
        st.markdown(m["content"])
        if m.get("context"):
            with st.expander("المصدر: السياق اللي رجع من البحث"):
                st.text(m["context"])
        if m.get("time"):
            st.markdown('<div class="meta">%s</div>' % m["time"], unsafe_allow_html=True)
        if m.get("options") is not None and i == len(ss.msgs) - 1:
            opts = m["options"] or [("الأهلية", None, "ahli"), ("الحكومية", None, "gov")]
            cols = st.columns(len(opts))
            for j, (label, text, uni) in enumerate(opts):
                if cols[j].button(label, key="opt%d_%d" % (i, j), width="stretch"):
                    ss.pending = (text or m["question"], uni)
                    st.rerun()

typed = st.chat_input("اسأل عن مواد أي كلية...")
q, uni = None, ss.uni
if typed:
    q = typed
elif ss.pending:
    q, uni = ss.pending
    ss.pending = None
    if uni:
        ss.uni = uni
        ss.force_uni = uni
        # the control is already drawn this run; apply on the next run
    else:
        uni = ss.uni

if q:
    api = load_api()
    ss.msgs.append({"role": "user", "content": q, "time": now_hm()})
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(q)
    with st.chat_message("assistant", avatar=":material/school:"):
        with st.spinner("بدوّر..."):
            r = api.answer(q, ss.history, uni)
            if r["clarify"]:
                ls = r["clarify"].split("\n")
                head = " ".join(l for l in ls if not l.startswith("- "))
                opts = [(l[2:], l[2:], "") for l in ls if l.startswith("- ")]
                ss.msgs.append({"role": "assistant", "content": head, "options": opts, "question": q, "time": now_hm()})
                ss.history.append({"role": "user", "content": q})
            else:
                ans = llm_answer(r, q)
                ss.msgs.append({"role": "assistant", "content": ans, "context": r["context"],
                                "uni_name": r["university_name"], "time": now_hm()})
                ss.history.append({"role": "user", "content": q})
                ss.uni = ""
                ss.force_uni = ""
    st.rerun()

if ss.msgs:
    st.markdown('<div class="foot">الإجابات من بيانات الجامعتين المتاحة، راجع اللائحة الرسمية للتأكد.</div>', unsafe_allow_html=True)
