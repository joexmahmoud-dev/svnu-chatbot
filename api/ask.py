"""Vercel serverless entry for the courses endpoint: course material only, no model.

Same request and response shape as the Render version:
  POST /ask  {"question": "...", "history": [], "university": "ahli"|"gov"|""}
  reply      {"university", "university_name", "context", "clarify"}
fastembed is stubbed before svnu_api imports it, so no model is ever downloaded,
and semantic search is switched off (there is no embedding model in this build).

On top of svnu_api's own parser there is a tolerant resolver: it reads Arabic
ordinals for the level (اولى/تانية/تالتة/رابعة, المستوى/سنة/الفرقة, with or
without "ال"), faculty names with or without "كلية" and with partial matches
(علوم، حاسبات، هندسة، تجارة، آداب، صيدلة، طب، تربية...), and only asks a
question back when the faculty or the level really cannot be resolved.
"""
import json
import os
import re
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
LEVEL_CLARIFY = "تحب مواد أنهي مستوى؟ (الأول / الثاني / الثالث / الرابع)"

N = A.S.norm

AHLI_FACS = set(A.FAC.values())
GOV_FACS = {r["faculty"] for r in A.QROWS}
AHLI_CODE = {}
for _code, _name in A.FAC.items():
    AHLI_CODE.setdefault(_name, _code)

# Faculty keywords, most specific first. A faculty is only used on a side whose
# data actually has it, so "تجارة" lands on Business at the private university
# and on Commerce at Qena.
FAC_KEYS = [
    ("Faculty of Computers and Information (Computers and AI)",
     ["حاسبات", "حاسب", "computer", "computers", "ذكاء اصطناعي", "تكنولوجيا المعلومات", "نظم المعلومات", "fci"]),
    ("Faculty of Computers and Information",
     ["حاسبات", "حاسب", "computer", "computers", "ذكاء اصطناعي", "تكنولوجيا المعلومات", "نظم المعلومات", "fci"]),
    ("Faculty of Dentistry", ["اسنان", "طب الفم", "dent"]),
    ("Faculty of Physical Therapy", ["علاج طبيعي", "physical therapy", "physiotherapy"]),
    ("Faculty of Pharmacy", ["صيدله", "pharmacy", "pharm"]),
    ("Faculty of Nursing", ["تمريض", "nursing"]),
    ("Institute of Nursing", ["معهد تمريض"]),
    ("Faculty of Medicine", ["طب بشري", "medicine", "mbbch", "طب"]),
    ("Faculty of Engineering", ["هندسه", "engineering", "eng"]),
    ("Faculty of Alsun", ["الالسن", "السن", "alsun", "فرنسي", "french"]),
    ("Faculty of Management and Financial Sciences (Business)",
     ["علوم اداريه", "اداره اعمال", "محاسبه", "اقتصاد", "business", "accounting", "finance", "logistics", "ماليه"]),
    ("Faculty of Commerce", ["تجاره", "commerce"]),
    ("Faculty of Arts", ["اداب", "arts"]),
    ("Faculty of Specific Education", ["تربيه نوعيه", "specific education"]),
    ("Faculty of Education", ["تربيه", "education"]),
    ("Faculty of Law", ["حقوق", "قانون", "law"]),
    ("Faculty of Archaeology", ["اثار", "archae"]),
    ("Faculty of Mass Communication", ["اعلام", "mass communication"]),
    ("Faculty of Agriculture", ["زراعه", "agricultur"]),
    ("Faculty of Veterinary Medicine", ["بيطري", "veterinary"]),
    ("Faculty of Science", ["علوم", "science"]),
    ("Health Technical Institute", ["فني صحي", "health technical"]),
]

# Arabic ordinals for the study level, as they appear after normalisation
# (أ -> ا, ة -> ه, ى -> ي). Order inside a year does not matter; the earliest
# match in the question wins.
YEAR_WORDS = [
    (1, ["الاولي", "الاول", "اولي", "اول", "first", "1st"]),
    (2, ["التانيه", "الثانيه", "تانيه", "ثانيه", "تاني", "ثاني", "second", "2nd"]),
    (3, ["التالته", "الثالثه", "تالته", "ثالثه", "تالت", "ثالث", "third", "3rd"]),
    (4, ["الرابعه", "رابعه", "رابع", "fourth", "4th"]),
    (5, ["الخامسه", "خامسه", "خامس", "fifth", "5th"]),
    (6, ["السادسه", "سادسه", "سادس", "sixth", "6th"]),
]
YEAR_DIGITS = [(n, [r"(?:سنه|سنه دراسيه|فرقه|مستوي|level|year)\s*" + str(n) + r"(?!\d)"]) for n in range(1, 7)]
SEM_RX = re.compile(
    r"(?:ترم|فصل|semester|سمستر)\s*(?:الدراسي\s*)?(?:ال)?(اولي|اول|تاني|ثاني|1|first|second|2)")


def pick_level(q):
    t = N(q or "")
    hits = []
    for year, words in YEAR_WORDS:
        for w in words:
            i = t.find(N(w))
            if i >= 0:
                hits.append((i, year))
                break
    for year, pats in YEAR_DIGITS:
        for p in pats:
            m = re.search(p, t)
            if m:
                hits.append((m.start(), year))
                break
    year = min(hits)[1] if hits else None
    sem = None
    m = SEM_RX.search(t)
    if m:
        g = m.group(1)
        sem = 1 if g in ("اولي", "اول", "1", "first") else 2
    return year, sem


def pick_faculty(q, university=""):
    """(faculty name, side) or (None, None)."""
    t = N(q or "")
    sides = [university] if university in ("ahli", "gov") else ["ahli", "gov"]
    for side in sides:
        pool = AHLI_FACS if side == "ahli" else GOV_FACS
        for name, keys in FAC_KEYS:
            if name not in pool:
                continue
            for k in keys:
                if N(k) in t:
                    return name, side
    return None, None


def other_side_faculty(q, side):
    other = "gov" if side == "ahli" else "ahli"
    return pick_faculty(q, other)[0]


def gov_context_all_departments(fac, year, sem, q):
    """A faculty with several departments and no department named in the
    question: give the level's rows for every department, each row tagged."""
    rs = [r for r in A.QROWS if r["faculty"] == fac]
    if not rs:
        return ""
    plans = sorted({r.get("plan") for r in rs if r.get("plan")})
    if plans:
        want = A.plan_from_question(q, plans)
        selected = None
        if want in plans:
            selected = [want]
        elif set(plans) <= set(A.PLANS) and A.DEFAULT_PLAN in plans:
            selected = [A.DEFAULT_PLAN]
        if selected:
            rs = [r for r in rs if r.get("plan") in selected]
    if year:
        rs = [r for r in rs if r.get("year") == year]
    if sem:
        rs = [r for r in rs if r.get("semester") == sem]
    if not rs:
        return ""
    label = fac.replace("Faculty of ", "") + " (Qena public)"
    note = ("NOTE: the question did not name a department, so the list below covers every department of this "
            "faculty for that level, and each row is tagged with its program. Say the department if you want one.\n")
    return note + A.fmt_rows(rs, label)


def tolerant_answer(question, university):
    year, sem = pick_level(question)
    fac, side = pick_faculty(question, university)
    if not fac:
        return None
    if year is None:
        return {"university": side, "university_name": A.NAMES.get(side, "unknown"), "context": "",
                "clarify": LEVEL_CLARIFY}
    if side == "ahli":
        code = AHLI_CODE.get(fac)
        ctx = A.rows_context([code], year, sem, question) if code else ""
    else:
        ctx, _ask = A.qena_context(fac, year, sem, question)
        if not ctx:
            ctx = gov_context_all_departments(fac, year, sem, question)
    if not ctx:
        return None
    return {"university": side, "university_name": A.NAMES.get(side, "unknown"), "context": ctx, "clarify": None}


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
        return {"university": "", "university_name": "", "context": "", "clarify": ASK_CLARIFY}

    r = A.answer(question, history, university)
    if r.get("context"):
        return r

    tol = tolerant_answer(question, university)
    if tol:
        return tol

    # The faculty is real but lives on the other side only.
    if university in ("ahli", "gov"):
        fac = other_side_faculty(question, university)
        if fac:
            where = "الجامعة الأهلية" if university == "ahli" else "جامعة قنا الحكومية"
            avail = sorted({f.replace("Faculty of ", "") for f in (AHLI_FACS if university == "ahli" else GOV_FACS)})
            return {"university": university, "university_name": A.NAMES.get(university, "unknown"), "context": "",
                    "clarify": fac.replace("Faculty of ", "") + " مش موجودة في " + where + ". المتاح: " + "، ".join(avail) + "."}
    if not r.get("clarify"):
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
