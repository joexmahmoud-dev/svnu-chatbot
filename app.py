import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from svnu_api import answer

GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
llm = None
if GROQ_KEY:
    from openai import OpenAI
    llm = OpenAI(api_key=GROQ_KEY, base_url="https://api.groq.com/openai/v1")

SYSTEM = ("You answer questions about university courses using ONLY the CONTEXT. "
          "Reply in the user's language (Egyptian Arabic if they write Arabic). Keep English course names/codes as written. "
          "If the context does not contain the answer, say you don't have it.")
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Ask(BaseModel):
    question: str
    history: list = []
    university: str = ""


@app.get("/")
def home():
    return FileResponse("test_index.html")


@app.post("/chat")
def chat(a: Ask):
    r = answer(a.question, a.history, a.university)
    if r["clarify"]:
        r["answer"] = r["clarify"]
        return r
    if llm is None:
        r["answer"] = "مفتاح GROQ_API_KEY مش متضاف في إعدادات الخدمة (Environment)، فده السياق بس من غير إجابة الـ LLM."
        return r
    try:
        m = llm.chat.completions.create(model="openai/gpt-oss-120b", messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "UNIVERSITY: %s\nCONTEXT:\n%s\n\nQUESTION:\n%s" % (r["university_name"], r["context"] or "(empty)", a.question)}])
        r["answer"] = m.choices[0].message.content
    except Exception as e:
        r["answer"] = "خطأ في الـ LLM (تأكد من الـ key): %s" % str(e)[:200]
    return r
