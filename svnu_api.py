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
            out.append("%s | %s | hours: %s | prerequisites: %s | year %s sem %s | %s%s" % (
                c, r.get("course_title"), hours_txt(r),
                ", ".join(r.get("prerequisites") or []) or "none",
                r.get("year"), r.get("semester"), r.get("program"),
                (" | plan: " + str(r["plan"])) if r.get("plan") else ""))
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
    head = "EXACT COURSE LIST (complete, from the university data):\n"
    if not year:
        head = ("NOTE: the question did not name a study level, so the list below covers EVERY level from year 1 to year 4. "
                "Give each level its own table with its own level label, and never put rows of two different levels in one table. "
                "If the student seems to be asking about one level, ask which level before answering.\n") + head
    return head + "\n".join(lines[:260])


SEM_PHRASE = re.compile(r"(?:ال)?(?:ترم|فصل(?: دراسي)?|semester)\s*(?:ال)?(?:اول|ثاني|تاني|1|2|first|second)")
YEAR_EXTRA = [(1, r"اولي|اولى|الاولي|اول سنه|سنه اولي|سنه 1|الفرقه الاولي|مستوى 1|مستوي 1|level 1|1st"),
              (2, r"ثانيه|تانيه|ثاني|سنه 2|سنه تانيه|مستوى 2|مستوي 2|level 2|2nd"),
              (3, r"ثالثه|تالته|ثالث|سنه 3|مستوى 3|مستوي 3|level 3|3rd"),
              (4, r"رابعه|رابع|سنه 4|مستوى 4|مستوي 4|level 4|4th"),
              (5, r"خامسه|خامس|سنه 5|مستوى 5|مستوي 5|level 5|5th"),
              (6, r"سادسه|سادس|سنه 6|مستوى 6|مستوي 6|level 6|6th")]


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


# ---- Plans (لائحة): which regulation a row belongs to ----
PLANS = {
    "لائحة 2023": {
        "applies": "المقبولون من 2024/2025 وما بعدها",
        "note": ("الإجابة دي على لائحة كلية الآثار الجديدة (قرار 3255 لسنة 2023)، اللي بتطبق على الطلاب "
                 "المقبولين من 2024/2025. لو انت اتقبلت قبل كده، لائحتك هي اللائحة السابقة وموادها مختلفة — "
                 "قولي وأنا أجاوبك على لائحتك."),
    },
    "لائحة سابقة": {
        "applies": "المقبولون قبل 2024/2025",
        "note": ("الإجابة دي على اللائحة السابقة لكلية الآثار، اللي بتطبق على الطلاب المقبولين قبل 2024/2025. "
                 "لو انت اتقبلت من 2024/2025، لائحتك هي لائحة 2023 (قرار 3255) وموادها مختلفة — "
                 "قولي وأنا أجاوبك على لائحتك."),
    },
}
DEFAULT_PLAN = "لائحة 2023"


def plan_from_question(q, plans=None):
    """اسم اللائحة لو السؤال بيحددها، وإلا None. plans = القيم الموجودة فعلاً في صفوف الكلية."""
    t = S.norm(q or "")
    for p in sorted([x for x in (plans or []) if x], key=lambda x: -len(x)):
        n = S.norm(p)
        if n and n in t:
            return p
        if n.startswith("لائحه ") and " " in n:
            short = n.split(" ", 1)[1]
            if len(short) > 4 and short in t:
                return p
    if re.search(r"لائحه سابقه|اللائحه السابقه|لائحه قديمه|اللائحه القديمه|قديمه", t):
        return "لائحة سابقة"
    if re.search(r"لائحه جديده|اللائحه الجديده|جديده", t):
        return "لائحة 2023"
    m = re.search(r"(?<!\d)(20[12]\d)(?!\d)", t)
    if m:
        y = int(m.group(1))
        if 2015 <= y <= 2023:
            return "لائحة سابقة"
        if y >= 2024:
            return "لائحة 2023"
    return None


def qn(x):
    x = S.norm(x or "").replace("\u06cc", "\u064a").replace("\u06a9", "\u0643")
    x = re.sub(r"\bال", "", x)
    return re.sub(r"\s+", " ", x).strip()


QFAC = [
    (r"معهد.{0,3}تمريض", "Institute of Nursing"),
    (r"معهد.{0,3}فني|فني صحي|health technical", "Health Technical Institute"),
    (r"اداب|آداب|(?<![\w])arts(?![\w])", "Faculty of Arts"),
    (r"تجاره|تجارة|commerce|accounting|محاسبه|محاسبة", "Faculty of Commerce"),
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
    (r"زراع|agricultur", "Faculty of Agriculture"),
    (r"هندس|engineer", "Faculty of Engineering"),
    (r"تربيه|education", "Faculty of Education"),
    (r"(?<![\w])علوم(?! اداري| مالي| حاسب)|science", "Faculty of Science"),
    (r"طب بشري|(?<![\w])طب(?![\w])|medicine", "Faculty of Medicine"),
]
QFAC = [(re.compile(S.norm(p)), f) for p, f in QFAC]
FCI_PROG = [(r"ذكاء|\bai\b|artificial", "AI"), (r"علوم حاسب|علوم الحاسب|\bcs\b|computer science", "CS"),
            (r"تكنولوجيا المعلومات|\bit\b|information technology", "IT"), (r"نظم المعلومات|\bis\b|information systems", "IS")]


def carry_prog_question(question, prev_users):
    """لو السؤال الحالي مش فيه اسم قسم، نكمّل بالقسم اللي اتقال في سؤال سابق
    (عشان أزرار التوضيح زي "AI" أو "قنا" ما تضيّعش القسم)."""
    raw = S.norm(question)
    if any(re.search(pat, raw) for pat, _ in FCI_PROG):
        return question
    for p in reversed(prev_users or []):
        rp = S.norm(p)
        if any(re.search(pat, rp) for pat, _ in FCI_PROG):
            return p + " " + question
    return question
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


YA_AR = {1: "الأول", 2: "الثاني", 3: "الثالث", 4: "الرابع", 5: "الخامس", 6: "السادس"}
SA_AR = {1: "الأول", 2: "الثاني"}


def ysem(y, s, fac):
    if "Dentistry" in fac and y and s and s > 2:
        return "year %s sem %s (= semester %s of year %s; overall dentistry semester %s)" % (y, s, s - (y - 1) * 2, y, s)
    yl = ("المستوى %s (Level %s)" % (YA_AR.get(y, y), y)) if y else "المستوى غير محدد (level not stated)"
    sl = ("الفصل الدراسي %s (Semester %s)" % (SA_AR.get(s, s), s)) if s else "الفصل غير محدد (semester not stated)"
    return yl + " - " + sl


def hours_txt(r):
    """الساعات المعتمدة، ولو مش موجودة بنستخدم النظري/العملي بدالها."""
    ch = r.get("credit_hours")
    if ch is not None:
        return "%s credit hours" % ch
    lec, pr = r.get("lecture_hours"), r.get("practical_hours")
    if lec is not None or pr is not None:
        return "not listed (نظري %s + عملي %s)" % (lec if lec is not None else "-",
                                                    pr if pr is not None else "-")
    return "not listed"


def fmt_rows(rs, faculty_label):
    """القايمة الكاملة. الإجباري الأول والاختياري في بلوك منفصل،
    عشان البديل الاختياري مايظهرش كأنه مقرر إجباري."""
    allp = {r["program"] for r in rs}

    def block(rows):
        groups = {}
        for r in rows:
            key = (r.get("year"), r.get("semester"), r["course_code"], r.get("course_title"),
                   r.get("credit_hours"), tuple(r.get("prerequisites") or []), r.get("kind"))
            groups.setdefault(key, []).append(r)
        lines = []
        for k in sorted(groups, key=lambda k: (k[0] or 0, k[1] or 0, str(k[2]), str(k[3]))):
            r0 = groups[k][0]
            progs = sorted({p for p in (r["program"] for r in groups[k]) if p})
            pr = ""
            if len(allp) > 1 and progs and len(progs) < len(allp):
                pr = " ; programs: " + " / ".join(progs[:6])
            extra = ""
            ar = r0.get("course_title_ar")
            if ar and ar != k[3]:
                extra += " (ar: %s)" % ar
            if k[6] == "elective":
                extra += " | elective (اختياري)"
                if r0.get("elective_slot"):
                    extra += " — slot: %s" % r0["elective_slot"]
                if r0.get("elective_catalog"):
                    extra += " — catalog: %s" % r0["elective_catalog"]
            if r0.get("source_pdf_page") is not None:
                extra += " | p.%s" % r0["source_pdf_page"]
            lines.append("%s | %s | %s | %s%s | hours: %s | prerequisites: %s%s" % (
                faculty_label, ysem(k[0], k[1], faculty_label), k[2], k[3] or "-", extra,
                hours_txt(r0), ", ".join(k[5]) or "none", pr))
        return lines

    out = ["EXACT COURSE LIST (complete, from the university data):"]
    out += block([r for r in rs if (r.get("kind") or "core") != "elective"])[:260]
    elec = [r for r in rs if r.get("kind") == "elective"]
    if elec:
        out += ["", "ELECTIVES (اختياري — الطالب بيختار منها، مش مقررات إجبارية):"]
        out += block(elec)[:120]
    missing = [r for r in rs if r.get("credit_hours") is None]
    if missing:
        srcs = []
        for r in missing:
            g = r.get("credit_hours_source")
            if g and g not in srcs:
                srcs.append(g)
        note = "NOTES: بعض المقررات فوق الساعات المعتمدة بتاعتها مش مذكورة في المصدر"
        if any(r.get("lecture_hours") is not None or r.get("practical_hours") is not None for r in missing):
            note += " (مكتوب النظري والعملي بدالها)"
        if srcs:
            note += " — " + " / ".join(srcs[:2])
        out += ["", note + "."]
    return "\n".join(out)


def plan_header(plan, rows, extra=""):
    regs = []
    for r in rows:
        g = r.get("regulation")
        if g and g not in regs:
            regs.append(g)
    out = "PLAN: " + (plan if plan else "لائحة غير مسجّلة في الداتا")
    meta = PLANS.get(plan) if plan else None
    if meta:
        out += " (" + meta["applies"] + ")"
    out += "\n"
    if regs:
        out += "REGULATION: " + " / ".join(regs[:2]) + "\n"
    if meta:
        out += "NOTE: " + meta["note"] + " متخلطش صفوف اللائحتين في قايمة واحدة.\n"
    if extra:
        out += extra
    return out


def qena_context(fac, year, sem, q):
    rs = [r for r in QROWS if r["faculty"] == fac]
    t = qn(q)
    plans = sorted({r.get("plan") for r in rs if r.get("plan")})
    selected = None
    multi_note = ""
    if plans:
        want = plan_from_question(q, plans)
        if want in plans:
            selected = [want]
        elif set(plans) <= set(PLANS) and DEFAULT_PLAN in plans:
            selected = [DEFAULT_PLAN]
        if selected:
            rs = [r for r in rs if r.get("plan") in selected]
        elif len(plans) > 1:
            multi_note = ("الكلية دي فيها أكتر من لائحة (" + " / ".join(plans) + ")، والقايمة اللي تحت بتفصل كل "
                          "لائحة لوحدها. لو انت على لائحة معينة قول لي وأنا أختصر على طول.\n")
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
        per_plan = {}
        for r in rs:
            if r["program"] in COMMON:
                continue
            per_plan.setdefault(r.get("plan"), {}).setdefault(r["program"], set()).add(
                (r.get("course_code"), r.get("course_title")))
        for _plan, groups in per_plan.items():
            if len(groups) > 1 and len({frozenset(v) for v in groups.values()}) > 1:
                return None, ("في " + fac.replace("Faculty of ", "") + " (حكومي) أكتر من برنامج، وكل برنامج له مواد مختلفة. تقصد أنهي واحد؟\n"
                              + "\n".join("- " + p for p in sorted(groups)))
    label = fac.replace("Faculty of ", "")
    if chosen:
        label += " / department: " + " + ".join(chosen)
    label += " (Qena public)"
    blocks = []
    if plans:
        for p in (selected if selected else plans):
            sub = [r for r in rs if r.get("plan") == p]
            if sub:
                blocks.append(plan_header(p, sub) + fmt_rows(sub, label))
        rest = [r for r in rs if not r.get("plan")]
        if rest:
            blocks.append(plan_header(None, rest, "NOTE: الصفوف دي مش مسجّل عليها اسم لائحة في الداتا.\n")
                          + fmt_rows(rest, label))
        out = multi_note + "\n\n".join(blocks)
    else:
        out = fmt_rows(rs, label)
    if chosen:
        out = ("NOTE: every course below belongs to department " + " + ".join(chosen) +
               ". List ALL of them. The course code prefix (AI, CS, IS, IT, MA...) does NOT decide the department.\n") + out
    if not year:
        out = ("NOTE: the question did not name a study level, so the list below covers EVERY level from year 1 to year 4. "
               "Give each level its own table with its own level label, and never put rows of two different levels in one table. "
               "If the student seems to be asking about one level, ask which level before answering.\n") + out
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
    # المستوى والفصل بيتنقلوا من أي دور سابق في المحادثة (أزرار التوضيح بتضيّعهم)
    if yr is None:
        for p in reversed(prev_users):
            py = ys(p)[0]
            if py:
                yr = py
                break
    if sm is None:
        for p in reversed(prev_users):
            ps = ys(p)[1]
            if ps:
                sm = ps
                break
    _coursey = bool(S.COURSE_WORDS.search(S.norm(question))) or any(S.COURSE_WORDS.search(S.norm(p)) for p in prev_users)
    if yr is None and (sc or qf) and _coursey:
        return {"university": src, "university_name": NAMES.get(src, "unknown"), "context": "",
                "clarify": "تحب مواد أنهي مستوى؟ (المستوى الأول / الثاني / الثالث / الرابع)"}
    if src is None and yr is not None and _coursey:
        return {"university": None, "university_name": "unknown", "context": "",
                "clarify": "مواد أنهي كلية؟ (اكتب اسم الكلية أو القسم)"}
    qprog = question
    if qf == "Faculty of Computers and Information" or "com" in (sc or []):
        qprog = carry_prog_question(question, prev_users)
    ctx, ask = "", None
    if src == "gov":
        if qf:
            ctx, ask = qena_context(qf, yr, sm, qprog)
        if ask:
            return {"university": "gov", "university_name": NAMES["gov"], "context": "", "clarify": ask}
        if not ctx:
            ctx = retrieve(question, 6, "qena")
    elif src == "ahli":
        if sc:
            ctx = rows_context(sc, yr, sm, qprog)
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


