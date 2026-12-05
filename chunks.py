#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
chunks.py - SVNU RAG pipeline, stage 2 (chunking).

Input : (optional, only with --with-pages) data/pages_ready.jsonl
        svnu_courses.jsonl       (Ahlia courses)
        qena_courses.jsonl       (public university courses)
Output: data/chunks.jsonl, data/chunks_report.json

1. Pages are cut into pieces of about --size characters (default 700) at paragraph / sentence ends,
   with --overlap characters shared between neighbours.
2. Table pages: the first lines (column titles) are repeated on every continuation chunk.
3. Every chunk starts with a header line:  جامعة جنوب الوادي الأهلية | كلية ... | نوع
4. Courses: one chunk per program + year + semester (long ones are split, header repeated).
5. Every chunk has university="svnu" (Ahlia) or "qena" (public), so the two never mix.

Run: python chunks.py
"""
import argparse, hashlib, json, os, re, sys
from collections import Counter, defaultdict

UNI = "svnu"
UNI_AR = "جامعة جنوب الوادي الأهلية"
PROGRAM_AR = {
    "com": "كلية الحاسبات والمعلومات (Computers and AI)", "med": "كلية الطب (Medicine)",
    "pharm": "كلية الصيدلة (Pharm D)", "ther": "كلية العلاج الطبيعي (Physical Therapy)",
    "msci": "كلية العلوم الإدارية والمالية (Business)", "dent": "كلية طب الفم والأسنان (Dentistry)",
    "eng": "كلية الهندسة (Engineering)", "nurs": "كلية التمريض (Nursing)",
    "alsun": "كلية الألسن (Alsun)", "alsun-fr": "كلية الألسن - لغة فرنسية (Alsun French)",
    "alsun-en": "كلية الألسن - لغة إنجليزية (Alsun English)", "general": "الجامعة",
}
TYPE_AR = {"bylaw": "لائحة", "pdf": "ملف", "news": "خبر", "page": "صفحة", "courses": "مقررات"}
FACULTY_TO_CODE = {
    "Computers and Information": "com", "Pharmacy": "pharm", "Physical Therapy": "ther", "Medicine": "med",
    "Management and Financial": "msci", "Alsun": "alsun-fr", "Nursing": "nurs", "Dentistry": "dent", "Engineering": "eng",
}
PROGRAM_EXTRA_AR = {
    "Computer Science": "علوم الحاسب", "Information Technology": "تكنولوجيا المعلومات", "Information Systems": "نظم المعلومات",
    "Artificial Intelligence": "الذكاء الاصطناعي", "Accounting": "نظم المحاسبة", "Business Management": "إدارة الأعمال",
    "Financial Management": "الإدارة المالية والاستثمار", "Logistics": "اللوجستيات وسلاسل الإمداد", "Economics": "الاقتصاد",
    "Business Information": "نظم معلومات الأعمال", "Nursing": "التمريض", "Dentistry": "طب الأسنان", "Medicine": "الطب البشري",
    "Pharm D": "الصيدلة", "Physical Therapy": "العلاج الطبيعي", "French": "اللغة الفرنسية والترجمة",
}
YEAR_AR = {1: "الأولى", 2: "الثانية", 3: "الثالثة", 4: "الرابعة", 5: "الخامسة", 6: "السادسة"}
SEM_AR = {1: "الأول", 2: "الثاني", 3: "الصيفي"}
SENT_END = re.compile(r"[.!؟?؛;]\s|\n\n")


def split_paragraphs(t):
    return [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]


def split_sentences(t):
    out, s = [], 0
    for m in SENT_END.finditer(t):
        out.append(t[s:m.end()]); s = m.end()
    if s < len(t):
        out.append(t[s:])
    return [x.strip() for x in out if x.strip()]


def hard_split(t, size):
    pieces, cur = [], ""
    for w in t.split():
        if len(cur) + len(w) + 1 > size and cur:
            pieces.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        pieces.append(cur)
    return pieces


def chunk_page(text, size, overlap):
    blocks = []
    for para in split_paragraphs(text):
        if len(para) <= size:
            blocks.append(para); continue
        for s in split_sentences(para):
            blocks.extend([s] if len(s) <= size else hard_split(s, size))
    chunks, cur = [], ""
    for b in blocks:
        if not cur:
            cur = b
        elif len(cur) + len(b) + 1 <= size:
            cur = f"{cur}\n{b}"
        else:
            chunks.append(cur)
            tail = cur[-overlap:] if overlap else ""
            cur = f"{tail}\n{b}".strip() if tail else b
    if cur:
        chunks.append(cur)
    return chunks


def is_table(text):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    return len(lines) >= 8 and sum(1 for l in lines if len(l) < 40) / len(lines) > 0.55


def table_head(text, limit=200):
    head = ""
    for l in [l.strip() for l in text.split("\n") if l.strip()][:4]:
        if len(head) + len(l) + 1 > limit:
            break
        head = f"{head}\n{l}".strip()
    return head


def header_for(row):
    bits = [UNI_AR, PROGRAM_AR.get(row.get("program"), row.get("program") or ""), TYPE_AR.get(row.get("type"), row.get("type") or "")]
    if row.get("type") in ("bylaw", "pdf") and row.get("page"):
        bits.append(f"صفحة {row['page']}")
    title = (row.get("title") or "").strip()
    if title and row.get("type") != "pdf":
        bits.append(title[:80])
    return " | ".join(b for b in bits if b)


def cid(prefix, key, i):
    return f"{prefix}-{hashlib.md5(key.encode('utf-8')).hexdigest()[:8]}-{i}"


def course_chunks(path, size):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["faculty"], r["program"], r["year"], r["semester"])].append(r)
    out = []
    for (fac, prog, y, s), items in groups.items():
        code = next((c for k, c in FACULTY_TO_CODE.items() if k in fac), "general")
        extra = next((v for k, v in PROGRAM_EXTRA_AR.items() if k.lower() in prog.lower()), "")
        header = (f"{UNI_AR} | {PROGRAM_AR.get(code, fac)} | {prog}{' (' + extra + ')' if extra else ''} | مقررات | "
                  f"السنة {YEAR_AR.get(y, y)} (Year {y}) الفصل الدراسي {SEM_AR.get(s, s)} (Semester {s})")
        lines = []
        for r in sorted(items, key=lambda r: r["course_code"]):
            pre = ", ".join(r["prerequisites"]) if r["prerequisites"] else "none (لا يوجد)"
            ch = f"{r['credit_hours']} credit hours (ساعات معتمدة)" if r.get("credit_hours") is not None else "credit hours not listed"
            lines.append(f"{r['course_code']} | {r['course_title']} | {ch} | prerequisites (المتطلبات السابقة): {pre}")
        parts, cur = [], []
        for l in lines:
            if cur and len("\n".join(cur)) + len(l) > size + 400:
                parts.append(cur); cur = []
            cur.append(l)
        if cur:
            parts.append(cur)
        for i, p in enumerate(parts):
            body = "\n".join(p)
            out.append({"chunk_id": cid("course", f"{prog}-{y}-{s}", i), "university": UNI, "program": code, "type": "courses",
                        "program_name": prog, "year": y, "semester": s, "title": prog, "page": None, "url": None,
                        "chunk_index": i, "chars": len(body), "text": f"{header}\n{body}", "body": body})
    return out


QUNI = "qena"
QUNI_AR = "جامعة جنوب الوادي (قنا) الحكومية"


def qena_chunks(path, size):
    """Public university (Qena): one chunk per faculty + program + year + semester."""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["faculty"], r.get("program") or "", r["year"], r["semester"])].append(r)
    out = []
    for (fac, prog, y, s), items in groups.items():
        code = "q-" + re.sub(r"[^a-z0-9]+", "-", fac.lower().replace("faculty of ", "").replace("institute of ", "inst-")).strip("-")
        fac_ar = items[0].get("faculty_ar") or fac
        sem_txt = f"الفصل الدراسي {SEM_AR.get(s, s)} (Semester {s})" if s else "سنة كاملة (full year)"
        header = f"{QUNI_AR} | {fac_ar} ({fac}) | {prog + ' | ' if prog else ''}مقررات | السنة {YEAR_AR.get(y, y)} (Year {y}) {sem_txt}"
        lines = []
        for r in sorted(items, key=lambda r: (r.get("course_code") or "", r.get("course_title") or "")):
            pre = ", ".join(r["prerequisites"]) if r.get("prerequisites") else "none (لا يوجد)"
            ch = f"{r['credit_hours']} credit hours (ساعات معتمدة)" if r.get("credit_hours") is not None else "credit hours not listed"
            lines.append(f"{r.get('course_code') or '-'} | {r.get('course_title') or '-'} | {ch} | prerequisites (المتطلبات السابقة): {pre}")
        parts, cur = [], []
        for l in lines:
            if cur and len("\n".join(cur)) + len(l) > size + 400:
                parts.append(cur); cur = []
            cur.append(l)
        if cur:
            parts.append(cur)
        for i, p in enumerate(parts):
            body = "\n".join(p)
            out.append({"chunk_id": cid("qcourse", f"{fac}-{prog}-{y}-{s}", i), "university": QUNI, "program": code, "type": "courses",
                        "program_name": prog or fac, "year": y, "semester": s, "title": prog or fac, "page": None, "url": None,
                        "chunk_index": i, "chars": len(body), "text": f"{header}\n{body}", "body": body})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.path.join("data", "pages_ready.jsonl"))
    ap.add_argument("--with-pages", action="store_true", help="also chunk website pages (admission, fees...)")
    ap.add_argument("--courses", default="svnu_courses.jsonl")
    ap.add_argument("--qena", default="qena_courses.jsonl")
    ap.add_argument("--outdir", default="data")
    ap.add_argument("--size", type=int, default=700)
    ap.add_argument("--overlap", type=int, default=100)
    ap.add_argument("--min-chars", type=int, default=120)
    a = ap.parse_args()
    use_pages = a.with_pages and os.path.exists(a.input)
    if not use_pages:
        print("courses only (no website pages)")
    os.makedirs(a.outdir, exist_ok=True)
    out_path, rep_path = os.path.join(a.outdir, "chunks.jsonl"), os.path.join(a.outdir, "chunks_report.json")
    n_pages = n_chunks = tables = 0
    by_type, by_prog, sizes = Counter(), Counter(), []
    fin = open(a.input, encoding="utf-8") if use_pages else []
    with open(out_path, "w", encoding="utf-8") as fout:
        for line in fin:
            if not line.strip():
                continue
            row = json.loads(line)
            n_pages += 1
            text = (row.get("text") or "").strip()
            if not text:
                continue
            header = header_for(row)
            table = is_table(text)
            head = table_head(text) if table else ""
            for i, body in enumerate(chunk_page(text, a.size, a.overlap)):
                if len(body) < a.min_chars:
                    continue
                if head and i > 0:
                    body = f"{head}\n{body}"
                key = f"{row.get('url')}-{row.get('page')}"
                c = {"chunk_id": cid("pg", key, i), "university": UNI, "program": row.get("program"), "type": row.get("type"),
                     "title": row.get("title"), "page": row.get("page"), "url": row.get("url"), "year": None, "semester": None,
                     "chunk_index": i, "chars": len(body), "text": f"{header}\n{body}", "body": body}
                fout.write(json.dumps(c, ensure_ascii=False) + "\n")
                n_chunks += 1; tables += table; sizes.append(len(body))
                by_type[c["type"]] += 1; by_prog[c["program"]] += 1
        n_course = 0
        if os.path.exists(a.courses):
            for c in course_chunks(a.courses, a.size):
                fout.write(json.dumps(c, ensure_ascii=False) + "\n")
                n_course += 1; by_type["courses"] += 1; by_prog[c["program"]] += 1
        else:
            print("WARNING: courses file not found:", a.courses)
        n_q = 0
        if os.path.exists(a.qena):
            for c in qena_chunks(a.qena, a.size):
                fout.write(json.dumps(c, ensure_ascii=False) + "\n")
                n_q += 1; by_type["courses"] += 1; by_prog[c["program"]] += 1
        else:
            print("WARNING: qena courses file not found:", a.qena)
        n_course += n_q
    ids = set()
    for l in open(out_path, encoding="utf-8"):
        ids.add(json.loads(l)["chunk_id"])
    rep = {"pages_in": n_pages, "page_chunks": n_chunks, "course_chunks": n_course, "unique_ids": len(ids), "table_chunks": tables,
           "avg_chunk_chars": round(sum(sizes) / max(len(sizes), 1)), "by_type": dict(by_type), "by_program": dict(by_prog)}
    json.dump(rep, open(rep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"pages in      : {n_pages}")
    print(f"page chunks   : {n_chunks}  (table chunks {tables}, avg {rep['avg_chunk_chars']} chars)")
    print(f"course chunks : {n_course}  (public/Qena: {n_q})")
    print(f"total         : {n_chunks + n_course}  (unique ids {len(ids)})")
    print(f"written       : {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
