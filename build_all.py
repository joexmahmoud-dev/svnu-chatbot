"""Runs the whole vector pipeline: chunks -> embed -> build_vectordb."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
for s in ["chunks.py", "embed.py", "build_vectordb.py"]:
    print("== running", s, flush=True)
    if subprocess.call([sys.executable, os.path.join(HERE, s)], cwd=HERE) != 0:
        sys.exit("failed at " + s)
print("ALL DONE -> data/chroma_db")
