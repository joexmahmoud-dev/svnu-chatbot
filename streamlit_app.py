import os
import streamlit as st

st.set_page_config(page_title="مساعد المواد الدراسية", page_icon="🎓", layout="centered")

st.markdown("""
<style>
html, body, [data-testid="stAppViewContainer"], [data-testid="stChatMessage"], .stMarkdown, textarea {direction: rtl; text-align: right;}
[data-testid="stChatMessage"] {background: #0d2230; border: 1px solid #1c4558; border-radius: 14px;}
.stButton > button {border-radius: 10px; border: 1px solid #1c4558; background: linear-gradient(135deg,#1d8f73,#2468b5); color: #fff;}
code, pre {direction: ltr; text-align: left;}
</style>
""", unsafe_allow_html=True)

SYSTEM = ("You answer questions about university courses using ONLY the CONTEXT. "
          "Reply in the user's language (Egyptian Arabic if they write Arabic). Keep English course names/codes as written. "
          "If the context does not contain the answer, say you don't have it.")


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


ss = st.session_state
ss.setdefault("msgs", [])      # shown messages: {role, content, context?, uni_name?, options?}
ss.setdefault("history", [])   # same shape the HTML page sent: user turns only
ss.setdefault("uni", "")
ss.setdefault("pending", None)

st.title("🎓 مساعد المواد الدراسية")
st.caption("الجامعة الأهلية + جامعة جنوب الوادي (قنا)")
if not get_key():
    st.warning("مفتاح GROQ_API_KEY مش موجود. هيرجع السياق بس من غير إجابة LLM. ضيفه من Settings > Secrets.")

c1, c2, c3 = st.columns(3)
if c1.button("تلقائي", use_container_width=True):
    ss.uni = ""
if c2.button("الأهلية", use_container_width=True):
    ss.uni = "ahli"
if c3.button("الحكومية", use_container_width=True):
    ss.uni = "gov"
st.caption("الجامعة المختارة: " + {"": "تلقائي", "ahli": "الأهلية", "gov": "الحكومية"}[ss.uni])

for i, m in enumerate(ss.msgs):
    with st.chat_message(m["role"]):
        if m.get("uni_name"):
            st.caption(m["uni_name"])
        st.markdown(m["content"])
        if m.get("context"):
            with st.expander("المصدر: السياق اللي رجع من البحث"):
                st.text(m["context"])
        if m.get("options") is not None and i == len(ss.msgs) - 1:
            opts = m["options"] or [("الأهلية", None, "ahli"), ("الحكومية", None, "gov")]
            cols = st.columns(len(opts))
            for j, (label, text, uni) in enumerate(opts):
                if cols[j].button(label, key="opt%d_%d" % (i, j)):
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
    else:
        uni = ss.uni

if q:
    api = load_api()
    ss.msgs.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant"):
        with st.spinner("بدوّر..."):
            r = api.answer(q, ss.history, uni)
            if r["clarify"]:
                ls = r["clarify"].split("\n")
                head = " ".join(l for l in ls if not l.startswith("- "))
                opts = [(l[2:], l[2:], "") for l in ls if l.startswith("- ")]
                ss.msgs.append({"role": "assistant", "content": head, "options": opts, "question": q})
                ss.history.append({"role": "user", "content": q})
            else:
                ans = llm_answer(r, q)
                ss.msgs.append({"role": "assistant", "content": ans, "context": r["context"], "uni_name": r["university_name"]})
                ss.history.append({"role": "user", "content": q})
                ss.uni = ""
    st.rerun()
