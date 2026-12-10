"""Courses endpoint as a second Streamlit Cloud app (no UI).

Callers (the aggregation team) post a question and get the matched course
material back. The endpoint does not generate a reply: their side formulates the
answer from the material returned here.

The existing chat app (streamlit_app.py) is untouched: this is a separate
entrypoint deployed as a separate app.

Run locally:  streamlit run endpoint_app.py --server.port 8502
Call:         POST /ask  {"question": "...", "history": [], "university": "ahli"|"gov"|""}
Reply:        {"university", "university_name", "context", "clarify"}
"""
import streamlit as st
from starlette.responses import JSONResponse
from starlette.routing import Route

from svnu_api import answer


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
    return JSONResponse(answer(question, history, university))


async def health(request):
    return JSONResponse({"status": "ok"})


app = st.App(
    "endpoint_ui.py",
    routes=[
        Route("/ask", ask, methods=["POST"]),
        Route("/health", health, methods=["GET"]),
    ],
)
