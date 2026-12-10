"""Courses endpoint for a small free host: exact course material, no model.

Same request and response as endpoint_app.py, but the embedding model is not
used at all, so the process stays around 80 MB and starts in about a second.
Exact program/level/semester questions and course codes return the full
material. A question that would have needed semantic search gets a short
clarify asking for the program and level instead of an empty answer.

Run locally:  uvicorn render_endpoint:app --host 127.0.0.1 --port 8507
Call:         POST /ask  {"question": "...", "history": [], "university": "ahli"|"gov"|""}
Reply:        {"university", "university_name", "context", "clarify"}
"""
import sys
import types

# Stub fastembed before svnu_api imports it, so no model is ever downloaded.
_fake = types.ModuleType("fastembed")


class _TextEmbedding:
    def __init__(self, *a, **k):
        pass

    def embed(self, *a, **k):
        return []

    @staticmethod
    def add_custom_model(**k):
        pass


_fake.TextEmbedding = _TextEmbedding
_common = types.ModuleType("fastembed.common")
_md = types.ModuleType("fastembed.common.model_description")


class _PoolingType:
    MEAN = "mean"


class _ModelSource:
    def __init__(self, **k):
        pass


_md.PoolingType = _PoolingType
_md.ModelSource = _ModelSource
sys.modules.setdefault("fastembed", _fake)
sys.modules.setdefault("fastembed.common", _common)
sys.modules.setdefault("fastembed.common.model_description", _md)

import svnu_api as A  # noqa: E402

# No model here: never fall back to semantic search.
A.retrieve = lambda *a, **k: ""

from fastapi import FastAPI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

ASK_CLARIFY = "حدد الكلية والمستوى والفصل، مثال: مواد سنة تانية كلية الحاسبات."

app = FastAPI()


class Ask(BaseModel):
    question: str
    history: list = []
    university: str = ""


@app.get("/")
def home():
    return {"status": "ok", "endpoint": "POST /ask", "mode": "course material"}


@app.get("/health")
def health():
    return {"status": "ok", "mode": "course material"}


@app.post("/ask")
def ask(a: Ask):
    university = (a.university or "").strip().lower()
    if university not in ("", "ahli", "gov"):
        university = ""
    r = A.answer(a.question, a.history, university)
    if not r.get("context") and not r.get("clarify"):
        r["clarify"] = ASK_CLARIFY
    return r
