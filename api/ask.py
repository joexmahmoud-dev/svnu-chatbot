"""Vercel serverless entry for the courses endpoint: course material only, no model.

Same request and response shape as the Render version:
  POST /ask  {"question": "...", "history": [{"role":"user","content":"..."}], "university": "ahli"|"gov"|""}
  reply      {"university", "university_name", "context", "clarify"}

fastembed is stubbed before svnu_api imports it, so no model is ever downloaded and
semantic search is switched off (there is no embedding model in this build).

On top of svnu_api's own parser there is a tolerant resolver: Arabic ordinals for
the level (اولى/تانية/تالتة/رابعة, with or without "ال", after سنة/فرقة/مستوى or
alone), faculty names with or without "كلية" and as partial matches, and history
merging so a short follow-up ("أهلي", "قسم علوم الحاسب", "والترم التاني؟") borrows
what the earlier turns already said. The reply asks for one missing piece at a
time, and only when the question cannot be resolved from the question plus history.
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

N = A.S.norm

AHLI_FACS = set(A.FAC.values())
GOV_FACS = {r["faculty"] for r in A.QROWS}
AHLI_CODE = {}
for _code, _name in A.FAC.items():
    AHLI_CODE.setdefault(_name, _code)

SIDE_AR = {"ahli": "الأهلي", "gov": "الحكومي (قنا)"}
LEVELS_AR = "أولى / تانية / تالتة / رابعة"

FAC_AR = {
    "Faculty of Science": "علوم",
    "Faculty of Computers and Information": "حاسبات",
    "Faculty of Computers and Information (Computers and AI)": "حاسبات",
    "Faculty of Engineering": "هندسة",
    "Faculty of Commerce": "تجارة",
    "Faculty of Arts": "آداب",
    "Faculty of Education": "تربية",
    "Faculty of Specific Education": "تربية نوعية",
    "Faculty of Law": "حقوق",
    "Faculty of Archaeology": "آثار",
    "Faculty of Mass Communication": "إعلام",
    "Faculty of Agriculture": "زراعة",
    "Faculty of Veterinary Medicine": "بيطري",
    "Faculty of Pharmacy": "صيدلة",
    "Faculty of Dentistry": "أسنان",
    "Faculty of Physical Therapy": "علاج طبيعي",
    "Faculty of Nursing": "تمريض",
    "Faculty of Medicine": "طب",
    "Faculty of Alsun": "ألسن",
    "Faculty of Management and Financial Sciences (Business)": "علوم إدارية",
    "Health Technical Institute": "معهد فني صحي",
    "Institute of Nursing": "معهد تمريض",
}

# Faculty keywords, most specific first. A faculty is only used on a side whose
# data actually has it, so "تجارة" lands on Business at the private university
# and on Commerce at Qena.
FAC_KEYS = [
    ("Institute of Nursing", ["معهد تمريض", "معهد التمريض", "institute of nursing"]),
    ("Health Technical Institute", ["فني صحي", "معهد فني", "health technical"]),
    ("Faculty of Computers and Information (Computers and AI)",
     ["حاسبات", "حاسب", "computer", "computers", "ذكاء اصطناعي", "تكنولوجيا المعلومات", "نظم المعلومات", "fci"]),
    ("Faculty of Computers and Information",
     ["حاسبات", "حاسب", "computer", "computers", "ذكاء اصطناعي", "تكنولوجيا المعلومات", "نظم المعلومات", "fci"]),
    ("Faculty of Dentistry", ["اسنان", "طب الفم", "dent"]),
    ("Faculty of Physical Therapy", ["علاج طبيعي", "physical therapy", "physiotherapy"]),
    ("Faculty of Pharmacy", ["صيدله", "pharmacy", "pharm"]),
    ("Faculty of Nursing", ["تمريض", "nursing"]),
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
]

# Arabic ordinals as they appear after normalisation (أ -> ا, ة -> ه, ى -> ي).
YEAR_WORDS = [
    (1, ["الاولي", "الاول", "اولي", "اول", "first", "1st"]),
    (2, ["التانيه", "الثانيه", "تانيه", "ثانيه", "تاني", "ثاني", "second", "2nd"]),
    (3, ["التالته", "الثالثه", "تالته", "ثالثه", "تالت", "ثالث", "third", "3rd"]),
    (4, ["الرابعه", "رابعه", "رابع", "fourth", "4th"]),
    (5, ["الخامسه", "خامسه", "خامس", "fifth", "5th"]),
    (6, ["السادسه", "سادسه", "سادس", "sixth", "6th"]),
]
YEAR_DIGITS = [(n, [r"(?:سنه|فرقه|مستوي|level|year)\s*" + str(n) + r"(?!\d)"]) for n in range(1, 7)]
SEM_RX = re.compile(r"(?:ترم|فصل|semester|سمستر)\s*(?:الدراسي\s*)?(?:ال)?(اولي|اول|تاني|ثاني|1|first|second|2)")

# short names for the departments people actually type
DEPT_ALIASES = {
    "Computer Science": ["علوم الحاسب", "علوم حاسب", "computer science", "cs"],
    "Artificial Intelligence": ["ذكاء اصطناعي", "artificial intelligence", "ai"],
    "Information Technology": ["تكنولوجيا المعلومات", "information technology", "it"],
    "Information Systems": ["نظم المعلومات", "information systems", "is"],
}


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
        sem = 1 if m.group(1) in ("اولي", "اول", "1", "first") else 2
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


def programs_of(fac, side):
    rows = A.ROWS if side == "ahli" else A.QROWS
    return sorted({r.get("program") for r in rows
                   if r["faculty"] == fac and r.get("program") and r.get("program") not in A.COMMON})


def named_program(q, progs):
    t = N(q or "")
    for p in progs:
        for a in [p] + DEPT_ALIASES.get(p, []):
            if N(a) in t:
                return p
    return None


def departments_differ(fac, side, year):
    """True when the faculty's departments have different material at this level,
    i.e. the department really has to be asked for."""
    rows = A.ROWS if side == "ahli" else A.QROWS
    d = {}
    for r in rows:
        if r["faculty"] != fac:
            continue
        if year and r.get("year") != year:
            continue
        p = r.get("program")
        if not p or p in A.COMMON:
            continue
        d.setdefault(p, set()).add((r.get("course_code"), r.get("course_title")))
    if len(d) <= 1:
        return False
    return len({frozenset(v) for v in d.values()}) > 1


def merge_history(question, history):
    """A short follow-up borrows whatever the earlier turns already said."""
    prev = [h.get("content") for h in (history or [])
            if isinstance(h, dict) and h.get("role") == "user" and isinstance(h.get("content"), str)]
    prev = [p for p in prev if p.strip()][-6:]
    q = question
    for p in prev:
        have_fac = bool(pick_faculty(q, "")[0]) or bool(A.find_programs(q)) or bool(A.qena_fac(q))
        have_year = pick_level(q)[0] is not None
        add_fac = (not have_fac) and bool(pick_faculty(p, "")[0] or A.find_programs(p) or A.qena_fac(p))
        add_year = (not have_year) and pick_level(p)[0] is not None
        if add_fac or add_year:
            q = p + " " + q
    return q


def _rows_in(ctx):
    return [l for l in (ctx or "").split("\n") if " | " in l and not l.startswith("EXACT")]


_LABELS = {}


def _fac_rows(label):
    """The faculty (and side) a row label belongs to, plus every row of it."""
    if not _LABELS:
        for rows, side in ((A.ROWS, "ahli"), (A.QROWS, "gov")):
            for r in rows:
                lab = r["faculty"].replace("Faculty of ", "") + (" (Qena public)" if side == "gov" else "")
                _LABELS.setdefault(lab, (r["faculty"], side))
    got = _LABELS.get(label) or _LABELS.get(label + " (Qena public)")
    if not got:
        return None, []
    fac, side = got
    rows = A.ROWS if side == "ahli" else A.QROWS
    return fac, [r for r in rows if r["faculty"] == fac]


def data_note(ctx):
    """A short Arabic header that explains blank fields instead of leaving them bare."""
    rows = _rows_in(ctx)
    if not rows:
        return ""
    n = len(rows)
    no_code = no_hours = no_sem = 0
    for line in rows:
        parts = [x.strip() for x in line.split(" | ")]
        code = parts[2] if len(parts) > 2 else ""
        if not code:
            no_code += 1
        if "hours: not listed" in line:
            no_hours += 1
        if "الفصل غير محدد" in line:
            no_sem += 1
    label = rows[0].split(" | ")[0].split(" / department:")[0].strip()
    _fac, fac_rows = _fac_rows(label)
    bylaw_no_code = bool(fac_rows) and all(not (r.get("course_code") or "").strip() for r in fac_rows)
    bylaw_no_hours = bool(fac_rows) and all(r.get("credit_hours") in (None, "") for r in fac_rows)
    weekly = any(r.get("lecture_hours") or r.get("practical_hours") for r in fac_rows)

    facts, gaps = [], []
    if bylaw_no_code:
        facts.append("اللائحة مش بتطبع كود للمقررات في الكلية دي، فالكود فاضي في كل صفوفها")
    elif no_code:
        gaps.append("%d من %d مقرر من غير كود" % (no_code, n))
    if bylaw_no_hours:
        facts.append("اللائحة مش بتطبع ساعات معتمدة للكلية دي" + (
            "، والمطبوع هو ساعات المحاضرة والتطبيق الأسبوعية" if weekly else ""))
    elif no_hours:
        gaps.append("%d من %d مقرر من غير ساعات معتمدة" % (no_hours, n))
    if no_sem:
        gaps.append("%d من %d مقرر اللائحة مش مطبوعة عليه ترم" % (no_sem, n))

    if not facts and not gaps:
        return ""
    out = ""
    if facts:
        out += "ملاحظة عن الداتا: " + "، و".join(facts) + ".\n"
    if gaps:
        out += ("ملاحظة عن الداتا: " + "، و".join(gaps)
                + ". القايمة دي ناقصة، فمتعرِضهاش كأنها الخطة الكاملة.\n")
    return out


def has_rows(ctx):
    """A context is only material if it actually carries course rows."""
    if not ctx:
        return False
    for line in ctx.split("\n"):
        if line.startswith("COURSE CODES MENTIONED"):
            return True
        if " | " in line and not line.startswith("EXACT COURSE LIST"):
            return True
    return False


def faculty_level_context(fac, side, year, sem):
    """Every row of one faculty at one level, whatever the department."""
    rows = A.ROWS if side == "ahli" else A.QROWS
    rs = [r for r in rows if r["faculty"] == fac and r.get("year") == year]
    if sem:
        rs = [r for r in rs if r.get("semester") == sem]
    if not rs:
        return ""
    label = fac.replace("Faculty of ", "") + (" (Qena public)" if side == "gov" else "")
    return A.fmt_rows(rs, label)


def tolerant_answer(question, university):
    year, sem = pick_level(question)
    fac, side = pick_faculty(question, university)
    if not fac or year is None:
        return None
    progs = programs_of(fac, side)
    if len(progs) > 1 and departments_differ(fac, side, year) and not named_program(question, progs):
        return None  # the department really changes the answer: ask for it
    if side == "ahli":
        code = AHLI_CODE.get(fac)
        ctx = A.rows_context([code], year, sem, question) if code else ""
    else:
        ctx, _ask = A.qena_context(fac, year, sem, question)
    if not has_rows(ctx):
        progs = programs_of(fac, side)
        named = named_program(question, progs)
        fallback = faculty_level_context(fac, side, year, sem) if named else ""
        if not has_rows(fallback):
            return None
        ctx = ("ملاحظة: قسم " + named + " مش مفصول لوحده في المستوى ده في الداتا، "
               "فالقايمة اللي تحت لكل أقسام الكلية في المستوى ده.\n") + fallback
    return {"university": side, "university_name": A.NAMES.get(side, "unknown"), "context": ctx, "clarify": None}


def _short_list(items, n):
    items = list(items)
    if len(items) <= n:
        return "، ".join(items)
    return "، ".join(items[:n]) + " وغيرها"


def fac_list(side):
    names = AHLI_FACS if side == "ahli" else GOV_FACS
    return _short_list(sorted({FAC_AR.get(n, n.replace("Faculty of ", "")) for n in names}), 10)


def clarify_payload(question, university):
    """One short question, asking only for what is still missing."""
    side = university or A.parse(question)["ex"]
    year, _sem = pick_level(question)
    fac, fside = pick_faculty(question, side or "")
    if fac:
        side = fside
    asks = []
    if not side:
        asks.append("حكومي ولا أهلي")
    if not fac:
        asks.append("كلية إيه في " + SIDE_AR[side] + ": " + fac_list(side) if side else "كلية إيه")
    elif year is not None:
        progs = programs_of(fac, side)
        if len(progs) > 1 and departments_differ(fac, side, year) and not named_program(question, progs):
            asks.append("قسم إيه في " + FAC_AR.get(fac, fac) + ": " + _short_list(progs, 6))
    if year is None:
        asks.append("سنة كام (" + LEVELS_AR + ")")
    if not asks:
        text = "مفيش مواد مسجلة لـ" + FAC_AR.get(fac, fac) + " في المستوى " + str(year) + "."
    elif len(asks) == 1:
        text = asks[0] + "؟"
    else:
        text = "محتاج أعرف: " + "، و".join(asks) + "؟"
    return {"university": side or None, "university_name": A.NAMES.get(side, "unknown"), "context": "",
            "clarify": text}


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
    history = data.get("history")
    if not isinstance(history, list):
        history = []
    university = str(data.get("university") or "").strip().lower()
    if university not in ("", "ahli", "gov"):
        university = ""

    merged = merge_history(question, history)
    if not merged.strip():
        return clarify_payload(merged, university)

    r = A.answer(merged, history, university)
    if has_rows(r.get("context")):
        r["context"] = data_note(r["context"]) + r["context"]
        return r

    tol = tolerant_answer(merged, university)
    if tol:
        tol["context"] = data_note(tol["context"]) + tol["context"]
        return tol

    return clarify_payload(merged, university)


HELP = {
    "status": "ok",
    "what": ("Course material endpoint for South Valley University, Qena. "
             "POST a question and get the exact course rows. The caller writes the answer; "
             "this endpoint does not answer, it returns material. No login, no API key."),
    "use": {
        "method": "POST",
        "path": "/ask",
        "body": {
            "question": "مواد سنة أولى كلية الطب",
            "university": "gov أو ahli (اختياري)",
            "history": "اختياري: أسئلة قبل كده [{\"role\": \"user\", \"content\": \"مواد سنة تانية\"}]",
        },
        "returns": {
            "university": "gov أو ahli",
            "university_name": "اسم الجامعة",
            "context": "سطور المقررات، أو \"\" لو مفيش",
            "clarify": "سؤال قصير بالعربي لو ناقص حاجة (كلية/سنة/قسم)، وإلا null",
        },
    },
    "example": ("curl -s https://svnu-courses-api.vercel.app/ask "
                "-H 'Content-Type: application/json' "
                "-d '{\"question\": \"مواد سنة أولى كلية الطب\", \"university\": \"gov\"}'"),
    "health": "GET /health -> {\"status\": \"ok\"}",
}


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
        path = (self.path or "/").split("?")[0].rstrip("/")
        if path.endswith("/health"):
            self._send(200, {"status": "ok", "endpoint": "POST /ask", "mode": "course material"})
            return
        self._send(200, HELP)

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
