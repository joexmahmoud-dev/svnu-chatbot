"""Courses endpoint as a second Streamlit Cloud app (no UI).

Callers (the aggregation team) post a question and get an answer back. The
answer is generated server-side with the owner's Groq key, which lives only in
this app's Secrets (or the GROQ_API_KEY environment variable). The key never
appears in the URL, the response, or anything a caller can read, and callers
need no login.

The existing chat app (streamlit_app.py) is untouched: this is a separate
entrypoint deployed as a separate app.

Run locally:  streamlit run endpoint_app.py --server.port 8502
Call:         POST /ask  {"question": "...", "history": [], "university": "ahli"|"gov"|""}
Reply:        {"university", "university_name", "context", "clarify", "answer"}
"""
import os

import streamlit as st
from starlette.responses import JSONResponse
from starlette.routing import Route

from svnu_api import answer

MODEL = "openai/gpt-oss-120b"
SYSTEM = ("You answer questions about university courses using ONLY the CONTEXT. "
          "Reply in the user's language (Egyptian Arabic if they write Arabic). Keep English course names/codes as written. "
          "If the context does not contain the answer, say you don't have it.")

_llm = None


def _groq_key():
    try:
        k = st.secrets["GROQ_API_KEY"]
        if k:
            return str(k).strip()
    except Exception:
        pass
    return os.environ.get("GROQ_API_KEY", "").strip()


def _client():
    global _llm
    key = _groq_key()
    if not key:
        return None
    if _llm is None:
        from openai import OpenAI
        _llm = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")
    return _llm


async def ask(request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "body must be JSON"}, status_code=400)
    question = str(body.get("question") or "").strip()
    if not question:
        return JSONResponse({"error": "question is required"}, status_code=400)
    history = body.get("history") or []
    if not isinstance(history, list):
        history = []
    university = str(body.get("university") or "").strip().lower()
    if university not in ("", "ahli", "gov"):
        university = ""

    r = answer(question, history, university)
    if r.get("clarify"):
        r["answer"] = r["clarify"]
        return JSONResponse(r)

    client = _client()
    if client is None:
        r["answer"] = None
        r["error"] = "answer service is not configured"
        return JSONResponse(r, status_code=503)

    try:
        m = client.chat.completions.create(model=MODEL, messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "UNIVERSITY: %s\nCONTEXT:\n%s\n\nQUESTION:\n%s"
             % (r.get("university_name"), r.get("context") or "(empty)", question)}])
        r["answer"] = m.choices[0].message.content
    except Exception:
        r["answer"] = None
        r["error"] = "answer generation failed"
        return JSONResponse(r, status_code=502)
    return JSONResponse(r)


async def health(request):
    return JSONResponse({"status": "ok", "answer_service": "configured" if _groq_key() else "missing"})


app = st.App(
    "endpoint_ui.py",
    routes=[
        Route("/ask", ask, methods=["POST"]),
        Route("/health", health, methods=["GET"]),
    ],
)
