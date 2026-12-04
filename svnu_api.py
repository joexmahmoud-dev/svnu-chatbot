"""
svnu_api.py - courses ENDPOINT (retrieval only: NO LLM, NO API key) for BOTH universities:
Ahlia (South Valley National University) and public (South Valley University, Qena).
It takes the user query, picks the right university, searches our data (exact course lists + vector search)
and returns the matching context. The aggregation team's LLM writes the final answer from it.
Needs in this folder: svnu_courses.jsonl, qena_courses.jsonl, search.py, embed.py, data/ (embeddings.npy, chunks.json)
Setup once:   pip install fastapi uvicorn numpy fastembed
Run:          python svnu_api.py
Call:         POST http://127.0.0.1:8000/ask  {"question":"...","history":[],"university":""}
Reply:        {"university": "ahli"|"gov"|null, "university_name": "...", "context": "...", "clarify": null or a question to ask the user}
Or in Python: from svnu_api import answer; answer("question", [], "")
"""
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
import search as S
from embed import get_model

app = FastAPI(title="Courses assistant (Ahlia + Qena)")
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/")
def home():
    return FileResponse("index.html")

col = S.Store()
emb = get_model()

import json, re

ROWS = []
with open("svnu_courses.jsonl", encoding="utf-8") as _f:
    for _l in _f:
        if _l.strip():
            ROWS.append(json.loads(_l))
CODE_RE = re.compile(r"\b[A-Za-z]{2,4}\d{3,4}\b")


def code_lookup(text, rows=None):
    rows = ROWS if rows is None else rows
    codes = {c.upper() for c in CODE_RE.findall(text)}
    out, seen = [], set()
    for r in rows:
        c = (r.get("course_code") or "").upper()
        if c in codes and c not in seen:
            seen.add(c)
            out.append("%s | %s | hours: %s | prerequisites: %s | year %s sem %s | %s" % (
                c, r.get("course_title"), r.get("credit_hours"),
                ", ".join(r.get("prerequisites") or []) or "none",
                r.get("year"), r.get("semester"), r.get("program")))
    return "\n".join(out)


FAC = {
    "com": "Faculty of Computers and Information (Computers and AI)",
    "dent": "Faculty of Dentistry",
    "ther": "Faculty of Physical Therapy",
    "pharm": "Faculty of Pharmacy",
    "nurs": "Faculty of Nursing",
    "alsun-fr": "Faculty of Alsun", "alsun-en": "Faculty of Alsun",
    "msci": "Faculty of Management and Financial Sciences (Business)",
    "med": "Faculty of Medicine",
    "eng": "Faculty of Engineering",
}
EXTRA = [
    (r"علوم اداري|العلوم الاداري|علوم مالي|ادارة اعمال|اداره اعمال|ادارة الاعمال|اداره الاعمال|محاسب|اقتصاد|لوجست|business|management", ["msci"]),
    (r"هندس", ["eng"]),
]


def find_programs(q):
    t = S.norm(q)
    found = []
    for pat, codes in EXTRA:
        if re.search(S.norm(pat), t):
            found += [c for c in codes if c not in found]
    for c in S.detect_programs(q):
        if c not in found:
            found.append(c)
    if "med" in found and len(found) > 1 and not re.search(r"بشري|medicine|mbbch", t):
        found.remove("med")
    return found


def rows_context(codes, year, sem, q):
    fac = [FAC[c] for c in codes if c in FAC]
    if not fac:
        return ""
    t = S.norm(q)
    rs = [r for r in ROWS if r["faculty"] in fac]
    if "com" in codes:
        want = []
        if re.search(r"ذكاء|artificial|\bai\b", t): want.append("Artificial Intelligence")
        if re.search(r"تكنولوجيا المعلومات|information technology|\bit\b", t): want.append("Information Technology")
        if re.search(r"نظم المعلومات|information systems|\bis\b", t): want.append("Information Systems")
        if re.search(r"علوم الحاسب|علوم حاسب|computer science|\bcs\b", t): want.append("Computer Science")
        want = want or ["Computer Science"]
        rs = [r for r in rs if r["faculty"] != FAC["com"] or r["program"] in want]
    if year:
        rs = [r for r in rs if r.get("year") == year]
    if sem:
        # Dentistry numbers its semesters 1..10 across the whole study (year 2 = sem 3,4)
        rs = [r for r in rs if r.get("semester") == sem
              or (r["faculty"] == FAC["dent"] and year and r.get("semester") == (year - 1) * 2 + sem)
              or (r["faculty"] == FAC["dent"] and not year and (r.get("semester") or 0) % 2 == sem % 2)]
        rs = [r for r in rs if r["faculty"] != FAC["dent"] or r.get("year") == ((r.get("semester") or 1) + 1) // 2]
    if not rs:
        return ""
    groups = {}
    for r in rs:
        key = (r["faculty"], r.get("year"), r.get("semester"), r["course_code"], r.get("course_title"),
               r.get("credit_hours"), tuple(r.get("prerequisites") or []))
        groups.setdefault(key, set()).add(r["program"])
    lines = []
    for k in sorted(groups, key=lambda k: (k[0], k[1] or 0, k[2] or 0, k[3])):
        progs = sorted(groups[k])
        pr = (" ; common to %d programs" % len(progs) if len(progs) > 1 and "Business" in k[0] else "")
        if "Engineering" in k[0] and len(progs) < 4:
            pr = " ; programs: " + " / ".join(progs)
        lines.append("%s | %s | %s | %s | hours: %s | prerequisites: %s%s" % (
            k[0].replace("Faculty of ", ""), ysem(k[1], k[2], k[0]), k[3], k[4] or "-", k[5] if k[5] is not None else "not listed",
            ", ".join(k[6]) or "none", pr))
    return "EXACT COURSE LIST (complete, from the university data):\n" + "\n".join(lines[:260])


SEM_PHRASE = re.compile(r"(?:ال)?(?:ترم|فصل(?: دراسي)?|semester)\s*(?:ال)?(?:اول|ثاني|تاني|1|2|first|second)")
YEAR_EXTRA = [(1, r"اولي|اولى|الاولي|اول سنه|سنه اولي|سنه 1|الفرقه الاولي"), (2, r"ثانيه|تانيه|ثاني|سنه 2|سنه تانيه"),
              (3, r"ثالثه|تالته|ثالث|سنه 3"), (4, r"رابعه|رابع|سنه 4"), (5, r"خامسه|خامس|سنه 5"), (6, r"سادسه|سادس|سنه 6")]


def ys(q):
    t = S.norm(q)
    y0, s0 = S.detect_year_sem(q)
    t2 = SEM_PHRASE.sub(" ", t)
    year = None
    for y, p in YEAR_EXTRA[1:]:
        if re.search(p, t2):
            year = y
            break
    if year is None:
        year = S.detect_year_sem(t2)[0]
    return year, s0


class Ask(BaseModel):
    question: str
    history: list = []
    university: str = ""   # optional: "ahli" or "gov" to force one


def retrieve(q, k=6, university="svnu"):
    progs = S.detect_programs(q) if university == "svnu" else []
    r, _ = S.search(emb, col, q, k, progs, university)
    return "\n\n".join(r["documents"][0])


# ---------------- Qena (public) data ----------------
QROWS = []
for _p in ("qena_courses.jsonl", os.path.join("..", "qena_courses.jsonl")):
    if os.path.exists(_p):
        with open(_p, encoding="utf-8") as _f:
            for _l in _f:
                if _l.strip():
                    QROWS.append(json.loads(_l))
        break
print("svnu rows: %d | qena rows: %d" % (len(ROWS), len(QROWS)))
if not QROWS:
    print("WARNING: qena_courses.jsonl not found (put it next to this file or in the parent folder)")


def qn(x):
    x = S.norm(x or "").replace("\u06cc", "\u064a").replace("\u06a9", "\u0643")
    x = re.sub(r"\bال", "", x)
    return re.sub(r"\s+", " ", x).strip()


QFAC = [
    (r"معهد.{0,3}تمريض", "Institute of Nursing"),
    (r"تربيه نوعيه|التربيه النوعيه", "Faculty of Specific Education"),
    (r"اسنان|dent", "Faculty of Dentistry"),
    (r"بيطر|vet", "Faculty of Veterinary Medicine"),
    (r"علاج طبيعي|physical therapy", "Faculty of Physical Therapy"),
    (r"تمريض|nurs", "Faculty of Nursing"),
    (r"صيدل|pharm", "Faculty of Pharmacy"),
    (r"حاسبات|حاسب|ذكاء|تكنولوجيا المعلومات|نظم المعلومات|computer", "Faculty of Computers and Information"),
    (r"اعلام|mass comm", "Faculty of Mass Communication"),
    (r"اثار|آثار|archae", "Faculty of Archaeology"),
    (r"حقوق|قانون|law\b", "Faculty of Law"),
    (r"هندس|engineer", "Faculty of Engineering"),
    (r"تربيه|education", "Faculty of Education"),
    (r"(?<![\w])علوم(?! اداري| مالي| حاسب)|science", "Faculty of Science"),
    (r"طب بشري|(?<![\w])طب(?![\w])|medicine", "Faculty of Medicine"),
]
QFAC = [(re.compile(S.norm(p)), f) for p, f in QFAC]
FCI_PROG = [(r"ذكاء|\bai\b|artificial", "AI"), (r"علوم حاسب|علوم الحاسب|\bcs\b|computer science", "CS"),
            (r"تكنولوجيا المعلومات|\bit\b|information technology", "IT"), (r"نظم المعلومات|\bis\b|information systems", "IS")]
COMMON = {"all", "عام", "عام (كل الاقسام)", ""}
AHLI = re.compile(S.norm(r"اهلي|ahli|svnu|private"))
GOV = re.compile(S.norm(r"حكومي|حكومه|قنا|\bsvu\b|public|government"))


def qena_fac(q):
    t = S.norm(q)
    for rx, f in QFAC:
        if rx.search(t):
            return f
    return None


def parse(q):
    t = S.norm(q)
    a, g = bool(AHLI.search(t)), bool(GOV.search(t))
    ex = "ahli" if a and not g else ("gov" if g and not a else None)
    y, s_ = ys(q)
    return {"ex": ex, "sc": find_programs(q), "qf": qena_fac(q), "y": y, "s": s_}


def ysem(y, s, fac):
    if "Dentistry" in fac and y and s and s > 2:
        return "year %s sem %s (= semester %s of year %s; overall dentistry semester %s)" % (y, s, s - (y - 1) * 2, y, s)
    return "year %s sem %s" % (y, s)


def fmt_rows(rs, faculty_label):
    groups = {}
    allp = {r["program"] for r in rs}
    for r in rs:
        key = (r.get("year"), r.get("semester"), r["course_code"], r.get("course_title"), r.get("credit_hours"),
               tuple(r.get("prerequisites") or []))
        groups.setdefault(key, set()).add(r["program"])
    lines = []
    for k in sorted(groups, key=lambda k: (k[0] or 0, k[1] or 0, str(k[2]))):
        progs = sorted(p for p in groups[k] if p)
        pr = ""
        if len(allp) > 1 and progs and len(progs) < len(allp):
            pr = " ; programs: " + " / ".join(progs[:6])
        lines.append("%s | %s | %s | %s | hours: %s | prerequisites: %s%s" % (
            faculty_label, ysem(k[0], k[1], faculty_label), k[2], k[3] or "-", k[4] if k[4] is not None else "not listed",
            ", ".join(k[5]) or "none", pr))
    return "EXACT COURSE LIST (complete, from the university data):\n" + "\n".join(lines[:260])


def qena_context(fac, year, sem, q):
    rs = [r for r in QROWS if r["faculty"] == fac]
    t = qn(q)
    progs = sorted({r["program"] for r in rs if r["program"] not in COMMON})
    chosen = []
    if fac == "Faculty of Computers and Information":
        raw = S.norm(q)
        want = [c for pat, c in FCI_PROG if re.search(pat, raw)]
        chosen = want
    else:
        hits = [p for p in progs if qn(p) and qn(p) in t]
        chosen = [p for p in hits if not any(p != o and qn(p) in qn(o) for o in hits)]
    if chosen:
        rs = [r for r in rs if r["program"] in chosen or r["program"] in COMMON]
    if year:
        rs = [r for r in rs if r.get("year") == year]
    if sem:
        rs = [r for r in rs if r.get("semester") == sem
              or (fac == "Faculty of Dentistry" and year and r.get("semester") == (year - 1) * 2 + sem)]
    if not chosen:
        groups = {}
        for r in rs:
            if r["program"] in COMMON:
                continue
            groups.setdefault(r["program"], set()).add((r.get("course_code"), r.get("course_title")))
        if len(groups) > 1 and len({frozenset(v) for v in groups.values()}) > 1:
            return None, ("في " + fac.replace("Faculty of ", "") + " (حكومي) أكتر من برنامج، وكل برنامج له مواد مختلفة. تقصد أنهي واحد؟\n"
                          + "\n".join("- " + p for p in sorted(groups)))
    label = fac.replace("Faculty of ", "")
    if chosen:
        label += " / department: " + " + ".join(chosen)
    out = fmt_rows(rs, label + " (Qena public)")
    if chosen:
        out = ("NOTE: every course below belongs to department " + " + ".join(chosen) +
               ". List ALL of them. The course code prefix (AI, CS, IS, IT, MA...) does NOT decide the department.\n") + out
    return out, None


NAMES = {"ahli": "South Valley National University (Ahlia, private)", "gov": "South Valley University Qena (public)"}


def answer(question, history, force=""):
    hist = [h for h in (history or []) if isinstance(h, dict)][-6:]
    prev_users = [h.get("content", "") for h in hist if h.get("role") == "user"]
    cur = parse(question)
    src = force if force in ("ahli", "gov") else cur["ex"]
    sc, qf, yr, sm = cur["sc"], cur["qf"], cur["y"], cur["s"]
    if not (sc or qf):
        for p in reversed(prev_users):
            pp = parse(p)
            if pp["sc"] or pp["qf"]:
                sc, qf = pp["sc"], pp["qf"]
                yr = yr or pp["y"]
                sm = sm or pp["s"]
                src = src or pp["ex"]
                break
    AHLI_FACS = {"Faculty of Computers and Information", "Faculty of Pharmacy", "Faculty of Physical Therapy", "Faculty of Medicine",
                 "Faculty of Nursing", "Faculty of Dentistry", "Faculty of Engineering"}
    if not src and qf and qf not in AHLI_FACS:
        src = "gov"
        sc = []
    if not src:
        if sc and not qf:
            src = "ahli"
        elif qf and not sc:
            src = "gov"
        else:
            for p in reversed(prev_users):
                e = parse(p)["ex"]
                if e:
                    src = e
                    break
    if not src and (sc or qf):
        return {"university": None, "university_name": "unknown", "context": "", "clarify": "تقصد الجامعة الأهلية ولا الحكومية (قنا)؟"}
    ctx, ask = "", None
    if src == "gov":
        if qf:
            ctx, ask = qena_context(qf, yr, sm, question)
        if ask:
            return {"university": "gov", "university_name": NAMES["gov"], "context": "", "clarify": ask}
        if not ctx:
            ctx = retrieve(question, 6, "qena")
    elif src == "ahli":
        if sc:
            ctx = rows_context(sc, yr, sm, question)
        if not ctx:
            rq = question
            if prev_users and not S.detect_programs(question) and len(question) < 80:
                rq = prev_users[-1] + " " + question
            ctx = retrieve(rq)
    else:
        ctx = ""
    recent = " ".join(h.get("content", "") for h in hist[-2:]) + " " + question
    rows = QROWS if src == "gov" else ROWS
    extra = code_lookup(recent, rows) if src else code_lookup(recent, ROWS) + code_lookup(recent, QROWS)
    if extra:
        ctx += "\n\nCOURSE CODES MENTIONED:\n" + extra
    uni = NAMES.get(src, "unknown")
    return {"university": src, "university_name": uni, "context": ctx, "clarify": None}


@app.post("/ask")
def ask(a: Ask):
    """For your project: POST {"question": "...", "history": [], "university": "ahli"|"gov"|""}"""
    return answer(a.question, a.history, a.university)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)


