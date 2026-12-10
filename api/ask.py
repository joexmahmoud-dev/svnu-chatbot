"""Vercel serverless entry for the courses endpoint: course material only, no model.

Same request and response shape as the Render version:
  POST /ask  {"question": "...", "history": [], "university": "ahli"|"gov"|""}
  reply      {"university", "university_name", "context", "clarify"}
fastembed is stubbed before svnu_api imports it, so no model is ever downloaded,
and semantic search is switched off (there is no embedding model in this build).
"""
import json
import os
import sys
import types
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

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

ASK_CLARIFY = "حدد الكلية والمستوى والفصل، مثال: مواد سنة تانية كلية الحاسبات."


def answer_payload(body):
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8", "replace")
    if isinstance(body, str):
        try:
            data = json.loads(body or "{}")
        except Exception:
            data = {}
    else:
        data = body or {}
    if not isinstance(data, dict):
        data = {}
    question = str(data.get("question") or "")
    history = data.get("history") or []
    university = str(data.get("university") or "").strip().lower()
    if university not in ("", "ahli", "gov"):
        university = ""
    if not question.strip():
        return {"university": "", "university_name": "", "context": "",
                "clarify": ASK_CLARIFY}
    r = A.answer(question, history, university)
    if not r.get("context") and not r.get("clarify"):
        r["clarify"] = ASK_CLARIFY
    return r


class handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(200, {"ok": True})

    def do_GET(self):
        self._send(200, {"status": "ok", "endpoint": "POST /ask", "mode": "course material"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
        except Exception:
            raw = b"{}"
        try:
            self._send(200, answer_payload(raw))
        except Exception as e:  # keep the failure visible in the response
            self._send(500, {"error": type(e).__name__, "detail": str(e)[:300]})
