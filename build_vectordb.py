"""
Step 4: Vector DB (ChromaDB, local folder, no server)
Input : data/chunks.jsonl + data/embeddings.npy (from embed.py)
Output: data/chroma_db/  (collection "svnu_chunks", both universities, separated by the university field: svnu or qena)
Run   : python build_vectordb.py
The Qena database is a different collection ("university_chunks"), so nothing is mixed.
"""
import json, os
import numpy as np
import chromadb

DATA = "data"
DB_DIR = os.path.join(DATA, "chroma_db")
COLLECTION = "svnu_chunks"


def main():
    rows = [json.loads(l) for l in open(os.path.join(DATA, "chunks.jsonl"), encoding="utf-8")]
    emb = np.load(os.path.join(DATA, "embeddings.npy"))
    ids = json.load(open(os.path.join(DATA, "embedding_ids.json")))
    assert len(rows) == len(emb) == len(ids) and [r["chunk_id"] for r in rows] == ids, "run embed.py again"
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    B = 1000
    for i in range(0, len(rows), B):
        part = rows[i:i + B]
        col.add(
            ids=[r["chunk_id"] for r in part],
            embeddings=emb[i:i + B].tolist(),
            documents=[r["text"] for r in part],
            metadatas=[{
                "university": r.get("university") or "svnu",
                "program": r.get("program") or "",
                "type": r.get("type") or "",
                "title": r.get("title") or "",
                "page": int(r["page"]) if r.get("page") is not None else -1,
                "year": int(r["year"]) if r.get("year") is not None else -1,
                "semester": int(r["semester"]) if r.get("semester") is not None else -1,
                "chunk_index": int(r.get("chunk_index") or 0),
            } for r in part],
        )
        print(f"{min(i + B, len(rows))}/{len(rows)}", flush=True)
    print("done. count =", col.count(), "->", DB_DIR)


if __name__ == "__main__":
    main()
