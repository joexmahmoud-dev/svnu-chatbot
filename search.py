"""
Test the SVNU vector DB: ask a question, get the top matching chunks (no sources shown).
Program and year are detected from the question automatically.

Run : python search.py "ايه مواد الفرقة الثالثة في علوم الحاسب"
      python search.py "prerequisites of Pharmacology" --k 5
      python search.py "سؤال" --program com        (force a program code, "a,b" for several)
      python search.py "سؤال" --all                (no detection, search everything)
(no argument = runs sample questions)
Program codes: com med pharm ther msci dent eng nurs alsun-fr alsun-en
"""
import argparse, os, re
os.chdir(os.path.dirname(os.path.abspath(__file__)))  # always work inside this folder

import json
import numpy as np


class Store:
    """Replaces the chroma collection: cosine top-k with numpy over data/embeddings.npy + data/chunks.json."""

    def __init__(self):
        self.emb = np.load(os.path.join("data", "embeddings.npy")).astype("float32")
        self.emb /= np.maximum(np.linalg.norm(self.emb, axis=1, keepdims=True), 1e-12)
        self.meta = json.load(open(os.path.join("data", "chunks.json"), encoding="utf-8"))

    def _ok(self, m, conds):
        for c in conds:
            for key, want in c.items():
                if isinstance(want, dict):
                    if m[key] not in want["$in"]:
                        return False
                elif m[key] != want:
                    return False
        return True

    def query(self, query_embeddings, n_results=5, where=None):
        if where is None:
            conds = []
        elif "$and" in where:
            conds = where["$and"]
        else:
            conds = [where]
        v = np.array(query_embeddings[0], dtype="float32")
        v /= max(float(np.linalg.norm(v)), 1e-12)
        sims = self.emb @ v
        idx = [i for i in np.argsort(-sims, kind="stable") if self._ok(self.meta[i], conds)][:n_results]
        return {"ids": [[self.meta[i]["id"] for i in idx]],
                "documents": [[self.meta[i]["text"] for i in idx]],
                "metadatas": [[{k: v2 for k, v2 in self.meta[i].items() if k not in ("id", "text")} for i in idx]],
                "distances": [[float(1 - sims[i]) for i in idx]]}
SAMPLES = [
    "ايه مواد الفرقة الثالثة في علوم الحاسب؟",
    "What are the prerequisites of the courses in the first year of Pharm D?",
    "مواد الترم التاني في كلية الطب السنة الاولى",
    "شروط القبول في جامعة جنوب الوادي الأهلية",
    "ما هي المصروفات الدراسية؟",
    "نظام الساعات المعتمدة في كلية الحاسبات",
]
_DIAC = re.compile(r"[\u064b-\u065f\u0670\u0640]")


def norm(s):
    s = _DIAC.sub("", s.lower())
    s = re.sub("[أإآٱ]", "ا", s)
    return s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")


# (regex on normalised text, program codes). Specific first; each match is consumed.
RULES = [
    (r"الحاسبات|حاسبات|علوم الحاسب|علوم حاسب|تكنولوجيا المعلومات|نظم المعلومات|ذكاء اصطناعي|الذكاء الاصطناعي|computer|computers|cs|fci|artificial intelligence|information technology|information systems|software", ["com"]),
    (r"طب الاسنان|طب الفم|الاسنان|اسنان|dentistry|dental", ["dent"]),
    (r"العلاج الطبيعي|علاج طبيعي|physical therapy|physiotherapy", ["ther"]),
    (r"الصيدله|صيدله|صيدلي|pharm d|pharmacy|pharm", ["pharm"]),
    (r"التمريض|تمريض|nursing", ["nurs"]),
    (r"الهندسه|هندسه|engineering", ["eng"]),
    (r"الالسن|السن|فرنسي|فرنساوي|french|alsun", ["alsun-fr", "alsun-en"]),
    (r"ادارة الاعمال|ادارة الاعمال|الاداره والعلوم الماليه|العلوم الاداريه|المحاسبه|اقتصاد|تجاره|business|accounting|economics|logistics|finance", ["msci"]),
    (r"الطب البشري|طب بشري|الطب|طب|medicine|medical", ["med"]),
]
RULES = [(re.compile(r"(?<![\w])(?:[وفبكل]?(?:ال)?)?(?:" + p + r")(?![\w])"), c) for p, c in RULES]
YEARS = [(1, r"الاولي|الاولى|اولي|الاول|اولى|first|1st|year 1|سنه 1"), (2, r"الثانيه|تانيه|التانيه|الثاني|second|2nd|year 2|سنه 2"),
         (3, r"الثالثه|تالته|التالته|الثالث|third|3rd|year 3|سنه 3"), (4, r"الرابعه|رابعه|الرابع|fourth|4th|year 4|سنه 4"),
         (5, r"الخامسه|خامسه|fifth|5th|year 5"), (6, r"السادسه|سادسه|sixth|6th|year 6")]
COURSE_WORDS = re.compile(r"مواد|مقرر|منهج|متطلب|courses?|subjects?|prerequisite|curriculum|syllabus")


def detect_programs(q):
    t = " " + norm(q) + " "
    found = []
    for rx, codes in RULES:
        m = rx.search(t)
        while m:
            for c in codes:
                if c not in found:
                    found.append(c)
            t = t[:m.start()] + " " + t[m.end():]
            m = rx.search(t)
    return found


def detect_year_sem(q):
    t = norm(q)
    year = next((y for y, p in YEARS if re.search(p, t)), None)
    sem = None
    if re.search(r"ترم اول|الترم الاول|الفصل الاول|فصل اول|first semester|semester 1|fall|الخريف", t):
        sem = 1
    elif re.search(r"ترم تاني|الترم التاني|الترم الثاني|الفصل الثاني|فصل ثاني|second semester|semester 2|spring|الربيع", t):
        sem = 2
    return year, sem


def where_clause(conds):
    conds = [c for c in conds if c]
    if not conds:
        return None
    return conds[0] if len(conds) == 1 else {"$and": conds}


def search(model, col, q, k=5, programs=None, university=None):
    v = list(model.embed(["query: " + q]))[0].tolist()   # e5 needs "query: " for questions
    conds = []
    if university:
        conds.append({"university": university})   # "svnu" = Ahlia, "qena" = public
    if programs:
        conds.append({"program": programs[0]} if len(programs) == 1 else {"program": {"$in": list(programs)}})
    note = []
    if COURSE_WORDS.search(norm(q)):
        year, sem = detect_year_sem(q)
        conds.append({"type": "courses"}); note.append("courses")
        if year:
            conds.append({"year": year}); note.append(f"year {year}")
        if sem:
            conds.append({"semester": sem}); note.append(f"semester {sem}")
    r = col.query(query_embeddings=[v], n_results=k, where=where_clause(conds))
    if not r["ids"][0] and conds:          # nothing matched the filters: fall back to everything
        r = col.query(query_embeddings=[v], n_results=k)
        note.append("no match with filters, searched everything")
    return r, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--program")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    from embed import get_model
    col = Store()
    model = get_model()
    for q in ([a.question] if a.question else SAMPLES):
        progs = [] if a.all else ([x.strip() for x in a.program.split(",")] if a.program else detect_programs(q))
        r, note = search(model, col, q, a.k, progs)
        print("\n=== ", q)
        print("    program filter:", ", ".join(progs) if progs else "none", "|", ", ".join(note))
        for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
            print(f"[{1 - dist:.3f}] {m['program']} | {m['type']}")
            print(d + "\n")


if __name__ == "__main__":
    main()


